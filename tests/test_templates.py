"""Tests for the Video Templates library (24s demos, analyzer/published presets, custom save/delete & UI)."""
import os
import unittest

from core.config import STATIC_DIR
from tests.helpers import client


class TestVideoTemplates(unittest.TestCase):
    def test_builtin_templates_have_real_20s_plus_demos_and_specs(self):
        r = client.get("/api/templates")
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        tpls = data["templates"]
        self.assertGreaterEqual(len(tpls), 6)

        ids = {t["id"] for t in tpls}
        self.assertIn("yt_latest_kafka_masterclass", ids)
        self.assertIn("analyzer_redis_100s", ids)
        self.assertIn("yt_redis_cluster_isometric_25d", ids)

        for t in tpls:
            if not t.get("is_builtin"):
                continue
            for field in ("engine", "voice", "aspect_ratio", "dimension", "camera_angle", "diagrams", "background", "demo_url"):
                self.assertTrue(t.get(field), f"{t['id']} missing {field}")
            self.assertGreaterEqual(float(t.get("demo_duration") or 0), 20.0, f"{t['id']} demo < 20s")
            rel = t["demo_url"][len("/static/"):]
            self.assertTrue(os.path.exists(os.path.join(STATIC_DIR, rel)), f"missing demo file {t['demo_url']}")

    def test_save_and_delete_custom_template(self):
        h = {"X-User-Token": "tpl_test_tok"}
        r_save = client.post(
            "/api/templates/save",
            headers=h,
            json={
                "name": "Test Distributed Style",
                "engine": "hyperframes",
                "voice": "en-US-AndrewNeural",
                "aspect_ratio": "16:9",
                "dimension": "2D Flat Vector",
                "camera_angle": "Wide Stage",
                "diagrams": "Flow boxes",
                "background": "#07080c",
            },
        )
        self.assertEqual(r_save.status_code, 200, r_save.text)
        tid = r_save.json()["template"]["id"]
        try:
            r_list = client.get("/api/templates", headers=h)
            self.assertTrue(any(t["id"] == tid for t in r_list.json()["templates"]))
        finally:
            r_del = client.delete(f"/api/templates/{tid}", headers=h)
            self.assertEqual(r_del.status_code, 200)

    def test_ui_exposes_templates_section_and_save_hooks(self):
        html = client.get("/").text
        for marker in ("view-templates", "templatesGrid", "applyTemplate", "saveAnalyzerAsTemplate", "saveActiveProjectAsTemplate", "loadTemplates"):
            self.assertIn(marker, html)


if __name__ == "__main__":
    unittest.main()
