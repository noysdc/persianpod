import tempfile
import unittest
from pathlib import Path

from update_rss import sync_recent_episodes


class RecentEpisodeMarkdownTests(unittest.TestCase):
    def test_replaces_only_latest_episode_block_with_newest_valid_links(self):
        original = """---
title: "نمونه"
---

مقدمه‌ی دستی.

## تازه‌ترین قسمت‌ها

- [قسمت قدیمی](https://example.test/old)

---

## اطلاعات تکمیلی

متن دستی که نباید تغییر کند.
"""
        recent = [
            {"title": "قسمت سوم", "link": "https://example.test/3"},
            {"title": "قسمت دوم", "link": "https://example.test/2"},
            {"title": "قسمت اول", "link": "https://example.test/1"},
            {"title": "قسمت چهارم", "link": "https://example.test/4"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.md"
            path.write_text(original, encoding="utf-8")
            changed = sync_recent_episodes(path, recent)
            updated = path.read_text(encoding="utf-8")
        self.assertTrue(changed)
        self.assertIn("[قسمت سوم](https://example.test/3)", updated)
        self.assertIn("[قسمت دوم](https://example.test/2)", updated)
        self.assertIn("[قسمت اول](https://example.test/1)", updated)
        self.assertNotIn("قسمت قدیمی", updated)
        self.assertNotIn("قسمت چهارم", updated)
        self.assertIn("متن دستی که نباید تغییر کند.", updated)
        self.assertIn("## اطلاعات تکمیلی", updated)

    def test_does_not_replace_links_when_rss_has_no_safe_episode_page_url(self):
        original = """## تازه‌ترین قسمت‌ها

- [لینک معتبر قبلی](https://example.test/old)

## اطلاعات تکمیلی

متن.
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.md"
            path.write_text(original, encoding="utf-8")
            changed = sync_recent_episodes(path, [
                {"title": "بدون لینک", "link": ""},
                {"title": "لینک نامعتبر", "link": "javascript:alert(1)"},
            ])
            updated = path.read_text(encoding="utf-8")
        self.assertFalse(changed)
        self.assertEqual(updated, original)


if __name__ == "__main__":
    unittest.main()
