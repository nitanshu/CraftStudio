"""Unit & API tests for Module 7 (Critic/Fixer QA), Module 8/9 (SEO & Packaging), and Thumbnail Studio."""
import json
import os
import shutil
import unittest
from unittest.mock import patch

from core.config import PROJECTS_DIR
from tests.helpers import client, make_test_mp4, unique_slug


class TestModule7QaAndModule8Packaging(unittest.TestCase):
    def test_critic_upload_inspection_and_seo_suggester(self):
        slug = unique_slug("qa_pkg")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        h = {"X-User-Token": "test_m7_tok"}
        try:
            # 1. Build low-res silent synthetic video -> Critic Level 1 & 2 must flag resolution & duration/audio
            vid_path = make_test_mp4(os.path.join(pdir, f"{slug}_youtube_16x9.mp4"), width=640, height=360, duration_s=2, with_audio=False)
            with open(os.path.join(pdir, "plan.json"), "w") as f:
                json.dump({
                    "slug": slug,
                    "topic": "Consistent Hashing",
                    "header_title": "HASH RING",
                    "header_badge": "SYSTEM DESIGN",
                    "scenes": [{"id": 1, "clip": "1.mp4", "scene_title": "Hash Ring", "narration": "Virtual nodes prevent hot spots."}],
                }, f)

            with patch("modules.module7_qa.call_llm", return_value='{"issues": []}'):
                r_crit = client.post("/api/module7/critic", headers=h, json={"slug": slug})
            self.assertEqual(r_crit.status_code, 200, r_crit.text)
            cbody = r_crit.json()
            self.assertEqual(len(cbody["levels"]), 4)
            self.assertFalse(cbody["levels"][0]["passed"])  # 360p flagged below 720p
            self.assertFalse(cbody["levels"][1]["passed"])  # missing audio + short duration

            # 2. SEO Metadata Suggester returns structured titles, description, tags & Instagram caption
            with patch("modules.module_packaging_ai.call_llm", return_value=None):
                r_seo = client.post("/api/module9/suggest_metadata", headers=h, json={"slug": slug, "hint_topic": "Consistent Hashing"})
            self.assertEqual(r_seo.status_code, 200, r_seo.text)
            sdata = r_seo.json()
            self.assertGreaterEqual(len(sdata["titles"]), 3)
            self.assertIn("Consistent Hashing", sdata["detected_topic"])
            self.assertTrue(os.path.exists(vid_path))

            # 3. Built-in Dark-Obsidian 1280x720 Thumbnail PNG generator + Offline 3x Thumbnail Studio
            r_thumb = client.post("/api/module8/thumbnail", headers=h, json={"slug": slug, "overlay_text": "CONSISTENT HASHING", "badge_text": "SYSTEM DESIGN"})
            self.assertEqual(r_thumb.status_code, 200, r_thumb.text)
            self.assertTrue(os.path.exists(os.path.join(pdir, f"{slug}_thumbnail.png")))

            r_th3 = client.post("/api/module10/thumbnails", headers=h, json={
                "slug": slug,
                "headline": "CONSISTENT HASHING",
                "subtext": "ZERO HOTSPOTS",
                "source": "video_frames",
            })
            self.assertEqual(r_th3.status_code, 200, r_th3.text)
            self.assertEqual(len(r_th3.json()["thumbnails"]), 3)
        finally:
            shutil.rmtree(pdir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

