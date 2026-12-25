"""End-to-end validation suite for CraftStudio PostgreSQL state machine, APIs, and retention."""
import os
import subprocess
import sys
import tempfile
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from app import app

client = TestClient(app)


def test_health_postgres():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["database"] == "postgresql"


def test_token_keys_and_state_lifecycle():
    tok = "e2e_test_tok_1"
    h = {"X-User-Token": tok}

    # 1. Enter with token & save multi-provider keys
    assert client.post("/api/auth/token", json={"token": tok}).status_code == 200
    r_k = client.post("/api/settings", headers=h, json={
        "google_ai_studio_key": "AIzaE2E1234",
        "pixabay_api_key": "pix_e2e_5678",
        "stock_api_key": "stk_e2e_9012",
        "fal_api_key": "fal_e2e_3456",
    })
    assert r_k.status_code == 200
    ks = r_k.json()
    assert ks["has_google_ai_studio_key"] and ks["has_pixabay_key"] and ks["has_stock_key"] and ks["has_fal_key"]

    # 2. Content gap selection -> state = next_to_work_on
    r_gap = client.post("/api/module2/select", headers=h, json={
        "context": "Kafka",
        "title": "Kafka Partitioning Deep Dive",
        "angle": "Visual producer-to-partition flow",
    })
    assert r_gap.status_code == 200
    slug = r_gap.json()["slug"]
    dash1 = client.get("/api/dashboard", headers=h).json()
    assert any(s["slug"] == slug and s["status"] == "next_to_work_on" for s in dash1["next_to_work_on"])

    # 3. Promote to working_on -> then live -> verify newest live sits on TOP!
    assert client.post("/api/projects/state", headers=h, json={
        "slug": slug, "status": "working_on", "title": "Kafka Partitioning Deep Dive",
        "video_url": "/projects/system_design_best_practices_and_pitfalls/avoid_single_node_failure.mp4",
    }).status_code == 200
    dash2 = client.get("/api/dashboard", headers=h).json()
    assert dash2["working_videos"][0]["slug"] == slug

    assert client.post("/api/projects/state", headers=h, json={
        "slug": slug, "status": "live", "title": "Kafka Partitioning Deep Dive",
        "video_url": "/projects/system_design_best_practices_and_pitfalls/avoid_single_node_failure.mp4",
        "youtube_url": "https://www.youtube.com/watch?v=ckaIw0NRGcQ",
    }).status_code == 200
    dash3 = client.get("/api/dashboard", headers=h).json()
    assert dash3["live_videos"][0]["slug"] == slug
    assert dash3["spotlight"]["live"]["slug"] == slug
    assert dash3["spotlight"]["live"]["youtube_url"] == "https://www.youtube.com/watch?v=ckaIw0NRGcQ"

    # 4. Retention Simulator + Auto-Fix
    r_ret = client.post("/api/retention/simulate", headers=h, json={
        "topic": "Kafka Partitioning",
        "script_text": "Hey guys, today we are going to talk about Kafka.",
    })
    assert r_ret.status_code == 200 and 0 <= r_ret.json()["overall_retention_score"] <= 100


def test_rapid_media_tools(tmp_path):
    tok = "e2e_test_tok_1"
    h = {"X-User-Token": tok}

    # 1. Voices catalog + free Edge-TTS AI Voice generation
    assert client.get("/api/tools/voices", headers=h).status_code == 200
    r_tts = client.post("/api/tools/tts", headers=h, json={
        "text": "Redis cluster distributes hash slots across primary nodes cleanly.",
        "voice": "en-US-AndrewNeural",
        "use_lexicon": True,
    })
    assert r_tts.status_code == 200
    tts_data = r_tts.json()
    assert tts_data["audio_url"].startswith("/projects/tools_output/")
    assert tts_data["duration"] > 0.5

    # Build a small 16:9 test MP4 muxed with that spoken TTS track
    import subprocess
    audio_file = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        tts_data["audio_url"].lstrip("/"),
    )
    sample_mp4 = tmp_path / "sample.mp4"
    subprocess.run([
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", "color=c=#07080c:s=640x360:r=24",
        "-i", audio_file,
        "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
        str(sample_mp4),
    ], check=True, capture_output=True)

    # 2. Ratio Converter (16:9 -> 9:16 & 1:1)
    with open(sample_mp4, "rb") as f:
        r_ar = client.post("/api/tools/convert", headers=h, files={"file": ("sample.mp4", f, "video/mp4")}, data={"target_ar": "1:1", "fit_mode": "blur_bg"})
    assert r_ar.status_code == 200
    assert "square_1x1" in r_ar.json()["video_url"]

    # 3. Auto-Captioner (Whisper + pysubs2 + FFmpeg burn)
    with open(sample_mp4, "rb") as f:
        r_cap = client.post("/api/tools/caption", headers=h, files={"file": ("sample.mp4", f, "video/mp4")}, data={"style": "Obsidian", "language": "English"})
    assert r_cap.status_code == 200
    assert r_cap.json()["word_count"] >= 3
    assert r_cap.json()["video_url"].endswith(".mp4")


def test_social_oauth_and_dashboard_stats():
    tok = "e2e_test_tok_1"
    h = {"X-User-Token": tok}

    assert client.post("/api/settings", headers=h, json={
        "youtube_client_id": "yt-client-id.apps.googleusercontent.com",
        "youtube_client_secret": "yt-secret-xyz",
        "instagram_client_id": "ig-app-123456",
        "instagram_client_secret": "ig-secret-xyz",
    }).status_code == 200

    st = client.get("/api/social/status", headers=h).json()
    assert st["youtube"]["has_oauth_creds"] and st["instagram"]["has_oauth_creds"]

    yt_auth = client.get("/api/social/youtube/auth", headers=h)
    assert yt_auth.status_code == 200 and "accounts.google.com" in yt_auth.json()["auth_url"]

    ig_auth = client.get("/api/social/instagram/auth", headers=h)
    assert ig_auth.status_code == 200 and "facebook.com" in ig_auth.json()["auth_url"]

    dash = client.get("/api/dashboard", headers=h).json()
    assert "social_stats" in dash and "chart_series" in dash and "trending_videos" in dash


def test_settings_diagnostics_and_local_first():
    tok = "e2e_diag_tok"
    h = {"X-User-Token": tok}

    r_post = client.post("/api/settings", headers=h, json={
        "google_ai_studio_key": "AIzaDiag1234",
        "fal_api_key": "fal_diag_9999",
        "local_first_mode": False,
        "enable_llm_cache": True,
        "ollama_base_url": "http://127.0.0.1:11434",
        "ollama_model": "qwen2.5:7b",
        "api_budget_cap_usd": 1.25,
    })
    assert r_post.status_code == 200
    s = r_post.json()
    assert s["local_first_mode"] is False
    assert s["enable_llm_cache"] is True
    assert s["ollama_model"] == "qwen2.5:7b"
    assert s["api_budget_cap_usd"] == 1.25

    r_hc = client.get("/api/settings/health-check", headers=h)
    assert r_hc.status_code == 200
    hc = r_hc.json()
    assert hc["total_count"] >= 10
    assert hc["ready_count"] <= hc["total_count"]
    tiers = {c["tier"] for c in hc["checks"]}
    assert {"free_local", "free_cloud", "pro_cinema"}.issubset(tiers)
    ids = {c["id"]: c for c in hc["checks"]}
    assert ids["gemini"]["ready"] is True
    assert ids["fal"]["ready"] is True
    assert ids["postgres"]["ready"] is True
    assert ids["ffmpeg_gpu"]["ready"] is True

    # Clear budget cap and restore local_first_mode
    r_clear = client.post("/api/settings", headers=h, json={
        "local_first_mode": True,
        "clear_budget_cap": True,
    })
    assert r_clear.status_code == 200
    assert r_clear.json()["local_first_mode"] is True
    assert r_clear.json()["api_budget_cap_usd"] is None


def test_llm_cache_and_budget_guard(monkeypatch):
    from core import llm

    tok = "e2e_llm_guard_tok"
    h = {"X-User-Token": tok}
    client.post("/api/settings", headers=h, json={
        "google_ai_studio_key": "AIzaGuardTest",
        "local_first_mode": False,
        "enable_llm_cache": True,
        "clear_budget_cap": True,
    })

    calls = {"gemini": 0}

    def fake_gemini(prompt, json_mode, key):
        calls["gemini"] += 1
        return ('{"ok": true}', "gemini-2.5-flash")

    monkeypatch.setattr(llm, "_call_gemini", fake_gemini)
    monkeypatch.setattr(llm, "_call_ollama", lambda *a, **kw: None)

    unique_prompt = f"cache_test_prompt_{os.getpid()}"
    out1 = llm.call_llm(unique_prompt, json_mode=True, token=tok)
    out2 = llm.call_llm(unique_prompt, json_mode=True, token=tok)
    assert out1 == '{"ok": true}' and out2 == '{"ok": true}'
    assert calls["gemini"] == 1  # second call hit PostgreSQL cache at $0

    # Zero budget cap blocks cloud calls when cache is bypassed/new prompt
    client.post("/api/settings", headers=h, json={"api_budget_cap_usd": 0.0})
    out3 = llm.call_llm(unique_prompt + "_uncached", json_mode=True, token=tok)
    assert out3 is None
    assert calls["gemini"] == 1


def test_background_automation_jobs_and_render_fix(monkeypatch):
    import time
    from modules import module_jobs

    tok = "e2e_jobs_tok"
    h = {"X-User-Token": tok}

    # Test real render fix on what_is_kafka if its clips exist (prevents FFmpeg crop t exit 234)
    kafka_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "projects", "what_is_kafka")
    if os.path.exists(os.path.join(kafka_dir, "plan.json")):
        r_ren = client.post("/api/module6/render", headers=h, json={"slug": "what_is_kafka", "master_audio": True, "use_bgm": True})
        assert r_ren.status_code == 200 and r_ren.json()["video_16x9"].endswith(".mp4")
        r_crit = client.post("/api/module7/critic", headers=h, json={"slug": "what_is_kafka"})
        assert r_crit.status_code == 200 and "levels" in r_crit.json()

    # Deterministic step-by-step job failure test: stop at visuals and preserve script=done, render..critic=skipped
    monkeypatch.setattr(module_jobs, "module3_script", lambda req, x_user_token="default": {
        "slug": "job_test_slug", "scenes": [{"clip": "1.mp4", "narration": "hello"}], "retention": {"overall_retention_score": 88}
    })
    def fail_visuals(*a, **kw):
        raise RuntimeError("Simulated visual engine timeout")
    monkeypatch.setattr(module_jobs, "module4_generate", fail_visuals)

    r_q = client.post("/api/jobs/automate", headers=h, json={
        "topic": "Kafka Architecture Test", "target_minutes": 1, "platform": "both"
    })
    assert r_q.status_code == 200
    jid = r_q.json()["job"]["id"]

    job = {}
    for _ in range(30):
        job = client.get(f"/api/jobs/{jid}", headers=h).json()
        if job["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)

    assert job["status"] == "failed"
    assert job["failed_step"] == "visuals"
    assert "Simulated visual engine timeout" in job["error_message"]
    steps = {s["key"]: s["status"] for s in job["steps"]}
    assert steps == {
        "script": "done",
        "visuals": "failed",
        "voiceover": "skipped",
        "render": "skipped",
        "critic": "skipped",
        "fixer": "skipped",
        "seo": "skipped",
        "thumbnails": "skipped",
    }
    step_logs = {s["key"]: s.get("logs", []) for s in job["steps"]}
    assert len(step_logs["script"]) >= 2 and len(step_logs["visuals"]) >= 2
    assert client.get("/api/jobs", headers=h).json()["jobs"][0]["id"] == jid

    # Deterministic 8-step happy-path (Critic issues -> Fixer -> Title/SEO -> 3x Thumbnails)
    monkeypatch.setattr(module_jobs, "module4_generate", lambda req, x_user_token="default": {
        "mode": "threejs_3d", "clips": [{"filename": "1.mp4", "duration": 10.0}]
    })
    monkeypatch.setattr(module_jobs, "module5_voiceover", lambda req, x_user_token="default": {
        "segments": [{"clip": "1.mp4", "audio_duration": 8.2, "clip_duration": 10.0, "fits_window": True}]
    })
    monkeypatch.setattr(module_jobs, "module6_render", lambda req, x_user_token="default": {
        "video_16x9": "/projects/job_test_slug/v16.mp4", "video_9x16": "/projects/job_test_slug/v9.mp4", "duration": 10.0
    })
    monkeypatch.setattr(module_jobs, "module7_critic", lambda req, x_user_token="default": {
        "passed": False,
        "levels": [{"level": 2, "name": "2. Diagrams + Voiceover Sync", "passed": False, "issues": [{"type": "voiceover_sync", "detail": "Gap > 2.2s"}]}],
        "issues": [{"type": "voiceover_sync", "detail": "Gap > 2.2s"}],
        "planned_fixes": ["Compress silent gaps and normalize loudness."],
    })
    monkeypatch.setattr(module_jobs, "module7_fixer", lambda req, x_user_token="default": {
        "video_url": "/projects/job_test_slug/fixed.mp4"
    })
    monkeypatch.setattr(module_jobs, "suggest_video_metadata", lambda req, x_user_token="default": {
        "detected_topic": "Kafka Architecture",
        "titles": [{"style": "High-CTR Hook", "title": "How Kafka Scales"}],
        "youtube_description": "Desc",
        "youtube_tags": "kafka,system design",
        "instagram_caption": "IG",
    })
    monkeypatch.setattr(module_jobs, "generate_3_thumbnails", lambda req, x_user_token="default": {
        "thumbnails": [{"id": 1, "name": "Opt 1", "url": "/projects/job_test_slug/t1.png"}]
    })

    r_ok = client.post("/api/jobs/automate", headers=h, json={"topic": "Kafka 8-Stage Test"})
    ok_id = r_ok.json()["job"]["id"]
    ok_job = {}
    for _ in range(30):
        ok_job = client.get(f"/api/jobs/{ok_id}", headers=h).json()
        if ok_job["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)

    assert ok_job["status"] == "completed"
    assert all(s["status"] == "done" and len(s["logs"]) >= 1 for s in ok_job["steps"])
    assert ok_job["result"]["video_fixed"] == "/projects/job_test_slug/fixed.mp4"
    assert ok_job["result"]["seo"]["titles"][0]["title"] == "How Kafka Scales"
    assert len(ok_job["result"]["thumbnails"]) == 1


def test_video_analyzer_upload_and_history():
    client = TestClient(app)
    token = f"qa_analyzer_{uuid.uuid4().hex[:6]}"
    h = {"X-User-Token": token}

    # Build a tiny 2-second 1280x720 dark synthetic MP4 with FFmpeg (no external network dependency)
    with tempfile.NamedTemporaryFile(suffix=".mp4") as tmp:
        cmd = [
            "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=0x07080c:s=1280x720:r=24:d=2",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
            "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", tmp.name,
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        tmp.seek(0)
        res = client.post(
            "/api/analyzer/upload",
            headers=h,
            files={"file": ("sample_3d_ref.mp4", tmp.read(), "video/mp4")},
            data={"focus_question": "Does this use Three.js isometric diagrams?"},
        )

    assert res.status_code == 200, res.text
    body = res.json()
    assert body["telemetry"]["width"] == 1280
    assert body["telemetry"]["height"] == 720
    assert len(body["keyframes"]) >= 1
    an = body["analysis"]
    assert "visual_components" in an and len(an["visual_components"]) >= 1
    assert "confidence_note" in an["tech_stack_estimate"]
    assert "recreate_in_craftstudio" in an

    hist = client.get("/api/analyzer/history", headers=h)
    assert hist.status_code == 200
    items = hist.json()["items"]
    assert len(items) >= 1 and items[0]["slug"] == body["slug"]
    assert items[0]["telemetry"]["width"] == 1280
    assert "analysis" in items[0]


def test_parallel_render_engines_contract():
    from engines import CANONICAL_RENDER_ENGINES, build_scene_payload, normalize_render_engine, plan_to_engine_scene

    assert set(CANONICAL_RENDER_ENGINES) == {"three_webgl", "hyperframes", "revideo"}
    assert normalize_render_engine(None) == "three_webgl"
    assert normalize_render_engine("threejs_3d") == "three_webgl"
    assert normalize_render_engine("hyperframes") == "hyperframes"
    assert normalize_render_engine("revideo") == "revideo"

    # Generic topic with zero domain hardcoding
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
    assert (spec_16["width"], spec_16["height"]) == (1920, 1080)
    assert (spec_9["width"], spec_9["height"]) == (1080, 1920)
    labels = [n["label"] for n in spec_16["scenes"][0]["nodes"]]
    assert labels == ["Agent Poll", "Batch Buffer", "Time Series Sink"]
    serialized = str(spec_16).lower()
    assert "redis" not in serialized and "kafka" not in serialized

    # Verify Diagnostics reports all 3 parallel render engines ready
    client = TestClient(app)
    hc = client.get("/api/settings/health-check", headers={"X-User-Token": "default"})
    assert hc.status_code == 200
    ids = {c["id"]: c["ready"] for c in hc.json()["checks"]}
    assert ids.get("hyperframes") is True
    assert ids.get("revideo") is True
    assert "threejs" in ids


def test_renderer_direct_without_step4():
    import json
    import shutil
    from core.config import PROJECTS_DIR

    client = TestClient(app)
    slug = f"direct_render_{uuid.uuid4().hex[:6]}"
    pdir = os.path.join(PROJECTS_DIR, slug)
    os.makedirs(os.path.join(pdir, "audio"), exist_ok=True)
    try:
        # Synthesize a valid 3s narration mp3 without needing external network TTS
        seg0 = os.path.join(pdir, "audio", "seg_0.mp3")
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-c:a", "libmp3lame", seg0],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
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

        # No clips/1.mp4 exists yet: single-mode 16:9 should render ONLY 16:9 to save GPU/RAM
        r = client.post("/api/module6/render", json={
            "slug": slug,
            "renderEngine": "revideo",
            "aspectRatio": "16:9",
            "master_audio": True,
            "use_bgm": False,
            "magic_shorts": False,
        })
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["renderEngine"] == "revideo"
        assert data["aspectRatio"] == "16:9"
        assert data["video_16x9"].endswith("_youtube_16x9.mp4")
        assert data["video_9x16"] == ""
        assert os.path.exists(os.path.join(pdir, f"{slug}_youtube_16x9.mp4"))
        assert not os.path.exists(os.path.join(pdir, f"{slug}_reels_9x16.mp4"))

        # Two-step: generate 9:16 scenes first, then stitch ONLY 9:16
        r4 = client.post("/api/module4/generate", json={
            "slug": slug,
            "renderEngine": "revideo",
            "aspectRatio": "9:16",
        })
        assert r4.status_code == 200, r4.text
        assert r4.json()["aspectRatio"] == "9:16"
        assert os.path.exists(os.path.join(pdir, "clips", "1.mp4"))

        r6 = client.post("/api/module6/render", json={
            "slug": slug,
            "renderEngine": "revideo",
            "aspectRatio": "9:16",
            "master_audio": True,
            "use_bgm": False,
            "magic_shorts": False,
        })
        assert r6.status_code == 200, r6.text
        d6 = r6.json()
        assert d6["aspectRatio"] == "9:16"
        assert d6["video_9x16"].endswith("_reels_9x16.mp4")
        assert os.path.exists(os.path.join(pdir, f"{slug}_reels_9x16.mp4"))
    finally:
        shutil.rmtree(pdir, ignore_errors=True)


def test_saved_scripts_and_voiceover_persistence():
    import json
    import shutil
    from core.config import PROJECTS_DIR

    client = TestClient(app)
    tok = f"persist_{uuid.uuid4().hex[:6]}"
    h = {"X-User-Token": tok}

    # Create an isolated UUID-scoped script via Module 3 (never collides with real user projects)
    test_topic = f"E2E Persistence Test {uuid.uuid4().hex[:6]}"
    r3 = client.post("/api/module3/script", headers=h, json={
        "context": "Event Streaming",
        "topic": test_topic,
        "gap_angle": "Broker partitions and consumer groups",
        "target_minutes": 1,
    })
    assert r3.status_code == 200, r3.text
    plan = r3.json()
    slug = plan["slug"]
    pdir = os.path.join(PROJECTS_DIR, slug)

    try:
        # Simulate saved voiceover audio segment on disk + edit narration
        os.makedirs(os.path.join(pdir, "audio"), exist_ok=True)
        seg0 = os.path.join(pdir, "audio", "seg_0.mp3")
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:a", "libmp3lame", seg0],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        edited_scenes = list(plan["scenes"])
        edited_scenes[0]["narration"] = "Edited Kafka narration line persisted cleanly."
        r_save = client.post(f"/api/projects/{slug}/script", headers=h, json={
            "topic": test_topic,
            "context": "Event Streaming",
            "scenes": edited_scenes,
        })
        assert r_save.status_code == 200, r_save.text
        saved_snap = r_save.json()
        assert "Edited Kafka narration line persisted cleanly." in saved_snap["full_transcript"]
        assert saved_snap["has_voiceover"] is True and saved_snap["voiceover_count"] >= 1

        # Verify project remains listed & reloadable when switching back from another project
        r_list = client.get("/api/projects/saved", headers=h)
        assert r_list.status_code == 200
        slugs = [it["slug"] for it in r_list.json()["items"]]
        assert slug in slugs

        r_det = client.get(f"/api/projects/{slug}/detail", headers=h)
        assert r_det.status_code == 200
        det = r_det.json()
        assert det["plan"]["scenes"][0]["narration"] == "Edited Kafka narration line persisted cleanly."
        assert det["voiceover_segments"][0]["audio_url"].endswith("/audio/seg_0.mp3")

        # Simulate missing plan.json on disk (as in what_is_kafka) -> must recover cleanly from PostgreSQL
        os.remove(os.path.join(pdir, "plan.json"))
        r_prev = client.post("/api/module6/preview_engines", headers=h, json={
            "slug": slug,
            "scene_index": 0,
            "aspectRatio": "16:9",
            "engines": ["hyperframes", "revideo"],
        })
        assert r_prev.status_code == 200, r_prev.text
        assert os.path.exists(os.path.join(pdir, "plan.json"))
        prevs = r_prev.json()["previews"]
        assert len(prevs) == 2 and all(p["ok"] for p in prevs)
        det2 = client.get(f"/api/projects/{slug}/detail", headers=h).json()
        assert len(det2["engine_renders"]) == 2
    finally:
        shutil.rmtree(pdir, ignore_errors=True)


def test_simple_video_explainroo_preview_and_author():
    from engines.explainroo import build_explainroo_files

    h = {"X-User-Token": "e2e_test_tok_1"}
    hc = client.get("/api/settings/health-check", headers=h)
    assert hc.status_code == 200, hc.text
    checks = hc.json().get("checks", [])
    assert any(c.get("id") == "explainroo" and c.get("ready") for c in checks)

    opts = client.get("/api/simple-video/options", headers=h)
    assert opts.status_code == 200, opts.text
    odata = opts.json()
    assert odata["ready"] is True
    assert odata["default_theme"] == "studio"
    assert odata["default_aspect"] == "16:9"
    assert "studio" in odata["looks"]

    built = build_explainroo_files(
        topic="Consistent Hashing Ring Explained",
        content="Nodes sit on a hash ring from 0 to 2^32 - 1. Virtual nodes balance load and limit key movement to K/N keys.",
        angle="Zero-downtime distributed caching",
        target_seconds=45,
    )
    assert "[#" in built["script_md"]
    assert "./format.js" in built["scenes_js"]
    assert len((built.get("storyboard") or {}).get("scenes") or []) >= 5

    prev = client.post("/api/simple-video/preview-script", headers=h, json={
        "topic": "Explainroo Test Preview",
        "content": "Cache aside pattern reduces database load while keeping latency under 5ms.",
        "target_seconds": 45,
    })
    assert prev.status_code == 200, prev.text
    pdata = prev.json()
    assert "[#" in pdata["script_md"]
    assert "export default" in pdata["scenes_js"]

    index_html = client.get("/").text
    assert 'id="view-simple"' in index_html
    assert 'value="explainroo"' not in index_html
    assert 'id="simpleLivePanel"' in index_html
    assert 'requestRenderConfirm(' not in index_html

    from core.config import SIMPLE_VIDEOS_DIR
    assert os.path.isdir(SIMPLE_VIDEOS_DIR)

    hist = client.get("/api/simple-video/history", headers=h)
    assert hist.status_code == 200, hist.text
    hdata = hist.json()
    assert isinstance(hdata.get("items"), list)
    assert len(hdata.get("samples") or []) >= 1


def test_regenerate_scenes_after_voiceover_respects_selected_engine():
    import json
    import shutil
    from core.config import PROJECTS_DIR

    client = TestClient(app)
    slug = f"regen_eng_{uuid.uuid4().hex[:6]}"
    pdir = os.path.join(PROJECTS_DIR, slug)
    os.makedirs(os.path.join(pdir, "clips"), exist_ok=True)
    os.makedirs(os.path.join(pdir, "audio"), exist_ok=True)
    try:
        # Simulate pre-existing three_webgl clip + synced voiceover audio on disk
        clip0 = os.path.join(pdir, "clips", "1.mp4")
        seg0 = os.path.join(pdir, "audio", "seg_0.mp3")
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=red:s=1280x720:d=2", "-c:v", "libx264", clip0],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:a", "libmp3lame", seg0],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        old_size = os.path.getsize(clip0)
        with open(os.path.join(pdir, "plan.json"), "w") as f:
            json.dump({
                "slug": slug,
                "topic": "Engine Switch Recovery",
                "renderEngine": "three_webgl",
                "clips_engine": "three_webgl",
                "clips_aspect": "16:9",
                "scenes": [{
                    "id": 1,
                    "scene_title": "Quorum Recovery",
                    "key_points": ["Primary Failover", "Replica Promoted"],
                    "narration": "Regenerating with fast 2.5D CPU engine must replace old engine clips.",
                    "clip": "1.mp4",
                }],
            }, f)

        # Regenerating via module6 directly with inhouse_animated after voiceover MUST regenerate clips/1.mp4
        r6 = client.post("/api/module6/render", json={
            "slug": slug,
            "renderEngine": "inhouse_animated",
            "aspectRatio": "16:9",
            "master_audio": True,
            "use_bgm": False,
            "magic_shorts": False,
        })
        assert r6.status_code == 200, r6.text
        d6 = r6.json()
        assert d6["renderEngine"] == "inhouse_animated"
        assert os.path.getsize(clip0) != old_size
        with open(os.path.join(pdir, "plan.json")) as f:
            updated_plan = json.load(f)
        assert updated_plan["clips_engine"] == "inhouse_animated"
        assert updated_plan["scenes"][0]["clips_engine"] == "inhouse_animated"
    finally:
        shutil.rmtree(pdir, ignore_errors=True)

