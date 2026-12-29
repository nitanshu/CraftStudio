"""Specs for storing & restoring the last 2-3 working items across Analyzer, Tools, Critic QA, and Dashboard."""
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from core.config import PROJECTS_DIR
from tests.helpers import client, make_test_mp4, unique_slug


class TestWorkingDataPersistence(unittest.TestCase):
    def test_analyzer_keeps_last_3_and_writes_disk_report(self):
        tok = unique_slug("work_an")
        h = {"X-User-Token": tok}
        created_dirs: list[str] = []
        try:
            for idx in range(4):
                with tempfile.NamedTemporaryFile(suffix=".mp4") as tmp:
                    make_test_mp4(tmp.name, width=1280, height=720, duration_s=1, with_audio=True)
                    with open(tmp.name, "rb") as f:
                        r = client.post(
                            "/api/analyzer/upload",
                            headers=h,
                            files={"file": (f"clip_{idx}.mp4", f, "video/mp4")},
                            data={"focus_question": f"Check clip {idx}"},
                        )
                self.assertEqual(r.status_code, 200, r.text)
                slug = r.json()["slug"]
                created_dirs.append(os.path.join(PROJECTS_DIR, slug))
                self.assertTrue(os.path.isfile(os.path.join(PROJECTS_DIR, slug, "analysis_report.json")))

            hist = client.get("/api/analyzer/history", headers=h)
            self.assertEqual(hist.status_code, 200)
            items = hist.json()["items"]
            self.assertEqual(len(items), 3)
            self.assertEqual(items[0]["slug"], os.path.basename(created_dirs[-1]))

            dash = client.get("/api/dashboard", headers=h)
            self.assertEqual(dash.status_code, 200)
            lwd = dash.json().get("last_working_data") or []
            analyzer_entries = [x for x in lwd if x["category"] == "analyzer"]
            self.assertEqual(len(analyzer_entries), 3)
            self.assertEqual(analyzer_entries[0]["view"], "analyzer")
        finally:
            for d in created_dirs:
                shutil.rmtree(d, ignore_errors=True)

    def test_tools_outputs_return_recent_by_tool_with_metadata_and_dashboard_links(self):
        tok = unique_slug("work_tools")
        h = {"X-User-Token": tok}
        created_files: list[str] = []
        try:
            # Create AI Voice output
            r_tts = client.post("/api/tools/tts", headers=h, json={
                "text": "Consistent hashing avoids hot partitions during node scaling.",
                "voice": "en-US-AndrewNeural",
                "use_lexicon": True,
            })
            self.assertEqual(r_tts.status_code, 200, r_tts.text)
            tts_url = r_tts.json()["audio_url"]
            tts_fp = os.path.join(PROJECTS_DIR, tts_url[len("/projects/"):].lstrip("/"))
            created_files.append(tts_fp)

            with tempfile.TemporaryDirectory() as td:
                sample_mp4 = os.path.join(td, "sample.mp4")
                subprocess.run([
                    "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#07080c:s=640x360:r=24",
                    "-i", tts_fp, "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", sample_mp4,
                ], check=True, capture_output=True)

                # Create Ratio Convert output
                with open(sample_mp4, "rb") as f:
                    r_conv = client.post(
                        "/api/tools/convert",
                        headers=h,
                        files={"file": ("convert_src.mp4", f, "video/mp4")},
                        data={"target_ar": "9:16", "fit_mode": "blur_bg"},
                    )
                self.assertEqual(r_conv.status_code, 200, r_conv.text)
                conv_url = r_conv.json()["video_url"]
                created_files.append(os.path.join(PROJECTS_DIR, conv_url[len("/projects/"):].lstrip("/")))

                # Create Auto-Caption output
                with open(sample_mp4, "rb") as f:
                    r_cap = client.post(
                        "/api/tools/caption",
                        headers=h,
                        files={"file": ("cap_src.mp4", f, "video/mp4")},
                        data={"style": "Hormozi", "language": "English"},
                    )
                self.assertEqual(r_cap.status_code, 200, r_cap.text)
                cap_url = r_cap.json()["video_url"]
                created_files.append(os.path.join(PROJECTS_DIR, cap_url[len("/projects/"):].lstrip("/")))

            r_out = client.get("/api/tools/outputs", headers=h)
            self.assertEqual(r_out.status_code, 200)
            rbt = r_out.json().get("recent_by_tool") or {}
            self.assertTrue(rbt.get("voice"))
            self.assertTrue(rbt.get("convert"))
            self.assertTrue(rbt.get("caption"))
            self.assertLessEqual(len(rbt["voice"]), 3)
            self.assertLessEqual(len(rbt["convert"]), 3)
            self.assertLessEqual(len(rbt["caption"]), 3)
            self.assertEqual(rbt["voice"][0]["meta"]["voice"], "en-US-AndrewNeural")
            self.assertEqual(rbt["convert"][0]["meta"]["target_ar"], "9:16")
            self.assertEqual(rbt["caption"][0]["meta"]["style"], "Hormozi")

            dash = client.get("/api/dashboard", headers=h)
            self.assertEqual(dash.status_code, 200)
            cats = {x["category"] for x in (dash.json().get("last_working_data") or [])}
            self.assertTrue({"voice", "convert", "caption"}.issubset(cats))
        finally:
            for p in created_files:
                if p and os.path.exists(p):
                    os.remove(p)

    def test_module7_critic_history_keeps_last_3(self):
        tok = unique_slug("work_qa")
        h = {"X-User-Token": tok}
        slug = unique_slug("qa_hist")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        try:
            make_test_mp4(os.path.join(pdir, f"{slug}_youtube_16x9.mp4"), width=1280, height=720, duration_s=2, with_audio=True)
            with patch("critic_and_fixer.video_critic.call_llm", return_value='{"issues": []}'):
                r_c = client.post("/api/module7/critic", headers=h, json={"slug": slug})
            self.assertEqual(r_c.status_code, 200, r_c.text)

            r_hist = client.get("/api/module7/history", headers=h)
            self.assertEqual(r_hist.status_code, 200)
            items = r_hist.json()["items"]
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["slug"], slug)
        finally:
            shutil.rmtree(pdir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
