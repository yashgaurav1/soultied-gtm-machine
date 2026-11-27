"""A clock the demo can fast-forward. Real time + a stored offset."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import db

UTC = timezone.utc


def now() -> datetime:
    row = db.one("SELECT offset_s FROM clock WHERE id = 1")
    off = row["offset_s"] if row else 0.0
    return datetime.now(UTC) + timedelta(seconds=off)


def set_now(dt: datetime) -> None:
    off = (dt - datetime.now(UTC)).total_seconds()
    db.ex("INSERT INTO clock(id, offset_s) VALUES (1, ?) "
          "ON CONFLICT(id) DO UPDATE SET offset_s = excluded.offset_s", (off,))


def advance(hours: float) -> datetime:
    set_now(now() + timedelta(hours=hours))
    return now()


def advance_ticking(hours: float, step_min: int = 15) -> dict:
    """Move the clock forward in small steps, running the worker at each step, like real time would."""
    from . import scheduler
    total = {"jobs_run": 0, "sent": 0}
    steps = max(1, int(hours * 60 // step_min))
    for _ in range(steps):
        set_now(now() + timedelta(minutes=step_min))
        r = scheduler.tick()
        total["jobs_run"] += r["jobs_run"]
        total["sent"] += r["sent"]
    return total


def parse(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat(timespec="seconds")


def log(level: str, tag: str, message: str, place_id: str | None = None) -> None:
    """Observable audit log. Tags: event, duplicate, privacy_skip, async_switch,
    lint_fail, lint_fallback, llm_timeout, scheduled, cancelled, queued, approved,
    rejected, sent, no_offer, signal, budget."""
    db.ex("INSERT INTO log(at, level, tag, place_id, message) VALUES (?,?,?,?,?)",
          (iso(now()), level, tag, place_id, message))
