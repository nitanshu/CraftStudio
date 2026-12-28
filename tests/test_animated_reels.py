"""Tests for Animated 2D/3D Reels, Wan 2.2 I2V, fal.ai options, audio modes, and 5-Tab UI."""
import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from core.config import PROJECTS_DIR
from tests.helpers import client, make_test_mp4


class TestAnimatedReelsAndUi(unittest.TestCase):
    def test_wan22_9x16_preset_and_i2v_workflow(self):
        from engines.comfyui_wan22.adapter import build_wan22_workflow, get_wan22_preset

        preset = get_wan22_preset("9:16")
        self.assertEqual(preset, {"gen_w": 480, "gen_h": 832, "out_w": 720, "out_h": 1280})

        graph = build_wan22_workflow(
            prompt="Cute baby riding a pony",
            width=preset["gen_w"],
            height=preset["gen_h"],
            start_image_name="character_ref.png",
        )
        self.assertEqual(graph["3"]["inputs"]["device"], "cpu")
        self.assertEqual(graph["11"]["class_type"], "LoadImage")
        self.assertEqual(graph["11"]["inputs"]["image"], "character_ref.png")
        self.assertEqual(graph["12"]["class_type"], "ImageScale")
        self.assertEqual(graph["12"]["inputs"]["width"], 480)
        self.assertEqual(graph["12"]["inputs"]["height"], 832)
        self.assertEqual(graph["7"]["inputs"]["start_image"], ["12", 0])

    def test_fal_ai_dynamic_aspect_models_and_i2v(self):
        from visual_engines.scene_visuals import _render_fal_ai_clip

        captured = []

        def _fake_urlopen(req, timeout=30):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            resp = MagicMock()
            if "queue.fal.run" in url and not url.endswith("/status") and not url.endswith("/result"):
                body = json.loads(req.data.decode("utf-8"))
                captured.append({"url": url, "body": body})
                resp.read.return_value = json.dumps({
                    "status_url": "https://queue.fal.run/req/1/status",
                    "response_url": "https://queue.fal.run/req/1/result",
                }).encode()
            elif url.endswith("/status"):
                resp.read.return_value = json.dumps({"status": "COMPLETED"}).encode()
            else:
                resp.read.return_value = json.dumps({"video": {"url": "https://cdn.example/out.mp4"}}).encode()
            resp.__enter__ = lambda s: s
            resp.__exit__ = lambda *a: False
            return resp

        with tempfile.TemporaryDirectory() as td:
            out_mp4 = os.path.join(td, "clip.mp4")
            with patch("visual_engines.scene_visuals.urllib.request.urlopen", side_effect=_fake_urlopen), \
                 patch("visual_engines.scene_visuals.urllib.request.urlretrieve", side_effect=lambda u, p: open(p, "wb").write(b"MP4")), \
                 patch("visual_engines.scene_visuals.time.sleep"):
                res = _render_fal_ai_clip(
                    prompt="Baby riding pony in meadow",
                    out_mp4=out_mp4,
                    fal_key="test_fal_key",
                    aspect_ratio="9:16",
                    model="kling-video",
                    image_url="https://cdn.example/pony.png",
                )
        self.assertEqual(res["model"], "kling-video")
        self.assertEqual(res["aspect_ratio"], "9:16")
        self.assertEqual(res["mode"], "i2v")
        self.assertIn("kling-video", captured[0]["url"])
        self.assertIn("image-to-video", captured[0]["url"])
        self.assertEqual(captured[0]["body"]["aspect_ratio"], "9:16")
        self.assertEqual(captured[0]["body"]["image_url"], "https://cdn.example/pony.png")

    def test_module3_animated_reel_story_mode(self):
        h = {"X-User-Token": "anim_reel_tok"}
        with patch("scripts_and_prompts.script_generator.call_llm", return_value=None):
            r = client.post("/api/module3/script", headers=h, json={
                "topic": "Baby Riding a Happy Pony",
                "context": "3D Pixar Kids Short",
                "target_minutes": 1,
                "story_mode": "animated_reel",
            })
        self.assertEqual(r.status_code, 200, r.text)
        plan = r.json()
        slug = plan["slug"]
        try:
            self.assertEqual(plan["story_mode"], "animated_reel")
            self.assertEqual(plan["audio_mode"], "music_only")
            self.assertIn("character_bible", plan)
            self.assertIn("character_look", plan["character_bible"])
            self.assertGreaterEqual(len(plan["scenes"]), 4)
            self.assertLessEqual(len(plan["scenes"]), 6)
            for sc in plan["scenes"]:
                self.assertEqual(sc.get("duration_sec"), 5.0)
                self.assertIn("locked character continuity", sc["visual_prompt"])
        finally:
            shutil.rmtree(os.path.join(PROJECTS_DIR, slug), ignore_errors=True)

    def test_module6_music_only_and_native_audio_modes(self):
        slug = "test_reel_audio_modes"
        pdir = os.path.join(PROJECTS_DIR, slug)
        cdir = os.path.join(pdir, "clips")
        os.makedirs(cdir, exist_ok=True)
        try:
            for i in range(2):
                make_test_mp4(os.path.join(cdir, f"{i + 1}.mp4"), width=720, height=1280, duration_s=2, with_audio=True)
            plan = {
                "slug": slug,
                "topic": "Baby Pony Reel",
                "context": "Animated Reel",
                "renderEngine": "comfyui_wan22",
                "clips_engine": "comfyui_wan22",
                "clips_aspect": "9:16",
                "aspectRatio": "9:16",
                "story_mode": "animated_reel",
                "audio_mode": "music_only",
                "scenes": [
                    {"id": 1, "clip": "1.mp4", "scene_title": "SHOT 1", "narration": "Shot 1"},
                    {"id": 2, "clip": "2.mp4", "scene_title": "SHOT 2", "narration": "Shot 2"},
                ],
            }
            with open(os.path.join(pdir, "plan.json"), "w") as f:
                json.dump(plan, f)

            with patch("visual_engines.video_renderer.synthesize_edge_tts", side_effect=AssertionError("Edge-TTS should not run")):
                r1 = client.post("/api/module6/render", headers={"X-User-Token": "anim_tok"}, json={
                    "slug": slug,
                    "renderEngine": "comfyui_wan22",
                    "aspectRatio": "9:16",
                    "audio_mode": "music_only",
                    "use_gpu": False,
                    "magic_shorts": False,
                })
                self.assertEqual(r1.status_code, 200, r1.text)
                self.assertEqual(r1.json()["audio_mode"], "music_only")
                self.assertTrue(r1.json()["video_9x16"])

                r2 = client.post("/api/module6/render", headers={"X-User-Token": "anim_tok"}, json={
                    "slug": slug,
                    "renderEngine": "comfyui_wan22",
                    "aspectRatio": "9:16",
                    "audio_mode": "native_audio",
                    "use_gpu": False,
                    "magic_shorts": False,
                })
                self.assertEqual(r2.status_code, 200, r2.text)
                self.assertEqual(r2.json()["audio_mode"], "native_audio")
                self.assertEqual(r2.json()["native_tracks_used"], 2)
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_analyzer_routes_animated_cartoon_with_bible(self):
        from video_analyzer.analyzer import _build_recreation_blueprint

        fake_ai = {
            "visual_style_category": "3d_pixar",
            "is_animated_reel": True,
            "content_summary": "A 3D Pixar animated baby riding a fluffy brown pony.",
            "videography_style": {"camera_motion": "Smooth tracking follow", "lighting_and_palette": "Golden meadow"},
            "character_art_bible": {
                "character_name": "Toddler on Pony",
                "character_look": "Chubby cheerful toddler with curly hair",
                "outfit": "Sky-blue overalls and tiny yellow boots",
                "art_style": "3D Pixar stylized animation",
                "colors": "Emerald grass, warm sunlight",
                "lighting": "Soft rim sunbeams",
                "camera_moves": "Lateral tracking pan",
                "shot_pacing": "5s cuts",
            },
            "shot_prompts": [
                {"shot": 1, "duration_sec": 5, "scene_title": "GALLOP", "motion_prompt": "Toddler giggling on trotting pony"},
                {"shot": 2, "duration_sec": 5, "scene_title": "WAVE", "motion_prompt": "Close-up waving at butterflies"},
            ],
            "tech_stack_estimate": {"uses_threejs_or_3d": False},
            "recreate_in_craftstudio": {"suggested_topic": "Toddler Pony Adventure", "suggested_angle": "3D Pixar Short"},
        }
        with patch("video_analyzer.analyzer.get_user_keys", return_value={"fal_api_key": ""}):
            bp_local = _build_recreation_blueprint(
                ai=fake_ai,
                meta={"title": "Baby Riding Pony"},
                telemetry={"aspect_ratio": "9:16", "speaking_wpm": 0, "has_audio": True},
                transcript="",
                visual_style={"is_flat_diagram": False},
                token="tok_local",
            )
        self.assertTrue(bp_local["is_animated_reel"])
        self.assertEqual(bp_local["recommended_engine"], "comfyui_wan22")
        self.assertEqual(bp_local["story_mode"], "animated_reel")
        self.assertEqual(bp_local["scenes"][0]["duration_sec"], 5)
        self.assertEqual(bp_local["character_art_bible"]["outfit"], "Sky-blue overalls and tiny yellow boots")

        with patch("video_analyzer.analyzer.get_user_keys", return_value={"fal_api_key": "fal_live_key"}):
            bp_fal = _build_recreation_blueprint(
                ai=fake_ai,
                meta={"title": "Baby Riding Pony"},
                telemetry={"aspect_ratio": "9:16", "speaking_wpm": 0, "has_audio": True},
                transcript="",
                visual_style={"is_flat_diagram": False},
                token="tok_fal",
            )
        self.assertEqual(bp_fal["recommended_engine"], "fal_ai")

    def test_qa_fix_video_pipeline_endpoint(self):
        from tests.helpers import unique_slug

        slug = unique_slug("qa_pipe")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        h = {"X-User-Token": "qa_pipe_tok"}
        try:
            make_test_mp4(os.path.join(pdir, "uploaded.mp4"), width=1280, height=720, duration_s=2, with_audio=True)
            with patch("pipeline.automation_runner.module7_fixer", return_value={"video_url": f"/projects/{slug}/{slug}_fixed.mp4", "actions_fixed": ["Patched blank gaps"]}), \
                 patch("pipeline.automation_runner.suggest_video_metadata", return_value={"detected_topic": "Uploaded QA Video", "titles": [{"title": "Fixed Title"}]}), \
                 patch("pipeline.automation_runner.generate_3_thumbnails", return_value={"seed": 1, "headline": "Fixed", "thumbnails": []}):
                r = client.post("/api/jobs/fix_video", headers=h, json={
                    "slug": slug,
                    "title": "uploaded_clip.mp4",
                    "issues": [{"type": "blank_frames", "detail": "Blank transition gap at 00:05"}],
                    "planned_fixes": ["Bridge blank gap at 00:05"],
                    "custom_prompt": "Mix -24dB BGM and add Distributed Craft logo",
                    "add_bgm_sfx": True,
                    "add_branding": True,
                })
                self.assertEqual(r.status_code, 200, r.text)
                jid = r.json()["job"]["id"]
                import time
                for _ in range(30):
                    jr = client.get(f"/api/jobs/{jid}", headers=h).json()
                    if jr["status"] in ("completed", "failed"):
                        break
                    time.sleep(0.1)
                self.assertEqual(jr["status"], "completed", jr)
                self.assertEqual(jr["result"]["video_fixed"], f"/projects/{slug}/{slug}_fixed.mp4")
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_ui_5_tab_consolidation_and_hardware_copy(self):
        html = client.get("/").text
        for marker in (
            "8 GB VRAM (RTX 3050)",
            "createHubSubNav",
            "libraryHubSubNav",
            "Instant Video",
            "btnSuggestSimpleAngles",
            "simpleAngleSuggestions",
            "switchSimpleTab",
            "simpleTab-create",
            "simpleTab-source",
            "simpleTab-tools",
            "simpleTab-library",
            "Raw Content, Facts &amp; Key Points (Optional)",
            "_applySimpleItemSettings",
            "Critic Audit",
            "Prompt Fixer",
            "qaUploadDropzone",
            "btnSendFixToPipeline",
            "sendFixToAutomationPipeline",
            "storyModeSelect",
            "scriptLangSelect",
            "scriptEngineSelect",
            "storyNotesInput",
            "syncRunScriptButtonState",
            "_getScriptFormSignature",
            "explainrooControlsBar",
            "renderExplainrooLook",
            "renderExplainrooVoice",
            "renderExplainrooQuality",
            "renderExplainrooPace",
            'option value="explainroo"',
            "Whiteboard / Paper-Drawn Sketch",
            "Auto-Detect Format",
            "2D / 3D Animated Story",
            "hi-IN-SwaraNeural",
            "audioModeSelect",
            "falModelSelect",
            "refImageFile",
            "SEO &amp; Thumbs",
            'option value="explainroo">Instant Video',
            '{ id: "jobs", label: "Pipeline"',
            '{ id: "tools", label: "Tools"',
            '{ id: "simple", label: "Instant Video"',
            '{ id: "1", label: "Research & Content Gaps"',
            '{ id: "7", label: "Critic & Prompt Fixer"',
            "usedGapsSelect",
            "searches.slice(0, 3)",
            "dashActiveRunsTitle",
            "btnStartNewVideoCreate",
            "function startFreshStudioVideo(",
            "btnMoveToCriticUnderVideo",
            "function moveRenderedVideoToCritic(",
        ):
            self.assertIn(marker, html)
        self.assertNotIn("VRAM (6 GB)", html)
        self.assertNotIn("Rapid Media Tools", html)
        lib_block = html.split("const LIBRARY_HUB_MODS = [", 1)[1].split("];", 1)[0]
        self.assertNotIn('"jobs"', lib_block)
        nav_block = html.split("const PRIMARY_NAV = [", 1)[1].split("];", 1)[0]
        self.assertNotIn('{ id: "7"', nav_block)
        self.assertNotIn('"Creator Tools"', nav_block)
        self.assertIn('{ id: "create", label: "Studio Pro"', nav_block)
        self.assertLess(nav_block.index('id: "dashboard"'), nav_block.index('id: "simple"'))
        self.assertLess(nav_block.index('id: "simple"'), nav_block.index('id: "create"'))
        create_block = html.split("const CREATE_HUB_MODS = [", 1)[1].split("];", 1)[0]
        self.assertIn('{ id: "3", label: "Studio Pro"', create_block)
        tools_block = html.split("const TOOL_MODS = [", 1)[1].split("];", 1)[0]
        self.assertIn('{ id: "1", label: "Research & Content Gaps"', tools_block)
        self.assertIn('{ id: "7", label: "Critic & Prompt Fixer"', tools_block)
        self.assertNotIn("Publish & Pack", tools_block)
        self.assertNotIn("Character Bible + 5s Shots", html)
        self.assertNotIn("sourceUrlInput", html)
        self.assertNotIn("btnIngestUrl", html)

    def test_module3_paper_sketch_and_hindi_language(self):
        slug = "battle_of_buxar_1764"
        pdir = os.path.join(PROJECTS_DIR, slug)
        shutil.rmtree(pdir, ignore_errors=True)
        h = {"X-User-Token": "test_paper_hindi"}
        try:
            r = client.post("/api/module3/script", json={
                "context": "Indian History",
                "topic": "Battle of Buxar 1764",
                "target_minutes": 2,
                "story_mode": "paper_sketch",
                "language": "hi",
                "engine": "hyperframes",
            }, headers=h)
            self.assertEqual(r.status_code, 200, r.text)
            plan = r.json()
            self.assertEqual(plan["story_mode"], "paper_sketch")
            self.assertEqual(plan["visual_style"], "paper_sketch_2d")
            self.assertEqual(plan["language"], "hi")
            self.assertEqual(plan["voice"], "hi-IN-SwaraNeural")
            self.assertEqual(plan["renderEngine"], "hyperframes")
            self.assertGreaterEqual(len(plan["scenes"]), 5)
            self.assertTrue(any("पर" in s["narration"] or "के" in s["narration"] or "है" in s["narration"] for s in plan["scenes"]), plan["scenes"])
            from engines.scene_schema import plan_to_engine_scene
            spec = plan_to_engine_scene(plan, aspect_ratio="16:9")
            self.assertEqual(spec["style"], "paper_sketch_2d")

            # Also verify pasted story text drives scenes cleanly
            r_pasted = client.post("/api/module3/script", json={
                "context": "History",
                "topic": "Battle of Buxar 1764",
                "target_minutes": 1,
                "story_mode": "paper_sketch",
                "language": "en",
                "source_notes": "Mir Qasim forged an alliance with Shuja-ud-Daula and Shah Alam II. Major Hector Munro led the East India Company forces to victory in 1764. The Treaty of Allahabad granted Diwani rights.",
            }, headers=h)
            self.assertEqual(r_pasted.status_code, 200, r_pasted.text)
            pasted_plan = r_pasted.json()
            self.assertIn("Hector Munro", " ".join(s["narration"] for s in pasted_plan["scenes"]))

            # Verify /api/projects/{slug}/detail returns restored format, language, engine & target_minutes
            detail = client.get(f"/api/projects/{slug}/detail", headers=h).json()
            self.assertEqual(detail["story_mode"], "paper_sketch")
            self.assertEqual(detail["language"], "en")
            self.assertEqual(detail["render_engine"], "hyperframes")
            self.assertEqual(detail["target_minutes"], 1)
        finally:
            shutil.rmtree(pdir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
