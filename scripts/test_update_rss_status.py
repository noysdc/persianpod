import unittest

from update_rss import apply_rss_reactivation


class RSSReactivationTests(unittest.TestCase):
    def test_new_episode_reactivates_manually_inactive_podcast(self):
        result = {"last_at": "2026-12-20T10:00:00Z", "status": "active"}
        previous = {"last_at": "2026-12-01T10:00:00Z"}
        apply_rss_reactivation(result, previous, {"status_override": "غیرفعال"})
        self.assertTrue(result["rss_reactivated"])

    def test_same_episode_does_not_reactivate(self):
        result = {"last_at": "2026-12-01T10:00:00Z"}
        previous = {"last_at": "2026-12-01T10:00:00Z"}
        apply_rss_reactivation(result, previous, {"status": "inactive"})
        self.assertNotIn("rss_reactivated", result)

    def test_explicitly_stopped_podcast_stays_stopped(self):
        result = {"last_at": "2026-12-20T10:00:00Z"}
        previous = {"last_at": "2026-12-01T10:00:00Z", "rss_reactivated": True}
        apply_rss_reactivation(result, previous, {"status_override": "متوقف"})
        self.assertNotIn("rss_reactivated", result)

    def test_reactivation_persists_on_later_rss_runs(self):
        result = {"last_at": "2026-12-20T10:00:00Z", "status": "active"}
        previous = {"last_at": "2026-12-20T10:00:00Z", "rss_reactivated": True}
        apply_rss_reactivation(result, previous, {"status": "inactive"})
        self.assertTrue(result["rss_reactivated"])

    def test_manual_active_status_clears_old_reactivation_flag(self):
        result = {"last_at": "2026-12-20T10:00:00Z"}
        previous = {"last_at": "2026-12-20T10:00:00Z", "rss_reactivated": True}
        apply_rss_reactivation(result, previous, {"status_override": "active"})
        self.assertNotIn("rss_reactivated", result)

    def test_reactivation_expires_when_rss_no_longer_says_active(self):
        result = {"last_at": "2023-12-20T10:00:00Z", "status": "inactive"}
        previous = {"last_at": "2023-12-20T10:00:00Z", "rss_reactivated": True}
        apply_rss_reactivation(result, previous, {"status": "inactive"})
        self.assertNotIn("rss_reactivated", result)


if __name__ == "__main__":
    unittest.main()
