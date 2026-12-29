"""Tests for doorlessai/explainer-video Three.js + 133-style integration in CraftStudio."""
import os
import shutil
import tempfile
import unittest

from engines import normalize_render_engine
from engines.explainer3d import (
    compose_explainer3d_html,
    generate_explainer3d_scene_clip,
    is_explainer3d_ready,
    run_explainer3d_readcheck,
)
from tests.helpers import client


class TestExplainer3DIntegration(unittest.TestCase):
    def test_runtime_ready_and_133_styles_api(self):
        self.assertTrue(is_explainer3d_ready())
        self.assertEqual(normalize_render_engine("explainer3d"), "explainer3d")

        r = client.get("/api/explainer3d/styles?limit=200")
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertTrue(data["ready"])
        self.assertEqual(data["total"], 133)
        self.assertEqual(len(data["styles"]), 133)
        self.assertEqual(len(data["stations"]), 8)

        r_q = client.get("/api/explainer3d/styles?q=kurzgesagt&station=06-science-3d")
        self.assertEqual(r_q.status_code, 200)
        ids = [s["id"] for s in r_q.json()["styles"]]
        self.assertIn("kurzgesagt-cosmos", ids)

        opts = client.get("/api/simple-video/options").json()
        self.assertIn("explainer3d", opts["engines"])
        self.assertTrue(opts["explainer3d_ready"])
        self.assertEqual(opts["explainer3d_styles_count"], 133)

        card_resp = client.get("/explainer3d-cards/system-arch-iso.webp")
        self.assertEqual(card_resp.status_code, 200)

        r_rec = client.post("/api/explainer3d/recommend", json={"topic": "Atomic Habits book summary"})
        self.assertEqual(r_rec.status_code, 200, r_rec.text)
        rec_styles = r_rec.json()["styles"]
        self.assertGreaterEqual(len(rec_styles), 3)
        self.assertEqual(rec_styles[0]["id"], "mindset-minimal-ink")

        r_geo = client.post("/api/explainer3d/recommend", json={"topic": "Problem of State of Hormones"})
        self.assertEqual(r_geo.status_code, 200, r_geo.text)
        geo_styles = r_geo.json()["styles"]
        self.assertGreaterEqual(len(geo_styles), 3)
        self.assertEqual(geo_styles[0]["id"], "spotlight-map-flyover")
        self.assertEqual(geo_styles[0]["title"], "Dark Topographic Spotlight Map")
        geo_ids = [s["id"] for s in geo_styles]
        self.assertIn("vox-halftone", geo_ids)
        self.assertNotIn("system-arch-iso", geo_ids)

    def test_compose_dual_aspect_readcheck_and_real_3d_clip_render(self):
        tmp = tempfile.mkdtemp(prefix="e3d_clip_test_")
        try:
            html_path = os.path.join(tmp, "index.html")
            authored = compose_explainer3d_html(
                out_html_path=html_path,
                topic="Problem of State of Hormones",
                angle="Strait of Hormuz chokepoint crisis",
                style_id="spotlight-map-flyover",
                target_seconds=28,
            )
            self.assertEqual(authored["archetype"], "topographic_map")
            self.assertEqual(authored["entities"]["center_label"], "STRAIT OF HORMUZ")
            self.assertNotIn("3D Architecture Flow", open(html_path, encoding="utf-8").read())

            qa = run_explainer3d_readcheck(html_path, aspect="both")
            self.assertTrue(qa.get("passed"), qa)

            # Render a genuine 4s Three.js WebGL MP4 clip via Playwright + FFmpeg
            out_mp4 = os.path.join(tmp, "scene_01.mp4")
            res = generate_explainer3d_scene_clip(
                scene={
                    "scene_title": "Strait of Hormuz",
                    "narration": "Twenty percent of global oil transits a twenty-one mile strait.",
                    "key_points": ["Iran North Bank", "21 Miles Wide"],
                },
                topic="Problem of Strait of Hormuz",
                out_mp4=out_mp4,
                dur_s=4.0,
                aspect_ratio="16:9",
                style_id="spotlight-map-flyover",
            )
            self.assertEqual(res["engine"], "explainer3d")
            self.assertTrue(os.path.exists(out_mp4))
            self.assertGreater(os.path.getsize(out_mp4), 10_000)

            # Also verify /api/simple-video/history?engine=explainer3d surfaces 3D renders
            h_resp = client.get("/api/simple-video/history?engine=explainer3d&limit=8")
            self.assertEqual(h_resp.status_code, 200, h_resp.text)
            for it in h_resp.json().get("items", []):
                self.assertEqual(it.get("engine"), "explainer3d")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
