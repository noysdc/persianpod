import unittest
import urllib.error
from unittest.mock import patch

from update_podcast_profiles import (
    get_sources,
    has_redundant_sentence,
    parse_rss_metadata,
    patch_stats,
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


class FakeResponse:
    headers = {"Content-Type": "application/rss+xml; charset=utf-8"}

    def __init__(self, data=SAMPLE_RSS):
        self.data = data

    def read(self, _limit):
        return self.data

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class RSSMetadataTests(unittest.TestCase):
    def test_extracts_channel_and_episode_fields_from_rss(self):
        parsed = parse_rss_metadata(SAMPLE_RSS)
        channel = parsed["channel"]
        episode = parsed["episodes"][0]

        values = [item["value"] for item in channel]
        self.assertIn("نمونه پادکست", values.values())
        self.assertIn("توضیح اصلی پادکست برای معرفی و شناخت موضوع برنامه.", values.values())
        self.assertIn("سازنده نمونه", values.values())
        self.assertIn("serial", values.values())
        self.assertIn("Education", values.values())
        self.assertIn("urn:uuid:1234", values.values())
        self.assertEqual(episode["title"], "قسمت نخست")
        self.assertEqual(episode["episode_number"], "1")
        self.assertEqual(episode["season_number"], "1")
        self.assertEqual(episode["duration"], "00:12:30")
        self.assertEqual(episode["transcripts"][0]["type"], "text/vtt")
        self.assertEqual(episode["people"][0]["name"], "مهمان نمونه")
        self.assertNotIn("audio", str(episode).lower())

    def test_uses_only_the_rss_url_as_source(self):
        with patch("update_podcast_profiles.urllib.request.urlopen", return_value=FakeResponse()) as fetch:
            sources, errors = get_sources({"rss": "https://example.test/feed.xml"})

        self.assertEqual(errors, [])
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]["id"], "S01")
        self.assertEqual(sources[0]["source_type"], "podcast_rss")
        self.assertEqual(sources[0]["url"], "https://example.test/feed.xml")
        self.assertEqual(fetch.call_count, 1)
        request = fetch.call_args.args[0]
        self.assertEqual(request.full_url, "https://example.test/feed.xml")

    def test_retries_temporary_rss_error_then_succeeds(self):
        temporary = urllib.error.URLError("temporary DNS failure")
        with patch("update_podcast_profiles.time.sleep"), patch(
            "update_podcast_profiles.urllib.request.urlopen",
            side_effect=[temporary, FakeResponse()],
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


class ExistingProfileSafetyTests(unittest.TestCase):
    def test_preserves_handwritten_front_matter_when_patching_stats(self):
        raw = '---\ntitle: "My podcast"\nepisode_count: 2\n---\n\nHandwritten text.\n'
        updated, changes = patch_stats(raw, {"episodes": 3, "status": "active", "last": "1404/01/01"})
        self.assertIn('title: "My podcast"', updated)
        self.assertIn("episode_count: 3", updated)
        self.assertIn("Handwritten text.", updated)
        self.assertTrue(updated.endswith("\n\nHandwritten text.\n"))
        self.assertEqual(changes, ["episode_count", "status", "last_episode_date"])

    def test_rejects_a_sentence_that_repeats_existing_intro(self):
        body = "پادکست کُرُن پادکستی درباره موسیقی ایران است."
        addition = "این پادکست به بررسی موسیقی ایران می‌پردازد."
        self.assertTrue(has_redundant_sentence(body, addition))

    def test_allows_a_genuinely_new_specific_fact(self):
        body = "پادکست کُرُن پادکستی درباره موسیقی ایران است."
        addition = "در فصل تازه، تاریخ آواز زنان ایران از دوره قاجار تا تأسیس رادیو بررسی می‌شود."
        self.assertFalse(has_redundant_sentence(body, addition))


if __name__ == "__main__":
    unittest.main()
