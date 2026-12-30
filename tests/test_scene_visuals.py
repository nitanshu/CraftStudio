"""Unit & API tests for Module 4 (Visual Generators, Pixabay Header Fix, Inhouse 2.5D & Upload)."""
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

from core.config import PROJECTS_DIR
from visual_engines.scene_visuals import _render_pixabay_clip, _render_stock_bay_clip
from tests.helpers import client, make_test_mp4, unique_slug


class TestModule4Visuals(unittest.TestCase):
    def test_pixabay_and_stock_bay_use_browser_headers_preventing_403(self):
        seen_headers = []
        pixabay_api_json = json.dumps({
            "hits": [{"videos": {"medium": {"url": "https://cdn.pixabay.com/video/mock_clip.mp4"}}}]
        }).encode("utf-8")
        pexels_api_json = json.dumps({
            "videos": [{"video_files": [{"width": 1280, "link": "https://videos.pexels.com/mock_clip.mp4"}]}]
        }).encode("utf-8")

        def fake_urlopen(req, timeout=20):
            hdrs = {k.lower(): v for k, v in req.header_items()}
            seen_headers.append((req.full_url, hdrs))
            if "pixabay.com/api/" in req.full_url:
                return io.BytesIO(pixabay_api_json)
            if "api.pexels.com/" in req.full_url:
                return io.BytesIO(pexels_api_json)
            # Simulates CDN 403 block whenever Python-urllib UA is sent
            if "mozilla" not in hdrs.get("user-agent", "").lower():
                raise RuntimeError("HTTP Error 403: Forbidden")
            return io.BytesIO(b"FAKE_MP4_BYTES")

        with tempfile.NamedTemporaryFile(suffix=".mp4") as tmp, \
             patch("visual_engines.scene_visuals.urllib.request.urlopen", side_effect=fake_urlopen):
            _render_pixabay_clip("Zero Copy Disk Access", tmp.name, "mock_pix_key", scene_idx=0)
            _render_stock_bay_clip("Distributed Cache Nodes", tmp.name, "mock_pexels_key", scene_idx=0)

        dl_reqs = [(u, h) for u, h in seen_headers if "mock_clip.mp4" in u]
        self.assertEqual(len(dl_reqs), 2)
        for url, hdrs in dl_reqs:
            self.assertIn("mozilla/5.0", hdrs.get("user-agent", "").lower(), f"Missing browser UA for {url}")
            self.assertTrue(hdrs.get("referer"), f"Missing Referer for {url}")

    def test_inhouse_animated_and_custom_upload_track_clips_engine(self):
        slug = unique_slug("m4_vis")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        h = {"X-User-Token": "test_m4_tok"}
        try:
            with open(os.path.join(pdir, "plan.json"), "w") as f:
                json.dump({
                    "slug": slug,
                    "topic": "Consistent Hashing",
                    "scenes": [{"id": 1, "clip": "1.mp4", "scene_title": "Sharding Ring", "key_points": ["Virtual Nodes"], "narration": "Hash keys route to virtual nodes cleanly."}],
                }, f)

            r = client.post("/api/module4/generate", headers=h, json={
                "slug": slug,
                "renderEngine": "inhouse_animated",
                "mode": "inhouse_animated",
                "aspectRatio": "16:9",
            })
            self.assertEqual(r.status_code, 200, r.text)
            body = r.json()
            self.assertEqual(body["clips_engine"], "inhouse_animated")
            self.assertTrue(os.path.exists(os.path.join(pdir, "clips", "1.mp4")))

            with open(os.path.join(pdir, "plan.json")) as f:
                pl = json.load(f)
            self.assertEqual(pl["clips_engine"], "inhouse_animated")

            # Uploading a custom clip must mark clips_engine as "uploaded"
            with tempfile.NamedTemporaryFile(suffix=".mp4") as tmp:
                make_test_mp4(tmp.name, width=1280, height=720, duration_s=1)
                with open(tmp.name, "rb") as fh:
                    up = client.post(
                        "/api/module4/upload",
                        headers=h,
                        data={"slug": slug},
                        files=[("files", ("1.mp4", fh, "video/mp4"))],
                    )
            self.assertEqual(up.status_code, 200, up.text)
            with open(os.path.join(pdir, "plan.json")) as f:
                pl2 = json.load(f)
            self.assertEqual(pl2["clips_engine"], "uploaded")
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_generate_single_scene_and_synced_preview_and_skip_existing(self):
        import subprocess
        import time

        slug = unique_slug("m4_single")
        pdir = os.path.join(PROJECTS_DIR, slug)
        adir = os.path.join(pdir, "audio")
        cdir = os.path.join(pdir, "clips")
        os.makedirs(adir, exist_ok=True)
        h = {"X-User-Token": "test_m4_single_tok"}
        try:
            with open(os.path.join(pdir, "plan.json"), "w") as f:
                json.dump({
                    "slug": slug,
                    "topic": "Kafka Partitions",
                    "scenes": [
                        {"id": 1, "clip": "1.mp4", "scene_title": "Producer Partitioning", "key_points": ["Key Hash"], "narration": "Messages route to partitions by key."},
                        {"id": 2, "clip": "2.mp4", "scene_title": "Consumer Groups", "key_points": ["Parallel"], "narration": "Consumers read partitions in parallel."},
                    ],
                }, f)

            # Create a 2s synthetic voiceover mp3 for scene 0 only
            subprocess.run([
                "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                "-t", "2.0", "-c:a", "libmp3lame", "-q:a", "4", os.path.join(adir, "seg_0.mp3"),
            ], check=True, capture_output=True)

            r1 = client.post("/api/module4/generate_scene", headers=h, json={
                "slug": slug,
                "scene_index": 0,
                "renderEngine": "inhouse_animated",
                "mode": "inhouse_animated",
                "aspectRatio": "16:9",
                "ensure_voiceover": False,
            })
            self.assertEqual(r1.status_code, 200, r1.text)
            b1 = r1.json()
            self.assertEqual(b1["generated_count"], 1)
            self.assertEqual(b1["total_scenes"], 2)
            self.assertFalse(b1["all_scenes_generated"])
            self.assertTrue(os.path.exists(os.path.join(cdir, "1.mp4")))
            self.assertFalse(os.path.exists(os.path.join(cdir, "2.mp4")))
            self.assertTrue(os.path.exists(os.path.join(cdir, "_preview_synced_1.mp4")))
            self.assertIn("_preview_synced_1.mp4", b1["clip"]["synced_preview_url"])
            self.assertGreater(b1["clip"]["audio_duration"], 1.5)

            # Project detail snapshot should surface synced_preview_url
            det = client.get(f"/api/projects/{slug}/detail", headers=h)
            self.assertEqual(det.status_code, 200, det.text)
            self.assertTrue(det.json()["clips"][0]["synced_preview_url"].endswith("_preview_synced_1.mp4"))

            mtime_1 = os.path.getmtime(os.path.join(cdir, "1.mp4"))
            time.sleep(0.05)

            # Generate remaining with skip_existing=True keeps 1.mp4 untouched and generates 2.mp4
            r_all = client.post("/api/module4/generate", headers=h, json={
                "slug": slug,
                "renderEngine": "inhouse_animated",
                "mode": "inhouse_animated",
                "aspectRatio": "16:9",
                "skip_existing": True,
            })
            self.assertEqual(r_all.status_code, 200, r_all.text)
            clips = r_all.json()["clips"]
            self.assertEqual(len(clips), 2)
            self.assertTrue(clips[0]["reused"])
            self.assertFalse(clips[1]["reused"])
            self.assertEqual(os.path.getmtime(os.path.join(cdir, "1.mp4")), mtime_1)
            self.assertTrue(os.path.exists(os.path.join(cdir, "2.mp4")))
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_remotion_generate_all_remaining_and_unified_storyboard(self):
        from tests.helpers import make_test_mp4

        slug = unique_slug("m4_remotion_regen")
        pdir = os.path.join(PROJECTS_DIR, slug)
        cdir = os.path.join(pdir, "clips")
        os.makedirs(cdir, exist_ok=True)
        h = {"X-User-Token": "test_m4_remotion_tok"}
        plan_data = {
            "slug": slug,
            "topic": "Remotion Regen Test",
            "renderEngine": "remotion",
            "clips_engine": "remotion_unified",
            "clips_aspect": "16:9",
            "scenes": [
                {"id": 1, "clip": "1.mp4", "scene_title": "SCENE ONE", "narration": "First scene text.", "clips_engine": "remotion_unified", "clips_aspect": "16:9"},
                {"id": 2, "clip": "2.mp4", "scene_title": "SCENE TWO", "narration": "Second scene text.", "clips_engine": "remotion_unified"},
            ],
        }
        try:
            with open(os.path.join(pdir, "plan.json"), "w") as f:
                json.dump(plan_data, f)
            # Pre-seed a valid rendered 1.mp4 tagged as remotion_unified
            make_test_mp4(os.path.join(cdir, "1.mp4"), duration_s=2)

            rendered_calls = []

            def fake_render(plan, idx, mode, ar, keys, slug_arg, cdir_arg, scene_durs, **kwargs):
                rendered_calls.append((idx, mode))
                make_test_mp4(os.path.join(cdir_arg, plan["scenes"][idx]["clip"]), duration_s=2)
                return mode

            with patch("visual_engines.scene_visuals._render_single_scene_clip", side_effect=fake_render):
                # 1. Generate Remaining (skip_existing=True): keeps 1.mp4 (even though tagged remotion_unified), renders 2.mp4
                r_rem = client.post("/api/module4/generate", headers=h, json={
                    "slug": slug,
                    "renderEngine": "remotion",
                    "mode": "remotion",
                    "aspectRatio": "16:9",
                    "skip_existing": True,
                })
                self.assertEqual(r_rem.status_code, 200, r_rem.text)
                b_rem = r_rem.json()
                self.assertEqual(b_rem["mode"], "remotion")
                self.assertEqual(rendered_calls, [(1, "remotion")])
                self.assertTrue(b_rem["clips"][0]["reused"])
                self.assertFalse(b_rem["clips"][1]["reused"])
                self.assertIn("1.mp4?v=", b_rem["clips"][0]["url"])
                self.assertIn("2.mp4?v=", b_rem["clips"][1]["url"])

                # 2. Re-Generate All (skip_existing=False): renders BOTH scenes
                rendered_calls.clear()
                r_all = client.post("/api/module4/generate", headers=h, json={
                    "slug": slug,
                    "renderEngine": "remotion",
                    "mode": "remotion",
                    "aspectRatio": "16:9",
                    "skip_existing": False,
                })
                self.assertEqual(r_all.status_code, 200, r_all.text)
                self.assertEqual(rendered_calls, [(0, "remotion"), (1, "remotion")])
                self.assertFalse(r_all.json()["clips"][0]["reused"])
                self.assertFalse(r_all.json()["clips"][1]["reused"])

                # 3. Explicit Autopilot mode="remotion_unified" still uses fast storyboard path
                rendered_calls.clear()
                r_uni = client.post("/api/module4/generate", headers=h, json={
                    "slug": slug,
                    "renderEngine": "remotion",
                    "mode": "remotion_unified",
                    "aspectRatio": "16:9",
                })
                self.assertEqual(r_uni.status_code, 200, r_uni.text)
                self.assertEqual(rendered_calls, [])
                self.assertEqual(r_uni.json()["mode"], "remotion_unified")
                self.assertEqual(r_uni.json()["clips"][0]["url"], "")
        finally:
            shutil.rmtree(pdir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

