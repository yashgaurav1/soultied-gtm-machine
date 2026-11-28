# Soultied · go-to-market machine

**Two seats, one room.** This repo is the working automation for Soultied's go-to-market (Case Union 4.0, AI & Analytics Wing), built by **Team SynarkaCore**.

It does the repeatable marketing work for a one-founder product, with a person approving anything that contacts someone or posts in public.

| Stage | Status | What it does |
|---|---|---|
| **2 · SEAT** (deepest) | Built end to end | A warm invite preview based on why the couple came. Nudges to the person who built the room at +6h, +24h and +48h, stopped the moment the partner joins. A first-week ritual plan timed to when **both** partners are free, switching to async rituals when their clocks never meet. A **week-2 bridge** (day-7 note, movie night two, streak-save when one partner goes quiet) for leak 2. A **10% control group** so the lift is measured, not assumed. |
| **1 · FIND** | Built end to end | Scores public posts for intent. Never engages sensitive posts or posts from minors. Drafts helpful replies that follow each community's rules, with founder disclosure. Makes pixel carousels in the brand palette and Pixelify Sans. |
| **3 · KEEP & GROW** | Live slice + mapped | A shared free-tier limit triggers one Plus offer, priced by country in code. Also a gentle quiet-week hello, and a couple-to-couple invite after a 7-day streak. |

Nothing posts or sends on its own. Every draft goes to the **Founder Approval Dashboard**: Approve / Edit / Reject.

---

## Run it in under 10 minutes

You need **Python 3.10 or newer**: no database server, no Node. **On Windows only**, run `python -m pip install tzdata` once, because Windows has no built-in time-zone database. `run.py` tells you if it's missing.

```bash
git clone https://github.com/yashgaurav1/soultied-gtm-machine.git
cd soultied-gtm-machine
cp .env.example .env          # optional: paste GEMINI_API_KEY=... (or ANTHROPIC_API_KEY=...)
python run.py demo            # resets, seeds couples, runs all 4 failure scenarios + FIND, starts the dashboard
```

Open **http://127.0.0.1:8787**. If you don't set a key, the machine runs on an offline mock AI, so the demo works with no internet.

| Command | What it does |
|---|---|
| `python run.py` | Start the dashboard and background worker (keeps your data) |
| `python run.py demo` | Fresh demo: seed + 4 failure scenarios + public signals + carousels |
| `python run.py test` | Run the 32 tests |
| `python run.py simulate` | Run the demo headless and print the funnel |
| `python run.py live-find` | Pull public posts from open APIs (Stack Exchange, Bluesky) |
| `python run.py reset` | Wipe local data |

### Plugging in real Soultied events

The app posts the Starter Pack event to `POST /webhook/events`, either one event or a list:

```bash
curl -X POST http://127.0.0.1:8787/webhook/events -H 'Content-Type: application/json' -d '{
  "event": "invite_shared", "at": "2026-11-27T21:14:05+05:30", "place_id": "plc_7f3a91",
  "user_id": "usr_20c4e8", "country": "IN", "timezone": "Asia/Kolkata",
  "source": "reddit", "channel": "whatsapp", "consent": {"email": true, "push": false}}'
```

Optional fields the machine uses if they are present:
- `event_id`: the sender's own idempotency key.
- `detail.limit`: one of `movie_nights`, `escape_room` or `camera_voice`.
- `active_hours`: for example `"19:00-23:00"`. The product can work this out from when a person usually visits.

---

## How it works

```
 Soultied events / simulator ──▶ EVENT ROUTER: validate · idempotency key · state machine
                                          │      (repeat event → "duplicate", nothing re-sent)
 Public posts (pasted / open APIs) ──┐    ▼
                                     │  SCHEDULER: +6h/+24h/+48h nudges, cancelled on partner_joined
                                     │            two-clock overlap → live plan or async plan
                                     │            quiet hours 22:00-09:00 local · 1 message/person/day
                                     ▼    ▼
                            CONSENT GATE ──(email & push off)──▶ "privacy skip", no draft is made
                                          ▼
                            AI DRAFTING (Gemini / Claude / mock)   ──▶  BRAND & COMPLIANCE LINTER
                            · privacy scrub first (no IDs, emails,       hype · pressure · explicit · logos
                              phones, usernames leave the machine)        unexplained Soultied words · wrong
                            · 8 s timeout · monthly ₹ spend cap           price · fake testimonials · disclosure
                                          │  fail → retry once with feedback → approved template + FLAG
                                          ▼
                            FOUNDER APPROVAL QUEUE (Approve / Edit / Reject, "why drafted", lint report)
                                          ▼
                            DISPATCH at the recipient's local time · re-checks consent and relevance
                            first · mock email/push → out/outbox.jsonl · public replies copied for the
                            founder to post by hand
```

**AI only where it earns its place.** The AI does three jobs:
1. Scoring the intent of public posts.
2. Adapting approved copy to a couple's context.
3. Checking tone.

Plain code handles timing, time zones, consent, idempotency, pricing and frequency caps. It's deterministic, testable and free.

### The four failure cases (shown in the demo)

| # | What goes wrong | What the machine does | Where you see it |
|---|---|---|---|
| 1 | `consent.email` and `consent.push` are both false | Blocks the message, makes no draft, logs a privacy skip | Log tag `privacy skip` |
| 2 | Duplicate or out-of-order webhooks | An idempotency key per event and a unique key per job mean one nudge, never two. A late `invite_shared` after a join is ignored. | Tags `duplicate`, `out of order` |
| 3 | The two partners never share free time | Switches the live movie-night plan to async rituals: daily letter, voice note, wall doodle | Tag `async switch` |
| 4 | The AI writes hype, unexplained jargon, or times out | The linter catches it, retries once with feedback, then falls back to an approved template and flags it | Tags `lint fail`, `lint fallback`, `llm timeout`; Flagged tab |

### Responsible by design

- **Consent.** Messages go only to people who opted in, on the channel they opted into. Consent is checked again just before sending.
- **The invited partner is never messaged.** They haven't agreed to anything. Nudges go to the builder, with a share message the builder sends themselves.
- **A person approves everything.** That covers every outbound message and every public reply or post. A draft that fails the linter can't be approved until it's fixed.
- **Platform rules.**
  - Reddit retired RSS on 13 Nov 2026 and needs a commercial agreement for API use, so the machine never fetches Reddit by itself. The founder pastes threads they found, and posts replies by hand, as themselves.
  - Rules are set per community: some get a helpful-only reply, and no reply carries a link.
- **Do not engage.** Breakups, grief, self-harm and anyone who might be under 18 get no reply draft at all.
- **Right to be forgotten.** `POST /api/privacy/forget` (and a dashboard button) erases a person everywhere: profile, events, activity, jobs, drafts and the outbox copy. Raw data expires after 90 days (`RETENTION_DAYS`).
- **Minimum data.** Only mock IDs, time zone, country and consent are stored. Text sent to the AI is scrubbed of IDs, emails, phone numbers and usernames first. This follows data minimisation under the DPDP Act and GDPR.
- **Honesty.** Aanya and Rohan are labelled as Soultied's made-up demo couple. The linter blocks fake testimonials. Pixel art is template-made, and the dashboard reminds the founder to tick a platform's AI label when one applies.

---

## Monthly cost (₹85 = $1)

| Item | ₹ / month |
|---|---|
| AI at today's volume (about 3M input + 0.4M output tokens a month; Gemini Flash-Lite class or Claude Haiku 5.5) | about 40 |
| AI headroom for retries and growth, with a hard cap in code (`LLM_MONTHLY_CAP_INR=800`) | up to 760 more |
| Small VPS to run it 24/7 (₹0 if it runs on the founder's laptop) | about 450 |
| SQLite, worker, dashboard, email free tier, web push, open public APIs | 0 |
| **Total** | **about ₹490 expected; ₹1,250 worst case at the cap (under ₹4,000)** |

**Founder time: about 2.5 hours a week.**
- About 8 minutes each weekday on the queue: scan and batch-approve the clean messages, then decide the ~4 flagged ones.
- About 1 hour a week reviewing and posting public replies by hand.
- 10 minutes for the carousels and a 30-minute Sunday review.

See `docs/run_sheet.md`.

---

## Repo map

```
run.py                   one command for everything
soultied/
  events.py              webhook router: schema check, idempotency, routing
  seat.py                Stage 2: waiting room, first-week plan, activity, streaks
  find.py                Stage 1: signals, scoring, reply drafts, carousels
  grow.py                Stage 3: Plus offer at the shared limit, quiet week, referral
  tz.py                  two-clock overlap, quiet hours (deterministic)
  pipeline.py            consent gate → draft → lint → queue → dispatch
  linter.py              brand & compliance linter
  llm.py                 Gemini / Claude / mock, privacy scrub, timeout, spend cap
  templates.py           pre-approved warm copy (every one passes the linter)
  art.py                 original pixel room and characters (SVG)
  scheduler.py           the worker
  metrics.py             numbers to watch per stage
web/                     standard-library HTTP server + single-file dashboard (Pixelify Sans bundled, OFL)
sim/                     event simulator, 4 failure scenarios, synthetic public posts
tests/                   32 tests: python run.py test
docs/                    run sheet, demo script, funnel model, stage map
```

## Taking it to production

1. Run `python run.py` on a small VPS behind HTTPS (for example Caddy). Keep the worker on with systemd.
2. Have the Soultied backend post events to `/webhook/events`. Add a shared-secret header check in `web/server.py` (`Handler.do_POST`).
3. Swap the mock dispatch in `pipeline.deliver_due()` for the email provider's API (Resend or Brevo free tier) and web push (VAPID).
4. Set `GEMINI_API_KEY` and keep `LLM_MONTHLY_CAP_INR`.
5. When volume grows, see "What breaks first at 10×" in `docs/run_sheet.md`.

Every user number in the case is illustrative. Prices and features are real as of November 2026. Every user and post in this repo is mock data.

---

## Submission pack

- **Deck (10 slides):** Soultied Slides artifact, exported as `Soultied_TeamSynarkaCore_Deck.pdf`
- **Demo video:** `Soultied_Demo_TeamSynarkaCore.mp4` (4:38, captioned run of this dashboard). The voice-over script is in `docs/demo_script.md`.
- **Run sheet:** `docs/run_sheet.md`, plus a print-ready one-page `docs/run_sheet.pdf`
- **Funnel model and stage map:** `docs/funnel_model.md`, `docs/stage_map.md`
- **Screenshots:** `docs/screenshots/`

![Founder Approval Dashboard](docs/screenshots/00_dashboard.png)
