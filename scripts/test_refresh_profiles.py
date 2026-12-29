import datetime as dt
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from argparse import Namespace
from pathlib import Path

import refresh_profiles as R

ZW = "\u200c"
FEED = """<?xml version="1.0"?><rss xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>
<title>پادکست آزمایشی</title>
<description>این برنامه هر هفته درباره‌ی تاریخ شهرهای قدیمی ایران و داستان آدم‌هایی که در آن‌ها زندگی کرده‌اند گفت‌وگو می‌کند و با مورخان و باستان‌شناسان مصاحبه دارد.</description>
<itunes:author>سازنده</itunes:author><itunes:owner><itunes:email>secret@example.com</itunes:email></itunes:owner>
<item><title>قسمت ۳: بازار کهن شیراز</title><pubDate>Tue, 03 Mar 2026 10:00:00 GMT</pubDate><description>در این قسمت درباره‌ی بازار وکیل و تاجران قدیمی شیراز حرف می‌زنیم.</description><enclosure url="https://cdn.example.com/secret.mp3"/></item>
<item><title>قسمت ۲: کاروانسراها</title><pubDate>Tue, 03 Feb 2026 10:00:00 GMT</pubDate><description>کاروانسراهای مسیر ابریشم و زندگی مسافران آن‌ها.</description></item>
<item><title>قسمت ۱: آغاز</title><pubDate>Tue, 03 Jan 2026 10:00:00 GMT</pubDate><description>معرفی برنامه و مهمان اول.</description></item>
</channel></rss>"""

GOOD = {"hashtags": ["پادکست_فارسی", "تاریخ_ایران", "شیراز"], "sections": [{
    "heading": "تاریخ شهرها از زبان مردمانش",
    "text": "این برنامه روایتی هفتگی از تاریخ شهرهای قدیمی ایران است و بیشتر به زندگی مردمی می‌پردازد که در این شهرها روزگار گذرانده‌اند. گفت‌وگو با مورخان و باستان‌شناسان ستون اصلی هر قسمت است.",
    "quotes": ["هر هفته درباره‌ی تاریخ شهرهای قدیمی ایران", "با مورخان و باستان‌شناسان مصاحبه دارد"],
}]}

PAGE = f"""---
title: "آزمایشی"
slug: "demo"
rss: "https://example.test/feed.xml"
episode_count: 3
logo: "/assets/img/podcasts/demo.webp"
---

# آزمایشی

متن دستی من که نباید عوض شود.

## تازه‌ترین قسمت‌ها
- [قسمت ۳](https://example.test/3)

## لینک{ZW}های مرتبط و ارتباطات

- [سایت](https://example.test)

> این صفحه بر اساس اطلاعات عمومی منتشرشده‌ی پادکست شما (فید RSS) تهیه شده است.
"""


def feed_root():
    return ET.fromstring(FEED)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "_podcasts").mkdir()
        (root / "_data").mkdir()
        self.old = (R.PODS, R.STATE, R.REPORT, R.HIST, R.REVIEW, R.BATCHES, R.DASHBOARD)
        R.PODS, R.STATE, R.REPORT = root / "_podcasts", root / "_data" / "s.json", root / "r.md"
        R.HIST = root / "_data" / "hist"
        R.BATCHES = root / "b.md"
        R.DASHBOARD = root / "_data" / "refresh_dashboard.json"
        R.REVIEW = False                 # بازبینی فقط در کلاس‌های مخصوص خودش روشن می‌شود
        R._corpus_cache = None
        self.page = R.PODS / "demo.md"
        self.page.write_text(PAGE, encoding="utf-8")
        self.args = Namespace(limit=5, max_feeds=10, interval_days=90, minutes=5, pause=0,
                              only="", dry_run=False, new_cycle=False)
        self.calls = 0
        self.models_seen = []
        self.old_models = R.MODELS
        R.MODELS = ["lite"]
        self.old_regen = R.REGENERATE
        R.REGENERATE = True

    def tearDown(self):
        R.PODS, R.STATE, R.REPORT, R.HIST, R.REVIEW, R.BATCHES, R.DASHBOARD = self.old
        R._corpus_cache = None
        R.MODELS = self.old_models
        R.REGENERATE = self.old_regen
        self.tmp.cleanup()

    def gen(self, resp=GOOD):
        def f(prompt, model=None):
            self.calls += 1
            self.models_seen.append(model)
            if isinstance(resp, Exception):
                raise resp
            return resp
        return f

    def go(self, gen=None, args=None, now=None):
        return R.run(args or self.args, generate=gen or self.gen(), get_feed=lambda u: feed_root(),
                     now=now or dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc))


class Extraction(Base):
    def test_no_audio_url_or_email_reach_the_prompt(self):
        info = R.extract(feed_root())
        prompt = R.build_prompt(info, {"status": "فعال"}, "")
        self.assertNotIn("secret.mp3", prompt)
        self.assertNotIn("secret@example.com", prompt)
        self.assertEqual(info["recent"][0]["title"], "قسمت ۳: بازار کهن شیراز")   # جدیدترین اول

    def test_norm_handles_persian_variants(self):
        self.assertEqual(R.norm("كتاب ۱۲ ي"), R.norm("کتاب 12 ی"))
        self.assertEqual(R.norm(f"می{ZW}خواهم، رفت!"), R.norm("می خواهم رفت"))


class Validation(Base):
    src = R.norm(FEED)

    def test_normalizes_array_shaped_model_response(self):
        self.assertEqual(R.normalize_model_response(GOOD["sections"]), {"sections": GOOD["sections"]})
        self.assertEqual(R.normalize_model_response(GOOD), GOOD)
        self.assertEqual(R.normalize_model_response(None), {"sections": []})

    def test_accepts_supported_section(self):
        ok, why = R.validate(GOOD["sections"], self.src, "")
        self.assertEqual(len(ok), 1, why)

    def test_rejects_without_evidence(self):
        bad = [{**GOOD["sections"][0], "quotes": ["این جمله هیچ‌جا در فید وجود ندارد و ساختگی است"]}]
        self.assertEqual(R.validate(bad, self.src, "")[0], [])

    def test_rejects_url_heading_and_markdown(self):
        s = GOOD["sections"][0]
        for bad in ({**s, "text": s["text"] + " https://x.com"}, {**s, "heading": f"لینک{ZW}های مرتبط"},
                    {**s, "text": "> " + s["text"]}, {**s, "text": s["text"] + "\n\n## عنوان دیگر"}):
            self.assertEqual(R.validate([bad], self.src, "")[0], [])

    def test_rejects_copy_of_existing_body(self):
        body = R.norm(GOOD["sections"][0]["text"])
        self.assertEqual(R.validate(GOOD["sections"], self.src, body)[0], [])


class RichOutput(Base):
    src = R.norm(FEED)

    def test_bold_bullets_and_two_paragraphs_are_allowed(self):
        s = GOOD["sections"][0]
        rich = {**s, "text": s["text"] + "\n\nاز کجا شروع کنیم؟\n\n- **قسمت 3: بازار کهن شیراز** — درباره‌ی بازار وکیل و تاجران قدیمی."}
        ok, why = R.validate([rich], self.src, "", 3)
        self.assertEqual(len(ok), 1, why)

    def test_invented_number_and_hype_are_rejected(self):
        s = GOOD["sections"][0]
        for bad in (s["text"] + " این برنامه از سال 1350 ساخته شده است.", s["text"] + " این بهترین پادکست تاریخی است."):
            self.assertEqual(R.validate([{**s, "text": bad}], self.src, "", 3)[0], [])

    def test_number_present_in_feed_is_fine(self):
        s = GOOD["sections"][0]
        ok, why = R.validate([{**s, "text": s["text"] + " تا این‌جا 3 قسمت منتشر شده است."}], self.src, "", 3)
        self.assertEqual(len(ok), 1, why)

    def test_hashtags_cleaned_and_skipped_when_page_has_them(self):
        self.assertEqual(R.clean_hashtags(["#پادکست فارسی", "تاریخ_ایران", "x y!", "شیراز"], ""),
                         ["پادکست_فارسی", "تاریخ_ایران", "شیراز"])
        self.assertEqual(R.clean_hashtags(["الف‌ب", "ج‌د", "هـو"], "#الف #ب"), [])
        self.assertEqual(R.clean_hashtags(["فقط_یکی"], ""), [])

    def test_block_contains_hashtag_line_and_system_prompt_has_reference(self):
        self.assertEqual(self.go(), 0)
        new = self.page.read_text(encoding="utf-8")
        self.assertIn("#پادکست_فارسی #تاریخ_ایران #شیراز", new)
        sp = R.system_prompt()
        self.assertIn("صفحه‌ی مرجع", sp)
        self.assertIn("refresh-body-3", sp)


class Cascade(Base):
    def seq(self, *outs):
        """به هر مدل به‌ترتیب یک خروجی (یا خطا) می‌دهد."""
        table = dict(zip(["lite", "mid", "pro"], outs))
        def f(prompt, model=None):
            self.models_seen.append(model)
            r = table[model]
            if isinstance(r, Exception):
                raise r
            return r
        return f

    def test_lite_accepted_stronger_never_called(self):
        R.MODELS = ["lite", "mid", "pro"]
        self.go(gen=self.seq(GOOD, GOOD, GOOD))
        self.assertEqual(self.models_seen, ["lite"])
        self.assertIn(R.BEGIN, self.page.read_text(encoding="utf-8"))

    def test_rejected_by_lite_escalates_to_next(self):
        R.MODELS = ["lite", "mid", "pro"]
        bad = {"sections": [{**GOOD["sections"][0], "quotes": ["ساختگی و بدون شاهد در فید اصلی هیچ‌جا"]}]}
        self.go(gen=self.seq(bad, GOOD, GOOD))
        self.assertEqual(self.models_seen, ["lite", "mid"])
        self.assertIn(R.BEGIN, self.page.read_text(encoding="utf-8"))

    def test_quota_of_one_model_moves_on_and_is_remembered(self):
        R.MODELS = ["lite", "mid"]
        self.go(gen=self.seq(R.QuotaExceeded("429"), GOOD))
        self.assertEqual(self.models_seen, ["lite", "mid"])
        self.assertIn(R.BEGIN, self.page.read_text(encoding="utf-8"))

    def test_all_models_exhausted_stops_without_writing(self):
        R.MODELS = ["lite", "mid"]
        self.go(gen=self.seq(R.QuotaExceeded("429"), R.QuotaExceeded("429")))
        self.assertNotIn(R.BEGIN, self.page.read_text(encoding="utf-8"))

    def test_wrong_model_name_404_is_skipped(self):
        R.MODELS = ["lite", "mid"]
        self.go(gen=self.seq(R.GeminiFatal("HTTP 404"), GOOD))
        self.assertIn(R.BEGIN, self.page.read_text(encoding="utf-8"))

    def test_thin_output_on_rich_source_escalates_but_thin_source_does_not(self):
        R.MODELS = ["lite", "mid"]
        self.assertTrue(len(R.source_text(R.extract(feed_root()))) < R.RICH_SOURCE_CHARS)
        self.go(gen=self.seq(GOOD, GOOD))
        self.assertEqual(self.models_seen, ["lite"])          # منبع کم‌حجم: خروجی کوتاه عادی است


class Providers(Base):
    def test_spec_parsing(self):
        self.assertEqual(R.split_spec("deepseek:deepseek-chat"), ("deepseek", "deepseek-chat"))
        self.assertEqual(R.split_spec("gemini:abc"), ("gemini", "abc"))
        self.assertEqual(R.split_spec("gemini-3.5-flash-lite"), ("gemini", "gemini-3.5-flash-lite"))

    def test_model_without_key_is_dropped_not_fatal(self):
        import os
        R.MODELS = ["deepseek:x", "g1"]
        old = {k: os.environ.pop(k, None) for k in ("GEMINI_API_KEY", "DEEPSEEK_API_KEY")}
        os.environ["GEMINI_API_KEY"] = "k"
        called = []
        orig = R.dispatch
        R.dispatch = lambda p, spec, keys: (called.append(spec), GOOD)[1]
        try:
            R.run(self.args, get_feed=lambda u: feed_root(), now=dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc))
        finally:
            R.dispatch = orig
            os.environ.pop("GEMINI_API_KEY", None)
            for k, v in old.items():
                if v is not None:
                    os.environ[k] = v
        self.assertEqual(called, ["g1"])


class OlderTitles(Base):
    def test_older_titles_reach_prompt_and_count_as_source(self):
        items = "".join(f"<item><title>قسمت {i}: موضوع شماره {i}</title><pubDate>Tue, {1+i%27:02d} Jan 2025 10:00:00 GMT</pubDate></item>" for i in range(40))
        root = R.ET.fromstring(FEED.replace("</channel>", items + "</channel>")) if hasattr(R, "ET") else None
        import xml.etree.ElementTree as ET
        root = ET.fromstring(FEED.replace("</channel>", items + "</channel>"))
        info = R.extract(root)
        self.assertTrue(info["older_titles"])
        self.assertIn(info["older_titles"][0], R.build_prompt(info, {}, ""))
        self.assertIn(R.norm(info["older_titles"][0]), R.norm(R.source_text(info)))


class Polish(Base):
    def setUp(self):
        super().setUp()
        self.old_polish = R.POLISH
        R.POLISH = True

    def tearDown(self):
        R.POLISH = self.old_polish
        super().tearDown()

    def test_better_polish_replaces_draft(self):
        s = GOOD["sections"][0]
        better = {"hashtags": GOOD["hashtags"], "sections": [{**s, "text": s["text"] + " گفت‌وگو با مورخان و باستان‌شناسان در هر قسمت ادامه دارد و بازار وکیل نیز مرور می‌شود."}]}
        outs = iter([GOOD, better])
        self.go(gen=lambda p, m=None: next(outs))
        self.assertIn("بازار وکیل نیز مرور", self.page.read_text(encoding="utf-8"))

    def test_invalid_or_shorter_polish_keeps_draft(self):
        short = {"hashtags": [], "sections": [{**GOOD["sections"][0], "text": "کوتاه " * 21}]}
        outs = iter([GOOD, short])
        self.go(gen=lambda p, m=None: next(outs))
        new = self.page.read_text(encoding="utf-8")
        self.assertIn("روایتی هفتگی از تاریخ", new)
        self.assertNotIn("کوتاه کوتاه", new)

    def test_polish_failure_keeps_draft(self):
        calls = []
        def f(p, m=None):
            calls.append(1)
            if len(calls) == 2:
                raise R.QuotaExceeded("429")
            return GOOD
        self.go(gen=f)
        self.assertIn("روایتی هفتگی از تاریخ", self.page.read_text(encoding="utf-8"))


class Protection(Base):
    def test_rich_manual_page_is_skipped(self):
        rich = PAGE.replace("متن دستی من که نباید عوض شود.", "\n\n".join(f"## بخش {i}\n\nمتن دستی غنی شماره {i}. " * 1 for i in range(5)))
        self.page.write_text(rich, encoding="utf-8")
        self.go()
        self.assertEqual(self.calls, 0)
        self.assertEqual(self.page.read_text(encoding="utf-8"), rich)

    def test_much_shorter_new_block_keeps_old_one(self):
        long_ok = {**GOOD, "sections": [{**GOOD["sections"][0], "text": GOOD["sections"][0]["text"] * 3}]}
        self.go(gen=self.gen(long_ok))
        first = self.page.read_text(encoding="utf-8")
        self.assertIn(R.BEGIN, first)
        self.go(gen=self.gen(GOOD), now=dt.datetime(2027, 3, 5, tzinfo=dt.timezone.utc))
        self.assertEqual(self.page.read_text(encoding="utf-8"), first)


class DashboardIndex(Base):
    def test_admin_created_page_is_reported_as_manual(self):
        content = PAGE.replace('slug: "demo"', 'slug: "demo"\ncreated_by: admin')
        self.page.write_text(content, encoding="utf-8")
        data = R.write_dashboard_index(dt.datetime(2026, 12, 29, tzinfo=dt.timezone.utc))
        self.assertEqual(data["totals"]["manual"], 1)
        self.assertEqual(data["items"][0]["status"], "manual")
        self.assertEqual(data["items"][0]["permalink"], "/podcasts/demo/")

    def test_admin_created_page_is_not_auto_enriched(self):
        content = PAGE.replace('slug: "demo"', 'slug: "demo"\ncreated_by: admin')
        self.page.write_text(content, encoding="utf-8")
        self.go()
        self.assertEqual(self.calls, 0)
        self.assertNotIn(R.BEGIN, self.page.read_text(encoding="utf-8"))
        self.assertEqual(R.load_state()["podcasts"]["demo"]["result"], "skipped")

    def test_queue_page_is_reported_as_pending(self):
        data = R.write_dashboard_index()
        self.assertEqual(data["totals"]["pending"], 1)
        self.assertEqual(data["items"][0]["status"], "pending")

    def test_manager_excluded_page_is_protected_and_not_queued(self):
        st = {"cycle": {}, "queue": ["demo"], "podcasts": {"demo": {"auto_refresh_disabled": True}}}
        R.save_state(st)
        data = R.write_dashboard_index()
        self.assertEqual(data["items"][0]["status"], "protected")
        self.assertIn("خارج شده", data["items"][0]["reason"])
        R.plan(st, {"demo": (0, 100, 0)}, dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc), 90, True)
        self.assertEqual(st["queue"], [])


class QueueOrder(Base):
    def test_active_before_stopped_and_only_with_write_enters_pr(self):
        st = {"cycle": {}, "queue": [], "podcasts": {}}
        pages = {"a-stopped": (0, 100, 1), "b-active": (0, 900, 0), "c-active": (0, 200, 0), "d-stopped": (0, 50, 1)}
        R.plan(st, pages, dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc), 90, True)
        self.assertEqual(st["queue"], ["c-active", "b-active", "d-stopped", "a-stopped"])

    def test_excluded_page_stays_out_when_a_new_cycle_starts(self):
        st = {"cycle": {}, "queue": [], "podcasts": {"skip-me": {"auto_refresh_disabled": True}}}
        pages = {"skip-me": (0, 100, 0), "keep-me": (0, 200, 0)}
        R.plan(st, pages, dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc), 90, True)
        self.assertEqual(st["queue"], ["keep-me"])

    def test_only_without_dry_run_writes_page_but_not_queue(self):
        self.go(args=Namespace(**{**vars(self.args), "only": "demo"}))
        self.assertIn(R.BEGIN, self.page.read_text(encoding="utf-8"))
        self.assertEqual(R.load_state()["queue"], [])


class NoRewrite(Base):
    def test_existing_block_is_never_regenerated_by_default(self):
        self.go()
        first = self.page.read_text(encoding="utf-8")
        R.REGENERATE = False
        calls_before = self.calls
        self.go(now=dt.datetime(2027, 6, 1, tzinfo=dt.timezone.utc), args=Namespace(**{**vars(self.args), "new_cycle": True}))
        self.assertEqual(self.calls, calls_before)
        self.assertEqual(self.page.read_text(encoding="utf-8"), first)

    def test_only_forces_regeneration_even_when_off(self):
        self.go()
        R.REGENERATE = False
        n = self.calls
        self.go(args=Namespace(**{**vars(self.args), "only": "demo"}))
        self.assertEqual(self.calls, n + 1)


class ExportImport(Base):
    def test_export_builds_inputs_without_calling_a_model_or_writing_pages(self):
        out = Path(self.tmp.name) / "inputs.json"
        before = self.page.read_text(encoding="utf-8")
        R.run(Namespace(**{**vars(self.args), "export_inputs": str(out), "only": "demo"}),
              get_feed=lambda u: feed_root(), now=dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc))
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertIn("demo", data["items"])
        self.assertIn("بازار کهن شیراز", data["items"]["demo"]["prompt"])
        self.assertIn("refresh-body-3", data["system"])
        self.assertEqual(self.page.read_text(encoding="utf-8"), before)

    def test_from_file_applies_valid_answer_and_rejects_invalid(self):
        good = Path(self.tmp.name) / "a.json"
        good.write_text(json.dumps({"answers": {"demo": GOOD}}, ensure_ascii=False), encoding="utf-8")
        R.run(Namespace(**{**vars(self.args), "from_file": str(good)}),
              get_feed=lambda u: feed_root(), now=dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc))
        self.assertIn(R.BEGIN, self.page.read_text(encoding="utf-8"))

    def test_from_file_with_fabricated_quote_is_rejected(self):
        s = {**GOOD["sections"][0], "quotes": ["این جمله هیچ‌جا در فید وجود ندارد و ساختگی است"]}
        bad = Path(self.tmp.name) / "b.json"
        bad.write_text(json.dumps({"demo": {"sections": [s], "hashtags": []}}, ensure_ascii=False), encoding="utf-8")
        R.run(Namespace(**{**vars(self.args), "from_file": str(bad)}),
              get_feed=lambda u: feed_root(), now=dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc))
        self.assertNotIn(R.BEGIN, self.page.read_text(encoding="utf-8"))


class Writing(Base):
    def test_only_the_block_changes_and_it_lands_before_links(self):
        self.assertEqual(self.go(), 0)
        new = self.page.read_text(encoding="utf-8")
        a, b = new.index(R.BEGIN), new.index(R.END) + len(R.END)
        self.assertEqual(new.replace(new[a:b], "").replace("\n\n\n", "\n\n").split("لینک")[0].count("متن دستی"), 1)
        self.assertLess(new.index(R.END), new.index("## لینک"))
        self.assertTrue(new.startswith(PAGE.split("# آزمایشی")[0]))        # Front Matter بدون تغییر
        self.assertIn("متن دستی من که نباید عوض شود.", new)
        self.assertEqual(R.without_block(new).split(), PAGE.split())       # بیرون از بلوک عیناً همان

    def test_second_run_is_a_noop_without_gemini(self):
        self.go()
        first = self.page.read_text(encoding="utf-8")
        calls = self.calls
        self.go(now=dt.datetime(2027, 3, 5, tzinfo=dt.timezone.utc))      # چرخه‌ی بعد
        self.assertEqual(self.page.read_text(encoding="utf-8"), first)
        self.assertEqual(self.calls, calls)                                # اثر انگشت یکسان: بدون Gemini

    def test_manual_edit_inside_block_is_respected(self):
        self.go()
        edited = self.page.read_text(encoding="utf-8").replace("روایتی هفتگی", "روایتی دستی")
        self.page.write_text(edited, encoding="utf-8")
        calls = self.calls
        self.go(args=Namespace(**{**vars(self.args), "only": "demo"}))
        self.assertEqual(self.page.read_text(encoding="utf-8"), edited)
        self.assertEqual(self.calls, calls)

    def test_opt_out_and_draft_are_skipped(self):
        self.page.write_text(PAGE.replace('slug: "demo"', 'slug: "demo"\nauto_refresh: false'), encoding="utf-8")
        before = self.page.read_text(encoding="utf-8")
        self.go()
        self.assertEqual(self.page.read_text(encoding="utf-8"), before)
        self.assertEqual(self.calls, 0)

    def test_dry_run_writes_nothing(self):
        self.go(args=Namespace(**{**vars(self.args), "dry_run": True}))
        self.assertEqual(self.page.read_text(encoding="utf-8"), PAGE)
        self.assertFalse(R.STATE.exists())
        self.assertIn("```markdown", R.REPORT.read_text(encoding="utf-8"))

    def test_rejected_output_changes_nothing(self):
        self.go(gen=self.gen({"sections": [{"heading": GOOD["sections"][0]["heading"],
                                            "text": GOOD["sections"][0]["text"], "quotes": ["ساختگی ساختگی ساختگی ساختگی"]}]}))
        self.assertEqual(self.page.read_text(encoding="utf-8"), PAGE)

    def test_crlf_files_keep_crlf(self):
        self.page.write_bytes(PAGE.replace("\n", "\r\n").encode("utf-8"))
        self.go()
        raw = self.page.read_bytes().decode("utf-8")
        self.assertNotIn("\r\r", raw)
        self.assertEqual(raw.count("\n"), raw.count("\r\n"))


class QueueAndQuota(Base):
    def add(self, n):
        for i in range(n):
            (R.PODS / f"p{i}.md").write_text(PAGE.replace('slug: "demo"', f'slug: "p{i}"'), encoding="utf-8")

    def test_quota_429_stops_and_keeps_the_rest_queued(self):
        self.add(3)
        n = {"i": 0}

        def gen(prompt, model=None):
            n["i"] += 1
            if n["i"] == 2:
                raise R.QuotaExceeded("429")
            return GOOD
        self.go(gen=gen)
        st = json.loads(R.STATE.read_text(encoding="utf-8"))
        self.assertEqual(len(st["queue"]), 3)            # demo + p0..p2 = 4، یکی انجام شد
        self.assertEqual(sum(1 for v in st["podcasts"].values() if v.get("result") == "updated"), 1)

    def test_transient_model_timeout_does_not_abort_the_batch(self):
        self.add(1)
        R.MODELS = ["lite", "strong"]
        calls = {"n": 0}

        def gen(prompt, model=None):
            calls["n"] += 1
            if calls["n"] <= 2:
                raise RuntimeError("TimeoutError: read timed out")
            return GOOD

        args = Namespace(**{**vars(self.args), "only": "demo,p0"})
        R.run(args, generate=gen, get_feed=lambda u: feed_root(),
              now=dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc))
        report = R.REPORT.read_text(encoding="utf-8")
        self.assertIn("❌ خطا (1)", report)
        self.assertIn("✅ موفق (1)", report)
        self.assertEqual(calls["n"], 3)

    def test_daily_limit_spreads_work_over_days(self):
        self.add(4)                                       # 5 صفحه
        a = Namespace(**{**vars(self.args), "limit": 2})
        self.go(args=a)
        self.assertEqual(self.calls, 2)
        self.go(args=a, now=dt.datetime(2026, 12, 2, tzinfo=dt.timezone.utc))
        self.assertEqual(self.calls, 4)
        st = json.loads(R.STATE.read_text(encoding="utf-8"))
        self.assertEqual(st["cycle"]["started"][:10], "2026-12-01")   # چرخه‌ی جدید شروع نشد
        self.assertEqual(len(st["queue"]), 1)

    def test_idle_between_cycles(self):
        self.go()
        calls = self.calls
        self.go(now=dt.datetime(2026, 12, 20, tzinfo=dt.timezone.utc))   # هنوز ۹۰ روز نشده
        self.assertEqual(self.calls, calls)

    def test_new_podcast_jumps_the_queue_mid_cycle(self):
        self.go()
        (R.PODS / "fresh.md").write_text(PAGE.replace('slug: "demo"', 'slug: "fresh"'), encoding="utf-8")
        self.go(now=dt.datetime(2026, 12, 2, tzinfo=dt.timezone.utc))
        self.assertIn("fresh", json.loads(R.STATE.read_text(encoding="utf-8"))["podcasts"])

    def test_fetch_error_retried_once_more_then_dropped(self):
        def bad(u):
            raise RuntimeError("HTTP 404")
        for d in (1, 2, 3):
            R.run(self.args, generate=self.gen(), get_feed=bad, now=dt.datetime(2026, 12, d, tzinfo=dt.timezone.utc))
        st = json.loads(R.STATE.read_text(encoding="utf-8"))
        self.assertEqual(st["queue"], [])
        self.assertEqual(self.calls, 0)
        self.assertEqual(self.page.read_text(encoding="utf-8"), PAGE)


if __name__ == "__main__":
    unittest.main()


BAD_SENT = " با مدیریت و اجرای هدی میر درباره‌ی تاریخ شهرهای قدیمی ایران گفت‌وگو می‌کند."
CLEAN_TEXT = ("این برنامه هر هفته درباره‌ی تاریخ شهرهای قدیمی ایران و داستان آدم‌هایی که در آن‌ها زندگی کرده‌اند گفت‌وگو می‌کند "
              "و با مورخان و باستان‌شناسان مصاحبه دارد.")


def draft(text, tags=None):
    return {"hashtags": tags if tags is not None else GOOD["hashtags"],
            "sections": [{"heading": "تاریخ شهرها از زبان مردمانش", "text": text, "quotes": GOOD["sections"][0]["quotes"]}]}


class SelfReview(Base):
    def setUp(self):
        super().setUp()
        R.REVIEW = True
        R._corpus_cache = {"مدیریت", "اجرای"}      # واژه‌های رایجِ «کل ریپو»؛ فقط اسم/غلط باید مشکوک بماند

    def test_review_round_removes_invented_name(self):
        outs = iter([draft(CLEAN_TEXT + BAD_SENT), draft(CLEAN_TEXT)])
        self.go(gen=lambda p, m=None: next(outs))
        new = self.page.read_text(encoding="utf-8")
        self.assertIn(R.BEGIN, new)
        self.assertNotIn("هدی میر", new)

    def test_review_fixes_typo(self):
        typo = CLEAN_TEXT + " با نگاهی ژورژالیستی و تحلیلی پیش می‌رود."
        outs = iter([draft(typo), draft(CLEAN_TEXT)])
        self.go(gen=lambda p, m=None: next(outs))
        self.assertNotIn("ژورژالیستی", self.page.read_text(encoding="utf-8"))

    def test_unfixable_name_is_cut_deterministically(self):
        self.go(gen=self.gen(draft(CLEAN_TEXT + BAD_SENT)))          # مدل هرچه بگوییم همان را برمی‌گرداند
        new = self.page.read_text(encoding="utf-8")
        self.assertIn(R.BEGIN, new)
        self.assertNotIn("هدی میر", new)
        self.assertIn("مورخان و باستان‌شناسان", new)
        self.assertIn("fixed", R.REPORT.read_text(encoding="utf-8"))

    def test_review_failure_still_cuts_flagged_sentence(self):
        n = {"i": 0}

        def f(p, m=None):
            n["i"] += 1
            if n["i"] > 1:
                raise R.QuotaExceeded("429")
            return draft(CLEAN_TEXT + BAD_SENT)
        self.go(gen=f)
        self.assertNotIn("هدی میر", self.page.read_text(encoding="utf-8"))

    def test_nothing_left_after_cut_is_held_not_written(self):
        only_bad = "با مدیریت و اجرای هدی میر درباره‌ی تاریخ شهرهای قدیمی ایران و داستان آدم‌هایی که در آن‌ها زندگی کرده‌اند گفت‌وگو می‌کند."
        self.go(gen=self.gen(draft(only_bad)))
        self.assertEqual(self.page.read_text(encoding="utf-8"), PAGE)
        self.assertIn("held", R.REPORT.read_text(encoding="utf-8"))

    def test_unsupported_hashtag_is_dropped(self):
        src = R.norm(R.source_text(R.extract(feed_root())))
        self.assertEqual(R.supported_hashtags(["پادکست_فارسی", "جامعه‌شناسی", "شیراز"], src), ["پادکست_فارسی", "شیراز"])

    def test_clean_draft_costs_one_review_call(self):
        self.go(gen=self.gen(draft(CLEAN_TEXT)))
        self.assertEqual(self.calls, 2)                  # پیش‌نویس + یک بازبینی


class HistoryAndRevert(Base):
    def rev(self, **kw):
        return Namespace(**{**vars(self.args), "only": "demo", "revert": True, **kw})

    def test_revert_restores_exact_original(self):
        self.go()
        self.assertIn(R.BEGIN, self.page.read_text(encoding="utf-8"))
        self.go(args=self.rev())
        self.assertEqual(self.page.read_text(encoding="utf-8"), PAGE)

    def test_revert_keeps_manual_edit_made_after_update(self):
        self.go()
        self.page.write_text(self.page.read_text(encoding="utf-8").replace("متن دستی من", "متن دستیِ ویرایش‌شده"), encoding="utf-8")
        self.go(args=self.rev())
        new = self.page.read_text(encoding="utf-8")
        self.assertNotIn(R.BEGIN, new)
        self.assertIn("متن دستیِ ویرایش‌شده", new)

    def test_revert_dry_run_writes_nothing(self):
        self.go()
        after = self.page.read_text(encoding="utf-8")
        self.go(args=self.rev(dry_run=True))
        self.assertEqual(self.page.read_text(encoding="utf-8"), after)
        self.assertIn("↩️", R.REPORT.read_text(encoding="utf-8"))

    def test_revert_without_history_is_skipped(self):
        self.go(args=self.rev())
        self.assertEqual(self.page.read_text(encoding="utf-8"), PAGE)
        self.assertIn("تاریخچه", R.REPORT.read_text(encoding="utf-8"))

    def test_reverted_page_is_not_regenerated_by_queue_but_only_can(self):
        self.go()
        self.go(args=self.rev())
        n = self.calls
        self.go(now=dt.datetime(2027, 6, 1, tzinfo=dt.timezone.utc), args=Namespace(**{**vars(self.args), "new_cycle": True}))
        self.assertEqual(self.calls, n)
        self.go(args=Namespace(**{**vars(self.args), "only": "demo"}))
        self.assertEqual(self.calls, n + 1)

    def test_history_keeps_last_versions_only(self):
        for i in range(R.HIST_KEEP + 2):
            self.go(args=Namespace(**{**vars(self.args), "only": "demo"}),
                    gen=self.gen(draft(CLEAN_TEXT + f" قسمت {i}.")))
        self.assertLessEqual(len(R.load_hist("demo")), R.HIST_KEEP)


class SlugInput(Base):
    def test_split_slugs_accepts_commas_spaces_newlines_and_md(self):
        self.assertEqual(R.split_slugs("a, b\nc.md  a;d"), ["a", "b", "c", "d"])

    def test_unknown_slug_gets_a_suggestion(self):
        self.go(args=Namespace(**{**vars(self.args), "only": "dmo", "dry_run": True}))
        self.assertIn("demo", R.REPORT.read_text(encoding="utf-8"))


class ReportBanner(Base):
    def test_banner_tells_test_from_apply(self):
        self.go(args=Namespace(**{**vars(self.args), "dry_run": True}))
        self.assertIn("حالت تست", R.REPORT.read_text(encoding="utf-8"))
        self.go()
        self.assertIn("حالت اعمال", R.REPORT.read_text(encoding="utf-8"))


class ApproveTestedResult(Base):
    def test_approve_applies_exactly_the_tested_text_without_calling_the_model(self):
        out = Path(self.tmp.name) / "prop.json"
        self.go(args=Namespace(**{**vars(self.args), "dry_run": True, "only": "demo", "proposals_out": str(out)}))
        self.assertEqual(self.page.read_text(encoding="utf-8"), PAGE)          # تست چیزی ننوشت
        prop = json.loads(out.read_text(encoding="utf-8"))["answers"]
        self.assertIn("demo", prop)
        n = self.calls
        self.go(args=Namespace(**{**vars(self.args), "from_file": str(out), "only": ""}))
        new = self.page.read_text(encoding="utf-8")
        self.assertIn(prop["demo"]["sections"][0]["heading"], new)
        self.assertIn(prop["demo"]["sections"][0]["text"], new)
        self.assertEqual(self.calls, n)                                        # هیچ تماس مدلی
        self.assertIn("تأیید نتیجه", R.REPORT.read_text(encoding="utf-8"))

    def test_only_successful_results_enter_proposals(self):
        out = Path(self.tmp.name) / "prop.json"
        bad = {"sections": [{"heading": "x" * 10, "text": GOOD["sections"][0]["text"], "quotes": ["ساختگی ساختگی ساختگی ساختگی"]}]}
        self.go(gen=self.gen(bad), args=Namespace(**{**vars(self.args), "dry_run": True, "only": "demo", "proposals_out": str(out)}))
        self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["answers"], {})

    def test_approve_can_pick_a_subset(self):
        (R.PODS / "p1.md").write_text(PAGE.replace('slug: "demo"', 'slug: "p1"'), encoding="utf-8")
        out = Path(self.tmp.name) / "prop.json"
        self.go(args=Namespace(**{**vars(self.args), "dry_run": True, "only": "demo,p1", "proposals_out": str(out)}))
        self.go(args=Namespace(**{**vars(self.args), "from_file": str(out), "only": "p1"}))
        self.assertIn(R.BEGIN, (R.PODS / "p1.md").read_text(encoding="utf-8"))
        self.assertEqual(self.page.read_text(encoding="utf-8"), PAGE)


class StatusAndBatches(Base):
    def add(self, n):
        for i in range(n):
            (R.PODS / f"p{i}.md").write_text(PAGE.replace('slug: "demo"', f'slug: "p{i}"'), encoding="utf-8")

    def only(self, slugs, **kw):
        return Namespace(**{**vars(self.args), "only": slugs, **kw})

    def test_summary_lists_done_error_and_not_reached(self):
        self.add(3)
        def feed(u):
            if self.calls_feed == 1:
                raise RuntimeError("boom")
            return feed_root()
        self.calls_feed = 0
        def get_feed(u):
            self.calls_feed += 1
            return feed(u)
        R.run(self.only("demo,p0,p1,p2", limit=2), generate=self.gen(), get_feed=get_feed,
              now=dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc))
        rep = R.REPORT.read_text(encoding="utf-8")
        self.assertIn("جمع‌بندی", rep)
        self.assertIn("❌ خطا (1)", rep)
        self.assertIn("✅ موفق (2)", rep)
        self.assertIn("نرسید", rep)

    def test_only_mode_records_last_result_for_batch_map(self):
        self.go(args=self.only("demo"))
        self.assertEqual(R.load_state()["podcasts"]["demo"]["last_result"], "updated")

    def test_batches_split_by_size_and_track_progress(self):
        self.add(6)                                              # demo + p0..p5 = 7 صفحه
        R.run(Namespace(**{**vars(self.args), "batches": 3}))
        md = R.BATCHES.read_text(encoding="utf-8")
        self.assertIn("مانده: **7**", md)
        blocks = [b for b in md.split("```") if "," in b or b.strip().startswith(("p", "demo"))]
        self.assertTrue(all(len([x for x in b.split(",") if x.strip()]) <= 3 for b in blocks))
        self.go(args=self.only("demo,p0,p1"))
        R.run(Namespace(**{**vars(self.args), "batches": 3}))
        md2 = R.BATCHES.read_text(encoding="utf-8")
        self.assertIn("انجام‌شده: **3**", md2)
        self.assertIn("مانده: **4**", md2)

    def test_errors_are_listed_separately_and_protected_pages_are_left_out(self):
        self.add(2)
        (R.PODS / "p1.md").write_text(PAGE.replace('slug: "demo"', 'slug: "p1"\nauto_refresh: false'), encoding="utf-8")
        def broken(u):
            raise RuntimeError("SSL expired")
        R.run(self.only("p0"), generate=self.gen(), get_feed=broken, now=dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc))
        R.run(Namespace(**{**vars(self.args), "batches": 10}))
        md = R.BATCHES.read_text(encoding="utf-8")
        self.assertIn("خطادارها (1)", md)
        self.assertIn("SSL expired", md)
        self.assertIn("محافظت‌شده: **1**", md)
        nxt = md.split("```")[1]
        self.assertNotIn("p1", nxt)                              # محافظت‌شده در دسته نیست
        self.assertNotIn("p0", nxt)                              # خطادار هم در دسته‌ی عادی نیست