"""Configuration, brand constants and hard limits.

Everything a founder might tune lives here or in `.env`. No third-party packages.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8-sig").splitlines():  # -sig: Windows Notepad BOM
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()

# --- runtime -----------------------------------------------------------------
DB_PATH = Path(os.environ.get("SOULTIED_DB", ROOT / "data" / "soultied.db"))
HOST = os.environ.get("SOULTIED_HOST", "127.0.0.1")
PORT = int(os.environ.get("SOULTIED_PORT", "8787"))

# LLM provider: "gemini" | "claude" | "mock". Auto-picks gemini/claude if a key is set.
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash").strip().strip('"').removeprefix("models/")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5")
_provider = os.environ.get("LLM_PROVIDER", "").lower()
if not _provider:
    _provider = "gemini" if GEMINI_API_KEY else ("claude" if ANTHROPIC_API_KEY else "mock")
LLM_PROVIDER = _provider
LLM_TIMEOUT_S = float(os.environ.get("LLM_TIMEOUT_S", "8"))

# Monthly AI spend cap in INR. When reached, the machine uses approved templates only.
LLM_MONTHLY_CAP_INR = float(os.environ.get("LLM_MONTHLY_CAP_INR", "800"))
USD_INR = float(os.environ.get("USD_INR", "85"))
# Paid-tier list prices per 1M tokens (USD). Free tier costs 0 but we meter as if paid.
PRICE_PER_MTOK = {
    # [Verify with Source] Gemini list prices change; Flash-Lite class is the production pick.
    "gemini": (0.10, 0.40) if "lite" in GEMINI_MODEL else (0.50, 3.00),
    "claude": (0.10, 0.50),   # Claude Haiku 5.5, prompts < 100k tokens
    "mock": (0.0, 0.0),
}

# Control group: this share of new rooms gets the product but no nudges or rituals,
# so the dashboard can show the lift the machine causes (not just what happened anyway).
HOLDOUT_PCT = int(os.environ.get("HOLDOUT_PCT", "10"))
RETENTION_DAYS = int(os.environ.get("RETENTION_DAYS", "90"))

# --- brand (Starter Pack, case PDF p.11) ---------------------------------------
PALETTE = {
    "ink": "#2B1E1C",
    "paper": "#F4E8D0",
    "paper_light": "#FFF8EA",
    "terracotta": "#B8674F",
    "sage": "#8A9A72",
    "butter": "#E2B359",
    "cocoa": "#7A5A48",
    "starlight": "#1B1F3A",
}
FONT = "Pixelify Sans"

STREAMING_SERVICES = [
    "Netflix", "Prime Video", "Disney+", "Hulu", "HBO Max",
    "Crunchyroll", "JioHotstar", "Sony LIV", "ZEE5", "YouTube",
]

# --- pricing (real as of Nov 2026, case PDF p.4) --------------------------------
PRICING = {
    "IN": {"monthly": "₹149 a month", "yearly": "₹1,199 a year",
           "how": "Pay by UPI, card or netbanking through Razorpay. You get a code, and nothing renews by itself."},
    "GLOBAL": {"monthly": "$3.99 a month", "yearly": "$29.99 a year",
               "how": "The yearly plan works out at $2.50 a month."},
}
REFUND_LINE = "Bought on the website? Ask within 7 days for a full refund."

# --- timing rules (deterministic) -------------------------------------------------
QUIET_START, QUIET_END = 22, 9          # never deliver 22:00-09:00 in the recipient's local time
WAITING_ROOM_NUDGES_H = (6, 24, 48)      # hours after place_created
MAX_MSGS_PER_USER_PER_DAY = 1
MOVIE_NIGHT_MIN = 120                    # minutes of shared free time for a live movie night
LIVE_RITUAL_MIN = 30                     # minutes for a live letter/game
# Default free-time windows (local) when we don't know a person's active hours.
DEFAULT_FREE = {"weekday": [(18, 0, 23, 30)], "weekend": [(10, 0, 23, 30)]}
