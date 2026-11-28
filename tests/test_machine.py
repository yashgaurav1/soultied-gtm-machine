"""End-to-end and unit tests. Run: python run.py test  (standard library unittest, no installs)."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

os.environ["LLM_PROVIDER"] = "mock"
os.environ["SOULTIED_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

from soultied import clock, config, db, events, find, linter, llm, metrics, pipeline, privacy, scheduler, seat, templates as T, tz  # noqa: E402
from sim import simulator as sim  # noqa: E402

UTC = timezone.utc


def ev(event, place, user, country="IN", tzname="Asia/Kolkata", consent=None, at=None, **kw):
    return sim.ev(event, at or clock.now(), place, user, country, tzname, kw.pop("source", "reddit"),
                  kw.pop("channel", "whatsapp"), consent or {"email": True, "push": True}, **kw)


class Base(unittest.TestCase):
    def setUp(self):
        config.LLM_PROVIDER = "mock"      # tests never call a live AI, even with a key in .env
        config.HOLDOUT_PCT = 0            # control group tested on its own below
        db.use(":memory:")
        llm.FAULTS.clear()
        if pipeline.OUTBOX.exists():
            pipeline.OUTBOX.unlink()

    def logs(self, tag):
        return db.q("SELECT * FROM log WHERE tag = ?", (tag,))

    def queue(self, **where):
        sql = "SELECT * FROM queue WHERE 1=1" + "".join(f" AND {k} = ?" for k in where)
        return db.q(sql, tuple(where.values()))


class TestTimezones(Base):
    def test_india_new_york_gets_a_weekend_movie_night_not_3am(self):
        start = datetime(2026, 11, 30, 6, 0, tzinfo=UTC)  # a Monday
        plan = tz.plan_mode("Asia/Kolkata", "America/New_York", start)
        self.assertEqual(plan["mode"], "live")
        slot = plan["movie_slot"]
        for name in ("Asia/Kolkata", "America/New_York"):
            h = slot.astimezone(ZoneInfo(name)).hour
            self.assertTrue(9 <= h <= 22, f"{name} hour {h} is not a waking hour")
        self.assertGreaterEqual(slot.astimezone(ZoneInfo("America/New_York")).weekday(), 5)

    def test_evening_only_people_in_kolkata_and_la_never_overlap(self):
        start = datetime(2026, 11, 30, 6, 0, tzinfo=UTC)
        plan = tz.plan_mode("Asia/Kolkata", "America/Los_Angeles", start, "19:00-23:00", "19:00-23:00")
        self.assertEqual(plan["shared_minutes_week"], 0)
        self.assertEqual(plan["mode"], "async")

    def test_delivery_never_lands_in_quiet_hours(self):
        three_am_ist = datetime(2026, 11, 28, 21, 30, tzinfo=UTC)  # 03:00 IST
        out = tz.deliver_at(three_am_ist, "Asia/Kolkata").astimezone(ZoneInfo("Asia/Kolkata"))
        self.assertEqual(out.hour, 9)
        late = datetime(2026, 11, 28, 17, 0, tzinfo=UTC)          # 22:30 IST
        out = tz.deliver_at(late, "Asia/Kolkata").astimezone(ZoneInfo("Asia/Kolkata"))
        self.assertEqual((out.day, out.hour), (29, 9))


class TestLinter(Base):
    def test_every_approved_template_passes(self):
        for k, v in T.INVITE_PREVIEW.items():
            self.assertTrue(linter.lint(v, "invite").ok, k)
        for h, (_ch, _t, body) in T.WAITING_NUDGE.items():
            body = body.format(source_tip=T.SOURCE_TIP["reddit"], share=T.SHARE_TEXT["default"].format(link="soultied.app/j/x"))
            self.assertTrue(linter.lint(body, "email").ok, h)
        for k, (_c, _t, body) in T.RITUAL.items():
            self.assertTrue(linter.lint(body.format(local_time="Sat 8:30 PM", streak=5), "email").ok, k)
        for limit in T.LIMIT_COPY:
            for country in ("IN", "US"):
                _c, _t, body = T.plus_offer(limit, country)
                self.assertTrue(linter.lint(body, "email", country).ok, (limit, country))
        self.assertTrue(linter.lint(T.WIN_BACK[2], "push").ok)
        self.assertTrue(linter.lint(T.REFERRAL[2], "email").ok)
        for k, v in T.REPLY_FALLBACK.items():
            self.assertTrue(linter.lint(v, "reddit_reply", public=True).ok, k)

    def test_catches_hype_jargon_logos_explicit_and_fake_testimonials(self):
        cases = {
            "hype": "Revolutionise your relationship and unlock premium engagement features.",
            "jargon": "Earn stitches tonight in your room.",
            "logo": "Watch together on ![netflix](logo.png)",
            "explicit": "After dark gets naked tonight.",
            "fake_testimonial": "Aanya and Rohan are real users who love Soultied.",
            "pressure": "Last chance: hurry, Plus is only today.",
        }
        for code, text in cases.items():
            r = linter.lint(text, "email")
            self.assertFalse(r.ok, code)
            self.assertIn(code, [i["code"] for i in r.issues], code)

    def test_explained_jargon_is_fine(self):
        self.assertTrue(linter.lint("You get stitches, little coins for decorating your room, every day.", "email").ok)
        self.assertTrue(linter.lint("After dark is a set of flirtier questions; it stays playful.", "email").ok)

    def test_wrong_country_price_fails(self):
        r = linter.lint("Plus is $3.99 a month.", "email", "IN")
        self.assertIn("price", [i["code"] for i in r.issues])
        self.assertTrue(linter.lint("Plus is ₹149 a month.", "email", "IN").ok)

    def test_public_reply_needs_founder_disclosure(self):
        r = linter.lint("Try Soultied, it syncs Netflix.", "reddit_reply", public=True)
        self.assertIn("disclosure", [i["code"] for i in r.issues])


class TestSeat(Base):
    def test_consent_off_blocks_and_logs_privacy_skip(self):
        events.ingest(ev("place_created", "plc_c", "usr_c", consent={"email": False, "push": False},
                         at=clock.now() - timedelta(hours=6, minutes=1)))
        scheduler.tick()
        self.assertEqual(len(self.logs("privacy_skip")), 1)
        self.assertEqual(self.queue(kind="waiting_nudge_6h"), [])

    def test_duplicate_events_never_double_nudge(self):
        e = ev("place_created", "plc_d", "usr_d", at=clock.now() - timedelta(hours=6, minutes=1))
        self.assertEqual(events.ingest(e)["status"], "processed")
        self.assertEqual(events.ingest(dict(e))["status"], "duplicate")
        scheduler.tick(); scheduler.tick()
        self.assertEqual(len(self.queue(kind="waiting_nudge_6h")), 1)
        self.assertEqual(len(db.q("SELECT * FROM jobs WHERE kind = 'waiting_nudge_6h'")), 1)

    def test_partner_joined_stops_nudges_immediately(self):
        events.ingest(ev("place_created", "plc_j", "usr_j1", at=clock.now() - timedelta(hours=6, minutes=1)))
        scheduler.tick()
        self.assertEqual(self.queue(kind="waiting_nudge_6h")[0]["status"], "pending")
        events.ingest(ev("partner_joined", "plc_j", "usr_j2", "US", "America/New_York"))
        self.assertEqual(self.queue(kind="waiting_nudge_6h")[0]["status"], "withdrawn")
        self.assertEqual(db.q("SELECT COUNT(*) n FROM jobs WHERE kind LIKE 'waiting_nudge%' AND status = 'pending'")[0]["n"], 0)

    def test_out_of_order_partner_before_room(self):
        events.ingest(ev("partner_joined", "plc_o", "usr_o2", "UK", "Europe/London"))
        r = events.ingest(ev("place_created", "plc_o", "usr_o1", at=clock.now() - timedelta(minutes=5)))
        self.assertEqual(r["result"]["nudges"], 0)
        self.assertTrue(self.logs("out_of_order"))

    def test_bad_event_is_rejected_not_crashing(self):
        r = events.ingest({"event": "place_created", "at": "nope", "place_id": "p", "user_id": "u",
                           "country": "IN", "timezone": "Mars/Base", "consent": {}})
        self.assertFalse(r["ok"])

    def test_zero_overlap_switches_to_async(self):
        events.ingest(ev("place_created", "plc_a", "usr_a1", active_hours="19:00-23:00"))
        r = events.ingest(ev("partner_joined", "plc_a", "usr_a2", "US", "America/Los_Angeles", active_hours="19:00-23:00"))
        self.assertEqual(r["result"]["mode"], "async")
        self.assertEqual(len(self.logs("async_switch")), 1)
        kinds = {j["kind"] for j in db.q("SELECT kind FROM jobs WHERE place_id = 'plc_a' AND status = 'pending'")}
        self.assertTrue({"ritual_async_plan", "ritual_async_voice", "ritual_async_doodle"} <= kinds)

    def test_ai_off_brand_twice_falls_back_and_flags(self):
        llm.FAULTS[:] = ["hype", "jargon"]
        events.ingest(ev("place_created", "plc_l", "usr_l", at=clock.now() - timedelta(hours=6, minutes=1)))
        scheduler.tick()
        item = self.queue(kind="waiting_nudge_6h")[0]
        self.assertEqual(item["origin"], "fallback")
        self.assertTrue(json.loads(item["extra"])["flag"])
        self.assertTrue(json.loads(item["lint"])["ok"])
        self.assertEqual(len(self.logs("lint_fail")), 2)

    def test_ai_timeout_falls_back(self):
        llm.FAULTS[:] = ["timeout"]
        events.ingest(ev("place_created", "plc_t", "usr_t", at=clock.now() - timedelta(hours=6, minutes=1)))
        scheduler.tick()
        self.assertEqual(self.queue(kind="waiting_nudge_6h")[0]["origin"], "fallback")
        self.assertTrue(self.logs("llm_timeout"))


class TestApprovalAndDispatch(Base):
    def _nudge(self):
        events.ingest(ev("place_created", "plc_q", "usr_q", at=clock.now() - timedelta(hours=6, minutes=1)))
        scheduler.tick()
        return self.queue(kind="waiting_nudge_6h")[0]

    def test_nothing_sends_without_approval(self):
        self._nudge()
        clock.advance(30)
        scheduler.tick()
        self.assertFalse(pipeline.OUTBOX.exists() and pipeline.OUTBOX.read_text(encoding="utf-8").strip())

    def test_approve_then_send_at_local_time(self):
        item = self._nudge()
        clock.set_now(clock.parse(item["send_at"]))
        self.assertTrue(pipeline.decide(item["id"], "approve")["ok"])
        scheduler.tick()
        self.assertEqual(db.one("SELECT status FROM queue WHERE id = ?", (item["id"],))["status"], "sent")

    def test_cannot_approve_failing_lint_until_edited(self):
        item = self._nudge()
        pipeline.decide(item["id"], "edit", "Unlock premium engagement now!!")
        self.assertFalse(pipeline.decide(item["id"], "approve")["ok"])
        pipeline.decide(item["id"], "edit", "Your room is ready, and your person's spot on the couch is still free.")
        self.assertTrue(pipeline.decide(item["id"], "approve")["ok"])

    def test_consent_withdrawn_before_send_stops_it(self):
        item = self._nudge()
        clock.set_now(clock.parse(item["send_at"]) - timedelta(minutes=1))
        pipeline.decide(item["id"], "approve")
        db.ex("UPDATE users SET consent_email = 0, consent_push = 0 WHERE user_id = 'usr_q'")
        clock.advance(1)
        scheduler.tick()
        self.assertEqual(db.one("SELECT status FROM queue WHERE id = ?", (item["id"],))["status"], "withdrawn")

    def test_pii_is_scrubbed_before_ai(self):
        s = llm.scrub("usr_20c4e8 in plc_7f3a91 mailed a@b.com, call +91 98765 43210, thanks u/someone")
        for leak in ("usr_20c4e8", "plc_7f3a91", "a@b.com", "98765", "u/someone"):
            self.assertNotIn(leak, s)


class TestGrow(Base):
    def _couple(self, pid, country="US", tzname="America/Chicago"):
        start = clock.now() - timedelta(days=4)
        events.ingest(ev("place_created", pid, pid + "_1", country, tzname, at=start))
        events.ingest(ev("partner_joined", pid, pid + "_2", country, tzname, at=start + timedelta(hours=1)))
        for d in range(4):
            for u in (pid + "_1", pid + "_2"):
                events.ingest(ev("letter_opened", pid, u, country, tzname, at=start + timedelta(days=d, hours=10)))

    def test_plus_offer_priced_by_country(self):
        self._couple("plc_us")
        self._couple("plc_in", "IN", "Asia/Kolkata")
        events.ingest(ev("limit_reached", "plc_us", "plc_us_1", "US", "America/Chicago", detail={"limit": "movie_nights"}))
        events.ingest(ev("limit_reached", "plc_in", "plc_in_1", "IN", "Asia/Kolkata", detail={"limit": "movie_nights"}))
        us = self.queue(place_id="plc_us", kind="plus_offer")[0]["body"]
        ind = self.queue(place_id="plc_in", kind="plus_offer")[0]["body"]
        self.assertIn("$3.99", us); self.assertNotIn("₹", us)
        self.assertIn("₹149", ind); self.assertIn("nothing renews by itself", ind)
        self.assertIn("One of you pays, you both get it", us)

    def test_no_offer_to_a_lonely_room(self):
        events.ingest(ev("place_created", "plc_solo", "usr_s"))
        r = events.ingest(ev("limit_reached", "plc_solo", "usr_s", detail={"limit": "movie_nights"}))
        self.assertFalse(r["result"]["offer"])
        self.assertEqual(self.queue(kind="plus_offer"), [])

    def test_plus_started_withdraws_pending_offer(self):
        self._couple("plc_p")
        events.ingest(ev("limit_reached", "plc_p", "plc_p_1", "US", "America/Chicago", detail={"limit": "escape_room"}))
        events.ingest(ev("plus_started", "plc_p", "plc_p_2", "US", "America/Chicago"))
        self.assertEqual(self.queue(kind="plus_offer")[0]["status"], "withdrawn")


class TestFind(Base):
    def test_sensitive_and_minor_posts_are_never_engaged(self):
        r1 = find.add_signal("manual_paste", "r/LongDistance", "We broke up last night", "after 2 years long distance")
        r2 = find.add_signal("manual_paste", "r/LongDistance", "I'm 16 and he moved for college", "long distance at school")
        self.assertEqual(r1["status"], "do_not_engage")
        self.assertEqual(r2["status"], "do_not_engage")
        self.assertEqual(self.queue(stage="FIND"), [])

    def test_helpful_reply_is_queued_never_posted(self):
        r = find.add_signal("manual_paste", "r/LongDistance", "Best way to watch Netflix together long distance?",
                            "She's in London, I'm in Bangalore and screen share lags.", "https://example.com/t/1")
        self.assertEqual(r["status"], "draft")
        item = self.queue(stage="FIND")[0]
        self.assertEqual(item["status"], "pending")
        body = item["body"].lower()
        if "soultied" in body:
            self.assertIn("i make soultied", body)

    def test_no_promo_community_gets_helpful_only_reply(self):
        find.add_signal("manual_paste", "r/studyAbroad", "Semester abroad and my boyfriend stays home",
                        "Worried about time zones and long distance.", "https://example.com/t/2")
        self.assertNotIn("soultied", self.queue(stage="FIND")[0]["body"].lower())

    def test_same_post_twice_is_skipped(self):
        find.add_signal("manual_paste", "r/LongDistance", "Long distance tips?", "moving abroad", "https://example.com/t/3")
        self.assertEqual(find.add_signal("manual_paste", "r/LongDistance", "Long distance tips?", "moving abroad",
                                         "https://example.com/t/3")["status"], "duplicate")

    def test_carousel_cards_are_on_brand(self):
        qid = find.make_carousel("second_seat")
        item = db.one("SELECT * FROM queue WHERE id = ?", (qid,))
        self.assertTrue(json.loads(item["lint"])["ok"])
        svg = (config.ROOT / "web" / json.loads(item["extra"])["cards"][0].lstrip("/")).read_text(encoding="utf-8")
        self.assertIn("Pixelify Sans", svg)
        for hexcode in ("#F4E8D0", "#2B1E1C"):
            self.assertIn(hexcode, svg)


class TestFullDemo(Base):
    def test_full_demo_runs_clean(self):
        out = sim.full_demo()
        self.assertEqual(db.q("SELECT COUNT(*) n FROM log WHERE tag IN ('job_error','worker')")[0]["n"], 0)
        self.assertGreaterEqual(len(self.logs("privacy_skip")), 1)
        self.assertGreaterEqual(len(self.logs("duplicate")), 2)
        self.assertGreaterEqual(len(self.logs("async_switch")), 1)
        self.assertGreaterEqual(len(self.logs("lint_fallback")), 1)
        clock.advance(72)
        scheduler.tick()
        self.assertEqual(db.q("SELECT COUNT(*) n FROM log WHERE tag = 'job_error'")[0]["n"], 0)


if __name__ == "__main__":
    unittest.main()


class TestProviders(Base):
    def test_gemini_response_is_parsed_and_metered(self):
        orig = (llm._post, config.LLM_PROVIDER)
        llm._post = lambda url, h, b: {"candidates": [{"content": {"parts": [{"text": "Your room is ready."}]}}],
                                       "usageMetadata": {"promptTokenCount": 400, "candidatesTokenCount": 30}}
        config.LLM_PROVIDER = "gemini"
        try:
            out = llm.complete("adapt", "BASE COPY:\nx\nCONTEXT:\ny")
            self.assertEqual(out["text"], "Your room is ready.")
            row = db.one("SELECT * FROM llm_usage ORDER BY id DESC LIMIT 1")
            self.assertEqual((row["tokens_in"], row["tokens_out"], row["provider"]), (400, 30, "gemini"))
        finally:
            llm._post, config.LLM_PROVIDER = orig

    def test_spend_cap_forces_templates(self):
        orig = config.LLM_PROVIDER
        config.LLM_PROVIDER = "gemini"
        db.ex("INSERT INTO llm_usage(at, provider, purpose, tokens_in, tokens_out, cost_inr, ok) VALUES (?,?,?,?,?,?,?)",
              (clock.iso(clock.now()), "gemini", "adapt", 0, 0, config.LLM_MONTHLY_CAP_INR + 1, 1))
        try:
            d = pipeline.draft(T.WIN_BACK[2], "ctx", "push")
            self.assertEqual(d["origin"], "fallback")
        finally:
            config.LLM_PROVIDER = orig


class TestBatchApproval(Base):
    def test_batch_approves_only_clean_product_messages(self):
        events.ingest(ev("place_created", "plc_b1", "usr_b1", at=clock.now() - timedelta(hours=6, minutes=1)))
        llm.FAULTS[:] = ["timeout"]
        events.ingest(ev("place_created", "plc_b2", "usr_b2", at=clock.now() - timedelta(hours=6, minutes=2)))
        scheduler.tick()
        find.add_signal("manual_paste", "r/LongDistance", "Long distance tips for moving abroad?", "visa came through", "https://e.x/1")
        r = pipeline.approve_clean()
        self.assertEqual(r["approved"], 1)
        statuses = {q["place_id"] or q["stage"]: q["status"] for q in db.q("SELECT * FROM queue WHERE status != 'auto'")}
        self.assertEqual(statuses["FIND"], "pending")      # public reply never batch-approved
        self.assertIn(db.one("SELECT status FROM queue WHERE place_id='plc_b2' AND kind='waiting_nudge_6h'")["status"], ("pending",))


class TestCutOffReplies(Base):
    def test_truncated_gemini_reply_is_discarded(self):
        orig = (llm._post, config.LLM_PROVIDER)
        llm._post = lambda url, h, b: {"candidates": [{"content": {"parts": [{"text": "You two just finished your fourth movie night this"}]},
                                                       "finishReason": "MAX_TOKENS"}], "usageMetadata": {}}
        config.LLM_PROVIDER = "gemini"
        try:
            with self.assertRaises(llm.LLMError):
                llm.complete("adapt", "BASE COPY:\nx\nCONTEXT:\ny")
        finally:
            llm._post, config.LLM_PROVIDER = orig

    def test_offer_that_drops_the_price_falls_back(self):
        orig = (llm._post, config.LLM_PROVIDER)
        llm._post = lambda url, h, b: {"candidates": [{"content": {"parts": [{"text": "You hit the movie limit. Plus has more nights."}]},
                                                       "finishReason": "STOP"}], "usageMetadata": {}}
        config.LLM_PROVIDER = "gemini"
        try:
            _c, _t, base = T.plus_offer("movie_nights", "US")
            d = pipeline.draft(base, "ctx", "email", "US", must_include=["One of you pays, you both get it", "$3.99", "$29.99"])
            self.assertEqual(d["origin"], "fallback")
            self.assertIn("$3.99", d["text"])
        finally:
            llm._post, config.LLM_PROVIDER = orig


class TestWeekTwoAndControl(Base):
    def _seat(self, pid, tz_a="Asia/Kolkata", tz_b="America/New_York"):
        events.ingest(ev("place_created", pid, pid + "_1", tzname=tz_a, at=clock.now() - timedelta(minutes=30)))
        return events.ingest(ev("partner_joined", pid, pid + "_2", "US", tz_b))

    def test_week_two_bridge_is_planned(self):
        self._seat("plc_wk")
        kinds = {j["kind"] for j in db.q("SELECT kind FROM jobs WHERE place_id = 'plc_wk' AND status = 'pending'")}
        self.assertIn("ritual_week_one", kinds)
        self.assertIn("ritual_movie_two", kinds)

    def test_streak_save_only_when_one_partner_is_missing(self):
        self._seat("plc_ss")
        clock.advance(72)
        events.ingest(ev("letter_opened", "plc_ss", "plc_ss_1"))
        job = db.one("SELECT * FROM jobs WHERE kind = 'ritual_streak_save' AND user_id = 'plc_ss_2'")
        self.assertIsNotNone(job)
        events.ingest(ev("letter_opened", "plc_ss", "plc_ss_2", "US", "America/New_York"))  # they showed up
        clock.set_now(clock.parse(job["due_at"]) + timedelta(minutes=1))
        scheduler.tick()
        self.assertEqual(self.queue(kind="ritual_streak_save"), [])

    def test_control_group_gets_no_nudges_and_lift_is_measured(self):
        config.HOLDOUT_PCT = 100
        events.ingest(ev("place_created", "plc_ctl", "usr_ctl", at=clock.now() - timedelta(hours=6, minutes=1)))
        scheduler.tick()
        self.assertEqual(self.queue(kind="waiting_nudge_6h"), [])
        self.assertTrue(self.logs("holdout"))
        config.HOLDOUT_PCT = 0
        events.ingest(ev("place_created", "plc_tr", "usr_tr"))
        events.ingest(ev("partner_joined", "plc_tr", "usr_tr2", "US", "America/New_York"))
        f = metrics.funnel()
        self.assertEqual((f["join_machine"], f["join_control"]), (100.0, 0.0))

    def test_holdout_split_is_about_ten_percent(self):
        config.HOLDOUT_PCT = 10
        share = sum(seat.in_holdout(f"plc_{i:05d}") for i in range(5000)) / 5000
        self.assertTrue(0.08 < share < 0.12, share)


class TestPrivacy(Base):
    def test_forget_erases_a_person_everywhere(self):
        events.ingest(ev("place_created", "plc_fg", "usr_fg", at=clock.now() - timedelta(hours=6, minutes=1)))
        scheduler.tick()
        r = privacy.forget("usr_fg")
        self.assertTrue(r["ok"])
        for table in ("users", "events", "activity", "jobs"):
            self.assertEqual(db.q(f"SELECT * FROM {table} WHERE user_id = 'usr_fg'"), [], table)
        self.assertEqual(db.q("SELECT * FROM queue WHERE user_id = 'usr_fg'"), [])
        self.assertIsNone(db.one("SELECT owner_id FROM places WHERE place_id = 'plc_fg'")["owner_id"])
        self.assertTrue(self.logs("forgotten"))

    def test_old_data_expires(self):
        events.ingest(ev("signed_up", "plc_old", "usr_old"))
        clock.advance(24 * (config.RETENTION_DAYS + 1))
        privacy.purge_old(force=True)
        self.assertEqual(db.q("SELECT * FROM events WHERE user_id = 'usr_old'"), [])
