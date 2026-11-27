# Full funnel map: trigger → what goes out → who sends it → the number we watch

| Stage | Trigger | What goes out | AI or code | Human checkpoint | Number we watch |
|---|---|---|---|---|---|
| **1 FIND** · listen | A public post about going long-distance, study abroad or watching together. The founder pastes it, or it comes from an open API (Stack Exchange, Bluesky). | Nothing yet. It's scored: draft, skip, or do-not-engage. | **Code:** keyword prefilter, risk filter (breakup, grief, self-harm, minors), deduplication. **AI:** intent and fit score. | — | Signals per week, % worth replying to |
| **1 FIND** · reply | Fit ≥ 60 and no risk flags | A helpful reply that answers the question first. Soultied is mentioned only if the community allows it, with founder disclosure and no links. | **AI:** adapts it to the post. **Code:** community rules, linter. | Founder approves, then **posts by hand** as themselves | Replies posted, sign-ups from replies |
| **1 FIND** · content | Weekly | A 4-card pixel carousel and caption in the brand palette and Pixelify Sans | **Code:** pixel art and template copy, linted | Founder approves and uploads by hand | Saves and shares per post, sign-ups |
| **1 FIND** · search (mapped) | Monthly | "`<service>` watch party" and long-distance answer pages for the 9 services | **AI:** first draft. **Code:** linter. | Founder edits and publishes | Search sign-ups, and their second-seat rate (38% today) |
| **2 SEAT** · invite | `place_created` | A warm invite preview based on why they came, plus a share message for the builder | **Code:** pre-approved templates. Contacts nobody. | Templates approved once | Join page opens → joins |
| **2 SEAT** · waiting room | No `partner_joined` by +6h, +24h, +48h | A nudge **to the builder only** (push, then email, then push), with a source-specific tip and a share message | **Code:** timing, consent, caps. **AI:** light personalising. | Every nudge approved | **Second seat ≤ 72h** |
| **2 SEAT** · first week | `partner_joined` | First letter in a window when both are free. Movie night in shared free time, with both local times. Day-3 fire check-in. Or an async plan (letter, voice note, doodle) when the clocks don't meet. | **Code:** overlap maths, quiet hours. **AI:** tone. | Approved | **Both back in week 2** |
| **3 GROW** · Plus | `limit_reached`, with both seats filled and both partners active | One offer tied to the exact moment. "One of you pays, you both get it." ₹149/₹1,199 (Razorpay code, no auto-renew) or $3.99/$29.99, plus the 7-day refund. | **Code:** eligibility, price by country, 14-day cooldown. **AI:** copy. | Approved. Withdrawn automatically on `plus_started`. | Plus starts within 30 days |
| **3 GROW** · quiet | `went_quiet` (7 days) | One gentle hello, no pitch | **Code:** 14-day cooldown | Approved | Week-4 couples |
| **3 GROW** · referral | Fire streak ≥ 7 days (both partners showed up) | A couple-to-couple invite to the consented user | **Code:** streak maths | Approved | Couples referred, Direct/WOM share |

Rules that hold at every stage:
- Consent is checked before drafting and again before sending.
- Messages arrive between 09:00 and 22:00 in the recipient's local time.
- At most one message per person per local day.
- Every draft passes the brand linter, or falls back to an approved template and is flagged.
- No auto-posting, ever.
