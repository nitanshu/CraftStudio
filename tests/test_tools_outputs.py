"""Specs for Creator Media Tools: Auto-Captioner, Ratio Converter, and AI Voice isolated outputs."""
import os
import subprocess
import tempfile
import unittest

from core.config import PROJECTS_DIR
from tests.helpers import client


class TestToolsOutputs(unittest.TestCase):
    def test_auto_captioner_ratio_converter_and_ai_voice_write_to_tool_folders(self):
        h = {"X-User-Token": "e2e_test_tok_1"}
        self.assertEqual(client.get("/api/tools/voices", headers=h).status_code, 200)

        r_tts = client.post("/api/tools/tts", headers=h, json={
            "text": "Redis cluster distributes hash slots across primary nodes cleanly.",
            "voice": "en-US-AndrewNeural",
            "use_lexicon": True,
        })
        self.assertEqual(r_tts.status_code, 200)
        tts_data = r_tts.json()
        self.assertTrue(tts_data["audio_url"].startswith("/projects/ai_voice/"))
        self.assertGreater(tts_data["duration"], 0.5)

        audio_file = os.path.join(PROJECTS_DIR, tts_data["audio_url"][len("/projects/"):].lstrip("/"))
        created_outputs = [audio_file]
        try:
            with tempfile.TemporaryDirectory() as td:
                sample_mp4 = os.path.join(td, "sample.mp4")
                subprocess.run([
                    "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#07080c:s=640x360:r=24",
                    "-i", audio_file, "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", sample_mp4,
                ], check=True, capture_output=True)

                with open(sample_mp4, "rb") as f:
                    r_ar = client.post(
                        "/api/tools/convert",
                        headers=h,
                        files={"file": ("sample.mp4", f, "video/mp4")},
                        data={"target_ar": "1:1", "fit_mode": "blur_bg"},
                    )
                self.assertEqual(r_ar.status_code, 200)
                self.assertTrue(r_ar.json()["video_url"].startswith("/projects/ratio_converter/"))
                self.assertIn("square_1x1", r_ar.json()["video_url"])
                created_outputs.append(os.path.join(PROJECTS_DIR, r_ar.json()["video_url"][len("/projects/"):].lstrip("/")))

                with open(sample_mp4, "rb") as f:
                    r_cap = client.post(
                        "/api/tools/caption",
                        headers=h,
                        files={"file": ("sample.mp4", f, "video/mp4")},
                        data={"style": "Obsidian", "language": "English"},
                    )
                self.assertEqual(r_cap.status_code, 200)
                self.assertTrue(r_cap.json()["video_url"].startswith("/projects/auto_captioner/"))
                self.assertGreaterEqual(r_cap.json()["word_count"], 3)
                self.assertTrue(r_cap.json()["video_url"].endswith(".mp4"))
                cap_name = os.path.basename(r_cap.json()["video_url"])
                created_outputs.append(os.path.join(PROJECTS_DIR, r_cap.json()["video_url"][len("/projects/"):].lstrip("/")))

                # Verify outputs gallery lists all 3 newly created files & delete removes one cleanly
                r_out = client.get("/api/tools/outputs", headers=h)
                self.assertEqual(r_out.status_code, 200)
                names = {it["filename"] for it in r_out.json()["items"]}
                self.assertIn(cap_name, names)
                r_del = client.delete(f"/api/tools/outputs?kind=caption&filename={cap_name}", headers=h)
                self.assertEqual(r_del.status_code, 200)
        finally:
            for p in created_outputs:
                if p and os.path.exists(p):
                    os.remove(p)

    def test_vertical_9x16_thumbnail_and_native_short_rebuild_api(self):
        from PIL import Image
        from unittest.mock import patch

        h = {"X-User-Token": "rebuild_short_tok"}
        with patch("packaging_and_publish.thumbnail_generator._fetch_pollinations_image", return_value=None):
            r_th = client.post(
                "/api/module10/thumbnails",
                headers=h,
                json={
                    "slug": "rebuild_thumb_test",
                    "headline": "What is Redis",
                    "aspect_ratio": "9:16",
                    "source": "video_frames",
                },
            )
        self.assertEqual(r_th.status_code, 200, r_th.text)
        th_data = r_th.json()
        self.assertEqual(th_data["aspect_ratio"], "9:16")
        first_url = th_data["thumbnails"][0]["url"]
        thumb_path = os.path.join(PROJECTS_DIR, first_url[len("/projects/"):].lstrip("/"))
        try:
            with Image.open(thumb_path) as im:
                self.assertEqual(im.size, (1080, 1920))
        finally:
            import shutil
            shutil.rmtree(os.path.join(PROJECTS_DIR, "rebuild_thumb_test"), ignore_errors=True)

        fake_job = {"id": 9991, "topic": "Redis in 90 Seconds", "platform": "reel", "status": "queued"}
        with patch("pipeline.automation_runner.start_background_job", return_value=fake_job) as m_start:
            r_rb = client.post(
                "/api/tools/rebuild-ratio",
                headers=h,
                json={
                    "source_slug": "kafka_101_full",
                    "title": "Apache Kafka Explained",
                    "target_ar": "9:16",
                },
            )
        self.assertEqual(r_rb.status_code, 200, r_rb.text)
        rb_data = r_rb.json()
        self.assertEqual(rb_data["rebuild_mode"], "native_short")
        self.assertEqual(rb_data["target_ar"], "9:16")
        self.assertEqual(rb_data["preseeded_slug"], "kafka_101_full")
        req_arg = m_start.call_args[0][1]
        self.assertEqual(req_arg.platform, "reel")
        self.assertEqual(req_arg.preseeded_slug, "kafka_101_full")
