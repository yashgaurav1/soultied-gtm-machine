"""Event simulator & replay: realistic mock couples across IN / US / UK / CA, plus the four
failure scenarios the demo shows on purpose. Every ID is a mock ID; no real person is in here.

All events use the Starter Pack shape exactly. Future events are queued as `sim_event` jobs and
"arrive" when the clock reaches them, so fast-forwarding the clock replays a real week.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from soultied import clock, db, events, find, llm, scheduler

YES = {"email": True, "push": True}
PUSH = {"email": False, "push": True}
EMAIL = {"email": True, "push": False}
NONE = {"email": False, "push": False}


def ev(event: str, at: datetime, place: str, user: str, country: str, tzname: str, source="reddit",
       channel="whatsapp", consent=YES, **extra) -> dict:
    e = {"event": event, "at": at.isoformat(timespec="seconds"), "place_id": place, "user_id": user,
         "country": country, "timezone": tzname, "source": source, "channel": channel, "consent": consent}
    e.update(extra)
    return e


def later(e: dict) -> None:
    """Queue an event to arrive at its own `at` time."""
    db.ex("INSERT OR IGNORE INTO jobs(job_key, kind, place_id, user_id, due_at, data) VALUES (?,?,?,?,?,?)",
          (f"sim:{e['event']}:{e['place_id']}:{e['user_id']}:{e['at']}", "sim_event", e["place_id"], e["user_id"],
           clock.iso(clock.parse(e["at"])), db.dumps(e)))


def send(e: dict) -> dict:
    return events.ingest(e)


# ------------------------------------------------------------------ normal flows
def seed() -> dict:
    n = clock.now().replace(microsecond=0)
    out = {}
    # 1 · Reddit LDR couple, Kolkata -> Toronto. Partner joins at +8h, after the first nudge.
    send(ev("signed_up", n, "plc_a1k9t0", "usr_a1", "IN", "Asia/Kolkata", "reddit", "whatsapp", YES))
    send(ev("place_created", n, "plc_a1k9t0", "usr_a1", "IN", "Asia/Kolkata", "reddit", "whatsapp", YES))
    send(ev("invite_shared", n + timedelta(minutes=3), "plc_a1k9t0", "usr_a1", "IN", "Asia/Kolkata", "reddit", "whatsapp", YES))
    later(ev("partner_joined", n + timedelta(hours=8), "plc_a1k9t0", "usr_a2", "CA", "America/Toronto", "reddit", "whatsapp", PUSH))
    # 2 · Watch-party search, Mumbai <-> New York. Joins in 20 minutes -> live weekend movie night.
    send(ev("place_created", n, "plc_b2m3ny", "usr_b1", "IN", "Asia/Kolkata", "search", "imessage", YES))
    later(ev("partner_joined", n + timedelta(minutes=20), "plc_b2m3ny", "usr_b2", "US", "America/New_York", "search", "imessage", YES))
    # 3 · Instagram, London <-> Bengaluru. Partner never joins: gets all three nudges.
    send(ev("place_created", n, "plc_c3ldn0", "usr_c1", "UK", "Europe/London", "instagram", "instagram", YES))
    # 4 · Product Hunt, Toronto <-> Chicago. Joins after 30h.
    send(ev("place_created", n, "plc_d4tor0", "usr_d1", "CA", "America/Toronto", "product_hunt", "email", EMAIL))
    later(ev("partner_joined", n + timedelta(hours=30), "plc_d4tor0", "usr_d2", "US", "America/Chicago", "product_hunt", "email", YES))
    # 8 · Control group (10% of rooms by a fixed hash): product only, no nudges, to measure lift.
    send(ev("place_created", n, "plc_h2ctl", "usr_h2", "IN", "Asia/Kolkata", "reddit", "whatsapp", YES))
    send(ev("place_created", n, "plc_h3ctl", "usr_h3", "US", "America/New_York", "search", "imessage", YES))
    later(ev("partner_joined", n + timedelta(hours=40), "plc_h3ctl", "usr_h3b", "UK", "Europe/London", "search", "imessage", YES))
    send(ev("place_created", n, "plc_h9ctl", "usr_h9", "UK", "Europe/London", "instagram", "instagram", YES))
    out["couples"] = 7
    out.update(story_grow())
    scheduler.tick()
    return out


def story_grow() -> dict:
    """Two couples already into their second week: activity, a streak, and a shared limit."""
    n = clock.now().replace(microsecond=0)
    # 5 · Chicago <-> London, 10 days in, both active daily, 4th movie night -> Plus offer in $.
    start = n - timedelta(days=10)
    send(ev("place_created", start, "plc_e5chi1", "usr_e1", "US", "America/Chicago", "direct", "imessage", YES))
    send(ev("partner_joined", start + timedelta(hours=1), "plc_e5chi1", "usr_e2", "UK", "Europe/London", "direct", "imessage", YES))
    for d in range(10):
        day = start + timedelta(days=d, hours=14)
        send(ev("letter_opened", day, "plc_e5chi1", "usr_e1", "US", "America/Chicago", "direct", "imessage", YES))
        send(ev("letter_opened", day + timedelta(hours=1), "plc_e5chi1", "usr_e2", "UK", "Europe/London", "direct", "imessage", YES))
    for d in (2, 5, 7, 9):
        send(ev("movie_night", start + timedelta(days=d, hours=15), "plc_e5chi1", "usr_e1", "US", "America/Chicago", "direct", "imessage", YES))
    send(ev("limit_reached", n - timedelta(minutes=5), "plc_e5chi1", "usr_e1", "US", "America/Chicago", "direct", "imessage", YES,
            detail={"limit": "movie_nights"}))
    # 6 · Delhi <-> Bengaluru, 5 days in, finished the free escape room -> Plus offer in ₹.
    s6 = n - timedelta(days=5)
    send(ev("place_created", s6, "plc_f6del0", "usr_f1", "IN", "Asia/Kolkata", "instagram", "whatsapp", YES))
    send(ev("partner_joined", s6 + timedelta(hours=2), "plc_f6del0", "usr_f2", "IN", "Asia/Kolkata", "instagram", "whatsapp", YES))
    for d in range(5):
        send(ev("letter_opened", s6 + timedelta(days=d, hours=15), "plc_f6del0", "usr_f1", "IN", "Asia/Kolkata", "instagram", "whatsapp", YES))
        send(ev("letter_opened", s6 + timedelta(days=d, hours=16), "plc_f6del0", "usr_f2", "IN", "Asia/Kolkata", "instagram", "whatsapp", YES))
    send(ev("limit_reached", n - timedelta(minutes=3), "plc_f6del0", "usr_f2", "IN", "Asia/Kolkata", "instagram", "whatsapp", YES,
            detail={"limit": "escape_room"}))
    # 7 · A lonely room hits a limit: no offer, by design.
    send(ev("place_created", n - timedelta(days=2), "plc_g7solo", "usr_g1", "US", "America/New_York", "search", "default", YES))
    send(ev("limit_reached", n - timedelta(minutes=1), "plc_g7solo", "usr_g1", "US", "America/New_York", "search", "default", YES,
            detail={"limit": "movie_nights"}))
    return {"grow_couples": 3}


# ------------------------------------------------------------------ the four failure scenarios
def scenario(k: int) -> dict:
    n = clock.now().replace(microsecond=0)
    if k == 1:   # consent off on both channels -> hard block, nothing drafted
        send(ev("place_created", n - timedelta(hours=6, minutes=1), "plc_x1nocn", "usr_x1", "IN", "Asia/Kolkata",
                "reddit", "whatsapp", NONE))
        r = scheduler.tick()
        return {"scenario": "consent_off", **r}
    if k == 2:   # duplicate + out-of-order webhooks -> one nudge, no double-send
        base = ev("place_created", n - timedelta(hours=6, minutes=2), "plc_x2dupe", "usr_x2", "UK", "Europe/London",
                  "search", "whatsapp", YES)
        inv = ev("invite_shared", n - timedelta(hours=6), "plc_x2dupe", "usr_x2", "UK", "Europe/London", "search", "whatsapp", YES)
        results = [send(base)["status"], send(dict(base))["status"], send(inv)["status"], send(dict(inv))["status"]]
        scheduler.tick()
        scheduler.tick()
        join = ev("partner_joined", n, "plc_x2dupe", "usr_x3", "CA", "America/Toronto", "search", "whatsapp", YES)
        results += [send(join)["status"], send(dict(join))["status"]]
        late = ev("invite_shared", n - timedelta(hours=1), "plc_x2dupe", "usr_x2", "UK", "Europe/London", "search", "whatsapp", YES)
        results.append(send(late)["status"])
        return {"scenario": "duplicates_out_of_order", "statuses": results}
    if k == 3:   # zero shared free time -> async rituals
        send(ev("place_created", n - timedelta(minutes=30), "plc_x3asyn", "usr_x4", "IN", "Asia/Kolkata", "reddit",
                "whatsapp", YES, active_hours="19:00-23:00"))
        r = send(ev("partner_joined", n, "plc_x3asyn", "usr_x5", "US", "America/Los_Angeles", "reddit", "whatsapp", YES,
                    active_hours="19:00-23:00"))
        scheduler.tick()
        return {"scenario": "async_switch", "result": r.get("result")}
    if k == 4:   # AI goes off-brand twice, then times out -> linter + fallback + flag
        scheduler.tick()            # flush anything else due, so the faults hit this draft
        llm.FAULTS[:] = ["hype", "jargon"]
        send(ev("place_created", n - timedelta(hours=6, minutes=3), "plc_x4lint", "usr_x6", "US", "America/New_York",
                "instagram", "imessage", YES))
        scheduler.tick()
        llm.FAULTS[:] = ["timeout"]
        send(ev("place_created", n - timedelta(hours=6, minutes=4), "plc_x5time", "usr_x7", "CA", "America/Toronto",
                "direct", "email", PUSH))
        scheduler.tick()
        llm.FAULTS.clear()
        return {"scenario": "llm_offbrand_and_timeout"}
    raise ValueError("scenario must be 1-4")


def week_two() -> dict:
    """Replay a couple through week 2: one partner keeps showing up, the other goes quiet."""
    n = clock.now().replace(microsecond=0)
    pid = "plc_w2ldn0"
    send(ev("place_created", n - timedelta(minutes=40), pid, "usr_w1", "UK", "Europe/London", "reddit", "whatsapp", YES))
    send(ev("partner_joined", n - timedelta(minutes=30), pid, "usr_w2", "IN", "Asia/Kolkata", "reddit", "whatsapp", YES))
    for day in range(1, 9):   # both show up for 3 days, then only one keeps coming
        clock.advance_ticking(24, step_min=60)
        t = clock.now()
        send(ev("letter_opened", t, pid, "usr_w1", "UK", "Europe/London", "reddit", "whatsapp", YES))
        if day <= 3:
            send(ev("letter_opened", t + timedelta(minutes=30), pid, "usr_w2", "IN", "Asia/Kolkata", "reddit", "whatsapp", YES))
    clock.advance_ticking(12, step_min=60)
    return {"scenario": "week_two", "place": pid}


def find_demo() -> dict:
    res = find.load_fixtures()
    find.make_carousel("second_seat")
    find.make_carousel("two_clocks")
    return {"signals": len(res), "routes": [r.get("status") for r in res]}


def full_demo() -> dict:
    out = {"seed": seed()}
    for k in (1, 2, 3, 4):
        out[f"s{k}"] = scenario(k)
    out["find"] = find_demo()
    return out
