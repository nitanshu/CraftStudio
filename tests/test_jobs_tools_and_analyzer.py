"""Unit & API tests for Background Automation Jobs, Rapid Media Tools, and Video Analyzer."""
import os
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

from core.config import BASE_DIR, PROJECTS_DIR
from modules import module_jobs
from tests.helpers import client, make_test_mp4


class TestBackgroundAutomationJobs(unittest.TestCase):
    def test_job_failure_preserves_step_logs_and_happy_path_completes(self):
        tok = "e2e_jobs_tok"
        h = {"X-User-Token": tok}

        def fail_visuals(*a, **kw):
            raise RuntimeError("Simulated visual engine timeout")

        with patch.object(module_jobs, "module3_script", return_value={
            "slug": "job_test_slug", "scenes": [{"clip": "1.mp4", "narration": "hello"}], "retention": {"overall_retention_score": 88}
        }), patch.object(module_jobs, "module4_generate", side_effect=fail_visuals):
            r_q = client.post("/api/jobs/automate", headers=h, json={"topic": "Kafka Architecture Test", "target_minutes": 1, "platform": "both"})
            self.assertEqual(r_q.status_code, 200)
            jid = r_q.json()["job"]["id"]

            job = {}
            for _ in range(30):
                job = client.get(f"/api/jobs/{jid}", headers=h).json()
                if job["status"] in ("completed", "failed"):
                    break
                time.sleep(0.1)

        self.assertEqual(job["status"], "failed")
        self.assertEqual(job["failed_step"], "visuals")
        self.assertIn("Simulated visual engine timeout", job["error_message"])
        steps = {s["key"]: s["status"] for s in job["steps"]}
        self.assertEqual(steps, {
            "script": "done",
            "visuals": "failed",
            "voiceover": "skipped",
            "render": "skipped",
            "critic": "skipped",
            "fixer": "skipped",
            "seo": "skipped",
            "thumbnails": "skipped",
        })

        with patch.object(module_jobs, "module3_script", return_value={
            "slug": "job_test_slug", "scenes": [{"clip": "1.mp4", "narration": "hello"}], "retention": {"overall_retention_score": 91}
        }), patch.object(module_jobs, "module4_generate", return_value={
            "mode": "hyperframes", "clips": [{"filename": "1.mp4", "duration": 10.0}]
        }), patch.object(module_jobs, "module5_voiceover", return_value={
            "segments": [{"clip": "1.mp4", "audio_duration": 8.2, "clip_duration": 10.0, "fits_window": True}]
        }), patch.object(module_jobs, "module6_render", return_value={
            "video_16x9": "/projects/job_test_slug/v16.mp4", "video_9x16": "/projects/job_test_slug/v9.mp4", "duration": 10.0
        }), patch.object(module_jobs, "module7_critic", return_value={
            "passed": False,
            "levels": [{"level": 2, "name": "2. Diagrams + Voiceover Sync", "passed": False, "issues": [{"type": "voiceover_sync", "detail": "Gap > 2.2s"}]}],
            "issues": [{"type": "voiceover_sync", "detail": "Gap > 2.2s"}],
            "planned_fixes": ["Compress silent gaps and normalize loudness."],
        }), patch.object(module_jobs, "module7_fixer", return_value={
            "video_url": "/projects/job_test_slug/fixed.mp4"
        }), patch.object(module_jobs, "suggest_video_metadata", return_value={
            "detected_topic": "Kafka Architecture",
            "titles": [{"style": "High-CTR Hook", "title": "How Kafka Scales"}],
            "youtube_description": "Desc",
            "youtube_tags": "kafka,system design",
            "instagram_caption": "IG",
        }), patch.object(module_jobs, "generate_3_thumbnails", return_value={
            "thumbnails": [{"id": 1, "name": "Opt 1", "url": "/projects/job_test_slug/t1.png"}]
        }):
            r_ok = client.post("/api/jobs/automate", headers=h, json={"topic": "Kafka 8-Stage Test"})
            ok_id = r_ok.json()["job"]["id"]
            ok_job = {}
            for _ in range(30):
                ok_job = client.get(f"/api/jobs/{ok_id}", headers=h).json()
                if ok_job["status"] in ("completed", "failed"):
                    break
                time.sleep(0.1)

        self.assertEqual(ok_job["status"], "completed")
        self.assertTrue(all(s["status"] == "done" and len(s["logs"]) >= 1 for s in ok_job["steps"]))
        self.assertEqual(ok_job["result"]["video_fixed"], "/projects/job_test_slug/fixed.mp4")
        self.assertEqual(ok_job["result"]["seo"]["titles"][0]["title"], "How Kafka Scales")

    def test_job_retry_resumes_from_failed_step_in_place(self):
        tok = "e2e_jobs_retry_tok"
        h = {"X-User-Token": tok}
        script_calls = [0]

        def fake_script(*a, **kw):
            script_calls[0] += 1
            return {
                "slug": "job_retry_slug",
                "scenes": [{"clip": "1.mp4", "scene_title": "Intro", "narration": "hello world", "visual_prompt": "diagram"}],
                "retention": {"overall_retention_score": 89},
            }

        with patch.object(module_jobs, "module3_script", side_effect=fake_script), \
             patch.object(module_jobs, "module4_generate", side_effect=RuntimeError("Visual engine crashed")):
            r_q = client.post("/api/jobs/automate", headers=h, json={"topic": "Retry Resume Test", "target_minutes": 1, "platform": "youtube"})
            self.assertEqual(r_q.status_code, 200)
            jid = r_q.json()["job"]["id"]
            job = {}
            for _ in range(30):
                job = client.get(f"/api/jobs/{jid}", headers=h).json()
                if job["status"] in ("completed", "failed"):
                    break
                time.sleep(0.1)

        self.assertEqual(job["status"], "failed")
        self.assertEqual(job["failed_step"], "visuals")
        self.assertEqual(script_calls[0], 1)

        # Retry with default resume=True -> MUST NOT re-run module3_script, MUST complete in-place
        with patch.object(module_jobs, "module3_script", side_effect=fake_script), \
             patch.object(module_jobs, "module4_generate", return_value={"renderEngine": "hyperframes", "clips": [{"filename": "1.mp4", "duration": 6.0}]}), \
             patch.object(module_jobs, "module5_voiceover", return_value={"segments": [{"clip": "1.mp4", "audio_duration": 4.2, "clip_duration": 6.0, "fits_window": True}]}), \
             patch.object(module_jobs, "module6_render", return_value={"video_16x9": "/projects/job_retry_slug/v16.mp4", "video_9x16": "", "duration": 6.0}), \
             patch.object(module_jobs, "module7_critic", return_value={"passed": True, "levels": [], "issues": [], "planned_fixes": []}), \
             patch.object(module_jobs, "suggest_video_metadata", return_value={"detected_topic": "Retry Resume", "titles": [{"style": "SEO", "title": "Retry Works"}], "youtube_description": "d", "youtube_tags": "t", "instagram_caption": "ig"}), \
             patch.object(module_jobs, "generate_3_thumbnails", return_value={"thumbnails": [{"id": 1, "name": "T1", "url": "/projects/job_retry_slug/t1.png"}]}):
            r_retry = client.post(f"/api/jobs/{jid}/retry", headers=h, json={})
            self.assertEqual(r_retry.status_code, 200, r_retry.text)
            rb = r_retry.json()
            self.assertTrue(rb["in_place"])
            self.assertEqual(rb["resumed_from"], "visuals")

            done_job = {}
            for _ in range(30):
                done_job = client.get(f"/api/jobs/{jid}", headers=h).json()
                if done_job["status"] in ("completed", "failed"):
                    break
                time.sleep(0.1)

        self.assertEqual(script_calls[0], 1, "Retry from failed step must not re-run completed script stage")
        self.assertEqual(done_job["status"], "completed")
        self.assertEqual(done_job["failed_step"], "")
        self.assertTrue(all(s["status"] == "done" for s in done_job["steps"]))
        self.assertEqual(done_job["result"]["video_16x9"], "/projects/job_retry_slug/v16.mp4")

        # Explicit resume=False spawns a brand-new job
        with patch.object(module_jobs, "module3_script", side_effect=fake_script), \
             patch.object(module_jobs, "module4_generate", return_value={"renderEngine": "hyperframes", "clips": [{"filename": "1.mp4", "duration": 6.0}]}), \
             patch.object(module_jobs, "module5_voiceover", return_value={"segments": []}), \
             patch.object(module_jobs, "module6_render", return_value={"video_16x9": "/projects/job_retry_slug/v16.mp4", "duration": 6.0}), \
             patch.object(module_jobs, "module7_critic", return_value={"passed": True, "levels": [], "issues": [], "planned_fixes": []}), \
             patch.object(module_jobs, "suggest_video_metadata", return_value={"detected_topic": "Retry", "titles": [], "youtube_description": "", "youtube_tags": "", "instagram_caption": ""}), \
             patch.object(module_jobs, "generate_3_thumbnails", return_value={"thumbnails": []}):
            r_full = client.post(f"/api/jobs/{jid}/retry", headers=h, json={"resume": False})
            self.assertEqual(r_full.status_code, 200)
            self.assertFalse(r_full.json()["in_place"])
            self.assertNotEqual(r_full.json()["job"]["id"], jid)
            new_id = r_full.json()["job"]["id"]
            for _ in range(30):
                st = client.get(f"/api/jobs/{new_id}", headers=h).json()
                if st["status"] in ("completed", "failed"):
                    break
                time.sleep(0.1)
        self.assertEqual(script_calls[0], 2)

        # Explicit invalid step returns 400
        bad = client.post(f"/api/jobs/{jid}/retry", headers=h, json={"from_step": "bogus_step", "resume": True})
        self.assertEqual(bad.status_code, 400)


class TestRapidToolsAndAnalyzer(unittest.TestCase):
    def test_rapid_media_tools(self):
        h = {"X-User-Token": "e2e_test_tok_1"}
        self.assertEqual(client.get("/api/tools/voices", headers=h).status_code, 200)
        r_tts = client.post("/api/tools/tts", headers=h, json={
            "text": "Redis cluster distributes hash slots across primary nodes cleanly.",
            "voice": "en-US-AndrewNeural",
            "use_lexicon": True,
        })
        self.assertEqual(r_tts.status_code, 200)
        tts_data = r_tts.json()
        self.assertTrue(tts_data["audio_url"].startswith("/projects/tools_output/"))
        self.assertGreater(tts_data["duration"], 0.5)

        audio_file = os.path.join(BASE_DIR, tts_data["audio_url"].lstrip("/"))
        with tempfile.TemporaryDirectory() as td:
            sample_mp4 = os.path.join(td, "sample.mp4")
            import subprocess
            subprocess.run([
                "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#07080c:s=640x360:r=24",
                "-i", audio_file, "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", sample_mp4,
            ], check=True, capture_output=True)

            with open(sample_mp4, "rb") as f:
                r_ar = client.post("/api/tools/convert", headers=h, files={"file": ("sample.mp4", f, "video/mp4")}, data={"target_ar": "1:1", "fit_mode": "blur_bg"})
            self.assertEqual(r_ar.status_code, 200)
            self.assertIn("square_1x1", r_ar.json()["video_url"])

            with open(sample_mp4, "rb") as f:
                r_cap = client.post("/api/tools/caption", headers=h, files={"file": ("sample.mp4", f, "video/mp4")}, data={"style": "Obsidian", "language": "English"})
            self.assertEqual(r_cap.status_code, 200)
            self.assertGreaterEqual(r_cap.json()["word_count"], 3)
            self.assertTrue(r_cap.json()["video_url"].endswith(".mp4"))

    def test_video_analyzer_upload_and_history(self):
        h = {"X-User-Token": "qa_analyzer_tok"}
        with tempfile.NamedTemporaryFile(suffix=".mp4") as tmp:
            make_test_mp4(tmp.name, width=1280, height=720, duration_s=2, with_audio=True)
            with open(tmp.name, "rb") as f:
                res = client.post(
                    "/api/analyzer/upload",
                    headers=h,
                    files={"file": ("sample_3d_ref.mp4", f, "video/mp4")},
                    data={"focus_question": "What vector animation tools does this use?"},
                )
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["telemetry"]["width"], 1280)
        self.assertEqual(body["telemetry"]["height"], 720)
        self.assertGreaterEqual(len(body["keyframes"]), 1)
        self.assertGreaterEqual(len(body["analysis"]["visual_components"]), 1)

        hist = client.get("/api/analyzer/history", headers=h)
        self.assertEqual(hist.status_code, 200)
        self.assertLessEqual(len(hist.json()["items"]), 3)
        self.assertEqual(hist.json()["items"][0]["slug"], body["slug"])
        self.assertIn("Recent Analyzed Videos (Last 3)", client.get("/").text)

        # Verify recreation blueprint + one-click initiation (studio_snapshot with extracted audio & explainroo_load)
        rec = body["analysis"]["recreate_in_craftstudio"]
        self.assertTrue(rec["can_recreate"])
        self.assertIn("recommended_engine", rec)
        self.assertEqual(rec["recommended_aspect_ratio"], "16:9")
        self.assertGreaterEqual(len(rec["scenes"]), 3)
        self.assertTrue(rec["can_reuse_source_audio"])

        r_init = client.post("/api/analyzer/initiate", headers=h, json={
            "analysis_slug": body["slug"],
            "topic": "Recreated Reference Architecture",
            "angle": rec["suggested_angle"],
            "engine": "hyperframes",
            "aspect_ratio": "16:9",
            "audio_mode": "extract_original_audio",
            "transcript_mode": "same_transcript",
            "scenes": rec["scenes"][:3],
            "action": "load_studio",
        })
        self.assertEqual(r_init.status_code, 200, r_init.text)
        idata = r_init.json()
        self.assertEqual(idata["mode"], "studio_snapshot")
        new_slug = idata["slug"]
        try:
            self.assertEqual(idata["snapshot"]["scene_count"], 3)
            self.assertTrue(idata["snapshot"]["has_voiceover"])
            self.assertEqual(idata["snapshot"]["voiceover_count"], 3)
        finally:
            shutil.rmtree(os.path.join(PROJECTS_DIR, new_slug), ignore_errors=True)
            shutil.rmtree(os.path.join(PROJECTS_DIR, body["slug"]), ignore_errors=True)

        with patch("engines.explainroo.author.call_llm", return_value=None):
            r_er = client.post("/api/analyzer/initiate", headers=h, json={
                "analysis_slug": "",
                "topic": "Recreated Simple Diagram",
                "engine": "explainroo",
                "aspect_ratio": "16:9",
                "script_text": "Producers send events into partitioned topics.",
                "action": "load_studio",
            })
        self.assertEqual(r_er.status_code, 200, r_er.text)
        self.assertEqual(r_er.json()["mode"], "explainroo_load")
        self.assertIn("[#", r_er.json()["script_md"])

    def test_analyzer_cleanup_flat_style_and_tight_chunking(self):
        from PIL import Image, ImageDraw
        from modules.module_analyzer import _clean_transcript_text, _inspect_visual_style, _split_transcript_into_scenes

        dirty = (
            "Hello everyone. McAfka's petitions replicate by-sized messages reliably. "
            "Check out blog.bibago.com and sign up for our newsletter. Don't forget to subscribe and hit the bell!"
        )
        cleaned = _clean_transcript_text(dirty)
        self.assertNotIn("McAfka", cleaned)
        self.assertNotIn("bibago.com", cleaned.lower())
        self.assertNotIn("subscribe", cleaned.lower())
        self.assertIn("Kafka", cleaned)
        self.assertIn("partitions", cleaned)
        self.assertIn("bite-sized", cleaned)

        long_text = " ".join(f"Sentence number {i} explains how producers publish ordered records to partitions safely." for i in range(1, 25))
        scenes = _split_transcript_into_scenes(
            transcript=long_text,
            topic="Kafka Ordering",
            visual_components=["Producer", "Broker Partition"],
            style_prompt="2D icon explainer",
            palette="Dark slate",
        )
        self.assertGreaterEqual(len(scenes), 5)
        for sc in scenes:
            self.assertLessEqual(len(sc["narration"].split()), 38)

        with tempfile.TemporaryDirectory() as td:
            fpaths = []
            for idx in range(2):
                fp = os.path.join(td, f"flat_{idx}.png")
                img = Image.new("RGB", (640, 360), (24, 24, 27))
                dr = ImageDraw.Draw(img)
                dr.rectangle((80 + idx * 40, 80, 220 + idx * 40, 180), outline=(56, 189, 248), width=3)
                dr.rectangle((360, 120, 500, 220), fill=(39, 39, 42), outline=(16, 185, 129), width=2)
                img.save(fp)
                fpaths.append(fp)
            vstyle = _inspect_visual_style(fpaths)
            self.assertTrue(vstyle["is_flat_diagram"])
            self.assertGreaterEqual(vstyle["bg_uniformity"], 0.72)

        from modules.module_analyzer import _build_recreation_blueprint
        bp = _build_recreation_blueprint(
            ai={"tech_stack_estimate": {"uses_threejs_or_3d": True}, "recreate_in_craftstudio": {"recommended_engine": "hyperframes"}},
            meta={"title": "Kafka Overview"},
            telemetry={"aspect_ratio": "16:9", "speaking_wpm": 145, "has_audio": True},
            transcript=cleaned,
            visual_style=vstyle,
        )
        self.assertEqual(bp["recommended_engine"], "explainroo")


if __name__ == "__main__":
    unittest.main()

