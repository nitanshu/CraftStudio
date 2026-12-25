"""Unit & API tests for Module 4 (Visual Generators, Pixabay Header Fix, Inhouse 2.5D & Upload)."""
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

from core.config import PROJECTS_DIR
from modules.module4_visuals import _render_pixabay_clip, _render_stock_bay_clip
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
             patch("modules.module4_visuals.urllib.request.urlopen", side_effect=fake_urlopen):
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


if __name__ == "__main__":
    unittest.main()

