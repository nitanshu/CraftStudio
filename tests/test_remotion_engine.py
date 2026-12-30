"""Unit & integration tests for Remotion Data Studio engine, extractor, and AI Advisor routing."""
import os
import tempfile
import unittest

from fastapi.testclient import TestClient

from app import app
from core.config import ffprobe_duration
from engines import normalize_render_engine, plan_to_engine_scene, render_with_engine
from engines.remotion.extractor import build_remotion_props, extract_remotion_scene

client = TestClient(app)


class TestRemotionEngine(unittest.TestCase):
    def test_normalize_remotion_engine_aliases(self):
        for alias in ("remotion", "remotion_ts", "remotion_2d", "remotion_data"):
            self.assertEqual(normalize_render_engine(alias), "remotion")

    def test_advisor_recommends_remotion_for_salary_and_data_topics(self):
        for query in (
            "Why FDE Jobs Exploded 1,807% in India (And What They Actually Pay)",
            "Software Engineer salary survey and FDE interview compensation breakdown 12 LPA vs 73 LPA",
        ):
            res = client.post(
                "/api/templates/recommend",
                headers={"X-User-Token": "remotion_adv_tok"},
                json={"prompt": query},
            )
            self.assertEqual(res.status_code, 200, res.text)
            data = res.json()
            self.assertFalse(data["needs_ai_characters"])
            self.assertTrue(data["recommendations"], data)
            top = data["recommendations"][0]
            self.assertEqual(top["engine"], "remotion")
            self.assertEqual(top["template_id"], "remotion_data_story_studio")

    def test_extractor_parses_charts_from_pasted_narration(self):
        raw_scenes = [
            {
                "scene_title": "THE 1807 PERCENT SURGE",
                "narration": "Indeed India data reveals FDE postings surged 1,807% year-on-year in June 2026, yet pay spans 12 LPA to 73.6 LPA.",
            },
            {
                "scene_title": "MONTHLY SURGE BREAKDOWN",
                "narration": "Following the peak 1,807% increase in June, postings surged 16x in July and maintained sixfold growth through August.",
            },
            {
                "scene_title": "ENTERPRISE ADOPTION WAVE",
                "narration": "The 2026 Scaler and CMR Survey shows 60% of enterprises hiring within 12 months, 88% expecting demand rise, while current penetration sits at 1%.",
            },
            {
                "scene_title": "REAL INDIA SALARY BREAKDOWN",
                "narration": "Glassdoor India reports 9 to 16 LPA averaging around 12 LPA, while Levels.fyi reports 25th percentile at 16.1 LPA, median at 25.3 LPA, 75th percentile at 46.5 LPA, 90th percentile at 73.6 LPA, and overall India median $33,607.",
            },
            {
                "scene_title": "SECURITY AND CLOUD SKILLS",
                "narration": "Cloud deployment and enterprise security clearances plus data governance and compliance are non-negotiable.",
                "key_points": ["Enterprise Security", "Data Governance", "Cloud VPC"],
            },
            {
                "scene_title": "DISTRIBUTED CRAFT",
                "narration": "Subscribe to Distributed Craft for more deep dives.",
            },
        ]

        specs = [
            extract_remotion_scene(sc, "FDE India Pay", idx, len(raw_scenes), 90)
            for idx, sc in enumerate(raw_scenes)
        ]
        self.assertEqual([s["visualType"] for s in specs], [
            "hero_counter",
            "bar_chart",
            "donut_grid",
            "range_bars",
            "pillars_bridge",
            "outro_cta",
        ])
        self.assertEqual(specs[0]["chartData"]["counterTarget"], 1807)
        self.assertGreaterEqual(len(specs[1]["chartData"]["bars"]), 3)
        self.assertGreaterEqual(len(specs[2]["chartData"]["donuts"]), 2)
        self.assertEqual(specs[2]["chartData"].get("calloutValue"), "~1%")
        self.assertEqual(len(specs[3]["chartData"]["ranges"]), 2)
        self.assertEqual(specs[3]["chartData"]["summaryCard"]["amount"], "$33,607")
        self.assertEqual(specs[4]["chartData"]["bridgeLeft"], "Cloud deployment & enterprise security")
        self.assertEqual(specs[4]["chartData"]["bridgeRight"], "Data governance & compliance")

    def test_render_with_engine_remotion_produces_valid_mp4(self):
        plan = {
            "topic": "FDE Data Benchmark Smoke",
            "header_title": "FDE BENCHMARK",
            "renderEngine": "remotion",
            "aspectRatio": "16:9",
            "scenes": [
                {
                    "id": 1,
                    "scene_title": "THE 1807 PERCENT SURGE",
                    "narration": "FDE roles surged 1,807% YoY with pay from 12 LPA to 73.6 LPA.",
                    "key_points": ["+1,807% Surge", "12 to 73.6 LPA"],
                },
                {
                    "id": 2,
                    "scene_title": "SURVEY ADOPTION",
                    "narration": "The 2026 Scaler and CMR Survey finds 60% hiring within 12 months and 88% expecting demand growth, at 1% penetration.",
                    "key_points": ["60% Hiring", "88% Demand"],
                },
            ],
        }
        spec = plan_to_engine_scene(plan, aspect_ratio="16:9", durations=[2.0, 2.0], fps=30)
        props = build_remotion_props(spec)
        self.assertEqual(len(props["scenes"]), 2)
        with tempfile.TemporaryDirectory() as tmpdir:
            out_mp4 = os.path.join(tmpdir, "remotion_smoke.mp4")
            res = render_with_engine("remotion", spec, out_mp4, aspect_ratio="16:9", fps=30)
            self.assertTrue(res["ok"])
            self.assertEqual(res["engine"], "remotion")
            self.assertTrue(os.path.exists(out_mp4))
            self.assertGreater(os.path.getsize(out_mp4), 10000)
            self.assertGreaterEqual(ffprobe_duration(out_mp4), 3.0)

    def test_sanitizes_opening_hook_and_extracts_kafka_layouts(self):
        from engines.scene_schema import _derive_scene_title

        # Meta titles and dangling prepositions must NEVER reach rendered video
        t0 = _derive_scene_title("OPENING HOOK", {"narration": "Apache Kafka powers event pipelines."}, "Apache Kafka 101", 0)
        self.assertNotIn("OPENING HOOK", t0)
        self.assertEqual(t0, "APACHE KAFKA 101")

        t1 = _derive_scene_title("BODY BEAT 1: QUICK FIX", {}, "Topic", 1)
        self.assertEqual(t1, "QUICK FIX")

        t2 = _derive_scene_title("CASE STUDY 1: QUICK FIX FOR", {}, "Topic", 2)
        self.assertEqual(t2, "QUICK FIX")

        kafka_plan = {
            "topic": "Apache Kafka 101",
            "renderEngine": "remotion",
            "aspectRatio": "16:9",
            "scenes": [
                {
                    "id": 1,
                    "scene_title": "OPENING HOOK",
                    "narration": "Apache Kafka powers some of the world's largest real-time event streaming platforms.",
                    "key_points": ["Event Streaming", "Distributed Log", "High Throughput"],
                },
                {
                    "id": 2,
                    "scene_title": "ARCHITECTURE ROADMAP",
                    "archetype": "roadmap",
                    "narration": "Here is the roadmap to understand how Kafka works.",
                    "key_points": ["Messages", "Topics & Partitions", "Producers", "Consumers", "Clusters", "Use Cases"],
                },
                {
                    "id": 3,
                    "scene_title": "PRODUCER TO CONSUMER PIPELINE",
                    "archetype": "partition_grid",
                    "narration": "Producers write batches into partitioned Kafka brokers while consumer groups read offsets.",
                    "nodes": [
                        {"label": "Kafka Producer", "sublabel": "Batches & Keys"},
                        {"label": "Kafka Broker", "sublabel": "Topic Partitions"},
                        {"label": "Consumer Group", "sublabel": "Offset Tracking"},
                    ],
                },
                {
                    "id": 4,
                    "scene_title": "REAL WORLD USE CASES",
                    "narration": "Four major real-world applications dominate Kafka production deployments.",
                    "key_points": ["Log Aggregation", "Real-Time Streaming", "Change Data Capture", "Monitoring & Alerts"],
                },
                {
                    "id": 5,
                    "scene_title": "DISTRIBUTED CRAFT",
                    "archetype": "outro_summary",
                    "narration": "Subscribe to Distributed Craft for more backend deep dives.",
                },
            ],
        }
        spec = plan_to_engine_scene(kafka_plan, aspect_ratio="16:9", durations=[2.0, 2.0, 2.0, 2.0, 2.0], fps=30)
        props = build_remotion_props(spec)
        self.assertEqual([s["visualType"] for s in props["scenes"]], [
            "title_hero",
            "roadmap_grid",
            "pipeline_flow",
            "use_case_quadrants",
            "outro_cta",
        ])
        for sc in props["scenes"]:
            self.assertNotIn("OPENING HOOK", sc["title"].upper())
            self.assertNotIn("OPENING HOOK", sc["badge"].upper())
        # Broker node should get partition slots
        self.assertTrue(props["scenes"][2]["chartData"]["pipelineSteps"][1].get("slots"))


