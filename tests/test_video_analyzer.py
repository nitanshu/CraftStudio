"""Specs for Video Analyzer upload telemetry, transcript cleanup, flat-style detection, and blueprints."""
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

from core.config import PROJECTS_DIR
from tests.helpers import client, make_test_mp4


class TestVideoAnalyzer(unittest.TestCase):
    def test_video_analyzer_upload_and_history(self):
        h = {"X-User-Token": "qa_analyzer_tok"}
        with tempfile.NamedTemporaryFile(suffix=".mp4") as tmp:
            make_test_mp4(tmp.name, width=1280, height=720, duration_s=2, with_audio=True)
            with open(tmp.name, "rb") as f:
                res = client.post(
                    "/api/analyzer/upload",
                    headers=h,
                    files={"file": ("sample_3d_ref.mp4", f, "video/mp4")},
                    data={"focus_question": "What vector animation tools does this use?"},
                )
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["telemetry"]["width"], 1280)
        self.assertEqual(body["telemetry"]["height"], 720)
        self.assertGreaterEqual(len(body["keyframes"]), 1)
        self.assertGreaterEqual(len(body["analysis"]["visual_components"]), 1)

        hist = client.get("/api/analyzer/history", headers=h)
        self.assertEqual(hist.status_code, 200)
        self.assertLessEqual(len(hist.json()["items"]), 3)
        self.assertEqual(hist.json()["items"][0]["slug"], body["slug"])

        rec = body["analysis"]["recreate_in_craftstudio"]
        self.assertTrue(rec["can_recreate"])
        self.assertIn("recommended_engine", rec)
        self.assertEqual(rec["recommended_aspect_ratio"], "16:9")
        self.assertGreaterEqual(len(rec["scenes"]), 3)
        self.assertTrue(rec["can_reuse_source_audio"])

        r_init = client.post("/api/analyzer/initiate", headers=h, json={
            "analysis_slug": body["slug"],
            "topic": "Recreated Reference Architecture",
            "angle": rec["suggested_angle"],
            "engine": "hyperframes",
            "aspect_ratio": "16:9",
            "audio_mode": "extract_original_audio",
            "transcript_mode": "same_transcript",
            "scenes": rec["scenes"][:3],
            "action": "load_studio",
        })
        self.assertEqual(r_init.status_code, 200, r_init.text)
        idata = r_init.json()
        self.assertEqual(idata["mode"], "studio_snapshot")
        new_slug = idata["slug"]
        try:
            self.assertEqual(idata["snapshot"]["scene_count"], 3)
            self.assertTrue(idata["snapshot"]["has_voiceover"])
            self.assertEqual(idata["snapshot"]["voiceover_count"], 3)
        finally:
            shutil.rmtree(os.path.join(PROJECTS_DIR, new_slug), ignore_errors=True)
            shutil.rmtree(os.path.join(PROJECTS_DIR, body["slug"]), ignore_errors=True)

        with patch("engines.explainroo.author.call_llm", return_value=None):
            r_er = client.post("/api/analyzer/initiate", headers=h, json={
                "analysis_slug": "",
                "topic": "Recreated Simple Diagram",
                "engine": "explainroo",
                "aspect_ratio": "16:9",
                "script_text": "Producers send events into partitioned topics.",
                "action": "load_studio",
            })
        self.assertEqual(r_er.status_code, 200, r_er.text)
        self.assertEqual(r_er.json()["mode"], "explainroo_load")
        self.assertIn("[#", r_er.json()["script_md"])

    def test_analyzer_cleanup_flat_style_and_tight_chunking(self):
        from PIL import Image, ImageDraw
        from video_analyzer.analyzer import (
            _build_recreation_blueprint,
            _clean_transcript_text,
            _inspect_visual_style,
            _split_transcript_into_scenes,
        )

        dirty = (
            "Hello everyone. McAfka's petitions replicate by-sized messages reliably. "
            "Check out blog.bibago.com and sign up for our newsletter. Don't forget to subscribe and hit the bell!"
        )
        cleaned = _clean_transcript_text(dirty)
        self.assertNotIn("McAfka", cleaned)
        self.assertNotIn("bibago.com", cleaned.lower())
        self.assertNotIn("subscribe", cleaned.lower())
        self.assertIn("Kafka", cleaned)
        self.assertIn("partitions", cleaned)
        self.assertIn("bite-sized", cleaned)

        long_text = " ".join(f"Sentence number {i} explains how producers publish ordered records to partitions safely." for i in range(1, 25))
        scenes = _split_transcript_into_scenes(
            transcript=long_text,
            topic="Kafka Ordering",
            visual_components=["Producer", "Broker Partition"],
            style_prompt="2D icon explainer",
            palette="Dark slate",
        )
        self.assertGreaterEqual(len(scenes), 5)
        for sc in scenes:
            self.assertLessEqual(len(sc["narration"].split()), 38)

        with tempfile.TemporaryDirectory() as td:
            fpaths = []
            for idx in range(2):
                fp = os.path.join(td, f"flat_{idx}.png")
                img = Image.new("RGB", (640, 360), (24, 24, 27))
                dr = ImageDraw.Draw(img)
                dr.rectangle((80 + idx * 40, 80, 220 + idx * 40, 180), outline=(56, 189, 248), width=3)
                dr.rectangle((360, 120, 500, 220), fill=(39, 39, 42), outline=(16, 185, 129), width=2)
                img.save(fp)
                fpaths.append(fp)
            vstyle = _inspect_visual_style(fpaths)
            self.assertTrue(vstyle["is_flat_diagram"])
            self.assertGreaterEqual(vstyle["bg_uniformity"], 0.72)

        bp = _build_recreation_blueprint(
            ai={"tech_stack_estimate": {"uses_threejs_or_3d": True}, "recreate_in_craftstudio": {"recommended_engine": "hyperframes"}},
            meta={"title": "Kafka Overview"},
            telemetry={"aspect_ratio": "16:9", "speaking_wpm": 145, "has_audio": True},
            transcript=cleaned,
            visual_style=vstyle,
        )
        self.assertEqual(bp["recommended_engine"], "explainroo")

