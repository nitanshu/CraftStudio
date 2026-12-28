"""Unit & API tests for Module 1 (Trend & Video Radar) using mocked RSS and yt-dlp feeds."""
import json
import unittest
from unittest.mock import MagicMock, patch

from tests.helpers import MOCK_RSS_XML, MOCK_YTDLP_JSON, client


class TestModule1Trends(unittest.TestCase):
    def test_empty_context_rejected(self):
        r = client.post("/api/module1/trends", json={"context": "   "})
        self.assertEqual(r.status_code, 400)

    def test_trends_with_mocked_rss_and_youtube(self):
        mock_resp = MagicMock()
        mock_resp.read.return_value = MOCK_RSS_XML

        with patch("research_and_gaps.trends_research.urllib.request.urlopen", return_value=mock_resp), \
             patch("research_and_gaps.trends_research.run_cancellable", return_value=MagicMock(stdout=json.dumps(MOCK_YTDLP_JSON))):
            r = client.post("/api/module1/trends", headers={"X-User-Token": "test_m1_tok"}, json={"context": "Redis Cluster"})

        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(data["context"], "Redis Cluster")
        self.assertEqual(len(data["trends"]), 2)
        self.assertEqual(data["trends"][0]["source"], "Google News RSS")
        self.assertEqual(len(data["videos"]), 2)
        self.assertIn("youtube.com/watch?v=vid123", data["videos"][0]["url"])

    def test_trends_falls_back_to_youtube_when_rss_fails(self):
        with patch("research_and_gaps.trends_research.urllib.request.urlopen", side_effect=OSError("RSS offline")), \
             patch("research_and_gaps.trends_research.run_cancellable", return_value=MagicMock(stdout=json.dumps(MOCK_YTDLP_JSON))):
            r = client.post("/api/module1/trends", headers={"X-User-Token": "test_m1_tok"}, json={"context": "Consistent Hashing"})

        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(len(data["trends"]), 2)
        self.assertEqual(data["trends"][0]["source"], "YouTube Search")


if __name__ == "__main__":
    unittest.main()

