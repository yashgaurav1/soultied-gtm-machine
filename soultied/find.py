"""Stage 1 · FIND. Public signals -> intent score -> helpful reply drafts + pixel carousels.

Platform reality (checked Nov 2026): Reddit retired RSS on 13 Nov 2026 and its Data API needs a
commercial agreement for a business like Soultied. So the machine never fetches Reddit by itself.
The founder pastes a public thread they found while browsing; the machine scores it and drafts a
reply; the founder posts it by hand, as themselves. Live adapters exist only for sources with open,
documented public APIs (Stack Exchange; Bluesky search, verify terms before enabling).
Zero auto-posting, no DMs, no profile data kept: we store the post text and link only.
"""
from __future__ import annotations

import hashlib
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

from . import art, clock, config, db, llm, pipeline, templates as T
from .clock import log

FIXTURES = config.ROOT / "sim" / "fixtures" / "public_signals.json"
GEN_DIR = config.ROOT / "web" / "static" / "generated"

PREFILTER = re.compile(
    r"long[- ]distance|\bldr\b|study(?:ing)? abroad|moving (?:to|abroad)|moved (?:to|abroad)|visa|time difference|"
    r"time zones?|watch (?:together|party)|netflix party|teleparty|movie night|miss (?:him|her|them|my)|"
    r"far apart|semester abroad|masters (?:in|abroad)|new job in", re.I)
RISK = re.compile(r"broke up|breakup|cheat|abus|hurt myself|suicid|self[- ]harm|kill myself|funeral|passed away|"
                  r"\b1[3-7] ?(?:yo|years? old|m|f)\b|i'?m 1[3-7]\b|high school|grade \d+", re.I)

# Community rules we respect. [Verify with Source]: re-read each community's sidebar before posting.
COMMUNITY_RULES = {
    "r/LongDistance": {"mention_ok": True, "link_ok": False, "note": "Self-promo only when it answers the question; no links in a first reply."},
    "r/studyAbroad": {"mention_ok": False, "link_ok": False, "note": "No promotion: helpful-only reply."},
    "r/relationship_advice": {"mention_ok": False, "link_ok": False, "note": "No promotion: helpful-only reply."},
    "r/Netflix": {"mention_ok": True, "link_ok": False, "note": "Tools OK if asked; disclose."},
    "interpersonal.stackexchange": {"mention_ok": False, "link_ok": False, "note": "Answers must stand alone; no promotion."},
    "bluesky": {"mention_ok": True, "link_ok": True, "note": "Reply as the founder's own account; disclose."},
}


def _key(url: str, text: str) -> str:
    return hashlib.sha1((url or text[:200]).encode()).hexdigest()[:16]


def add_signal(source: str, community: str, title: str, text: str, url: str = "", posted_at: str = "") -> dict:
    key = _key(url, title + text)
    if db.one("SELECT id FROM signals WHERE signal_key = ?", (key,)):
        log("info", "duplicate", f"Already saw this post from {community}: skipped.")
        return {"status": "duplicate"}
    full = f"{title}\n{text}"
    route, score, moment, reason = "skip", 0, "irrelevant", "No long-distance or watch-together cues."
    if RISK.search(full):
        route, reason = "do_not_engage", "Sensitive or possibly a minor: the machine stays out of it. No draft."
        log("warn", "do_not_engage", f"{community}: sensitive post, no reply drafted.")
    elif PREFILTER.search(full):
        try:
            res = llm.complete_json("classify", (
                "Classify this public post for a long-distance couples app. Return JSON with keys: "
                "moment (going_ldr | watch_together | missing | irrelevant), fit (0-100: would a helpful reply genuinely help?), "
                "risk (list of sensitive topics, empty if none), why (one sentence).\nPOST:\n" + full[:1500]), max_tokens=150)
            moment, score = res.get("moment", "irrelevant"), int(res.get("fit", 0))
            reason = res.get("why", "")
            if res.get("risk"):
                route, reason = "do_not_engage", f"Model flagged sensitive topics: {', '.join(res['risk'])}."
            else:
                route = "draft" if score >= 60 and moment != "irrelevant" else "skip"
        except llm.LLMError as e:
            route, reason = "skip", f"AI unavailable ({str(e)[:60]}); kept for manual review."
    sid = db.ex("""INSERT INTO signals(signal_key, source, url, community, title, text, posted_at, score, moment, route, reason, fetched_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (key, source, url, community, title, text[:3000], posted_at, score, moment, route, reason, clock.iso(clock.now())))
    log("info", "signal", f"{community}: '{title[:50]}' → {route} (fit {score}, {moment}).")
    if route == "draft":
        draft_reply(sid)
    return {"status": route, "id": sid, "score": score, "moment": moment}


def draft_reply(sid: int) -> int:
    s = db.one("SELECT * FROM signals WHERE id = ?", (sid,))
    rules = COMMUNITY_RULES.get(s["community"], {"mention_ok": False, "link_ok": False, "note": "Unknown community: helpful-only."})
    base = T.REPLY_FALLBACK.get(s["moment"], T.REPLY_FALLBACK["missing"])
    mention = rules["mention_ok"] and s["moment"] in ("watch_together", "going_ldr") and s["score"] >= 70
    if mention:
        services = [x for x in config.STREAMING_SERVICES if x.lower() in (s["title"] + s["text"]).lower()] or ["Netflix", "Prime Video"]
        base += "\n\n" + T.FOUNDER_DISCLOSURE.format(services=" and ".join(services[:2]))
    prompt = (f"Write a reply to this public post, as a kind person who has helped many long-distance couples. "
              f"Answer their actual question first, specifically. 80-150 words. No links. "
              f"{'End with this disclosure paragraph unchanged.' if mention else 'Do not mention any product.'}\n"
              f"BASE COPY:\n{base}\nCONTEXT:\ncommunity: {s['community']}\npost: {s['title']} {s['text'][:800]}")
    d = _draft_public(prompt, base)
    return pipeline.enqueue("FIND", "public_reply", f"Reply in {s['community']}", d,
                            f"Fit {s['score']}/100 ({s['moment'].replace('_', ' ')}): {s['reason']} "
                            f"Rule: {rules['note']} {'Mentions Soultied with disclosure.' if mention else 'Helpful only, no product mention.'} "
                            f"Founder posts by hand.",
                            channel=s["community"], extra={"url": s["url"], "signal_id": sid, "post": s["title"]})


def _draft_public(prompt: str, base: str) -> dict:
    notes = []
    for attempt in (1, 2):
        try:
            out = llm.complete("adapt", prompt, max_tokens=400)
        except llm.LLMError as e:
            notes.append(f"AI unavailable: {str(e)[:60]}")
            log("warn", "llm_timeout" if isinstance(e, llm.LLMTimeout) else "llm_error", "AI unavailable for a public reply; template used.")
            break
        res = pipeline.linter.lint(out["text"], "reddit_reply", public=True)
        if res.ok:
            return {"text": out["text"], "origin": "ai", "lint": res.as_dict(), "notes": notes, "provider": out["provider"]}
        notes.append(f"attempt {attempt}: linter caught " + ", ".join(i["code"] for i in res.issues if i["severity"] == "fail"))
        log("warn", "lint_fail", f"Linter caught an off-brand public reply (attempt {attempt}).")
    res = pipeline.linter.lint(base, "reddit_reply", public=True)
    log("warn", "lint_fallback", "Public reply fell back to the approved template; flagged.")
    return {"text": base, "origin": "fallback", "lint": res.as_dict(), "notes": notes, "flag": True, "provider": config.LLM_PROVIDER}


def load_fixtures() -> list[dict]:
    items = json.loads(FIXTURES.read_text(encoding="utf-8"))
    return [add_signal(i["source"], i["community"], i["title"], i["text"], i.get("url", ""), i.get("posted_at", ""))
            for i in items]


# ---------------- live adapters (run on the founder's machine; open public APIs only) --------
def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "soultied-gtm/1.0 (hello@soultied.app)",
                                               "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())


def fetch_stackexchange(query: str = "long distance", site: str = "interpersonal", n: int = 10) -> list[dict]:
    qs = urllib.parse.urlencode({"order": "desc", "sort": "creation", "q": query, "site": site,
                                 "pagesize": n, "filter": "withbody"})
    data = _get(f"https://api.stackexchange.com/2.3/search/advanced?{qs}")
    out = []
    for it in data.get("items", []):
        body = re.sub(r"<[^>]+>", " ", it.get("body", ""))
        out.append(add_signal("stackexchange", f"{site}.stackexchange", it.get("title", ""), body, it.get("link", "")))
    return out


def fetch_bluesky(query: str = "long distance relationship", n: int = 15) -> list[dict]:
    qs = urllib.parse.urlencode({"q": query, "limit": n, "sort": "latest"})
    data = _get(f"https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts?{qs}")
    out = []
    for p in data.get("posts", []):
        text = p.get("record", {}).get("text", "")
        uri = p.get("uri", "")
        out.append(add_signal("bluesky", "bluesky", text[:80], text, uri))
    return out


def fetch_live() -> dict:
    res = {}
    for name, fn in (("stackexchange", fetch_stackexchange), ("bluesky", fetch_bluesky)):
        try:
            res[name] = len(fn())
        except Exception as e:  # network off, API changed, rate limited: never crash the machine
            res[name] = f"unavailable ({type(e).__name__})"
            log("warn", "source_down", f"{name} adapter unavailable: {type(e).__name__}. Fixtures/manual paste still work.")
    return res


# ---------------- content engine: pixel carousels ------------------------------------
CAROUSELS = {
    "second_seat": {
        "caption": ("Building a room for two is the easy part. Here's how Aanya and Rohan (our made-up demo couple) got "
                    "the second seat filled, meaning both of them on the couch. Free to start at soultied.app."),
        "cards": [
            ("Two seats, one room.", "A little pixel living room that's only yours. One couch, two characters, however far apart you are.", 3, False),
            ("The second seat is theirs.", "Send the link while you're already chatting. Your person taps it and sits down next to you.", 3, True),
            ("A letter a day.", "A few quick tap-to-answer cards, then you see how your person answered. Silly to deep.", 4, True),
            ("Movie night, both clocks.", "YouTube in sync for free. Netflix and Prime Video with the browser extension, three nights a month free.", 5, True),
        ]},
    "two_clocks": {
        "caption": ("When it's evening for one of you and morning for the other. A few small rituals that don't need you "
                    "both online at once. Aanya and Rohan are our made-up demo couple."),
        "cards": [
            ("Two clocks, one room.", "Your days barely overlap? The room still works when you can't be there together.", 2, True),
            ("Leave a voice note.", "Ten seconds on the wall. They hear it with their morning tea.", 3, True),
            ("Doodle on the wall.", "Something small to find when they next open the room.", 3, True),
            ("Keep the fire going.", "The fire grows a little every day you both show up, even at different hours.", 5, True),
        ]},
}


def make_carousel(theme: str = "second_seat") -> int:
    spec = CAROUSELS[theme]
    GEN_DIR.mkdir(parents=True, exist_ok=True)
    files, card_text = [], []
    font_css = art.embedded_font_css()
    for i, (h, b, fire, seat) in enumerate(spec["cards"], 1):
        svg = art.card_svg(h, b, i, len(spec["cards"]), fire=fire, seat_filled=seat, font_css=font_css)
        f = GEN_DIR / f"{theme}_{i}.svg"
        f.write_text(svg, encoding="utf-8")
        files.append(f"/static/generated/{f.name}")
        card_text.append(f"{h} {b}")
    d = pipeline.draft(spec["caption"], "instagram carousel caption", "social_post", public=True, use_ai=False)
    # lint every card's words too: a card that fails blocks the whole post
    for t in card_text:
        r = pipeline.linter.lint(t, "social_post")
        if not r.ok:
            d["lint"]["ok"] = False
            d["lint"]["issues"] += r.issues
    return pipeline.enqueue("FIND", "carousel", f"Instagram carousel · {theme.replace('_', ' ')}", d,
                            "Weekly content engine: feature-led pixel carousel in the brand palette, Pixelify Sans, no photos, "
                            "services named in words. Founder uploads by hand.",
                            channel="@soultied.app", extra={"cards": files, "theme": theme})
