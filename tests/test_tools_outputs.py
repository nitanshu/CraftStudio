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
                created_outputs.append(os.path.join(PROJECTS_DIR, r_cap.json()["video_url"][len("/projects/"):].lstrip("/")))
        finally:
            for p in created_outputs:
                if p and os.path.exists(p):
                    os.remove(p)
