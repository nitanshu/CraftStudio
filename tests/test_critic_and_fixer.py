"""Unit & API tests for Module 7 (Critic/Fixer QA), Module 8/9 (SEO & Packaging), and Thumbnail Studio."""
import json
import os
import shutil
import unittest
from unittest.mock import patch

from core.config import PROJECTS_DIR
from core.qa_fixer_fx import parse_timestamp_voiceover_patches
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

            with patch("critic_and_fixer.video_critic.call_llm", return_value='{"issues": []}'):
                r_crit = client.post("/api/module7/critic", headers=h, json={"slug": slug})
            self.assertEqual(r_crit.status_code, 200, r_crit.text)
            cbody = r_crit.json()
            self.assertEqual(len(cbody["levels"]), 4)
            self.assertFalse(cbody["levels"][0]["passed"])  # 360p flagged below 720p
            self.assertFalse(cbody["levels"][1]["passed"])  # missing audio + short duration

            # 2. SEO Metadata Suggester returns structured titles, description, tags & Instagram caption
            with patch("packaging_and_publish.seo_and_title.call_llm", return_value=None):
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

            # 4. Publish package endpoint & UI expose video preview URLs
            r_pkg = client.post("/api/module8/package", headers=h, json={"slug": slug, "approve": False})
            self.assertEqual(r_pkg.status_code, 200, r_pkg.text)
            pdata = r_pkg.json()
            self.assertEqual(pdata["video_16x9"], f"/projects/{slug}/{slug}_youtube_16x9.mp4")
            self.assertEqual(pdata["video_preview_url"], f"/projects/{slug}/{slug}_youtube_16x9.mp4")
            pub_tsx = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend", "src", "pages", "studio", "PublishPackPanel.tsx")
            with open(pub_tsx, encoding="utf-8") as f:
                self.assertIn("publishVideoPreviewBox", f.read())
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_fixer_prompt_and_embedded_branding_bgm(self):
        patches = parse_timestamp_voiceover_patches(
            '02:34–02:44: "Updated partitioner voiceover text." 04:21-end: "Subscribe to Distributed Craft now."'
        )
        self.assertEqual(len(patches), 2)
        self.assertEqual(patches[0]["start_sec"], 154.0)
        self.assertIsNone(patches[1]["end_sec"])

        slug = unique_slug("qa_fx_prompt")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        h = {"X-User-Token": "test_m7_tok"}
        try:
            make_test_mp4(os.path.join(pdir, "uploaded.mp4"), width=1280, height=720, duration_s=3, with_audio=True)
            with patch("core.qa_fixer_fx.call_llm", return_value=None), patch("core.qa_fixer_fx.synthesize_tts_clip", return_value=0.0):
                r_fix = client.post(
                    "/api/module7/fixer_step",
                    headers=h,
                    json={
                        "slug": slug,
                        "action": "Apply custom prompt & branding",
                        "issues": [],
                        "custom_prompt": "Add Distributed Craft bottom logo and Subscribe CTA in outro, mix -26 dB ambient BGM with SFX",
                        "add_bgm_sfx": True,
                        "add_branding": True,
                        "remove_blank_frames": True,
                        "is_last": True,
                    },
                )
            self.assertEqual(r_fix.status_code, 200, r_fix.text)
            body = r_fix.json()
            self.assertTrue(body["ok"])
            self.assertTrue(os.path.exists(os.path.join(pdir, f"{slug}_fixed.mp4")))
            acts = " ".join(body["actions_fixed"]).lower()
            self.assertIn("distributed craft", acts)
            self.assertIn("ambient bgm", acts)
            self.assertIn("subscribe", acts)

            # Confirm fixed video appears in Dashboard project_states & built_videos
            r_dash = client.get("/api/dashboard", headers=h)
            self.assertEqual(r_dash.status_code, 200)
            dash = r_dash.json()
            self.assertTrue(any(p["slug"] == slug and p["status"] == "qa_fixed" for p in dash["project_states"]))
            self.assertTrue(any(v["project"] == slug and v["kind"] == "Fixed QA" for v in dash["built_videos"]))
            self.assertIn("post_fix_verification", body)
            self.assertTrue(body["post_fix_verification"]["passed"])
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_critic_detects_structural_blueprint_flaws_and_fixer_reconstructs(self):
        from critic_and_fixer.prompt_fixer import _apply_studio_scene_fixes, _reconstruct_blueprint_from_mp4

        slug = unique_slug("qa_struct")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        h = {"X-User-Token": "test_m7_tok"}
        try:
            make_test_mp4(os.path.join(pdir, f"{slug}_youtube_16x9.mp4"), width=1280, height=720, duration_s=10, with_audio=True)
            with open(os.path.join(pdir, "plan.json"), "w") as f:
                json.dump({
                    "slug": slug,
                    "topic": "Database Sharding",
                    "scenes": [
                        {"id": 1, "clip": "1.mp4", "scene_title": "Ecosystem", "key_points": ["Stage 4", "CURSOR"], "narration": "Test slide one."},
                        {"id": 2, "clip": "2.mp4", "scene_title": "Ecosystem", "key_points": ["Replica 1"], "narration": "Duplicate header slide."},
                    ],
                }, f)

            with patch("critic_and_fixer.video_critic.call_llm", return_value='{"issues": []}'):
                r_c = client.post("/api/module7/critic", headers=h, json={"slug": slug})
            self.assertEqual(r_c.status_code, 200, r_c.text)
            details = " ".join(i["detail"] for i in r_c.json()["issues"])
            self.assertIn("not UPPERCASE", details)
            self.assertIn("Duplicate slide header", details)

            # Fixer normalizes & deduplicates headers/labels and strips placeholders
            with open(os.path.join(pdir, "plan.json")) as f:
                raw_plan = json.load(f)
            with patch("critic_and_fixer.prompt_fixer.call_llm", return_value=None):
                fixed_plan, acts = _apply_studio_scene_fixes(raw_plan, r_c.json()["issues"], "", True, True, "test_m7_tok")
            self.assertEqual(fixed_plan["scenes"][0]["scene_title"], "ECOSYSTEM")
            self.assertEqual(fixed_plan["scenes"][1]["scene_title"], "DISTRIBUTED CRAFT")
            self.assertEqual(fixed_plan["scenes"][0]["key_points"], [])
            self.assertTrue(fixed_plan["reveal_sfx"])

            # Uploaded MP4 reconstruction builds clean Obsidian Glassdeck plan.json scaled by duration
            with patch("critic_and_fixer.prompt_fixer.call_llm", return_value=None):
                rec_plan, rec_acts = _reconstruct_blueprint_from_mp4(
                    slug, pdir, os.path.join(pdir, f"{slug}_youtube_16x9.mp4"), [], "Rebuild as obsidian blueprint", "test_m7_tok"
                )
            self.assertGreaterEqual(len(rec_plan["scenes"]), 6)
            self.assertIn("Obsidian Glassdeck", " ".join(rec_acts))
        finally:
            shutil.rmtree(pdir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

