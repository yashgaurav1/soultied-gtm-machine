"""SQLite storage: one file, no server. Holds only mock IDs and the minimum state."""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from . import config

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_key TEXT UNIQUE NOT NULL,      -- idempotency key
  event TEXT NOT NULL, at TEXT NOT NULL, place_id TEXT, user_id TEXT,
  payload TEXT NOT NULL, received_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS places (
  place_id TEXT PRIMARY KEY,
  owner_id TEXT, partner_id TEXT,
  status TEXT NOT NULL DEFAULT 'waiting',   -- waiting | seated | quiet | plus
  source TEXT, channel TEXT, country TEXT,
  created_at TEXT, invite_shared_at TEXT, seated_at TEXT, plus_at TEXT,
  plan_mode TEXT,                           -- live | async
  wk2_both_back INTEGER DEFAULT 0,
  holdout INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS users (
  user_id TEXT PRIMARY KEY, place_id TEXT, role TEXT,
  country TEXT, timezone TEXT, consent_email INTEGER, consent_push INTEGER,
  active_hours TEXT
);
CREATE TABLE IF NOT EXISTS activity (
  place_id TEXT, user_id TEXT, day TEXT, kind TEXT,
  PRIMARY KEY (place_id, user_id, day, kind)
);
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_key TEXT UNIQUE NOT NULL,             -- prevents double-scheduling
  kind TEXT NOT NULL, place_id TEXT, user_id TEXT,
  due_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',  -- pending|done|cancelled
  data TEXT
);
CREATE TABLE IF NOT EXISTS queue (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  stage TEXT, kind TEXT, place_id TEXT, user_id TEXT,
  channel TEXT, recipient_local TEXT, send_at TEXT,
  title TEXT, body TEXT, why TEXT, lint TEXT, origin TEXT,
  status TEXT NOT NULL DEFAULT 'pending',   -- pending|approved|rejected|sent
  created_at TEXT, decided_at TEXT, edited INTEGER DEFAULT 0, extra TEXT
);
CREATE TABLE IF NOT EXISTS signals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  signal_key TEXT UNIQUE, source TEXT, url TEXT, community TEXT,
  title TEXT, text TEXT, posted_at TEXT, score INTEGER, moment TEXT,
  route TEXT, reason TEXT, fetched_at TEXT
);
CREATE TABLE IF NOT EXISTS log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT, level TEXT, tag TEXT, place_id TEXT, message TEXT
);
CREATE TABLE IF NOT EXISTS llm_usage (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, provider TEXT, purpose TEXT,
  tokens_in INTEGER, tokens_out INTEGER, cost_inr REAL, ok INTEGER
);
CREATE TABLE IF NOT EXISTS clock (id INTEGER PRIMARY KEY CHECK (id = 1), offset_s REAL);
"""

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None


def connect(path: Path | None = None) -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            p = Path(path or config.DB_PATH)
            p.parent.mkdir(parents=True, exist_ok=True)
            _conn = sqlite3.connect(str(p), check_same_thread=False, isolation_level=None)
            _conn.row_factory = sqlite3.Row
            _conn.execute("PRAGMA journal_mode=WAL")
            _conn.executescript(_SCHEMA)
            _migrate(_conn)
        return _conn


def _migrate(c: sqlite3.Connection) -> None:
    """Add columns that newer versions need to a database made by an older version."""
    cols = {r[1] for r in c.execute("PRAGMA table_info(places)")}
    if "holdout" not in cols:
        c.execute("ALTER TABLE places ADD COLUMN holdout INTEGER DEFAULT 0")


def use(path: str | Path) -> None:
    """Point the app at a different database file (tests use ':memory:')."""
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn = None
        if str(path) == ":memory:":
            _conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
            _conn.row_factory = sqlite3.Row
            _conn.executescript(_SCHEMA)
        else:
            connect(Path(path))


def q(sql: str, args: tuple | list = ()) -> list[dict[str, Any]]:
    with _lock:
        cur = connect().execute(sql, args)
        return [dict(r) for r in cur.fetchall()]


def one(sql: str, args: tuple | list = ()) -> dict[str, Any] | None:
    rows = q(sql, args)
    return rows[0] if rows else None


def ex(sql: str, args: tuple | list = ()) -> int:
    """INSERT -> new row id (0 if ignored); UPDATE/DELETE -> rows changed."""
    with _lock:
        cur = connect().execute(sql, args)
        if sql.lstrip().upper().startswith("INSERT"):
            return cur.lastrowid if cur.rowcount > 0 else 0
        return cur.rowcount


def reset() -> None:
    with _lock:
        c = connect()
        for t in ("events", "places", "users", "activity", "jobs", "queue", "signals",
                  "log", "llm_usage", "clock"):
            c.execute(f"DELETE FROM {t}")


def dumps(o: Any) -> str:
    return json.dumps(o, ensure_ascii=False, default=str)
