"""Webhook / event router for the Starter Pack event shape (case PDF p.11).

    {"event": "invite_shared", "at": "2026-11-27T21:14:05+05:30", "place_id": "plc_7f3a91",
     "user_id": "usr_20c4e8", "country": "IN", "timezone": "Asia/Kolkata",
     "source": "reddit", "channel": "whatsapp", "consent": {"email": true, "push": false}}

Optional extras we accept (ignored if absent): "event_id" (idempotency key from the sender),
"detail" (e.g. {"limit": "movie_nights"}), "active_hours" (e.g. "19:00-23:00", which the product
would derive from when a person usually visits).
"""
from __future__ import annotations

import hashlib
import sqlite3
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import clock, db
from .clock import log

EVENTS = {"signed_up", "place_created", "invite_shared", "partner_joined", "letter_opened",
          "movie_night", "limit_reached", "plus_started", "went_quiet"}
REQUIRED = ("event", "at", "place_id", "user_id", "country", "timezone", "consent")


class BadEvent(ValueError):
    pass


def validate(e: dict) -> dict:
    missing = [k for k in REQUIRED if k not in e]
    if missing:
        raise BadEvent(f"missing fields: {', '.join(missing)}")
    if e["event"] not in EVENTS:
        raise BadEvent(f"unknown event '{e['event']}'")
    try:
        clock.parse(e["at"])
    except ValueError as ex:
        raise BadEvent(f"bad timestamp '{e['at']}'") from ex
    try:
        ZoneInfo(e["timezone"])
    except (ZoneInfoNotFoundError, ValueError) as ex:
        raise BadEvent(f"unknown timezone '{e['timezone']}'") from ex
    c = e["consent"]
    if not isinstance(c, dict) or not all(isinstance(c.get(k, False), bool) for k in ("email", "push")):
        raise BadEvent("consent must be {email: bool, push: bool}")
    e.setdefault("source", "direct")
    e.setdefault("channel", "default")
    return e


def event_key(e: dict) -> str:
    if e.get("event_id"):
        return str(e["event_id"])
    raw = f"{e['event']}|{e['place_id']}|{e['user_id']}|{clock.iso(clock.parse(e['at']))}"
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def ingest(e: dict) -> dict:
    """Validate, de-duplicate, store, then route. Safe to call twice with the same event."""
    try:
        e = validate(dict(e))
    except BadEvent as ex:
        log("warn", "bad_event", f"Rejected event: {ex}.", e.get("place_id"))
        return {"ok": False, "status": "rejected", "error": str(ex)}
    key = event_key(e)
    try:
        db.ex("INSERT INTO events(event_key, event, at, place_id, user_id, payload, received_at) VALUES (?,?,?,?,?,?,?)",
              (key, e["event"], clock.iso(clock.parse(e["at"])), e["place_id"], e["user_id"], db.dumps(e),
               clock.iso(clock.now())))
    except sqlite3.IntegrityError:
        log("info", "duplicate", f"Duplicate {e['event']} ({key}) ignored; nothing re-sent.", e["place_id"])
        return {"ok": True, "status": "duplicate", "key": key}

    upsert_user(e)
    log("info", "event", f"{e['event']} from {e['user_id']} ({e['country']}, {e['timezone']}, via {e['source']}).",
        e["place_id"])
    from . import grow, seat  # local import avoids cycles
    handler = {**seat.HANDLERS, **grow.HANDLERS}.get(e["event"])
    result = handler(e) if handler else None
    return {"ok": True, "status": "processed", "key": key, "result": result}


def upsert_user(e: dict) -> None:
    c = e["consent"]
    db.ex("""INSERT INTO users(user_id, place_id, role, country, timezone, consent_email, consent_push, active_hours)
             VALUES (?,?,?,?,?,?,?,?)
             ON CONFLICT(user_id) DO UPDATE SET place_id = excluded.place_id, country = excluded.country,
               timezone = excluded.timezone, consent_email = excluded.consent_email,
               consent_push = excluded.consent_push,
               active_hours = COALESCE(excluded.active_hours, users.active_hours)""",
          (e["user_id"], e["place_id"], None, e["country"], e["timezone"], int(bool(c.get("email"))),
           int(bool(c.get("push"))), e.get("active_hours")))
