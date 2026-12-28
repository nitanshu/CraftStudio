"""Tests for the collapsible My Data personal workspace vault endpoint and UI."""
import unittest

from tests.helpers import client


class TestMyDataVault(unittest.TestCase):
    def test_my_data_api_sections_and_counts(self):
        r = client.get("/api/my-data", headers={"X-User-Token": "default"})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        for key in ("user", "counts", "searches", "selected_gaps", "my_projects", "used_projects", "live_videos", "generated_videos", "analyzer_runs", "pipeline_jobs", "activities"):
            self.assertIn(key, data)
        self.assertIsInstance(data["searches"], list)
        self.assertIsInstance(data["my_projects"], list)
        self.assertIsInstance(data["used_projects"], list)
        self.assertIsInstance(data["live_videos"], list)
        self.assertIn("live_videos", data["counts"])
        self.assertIsInstance(data["generated_videos"], list)
        self.assertIsInstance(data["activities"], list)
        # Ensure real generated videos from output/projects are surfaced cleanly
        self.assertTrue(any("kafka_101_full" in v["filename"] for v in data["generated_videos"]))

    def test_ui_has_collapsible_my_data_sections(self):
        html = client.get("/").text
        for marker in (
            "view-mydata",
            "mydata-sec",
            "mydataSearchesWrap",
            "mydataProjectsWrap",
            "mydataLiveWrap",
            "myDataCountLive",
            "mydataVideosWrap",
            "mydataAnalyzerWrap",
            "mydataJobsWrap",
            "mydataActivitiesWrap",
            "dashTemplatesGrid",
            "dashChannelPulseCard",
            "globalSearchInput",
            "btnNotifications",
            "btnUserMenu",
            "bentoPromptInput",
            "bentoAnalyzerUrl",
            "bentoQaDropzone",
            "btnCollapseSidebar",
            "btnDesktopSidebarToggle",
            "studioInteractiveSpine",
            "btnPauseActiveJob",
            "btnAbortActiveJob",
            "btnNewAutoVideo",
            "btnAutoRunRest",
            "toggleAllMyData",
            "loadMyData",
            "discardVideoProject",
            "myDataMetricsChart",
            "renderMyDataMetricsChart",
            "_renderVideoSettingsPills",
            "function _renderVideoSettingsPills(",
            "function _fmtLibraryDate(",
            "globalTaskProgressBar",
        ):
            self.assertIn(marker, html)
        self.assertNotIn("btnRefreshMyData", html)
        self.assertNotIn("loadChannelProjects(this)", html)
        self.assertNotIn("00:00s elapsed", html)
        self.assertNotIn("Idea Queue", html)
        self.assertIn(">Auto Pipeline<", html)
        self.assertIn("Professional Editor", html)
        self.assertIn('value="manual"', html)

    def test_discard_project_deletes_video_frames_templates_and_db_records(self):
        import json
        import os
        import shutil
        from core.config import BASE_DIR, PROJECTS_DIR, SIMPLE_VIDEOS_DIR, STATIC_DIR
        from core.db import create_automation_job, log_activity, update_automation_job, upsert_project_state

        tok = "discard_test_tok"
        h = {"X-User-Token": tok}
        slug = "tmp_discard_pony_test"
        pdir = os.path.join(PROJECTS_DIR, slug)
        sdir = os.path.join(SIMPLE_VIDEOS_DIR, slug)
        odir = os.path.join(BASE_DIR, "output", slug)
        tid = None
        try:
            os.makedirs(os.path.join(pdir, "clips"), exist_ok=True)
            os.makedirs(os.path.join(pdir, "qa_frames"), exist_ok=True)
            os.makedirs(sdir, exist_ok=True)
            os.makedirs(odir, exist_ok=True)
            with open(os.path.join(pdir, "plan.json"), "w") as f:
                json.dump({"slug": slug, "topic": "Tmp Discard Pony Test", "scenes": []}, f)
            with open(os.path.join(pdir, "qa_frames", "frame_01.jpg"), "wb") as f:
                f.write(b"fakeframe")
            with open(os.path.join(pdir, f"{slug}_reels_9x16.mp4"), "wb") as f:
                f.write(b"fakemp4")
            with open(os.path.join(sdir, f"{slug}.mp4"), "wb") as f:
                f.write(b"fakesimplemp4")
            with open(os.path.join(odir, "out.mp4"), "wb") as f:
                f.write(b"fakeoutmp4")

            upsert_project_state(tok, slug=slug, title="Tmp Discard Pony Test", status="working_on", video_url=f"/projects/{slug}/{slug}_reels_9x16.mp4")
            log_activity(tok, "module3_script", "generate_script", topic_or_context="Tmp Discard Pony Test", slug=slug, payload={"slug": slug})
            job = create_automation_job(tok, topic="Tmp Discard Pony Test", steps=[])
            update_automation_job(job["id"], slug=slug, status="completed")

            r_tpl = client.post("/api/templates/save", headers=h, json={"name": "Tmp Pony Template", "slug": slug, "engine": "comfyui_wan22"})
            self.assertEqual(r_tpl.status_code, 200, r_tpl.text)
            tid = r_tpl.json()["template"]["id"]

            r_del = client.post("/api/projects/discard", headers=h, json={"slug": slug, "video_url": f"/projects/{slug}/{slug}_reels_9x16.mp4"})
            self.assertEqual(r_del.status_code, 200, r_del.text)
            res = r_del.json()
            self.assertTrue(res["ok"])
            self.assertFalse(os.path.exists(pdir))
            self.assertFalse(os.path.exists(sdir))
            self.assertFalse(os.path.exists(odir))
            self.assertIn(tid, res["deleted_templates"])

            tpls = client.get("/api/templates", headers=h).json()["templates"]
            self.assertFalse(any(t["id"] == tid for t in tpls))

            md = client.get("/api/my-data", headers=h).json()
            self.assertFalse(any(p["slug"] == slug for p in md["used_projects"]))
            self.assertFalse(any(v["project"] == slug for v in md["generated_videos"]))
            self.assertFalse(any(j["id"] == job["id"] for j in md["pipeline_jobs"]))
            self.assertFalse(any(a["slug"] == slug for a in md["activities"]))
        finally:
            shutil.rmtree(pdir, ignore_errors=True)
            shutil.rmtree(sdir, ignore_errors=True)
            shutil.rmtree(odir, ignore_errors=True)
            if tid:
                client.delete(f"/api/templates/{tid}", headers=h)
                demo_p = os.path.join(STATIC_DIR, "templates", f"{tid}_demo.mp4")
                if os.path.exists(demo_p):
                    os.remove(demo_p)


    def test_channel_projects_include_video_timestamps(self):
        r = client.get("/api/channel-projects", headers={"X-User-Token": "default"})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        for proj in data.get("projects") or []:
            for v in proj.get("video_items") or []:
                self.assertIn("updated_at", v)


if __name__ == "__main__":
    unittest.main()
