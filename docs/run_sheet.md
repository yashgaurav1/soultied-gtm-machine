# Soultied GTM machine · Founder run sheet (one page)

**Team SynarkaCore · Case Union 4.0.** Volumes assume the base case (about 174 rooms built and about 105 couples seated per week) and 70% of people opting in `[Assumed]`.

## What runs when (automatic)

| When | What | Who |
|---|---|---|
| On every Soultied event | Router checks it, skips repeats, checks consent, schedules nudges and rituals | Machine |
| Every 30 s | Worker drafts due nudges and rituals, then sends **approved** messages at the recipient's local time (09:00–22:00) | Machine |
| +6h / +24h / +48h after `place_created` | Waiting-room nudge to the builder. Cancelled the moment the partner joins. | Machine drafts, **you approve** |
| `partner_joined` | First-week plan in both partners' shared free time, or an async plan | Machine drafts, **you approve** |
| Days 7–14 | Week-2 bridge: a one-week note, movie night two, and up to 2 streak-saves if one partner goes quiet | Machine drafts, **you approve** |
| Every new room | 10% go to a **control group** (product only, no nudges), so the dashboard shows real lift | Machine |
| `limit_reached` (both seats filled, both active) | One Plus offer, priced by country, with a 14-day cooldown | Machine drafts, **you approve** |
| Daily, 08:00 IST (cron: `python run.py live-find`) | Pulls open-API public posts and scores them. Paste Reddit threads you find yourself. | Machine scores, **you decide** |
| Mondays | Two pixel carousel drafts | Machine drafts, **you upload** |
| 1st of the month | AI spend counter resets (hard cap ₹800) | Machine |
| Hourly | Data older than 90 days expires. A **forget-me** request erases a person at once | Machine |

## What you do: about 2.5 hours a week

| Task | When | Time |
|---|---|---|
| Scan the queue and **batch-approve** about 100 clean Seat / Keep & grow messages a day | Weekdays | 5 min/day |
| Decide about 4 **flagged** drafts a day one by one (fallbacks, linter notes) | Weekdays | 3 min/day |
| Review about 15 public replies and **post them by hand**, as yourself | Twice a week | 60 min/week |
| Approve and upload 2 carousels | Monday | 10 min |
| Sunday review: seat ≤72h and week-2 return (machine vs control), Plus starts, AI spend | Sunday | 30 min |

## Monthly cost

| Item | ₹ | $ |
|---|---|---|
| AI: Gemini Flash-Lite class (production) or Claude Haiku 5.5, about 3M input + 0.4M output tokens | 40 | 0.50 |
| AI headroom, hard capped in code | up to 760 | up to 9 |
| VPS (₹0 on a laptop) `[Verify with Source]` | 450 | 5.30 |
| SQLite, worker, dashboard, email free tier, web push, open APIs | 0 | 0 |
| **Total** | **≈490 expected · 1,250 max** | **≈6 · 15 max** |
| Appendix only, not in the core plan: one capped ad test | 1,500 | 18 |

## What breaks first at 10× (about 1,000 messages a day)

1. **The approval queue.** At 10× that's about 1,000 drafts a day. **Fix:** approve each template once, then check a random 5% of its daily drafts. Public replies and flagged items stay one by one. Add a second approver role.
2. **AI rate limits and spend.** Free-tier limits run out first `[Verify with Source]`; spend reaches about ₹400 a month. **Fix:** cache the adapted copy per template × source × country (most drafts repeat), use the 50%-off batch API for non-urgent drafts, and keep the cap. Templates already cover any outage.
3. **Email sending limits.** Free email tiers top out at a few thousand a month `[Verify with Source]`. **Fix:** make push the default channel, and move to a paid email tier (about ₹1,700 a month) only past that limit. That still keeps the total under ₹4,000.
4. **Time-zone drift.** Clocks change on 8 Mar 2027 in the US and 28 Mar 2027 in the UK, and governments change time-zone rules. **Fix:** check the slot again at send time (dispatch already re-checks consent and relevance), and keep tzdata updated.
5. **SQLite with more than one worker.** **Fix:** WAL is on already. Move to Postgres (a Supabase free tier) when a second worker is added. The SQL stays the same.
6. **Public replies don't scale, on purpose.** Keep them hand-posted and capped. Grow through the couple-to-couple invite (Direct/WOM: 55% second-seat rate).
