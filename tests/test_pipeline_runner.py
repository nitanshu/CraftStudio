"""Specs for 8-stage background automation pipeline runner & in-place step retry."""
import time
import unittest
from unittest.mock import patch

from pipeline import automation_runner as module_jobs
from tests.helpers import client


class TestPipelineRunner(unittest.TestCase):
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
        }), patch.object(module_jobs, "evaluate_ypp_readiness", return_value={
            "readiness_score": 90,
            "verdict": "PASS",
            "breakdown": {"creator_angle_presence": 23, "self_similarity": 18, "hook_originality": 14, "external_overlap": 13, "format_rotation": 9, "policy_risk": 13},
            "reasons": ["Ready for packaging and publication."],
            "suggested_fixes": [],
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

        with patch.object(module_jobs, "module3_script", side_effect=fake_script), \
             patch.object(module_jobs, "module4_generate", return_value={"renderEngine": "hyperframes", "clips": [{"filename": "1.mp4", "duration": 6.0}]}), \
             patch.object(module_jobs, "module5_voiceover", return_value={"segments": [{"clip": "1.mp4", "audio_duration": 4.2, "clip_duration": 6.0, "fits_window": True}]}), \
             patch.object(module_jobs, "module6_render", return_value={"video_16x9": "/projects/job_retry_slug/v16.mp4", "video_9x16": "", "duration": 6.0}), \
             patch.object(module_jobs, "module7_critic", return_value={"passed": True, "levels": [], "issues": [], "planned_fixes": []}), \
             patch.object(module_jobs, "evaluate_ypp_readiness", return_value={"readiness_score": 90, "verdict": "PASS", "breakdown": {"creator_angle_presence": 23, "self_similarity": 18, "hook_originality": 14, "external_overlap": 13, "format_rotation": 9, "policy_risk": 13}, "reasons": ["Ready"], "suggested_fixes": []}), \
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

        with patch.object(module_jobs, "module3_script", side_effect=fake_script), \
             patch.object(module_jobs, "module4_generate", return_value={"renderEngine": "hyperframes", "clips": [{"filename": "1.mp4", "duration": 6.0}]}), \
             patch.object(module_jobs, "module5_voiceover", return_value={"segments": []}), \
             patch.object(module_jobs, "module6_render", return_value={"video_16x9": "/projects/job_retry_slug/v16.mp4", "duration": 6.0}), \
             patch.object(module_jobs, "module7_critic", return_value={"passed": True, "levels": [], "issues": [], "planned_fixes": []}), \
             patch.object(module_jobs, "evaluate_ypp_readiness", return_value={"readiness_score": 90, "verdict": "PASS", "breakdown": {"creator_angle_presence": 23, "self_similarity": 18, "hook_originality": 14, "external_overlap": 13, "format_rotation": 9, "policy_risk": 13}, "reasons": ["Ready"], "suggested_fixes": []}), \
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

        bad = client.post(f"/api/jobs/{jid}/retry", headers=h, json={"from_step": "bogus_step", "resume": True})
        self.assertEqual(bad.status_code, 400)
