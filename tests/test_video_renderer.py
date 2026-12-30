"""Unit & API tests for Module 6 (Render Studio), Engine Contracts, and Engine-Switch Regeneration."""
import json
import os
import shutil
import unittest

from core.config import PROJECTS_DIR
from engines import CANONICAL_RENDER_ENGINES, normalize_render_engine, plan_to_engine_scene
from tests.helpers import client, make_test_mp3, make_test_mp4, unique_slug


class TestParallelRenderEnginesAndModule6(unittest.TestCase):
    def test_parallel_render_engines_contract(self):
        self.assertEqual(set(CANONICAL_RENDER_ENGINES), {"hyperframes", "revideo", "remotion"})
        self.assertEqual(normalize_render_engine(None), "hyperframes")
        self.assertEqual(normalize_render_engine("three_webgl"), "hyperframes")
        self.assertEqual(normalize_render_engine("threejs_3d"), "hyperframes")
        self.assertEqual(normalize_render_engine("hyperframes"), "hyperframes")
        self.assertEqual(normalize_render_engine("revideo"), "revideo")

        plan = {
            "topic": "Modular Metrics Collector",
            "context": "Observability",
            "scenes": [{
                "id": 1,
                "scene_title": "Collection Pipeline",
                "key_points": ["Agent Poll", "Batch Buffer", "Time Series Sink"],
                "narration": "Collectors poll metrics, batch records safely, and write to storage.",
                "clip": "1.mp4",
            }],
        }
        spec_16 = plan_to_engine_scene(plan, aspect_ratio="16:9", scene_index=0, durations=[6.0], fps=30)
        spec_9 = plan_to_engine_scene(plan, aspect_ratio="9:16", scene_index=0, durations=[6.0], fps=30)
        self.assertEqual((spec_16["width"], spec_16["height"]), (1920, 1080))
        self.assertEqual((spec_9["width"], spec_9["height"]), (1080, 1920))
        self.assertNotIn("craftstudio_logo", str(spec_16.get("logoPath", "")).lower())
        self.assertEqual(spec_16.get("outroCta"), "Subscribe to Distributed Craft for more backend deep dives.")
        self.assertEqual([n["label"] for n in spec_16["scenes"][0]["nodes"]], ["Agent Poll", "Batch Buffer", "Time Series Sink"])
        serialized = str(spec_16).lower()
        self.assertNotIn("redis", serialized)
        self.assertNotIn("kafka", serialized)

        hc = client.get("/api/settings/health-check", headers={"X-User-Token": "default"})
        self.assertEqual(hc.status_code, 200)
        ids = {c["id"]: c["ready"] for c in hc.json()["checks"]}
        self.assertTrue(ids.get("hyperframes") and ids.get("revideo"))
        self.assertNotIn("threejs", ids)

    def test_renderer_direct_without_step4_and_two_step_single_mode(self):
        slug = unique_slug("direct_render")
        pdir = os.path.join(PROJECTS_DIR, slug)
        try:
            make_test_mp3(os.path.join(pdir, "audio", "seg_0.mp3"), duration_s=3)
            with open(os.path.join(pdir, "plan.json"), "w") as f:
                json.dump({
                    "slug": slug,
                    "topic": "Direct Render Flow",
                    "context": "Pipeline Verification",
                    "scenes": [{
                        "id": 1,
                        "scene_title": "Single Stage Flow",
                        "key_points": ["Source", "Processor", "Destination"],
                        "narration": "Direct rendering from script and voiceover without step four.",
                        "clip": "1.mp4",
                    }],
                }, f)

            r = client.post("/api/module6/render", json={
                "slug": slug,
                "renderEngine": "revideo",
                "aspectRatio": "16:9",
                "master_audio": True,
                "use_bgm": False,
                "magic_shorts": False,
            })
            self.assertEqual(r.status_code, 200, r.text)
            data = r.json()
            self.assertEqual(data["renderEngine"], "revideo")
            self.assertEqual(data["aspectRatio"], "16:9")
            vr = data.get("video_review") or {}
            self.assertTrue(vr.get("ok"))
            self.assertEqual(vr.get("width"), 1920)
            self.assertEqual(vr.get("height"), 1080)
            self.assertEqual(len(vr.get("frames") or []), 4)
            self.assertTrue(data["video_16x9"].endswith("_youtube_16x9.mp4"))
            self.assertEqual(data["video_9x16"], "")
            self.assertTrue(os.path.exists(os.path.join(pdir, f"{slug}_youtube_16x9.mp4")))
            self.assertFalse(os.path.exists(os.path.join(pdir, f"{slug}_reels_9x16.mp4")))

            r4 = client.post("/api/module4/generate", json={"slug": slug, "renderEngine": "revideo", "aspectRatio": "9:16"})
            self.assertEqual(r4.status_code, 200, r4.text)
            self.assertEqual(r4.json()["aspectRatio"], "9:16")
            self.assertTrue(os.path.exists(os.path.join(pdir, "clips", "1.mp4")))

            r6 = client.post("/api/module6/render", json={
                "slug": slug,
                "renderEngine": "revideo",
                "aspectRatio": "9:16",
                "master_audio": True,
                "use_bgm": False,
                "magic_shorts": False,
            })
            self.assertEqual(r6.status_code, 200, r6.text)
            self.assertEqual(r6.json()["aspectRatio"], "9:16")
            self.assertTrue(r6.json()["video_9x16"].endswith("_reels_9x16.mp4"))
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_regenerate_scenes_after_voiceover_respects_selected_engine(self):
        slug = unique_slug("regen_eng")
        pdir = os.path.join(PROJECTS_DIR, slug)
        try:
            clip0 = make_test_mp4(os.path.join(pdir, "clips", "1.mp4"), duration_s=2, with_audio=False)
            make_test_mp3(os.path.join(pdir, "audio", "seg_0.mp3"), duration_s=2)
            old_size = os.path.getsize(clip0)
            with open(os.path.join(pdir, "plan.json"), "w") as f:
                json.dump({
                    "slug": slug,
                    "topic": "Engine Switch Recovery",
                    "renderEngine": "revideo",
                    "clips_engine": "revideo",
                    "clips_aspect": "16:9",
                    "scenes": [{
                        "id": 1,
                        "scene_title": "Quorum Recovery",
                        "key_points": ["Primary Failover", "Replica Promoted"],
                        "narration": "Regenerating with fast 2.5D CPU engine must replace old engine clips.",
                        "clip": "1.mp4",
                    }],
                }, f)

            r6 = client.post("/api/module6/render", json={
                "slug": slug,
                "renderEngine": "inhouse_animated",
                "aspectRatio": "16:9",
                "master_audio": True,
                "use_bgm": False,
                "magic_shorts": False,
            })
            self.assertEqual(r6.status_code, 200, r6.text)
            self.assertEqual(r6.json()["renderEngine"], "inhouse_animated")
            self.assertNotEqual(os.path.getsize(clip0), old_size)
            with open(os.path.join(pdir, "plan.json")) as f:
                updated_plan = json.load(f)
            self.assertEqual(updated_plan["clips_engine"], "inhouse_animated")
            self.assertEqual(updated_plan["scenes"][0]["clips_engine"], "inhouse_animated")
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_scene_validation_blocks_placeholders_duplicates_and_short_tail(self):
        from engines.scene_schema import build_scene_payload, compute_word_reveal_times, validate_scene_payload

        bad_payload = {
            "durationSec": 10.0,
            "scenes": [
                {"title": "Ecosystem", "keyPoints": ["Stage 4", "Libraries", "Libraries"], "speechEndSec": 4.0},
                {"title": "ECOSYSTEM", "keyPoints": ["Truncated label..."], "speechEndSec": 9.2},
            ],
        }
        with self.assertRaises(ValueError) as ctx:
            validate_scene_payload(bad_payload, strict=True, min_tail_sec=2.5)
        err = str(ctx.exception)
        self.assertIn("not UPPERCASE", err)
        self.assertIn("Stage 4", err)
        self.assertIn("duplicate card label", err)
        self.assertIn("Duplicate slide header", err)
        self.assertIn("truncated label", err)
        self.assertIn("Final audio/visual tail", err)

        # Clean payload drops Stage N / CURSOR / duplicate labels automatically via build_scene_payload
        clean = build_scene_payload({
            "title": "What is Redis",
            "durationSec": 13.0,
            "scenes": [
                {
                    "title": "Ecosystem",
                    "archetype": "cluster_hub",
                    "keyPoints": ["Redis", "Python", "Python", "CURSOR", "Stage 4", "Java", "Node.js", "Go", "Ruby"],
                    "narration": "Mature libraries for Python, Java, Node.js, Go, and Ruby.",
                    "startSec": 0.0,
                    "speechStartSec": 0.2,
                    "speechEndSec": 9.5,
                    "endSec": 13.0,
                    "durationSec": 13.0,
                }
            ],
        })
        self.assertEqual(clean["scenes"][0]["title"], "ECOSYSTEM")
        self.assertEqual(clean["scenes"][0]["keyPoints"], ["Redis", "Python", "Java", "Node.js", "Go", "Ruby"])
        self.assertTrue(clean["showWatermark"])
        self.assertEqual(validate_scene_payload(clean, strict=True, min_tail_sec=2.5), [])

        revs = compute_word_reveal_times(
            "Mature libraries for Python, Java, Node.js, Go, and Ruby.",
            ["Redis", "Python", "Java", "Node.js", "Go", "Ruby"],
            1.0,
            7.0,
        )
        self.assertEqual(len(revs), 6)
        self.assertTrue(all(revs[i] < revs[i + 1] for i in range(len(revs) - 1)))


if __name__ == "__main__":
    unittest.main()

