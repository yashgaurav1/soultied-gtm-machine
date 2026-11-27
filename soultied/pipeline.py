"""Consent gate -> AI draft -> brand linter -> approval queue -> mock dispatch.

This is the one path every outbound message takes. Nothing skips it.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import clock, config, db, linter, llm, tz
from .clock import log

OUTBOX = config.ROOT / "out" / "outbox.jsonl"


# ---------------------------------------------------------------- consent gate
def pick_channel(user: dict, wanted: str) -> str | None:
    """Return a channel this person said yes to, or None. Hard stop: no consent, no message."""
    ok = {"email": bool(user.get("consent_email")), "push": bool(user.get("consent_push"))}
    if ok.get(wanted):
        return wanted
    for ch, yes in ok.items():
        if yes:
            return ch
    return None


def gate(user: dict | None, wanted: str, place_id: str, what: str) -> str | None:
    if not user:
        log("warn", "privacy_skip", f"{what}: unknown person, nothing sent.", place_id)
        return None
    ch = pick_channel(user, wanted)
    if ch is None:
        log("info", "privacy_skip",
            f"{what}: blocked. {user['user_id']} has email and push consent off, so no draft was made.", place_id)
    return ch


def cap_send_time(user_id: str, tz_name: str, when: datetime) -> datetime:
    """At most one message per person per local day: if today is taken, same local time tomorrow."""
    z = ZoneInfo(tz_name)
    rows = db.q("SELECT send_at FROM queue WHERE user_id = ? AND channel IN ('email','push') "
                "AND status IN ('pending','approved','sent')", (user_id,))
    taken = {clock.parse(r["send_at"]).astimezone(z).date() for r in rows if r["send_at"]}
    for _ in range(7):
        if when.astimezone(z).date() not in taken:
            return when
        when = tz.deliver_at(when + timedelta(days=1), tz_name)
    return when


# ---------------------------------------------------------------- drafting
def explained_for(place_id: str | None) -> set[str]:
    if not place_id:
        return set()
    out: set[str] = set()
    for r in db.q("SELECT body FROM queue WHERE place_id = ? AND status IN ('sent','approved','auto')", (place_id,)):
        out |= linter.explained_terms(r["body"])
    return out


def draft(base: str, context: str, kind: str, country: str | None = None, public: bool = False,
          place_id: str | None = None, use_ai: bool = True, must_include: list[str] | None = None) -> dict:
    """Try AI adaptation (max 2 attempts), lint each, fall back to the approved template."""
    explained = explained_for(place_id)
    notes: list[str] = []
    if use_ai:
        feedback = ""
        for attempt in (1, 2):
            prompt = (f"Adapt this approved Soultied message for the context. Keep every fact, price and feature "
                      f"exactly as given. Keep it about the same length. Return only the message.{feedback}\n"
                      f"BASE COPY:\n{base}\nCONTEXT:\n{context}")
            try:
                out = llm.complete("adapt", prompt, max_tokens=350)
            except llm.LLMTimeout:
                notes.append(f"attempt {attempt}: AI timed out after {config.LLM_TIMEOUT_S:.0f}s")
                log("warn", "llm_timeout", f"AI timed out drafting {kind}; using approved template.", place_id)
                break
            except llm.BudgetExceeded:
                notes.append("AI spend cap reached; template used")
                break
            except llm.LLMError as e:
                notes.append(f"attempt {attempt}: AI error ({str(e)[:80]})")
                log("warn", "llm_error", f"AI error drafting {kind}: {str(e)[:120]}", place_id)
                break
            res = linter.lint(out["text"], kind, country, public, explained)
            missing = [f for f in (must_include or []) if f.lower() not in out["text"].lower()]
            if missing:
                res.add("dropped_fact", "fail", f"AI dropped a required fact: {missing[0]!r}.")
            if res.ok:
                return {"text": out["text"], "origin": "ai", "lint": res.as_dict(), "notes": notes,
                        "provider": out["provider"]}
            codes = ", ".join(i["code"] for i in res.issues if i["severity"] == "fail")
            notes.append(f"attempt {attempt}: linter caught {codes}")
            log("warn", "lint_fail", f"Linter caught [{codes}] in AI draft for {kind} (attempt {attempt}).", place_id)
            feedback = " The last draft broke these brand rules, fix them: " + "; ".join(
                i["detail"] for i in res.issues if i["severity"] == "fail")
        fb = linter.lint(base, kind, country, public, explained)
        log("warn", "lint_fallback", f"Fell back to the approved template for {kind}; flagged for review.", place_id)
        return {"text": base, "origin": "fallback", "lint": fb.as_dict(), "notes": notes, "flag": True,
                "provider": config.LLM_PROVIDER}
    res = linter.lint(base, kind, country, public, explained)
    return {"text": base, "origin": "template", "lint": res.as_dict(), "notes": notes, "provider": None}


# ---------------------------------------------------------------- queue
def enqueue(stage: str, kind: str, title: str, d: dict, why: str, *, place_id=None, user=None,
            channel=None, send_at: datetime | None = None, status="pending", extra: dict | None = None) -> int:
    tz_name = (user or {}).get("timezone") or "UTC"
    send_at = send_at or clock.now()
    local = tz.label(send_at, tz_name) + f" ({tz.city(tz_name)})" if user else ""
    if not d["lint"]["ok"] and status == "auto":
        status = "pending"  # never auto-publish something the linter failed
    ex = dict(extra or {})
    ex.update({"notes": d.get("notes", []), "flag": bool(d.get("flag")), "provider": d.get("provider")})
    qid = db.ex("""INSERT INTO queue(stage, kind, place_id, user_id, channel, recipient_local, send_at, title, body,
                   why, lint, origin, status, created_at, extra) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (stage, kind, place_id, (user or {}).get("user_id"), channel, local, clock.iso(send_at), title,
                 d["text"], why, db.dumps(d["lint"]), d["origin"], status, clock.iso(clock.now()), db.dumps(ex)))
    if status == "auto":
        log("info", "published", f"{stage} · {kind} published (pre-approved template, contacts nobody).", place_id)
    else:
        log("info", "queued", f"{stage} · {kind} drafted ({d['origin']}) for approval{' · FLAGGED' if d.get('flag') else ''}.",
            place_id)
    return qid


def decide(qid: int, action: str, body: str | None = None) -> dict:
    item = db.one("SELECT * FROM queue WHERE id = ?", (qid,))
    if not item:
        return {"ok": False, "error": "not found"}
    if item["status"] not in ("pending",):
        return {"ok": False, "error": f"already {item['status']}"}
    if action == "edit":
        user = db.one("SELECT * FROM users WHERE user_id = ?", (item["user_id"],)) if item["user_id"] else None
        res = linter.lint(body or "", item["kind"], (user or {}).get("country"), item["stage"] == "FIND",
                          explained_for(item["place_id"]))
        db.ex("UPDATE queue SET body = ?, lint = ?, edited = 1 WHERE id = ?", (body, db.dumps(res.as_dict()), qid))
        log("info", "edited", f"Founder edited #{qid}; linter {'passed' if res.ok else 'still failing'}.", item["place_id"])
        return {"ok": True, "lint": res.as_dict()}
    if action == "approve":
        lint = json.loads(item["lint"] or "{}")
        if not lint.get("ok", False):
            return {"ok": False, "error": "Linter is failing on this draft. Edit it first."}
        db.ex("UPDATE queue SET status = 'approved', decided_at = ? WHERE id = ?", (clock.iso(clock.now()), qid))
        log("info", "approved", f"Founder approved #{qid} ({item['kind']}).", item["place_id"])
        deliver_due()
        return {"ok": True}
    if action == "reject":
        db.ex("UPDATE queue SET status = 'rejected', decided_at = ? WHERE id = ?", (clock.iso(clock.now()), qid))
        log("info", "rejected", f"Founder rejected #{qid} ({item['kind']}).", item["place_id"])
        return {"ok": True}
    return {"ok": False, "error": "unknown action"}


def approve_clean() -> dict:
    """Batch approval for product messages (SEAT/GROW) that passed the linter and aren't flagged.
    Public replies and posts (FIND) and anything flagged always need a one-by-one decision."""
    n = 0
    for item in db.q("SELECT * FROM queue WHERE status = 'pending' AND stage IN ('SEAT','GROW')"):
        lint = json.loads(item["lint"] or "{}")
        extra = json.loads(item["extra"] or "{}")
        if lint.get("ok") and not extra.get("flag"):
            db.ex("UPDATE queue SET status = 'approved', decided_at = ? WHERE id = ?", (clock.iso(clock.now()), item["id"]))
            n += 1
    if n:
        log("info", "approved", f"Founder batch-approved {n} clean SEAT/GROW message(s) after review.")
    deliver_due()
    return {"ok": True, "approved": n}


def withdraw(place_id: str, kinds: tuple[str, ...], reason: str) -> int:
    marks = ",".join("?" * len(kinds))
    rows = db.q(f"SELECT id FROM queue WHERE place_id = ? AND status IN ('pending','approved') AND kind IN ({marks})",
                (place_id, *kinds))
    for r in rows:
        db.ex("UPDATE queue SET status = 'withdrawn', decided_at = ? WHERE id = ?", (clock.iso(clock.now()), r["id"]))
    if rows:
        log("info", "cancelled", f"Withdrew {len(rows)} queued message(s): {reason}.", place_id)
    return len(rows)


# ---------------------------------------------------------------- dispatch (mock)
def still_relevant(item: dict) -> str | None:
    """Re-check at send time. Returns a reason to skip, or None."""
    if item["place_id"]:
        p = db.one("SELECT status FROM places WHERE place_id = ?", (item["place_id"],))
        if item["kind"].startswith("waiting_nudge") and p and p["status"] != "waiting":
            return "partner already joined"
        if item["kind"] == "plus_offer" and p and p["status"] == "plus":
            return "couple already on Plus"
    if item["user_id"] and item["channel"] in ("email", "push"):
        u = db.one("SELECT * FROM users WHERE user_id = ?", (item["user_id"],))
        if not u or pick_channel(u, item["channel"]) != item["channel"]:
            return "consent withdrawn"
    return None


def deliver_due() -> int:
    now = clock.now()
    sent = 0
    for item in db.q("SELECT * FROM queue WHERE status = 'approved' ORDER BY send_at"):
        if clock.parse(item["send_at"]) > now:
            continue
        reason = still_relevant(item)
        if reason:
            db.ex("UPDATE queue SET status = 'withdrawn' WHERE id = ?", (item["id"],))
            log("info", "cancelled", f"Did not send #{item['id']}: {reason}.", item["place_id"])
            continue
        OUTBOX.parent.mkdir(parents=True, exist_ok=True)
        with OUTBOX.open("a", encoding="utf-8") as f:
            f.write(db.dumps({"at": clock.iso(now), "id": item["id"], "channel": item["channel"],
                              "to": item["user_id"], "title": item["title"], "body": item["body"]}) + "\n")
        db.ex("UPDATE queue SET status = 'sent' WHERE id = ?", (item["id"],))
        where = "copied for the founder to post by hand" if item["stage"] == "FIND" else f"via {item['channel']} (mock)"
        log("info", "sent", f"#{item['id']} {item['kind']} sent {where}.", item["place_id"])
        sent += 1
    return sent
