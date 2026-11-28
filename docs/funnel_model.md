# Funnel model: why Stage 2 first, and what moves

Tags: `[Illustrative Case Data]` means the case PDF's made-up numbers. `[Assumed]` means our assumption. `[Verify with Source]` means it needs checking before we rely on it.

## Baseline: a typical four weeks `[Illustrative Case Data, p.6]`

| Step | Count | Step rate |
|---|---|---|
| Visited soultied.app | 11,550 | — |
| Signed up | 923 | 8.0% |
| Built a place | 697 | 75.5% |
| **Partner took the second seat** | 305 | **43.8%** |
| **Both came back in week 2** | 139 | **45.6%** |
| Started Plus within 30 days | 10 | 7.2% of week-2 couples |

The 8-week appendix (p.13) agrees: 42.6% join, 43.9% back in week 2, 7.3% Plus.

## Leak 1 is the cheapest win

Every four weeks, **392 rooms are built and stay empty**. A room someone has already built needs one good nudge. A brand-new couple from Stage 1 needs about **3 new sign-ups**, because 1 ÷ (75.5% × 43.8%) ≈ 3.0.

| Second-seat join rate | Extra whole couples / 4 wk | To get the same couples from Stage 1 instead |
|---|---|---|
| 43.8% → 50% | +44 | +132 sign-ups (+14%), about 1,650 more visits |
| → 55% | +78 | +237 sign-ups (+26%), about 2,970 more visits |
| → 60% | +113 | +343 sign-ups (+37%), about 4,290 more visits |

## Stage 1 is about *which* couples, not just how many `[Illustrative Case Data, p.13]`

| Source | Share of sign-ups | Second seat |
|---|---|---|
| Direct & word of mouth | 20% | **55%** |
| Reddit | 17% | **49%** |
| Instagram | 21% | 41% |
| Search | 28% | 38% |
| Product Hunt & directories | 14% | 27% |

The blended rate is 42.4%. Stage 1 aims at intent conversations, the Reddit-shaped and word-of-mouth-shaped sources, which bring whole couples. Stage 3's couple-to-couple invite feeds Direct/WOM, the best source of all.

## Scenarios (Plus rate held at 7.2%: we don't claim a Plus lift we haven't tested)

| Scenario | Rooms built | Join | Back in wk 2 | Plus couples / 4 wk | vs today |
|---|---|---|---|---|---|
| Today | 697 | 43.8% | 45.6% | 10.0 | 1.0× |
| Conservative | 732 (+5%) | 50% | 52% | 13.7 | 1.4× |
| **Base** | 767 (+10%) | 55% | 58% | **17.6** | **1.8×** |
| Bull | 802 (+15%) | 60% | 63% | 21.8 | 2.2× |

Lever assumptions `[Assumed]`:
- **Join rate +6 to +16 pts.** This comes from three things. Nudges at +6h, +24h and +48h with a ready-made share message. An invite preview matched to why the couple came. Stopping instantly when the partner joins. We'd check this against published benchmarks for reminder and re-invite flows `[Verify with Source]` and A/B test it in the first two weeks.
- **Week-2 return +6 to +17 pts.** The first week is planned around both partners' clocks: a first letter when both are awake, a weekend movie night, and a day-3 check-in on the fire. Couples who never share free time get an async plan instead of nothing.
- **Rooms built +5 to +15%** from Stage 1 replies and carousels. This is modest on purpose: replies are hand-posted and community-limited.
- **Plus upside.** With Stage 3's offer at the moment of a shared limit (Plus going from 7.2% to 9% of week-2 couples `[Assumed]`), the base case reaches about 22 Plus couples per 4 weeks.

## How we'd know it works by day 7, not day 70

| Stage | Number to watch | Day-7 read |
|---|---|---|
| SEAT | Rooms with both seats filled **within 72h** | Compare against the 43.8% baseline, split by source and by nudge (+6h / +24h / +48h) |
| SEAT | Both partners active on days 3 to 7 (an early sign of week-2 return) | Live plan vs async plan cohorts |
| FIND | Sign-ups per approved reply, and second-seat rate by source | Is the reply channel bringing Reddit-like couples (49%)? |
| GROW | Plus offers sent to couples who hit a shared limit, and starts within 7 days | Converting at the shared moment vs the 7.2% baseline |
| All | **Machine vs control** second-seat and week-2 rates (10% control group, no nudges) | The causal lift, live on the dashboard |
| Ops | Approval-queue minutes per day, linter catch rate, AI ₹ per approved message | Stays under 15 min/day and ₹800/month |

## Market evidence

- **Students abroad, worldwide.** UNESCO counts about 6.9M internationally mobile students (2023), up from 2.1M in 2000, and projects about 9M by 2030. More than 46% of those in OECD countries study in Australia, Canada, the UK or the US, and 58% come from Asia. These are the corridors the two-clock engine is built for.
- **How common long distance is.** A campus probability survey of 2,075 students in the *Journal of American College Health* found 34.2% of romantically involved students were long-distance `[Verify with Source]`. An emerging-adults sample found 36.5%.
- **Rough size of the window `[Assumed]`.** 6.9M students abroad × 40% in a relationship × half leaving a partner behind ≈ **1.4M couples a year** start apart around study abroad alone. That's before job moves, visa waits and couples who met online.

- **Indian students abroad.** The Ministry of External Affairs reported over 1.8 million Indian students studying abroad across 153 countries in 2025, while university enrolments fell 5.7%. This is the IN ↔ US/UK/CA/AU corridor the time-zone engine is built for. `[Verify with Source: MEA Parliament reply, Dec 2025]`
- **The case's US figures.** About 14 million people in long-distance relationships (2005 and 2015) and 75% of engaged couples have been long-distance at some point. These are old and US-only. We found no recent peer-reviewed global prevalence figure. Blog statistics were left out on purpose. `[Verify with Source]`
- **Platform reality.** Reddit retired RSS on 13 Nov 2026 and is ending public Data API access in March 2027. Commercial use needs an agreement. This is why FIND uses founder-pasted threads plus open APIs only.
