"""Data rights and retention (DPDP Act, GDPR): forget a person on request; keep nothing longer than needed.

What we hold is already minimal (mock IDs, country, time zone, consent, activity days).
`forget()` removes a person everywhere; `purge_old()` runs from the worker and deletes old data.
"""
from __future__ import annotations

import json
from datetime import timedelta

from . import clock, config, db, pipeline
from .clock import log

REDACTED = "[deleted at the person's request]"


def forget(user_id: str) -> dict:
    """Erase one person: profile, events, activity, scheduled jobs, drafts and the mock outbox copy."""
    if not user_id:
        return {"ok": False, "error": "user_id required"}
    counts = {
        "events": db.ex("DELETE FROM events WHERE user_id = ?", (user_id,)),
        "activity": db.ex("DELETE FROM activity WHERE user_id = ?", (user_id,)),
        "jobs": db.ex("DELETE FROM jobs WHERE user_id = ?", (user_id,)),
        "drafts_withdrawn": db.ex("UPDATE queue SET status = 'withdrawn', body = ?, extra = '{}', recipient_local = '' "
                                  "WHERE user_id = ? AND status IN ('pending','approved')", (REDACTED, user_id)),
        "sent_redacted": db.ex("UPDATE queue SET body = ?, extra = '{}', recipient_local = '' "
                               "WHERE user_id = ? AND status NOT IN ('pending','approved')", (REDACTED, user_id)),
    }
    db.ex("UPDATE queue SET user_id = NULL WHERE user_id = ?", (user_id,))
    db.ex("UPDATE places SET owner_id = NULL WHERE owner_id = ?", (user_id,))
    db.ex("UPDATE places SET partner_id = NULL WHERE partner_id = ?", (user_id,))
    counts["profile"] = db.ex("DELETE FROM users WHERE user_id = ?", (user_id,))
    ob = pipeline.OUTBOX
    if ob.exists():
        lines = ob.read_text(encoding="utf-8").splitlines()
        keep = [ln for ln in lines if json.loads(ln).get("to") != user_id]
        counts["outbox"] = len(lines) - len(keep)
        ob.write_text("".join(k + "\n" for k in keep), encoding="utf-8")
    total = sum(v for v in counts.values() if isinstance(v, int))
    log("info", "forgotten", f"Erased a person on request (DPDP/GDPR): {total} records removed or redacted. "
                             f"Room totals stay, with no link to them.")
    return {"ok": True, "removed": counts}


_last_purge = {"at": None}


def purge_old(force: bool = False) -> dict:
    """Delete raw events, logs and public-post text past the retention window. Runs at most hourly."""
    now = clock.now()
    if not force and _last_purge["at"] and now - _last_purge["at"] < timedelta(hours=1):
        return {"skipped": True}
    _last_purge["at"] = now
    cutoff = clock.iso(now - timedelta(days=config.RETENTION_DAYS))
    out = {
        "events": db.ex("DELETE FROM events WHERE received_at < ?", (cutoff,)),
        "sent_bodies": db.ex("UPDATE queue SET body = '[expired]' WHERE status IN ('sent','rejected','withdrawn') "
                             "AND created_at < ? AND body != '[expired]'", (cutoff,)),
        "signals": db.ex("UPDATE signals SET text = '', title = '[expired]' WHERE fetched_at < ? AND title != '[expired]'",
                         (cutoff,)),
        "log": db.ex("DELETE FROM log WHERE at < ?", (clock.iso(now - timedelta(days=2 * config.RETENTION_DAYS)),)),
    }
    if any(out.values()):
        log("info", "retention", f"Retention ({config.RETENTION_DAYS} days): removed or expired "
                                 f"{sum(out.values())} old records.")
    return out
