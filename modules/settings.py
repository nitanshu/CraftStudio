"""Token-scoped Multi-Provider API Keys router (PostgreSQL)."""
from typing import Optional

from fastapi import APIRouter, Header

from core.config import mask_key
from core.db import get_user_keys, save_user_keys
from core.schemas import SettingsReq

router = APIRouter(tags=["settings"])


def _format_settings(token: str, k: dict) -> dict:
    g = k.get("google_ai_studio_key", "")
    p = k.get("pixabay_api_key", "")
    s = k.get("stock_api_key", "")
    f = k.get("fal_api_key", "")
    v = k.get("vertex_project_id", "")
    return {
        "token": token,
        "has_google_ai_studio_key": bool(g),
        "has_gemini_key": bool(g),  # backward compat
        "has_pixabay_key": bool(p),
        "has_stock_key": bool(s),
        "has_fal_key": bool(f),
        "google_masked": mask_key(g),
        "pixabay_masked": mask_key(p),
        "stock_masked": mask_key(s),
        "fal_masked": mask_key(f),
        "vertex_project_id": v,
    }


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
    )
    return _format_settings(tok, saved)
