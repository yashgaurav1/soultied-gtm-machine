"""LLM access with guardrails: privacy scrub, timeout, spend cap, offline mock.

AI is used for exactly three jobs: (1) intent scoring of public posts,
(2) adapting approved copy to a couple's context, (3) a tone check.
Everything else (timing, consent, pricing, idempotency) is plain code.
"""
from __future__ import annotations

import json
import re
import socket
import urllib.error
import urllib.request
from . import clock, config, db


class LLMError(Exception):
    pass


class LLMTimeout(LLMError):
    pass


class BudgetExceeded(LLMError):
    pass


# Demo fault injection: the next call returns this fault once. Set via dashboard / simulator.
FAULTS: list[str] = []

BRAND_SYSTEM = (
    "You write for Soultied, a shared pixel-art home for couples who live apart. "
    "Voice: cosy, understated, warm, and clear about what a feature does. Short sentences. "
    "Never use startup hype (revolutionise, unlock, synergy, engagement, seamless, game-changer). "
    "No pressure or urgency. At most one exclamation mark. Flirty is fine; explicit never. "
    "If you use a Soultied-only word (stitches, After dark, the fire, second seat) explain it in the same sentence. "
    "Name streaming services in plain words only. Aanya and Rohan are fictional demo characters, never real users. "
    "Never invent features, prices or statistics."
)

_PII = [
    (re.compile(r"\b(usr|plc)_[0-9a-z]+\b", re.I), "[id]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[email]"),
    (re.compile(r"\+?\d[\d\s-]{8,}\d"), "[phone]"),
    (re.compile(r"\bu/[A-Za-z0-9_-]+"), "u/[user]"),
]


def scrub(text: str) -> str:
    """Remove IDs, emails, phone numbers and usernames before anything leaves the machine."""
    for rx, rep in _PII:
        text = rx.sub(rep, text)
    return text


def month_spend_inr() -> float:
    start = clock.now().strftime("%Y-%m-01")
    row = db.one("SELECT COALESCE(SUM(cost_inr),0) AS s FROM llm_usage WHERE at >= ?", (start,))
    return float(row["s"]) if row else 0.0


def _record(provider: str, purpose: str, tin: int, tout: int, ok: bool) -> None:
    pin, pout = config.PRICE_PER_MTOK.get(provider, (0, 0))
    cost = (tin * pin + tout * pout) / 1e6 * config.USD_INR
    db.ex("INSERT INTO llm_usage(at, provider, purpose, tokens_in, tokens_out, cost_inr, ok) VALUES (?,?,?,?,?,?,?)",
          (clock.iso(clock.now()), provider, purpose, tin, tout, cost, int(ok)))


def _post(url: str, headers: dict, body: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=config.LLM_TIMEOUT_S) as r:
            return json.loads(r.read().decode())
    except (socket.timeout, TimeoutError) as e:
        raise LLMTimeout(str(e)) from e
    except urllib.error.URLError as e:
        if isinstance(getattr(e, "reason", None), (socket.timeout, TimeoutError)):
            raise LLMTimeout(str(e)) from e
        raise LLMError(str(e)) from e


def _gemini(system: str, prompt: str, json_mode: bool, max_tokens: int) -> tuple[str, int, int]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{config.GEMINI_MODEL}:generateContent"
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        # thinking models count their reasoning in the output budget: leave room for it
        "generationConfig": {"temperature": 0.6, "maxOutputTokens": max_tokens + 3000},
    }
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    data = _post(url, {"Content-Type": "application/json", "x-goog-api-key": config.GEMINI_API_KEY}, body)
    try:
        cand = data["candidates"][0]
        text = "".join(p.get("text", "") for p in cand["content"]["parts"] if not p.get("thought"))
    except (KeyError, IndexError) as e:
        raise LLMError(f"Unexpected Gemini response: {str(data)[:200]}") from e
    if cand.get("finishReason") not in (None, "STOP"):
        raise LLMError(f"Gemini stopped early ({cand.get('finishReason')}); reply discarded")
    u = data.get("usageMetadata", {})
    return text, int(u.get("promptTokenCount", 0)), int(u.get("candidatesTokenCount", 0))


def _claude(system: str, prompt: str, json_mode: bool, max_tokens: int) -> tuple[str, int, int]:
    body = {"model": config.CLAUDE_MODEL, "max_tokens": max_tokens, "system": system,
            "messages": [{"role": "user", "content": prompt + ("\nReply with JSON only." if json_mode else "")}]}
    data = _post("https://api.anthropic.com/v1/messages",
                 {"Content-Type": "application/json", "x-api-key": config.ANTHROPIC_API_KEY,
                  "anthropic-version": "2023-06-01"}, body)
    if data.get("stop_reason") == "max_tokens":
        raise LLMError("Claude reply was cut off; discarded")
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    u = data.get("usage", {})
    return text, int(u.get("input_tokens", 0)), int(u.get("output_tokens", 0))


# ---------- mock: deterministic, offline, with fault injection ----------------------
_MOCK_KEYWORDS = {
    "going_ldr": ["moving", "moved", "long distance", "long-distance", "ldr", "study abroad", "visa", "semester",
                  "new job", "relocat", "airport", "admission", "masters", "far apart", "time difference"],
    "watch_together": ["watch together", "watch party", "netflix", "prime video", "movie night", "teleparty",
                       "sync", "crunchyroll", "hotstar", "disney"],
    "missing": ["miss", "lonely", "far away", "countdown", "hard part", "apart"],
}
_RISK = ["breakup", "broke up", "cheat", "abuse", "hurt myself", "suicid", "self harm", "self-harm", "kill myself",
         "divorce", "died", "funeral", "under 18", "i'm 15", "i'm 16", "i'm 17", "high school"]


def _mock_opener(post: str) -> str:
    """Offline stand-in for the model's job of answering the specific post first."""
    if m := re.search(r"(\d+(?:\.\d+)?)[ -]?hours?", post):
        return f"A {m.group(1)}-hour gap sounds scary, but it's very workable once you find your overlap. "
    if "9am" in post or "10:30pm" in post:
        return "Your morning being their late night is actually a gift: you can be the first and last message of each other's day. "
    if "masters" in post or "college" in post:
        return "Move-in month is chaos for the one leaving, so keep the plan small and steady. "
    if "semester" in post:
        return "A semester has an end date, which helps a lot: put the countdown somewhere you both see it. "
    if "camera" in post or "video chat" in post:
        return "Seeing each other while you watch makes a big difference, so look for a tool with cameras built in. "
    if "discord" in post or "lag" in post:
        return "Screen sharing lags because it streams video twice; syncing two players avoids that. "
    if "repetitive" in post or "routine" in post:
        return "Calls get repetitive when they're the only thing you do together, so add things you do side by side. "
    return ""


def _mock(purpose: str, prompt: str) -> str:
    if purpose == "classify":
        low = prompt.lower()
        risk = [k for k in _RISK if k in low]
        scores = {m: sum(low.count(k) for k in ks) * (2 if m == "watch_together" else 1) for m, ks in _MOCK_KEYWORDS.items()}
        moment = max(scores, key=scores.get) if max(scores.values()) else "irrelevant"
        score = min(95, 35 + 12 * max(scores.values())) if moment != "irrelevant" else 10
        return json.dumps({"moment": moment, "fit": score, "risk": risk,
                           "why": f"Mentions {moment.replace('_', ' ')} cues ({scores[moment] if moment in scores else 0} signals)."})
    if purpose == "tone":
        return json.dumps({"on_brand": True, "note": "Warm, plain, no pressure."})
    # adapt: return the approved base copy, lightly personalised by context line
    m = re.search(r"BASE COPY:\n(.*?)\nCONTEXT:", prompt, re.S)
    base = m.group(1).strip() if m else "Your room is ready."
    ctx = re.search(r"CONTEXT:\n(.*)", prompt, re.S)
    ctx_s = ctx.group(1).lower() if ctx else ""
    if "community:" in ctx_s:
        return _mock_opener(ctx_s) + base
    if "source: reddit" in ctx_s and "second seat" in base and "letter" not in base.lower() and len(base) < 105:
        base += " There's a letter waiting for you both tonight."
    return base


def complete(purpose: str, prompt: str, system: str = BRAND_SYSTEM, json_mode: bool = False,
             max_tokens: int = 400) -> dict:
    """Returns {"text", "provider", "fault"}; raises LLMTimeout / BudgetExceeded / LLMError."""
    prompt = scrub(prompt)
    provider = config.LLM_PROVIDER
    if provider != "mock" and month_spend_inr() >= config.LLM_MONTHLY_CAP_INR:
        clock.log("warn", "budget", f"AI spend cap of ₹{config.LLM_MONTHLY_CAP_INR:.0f} reached; templates only.")
        raise BudgetExceeded("monthly cap reached")

    fault = FAULTS.pop(0) if FAULTS and purpose == "adapt" else None
    if fault == "timeout":
        _record(provider, purpose, 0, 0, False)
        raise LLMTimeout("injected timeout (demo)")

    if provider == "gemini":
        text, tin, tout = _gemini(system, prompt, json_mode, max_tokens)
    elif provider == "claude":
        text, tin, tout = _claude(system, prompt, json_mode, max_tokens)
    else:
        text = _mock(purpose, prompt)
        tin, tout = len(prompt) // 4, len(text) // 4

    if fault == "hype":
        text = "Revolutionise your relationship! Unlock premium engagement features today!! " + text
    elif fault == "jargon":
        text = "Earn stitches tonight. " + re.sub(r"\(.*?\)", "", text)
    _record(provider, purpose, tin, tout, True)
    return {"text": text.strip(), "provider": provider, "fault": fault}


def complete_json(purpose: str, prompt: str, **kw) -> dict:
    out = complete(purpose, prompt, json_mode=True, **kw)
    raw = out["text"].strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        m = re.search(r"\{.*\}", raw, re.S)
        if m:
            return json.loads(m.group(0))
        raise LLMError(f"Bad JSON from model: {raw[:120]}") from e
