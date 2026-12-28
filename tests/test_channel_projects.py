"""Tests for Series / Channel Projects (Create Project + My Projects default settings & ordered videos)."""
import os
import shutil
import unittest
from unittest.mock import patch

from core.config import PROJECTS_DIR
from tests.helpers import client


class TestChannelProjects(unittest.TestCase):
    def test_create_configure_order_and_autolink_channel_projects(self):
        tok = "cp_series_test_tok"
        h = {"X-User-Token": tok}
        created_ids = []
        script_slugs = []
        try:
            # 1. Create System Design Series
            r1 = client.post("/api/channel-projects", headers=h, json={
                "name": "System Design Series",
                "niche": "System Design",
                "description": "Backend & distributed architecture breakdowns",
            })
            self.assertEqual(r1.status_code, 200, r1.text)
            p1 = r1.json()["project"]
            created_ids.append(p1["id"])
            self.assertTrue(p1["is_active"])
            self.assertEqual(p1["defaults"]["engine"], "hyperframes")
            self.assertEqual(p1["defaults"]["template_id"], "obsidian_technical_blueprint")

            # 2. Update default settings (template, engine, FOV, hooks)
            r1_upd = client.patch(f"/api/channel-projects/{p1['id']}", headers=h, json={
                "defaults": {
                    "template_id": "yt_latest_kafka_masterclass",
                    "engine": "hyperframes",
                    "aspect_ratio": "16:9",
                    "camera_fov": "Static Wide Stage (16:9)",
                    "default_hook": "Zero-fluff architecture bottleneck hook",
                    "voice": "en-US-AndrewNeural",
                }
            })
            self.assertEqual(r1_upd.status_code, 200, r1_upd.text)
            self.assertEqual(r1_upd.json()["project"]["defaults"]["camera_fov"], "Static Wide Stage (16:9)")
            self.assertEqual(r1_upd.json()["project"]["defaults"]["default_hook"], "Zero-fluff architecture bottleneck hook")

            # 3. Create Kids Content series with different defaults
            r2 = client.post("/api/channel-projects", headers=h, json={
                "name": "Kids Content",
                "niche": "Kids Study & Math",
            })
            self.assertEqual(r2.status_code, 200, r2.text)
            p2 = r2.json()["project"]
            created_ids.append(p2["id"])
            self.assertEqual(p2["defaults"]["story_mode"], "kids_learning")
            self.assertEqual(p2["defaults"]["template_id"], "kids_learning_math_abc")

            # 4. Link 2 existing videos into System Design Series and reorder them
            client.post(f"/api/channel-projects/{p1['id']}/videos", headers=h, json={"action": "add", "slug": "ep_one_redis", "title": "Episode 1: Redis"})
            client.post(f"/api/channel-projects/{p1['id']}/videos", headers=h, json={"action": "add", "slug": "ep_two_kafka", "title": "Episode 2: Kafka"})
            r_mv = client.post(f"/api/channel-projects/{p1['id']}/videos", headers=h, json={"action": "move_up", "slug": "ep_two_kafka"})
            self.assertEqual(r_mv.status_code, 200, r_mv.text)
            slugs_ordered = [v["slug"] for v in r_mv.json()["project"]["video_items"]]
            self.assertEqual(slugs_ordered, ["ep_two_kafka", "ep_one_redis"])

            # 5. Synthesizing a script with channel_project_id auto-links it into that series
            with patch("scripts_and_prompts.script_generator.call_llm", return_value=None):
                rs = client.post("/api/module3/script", headers=h, json={
                    "context": "System Design",
                    "topic": "Episode 3 Consistent Hashing",
                    "target_minutes": 1,
                    "channel_project_id": p1["id"],
                })
            self.assertEqual(rs.status_code, 200, rs.text)
            ep3_slug = rs.json()["slug"]
            script_slugs.append(ep3_slug)

            listed = client.get("/api/channel-projects", headers=h).json()
            p1_latest = next(x for x in listed["projects"] if x["id"] == p1["id"])
            self.assertIn(ep3_slug, [v["slug"] for v in p1_latest["video_items"]])
            self.assertEqual(len(p1_latest["video_items"]), 3)
            ep3_item = next(v for v in p1_latest["video_items"] if v["slug"] == ep3_slug)
            settings = ep3_item.get("settings") or {}
            for s_key in ("aspect_ratio", "engine", "template_id", "camera_fov", "story_mode", "voice", "voice_style"):
                self.assertTrue(settings.get(s_key), f"missing {s_key} in {settings}")

            my_data = client.get("/api/my-data", headers=h).json()
            p1_mydata = next(x for x in my_data["my_projects"] if x["id"] == p1["id"])
            ep3_mydata = next(v for v in p1_mydata["video_items"] if v["slug"] == ep3_slug)
            self.assertEqual((ep3_mydata.get("settings") or {}).get("engine"), settings["engine"])
        finally:
            for s in script_slugs:
                client.post("/api/projects/discard", headers=h, json={"slug": s})
                shutil.rmtree(os.path.join(PROJECTS_DIR, s), ignore_errors=True)
            for pid in created_ids:
                client.delete(f"/api/channel-projects/{pid}", headers=h)

    def test_ui_exposes_create_project_and_my_projects_view(self):
        html = client.get("/").text
        for marker in (
            "btnCreateProjectHeader",
            "btnActiveSeriesProject",
            "createProjectModal",
            "view-projects",
            "projDefaultTemplate",
            "projDefaultEngine",
            "projDefaultFov",
            "projDefaultHook",
            "projOrderedVideosList",
            "submitCreateProject",
            "saveSelectedChannelProjectDefaults",
            "createNextVideoInProject",
        ):
            self.assertIn(marker, html)
        cnv_block = html.split("async function createNextVideoInProject()", 1)[1].split("document.getElementById(\"userTokenInput\")", 1)[0]
        self.assertIn("startFreshStudioVideo(", cnv_block)
        fresh_block = html.split("function startFreshStudioVideo(", 1)[1].split("document.getElementById(\"userTokenInput\")", 1)[0]
        self.assertIn('_studioNavOrigin = "create"', fresh_block)
        self.assertIn('showView("1")', fresh_block)
        self.assertIn('ctxInput', fresh_block)


if __name__ == "__main__":
    unittest.main()
