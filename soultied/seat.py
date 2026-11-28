"""Stage 2 · SEAT. From `place_created` to both partners back in week 2.

Two jobs:
1. Waiting room: help the person who built the room get their person in
   (warm invite preview + T+6h / T+24h / T+48h nudges to the builder, stopped
   the moment `partner_joined` arrives).
2. First week: a ritual plan timed to when BOTH are free, or an async plan when
   their clocks barely meet.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta

from . import clock, config, db, pipeline, templates as T, tz
from .clock import log

SOURCE_ALIASES = {"reddit": "reddit", "search": "search", "google": "search", "seo": "search",
                  "instagram": "instagram", "ig": "instagram", "product_hunt": "product_hunt",
                  "producthunt": "product_hunt", "directory": "product_hunt", "directories": "product_hunt",
                  "direct": "direct", "wom": "direct", "word_of_mouth": "direct", "referral": "direct"}


def norm_source(s: str | None) -> str:
    return SOURCE_ALIASES.get((s or "direct").lower(), "direct")


def in_holdout(pid: str) -> bool:
    """Deterministic 10% control group (HOLDOUT_PCT): same answer every time for the same room."""
    return int(hashlib.sha1(pid.encode()).hexdigest(), 16) % 100 < config.HOLDOUT_PCT


def place(pid: str) -> dict | None:
    return db.one("SELECT * FROM places WHERE place_id = ?", (pid,))


def user(uid: str | None) -> dict | None:
    return db.one("SELECT * FROM users WHERE user_id = ?", (uid,)) if uid else None


def schedule(kind: str, place_id: str, user_id: str | None, due: datetime, data: dict | None = None,
             key_suffix: str = "") -> bool:
    key = f"{place_id}:{kind}:{user_id or '-'}{key_suffix}"
    n = db.ex("INSERT OR IGNORE INTO jobs(job_key, kind, place_id, user_id, due_at, data) VALUES (?,?,?,?,?,?)",
              (key, kind, place_id, user_id, clock.iso(due), db.dumps(data or {})))
    return bool(n)


def cancel_jobs(place_id: str, prefix: str, reason: str) -> int:
    rows = db.q("SELECT id FROM jobs WHERE place_id = ? AND status = 'pending' AND kind LIKE ?", (place_id, prefix + "%"))
    for r in rows:
        db.ex("UPDATE jobs SET status = 'cancelled' WHERE id = ?", (r["id"],))
    if rows:
        log("info", "cancelled", f"Stopped {len(rows)} scheduled nudge(s): {reason}.", place_id)
    return len(rows)


# ---------------------------------------------------------------- event handlers
def on_signed_up(e: dict) -> None:
    return None


def on_place_created(e: dict) -> dict:
    pid, at = e["place_id"], clock.parse(e["at"])
    p = place(pid)
    src = norm_source(e.get("source"))
    if p and p["status"] != "waiting":
        db.ex("UPDATE places SET owner_id = COALESCE(owner_id, ?), source = ?, channel = ?, country = ?, created_at = ? "
              "WHERE place_id = ?", (e["user_id"], src, e.get("channel"), e["country"], clock.iso(at), pid))
        log("info", "out_of_order", "place_created arrived after partner_joined: no waiting-room nudges needed.", pid)
        return {"nudges": 0}
    if not p:
        db.ex("INSERT INTO places(place_id, owner_id, status, source, channel, country, created_at, holdout) "
              "VALUES (?,?,?,?,?,?,?,?)",
              (pid, e["user_id"], "waiting", src, e.get("channel"), e["country"], clock.iso(at), int(in_holdout(pid))))
    db.ex("UPDATE users SET role = 'owner' WHERE user_id = ?", (e["user_id"],))

    # Warm invite preview (shown on the join link, contacts nobody) + a share message for the builder.
    link = f"soultied.app/j/{pid[-6:]}"
    share = T.SHARE_TEXT.get((e.get("channel") or "default").lower(), T.SHARE_TEXT["default"]).format(link=link)
    d = pipeline.draft(T.INVITE_PREVIEW[src], "", "invite", e["country"], use_ai=False)
    pipeline.enqueue("SEAT", "invite_preview", "Invite preview (join page)", d,
                     f"Built from '{src}' source: the preview leads with what brought them here. "
                     f"Pre-approved template, contacts nobody.", place_id=pid, user=user(e["user_id"]),
                     channel="join_page", status="auto", extra={"share_text": share, "source": src})

    if in_holdout(pid):
        log("info", "holdout", f"Control group ({config.HOLDOUT_PCT}% of rooms): product only, no nudges or rituals, "
                               f"so we can measure the lift the machine causes.", pid)
        return {"nudges": 0, "holdout": True}
    n = 0
    for h in config.WAITING_ROOM_NUDGES_H:
        n += schedule(f"waiting_nudge_{h}h", pid, e["user_id"], at + timedelta(hours=h), {"hours": h, "share": share})
    log("info", "scheduled", f"Waiting room open: {n} nudges scheduled at +6h, +24h, +48h (stop on partner_joined).", pid)
    return {"nudges": n}


def on_invite_shared(e: dict) -> None:
    pid = e["place_id"]
    p = place(pid)
    if not p:
        db.ex("INSERT INTO places(place_id, owner_id, status, source, channel, country) VALUES (?,?,?,?,?,?)",
              (pid, e["user_id"], "waiting", norm_source(e.get("source")), e.get("channel"), e["country"]))
    elif p["status"] != "waiting":
        log("info", "out_of_order", "invite_shared arrived after the partner joined: ignored.", pid)
        return
    db.ex("UPDATE places SET invite_shared_at = ?, channel = ? WHERE place_id = ?", (e["at"], e.get("channel"), pid))


def on_partner_joined(e: dict) -> dict:
    pid, at = e["place_id"], clock.parse(e["at"])
    p = place(pid)
    if not p:
        db.ex("INSERT INTO places(place_id, status, source, country) VALUES (?,?,?,?)",
              (pid, "waiting", norm_source(e.get("source")), e["country"]))
        log("info", "out_of_order", "partner_joined arrived before place_created: room created from this event.", pid)
        p = place(pid)
    if p["status"] != "waiting":
        log("info", "duplicate", "Second seat already taken: nothing re-planned.", pid)
        return {"planned": False}
    db.ex("UPDATE places SET partner_id = ?, status = 'seated', seated_at = ? WHERE place_id = ?",
          (e["user_id"], clock.iso(at), pid))
    db.ex("UPDATE users SET role = 'partner' WHERE user_id = ?", (e["user_id"],))
    cancel_jobs(pid, "waiting_nudge", "the second seat is taken")
    pipeline.withdraw(pid, ("waiting_nudge_6h", "waiting_nudge_24h", "waiting_nudge_48h"), "partner joined")
    return plan_first_week(pid, at)


def plan_first_week(pid: str, start: datetime) -> dict:
    p = place(pid)
    a, b = user(p["owner_id"]), user(p["partner_id"])
    people = [u for u in (a, b) if u]
    if p.get("holdout"):
        log("info", "holdout", "Control group: partner joined; no first-week plan (measuring the lift).", pid)
        return {"planned": False, "holdout": True}
    if clock.now() - start > timedelta(hours=48):
        log("info", "skipped", "Joined over 48h ago (replayed history): no first-week plan.", pid)
        return {"planned": False}
    start = max(start, clock.now())
    if len(people) == 2:
        plan = tz.plan_mode(a["timezone"], b["timezone"], start, a.get("active_hours"), b.get("active_hours"))
    else:
        only = people[0]
        plan = tz.plan_mode(only["timezone"], only["timezone"], start, only.get("active_hours"), only.get("active_hours"))
    mode = plan["mode"]
    db.ex("UPDATE places SET plan_mode = ? WHERE place_id = ?", (mode, pid))
    shared_h = plan["shared_minutes_week"] / 60

    if mode == "live":
        # give at least a day's notice for the first movie night when the week allows it
        movie = tz.first_slot(plan["windows"], config.MOVIE_NIGHT_MIN, start + timedelta(hours=24)) or plan["movie_slot"]
        labels = " / ".join(dict.fromkeys(f"{tz.label(movie, u['timezone'])} in {tz.city(u['timezone'])}" for u in people))
        log("info", "scheduled",
            f"Two clocks: {shared_h:.1f}h of shared free time this week. First movie night: {labels}.", pid)
        letter_at = plan["live_slot"] if plan["live_slot"] and plan["live_slot"] - start < timedelta(hours=36) else None
        for u in people:
            first = letter_at or tz.deliver_at(start + timedelta(hours=1), u["timezone"])
            schedule("ritual_first_letter", pid, u["user_id"], first - timedelta(minutes=5), {"ritual": "first_letter"})
            announce = tz.deliver_at(max(start + timedelta(hours=20), movie - timedelta(hours=26)), u["timezone"])
            if announce > movie - timedelta(hours=3):
                announce = tz.deliver_at(start + timedelta(hours=1), u["timezone"])
            schedule("ritual_movie_live", pid, u["user_id"], announce, {"ritual": "movie_live", "slot": clock.iso(movie)})
            day3 = tz.first_slot(plan["windows"], config.LIVE_RITUAL_MIN, start + timedelta(days=2)) or \
                tz.deliver_at(start + timedelta(days=2, hours=10), u["timezone"])
            schedule("ritual_fire", pid, u["user_id"], day3, {"ritual": "fire"})
        # week-2 bridge: a one-week note on day 7, then movie night two in week 2's shared free time
        wk2 = tz.shared_windows(people[0]["timezone"], people[-1]["timezone"], start + timedelta(days=6, hours=12), 8,
                                people[0].get("active_hours"), people[-1].get("active_hours"))
        day7 = tz.first_slot(wk2, config.LIVE_RITUAL_MIN, start + timedelta(days=7))
        movie2 = tz.first_slot(wk2, config.MOVIE_NIGHT_MIN, start + timedelta(days=8, hours=12))
        for u in people:
            schedule("ritual_week_one", pid, u["user_id"],
                     day7 or tz.deliver_at(start + timedelta(days=7), u["timezone"]), {"ritual": "week_one"})
            if movie2:
                schedule("ritual_movie_two", pid, u["user_id"],
                         tz.deliver_at(max(start + timedelta(days=8), movie2 - timedelta(hours=26)), u["timezone"]),
                         {"ritual": "movie_two", "slot": clock.iso(movie2)})
        log("info", "scheduled", "Week-2 bridge set: one-week note on day 7"
            + (f", movie night two {tz.label(movie2, people[0]['timezone'])} in {tz.city(people[0]['timezone'])}" if movie2 else "")
            + "; streak-save if only one partner shows up.", pid)
        return {"planned": True, "mode": mode, "movie_slot": clock.iso(movie), "shared_hours": round(shared_h, 1)}

    log("warn", "async_switch",
        f"Two clocks barely meet ({plan['shared_minutes_week']} min shared free time this week, under "
        f"{config.MOVIE_NIGHT_MIN} min needed): switched from live movie night to async rituals "
        f"(daily letter + voice note + wall doodle).", pid)
    for u in people:
        schedule("ritual_async_plan", pid, u["user_id"], tz.deliver_at(start + timedelta(hours=1), u["timezone"]),
                 {"ritual": "async_plan"})
        schedule("ritual_async_voice", pid, u["user_id"],
                 tz.deliver_at(start + timedelta(days=1, hours=2), u["timezone"]), {"ritual": "async_voice"})
        schedule("ritual_async_doodle", pid, u["user_id"],
                 tz.deliver_at(start + timedelta(days=3, hours=2), u["timezone"]), {"ritual": "async_doodle"})
        schedule("ritual_week_one", pid, u["user_id"],
                 tz.deliver_at(start + timedelta(days=7, hours=2), u["timezone"]), {"ritual": "week_one"})
        schedule("ritual_async_week2", pid, u["user_id"],
                 tz.deliver_at(start + timedelta(days=9, hours=2), u["timezone"]), {"ritual": "async_week2"})
    return {"planned": True, "mode": mode, "shared_minutes": plan["shared_minutes_week"]}


def record_activity(e: dict) -> None:
    day = clock.parse(e["at"]).date().isoformat()
    db.ex("INSERT OR IGNORE INTO activity(place_id, user_id, day, kind) VALUES (?,?,?,?)",
          (e["place_id"], e["user_id"], day, e["event"]))
    p = place(e["place_id"])
    if not p or not p["seated_at"] or not p["partner_id"]:
        return
    seated = clock.parse(p["seated_at"])
    lo, hi = (seated + timedelta(days=7)).date().isoformat(), (seated + timedelta(days=14)).date().isoformat()
    who = db.q("SELECT DISTINCT user_id FROM activity WHERE place_id = ? AND day >= ? AND day < ?", (p["place_id"], lo, hi))
    if not p["wk2_both_back"] and len(who) >= 2:
        db.ex("UPDATE places SET wk2_both_back = 1 WHERE place_id = ?", (p["place_id"],))
        log("info", "milestone", "Both partners came back in week 2: a habit is forming.", p["place_id"])
    at = clock.parse(e["at"])
    age = at - seated
    if not p.get("holdout") and timedelta(days=2) <= age <= timedelta(days=14) and clock.now() - at < timedelta(hours=12):
        other_id = p["partner_id"] if e["user_id"] == p["owner_id"] else p["owner_id"]
        other = user(other_id)
        prior = db.q("SELECT due_at FROM jobs WHERE place_id = ? AND user_id = ? AND kind = 'ritual_streak_save'",
                     (p["place_id"], other_id))
        recent = any(at - clock.parse(j["due_at"]) < timedelta(hours=60) for j in prior)
        if other and len(prior) < 2 and not recent and not db.one(
                "SELECT 1 FROM activity WHERE place_id = ? AND user_id = ? AND day = ?", (p["place_id"], other_id, day)):
            schedule("ritual_streak_save", p["place_id"], other_id,
                     tz.deliver_at(at + timedelta(hours=4), other["timezone"]),
                     {"ritual": "streak_save", "day": day}, key_suffix=":" + day)
    from . import grow
    grow.check_streak(p, at)


def fire_streak(pid: str, upto: datetime) -> int:
    days = {}
    for r in db.q("SELECT user_id, day FROM activity WHERE place_id = ?", (pid,)):
        days.setdefault(r["day"], set()).add(r["user_id"])
    streak, d = 0, upto.date()
    while len(days.get(d.isoformat(), ())) >= 2:
        streak += 1
        d -= timedelta(days=1)
    return streak


HANDLERS = {
    "signed_up": on_signed_up,
    "place_created": on_place_created,
    "invite_shared": on_invite_shared,
    "partner_joined": on_partner_joined,
    "letter_opened": record_activity,
    "movie_night": record_activity,
}


# ---------------------------------------------------------------- jobs
def job_waiting_nudge(job: dict) -> None:
    pid = job["place_id"]
    p = place(pid)
    data = json.loads(job["data"] or "{}")
    h = data.get("hours", 6)
    if not p or p["status"] != "waiting":
        log("info", "cancelled", f"+{h}h nudge skipped: partner already joined.", pid)
        return
    if clock.now() - clock.parse(job["due_at"]) > timedelta(hours=12):
        log("info", "skipped", f"+{h}h nudge is over 12h late (replayed history): skipped, a newer one covers it.", pid)
        return
    owner = user(p["owner_id"])
    wanted, title, base = T.WAITING_NUDGE[h]
    ch = pipeline.gate(owner, wanted, pid, f"+{h}h waiting-room nudge")
    if not ch:
        return
    base = base.format(source_tip=T.SOURCE_TIP.get(p["source"], ""), share=data.get("share", ""))
    if ch == "push" and len(base) > 160:
        base = T.WAITING_NUDGE[6][2]
    ctx = (f"source: {p['source']}; invite channel: {p['channel']}; hours waiting: {h}; "
           f"recipient: the person who built the room; country: {owner['country']}")
    d = pipeline.draft(base, ctx, ch if ch == "push" else "email", owner["country"], place_id=pid)
    send = pipeline.cap_send_time(owner["user_id"], owner["timezone"], tz.deliver_at(clock.now(), owner["timezone"]))
    pipeline.enqueue("SEAT", f"waiting_nudge_{h}h", title, d,
                     f"Second seat still empty {h}h after the room was built. Goes to the builder only "
                     f"(the invited partner hasn't consented to anything). Stops if partner_joined arrives.",
                     place_id=pid, user=owner, channel=ch, send_at=send)


def job_ritual(job: dict) -> None:
    pid = job["place_id"]
    p = place(pid)
    data = json.loads(job["data"] or "{}")
    r = data.get("ritual")
    if not p or p["status"] not in ("seated", "plus"):
        log("info", "cancelled", f"Ritual {r} skipped: room not active.", pid)
        return
    if p.get("holdout"):
        return
    if r == "streak_save" and db.one("SELECT 1 FROM activity WHERE place_id = ? AND user_id = ? AND day = ?",
                                     (pid, job["user_id"], data.get("day"))):
        return  # they already showed up: nothing to save
    u = user(job["user_id"])
    if r == "week_one":
        streak = fire_streak(pid, clock.now() - timedelta(days=1)) or fire_streak(pid, clock.now())
        r = "week_one" if streak >= 2 else "week_one_quiet"
    wanted, title, base = T.RITUAL[r]
    if "{streak}" in base:
        base = base.format(streak=streak)
    ch = pipeline.gate(u, wanted, pid, f"first-week ritual '{r}'")
    if not ch:
        return
    other = user(p["partner_id"] if u["user_id"] == p["owner_id"] else p["owner_id"])
    if r in ("movie_live", "movie_two"):
        slot = clock.parse(data["slot"])
        mine = tz.label(slot, u["timezone"])
        theirs = f" ({tz.label(slot, other['timezone'])} for them)" if other and other["timezone"] != u["timezone"] else ""
        base = base.format(local_time=f"{mine} your time{theirs}")
    elif "{local_time}" in base:
        base = base.format(local_time=tz.label(clock.parse(job["due_at"]), u["timezone"]))
    kind = "push" if ch == "push" else "email"
    if kind == "push" and len(base) > 160:
        base = base[:157].rsplit(" ", 1)[0] + "…"
    ctx = f"ritual: {r}; plan: {p['plan_mode']}; first two weeks together; both partners in the room"
    must = [tz.label(clock.parse(data["slot"]), u["timezone"])] if r in ("movie_live", "movie_two") else None
    d = pipeline.draft(base, ctx, kind, u["country"], place_id=pid, must_include=must)
    send = max(clock.parse(job["due_at"]), clock.now())
    send = tz.deliver_at(send, u["timezone"])
    why = {"first_letter": "First shared ritual, timed to a window when both are free.",
           "movie_live": "First movie night, picked from the overlap of both partners' free time.",
           "fire": "Day-3 check-in: the streak is when a habit starts.",
           "async_plan": "Their free time barely overlaps, so the week runs on things that don't need both online.",
           "week_one": "Week-2 bridge: day 7 is where half of couples drift (leak 2). A small marker of the streak so far.",
           "week_one_quiet": "Week-2 bridge: day 7 is where half of couples drift (leak 2). No streak to celebrate, so just an easy way back.",
           "movie_two": "Week-2 bridge: a second movie night in next week's shared free time, so the habit has a date.",
           "async_week2": "Week-2 bridge for two clocks that never meet: an async ritual they can keep up.",
           "streak_save": "Only one partner showed up today. One gentle nudge to the other, so the streak survives.",
           "async_voice": "Async ritual: a voice note waits for the other person's morning.",
           "async_doodle": "Async ritual: a doodle on the wall for when they next open the room."}[r]
    pipeline.enqueue("SEAT", f"ritual_{r}", title, d, why, place_id=pid, user=u, channel=ch, send_at=send,
                     extra={"plan_mode": p["plan_mode"]})
