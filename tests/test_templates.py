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

    def test_goto_default_template_scales_obsidian_glassdeck_with_video_length(self):
        import json
        import re
        import shutil
        from unittest.mock import patch
        from core.config import PROJECTS_DIR
        from engines.scene_schema import plan_to_engine_scene, validate_scene_payload

        def fake_obsidian_llm(prompt: str, *args, **kwargs):
            m = re.search(r"EXACTLY\s+(\d+)\s+scenes", prompt)
            n = int(m.group(1)) if m else 12
            is_db = "What is Database" in prompt
            scenes = []
            for idx in range(1, n + 1):
                if idx == 1:
                    sc = {
                        "id": 1, "scene_title": "WHAT IS DATABASE?" if is_db else "DATABASE SHARDING OVERVIEW",
                        "archetype": "comparison_split",
                        "nodes": [{"id": "a", "label": "Flat Files"}, {"id": "b", "label": "Indexed Store"}],
                        "narration": "Flat files require linear scans while indexed stores jump straight to records.",
                    }
                elif idx == 2:
                    sc = {
                        "id": 2, "scene_title": "CORE ARCHITECTURE", "archetype": "stacked_anatomy",
                        "key_points": ["Tables", "B-Tree Indexes", "Query Planner", "Write-Ahead Log"],
                        "callout": "SELECT id, name FROM users WHERE id = 42;",
                        "narration": "A query planner selects indexed pages and writes changes safely via the WAL.",
                    }
                elif idx == n:
                    sc = {
                        "id": n, "scene_title": "DISTRIBUTED CRAFT", "archetype": "outro_summary",
                        "key_points": ["Distributed Craft"],
                        "narration": "Subscribe to Distributed Craft for more backend deep dives.",
                    }
                else:
                    sc = {
                        "id": idx, "scene_title": f"DATABASE LAYER {idx}", "archetype": "concept_pill_flow",
                        "nodes": [{"id": f"n{idx}a", "label": f"Step {idx}"}, {"id": f"n{idx}b", "label": f"Verify {idx}"}],
                        "narration": f"Chapter {idx} covers durable database internals and concurrency control.",
                    }
                scenes.append(sc)
            return json.dumps({"header_title": "DATABASES", "scenes": scenes})

        with patch("scripts_and_prompts.script_generator.call_llm", side_effect=fake_obsidian_llm), patch("templates_library.templates.get_default_template_id", return_value="obsidian_technical_blueprint"):
            r = client.post("/api/module3/script", headers={"X-User-Token": "tpl_db_tok"}, json={
                "context": "Databases",
                "topic": "What is Database",
                "target_minutes": 2,
            })
        self.assertEqual(r.status_code, 200, r.text)
        plan = r.json()
        try:
            self.assertEqual(plan["template_id"], "obsidian_technical_blueprint")
            self.assertEqual(len(plan["scenes"]), 12)
            self.assertEqual(plan["scenes"][0]["scene_title"], "WHAT IS DATABASE?")
            self.assertIn("SELECT", plan["scenes"][1].get("callout", ""))
            self.assertEqual(plan["scenes"][-1]["scene_title"], "DISTRIBUTED CRAFT")

            spec = plan_to_engine_scene(plan, aspect_ratio="16:9", fps=30)
            issues = validate_scene_payload(spec, strict=True, min_tail_sec=None)
            self.assertEqual(issues, [], f"Blueprint failed strict schema validation: {issues}")
        finally:
            shutil.rmtree(os.path.join(PROJECTS_DIR, plan["slug"]), ignore_errors=True)

        # 5-minute Obsidian Glassdeck video scales automatically to 30 unique slides
        with patch("scripts_and_prompts.script_generator.call_llm", side_effect=fake_obsidian_llm), patch("templates_library.templates.get_default_template_id", return_value="obsidian_technical_blueprint"):
            r5 = client.post("/api/module3/script", headers={"X-User-Token": "tpl_db_tok"}, json={
                "context": "Databases",
                "topic": "Database Sharding Internals",
                "target_minutes": 5,
            })
        self.assertEqual(r5.status_code, 200, r5.text)
        p5 = r5.json()
        try:
            self.assertEqual(p5["template_id"], "obsidian_technical_blueprint")
            self.assertEqual(len(p5["scenes"]), 30)
            titles = [s["scene_title"] for s in p5["scenes"]]
            self.assertEqual(len(titles), len(set(titles)), f"Expected 30 unique scene titles, got duplicates: {titles}")
            self.assertEqual(titles[-1], "DISTRIBUTED CRAFT")
            spec5 = plan_to_engine_scene(p5, aspect_ratio="16:9", fps=30)
            self.assertEqual(validate_scene_payload(spec5, strict=True, min_tail_sec=None), [])
        finally:
            shutil.rmtree(os.path.join(PROJECTS_DIR, p5["slug"]), ignore_errors=True)

    def test_multi_engine_templates_and_technical_attributes(self):
        r = client.get("/api/templates", headers={"X-User-Token": "tpl_multi_eng_tok"})
        self.assertEqual(r.status_code, 200, r.text)
        tpls = r.json()["templates"]
        by_eng: dict[str, int] = {}
        for t in tpls:
            eng = t.get("detected_engine") or t.get("engine")
            by_eng[eng] = by_eng.get(eng, 0) + 1
            self.assertTrue(t.get("created_by_label", "").startswith("Created by "), t)
            attrs = t.get("technical_attributes") or {}
            for k in ("engine", "engine_label", "fps", "resolution", "voice", "dimension", "camera_angle", "diagrams", "background"):
                self.assertIn(k, attrs, f"{t['id']} missing technical attribute {k}")

        self.assertGreaterEqual(by_eng.get("explainroo", 0), 3)
        self.assertGreaterEqual(by_eng.get("revideo", 0), 3)
        self.assertGreaterEqual(by_eng.get("hyperframes", 0), 3)
        self.assertGreaterEqual(by_eng.get("fal_ai", 0), 2)

    def test_smart_advisor_recommendations_and_api(self):
        # 1. Multi-person dialogue / fight -> AI character acting + $0 sketch fallback
        r1 = client.post(
            "/api/templates/recommend",
            headers={"X-User-Token": "tpl_adv_tok"},
            json={"prompt": "three people talking to each other about politics and then one got beaten"},
        )
        self.assertEqual(r1.status_code, 200, r1.text)
        d1 = r1.json()
        self.assertTrue(d1["needs_ai_characters"])
        engines1 = [x["engine"] for x in d1["recommendations"]]
        self.assertIn("fal_ai", engines1)

        # 2. Tech architecture prompt -> HyperFrames Obsidian + 2.5D Isometric + Explainroo Blueprint
        r2 = client.post(
            "/api/templates/recommend",
            headers={"X-User-Token": "tpl_adv_tok"},
            json={"prompt": "How Redis architecture and sharding work"},
        )
        self.assertEqual(r2.status_code, 200, r2.text)
        d2 = r2.json()
        self.assertFalse(d2["needs_ai_characters"])
        engines2 = [x["engine"] for x in d2["recommendations"]]
        self.assertIn("hyperframes", engines2)
        self.assertIn("inhouse_animated", engines2)
        self.assertIn("explainroo", engines2)

        # 3. Kids math prompt -> Kids Study + Explainroo Paper Math
        r3 = client.post(
            "/api/templates/recommend",
            headers={"X-User-Token": "tpl_adv_tok"},
            json={"prompt": "How 1+2=3 addition for kids"},
        )
        self.assertEqual(r3.status_code, 200, r3.text)
        d3 = r3.json()
        tpl_ids3 = [x["template_id"] for x in d3["recommendations"]]
        self.assertIn("kids_learning_math_abc", tpl_ids3)
        self.assertIn("explainroo_paper_math", tpl_ids3)

        # 4. Documentary / geopolitics prompt -> Paper Ink Sketch + HyperFrames + Explainroo
        for query in ("Problem of State of Hormones", "Strait of Hormuz geopolitical crisis"):
            r4 = client.post(
                "/api/templates/recommend",
                headers={"X-User-Token": "tpl_adv_tok"},
                json={"prompt": query},
            )
            self.assertEqual(r4.status_code, 200, r4.text)
            d4 = r4.json()
            recs4 = d4["recommendations"]
            self.assertTrue(recs4, d4)
            tpl_ids4 = [x["template_id"] for x in recs4]
            self.assertIn("paper_drawn_sketch", tpl_ids4)
            self.assertNotIn("explainer3d", [x.get("engine") for x in recs4])

    def test_youtube_oauth_matching_and_convert_source_endpoint(self):
        from templates_library.templates import _match_youtube_video_specs
        from core.config import PROJECTS_DIR

        yt_short = _match_youtube_video_specs({
            "id": "sh123456789",
            "title": "Quick Redis Tip #shorts",
            "aspect_ratio": "9:16",
            "duration_seconds": 42,
            "published_at": "2026-12-28",
            "views": 15,
            "thumbnail": "https://i.ytimg.com/vi/sh123456789/hqdefault.jpg",
        })
        self.assertEqual(yt_short["aspect_ratio"], "9:16")
        self.assertEqual(yt_short["thumbnail_url"], "https://i.ytimg.com/vi/sh123456789/hqdefault.jpg")
        self.assertEqual(yt_short["duration_seconds"], 42)

        # Verify POST /api/tools/convert-source converts a local template demo cleanly to 9:16
        r_conv = client.post(
            "/api/tools/convert-source",
            headers={"X-User-Token": "tpl_conv_tok"},
            json={
                "source_url": "/static/templates/vertical_9x16_demo.mp4",
                "title": "Test Convert",
                "target_ar": "16:9",
                "fit_mode": "blur_bg",
            },
        )
        self.assertEqual(r_conv.status_code, 200, r_conv.text)
        body = r_conv.json()
        self.assertEqual(body["target_ar"], "16:9")
        out_rel = body["video_url"][len("/projects/"):]
        out_file = os.path.join(PROJECTS_DIR, out_rel)
        try:
            self.assertTrue(os.path.exists(out_file), out_file)
        finally:
            if os.path.exists(out_file):
                os.remove(out_file)

    def test_flexible_slide_count_and_template_posters(self):
        import shutil
        from unittest.mock import patch
        from core.config import PROJECTS_DIR, STATIC_DIR

        r_tpl = client.get("/api/templates", headers={"X-User-Token": "tpl_posters_tok"})
        self.assertEqual(r_tpl.status_code, 200)
        for t in r_tpl.json()["templates"]:
            thumb = t.get("thumbnail_url") or ""
            self.assertTrue(thumb, f"{t['id']} missing preview thumbnail_url")
            if thumb.startswith("/static/"):
                self.assertTrue(os.path.exists(os.path.join(STATIC_DIR, thumb[len("/static/"):])), thumb)

        import json
        mock_10 = json.dumps({
            "header_title": "LOAD BALANCING",
            "scenes": [
                {"id": i, "scene_title": f"LB CHAPTER {i}", "narration": f"Load balancer stage {i} routes client connections cleanly."}
                for i in range(1, 11)
            ],
        })
        with patch("scripts_and_prompts.script_generator.call_llm", return_value=mock_10):
            r10 = client.post(
                "/api/module3/script",
                headers={"X-User-Token": "tpl_slides_tok"},
                json={"context": "System Design", "topic": "Load Balancing", "target_minutes": 2, "target_slides": 10},
            )
        self.assertEqual(r10.status_code, 200, r10.text)
        p10 = r10.json()
        try:
            self.assertEqual(len(p10["scenes"]), 10)
        finally:
            shutil.rmtree(os.path.join(PROJECTS_DIR, p10["slug"]), ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
