"""Tests for the Video Templates library (24s demos, analyzer/published presets, custom save/delete & UI)."""
import os
import unittest

from core.config import STATIC_DIR
from tests.helpers import client


class TestVideoTemplates(unittest.TestCase):
    def test_builtin_templates_have_real_20s_plus_demos_and_specs(self):
        r = client.get("/api/templates", headers={"X-User-Token": "tpl_builtin_check_tok"})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        tpls = data["templates"]
        self.assertGreaterEqual(len(tpls), 6)

        ids = {t["id"] for t in tpls}
        self.assertIn("obsidian_technical_blueprint", ids)
        self.assertIn("yt_latest_kafka_masterclass", ids)
        self.assertIn("analyzer_redis_100s", ids)
        self.assertIn("yt_redis_cluster_isometric_25d", ids)
        self.assertIn(data.get("default_template_id"), ids)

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

    def test_discard_preset_template_and_restore(self):
        import json
        from templates_library.templates import DISCARDED_SLUGS_FILE

        prev_discarded = open(DISCARDED_SLUGS_FILE).read() if os.path.exists(DISCARDED_SLUGS_FILE) else None
        try:
            r_del = client.delete("/api/templates/isometric_3d_failover_pro")
            self.assertEqual(r_del.status_code, 200, r_del.text)
            ids_after = {t["id"] for t in client.get("/api/templates").json()["templates"]}
            self.assertNotIn("isometric_3d_failover_pro", ids_after)
        finally:
            if prev_discarded is not None:
                with open(DISCARDED_SLUGS_FILE, "w") as f:
                    f.write(prev_discarded)
            elif os.path.exists(DISCARDED_SLUGS_FILE):
                os.remove(DISCARDED_SLUGS_FILE)

    def test_ui_exposes_templates_section_and_save_hooks(self):
        html = client.get("/").text
        self.assertIn('<div id="root"></div>', html)
        self.assertIn("/static/dist/assets/", html)
        from core.config import BASE_DIR
        src_path = os.path.join(BASE_DIR, "frontend", "src", "pages", "TemplatesPage.tsx")
        with open(src_path, encoding="utf-8") as f:
            src = f.read()
        for marker in (
            "view-templates",
            "templatesGrid",
            "templateDetailPanel",
            "applyTemplate",
            "setDefaultTemplate",
            "loadTemplates",
            "YouTube Live",
            "Use in Studio Pro",
            "Set Default",
            "templateCategoryTabs",
        ):
            self.assertIn(marker, src)
        self.assertNotIn("Templates Showcase", src)
        self.assertNotIn('"Saved Custom"', src)

    def test_template_technology_and_topic_detection(self):
        r = client.get("/api/templates", headers={"X-User-Token": "tpl_builtin_check_tok"})
        self.assertEqual(r.status_code, 200, r.text)
        by_id = {t["id"]: t for t in r.json()["templates"]}
        bp = by_id["obsidian_technical_blueprint"]
        self.assertEqual(bp["detected_engine"], "hyperframes")
        self.assertEqual(bp["technology_label"], "HyperFrames 2D")
        self.assertEqual(bp["source_slug"], "what_is_redis")
        self.assertTrue(bp["default_topic"])

        iv = by_id["instant_video_sketch_studio"]
        self.assertEqual(iv["detected_engine"], "explainroo")
        self.assertEqual(iv["technology_label"], "Instant Video")
        self.assertTrue(iv["default_topic"])

    def test_goto_default_template_generates_8_slide_database_blueprint(self):
        import shutil
        from unittest.mock import patch
        from core.config import PROJECTS_DIR
        from engines.scene_schema import plan_to_engine_scene, validate_scene_payload

        with patch("scripts_and_prompts.script_generator.call_llm", return_value=None), patch("templates_library.templates.get_default_template_id", return_value="obsidian_technical_blueprint"):
            r = client.post("/api/module3/script", headers={"X-User-Token": "tpl_db_tok"}, json={
                "context": "Databases",
                "topic": "What is Database",
                "target_minutes": 2,
            })
        self.assertEqual(r.status_code, 200, r.text)
        plan = r.json()
        try:
            self.assertEqual(plan["template_id"], "obsidian_technical_blueprint")
            self.assertEqual(len(plan["scenes"]), 8)
            self.assertEqual(plan["scenes"][0]["scene_title"], "WHAT IS DATABASE?")
            self.assertIn("SELECT", plan["scenes"][1].get("callout", ""))
            self.assertEqual(plan["scenes"][-1]["scene_title"], "DISTRIBUTED CRAFT")

            spec = plan_to_engine_scene(plan, aspect_ratio="16:9", fps=30)
            self.assertEqual(validate_scene_payload(spec, strict=True), [])
        finally:
            shutil.rmtree(os.path.join(PROJECTS_DIR, plan["slug"]), ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
