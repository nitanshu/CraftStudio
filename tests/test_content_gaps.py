"""Unit & API tests for Module 2 (Content Gap & Demand Agent) using mock gap payloads."""
import json
import unittest
from unittest.mock import patch

from tests.helpers import MOCK_GAPS_RESPONSE, client


class TestModule2Gaps(unittest.TestCase):
    def test_gaps_generation_with_mocked_llm(self):
        with patch("research_and_gaps.content_gaps.call_llm", return_value=json.dumps(MOCK_GAPS_RESPONSE)), \
             patch("research_and_gaps.content_gaps.load_history", return_value=[{"topic": "Old Redis Video"}]):
            r = client.post("/api/module2/gaps", headers={"X-User-Token": "test_m2_tok"}, json={
                "context": "Consistent Hashing",
                "trends": [{"topic": "Dynamo Ring"}],
                "videos": [{"title": "Intro to Hashing"}],
            })

        self.assertEqual(r.status_code, 200, r.text)
        gaps = r.json()["gaps"]
        self.assertEqual(len(gaps), 2)
        self.assertEqual(gaps[0]["title"], "Consistent Hashing Ring Bottlenecks")
        self.assertEqual(gaps[0]["demand_score"], 94)

    def test_gaps_deterministic_fallback_when_llm_unavailable(self):
        with patch("research_and_gaps.content_gaps.call_llm", return_value=None):
            r = client.post("/api/module2/gaps", headers={"X-User-Token": "test_m2_tok"}, json={
                "context": "Zero Trust Mesh",
                "trends": [],
                "videos": [],
            })

        self.assertEqual(r.status_code, 200)
        gaps = r.json()["gaps"]
        self.assertGreaterEqual(len(gaps), 2)
        self.assertTrue(any("Zero Trust Mesh" in g["title"] for g in gaps))

    def test_gap_selection_stores_next_to_work_on(self):
        h = {"X-User-Token": "test_m2_tok"}
        r = client.post("/api/module2/select", headers=h, json={
            "context": "Kafka",
            "title": "Kafka Quorums Visualized",
            "angle": "ISR replication under broker failure",
        })
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["slug"], "kafka_quorums_visualized")
        dash = client.get("/api/dashboard", headers=h).json()
        self.assertTrue(any(s["slug"] == body["slug"] for s in dash["next_to_work_on"]))


if __name__ == "__main__":
    unittest.main()

