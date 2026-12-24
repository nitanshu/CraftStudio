"""End-to-end validation suite for CraftStudio PostgreSQL state machine, APIs, and retention."""
import os
import sys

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
