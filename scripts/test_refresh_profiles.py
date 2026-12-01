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

GOOD = {"sections": [{
    "heading": f"درباره{ZW}ی این پادکست",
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
        self.old = (R.PODS, R.STATE, R.REPORT)
        R.PODS, R.STATE, R.REPORT = root / "_podcasts", root / "_data" / "s.json", root / "r.md"
        self.page = R.PODS / "demo.md"
        self.page.write_text(PAGE, encoding="utf-8")
        self.args = Namespace(limit=5, max_feeds=10, interval_days=90, minutes=5, pause=0,
                              only="", dry_run=False, new_cycle=False)
        self.calls = 0

    def tearDown(self):
        R.PODS, R.STATE, R.REPORT = self.old
        self.tmp.cleanup()

    def gen(self, resp=GOOD):
        def f(prompt):
            self.calls += 1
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

    def test_accepts_supported_section(self):
        ok, why = R.validate(GOOD["sections"], self.src, "")
        self.assertEqual(len(ok), 1, why)

    def test_rejects_without_evidence(self):
        bad = [{**GOOD["sections"][0], "quotes": ["این جمله هیچ‌جا در فید وجود ندارد و ساختگی است"]}]
        self.assertEqual(R.validate(bad, self.src, "")[0], [])

    def test_rejects_url_heading_and_markdown(self):
        s = GOOD["sections"][0]
        for bad in ({**s, "text": s["text"] + " https://x.com"}, {**s, "heading": "تبلیغات"},
                    {**s, "text": "- " + s["text"]}, {**s, "text": s["text"] + "\n\n## عنوان دیگر"}):
            self.assertEqual(R.validate([bad], self.src, "")[0], [])

    def test_rejects_copy_of_existing_body(self):
        body = R.norm(GOOD["sections"][0]["text"])
        self.assertEqual(R.validate(GOOD["sections"], self.src, body)[0], [])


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

        def gen(prompt):
            n["i"] += 1
            if n["i"] == 2:
                raise R.QuotaExceeded("429")
            return GOOD
        self.go(gen=gen)
        st = json.loads(R.STATE.read_text(encoding="utf-8"))
        self.assertEqual(len(st["queue"]), 3)            # demo + p0..p2 = 4، یکی انجام شد
        self.assertEqual(sum(1 for v in st["podcasts"].values() if v.get("result") == "updated"), 1)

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
