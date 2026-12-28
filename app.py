"""CraftStudio — Modular 8-Agent Python Content Studio (Free-First Edition)."""
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from core.cancel_registry import router as cancel_router
from core.config import BASE_DIR, EDGE_TTS, LOGO_CIRC, PROJECTS_DIR, SIMPLE_VIDEOS_DIR, STANDARD_REF, STATIC_DIR, YT_DLP
from core.db import init_db
from modules import (
    auth_activities,
    module1_trends,
    module2_gaps,
    module3_script,
    module4_visuals,
    module5_voiceover,
    module6_render,
    module7_qa,
    module8_package,
    module_analyzer,
    module_jobs,
    module_packaging_ai,
    module_projects,
    module_retention,
    module_simple_video,
    module_social,
    module_templates,
    module_thumbnail,
    module_tools,
    settings,
)

init_db()

app = FastAPI(title="CraftStudio — AI Video Production Studio", version="2.2.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/projects", StaticFiles(directory=PROJECTS_DIR), name="projects")
app.mount("/simple-videos", StaticFiles(directory=SIMPLE_VIDEOS_DIR), name="simple_videos")
_OUTPUTS_DIR = os.path.join(BASE_DIR, "output")
os.makedirs(_OUTPUTS_DIR, exist_ok=True)
app.mount("/outputs", StaticFiles(directory=_OUTPUTS_DIR), name="outputs")

for mod in (
    auth_activities,
    settings,
    module_retention,
    module1_trends,
    module2_gaps,
    module3_script,
    module4_visuals,
    module5_voiceover,
    module6_render,
    module7_qa,
    module8_package,
    module_analyzer,
    module_jobs,
    module_packaging_ai,
    module_projects,
    module_simple_video,
    module_social,
    module_templates,
    module_thumbnail,
    module_tools,
):
    app.include_router(mod.router)
app.include_router(cancel_router)


@app.get("/", response_class=HTMLResponse)
def home():
    with open(os.path.join(STATIC_DIR, "index.html")) as f:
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
