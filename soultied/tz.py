"""Dual-timezone maths. Deterministic: no AI here.

Answers two questions:
1. When are BOTH partners free at the same time this week? (shared windows)
2. When can a message reach ONE person without waking them? (delivery time)
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from . import config

UTC = timezone.utc
Interval = tuple[datetime, datetime]


def _parse_hours(spec: str | None) -> list[tuple[int, int, int, int]] | None:
    """'19:00-23:00' or '07:00-08:30,19:00-23:00' -> [(19,0,23,0), ...]"""
    if not spec:
        return None
    out = []
    for part in spec.split(","):
        a, b = part.strip().split("-")
        ah, am = (int(x) for x in a.split(":"))
        bh, bm = (int(x) for x in b.split(":"))
        out.append((ah, am, bh, bm))
    return out


def free_windows_on(tz_name: str, d: date, active_hours: str | None = None) -> list[Interval]:
    tz = ZoneInfo(tz_name)
    spec = _parse_hours(active_hours)
    if spec is None:
        spec = config.DEFAULT_FREE["weekend" if d.weekday() >= 5 else "weekday"]
    out = []
    for ah, am, bh, bm in spec:
        start = datetime.combine(d, time(ah, am), tz)
        end = datetime.combine(d, time(bh, bm), tz) if (bh, bm) > (ah, am) else \
            datetime.combine(d + timedelta(days=1), time(bh, bm), tz)
        out.append((start.astimezone(UTC), end.astimezone(UTC)))
    return out


def free_windows(tz_name: str, start: datetime, days: int, active_hours: str | None = None) -> list[Interval]:
    tz = ZoneInfo(tz_name)
    first = start.astimezone(tz).date() - timedelta(days=1)
    wins: list[Interval] = []
    for i in range(days + 2):
        wins += free_windows_on(tz_name, first + timedelta(days=i), active_hours)
    end = start + timedelta(days=days)
    return [(max(a, start), min(b, end)) for a, b in wins if b > start and a < end]


def intersect(a: list[Interval], b: list[Interval]) -> list[Interval]:
    out = []
    for s1, e1 in a:
        for s2, e2 in b:
            s, e = max(s1, s2), min(e1, e2)
            if e > s:
                out.append((s, e))
    out.sort()
    merged: list[Interval] = []
    for s, e in out:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    return merged


def shared_windows(tz_a: str, tz_b: str, start: datetime, days: int = 7,
                   hours_a: str | None = None, hours_b: str | None = None) -> list[Interval]:
    return intersect(free_windows(tz_a, start, days, hours_a), free_windows(tz_b, start, days, hours_b))


def total_minutes(wins: list[Interval]) -> int:
    return int(sum((e - s).total_seconds() for s, e in wins) // 60)


def first_slot(wins: list[Interval], minutes: int, not_before: datetime | None = None) -> datetime | None:
    for s, e in wins:
        if not_before and e <= not_before:
            continue
        s = max(s, not_before) if not_before else s
        # round up to the next quarter hour, it reads kinder in a message
        q = (15 - s.minute % 15) % 15
        s = (s + timedelta(minutes=q)).replace(second=0, microsecond=0)
        if (e - s).total_seconds() >= minutes * 60:
            return s
    return None


def plan_mode(tz_a: str, tz_b: str, start: datetime, hours_a=None, hours_b=None) -> dict:
    wins = shared_windows(tz_a, tz_b, start, 7, hours_a, hours_b)
    movie = first_slot(wins, config.MOVIE_NIGHT_MIN, start)
    live = first_slot(wins, config.LIVE_RITUAL_MIN, start)
    return {
        "shared_minutes_week": total_minutes(wins),
        "windows": wins,
        "movie_slot": movie,
        "live_slot": live,
        "mode": "live" if movie else "async",
    }


def deliver_at(target: datetime, tz_name: str) -> datetime:
    """Move `target` forward until it lands outside the recipient's quiet hours."""
    tz = ZoneInfo(tz_name)
    local = target.astimezone(tz)
    if local.hour >= config.QUIET_START:
        local = (local + timedelta(days=1)).replace(hour=config.QUIET_END, minute=0, second=0, microsecond=0)
    elif local.hour < config.QUIET_END:
        local = local.replace(hour=config.QUIET_END, minute=0, second=0, microsecond=0)
    return local.astimezone(UTC)


def label(dt: datetime, tz_name: str) -> str:
    local = dt.astimezone(ZoneInfo(tz_name))
    h = local.strftime("%I").lstrip("0")
    return f"{local.strftime('%a')} {h}:{local.strftime('%M')} {local.strftime('%p')}"


def city(tz_name: str) -> str:
    return tz_name.split("/")[-1].replace("_", " ")
