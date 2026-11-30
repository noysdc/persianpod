import io
import unittest
import urllib.error
from unittest.mock import patch

from update_podcast_profiles import (
    classify_source_type, has_independent_source_support, has_redundant_sentence,
    has_retryable_source_failure, public_source,
)


class FakeResponse:
    headers = {"Content-Type": "text/html; charset=utf-8"}

    def geturl(self):
        return "https://example.com/podcast"

    def read(self, _limit):
        return (
            b"<html><head><meta name='description' content='"
            b"This is a sufficiently long official podcast description with reliable information. "
            b"It contains enough text to pass the extraction threshold.'></head>"
            b"<body><p>Podcast information and background details.</p></body></html>"
        )

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class IndependentSourceEvidenceTests(unittest.TestCase):
    def test_requires_two_distinct_hosts(self):
        sources = [
            {"id": "S01", "url": "https://podcasts.apple.com/show/1"},
            {"id": "S02", "url": "https://podcasts.apple.com/show/2"},
        ]
        self.assertFalse(has_independent_source_support(["S01", "S02"], sources))

    def test_treats_subdomains_as_one_source_domain(self):
        sources = [
            {"id": "S01", "url": "https://podcasts.apple.com/show/1"},
            {"id": "S02", "url": "https://www.apple.com/podcasts"},
        ]
        self.assertFalse(has_independent_source_support(["S01", "S02"], sources))

    def test_accepts_two_independent_hosts(self):
        sources = [
            {"id": "S01", "url": "https://podcasts.apple.com/show/1"},
            {"id": "S02", "url": "https://example.com/podcast"},
        ]
        self.assertTrue(has_independent_source_support(["S01", "S02"], sources))

    def test_only_cited_sources_count(self):
        sources = [
            {"id": "S01", "url": "https://podcasts.apple.com/show/1"},
            {"id": "S02", "url": "https://example.com/podcast"},
        ]
        self.assertFalse(has_independent_source_support(["S01"], sources))


class PublicSourceRetryTests(unittest.TestCase):
    def setUp(self):
        self.sleep = patch("update_podcast_profiles.time.sleep").start()
        self.addCleanup(patch.stopall)

    def test_retries_temporary_http_503_then_succeeds(self):
        temporary = urllib.error.HTTPError(
            "https://example.com/podcast", 503, "Unavailable", {}, io.BytesIO(b"try again")
        )
        with patch("update_podcast_profiles.urllib.request.urlopen", side_effect=[temporary, FakeResponse()]) as fetch:
            source, error = public_source("https://example.com/podcast")

        self.assertIsNone(error)
        self.assertIsNotNone(source)
        self.assertEqual(fetch.call_count, 2)
        self.sleep.assert_called_once()

    def test_retries_dns_or_connection_error_then_succeeds(self):
        temporary = urllib.error.URLError("temporary DNS failure")
        with patch("update_podcast_profiles.urllib.request.urlopen", side_effect=[temporary, FakeResponse()]) as fetch:
            source, error = public_source("https://example.com/podcast")

        self.assertIsNone(error)
        self.assertIsNotNone(source)
        self.assertEqual(fetch.call_count, 2)

    def test_does_not_retry_permanent_http_403(self):
        denied = urllib.error.HTTPError(
            "https://example.com/podcast", 403, "Forbidden", {}, io.BytesIO(b"denied")
        )
        with patch("update_podcast_profiles.urllib.request.urlopen", side_effect=denied) as fetch:
            source, error = public_source("https://example.com/podcast")

        self.assertIsNone(source)
        self.assertIn("PERMANENT:", error)
        self.assertEqual(fetch.call_count, 1)

    def test_rejects_a_sentence_that_repeats_the_existing_intro(self):
        body = "پادکست کُرُن پادکستی درباره موسیقی ایران است."
        addition = "این پادکست به بررسی موسیقی ایران می‌پردازد."
        self.assertTrue(has_redundant_sentence(body, addition))

    def test_allows_a_genuinely_new_specific_fact(self):
        body = "پادکست کُرُن پادکستی درباره موسیقی ایران است."
        addition = "در فصل تازه، تاریخ آواز زنان ایران از دوره قاجار تا تأسیس رادیو بررسی می‌شود."
        self.assertFalse(has_redundant_sentence(body, addition))

    def test_hosting_platform_is_not_mislabeled_as_official_website(self):
        self.assertEqual(
            classify_source_type("website", "https://redcircle.com/shows/example"),
            "platform_profile",
        )

    def test_creator_domain_can_be_classified_as_official_website(self):
        self.assertEqual(
            classify_source_type("website", "https://example-podcast.ir/about"),
            "official_website",
        )

    def test_retryable_source_errors_are_detected(self):
        self.assertTrue(has_retryable_source_failure(["website: TEMPORARY: DNS failure"]))
        self.assertFalse(has_retryable_source_failure(["website: PERMANENT: HTTP 403"]))


if __name__ == "__main__":
    unittest.main()
