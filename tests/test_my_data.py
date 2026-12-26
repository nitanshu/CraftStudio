"""Tests for the collapsible My Data personal workspace vault endpoint and UI."""
import unittest

from tests.helpers import client


class TestMyDataVault(unittest.TestCase):
    def test_my_data_api_sections_and_counts(self):
        r = client.get("/api/my-data", headers={"X-User-Token": "default"})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        for key in ("user", "counts", "searches", "selected_gaps", "used_projects", "live_videos", "generated_videos", "analyzer_runs", "pipeline_jobs", "activities"):
            self.assertIn(key, data)
        self.assertIsInstance(data["searches"], list)
        self.assertIsInstance(data["used_projects"], list)
        self.assertIsInstance(data["live_videos"], list)
        self.assertIn("live_videos", data["counts"])
        self.assertIsInstance(data["generated_videos"], list)
        self.assertIsInstance(data["activities"], list)
        # Ensure real generated videos from output/projects are surfaced cleanly
        self.assertTrue(any("kafka_101_full" in v["filename"] for v in data["generated_videos"]))

    def test_ui_has_collapsible_my_data_sections(self):
        html = client.get("/").text
        for marker in (
            "view-mydata",
            "mydata-sec",
            "mydataSearchesWrap",
            "mydataProjectsWrap",
            "mydataLiveWrap",
            "myDataCountLive",
            "mydataVideosWrap",
            "mydataAnalyzerWrap",
            "mydataJobsWrap",
            "mydataActivitiesWrap",
            "dashTemplatesGrid",
            "dashChannelPulseCard",
            "globalSearchInput",
            "btnNotifications",
            "btnUserMenu",
            "bentoPromptInput",
            "bentoAnalyzerUrl",
            "bentoQaDropzone",
            "btnCollapseSidebar",
            "btnDesktopSidebarToggle",
            "studioInteractiveSpine",
            "btnPauseActiveJob",
            "btnAbortActiveJob",
            "btnNewAutoVideo",
            "btnAutoRunRest",
            "toggleAllMyData",
            "loadMyData",
        ):
            self.assertIn(marker, html)
        self.assertNotIn("Idea Queue", html)
        self.assertIn(">Auto Pipeline<", html)
        self.assertIn("Studio Editor", html)
        self.assertIn('value="manual"', html)


if __name__ == "__main__":
    unittest.main()
