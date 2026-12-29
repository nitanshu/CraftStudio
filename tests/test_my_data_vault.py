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
        # When YouTube OAuth is connected, live_videos strictly matches the channel's YouTube videos
        soc = client.get("/api/social/status", headers={"X-User-Token": "default"}).json()
        yt = soc.get("youtube") or {}
        if yt.get("connected") and yt.get("recent_videos"):
            self.assertEqual(len(data["live_videos"]), len(yt["recent_videos"]))
            self.assertTrue(all(lv.get("youtube_url") for lv in data["live_videos"]))
        # Ensure real generated videos from output/projects are surfaced cleanly
        self.assertTrue(any("kafka_101_full" in v["filename"] for v in data["generated_videos"]))

    def test_ui_has_collapsible_my_data_sections(self):
        import os
        from core.config import BASE_DIR

        src_root = os.path.join(BASE_DIR, "frontend", "src")
        joined = ""
        for root, _, files in os.walk(src_root):
            for fn in files:
                if fn.endswith((".ts", ".tsx")):
                    with open(os.path.join(root, fn), encoding="utf-8") as f:
                        joined += f.read() + "\n"
        for marker in (
            "view-mydata",
            "mydata-sec",
            "myDataTimeFilterBar",
            "Today",
            "Last 24 Hours",
            "Last 48 Hours",
            "Last Week",
            "mydataSearchesWrap",
            "mydataProjectsWrap",
            "mydataAnalyzerWrap",
            "mydataJobsWrap",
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
            "discardVideoProject",
            "myDataMetricsChart",
            "VideoSettingsPills",
            "fmtLibraryDate",
            "globalTaskProgressBar",
            "btnThemeLight",
            "btnThemeDark",
            "Studio Pro",
            "Auto Pipeline",
        ):
            self.assertIn(marker, joined)
        for removed in (
            "mydataLiveWrap",
            "mydataVideosWrap",
            "mydataActivitiesWrap",
            "Professional Editor",
            "Idea Queue",
        ):
            self.assertNotIn(removed, joined)

    def test_discard_project_deletes_video_frames_templates_and_db_records(self):
        import json
        import os
        import shutil
        from core.config import AUTOMATED_DIR, OUTPUT_DIR, PROJECTS_DIR, SIMPLE_VIDEOS_DIR, STATIC_DIR
        from core.db import create_automation_job, log_activity, update_automation_job, upsert_project_state

        tok = "discard_test_tok"
        h = {"X-User-Token": tok}
        slug = "tmp_discard_pony_test"
        pdir = os.path.join(PROJECTS_DIR, slug)
        sdir = os.path.join(SIMPLE_VIDEOS_DIR, slug)
        adir = os.path.join(AUTOMATED_DIR, slug)
        odir = os.path.join(OUTPUT_DIR, slug)
        tid = None
        try:
            os.makedirs(os.path.join(pdir, "clips"), exist_ok=True)
            os.makedirs(os.path.join(pdir, "qa_frames"), exist_ok=True)
            os.makedirs(sdir, exist_ok=True)
            os.makedirs(adir, exist_ok=True)
            os.makedirs(odir, exist_ok=True)
            with open(os.path.join(pdir, "plan.json"), "w") as f:
                json.dump({"slug": slug, "topic": "Tmp Discard Pony Test", "scenes": []}, f)
            with open(os.path.join(pdir, "qa_frames", "frame_01.jpg"), "wb") as f:
                f.write(b"fakeframe")
            with open(os.path.join(pdir, f"{slug}_reels_9x16.mp4"), "wb") as f:
                f.write(b"fakemp4")
            with open(os.path.join(sdir, f"{slug}.mp4"), "wb") as f:
                f.write(b"fakesimplemp4")
            with open(os.path.join(adir, f"{slug}_auto.mp4"), "wb") as f:
                f.write(b"fakeautomp4")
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
            self.assertFalse(os.path.exists(adir))
            self.assertFalse(os.path.exists(odir))
            self.assertIn(tid, res["deleted_templates"])

            r_prune = client.post("/api/storage/prune", headers=h)
            self.assertEqual(r_prune.status_code, 200, r_prune.text)
            self.assertTrue(r_prune.json().get("ok"))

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
            shutil.rmtree(adir, ignore_errors=True)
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

    def test_react_typescript_frontend_builds_and_serves(self):
        import os
        import shutil
        import subprocess
        from core.config import BASE_DIR, STATIC_DIR

        npm_bin = shutil.which("npm")
        if not npm_bin:
            self.skipTest("npm not installed")
        fe_dir = os.path.join(BASE_DIR, "frontend")
        proc = subprocess.run([npm_bin, "run", "typecheck"], cwd=fe_dir, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(os.path.exists(os.path.join(STATIC_DIR, "dist", "index.html")))
        res = client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn('<div id="root"></div>', res.text)
        self.assertIn("/static/dist/assets/", res.text)


if __name__ == "__main__":
    unittest.main()
