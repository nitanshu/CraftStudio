"""Token-scoped Multi-Provider API Keys, Local-First Controls, and Engine Health Diagnostics."""
import importlib.util
import json
import os
import shutil
import urllib.request
from typing import Optional

from fastapi import APIRouter, Header

from core.config import BASE_DIR, EDGE_TTS, STATIC_DIR, YT_DLP, mask_key
from core.db import check_db_connection, get_llm_usage_summary, get_user_keys, save_user_keys
from core.media_accel import detect_video_encoder
from core.schemas import SettingsReq
from engines.comfyui_wan22 import check_comfyui_wan22_ready
from engines.explainroo.adapter import EXPLAINROO_BIN

router = APIRouter(tags=["settings"])


def _format_settings(token: str, k: dict) -> dict:
    g = k.get("google_ai_studio_key", "")
    p = k.get("pixabay_api_key", "")
    s = k.get("stock_api_key", "")
    f = k.get("fal_api_key", "")
    v = k.get("vertex_project_id", "")
    yt_id = k.get("youtube_client_id", "")
    yt_sec = k.get("youtube_client_secret", "")
    ig_id = k.get("instagram_client_id", "")
    ig_sec = k.get("instagram_client_secret", "")
    return {
        "token": token,
        "has_google_ai_studio_key": bool(g),
        "has_gemini_key": bool(g),  # backward compat
        "has_pixabay_key": bool(p),
        "has_stock_key": bool(s),
        "has_fal_key": bool(f),
        "has_vertex_project": bool(v),
        "has_youtube_oauth": bool(yt_id and yt_sec),
        "has_instagram_oauth": bool(ig_id and ig_sec),
        "google_masked": mask_key(g),
        "pixabay_masked": mask_key(p),
        "stock_masked": mask_key(s),
        "fal_masked": mask_key(f),
        "youtube_client_id_masked": mask_key(yt_id),
        "instagram_client_id_masked": mask_key(ig_id),
        "vertex_project_id": v,
        "local_first_mode": bool(k.get("local_first_mode", True)),
        "enable_llm_cache": bool(k.get("enable_llm_cache", True)),
        "ollama_base_url": k.get("ollama_base_url") or "http://127.0.0.1:11434",
        "ollama_model": k.get("ollama_model") or "qwen2.5:7b",
        "api_budget_cap_usd": k.get("api_budget_cap_usd"),
        "usage": get_llm_usage_summary(token),
    }


def _check_ollama(base_url: str, model: str) -> tuple[bool, str]:
    url = f"{base_url.rstrip('/')}/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=1.5) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                models = [m.get("name", "") for m in (data.get("models") or [])]
                if any(model == m or m.startswith(f"{model}:") or model.split(":")[0] == m.split(":")[0] for m in models):
                    return True, f"{model} • active ($0)"
                return True, f"Online ({len(models)} models; pull {model})"
    except Exception:
        pass
    return False, f"Not running at {base_url}"


def _bin_ready(path_or_cmd: str) -> bool:
    return bool((os.path.isabs(path_or_cmd) and os.path.exists(path_or_cmd)) or shutil.which(path_or_cmd))


@router.get("/api/settings")
def get_settings(x_user_token: Optional[str] = Header(default="default")):
    tok = (x_user_token or "default").strip() or "default"
    return _format_settings(tok, get_user_keys(tok))


@router.post("/api/settings")
def save_settings(req: SettingsReq, x_user_token: Optional[str] = Header(default="default")):
    tok = (x_user_token or "default").strip() or "default"
    g_in = req.google_ai_studio_key.strip() or req.gemini_api_key.strip()
    saved = save_user_keys(
        tok,
        google_ai_studio_key=g_in,
        pixabay_api_key=req.pixabay_api_key,
        stock_api_key=req.stock_api_key,
        fal_api_key=req.fal_api_key,
        vertex_project_id=req.vertex_project_id,
        youtube_client_id=req.youtube_client_id,
        youtube_client_secret=req.youtube_client_secret,
        instagram_client_id=req.instagram_client_id,
        instagram_client_secret=req.instagram_client_secret,
        local_first_mode=req.local_first_mode,
        enable_llm_cache=req.enable_llm_cache,
        ollama_base_url=req.ollama_base_url,
        ollama_model=req.ollama_model,
        api_budget_cap_usd=req.api_budget_cap_usd,
        clear_budget_cap=req.clear_budget_cap,
    )
    return _format_settings(tok, saved)


@router.get("/api/settings/health-check")
def run_engine_health_check(x_user_token: Optional[str] = Header(default="default")):
    """Non-destructive 1-click diagnostics across CraftStudio local $0, free cloud, and pro cinema engines."""
    tok = (x_user_token or "default").strip() or "default"
    k = get_user_keys(tok)

    ollama_url = k.get("ollama_base_url") or "http://127.0.0.1:11434"
    ollama_model = k.get("ollama_model") or "qwen2.5:7b"
    ollama_ok, ollama_detail = _check_ollama(ollama_url, ollama_model)

    edge_ok = _bin_ready(EDGE_TTS) or bool(importlib.util.find_spec("edge_tts"))
    whisper_ok = bool(importlib.util.find_spec("whisper") or importlib.util.find_spec("faster_whisper"))
    yt_dlp_ok = _bin_ready(YT_DLP)
    threejs_ok = os.path.exists(os.path.join(STATIC_DIR, "vendor", "three.min.js")) and bool(
        importlib.util.find_spec("playwright")
    )
    enc = detect_video_encoder()
    pg_ok = check_db_connection()

    checks = [
        # Free Local ($0) Engines
        {
            "id": "ollama",
            "name": "Ollama (Local LLM)",
            "tier": "free_local",
            "tier_label": "FREE LOCAL",
            "ready": ollama_ok,
            "detail": ollama_detail,
        },
        {
            "id": "edge_tts",
            "name": "Edge-TTS Neural Voice",
            "tier": "free_local",
            "tier_label": "FREE LOCAL",
            "ready": edge_ok,
            "detail": "40+ neural voices ($0)" if edge_ok else "Install edge-tts",
        },
        {
            "id": "whisper",
            "name": "Local Whisper ASR",
            "tier": "free_local",
            "tier_label": "FREE LOCAL",
            "ready": whisper_ok,
            "detail": "Auto-Captioner & Packaging AI ready" if whisper_ok else "Install openai-whisper",
        },
        {
            "id": "ffmpeg_gpu",
            "name": "FFmpeg Encoder",
            "tier": "free_local",
            "tier_label": "FREE LOCAL",
            "ready": True,
            "detail": f"{enc['encoder']} ({enc['backend']})",
        },
        {
            "id": "threejs",
            "name": "Three.js 3D Engine (three_webgl)",
            "tier": "free_local",
            "tier_label": "FREE LOCAL",
            "ready": threejs_ok,
            "detail": "WebGL + Playwright ready" if threejs_ok else "Needs three.min.js + playwright",
        },
        {
            "id": "hyperframes",
            "name": "HyperFrames Engine (hyperframes)",
            "tier": "free_local",
            "tier_label": "FREE LOCAL",
            "ready": os.path.exists(os.path.join(BASE_DIR, "engines", "hyperframes", "node_modules", ".bin", "hyperframes")),
            "detail": "Local HTML/CSS + GSAP → MP4 ready" if os.path.exists(os.path.join(BASE_DIR, "engines", "hyperframes", "node_modules", ".bin", "hyperframes")) else "Run npm install in engines/hyperframes",
        },
        {
            "id": "revideo",
            "name": "Revideo Engine (revideo)",
            "tier": "free_local",
            "tier_label": "FREE LOCAL",
            "ready": os.path.exists(os.path.join(BASE_DIR, "engines", "revideo", "node_modules", "@revideo", "renderer")),
            "detail": "Headless renderVideo() (telemetry disabled)" if os.path.exists(os.path.join(BASE_DIR, "engines", "revideo", "node_modules", "@revideo", "renderer")) else "Run npm install in engines/revideo",
        },
        {
            "id": "explainroo",
            "name": "Explainroo Studio (Simple YouTube Video)",
            "tier": "free_local",
            "tier_label": "FREE LOCAL",
            "ready": os.path.exists(EXPLAINROO_BIN),
            "detail": "Kokoro 82M + Whisper + Rough.js Canvas ready ($0)" if os.path.exists(EXPLAINROO_BIN) else "Explainroo repo not found",
        },
        (lambda _wan: {
            "id": "comfyui_wan22",
            "name": "Wan 2.2 AI Video (Local ComfyUI)",
            "tier": "free_local",
            "tier_label": "FREE LOCAL",
            "ready": _wan["ready"],
            "detail": f"{_wan['unet']} ready ({'server UP' if _wan['server_up'] else 'auto-starts on 8188'})" if _wan["ready"] else "Wan 2.2 GGUF models or ComfyUI nodes missing",
        })(check_comfyui_wan22_ready()),
        {
            "id": "yt_dlp",
            "name": "yt-dlp Trends Radar",
            "tier": "free_local",
            "tier_label": "FREE LOCAL",
            "ready": yt_dlp_ok,
            "detail": "YouTube trend scanner ready" if yt_dlp_ok else "Install yt-dlp",
        },
        {
            "id": "postgres",
            "name": "PostgreSQL Vault",
            "tier": "free_local",
            "tier_label": "FREE LOCAL",
            "ready": pg_ok,
            "detail": "Connected (token state & cache)" if pg_ok else "Database unreachable",
        },
        # Free-Tier Cloud APIs (No Credit Card)
        {
            "id": "gemini",
            "name": "Google AI Studio (Gemini)",
            "tier": "free_cloud",
            "tier_label": "FREE CLOUD",
            "ready": bool(k.get("google_ai_studio_key")),
            "detail": f"Key {mask_key(k.get('google_ai_studio_key', ''))}" if k.get("google_ai_studio_key") else "Add free AI Studio key",
        },
        {
            "id": "pixabay",
            "name": "Pixabay Stock Media",
            "tier": "free_cloud",
            "tier_label": "FREE CLOUD",
            "ready": bool(k.get("pixabay_api_key")),
            "detail": "Free stock B-roll & photos" if k.get("pixabay_api_key") else "Add free Pixabay key",
        },
        {
            "id": "stock_bay",
            "name": "Stock Bay (Pexels HD)",
            "tier": "free_cloud",
            "tier_label": "FREE CLOUD",
            "ready": bool(k.get("stock_api_key")),
            "detail": "Free 1080p stock B-roll" if k.get("stock_api_key") else "Add free Pexels key",
        },
        {
            "id": "youtube_oauth",
            "name": "YouTube OAuth",
            "tier": "free_cloud",
            "tier_label": "FREE CLOUD",
            "ready": bool(k.get("youtube_client_id") and k.get("youtube_client_secret")),
            "detail": "Channel stats & upload ready" if (k.get("youtube_client_id") and k.get("youtube_client_secret")) else "Optional free OAuth app",
        },
        {
            "id": "instagram_oauth",
            "name": "Instagram OAuth",
            "tier": "free_cloud",
            "tier_label": "FREE CLOUD",
            "ready": bool(k.get("instagram_client_id") and k.get("instagram_client_secret")),
            "detail": "Reels stats & insights ready" if (k.get("instagram_client_id") and k.get("instagram_client_secret")) else "Optional Meta App ID",
        },
        # Optional Pro Cinema & Cloud Billing
        {
            "id": "fal",
            "name": "fal.ai Cinema (Veo 3 / Kling)",
            "tier": "pro_cinema",
            "tier_label": "PRO CINEMA",
            "ready": bool(k.get("fal_api_key")),
            "detail": "AI video generation ready" if k.get("fal_api_key") else "Optional paid video key",
        },
        {
            "id": "vertex",
            "name": "Vertex AI (GCP Veo 3.0)",
            "tier": "pro_cinema",
            "tier_label": "PRO CINEMA",
            "ready": bool(k.get("vertex_project_id")),
            "detail": f"Project: {k.get('vertex_project_id')}" if k.get("vertex_project_id") else "Optional GCP billing project",
        },
    ]

    ready_count = sum(1 for c in checks if c["ready"])
    return {
        "token": tok,
        "ready_count": ready_count,
        "total_count": len(checks),
        "checks": checks,
        "local_first_mode": bool(k.get("local_first_mode", True)),
        "enable_llm_cache": bool(k.get("enable_llm_cache", True)),
        "api_budget_cap_usd": k.get("api_budget_cap_usd"),
        "usage": get_llm_usage_summary(tok),
    }
