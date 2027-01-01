"""Unit & API tests for Module 5 (Voiceover Sync & Pronunciation Lexicon)."""
import json
import os
import shutil
import subprocess
import unittest
from unittest.mock import patch

from core.config import PROJECTS_DIR
from voiceover.tts_sync import apply_pronunciation_lexicon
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

            with patch("voiceover.tts_sync.subprocess.run", side_effect=fake_subproc_run):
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

    def test_record_scene_voiceover_en_hi_master_preserve_and_delete(self):
        slug = unique_slug("m5_rec")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        h = {"X-User-Token": "test_m5_rec_tok"}
        scenes = [
            {"id": 1, "clip": "1.mp4", "scene_title": "INTRO", "narration": "Welcome to Distributed Craft."},
            {"id": 2, "clip": "2.mp4", "scene_title": "HINDI BEAT", "narration": "आज हम Redis Cluster को सरल भाषा में समझेंगे।"},
        ]
        try:
            with open(os.path.join(pdir, "plan.json"), "w", encoding="utf-8") as f:
                json.dump({"slug": slug, "topic": "Redis Voice Test", "language": "en", "scenes": scenes}, f)

            # Generate a tiny valid WAV upload via ffmpeg
            wav_path = os.path.join(pdir, "sample.wav")
            subprocess.run(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=320:duration=1.2", wav_path],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            with open(wav_path, "rb") as wf:
                wav_bytes = wf.read()

            # 1. Record Scene 1 (English)
            r1 = client.post(
                f"/api/module5/voiceover/record/{slug}/0",
                headers=h,
                files={"file": ("scene_1.wav", wav_bytes, "audio/wav")},
                data={"language": "en"},
            )
            self.assertEqual(r1.status_code, 200, r1.text)
            b1 = r1.json()
            self.assertTrue(b1["ok"])
            self.assertEqual(b1["recorded_count"], 1)
            self.assertFalse(b1["all_recorded"])
            self.assertEqual(b1["segment"]["source"], "recorded")
            self.assertEqual(b1["segment"]["language"], "en")
            self.assertTrue(os.path.exists(os.path.join(pdir, "audio", "seg_0.mp3")))

            # 2. Master without Scene 2 -> HTTP 400 naming missing scene 2
            r_miss = client.post(
                "/api/module5/voiceover/master",
                headers=h,
                json={"slug": slug, "fill_missing_with_tts": False},
            )
            self.assertEqual(r_miss.status_code, 400)
            self.assertIn("2", r_miss.json()["detail"])

            # 3. Record Scene 2 (Hindi + edited narration) -> auto-masters master_voiceover.wav & timing.json
            r2 = client.post(
                f"/api/module5/voiceover/record/{slug}/1",
                headers=h,
                files={"file": ("scene_2.wav", wav_bytes, "audio/wav")},
                data={"language": "hi", "narration": "आज हम आसान भाषा में Redis समझेंगे।"},
            )
            self.assertEqual(r2.status_code, 200, r2.text)
            b2 = r2.json()
            self.assertTrue(b2["all_recorded"])
            self.assertEqual(b2["recorded_count"], 2)
            self.assertEqual(b2["segment"]["language"], "hi")
            self.assertTrue(b2["master_audio_url"].startswith(f"/projects/{slug}/audio/master_voiceover.wav"))
            self.assertTrue(os.path.exists(os.path.join(pdir, "audio", "master_voiceover.wav")))
            self.assertTrue(os.path.exists(os.path.join(pdir, "audio", "timing.json")))

            with open(os.path.join(pdir, "plan.json"), encoding="utf-8") as f:
                saved = json.load(f)
            self.assertEqual(saved["scenes"][1]["narration"], "आज हम आसान भाषा में Redis समझेंगे।")
            self.assertEqual(saved["voice_source"], "recorded")

            # 4. Delete Scene 2 recording
            r_del = client.delete(f"/api/module5/voiceover/record/{slug}/1", headers=h)
            self.assertEqual(r_del.status_code, 200, r_del.text)
            self.assertEqual(r_del.json()["recorded_count"], 1)
            self.assertFalse(os.path.exists(os.path.join(pdir, "audio", "seg_1.mp3")))

            # 5. Batch Edge-TTS with preserve_recorded=True keeps Scene 1 untouched and only synthesizes Scene 2
            tts_calls = []
            real_run = subprocess.run

            def fake_tts(cmd, check=True, **kwargs):
                if "--write-media" in cmd:
                    tts_calls.append(cmd[cmd.index("--write-media") + 1])
                    target = cmd[cmd.index("--write-media") + 1]
                    return real_run(
                        ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=520:duration=1.0", "-c:a", "libmp3lame", target],
                        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                return real_run(cmd, check=check, **kwargs)

            with patch("voiceover.tts_sync.subprocess.run", side_effect=fake_tts):
                r_tts = client.post(
                    "/api/module5/voiceover",
                    headers=h,
                    json={"slug": slug, "voice": "hi-IN-MadhurNeural", "scenes": saved["scenes"], "preserve_recorded": True},
                )
            self.assertEqual(r_tts.status_code, 200, r_tts.text)
            self.assertEqual(len(tts_calls), 1, f"Expected only missing Scene 2 to be synthesized, got {tts_calls}")
            self.assertIn("seg_1.mp3", tts_calls[0])
            self.assertTrue(os.path.exists(os.path.join(pdir, "audio", "seg_1.mp3")))
            segs = r_tts.json()["segments"]
            self.assertEqual(segs[0]["source"], "recorded")
            self.assertEqual(segs[1]["source"], "tts")

            # 6. Delete Scene 2 and verify /master with fill_missing_with_tts=True succeeds cleanly
            client.delete(f"/api/module5/voiceover/record/{slug}/1", headers=h)
            with patch("voiceover.tts_sync.subprocess.run", side_effect=fake_tts):
                r_fill = client.post(
                    "/api/module5/voiceover/master",
                    headers=h,
                    json={"slug": slug, "fill_missing_with_tts": True, "voice": "hi-IN-MadhurNeural"},
                )
            self.assertEqual(r_fill.status_code, 200, r_fill.text)
            self.assertEqual(r_fill.json()["filled_with_tts"], [1])
            self.assertTrue(os.path.exists(os.path.join(pdir, "audio", "master_voiceover.wav")))
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_edge_tts_cmd_uses_python_module_runner(self):
        from core.config import EDGE_TTS_CMD, YT_DLP_CMD

        self.assertGreaterEqual(len(EDGE_TTS_CMD), 3)
        self.assertEqual(EDGE_TTS_CMD[-2:], ["-m", "edge_tts"])
        self.assertGreaterEqual(len(YT_DLP_CMD), 3)
        self.assertEqual(YT_DLP_CMD[-2:], ["-m", "yt_dlp"])

    def test_translate_teleprompter_llm_cache_gtx_fallback_and_dub_state(self):
        slug = unique_slug("m5_tr")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        h = {"X-User-Token": "test_m5_tr_tok"}
        scenes = [
            {"id": 1, "clip": "1.mp4", "scene_title": "INTRO", "narration": "AI is changing software engineering."},
            {"id": 2, "clip": "2.mp4", "scene_title": "SCALE", "narration": "Focus on system design and APIs."},
        ]
        try:
            with open(os.path.join(pdir, "plan.json"), "w", encoding="utf-8") as f:
                json.dump({"slug": slug, "topic": "AI Roles", "language": "en", "scenes": scenes}, f)

            # 1. Primary LLM translation -> cached without mutating original English narration
            mock_resp = json.dumps({"lines": ["एआई सॉफ्टवेयर इंजीनियरिंग को बदल रहा है।", "सिस्टम डिज़ाइन और APIs पर ध्यान दें।"]})
            with patch("core.llm.call_llm", return_value=mock_resp) as m_llm:
                r1 = client.post(
                    "/api/module5/translate-teleprompter",
                    headers=h,
                    json={"slug": slug, "target_language": "hi"},
                )
            self.assertEqual(r1.status_code, 200, r1.text)
            b1 = r1.json()
            self.assertEqual(b1["provider"], "llm")
            self.assertFalse(b1["cached"])
            self.assertEqual(len(b1["lines"]), 2)
            self.assertIn("एआई", b1["lines"][0])
            m_llm.assert_called_once()

            # Original script inside plan.json must stay untouched
            with open(os.path.join(pdir, "plan.json"), encoding="utf-8") as f:
                saved = json.load(f)
            self.assertEqual(saved["scenes"][0]["narration"], "AI is changing software engineering.")

            # 2. Second call serves directly from cache
            with patch("core.llm.call_llm") as m_llm2:
                r2 = client.post(
                    "/api/module5/translate-teleprompter",
                    headers=h,
                    json={"slug": slug, "target_language": "hi"},
                )
            self.assertEqual(r2.status_code, 200, r2.text)
            self.assertTrue(r2.json()["cached"])
            self.assertEqual(r2.json()["lines"], b1["lines"])
            m_llm2.assert_not_called()

            # 3. Live Dubbing state exposes cached teleprompter_translations
            r_dub = client.get(f"/api/dubbing/{slug}/state", headers=h)
            self.assertEqual(r_dub.status_code, 200, r_dub.text)
            self.assertEqual(r_dub.json()["teleprompter_translations"]["hi"], b1["lines"])

            # 4. Fallback to Google Translate helper when call_llm returns None
            with patch("core.llm.call_llm", return_value=None), patch(
                "voiceover.tts_sync._gtx_translate",
                side_effect=["एआई सॉफ्टवेयर बदल रहा है।", "सिस्टम डिज़ाइन सीखें।"],
            ) as m_gtx:
                r3 = client.post(
                    "/api/module5/translate-teleprompter",
                    headers=h,
                    json={"slug": slug, "target_language": "hi", "force": True},
                )
            self.assertEqual(r3.status_code, 200, r3.text)
            self.assertEqual(r3.json()["provider"], "google_translate")
            self.assertEqual(m_gtx.call_count, 2)
            self.assertIn("सिस्टम डिज़ाइन", r3.json()["lines"][1])
        finally:
            shutil.rmtree(pdir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

