#!/usr/bin/env python3
"""Soultied GTM machine. One command for everything. Python 3.10+, no packages to install.

  python run.py              start the dashboard + worker (http://127.0.0.1:8787)
  python run.py demo         reset, seed couples, run all 4 failure scenarios + FIND, then serve
  python run.py simulate     seed + scenarios without the server, print a summary
  python run.py test         run the test suite
  python run.py live-find    pull public posts from open APIs (Stack Exchange, Bluesky)
  python run.py reset        wipe the local database
"""
import sys
import unittest

from soultied import config, db, metrics


def check_timezones() -> bool:
    """Windows has no built-in time-zone database; Python needs the small 'tzdata' package there."""
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo("Asia/Kolkata")
        return True
    except Exception:
        print("\n  Time-zone data is missing (normal on Windows). Run this once, then try again:\n\n"
              "      python -m pip install tzdata\n")
        return False


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")   # ₹ and pixel symbols on Windows consoles
        except Exception:
            pass
    if not check_timezones():
        return 1
    cmd = argv[1] if len(argv) > 1 else "serve"
    if cmd == "test":
        suite = unittest.defaultTestLoader.discover(str(config.ROOT / "tests"), top_level_dir=str(config.ROOT))
        return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1
    db.connect()
    if cmd == "reset":
        db.reset()
        print("Database cleared.")
        return 0
    if cmd in ("demo", "simulate"):
        from sim import simulator
        db.reset()
        out = simulator.full_demo()
        print("Funnel:", metrics.funnel())
        print("Ops:   ", metrics.ops())
        if cmd == "simulate":
            return 0
    if cmd == "live-find":
        from soultied import find
        print(find.fetch_live())
        return 0
    from web.server import serve
    serve()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
