"""Unit & API tests for Podcast-First / Record-First Studio Pro mode."""
import json
import os
import shutil
import unittest
from unittest.mock import patch

from core.config import PROJECTS_DIR
from tests.helpers import client, make_test_mp3, unique_slug


class _FakeWhisperModel:
    def __init__(self, segments, language="hi"):
        self._segments = segments
        self._language = language

    def transcribe(self, wav_path, **kwargs):
        return {"language": self._language, "segments": self._segments}


class TestPodcastFirst(unittest.TestCase):
    def test_podcast_hindi_audio_with_english_slides_and_master_timing(self):
        slug = unique_slug("pod_en_slides")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        h = {"X-User-Token": "test_pod_tok"}
        src_mp3 = os.path.join(pdir, "_fake_podcast.mp3")
        make_test_mp3(src_mp3, duration_s=10)

        fake_whisper = _FakeWhisperModel(
            segments=[
                {"start": 0.0, "end": 4.5, "text": "आज हम Redis कैशिंग के बारे में बात करेंगे।"},
                {"start": 4.5, "end": 9.8, "text": "डिस्क से डेटा पढ़ने की बजाय RAM बहुत तेज़ है।"},
            ],
            language="hi",
        )
        fake_llm_json = json.dumps({
            "scenes": [
                {
                    "segment_indices": [0],
                    "scene_title": "REDIS CACHING INTRO",
                    "archetype": "title_hero",
                    "key_points": ["In-Memory Speed", "Lower DB Load"],
                    "nodes": [],
                    "visual_prompt": "Dark glass hero diagram introducing Redis caching.",
                },
                {
                    "segment_indices": [1],
                    "scene_title": "RAM VS DISK",
                    "archetype": "comparison_split",
                    "key_points": ["Disk Seek Slow", "RAM Sub-ms Hit"],
                    "nodes": [
                        {"label": "Disk DB", "sublabel": "Slow Read"},
                        {"label": "Redis RAM", "sublabel": "Fast Hit"},
                    ],
                    "visual_prompt": "Side-by-side comparison of disk read latency vs Redis RAM.",
                },
            ]
        })

        try:
            with patch("tools.auto_captioner._get_whisper", return_value=fake_whisper), patch(
                "core.llm.call_llm", return_value=fake_llm_json
            ):
                with open(src_mp3, "rb") as af:
                    r = client.post(
                        "/api/podcast/transcribe-and-plan",
                        headers=h,
                        files={"file": ("podcast.mp3", af, "audio/mpeg")},
                        data={
                            "topic": "Redis Caching Podcast",
                            "slug": slug,
                            "spoken_language": "hi",
                            "visual_language": "en",
                            "whisper_model": "base",
                            "trim_silences": "true",
                            "render_engine": "remotion",
                            "aspect_ratio": "16:9",
                        },
                    )
            self.assertEqual(r.status_code, 200, r.text)
            body = r.json()
            self.assertTrue(body["ok"])
            self.assertEqual(body["slug"], slug)
            self.assertEqual(body["visual_language"], "en")
            self.assertEqual(body["spoken_language"], "hi")
            self.assertEqual(body["grouping_provider"], "llm")
            self.assertEqual(len(body["plan"]["scenes"]), 2)
            self.assertEqual(body["plan"]["voice_source"], "recorded")
            self.assertEqual(body["plan"]["scenes"][0]["scene_title"], "REDIS CACHING INTRO")
            self.assertEqual(body["plan"]["scenes"][1]["scene_title"], "RAM VS DISK")
            self.assertIn("Redis", body["plan"]["scenes"][0]["narration"])
            # Audio slices + master WAV + timing.json exist on disk
            self.assertTrue(os.path.exists(os.path.join(pdir, "audio", "seg_0.mp3")))
            self.assertTrue(os.path.exists(os.path.join(pdir, "audio", "seg_1.mp3")))
            self.assertTrue(os.path.exists(os.path.join(pdir, "audio", "master_voiceover.wav")))
            self.assertTrue(os.path.exists(os.path.join(pdir, "audio", "timing.json")))
            self.assertEqual(body["segments"][0]["source"], "recorded")
            self.assertEqual(body["segments"][1]["source"], "recorded")
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_podcast_match_language_fallback_preserves_devanagari(self):
        slug = unique_slug("pod_hi_fallback")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        h = {"X-User-Token": "test_pod_tok2"}
        src_mp3 = os.path.join(pdir, "_fake_podcast.mp3")
        make_test_mp3(src_mp3, duration_s=8)

        fake_whisper = _FakeWhisperModel(
            segments=[
                {"start": 0.0, "end": 4.0, "text": "सिस्टम डिज़ाइन में कैशिंग बहुत ज़रूरी है।"},
                {"start": 4.0, "end": 7.9, "text": "तेज़ रिस्पॉन्स के लिए रेडिस इस्तेमाल करें।"},
            ],
            language="hi",
        )
        try:
            with patch("tools.auto_captioner._get_whisper", return_value=fake_whisper), patch(
                "core.llm.call_llm", return_value=None
            ):
                with open(src_mp3, "rb") as af:
                    r = client.post(
                        "/api/podcast/transcribe-and-plan",
                        headers=h,
                        files={"file": ("podcast_hi.mp3", af, "audio/mpeg")},
                        data={
                            "topic": "सिस्टम डिज़ाइन पॉडकास्ट",
                            "slug": slug,
                            "spoken_language": "hi",
                            "visual_language": "match",
                            "whisper_model": "small",
                            "trim_silences": "false",
                            "render_engine": "hyperframes",
                            "aspect_ratio": "16:9",
                        },
                    )
            self.assertEqual(r.status_code, 200, r.text)
            body = r.json()
            self.assertEqual(body["grouping_provider"], "fallback")
            self.assertEqual(body["visual_language"], "match")
            self.assertEqual(body["whisper_model"], "small")
            self.assertGreaterEqual(len(body["plan"]["scenes"]), 1)
            self.assertIn("कैशिंग", body["plan"]["scenes"][0]["narration"])
            self.assertTrue(os.path.exists(os.path.join(pdir, "audio", "master_voiceover.wav")))
        finally:
            shutil.rmtree(pdir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
