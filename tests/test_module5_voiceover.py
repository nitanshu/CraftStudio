"""Unit & API tests for Module 5 (Voiceover Sync & Pronunciation Lexicon)."""
import json
import os
import shutil
import subprocess
import unittest
from unittest.mock import patch

from core.config import PROJECTS_DIR
from modules.module5_voiceover import apply_pronunciation_lexicon
from tests.helpers import client, unique_slug


class TestModule5Voiceover(unittest.TestCase):
    def test_pronunciation_lexicon_transforms_tts_text_cleanly(self):
        rules = "kubectl = kube control\ngRPC = G R P C\nSQLite = sequel lite\n"
        raw = "Run kubectl over gRPC backed by SQLite storage."
        spoken = apply_pronunciation_lexicon(raw, lexicon_text=rules)
        self.assertIn("kube control", spoken)
        self.assertIn("G R P C", spoken)
        self.assertIn("sequel lite", spoken)

        r_get = client.get("/api/module5/lexicon")
        self.assertEqual(r_get.status_code, 200)
        self.assertIn("lexicon_text", r_get.json())

    def test_voiceover_generation_with_mocked_edge_tts_writes_segments(self):
        slug = unique_slug("m5_vo")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        h = {"X-User-Token": "test_m5_tok"}
        scenes = [
            {"id": 1, "clip": "1.mp4", "scene_title": "gRPC Intro", "narration": "Clients call gRPC endpoints on kubectl clusters."}
        ]
        try:
            with open(os.path.join(pdir, "plan.json"), "w") as f:
                json.dump({"slug": slug, "topic": "gRPC Mesh", "scenes": scenes}, f)

            captured_cmds = []
            real_run = subprocess.run

            def fake_subproc_run(cmd, check=True, **kwargs):
                captured_cmds.append(cmd)
                if "--write-media" in cmd:
                    out_mp3 = cmd[cmd.index("--write-media") + 1]
                    os.makedirs(os.path.dirname(os.path.abspath(out_mp3)), exist_ok=True)
                    return real_run(
                        ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:a", "libmp3lame", out_mp3],
                        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                return real_run(cmd, check=check, **kwargs)

            with patch("modules.module5_voiceover.subprocess.run", side_effect=fake_subproc_run):
                r = client.post("/api/module5/voiceover", headers=h, json={
                    "slug": slug,
                    "voice": "en-US-AndrewNeural",
                    "scenes": scenes,
                })

            self.assertEqual(r.status_code, 200, r.text)
            segs = r.json()["segments"]
            self.assertEqual(len(segs), 1)
            self.assertTrue(segs[0]["fits_window"])
            self.assertGreater(segs[0]["audio_duration"], 1.0)
            spoken_arg = captured_cmds[0][captured_cmds[0].index("--text") + 1]
            self.assertIn("G R P C", spoken_arg)
            self.assertIn("kube control", spoken_arg)
            # Written narration inside plan.json stays unmutated for visual captions
            with open(os.path.join(pdir, "plan.json")) as f:
                saved_plan = json.load(f)
            self.assertIn("gRPC", saved_plan["scenes"][0]["narration"])
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_synthesize_edge_tts_retries_after_zero_byte_output(self):
        from core.config import synthesize_edge_tts

        slug = unique_slug("m5_retry")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        out_mp3 = os.path.join(pdir, "seg_1.mp3")
        real_run = subprocess.run
        attempts = {"count": 0}

        def flaky_tts(cmd, check=True, **kwargs):
            if "--write-media" in cmd:
                attempts["count"] += 1
                target = cmd[cmd.index("--write-media") + 1]
                os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
                if attempts["count"] == 1:
                    with open(target, "wb") as f:
                        f.write(b"")  # simulate 0-byte transient Edge-TTS failure
                    return subprocess.CompletedProcess(cmd, 0, "", "")
                return real_run(
                    ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1.5", "-c:a", "libmp3lame", target],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            return real_run(cmd, check=check, **kwargs)

        try:
            with patch("core.config.subprocess.run", side_effect=flaky_tts):
                dur = synthesize_edge_tts("Hello Redis retry test.", out_mp3, retries=3, reuse_valid=False)
            self.assertEqual(attempts["count"], 2)
            self.assertGreater(dur, 1.0)
            self.assertGreater(os.path.getsize(out_mp3), 128)
        finally:
            shutil.rmtree(pdir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

