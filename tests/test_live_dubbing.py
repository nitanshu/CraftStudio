"""Unit & API tests for Live Video Dubbing (Beta) — Studio Pro-only optional workflow."""
import json
import os
import shutil
import subprocess
import unittest

from core.config import PROJECTS_DIR, ffprobe_duration
from tests.helpers import client, make_test_mp3, make_test_mp4, unique_slug


class TestLiveDubbingBeta(unittest.TestCase):
    def test_dubbing_state_upload_punch_in_hold_frame_mux_and_delete(self):
        slug = unique_slug("dub_beta")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        h = {"X-User-Token": "test_dub_tok"}
        scenes = [
            {"id": 1, "clip": "1.mp4", "scene_title": "INTRO", "narration": "First scene narration line."},
            {"id": 2, "clip": "2.mp4", "scene_title": "DETAIL", "narration": "Second scene narration line."},
        ]
        try:
            with open(os.path.join(pdir, "plan.json"), "w", encoding="utf-8") as f:
                json.dump({"slug": slug, "topic": "Dubbing Test", "renderEngine": "remotion", "aspectRatio": "16:9", "scenes": scenes}, f)
            # Pre-seed a 5-second base video
            make_test_mp4(os.path.join(pdir, f"{slug}_youtube_16x9.mp4"), duration_s=5)

            # 1. State detects existing rendered video and builds scene timeline
            r_st = client.get(f"/api/dubbing/{slug}/state", headers=h)
            self.assertEqual(r_st.status_code, 200, r_st.text)
            st = r_st.json()
            self.assertTrue(st["video_url"])
            self.assertAlmostEqual(st["video_duration"], 5.0, delta=0.5)
            self.assertEqual(len(st["timeline"]), 2)
            self.assertEqual(st["takes"], [])

            # 2. Upload Take 1: video 0.0 -> 4.0 with a 1.5s hold at 2.0s (5.5s spoken audio)
            t1_mp3 = os.path.join(pdir, "_tmp_t1.mp3")
            make_test_mp3(t1_mp3, duration_s=5.5)
            with open(t1_mp3, "rb") as f1:
                r_t1 = client.post(
                    f"/api/dubbing/{slug}/take",
                    headers=h,
                    files={"file": ("take1.mp3", f1, "audio/mpeg")},
                    data={
                        "start_sec": "0.0",
                        "end_sec": "4.0",
                        "holds_json": json.dumps([{"at_sec": 2.0, "duration_sec": 1.5}]),
                    },
                )
            self.assertEqual(r_t1.status_code, 200, r_t1.text)
            take1_id = r_t1.json()["take"]["id"]
            self.assertEqual(len(r_t1.json()["takes"]), 1)

            # 3. Upload Take 2 (punch-in overwrite from 3.0 -> 5.0, 2.0s audio)
            t2_mp3 = os.path.join(pdir, "_tmp_t2.mp3")
            make_test_mp3(t2_mp3, duration_s=2.0)
            with open(t2_mp3, "rb") as f2:
                r_t2 = client.post(
                    f"/api/dubbing/{slug}/take",
                    headers=h,
                    files={"file": ("take2.mp3", f2, "audio/mpeg")},
                    data={"start_sec": "3.0", "end_sec": "5.0", "holds_json": "[]"},
                )
            self.assertEqual(r_t2.status_code, 200, r_t2.text)
            self.assertEqual(len(r_t2.json()["takes"]), 2)

            # 4. Mux combined dubbed video with freeze-frame hold + polish
            r_mux = client.post(
                f"/api/dubbing/{slug}/mux",
                headers=h,
                json={"polish_audio": True, "use_bgm": False},
            )
            self.assertEqual(r_mux.status_code, 200, r_mux.text)
            mux_body = r_mux.json()
            self.assertTrue(mux_body["ok"])
            self.assertEqual(mux_body["holds_applied"], 1)
            self.assertEqual(mux_body["takes_used"], 2)

            out_mp4 = os.path.join(pdir, f"{slug}_dubbed_16x9.mp4")
            self.assertTrue(os.path.exists(out_mp4))
            self.assertGreater(os.path.getsize(out_mp4), 4096)

            # Duration should extend by the 1.5s hold (5.0 + 1.5 = ~6.5s)
            out_dur = ffprobe_duration(out_mp4)
            self.assertAlmostEqual(out_dur, 6.5, delta=0.6)

            # Verify valid AAC audio stream is present
            probe = subprocess.check_output(
                [
                    "ffprobe", "-v", "error", "-select_streams", "a:0",
                    "-show_entries", "stream=codec_name",
                    "-of", "default=noprint_wrappers=1:nokey=1",
                    out_mp4,
                ],
                text=True,
            ).strip()
            self.assertEqual(probe, "aac")

            # 5. Delete single take
            r_del1 = client.delete(f"/api/dubbing/{slug}/take/{take1_id}", headers=h)
            self.assertEqual(r_del1.status_code, 200, r_del1.text)
            self.assertEqual(len(r_del1.json()["takes"]), 1)

            # 6. Clear all takes
            r_del_all = client.delete(f"/api/dubbing/{slug}/take/all", headers=h)
            self.assertEqual(r_del_all.status_code, 200, r_del_all.text)
            self.assertEqual(len(r_del_all.json()["takes"]), 0)
        finally:
            shutil.rmtree(pdir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
