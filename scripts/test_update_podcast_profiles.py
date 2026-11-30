import datetime as dt
import unittest
from unittest.mock import patch

from update_podcast_profiles import (
    apply_cooldown_active,
    should_apply,
    get_sources,
    parse_rss_metadata,
    patch_stats,
    remove_redundant_sentences,
    validate_evidence_quotes,
)


SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"
 xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"
 xmlns:podcast="https://podcastindex.org/namespace/1.0"
 xmlns:content="http://purl.org/rss/1.0/modules/content/">
 <channel>
  <title>نمونه پادکست</title>
  <link>https://example.test</link>
  <description>توضیح اصلی پادکست برای معرفی و شناخت موضوع برنامه.</description>
  <language>fa</language>
  <itunes:author>سازنده نمونه</itunes:author>
  <itunes:subtitle>زیرعنوان برنامه</itunes:subtitle>
  <itunes:type>serial</itunes:type>
  <itunes:category text="Education"><itunes:category text="Self-Improvement"/></itunes:category>
  <podcast:guid>urn:uuid:1234</podcast:guid>
  <podcast:funding url="https://example.test/support" title="حمایت از برنامه"/>
  <item>
   <title>قسمت نخست</title>
   <description>شرح مستقل قسمت نخست.</description>
   <pubDate>Mon, 01 Jan 2024 10:00:00 GMT</pubDate>
   <itunes:episode>1</itunes:episode>
   <itunes:season>1</itunes:season>
   <itunes:duration>00:12:30</itunes:duration>
   <podcast:transcript url="https://example.test/transcript.vtt" type="text/vtt" language="fa"/>
   <podcast:person name="مهمان نمونه" role="guest"/>
   <enclosure url="https://example.test/audio.mp3" type="audio/mpeg"/>
  </item>
 </channel>
</rss>""".encode("utf-8")


class RSSMetadataTests(unittest.TestCase):
    def test_extracts_channel_and_episode_fields_from_rss(self):
        parsed = parse_rss_metadata(SAMPLE_RSS)
        channel = parsed["channel"]
        episode = parsed["episodes"][0]

        values = [item["value"] for item in channel]
        self.assertIn("نمونه پادکست", values)
        self.assertIn("توضیح اصلی پادکست برای معرفی و شناخت موضوع برنامه.", values)
        self.assertIn("سازنده نمونه", values)
        self.assertIn("serial", values)
        self.assertIn("Education", values)
        self.assertIn("urn:uuid:1234", values)
        self.assertEqual(episode["title"], "قسمت نخست")
        self.assertEqual(episode["episode_number"], "1")
        self.assertEqual(episode["season_number"], "1")
        self.assertEqual(episode["duration"], "00:12:30")
        self.assertEqual(episode["transcripts"][0]["type"], "text/vtt")
        self.assertEqual(episode["people"][0]["name"], "مهمان نمونه")
        self.assertNotIn("audio", str(episode).lower())

    def test_uses_newest_episode_metadata_first_even_if_feed_order_is_oldest_first(self):
        xml = b"""<rss version="2.0"><channel>
        <item><title>older</title><pubDate>Mon, 01 Jan 2024 10:00:00 GMT</pubDate></item>
        <item><title>newer</title><pubDate>Mon, 01 Jan 2025 10:00:00 GMT</pubDate></item>
        </channel></rss>"""
        parsed = parse_rss_metadata(xml)
        self.assertEqual(parsed["episodes"][0]["title"], "newer")

    def test_uses_only_the_rss_url_as_source(self):
        with patch("update_podcast_profiles.rss_collector.fetch", return_value=SAMPLE_RSS) as fetch:
            sources, errors = get_sources({"rss": "https://example.test/feed.xml"})

        self.assertEqual(errors, [])
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]["id"], "S01")
        self.assertEqual(sources[0]["source_type"], "podcast_rss")
        self.assertEqual(sources[0]["url"], "https://example.test/feed.xml")
        fetch.assert_called_once_with("https://example.test/feed.xml")

    def test_retries_temporary_rss_error_then_succeeds(self):
        temporary = RuntimeError("temporary DNS failure")
        with patch("update_podcast_profiles.time.sleep"), patch(
            "update_podcast_profiles.rss_collector.fetch",
            side_effect=[temporary, SAMPLE_RSS],
        ) as fetch:
            sources, errors = get_sources({"rss": "https://example.test/feed.xml"})

        self.assertEqual(errors, [])
        self.assertEqual(len(sources), 1)
        self.assertEqual(fetch.call_count, 2)

    def test_rejects_missing_or_invalid_rss_url(self):
        self.assertEqual(get_sources({})[0], [])
        self.assertEqual(get_sources({"rss": "file:///etc/passwd"})[0], [])

    def test_rejects_invalid_xml(self):
        with self.assertRaises(ValueError):
            parse_rss_metadata(b"<rss><channel><title>broken")


class ApplyQueueSafetyTests(unittest.TestCase):
    def test_test_mode_never_applies_even_when_apply_selected(self):
        self.assertFalse(should_apply("apply", True))
        self.assertFalse(should_apply("preview", True))

    def test_apply_requires_test_mode_to_be_off(self):
        self.assertTrue(should_apply("apply", False))
        self.assertFalse(should_apply("preview", False))

    def test_preview_history_does_not_block_apply(self):
        now = dt.datetime(2026, 11, 30, tzinfo=dt.timezone.utc)
        preview_history = {
            "last_mode": "preview",
            "last_attempt_at": "2026-11-30T06:00:00Z",
            "last_reviewed_at": "2026-11-30T06:00:00Z",
        }
        self.assertFalse(apply_cooldown_active(preview_history, now))

    def test_recent_apply_review_uses_cooldown(self):
        now = dt.datetime(2026, 11, 30, tzinfo=dt.timezone.utc)
        applied = {
            "last_mode": "apply",
            "last_attempt_at": "2026-11-30T06:00:00Z",
            "last_reviewed_at": "2026-11-30T06:00:00Z",
        }
        self.assertTrue(apply_cooldown_active(applied, now))


class ExistingProfileSafetyTests(unittest.TestCase):
    def test_preserves_handwritten_front_matter_when_patching_stats(self):
        raw = '---\ntitle: "My podcast"\nepisode_count: 2\n---\n\nHandwritten text.\n'
        updated, changes = patch_stats(raw, {"episodes": 3, "status": "active", "last": "1404/01/01"})
        self.assertIn('title: "My podcast"', updated)
        self.assertIn("episode_count: 3", updated)
        self.assertIn("Handwritten text.", updated)
        self.assertTrue(updated.endswith("\n\nHandwritten text.\n"))
        self.assertEqual(changes, ["episode_count", "status", "last_episode_date"])

    def test_removes_repeated_book_description_but_keeps_new_license_fact(self):
        body = 'در فصل اول، هر قسمت به توضیح یکی از فصل‌های کتاب «هنر شفاف اندیشیدن» می‌پردازد.'
        addition = (
            'این پادکست در فصل اول به بررسی فصول کتاب «هنر شفاف اندیشیدن» اختصاص یافته است [S01]. '
            'تمامی محتوای این مجموعه با مجوز سید علی رضیانی منتشر شده است [S01].'
        )
        filtered, removed = remove_redundant_sentences(body, addition)
        self.assertEqual(removed, 1)
        self.assertIn("مجوز سید علی رضیانی", filtered)
        self.assertNotIn("هنر شفاف اندیشیدن", filtered)

    def test_removes_a_paraphrase_of_the_existing_intro(self):
        body = "پادکست کُرُن پادکستی درباره موسیقی ایرانی و تاریخ آواز زنان است."
        addition = "این برنامه درباره موسیقی ایرانی و تاریخ آواز زنان ایران صحبت می‌کند [S01]."
        filtered, removed = remove_redundant_sentences(body, addition)
        self.assertEqual(removed, 1)
        self.assertEqual(filtered, "")


    def test_requires_an_exact_rss_quote_for_every_sentence(self):
        sources = [{
            "id": "S01",
            "url": "https://example.test/feed.xml",
            "channel_metadata": [{"label": "توضیح", "value": "این برنامه درباره تاریخ علم و فلسفه است."}],
            "episodes": [{"title": "تاریخ نجوم", "description": "بررسی نظریه خورشیدمرکزی در دوره قاجار."}],
        }]
        addition = "این برنامه درباره تاریخ علم و فلسفه است [S01]."
        quotes = [{
            "claim": "این برنامه درباره تاریخ علم و فلسفه است",
            "quote": "این برنامه درباره تاریخ علم و فلسفه است.",
            "source_id": "S01",
        }]
        self.assertEqual(validate_evidence_quotes(addition, quotes, sources), (True, ""))

    def test_rejects_claim_without_verbatim_rss_evidence(self):
        sources = [{
            "id": "S01",
            "url": "https://example.test/feed.xml",
            "channel_metadata": [{"label": "توضیح", "value": "این برنامه درباره تاریخ علم است."}],
            "episodes": [],
        }]
        addition = "این برنامه درباره فلسفه و سیاست هم برنامه دارد [S01]."
        quotes = [{
            "claim": "این برنامه درباره فلسفه و سیاست هم برنامه دارد",
            "quote": "این برنامه درباره فلسفه و سیاست هم برنامه دارد.",
            "source_id": "S01",
        }]
        valid, reason = validate_evidence_quotes(addition, quotes, sources)
        self.assertFalse(valid)
        self.assertIn("عیناً", reason)

    def test_rejects_sentence_without_its_own_citation_and_quote(self):
        sources = [{
            "id": "S01",
            "url": "https://example.test/feed.xml",
            "channel_metadata": [{"label": "توضیح", "value": "این برنامه درباره تاریخ علم و فلسفه است."}],
            "episodes": [],
        }]
        addition = "این برنامه درباره تاریخ علم و فلسفه است [S01]. جمله دوم بدون منبع."
        quotes = [{
            "claim": "این برنامه درباره تاریخ علم و فلسفه است",
            "quote": "این برنامه درباره تاریخ علم و فلسفه است.",
            "source_id": "S01",
        }]
        valid, reason = validate_evidence_quotes(addition, quotes, sources)
        self.assertFalse(valid)
        self.assertIn("تک‌تک", reason)

    def test_allows_a_genuinely_new_specific_fact(self):
        body = "پادکست کُرُن پادکستی درباره موسیقی ایران است."
        addition = "در فصل تازه، تاریخ آواز زنان ایران از دوره قاجار تا تأسیس رادیو بررسی می‌شود."
        filtered, removed = remove_redundant_sentences(body, addition)
        self.assertEqual(removed, 0)
        self.assertEqual(filtered, addition)


if __name__ == "__main__":
    unittest.main()
