"""The worker: runs due jobs, then sends approved messages that are due. Call tick() every minute."""
from __future__ import annotations

import json
import threading
import time

from . import clock, db, events, grow, pipeline, privacy, seat
from .clock import log

JOBS = {
    "waiting_nudge_6h": seat.job_waiting_nudge,
    "waiting_nudge_24h": seat.job_waiting_nudge,
    "waiting_nudge_48h": seat.job_waiting_nudge,
    "ritual_first_letter": seat.job_ritual,
    "ritual_movie_live": seat.job_ritual,
    "ritual_fire": seat.job_ritual,
    "ritual_async_plan": seat.job_ritual,
    "ritual_async_voice": seat.job_ritual,
    "ritual_async_doodle": seat.job_ritual,
    "ritual_week_one": seat.job_ritual,
    "ritual_movie_two": seat.job_ritual,
    "ritual_async_week2": seat.job_ritual,
    "ritual_streak_save": seat.job_ritual,
    "referral": grow.job_referral,
    # simulator: a future event that "arrives" when the clock reaches it
    "sim_event": lambda job: events.ingest(json.loads(job["data"])),
}

_tick_lock = threading.Lock()


def tick() -> dict:
    with _tick_lock:
        now = clock.iso(clock.now())
        ran = 0
        for job in db.q("SELECT * FROM jobs WHERE status = 'pending' AND due_at <= ? ORDER BY due_at", (now,)):
            # claim first: a job can never run twice, even if two workers overlap
            claimed = db.ex("UPDATE jobs SET status = 'done' WHERE id = ? AND status = 'pending'", (job["id"],))
            if not claimed:
                continue
            fn = JOBS.get(job["kind"])
            try:
                fn and fn(job)
                ran += 1
            except Exception as e:  # one bad job never stops the machine
                log("error", "job_error", f"{job['kind']} failed: {type(e).__name__}: {e}", job["place_id"])
        sent = pipeline.deliver_due()
        privacy.purge_old()
        return {"jobs_run": ran, "sent": sent}


def run_forever(interval_s: float = 30.0) -> threading.Thread:
    def loop():
        while True:
            try:
                tick()
            except Exception as e:
                log("error", "worker", f"tick failed: {e}")
            time.sleep(interval_s)
    t = threading.Thread(target=loop, daemon=True, name="soultied-worker")
    t.start()
    return t
