"""The numbers to watch, per stage (case PDF p.8)."""
from __future__ import annotations

from datetime import timedelta

from . import clock, config, db, llm


def funnel() -> dict:
    places = db.q("SELECT * FROM places")
    built = len(places)
    seated = [p for p in places if p["status"] in ("seated", "plus", "quiet") and p["partner_id"]]
    within72 = 0
    for p in seated:
        if p["created_at"] and p["seated_at"] and \
                clock.parse(p["seated_at"]) - clock.parse(p["created_at"]) <= timedelta(hours=72):
            within72 += 1
    wk2 = sum(1 for p in places if p["wk2_both_back"])
    plus = sum(1 for p in places if p["status"] == "plus")
    async_n = sum(1 for p in places if p["plan_mode"] == "async")
    def rate(rows):
        if not rows:
            return None
        return round(100 * sum(1 for p in rows if p["partner_id"] and p["status"] != "waiting") / len(rows), 1)
    machine = [p for p in places if not p.get("holdout")]
    control = [p for p in places if p.get("holdout")]
    return {"places_built": built, "seated": len(seated), "seated_72h": within72,
            "join_machine": rate(machine), "join_control": rate(control),
            "n_machine": len(machine), "n_control": len(control),
            "join_rate": round(100 * len(seated) / built, 1) if built else 0.0,
            "wk2_both_back": wk2, "plus": plus, "async_plans": async_n}


def ops() -> dict:
    count = lambda sql, a=(): (db.one(sql, a) or {"n": 0})["n"]
    pending = count("SELECT COUNT(*) n FROM queue WHERE status = 'pending'")
    return {
        "pending": pending,
        "approved": count("SELECT COUNT(*) n FROM queue WHERE status IN ('approved','sent')"),
        "sent": count("SELECT COUNT(*) n FROM queue WHERE status = 'sent'"),
        "rejected": count("SELECT COUNT(*) n FROM queue WHERE status = 'rejected'"),
        "withdrawn": count("SELECT COUNT(*) n FROM queue WHERE status = 'withdrawn'"),
        "privacy_skips": count("SELECT COUNT(*) n FROM log WHERE tag = 'privacy_skip'"),
        "duplicates": count("SELECT COUNT(*) n FROM log WHERE tag = 'duplicate'"),
        "lint_catches": count("SELECT COUNT(*) n FROM log WHERE tag = 'lint_fail'"),
        "fallbacks": count("SELECT COUNT(*) n FROM log WHERE tag = 'lint_fallback'"),
        "do_not_engage": count("SELECT COUNT(*) n FROM signals WHERE route = 'do_not_engage'"),
        "signals": count("SELECT COUNT(*) n FROM signals"),
        # batch-approvable clean items ~3 s each to scan; flagged/public ~30 s each [Assumed]
        "founder_minutes": round((count("SELECT COUNT(*) n FROM queue WHERE status='pending' AND stage IN ('SEAT','GROW') "
                                        "AND lint LIKE '%\"ok\": true%' AND extra NOT LIKE '%\"flag\": true%'") * 3
                                  + (pending - count("SELECT COUNT(*) n FROM queue WHERE status='pending' AND stage IN ('SEAT','GROW') "
                                                     "AND lint LIKE '%\"ok\": true%' AND extra NOT LIKE '%\"flag\": true%'")) * 30) / 60, 1),
        "ai_spend_inr": round(llm.month_spend_inr(), 2),
        "ai_cap_inr": config.LLM_MONTHLY_CAP_INR,
        "ai_calls": count("SELECT COUNT(*) n FROM llm_usage"),
        "provider": config.LLM_PROVIDER,
    }
