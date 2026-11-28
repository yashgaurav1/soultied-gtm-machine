# 5-minute demo: shot list and voice-over script

A captioned draft recording (`soultied-demo-draft.mp4`, 4:08) was made by driving this exact dashboard in a headless browser on the offline mock AI. For the final submission, re-record on your laptop with your voice and your **Gemini key**, so the judges see live AI drafts. The steps below match the draft second by second.

**Setup (2 min, before recording)**
1. Put `GEMINI_API_KEY=...` in `.env`, then run `python run.py` and open http://127.0.0.1:8787. Check the top-right badge says **AI: gemini**.
2. Click **Reset demo data**. Set the browser zoom so the whole width fits (1600×900 is ideal). Hide your bookmarks bar.
3. Record the screen and mic, for example with OBS or QuickTime. Keep it under 5:00. Upload unlisted so it opens without signing in.

| Time | On screen (click) | Say (in your own words) | Rubric |
|---|---|---|---|
| 0:00 | Empty dashboard | "This is Soultied's go-to-market machine, running live. Every event is mock data in the exact Starter Pack format." | Works |
| 0:07 | — | "More than half the rooms people build never get a second person. Recovering a room someone already built costs one nudge; a new couple costs about three sign-ups. So we went deepest on Stage 2." | Funnel |
| 0:16 | **Seed couples** | "Seven mock couples across India, the US, the UK and Canada." | Works |
| 0:22 | *Last webhook in* panel | "This is the raw event the machine received: consent included." | Works |
| 0:30 | Machine log | "Each room gets nudges at +6, +24 and +48 hours. They stop the moment the partner joins." | Funnel |
| 0:39 | Open *Published automatically* | "The invite preview is written for why they came: Reddit couples get the room, watch-party searchers get the movie night." | Brand |
| 0:51 | **Fast-forward 6 hours** | "Three rooms are still empty. Nudges go only to the builder, who opted in, never to the partner who hasn't." | Responsible |
| 0:59 | Point at *Why the machine drafted this* and the arrival time | "Every card says why, which checks it passed, and when it lands in their own time zone, never in quiet hours." | Responsible |
| 1:09 | **Edit**, type "Unlock premium engagement features now!!", **Save** | "If anyone, me or the AI, writes hype, the linter blocks it and Approve locks." | Brand |
| 1:20 | Fix the text, **Save**, **Approve** | "Fixed and approved. Nothing goes out until a person clicks." | Responsible |
| 1:25 | **Approve N clean…** | "Clean product messages can be batch-approved after a scan. Public replies and flagged drafts never are." | Cost & effort |
| 1:37 | **Fast-forward 6 hours**, then the log | "Kolkata to Toronto: the partner joined. Pending nudges are cancelled and withdrawn." | Works |
| 1:44 | The "Two clocks" log line | "Code, not AI, finds when both are free. The first movie night is Sunday evening in Kolkata and Sunday morning in Toronto." | Works |
| 1:59 | **Fast-forward 1 day**, **Seat** tab | "Each partner sees the movie night in their own time, with the other person's time next to it." | Brand |
| — | (optional) **5 · Replay week 2**, then the **Seat** tab | "Leak 2: on day 7 they get a one-week note. If only one partner shows up, the other gets one gentle streak-save. At most two." | Funnel |
| — | KPI tile *Join rate · machine vs control* | "10% of rooms are a control group with no nudges, so we measure the lift instead of assuming it." | Funnel |
| — | **Privacy: forget a person**, type `usr_a1`, **Forget** | "A forget-me request erases a person everywhere. Raw data expires after 90 days." | Responsible |
| 2:12 | **1 · Consent off**, log | "Failure one: no consent. The gate blocks it, makes no draft, and logs a privacy skip." | Works + Responsible |
| 2:21 | **2 · Duplicate webhooks**, log | "Failure two: duplicate and out-of-order webhooks. Idempotency keys mean one nudge, never two." | Works |
| 2:32 | **3 · Clocks never meet**, log | "Failure three: two evening-only people in Kolkata and LA share no free time, so the plan switches to async rituals." | Works |
| 2:45 | **4 · AI goes off-brand**, **Flagged** tab | "Failure four: we force the AI to write hype, then jargon, then time out. The linter catches it and we fall back to an approved template, flagged." | Works + Brand |
| 2:54 | Log | "Every catch and fallback is visible. If the AI is down or over budget, templates keep it running." | Cost |
| 3:03 | **Keep & grow** tab, Plus offer | "Stage 3: a couple hit a free limit together. One offer, priced by code: ₹149 or ₹1,199 a year by Razorpay code in India, $3.99 elsewhere." | Funnel |
| 3:11 | Log `no offer` | "A lonely room hit a limit too. No pitch until both people are there." | Funnel |
| 3:22 | **Find: score public posts**, signals panel | "Stage 1: public posts scored for intent. A breakup and a 16-year-old are do-not-engage: no draft." | Responsible |
| 3:32 | A public reply | "Replies answer the question first. Soultied is named only where the community allows it, with disclosure. I post by hand." | Brand + Responsible |
| 3:41 | A carousel | "Pixel carousels in the palette and Pixelify Sans. Aanya and Rohan are labelled as our made-up demo couple." | Brand |
| 3:50 | KPI row | "About ₹490 a month expected, ₹1,250 at most under the cap, and about 2.5 founder hours a week. Reddit's RSS shutdown is designed around, not scraped around." | Cost |
| 3:58 | — | "Two seats, one room. Code, setup notes and 41 tests are in the repo." | — |

**Optional (if you have time):** run `python run.py live-find` in a terminal on camera to pull live Stack Exchange posts. Or paste a real public r/LongDistance thread into **Paste a public thread you found**, so you're showing real public inputs as well as mock ones.
