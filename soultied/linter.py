"""Soultied Brand & Compliance Linter.

Every draft (AI or template) passes through here before a human sees it.
Deterministic rules first: they are cheap, explainable and testable.
A `fail` blocks the draft (retry once, then fall back to an approved template).
A `warn` is shown to the founder in the approval queue.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import config

HYPE = [
    r"revolutioni[sz]e", r"unlock\w*", r"synerg\w*", r"(?:user|premium|boost\w*|driv\w*|maximi[sz]e) engagement", r"game[- ]?changer",
    r"supercharg\w*", r"skyrocket\w*", r"next[- ]level", r"cutting[- ]edge", r"disrupt\w*",
    r"leverag\w*", r"ultimate", r"seamless\w*", r"best[- ]in[- ]class", r"10x", r"growth hack\w*",
    r"world[- ]class", r"premium features?", r"elevate your", r"empower\w*", r"transform your",
]
PRESSURE = [r"last chance", r"hurry", r"only today", r"don'?t miss", r"act now", r"limited time",
            r"expires (?:soon|tonight)", r"before it'?s too late"]
EXPLICIT = [r"\bsex\w*", r"\bnude\w*", r"\bnaked\b", r"\bhorny\b", r"\bnsfw\b", r"\bexplicit\b",
            r"\bxxx\b", r"\bporn\w*", r"\bkink\w*", r"\borgasm\w*"]
LOGO = [r"<img", r"!\[", r"\blogo\b", r"™", r"®", r":(?:netflix|prime|disney|hulu|hbo|crunchyroll|youtube):"]
TESTIMONIAL = [r"(aanya|rohan)[^.]{0,60}(real|testimonial|review|customer|user[s]? (?:say|love))",
               r"(real|actual) couples? (?:who )?love soultied", r"\b5 stars?\b", r"our users (?:say|love)"]
PLACEHOLDER = [r"\{[a-z_]+\}", r"\bTODO\b", r"\[(?:name|partner|link)\]", r"lorem ipsum"]

# Soultied-only words and the clues that show they were explained nearby.
TERMS = {
    "stitches": r"(decorat|currency|coins)",
    "after dark": r"(flirt|bolder|playful|cheeky|never explicit)",
    "the fire": r"(streak|grows|days you both|both show up)",
    "second seat": r"(partner|your person|their spot|your spot|join|empty|couch|both of you)",
}

MAX_LEN = {"push": 160, "email": 1200, "reddit_reply": 1400, "social_post": 2200, "invite": 700,
           "share_text": 320}

ALLOWED_PRICES = {
    "IN": {"₹149", "₹1,199", "₹1199"},
    "GLOBAL": {"$3.99", "$29.99", "$2.50"},
}


@dataclass
class LintResult:
    ok: bool = True
    issues: list[dict] = field(default_factory=list)

    def add(self, code: str, severity: str, detail: str) -> None:
        self.issues.append({"code": code, "severity": severity, "detail": detail})
        if severity == "fail":
            self.ok = False

    def as_dict(self) -> dict:
        return {"ok": self.ok, "issues": self.issues}


def _find(patterns: list[str], text: str) -> list[str]:
    hits = []
    for p in patterns:
        m = re.search(p, text, flags=re.I)
        if m:
            hits.append(m.group(0))
    return hits


def lint(text: str, kind: str = "push", country: str | None = None, public: bool = False,
         already_explained: set[str] | None = None) -> LintResult:
    r = LintResult()
    t = text or ""
    low = t.lower()
    already = {s.lower() for s in (already_explained or set())}

    if not t.strip():
        r.add("empty", "fail", "Draft is empty.")
        return r
    if hits := _find(HYPE, t):
        r.add("hype", "fail", f"Startup hype: {', '.join(sorted(set(hits)))}. Say what the feature does instead.")
    if hits := _find(PRESSURE, t):
        r.add("pressure", "fail", f"Pressure language: {', '.join(hits)}. Soultied never rushes people.")
    if hits := _find(EXPLICIT, t):
        r.add("explicit", "fail", "Explicit wording. Flirty is fine; explicit never is.")
    if _find(LOGO, t):
        r.add("logo", "fail", "Streaming services must be named in plain words, never logos or marks.")
    if _find(TESTIMONIAL, t):
        r.add("fake_testimonial", "fail", "Aanya and Rohan are demo characters, never real couples or reviews.")
    if hits := _find(PLACEHOLDER, t):
        r.add("placeholder", "fail", f"Unfilled placeholder: {hits[0]}.")

    for term, clue in TERMS.items():
        if term in already:
            continue
        m = re.search(r"\b" + re.escape(term) + r"\b", low)
        if not m:
            continue
        window = low[max(0, m.start() - 60): m.end() + 110]
        if not re.search(clue, window):
            r.add("jargon", "fail", f"'{term}' is Soultied-only. Explain it the first time (e.g. what it does).")

    bangs = t.count("!")
    if "!!" in t or bangs > 2:
        r.add("exclaim", "fail", "Too many exclamation marks. Cosy, not shouty.")
    elif bangs == 2:
        r.add("exclaim", "warn", "Two exclamation marks. One is usually enough.")
    caps = [w for w in re.findall(r"\b[A-Z]{4,}\b", t) if w not in {"HBO", "ZEE5", "UPI", "LDR", "IST", "GMT"}]
    if caps:
        r.add("shouting", "warn", f"All-caps words: {', '.join(caps[:3])}.")

    # prices must be the real, country-correct ones
    prices = re.findall(r"[₹$]\s?\d[\d,]*(?:\.\d+)?", t)
    if prices:
        region = "IN" if country == "IN" else "GLOBAL"
        bad = [p for p in prices if p.replace(" ", "") not in ALLOWED_PRICES[region]]
        if bad:
            r.add("price", "fail", f"Price {bad[0]} is wrong for {region}. Use {', '.join(sorted(ALLOWED_PRICES[region]))}.")

    if (limit := MAX_LEN.get(kind)) and len(t) > limit:
        r.add("length", "fail" if kind == "push" else "warn", f"{len(t)} chars; {kind} limit is {limit}.")

    if public:
        if kind == "reddit_reply" and "soultied" in low and not re.search(r"(i make|i built|i'm building|i run|founder|i work on|i'm the person behind)", low):
            r.add("disclosure", "fail", "Public reply mentions Soultied without saying the founder made it.")
        if re.search(r"https?://", low):
            r.add("link", "warn", "Contains a link. Check the community's self-promotion rules before posting.")
        if kind == "social_post":
            r.add("ai_label", "info", "Tick the platform's AI-content label if the image was AI-made. Pixel art here is template-made.")
    return r


def explained_terms(text: str) -> set[str]:
    """Terms that this text explains, so later messages to the same couple can use them plainly."""
    low = (text or "").lower()
    out = set()
    for term, clue in TERMS.items():
        m = re.search(r"\b" + re.escape(term) + r"\b", low)
        if m and re.search(clue, low[max(0, m.start() - 60): m.end() + 110]):
            out.add(term)
    return out
