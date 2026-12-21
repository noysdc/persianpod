import sys
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from fetch_castbox_category_archives import (  # noqa: E402
    api_channel_url,
    category_id,
    is_subcategory_id,
    page_key,
    request_page_url,
    request_target_page_url,
    sanitize_diagnostic_url,
    signed_top_channels_url,
    summarize_castbox_json,
    entry_is_complete,
    snapshot_is_complete,
    _retry_delay,
)


class CastboxArchiveHelpersTest(unittest.TestCase):
    def test_category_ids_and_root_are_distinguished(self):
        self.assertEqual(category_id("https://castbox.fm/categories/Arts-10021?country=ir"), "10021")
        self.assertEqual(category_id("https://castbox.fm/categories/0?country=ir"), "0")

    def test_root_parent_and_top_level_categories_are_not_subcategories(self):
        self.assertFalse(is_subcategory_id("0", "10021"))
        self.assertFalse(is_subcategory_id("10021", "10021"))
        self.assertFalse(is_subcategory_id("10028", "10021"))
        self.assertTrue(is_subcategory_id("10022", "10021"))

    def test_public_more_link_uses_next_offset_and_200_item_target(self):
        href = "https://castbox.fm/categories/Arts-10021?country=ir&limit=55&skip=0"
        target = request_target_page_url(href, offset=20)
        query = parse_qs(urlparse(target).query)
        self.assertEqual(query["country"], ["ir"])
        self.assertEqual(query["limit"], ["200"])
        self.assertEqual(query["skip"], ["20"])

    def test_fallback_keeps_castbox_page_size_but_advances_offset(self):
        href = "https://castbox.fm/categories/Arts-10021?country=ir&limit=70&skip=0"
        target = request_page_url(href, offset=20)
        query = parse_qs(urlparse(target).query)
        self.assertEqual(query["limit"], ["70"])
        self.assertEqual(query["skip"], ["20"])

    def test_diagnostic_url_redacts_nonce_and_auth_values_but_keeps_pagination(self):
        url = "https://everest.castbox.fm/data/top_channels/v2?category_id=10021&country=ir&skip=20&limit=60&m=secret&n=nonce&web=1"
        safe = sanitize_diagnostic_url(url)
        query = parse_qs(urlparse(safe).query)
        self.assertEqual(query["category_id"], ["10021"])
        self.assertEqual(query["skip"], ["20"])
        self.assertEqual(query["limit"], ["60"])
        self.assertEqual(query["web"], ["1"])
        self.assertEqual(query["m"], ["[redacted]"])
        self.assertEqual(query["n"], ["[redacted]"])

    def test_signed_top_channels_url_uses_castbox_nonce_and_page_parameters(self):
        url = signed_top_channels_url("10021", "ir", 20, 70, stamp="20261221")
        query = parse_qs(urlparse(url).query)
        self.assertEqual(query["category_id"], ["10021"])
        self.assertEqual(query["country"], ["ir"])
        self.assertEqual(query["skip"], ["20"])
        self.assertEqual(query["limit"], ["70"])
        self.assertEqual(query["m"], ["20261221"])
        self.assertEqual(query["n"], ["e72ad7096afc8344077975c6ff9a5f11"])

    def test_api_channel_url_prefers_castbox_link_and_can_build_id_link(self):
        self.assertEqual(
            api_channel_url({"link": "https://castbox.fm/channel/example-id123"}, "123"),
            "https://castbox.fm/channel/example-id123",
        )
        generated = api_channel_url({"title": "آزمایش پادکست"}, "456")
        self.assertTrue(generated.startswith("https://castbox.fm/channel/"))
        self.assertTrue(generated.endswith("-id456"))

    def test_json_summary_reports_channel_array_count_and_sample(self):
        summary = summarize_castbox_json({
            "data": {
                "list": [
                    {"cid": "123", "title": "First show"},
                    {"cid": "456", "title": "Second show"},
                ]
            }
        })
        self.assertTrue(any(
            item["path"] == "$.data.list"
            and item["count"] == 2
            and item["sample"][0]["id"] == "123"
            for item in summary["arrays"]
        ))

    def test_complete_entry_requires_expected_count_and_https_covers(self):
        entry={"complete":True,"expected_count":2,"items":[{"image":"https://cdn.castbox.fm/a.jpg"},{"image":"https://cdn.castbox.fm/b.jpg"}]}
        self.assertTrue(entry_is_complete(entry))
        entry["items"][1]["image"]=""
        self.assertFalse(entry_is_complete(entry))
        entry["items"]=[{"image":"https://cdn.castbox.fm/a.jpg"}]
        self.assertFalse(entry_is_complete(entry))

    def test_snapshot_completeness_requires_all_categories_and_discovery(self):
        item=lambda: {"image":"https://cdn.castbox.fm/a.jpg"}
        entry=lambda: {"complete":True,"expected_count":1,"items":[item()]}
        snapshot={"mode":"full","main":entry(),"categories":[dict(entry(),subcategory_discovery_complete=True,subcategories=[]) for _ in range(19)]}
        self.assertTrue(snapshot_is_complete(snapshot))
        snapshot["categories"][0]["subcategory_discovery_complete"]=False
        self.assertFalse(snapshot_is_complete(snapshot))

    def test_rate_limit_retry_delay_respects_retry_after_and_caps_it(self):
        class Response:
            headers = {"retry-after": "45"}

        self.assertEqual(_retry_delay(Response(), 1), 45)
        Response.headers = {"retry-after": "999"}
        self.assertEqual(_retry_delay(Response(), 1), 300)

    def test_rate_limit_retry_delay_uses_bounded_exponential_backoff(self):
        class Response:
            headers = {}

        self.assertEqual(_retry_delay(Response(), 1), 30)
        self.assertEqual(_retry_delay(Response(), 2), 60)
        self.assertEqual(_retry_delay(Response(), 3), 120)
        self.assertEqual(_retry_delay(Response(), 4), 240)
        self.assertEqual(_retry_delay(Response(), 5), 300)

    def test_page_key_ignores_tracking_timestamp_but_keeps_pagination(self):
        a = "https://castbox.fm/categories/Arts-10021?country=ir&limit=55&skip=55&_t=one"
        b = "https://castbox.fm/categories/Arts-10021?country=ir&limit=55&skip=55&_t=two"
        c = "https://castbox.fm/categories/Arts-10021?country=ir&limit=55&skip=110"
        self.assertEqual(page_key(a), page_key(b))
        self.assertNotEqual(page_key(a), page_key(c))


if __name__ == "__main__":
    unittest.main()
