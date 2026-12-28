"""Unit & API tests for Standalone Simple YouTube Video (Explainroo Engine) and Pipeline Isolation."""
import os
import time
import unittest
from unittest.mock import patch

from core.config import SIMPLE_VIDEOS_DIR
from engines.explainroo import build_explainroo_files
from tests.helpers import client


class TestSimpleVideoExplainroo(unittest.TestCase):
    def test_options_diagnostics_and_strict_pipeline_isolation(self):
        h = {"X-User-Token": "e2e_test_tok_1"}
        hc = client.get("/api/settings/health-check", headers=h)
        self.assertEqual(hc.status_code, 200)
        checks = hc.json().get("checks", [])
        self.assertTrue(any(c.get("id") == "explainroo" and c.get("ready") for c in checks))

        opts = client.get("/api/simple-video/options", headers=h)
        self.assertEqual(opts.status_code, 200)
        odata = opts.json()
        self.assertTrue(odata["ready"])
        self.assertEqual(odata["default_theme"], "studio")
        self.assertEqual(odata["default_aspect"], "16:9")
        self.assertIn("studio", odata["looks"])

        index_html = client.get("/").text
        self.assertIn('id="view-simple"', index_html)
        ql_engine_block = index_html.split('id="qlEngineSelect"')[1].split("</select>")[0]
        self.assertIn('value="explainroo"', ql_engine_block)
        bento_engine_block = index_html.split('id="bentoPromptEngine"')[1].split("</select>")[0]
        self.assertIn('value="explainroo"', bento_engine_block)
        self.assertIn('id="analyzerRecreateCard"', index_html)
        self.assertIn('id="simpleLivePanel"', index_html)
        self.assertNotIn('requestRenderConfirm(', index_html)
        self.assertTrue(os.path.isdir(SIMPLE_VIDEOS_DIR))

        hist = client.get("/api/simple-video/history", headers=h)
        self.assertEqual(hist.status_code, 200)
        hdata = hist.json()
        self.assertIsInstance(hdata.get("items"), list)
        self.assertLessEqual(len(hdata.get("items") or []), 3)
        self.assertLessEqual(len(hdata.get("samples") or []), 3)
        for sp in (hdata.get("samples") or []):
            self.assertTrue(sp.get("rendered"))
            self.assertTrue(sp.get("video_url"))

        with patch("core.llm.call_llm", return_value=None):
            sug = client.post("/api/simple-video/suggest-angle", headers=h, json={"topic": "Consistent Hashing"})
        self.assertEqual(sug.status_code, 200, sug.text)
        self.assertEqual(len(sug.json()["suggestions"]), 3)

    def test_multi_scene_author_and_preview_script(self):
        with patch("engines.explainroo.author.call_llm", return_value=None):
            built = build_explainroo_files(
                topic="Consistent Hashing Ring Explained",
                content="Nodes sit on a hash ring. Virtual nodes balance load across partitions. Replicas survive failover cleanly.",
                angle="Zero-downtime distributed caching",
                target_seconds=60,
            )
        self.assertIn("[#", built["script_md"])
        self.assertIn("./format.js", built["scenes_js"])
        self.assertGreaterEqual(len((built.get("storyboard") or {}).get("scenes") or []), 5)

        with patch("engines.explainroo.author.call_llm", return_value=None):
            prev = client.post("/api/simple-video/preview-script", headers={"X-User-Token": "e2e_test_tok_1"}, json={
                "topic": "Explainroo Preview Multi-Scene",
                "angle": "Visual first-principles walkthrough",
                "content": "Cache aside reduces database load while replicas isolate node failures cleanly.",
                "target_seconds": 60,
            })
        self.assertEqual(prev.status_code, 200, prev.text)
        pdata = prev.json()
        self.assertIn("[#", pdata["script_md"])
        self.assertIn("export default", pdata["scenes_js"])
        self.assertGreaterEqual(pdata["script_md"].count("## "), 5)
        self.assertIn("Topic: Explainroo Preview Multi-Scene", pdata["youtube_description"])
        self.assertIn("Hook / Focus: Visual first-principles walkthrough", pdata["youtube_description"])
        self.assertIn("Length: ~60s", pdata["youtube_description"])
        self.assertTrue(all("Hook/Focus: Visual first-principles walkthrough" in sp["prompt"] for sp in pdata["scene_prompts"]))

        weak_llm = '{"title": "Cluster vs Non-Cluster Indexing", "scenes": [' + ",".join([
            '{"id":"s1","kind":"spaghetti_problem","heading":"Workload","left":[{"label":"High"},{"label":"Reads"},{"label":"Writes"}],"right":[{"label":"Low"},{"label":"Reads"},{"label":"Writes"}],"speech":"Clustered indexes sort rows on disk."}',
            '{"id":"s2","kind":"hub_spoke","heading":"Hub","left":[{"label":"Many"},{"label":"Queries"}],"right":[{"label":"Few"},{"label":"Simple"}],"speech":"Non-clustered uses pointers."}',
            '{"id":"s3","kind":"split_fanout","heading":"Fanout","left":[{"label":"More"},{"label":"Items"}],"right":[{"label":"Less"},{"label":"Node"}],"speech":"Range scans are fast."}',
            '{"id":"s4","kind":"sequence_cells","heading":"Seq","cells":["1","2","3"],"speech":"Primary keys define disk order."}',
            '{"id":"s5","kind":"trio_lifecycle","heading":"End","steps":[{"label":"Step"},{"label":"Part"},{"label":"Intro"}],"speech":"Choose based on workload."}'
        ]) + ']}'
        with patch("engines.explainroo.author.call_llm", return_value=weak_llm):
            cmp_res = build_explainroo_files(
                topic="Cluster vs Non-Cluster Indexing",
                content="Clustered indexes sort data rows on disk. Non-clustered indexes use pointer trees.",
                angle="When to choose which",
                target_seconds=60,
            )
        self.assertNotIn('"High"', cmp_res["scenes_js"])
        self.assertIn("Topic: Cluster vs Non-Cluster Indexing", cmp_res["youtube_description"])
        self.assertIn("Hook / Focus: When to choose which", cmp_res["youtube_description"])

    def test_async_simple_video_run_and_history_isolation(self):
        mock_res = {
            "slug": "mock_kafka_simple",
            "engine": "explainroo",
            "topic": "Mock Kafka Simple",
            "theme": "studio",
            "aspectRatio": "16:9",
            "voice": "af_heart",
            "duration": 42.0,
            "width": 1920,
            "height": 1080,
            "video_url": "/simple-videos/mock_kafka_simple/mock_kafka_simple_explainroo_16x9.mp4",
            "video_16x9": "/simple-videos/mock_kafka_simple/mock_kafka_simple_explainroo_16x9.mp4",
            "video_9x16": "",
            "cover_url": "",
            "srt_url": "",
            "chapters_url": "",
            "chapters_text": "0:00 Intro",
            "srt_text": "",
            "stills": [],
            "script_md": "# Mock",
            "scenes_js": "export default {};",
            "verify": {"ok": True},
        }
        with patch("modules.module_simple_video.generate_explainroo_video", return_value=mock_res):
            r = client.post("/api/simple-video/start", headers={"X-User-Token": "e2e_test_tok_1"}, json={
                "topic": "Mock Kafka Simple",
                "content": "Producers write to topics.",
                "theme": "studio",
                "aspectRatio": "16:9",
            })
            self.assertEqual(r.status_code, 200, r.text)
            run_id = r.json()["run_id"]
            st = {}
            for _ in range(25):
                st = client.get(f"/api/simple-video/run/{run_id}").json()
                if st["status"] in ("done", "error"):
                    break
                time.sleep(0.05)

        self.assertEqual(st["status"], "done")
        self.assertEqual(st["progress_pct"], 100)
        self.assertEqual(st["result"]["video_url"], mock_res["video_url"])

    def test_retry_from_failed_step_resumes_in_place(self):
        calls = []
        mock_res = {
            "slug": "retry_kafka_simple",
            "engine": "explainroo",
            "topic": "Retry Kafka Simple",
            "theme": "studio",
            "aspectRatio": "16:9",
            "voice": "hm_omega",
            "duration": 38.0,
            "width": 1920,
            "height": 1080,
            "video_url": "/simple-videos/retry_kafka_simple/retry_kafka_simple_explainroo_16x9.mp4",
            "stills": [],
            "verify": {"ok": True},
        }

        def _fail_on_voice(*args, **kwargs):
            calls.append(dict(kwargs))
            cb = kwargs.get("step_cb")
            if cb:
                cb(1, "Init Project")
                cb(2, "Script & Scenes")
                cb(3, "Voice & Timing")
            raise RuntimeError("voice synthesis failed")

        def _succeed_on_resume(*args, **kwargs):
            calls.append(dict(kwargs))
            cb = kwargs.get("step_cb")
            if cb:
                cb(4, "Layout Check & Stills")
                cb(5, "Render Video")
                cb(6, "Verify Output")
            return mock_res

        h = {"X-User-Token": "e2e_retry_tok"}
        with patch("modules.module_simple_video.generate_explainroo_video", side_effect=_fail_on_voice):
            r = client.post("/api/simple-video/start", headers=h, json={
                "topic": "Retry Kafka Simple",
                "language": "hi",
                "voice": "am_michael",
            })
            self.assertEqual(r.status_code, 200, r.text)
            run_id = r.json()["run_id"]
            st = {}
            for _ in range(25):
                st = client.get(f"/api/simple-video/run/{run_id}").json()
                if st["status"] in ("done", "error"):
                    break
                time.sleep(0.05)

        self.assertEqual(st["status"], "error")
        self.assertEqual(st["failed_step"], 3)
        self.assertEqual(st["steps"][0]["status"], "done")
        self.assertEqual(st["steps"][1]["status"], "done")
        self.assertEqual(st["steps"][2]["status"], "failed")

        with patch("modules.module_simple_video.generate_explainroo_video", side_effect=_succeed_on_resume):
            r_retry = client.post(f"/api/simple-video/run/{run_id}/retry", headers=h, json={"voice": "hm_omega"})
            self.assertEqual(r_retry.status_code, 200, r_retry.text)
            self.assertEqual(r_retry.json()["resume_step"], 3)
            st2 = {}
            for _ in range(25):
                st2 = client.get(f"/api/simple-video/run/{run_id}").json()
                if st2["status"] in ("done", "error"):
                    break
                time.sleep(0.05)

        self.assertEqual(st2["status"], "done")
        self.assertEqual(st2["progress_pct"], 100)
        self.assertEqual(calls[-1]["start_step"], 3)
        self.assertEqual(calls[-1]["voice"], "hm_omega")

        html = client.get("/").text
        for marker in ("simpleRetryBtn", "simpleLiveRetryBtn", "simpleLiveSteps", "retrySimpleVideoRun", "Hindi (हिंदी)"):
            self.assertIn(marker, html)

    def test_instant_video_hindi_script_and_voice_mapping(self):
        from engines.explainroo.author import _fallback_storyboard
        from modules.module_simple_video import _KOKORO_TO_EDGE_VOICE

        sb_hi = _fallback_storyboard("Battle of Buxar 1764", language="hi")
        self.assertTrue(any("है" in s.get("speech", "") for s in sb_hi["scenes"]), sb_hi)
        self.assertEqual(_KOKORO_TO_EDGE_VOICE.get("hf_alpha"), "hi-IN-SwaraNeural")
        self.assertEqual(_KOKORO_TO_EDGE_VOICE.get("hm_omega"), "hi-IN-MadhurNeural")


if __name__ == "__main__":
    unittest.main()

