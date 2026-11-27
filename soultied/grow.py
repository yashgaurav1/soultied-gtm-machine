"""Stage 3 · KEEP & GROW (live slice).

- limit_reached  -> a Plus offer anchored to the exact shared moment, priced by country.
- plus_started   -> withdraw any pending offers immediately.
- went_quiet     -> one gentle hello, never a sales pitch.
- 7-day fire streak -> a couple-to-couple invite (referral), to consented users only.
Offers go only to couples with BOTH seats filled and both active: a lonely room never gets a pitch.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from . import clock, config, db, pipeline, templates as T, tz
from .clock import log
from .seat import fire_streak, place, schedule, user

OFFER_COOLDOWN_DAYS = 14


def both_active(pid: str, at: datetime, days: int = 3) -> bool:
    since = (at - timedelta(days=days)).date().isoformat()
    who = db.q("SELECT DISTINCT user_id FROM activity WHERE place_id = ? AND day >= ?", (pid, since))
    return len(who) >= 2


def on_limit_reached(e: dict) -> dict:
    pid, at = e["place_id"], clock.parse(e["at"])
    limit = (e.get("detail") or {}).get("limit", "movie_nights")
    p = place(pid)
    if not p or p["status"] == "waiting" or not p["partner_id"]:
        log("info", "no_offer", "Limit reached in a room with an empty second seat: no Plus offer (it almost never converts).", pid)
        return {"offer": False, "reason": "empty seat"}
    if p["status"] == "plus":
        return {"offer": False, "reason": "already plus"}
    if not both_active(pid, at):
        log("info", "no_offer", "Only one partner active this week: no Plus offer; Plus is worth it only when both are here.", pid)
        return {"offer": False, "reason": "one active"}
    recent = db.one("SELECT created_at FROM queue WHERE place_id = ? AND kind = 'plus_offer' ORDER BY id DESC LIMIT 1", (pid,))
    if recent and clock.parse(recent["created_at"]) > clock.now() - timedelta(days=OFFER_COOLDOWN_DAYS):
        log("info", "no_offer", f"Plus offer already made in the last {OFFER_COOLDOWN_DAYS} days: not repeating.", pid)
        return {"offer": False, "reason": "cooldown"}
    u = user(e["user_id"])
    wanted, title, base = T.plus_offer(limit, u["country"])
    ch = pipeline.gate(u, wanted, pid, "Plus offer")
    if not ch:
        return {"offer": False, "reason": "no consent"}
    ctx = f"moment: {limit}; both partners active this week; country: {u['country']}"
    p_ = config.PRICING["IN" if u["country"] == "IN" else "GLOBAL"]
    must = ["One of you pays, you both get it", p_["monthly"].split(" ")[0], p_["yearly"].split(" ")[0]]
    d = pipeline.draft(base, ctx, ch if ch == "email" else "email", u["country"], place_id=pid, must_include=must)
    send = pipeline.cap_send_time(u["user_id"], u["timezone"], tz.deliver_at(clock.now(), u["timezone"]))
    pipeline.enqueue("GROW", "plus_offer", title, d,
                     f"Both partners active and they just hit a shared limit ({limit.replace('_', ' ')}). "
                     f"Price localised for {u['country']} by code, not AI.", place_id=pid, user=u, channel=ch, send_at=send,
                     extra={"limit": limit})
    return {"offer": True}


def on_plus_started(e: dict) -> None:
    pid = e["place_id"]
    db.ex("UPDATE places SET status = 'plus', plus_at = ? WHERE place_id = ?", (e["at"], pid))
    pipeline.withdraw(pid, ("plus_offer",), "couple started Plus")
    log("info", "milestone", "Plus started: one paid, both get it.", pid)


def on_went_quiet(e: dict) -> None:
    pid = e["place_id"]
    p = place(pid)
    if not p or not p["partner_id"]:
        return
    recent = db.one("SELECT created_at FROM queue WHERE place_id = ? AND kind = 'win_back' ORDER BY id DESC LIMIT 1", (pid,))
    if recent and clock.parse(recent["created_at"]) > clock.now() - timedelta(days=14):
        log("info", "no_offer", "Quiet-week hello already sent in the last 14 days: leaving them be.", pid)
        return
    for uid in (p["owner_id"], p["partner_id"]):
        u = user(uid)
        wanted, title, base = T.WIN_BACK
        ch = pipeline.gate(u, wanted, pid, "quiet-week hello")
        if not ch:
            continue
        d = pipeline.draft(base, "went quiet for 7 days; gentle, no selling", "push", u["country"], place_id=pid)
        pipeline.enqueue("GROW", "win_back", title, d, "Neither partner has visited for 7 days. One soft hello, no pitch.",
                         place_id=pid, user=u, channel=ch,
                         send_at=pipeline.cap_send_time(uid, u["timezone"], tz.deliver_at(clock.now(), u["timezone"])))


def check_streak(p: dict, at: datetime) -> None:
    if fire_streak(p["place_id"], at) >= 7:
        for uid in (p["owner_id"], p["partner_id"]):
            if uid and schedule("referral", p["place_id"], uid, tz.deliver_at(clock.now(), user(uid)["timezone"]), {}):
                log("info", "scheduled", "7-day fire streak: couple-to-couple invite scheduled.", p["place_id"])


def job_referral(job: dict) -> None:
    pid = job["place_id"]
    u = user(job["user_id"])
    wanted, title, base = T.REFERRAL
    ch = pipeline.gate(u, wanted, pid, "couple-to-couple invite")
    if not ch:
        return
    d = pipeline.draft(base, "positive 7-day streak; invite another couple", "email", u["country"], place_id=pid)
    pipeline.enqueue("GROW", "referral", title, d, "Happy couples know couples: sent after a 7-day streak, never to strangers.",
                     place_id=pid, user=u, channel=ch,
                     send_at=pipeline.cap_send_time(u["user_id"], u["timezone"], tz.deliver_at(clock.now(), u["timezone"])))


HANDLERS = {"limit_reached": on_limit_reached, "plus_started": on_plus_started, "went_quiet": on_went_quiet}
