"""CraftStudio — Modular Domain-Driven Python Content Studio (Free-First Edition)."""
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from core.cancel_registry import router as cancel_router
from core.config import AUTOMATED_DIR, BASE_DIR, EDGE_TTS, LOGO_CIRC, OUTPUT_DIR, PROJECTS_DIR, SIMPLE_VIDEOS_DIR, STANDARD_REF, STATIC_DIR, YT_DLP
from core.db import init_db
from critic_and_fixer.routes import router as critic_and_fixer_router
from dashboard.auth_and_vault import router as auth_and_vault_router
from dashboard.channel_projects import router as channel_projects_router
from engines.explainer3d import EXPLAINER3D_CARDS_DIR
from instant_video.service import router as instant_video_router
from packaging_and_publish.export_packager import router as export_packager_router
from packaging_and_publish.seo_and_title import router as seo_and_title_router
from packaging_and_publish.social_oauth import router as social_oauth_router
from packaging_and_publish.thumbnail_generator import router as thumbnail_router
from pipeline.automation_runner import router as automation_runner_router
from research_and_gaps.content_gaps import router as content_gaps_router
from research_and_gaps.trends_research import router as trends_research_router
from scripts_and_prompts.retention_checker import router as retention_checker_router
from scripts_and_prompts.script_generator import router as script_generator_router
from settings.routes import router as settings_router
from templates_library.templates import router as templates_router
from tools.routes import router as tools_router
from video_analyzer.analyzer import router as video_analyzer_router
from visual_engines.scene_visuals import router as scene_visuals_router
from visual_engines.video_renderer import router as video_renderer_router
from voiceover.tts_sync import router as tts_sync_router

init_db()

app = FastAPI(title="CraftStudio — AI Video Production Studio", version="2.3.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/projects", StaticFiles(directory=PROJECTS_DIR), name="projects")
app.mount("/simple-videos", StaticFiles(directory=SIMPLE_VIDEOS_DIR), name="simple_videos")
app.mount("/automated", StaticFiles(directory=AUTOMATED_DIR), name="automated")
app.mount("/outputs", StaticFiles(directory=OUTPUT_DIR), name="outputs")
app.mount("/output", StaticFiles(directory=OUTPUT_DIR), name="output")
if os.path.isdir(EXPLAINER3D_CARDS_DIR):
    app.mount("/explainer3d-cards", StaticFiles(directory=EXPLAINER3D_CARDS_DIR), name="explainer3d_cards")

for domain_router in (
    auth_and_vault_router,
    settings_router,
    retention_checker_router,
    trends_research_router,
    content_gaps_router,
    script_generator_router,
    scene_visuals_router,
    tts_sync_router,
    video_renderer_router,
    critic_and_fixer_router,
    export_packager_router,
    video_analyzer_router,
    automation_runner_router,
    seo_and_title_router,
    channel_projects_router,
    instant_video_router,
    social_oauth_router,
    templates_router,
    thumbnail_router,
    tools_router,
    cancel_router,
):
    app.include_router(domain_router)


@app.get("/", response_class=HTMLResponse)
def home():
    dist_index = os.path.join(STATIC_DIR, "dist", "index.html")
    with open(dist_index, encoding="utf-8") as f:
        return f.read()


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "database": "postgresql",
        "reference_standard": os.path.basename(STANDARD_REF) if os.path.exists(STANDARD_REF) else "not_found",
        "edge_tts": os.path.exists(EDGE_TTS),
        "yt_dlp": os.path.exists(YT_DLP),
        "logo_ready": os.path.exists(LOGO_CIRC),
    }
