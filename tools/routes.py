"""Combined router and output gallery APIs for Creator Media Tools."""
from datetime import datetime
import os
from typing import Optional
from fastapi import APIRouter, Header, HTTPException, Query

from core.config import PROJECTS_DIR
from core.db import get_activities
from tools.ai_voice import router as ai_voice_router
from tools.auto_captioner import router as auto_captioner_router
from tools.ratio_converter import router as ratio_converter_router

router = APIRouter(tags=["tools"])
router.include_router(auto_captioner_router)
router.include_router(ratio_converter_router)
router.include_router(ai_voice_router)

_TOOL_FOLDERS = (
    ("convert", "ratio_converter", "Converted Video", (".mp4", ".mov", ".webm"), "tools.ratio_converter"),
    ("caption", "auto_captioner", "Captioned Video", (".mp4", ".mov", ".webm"), "tools.auto_captioner"),
    ("voice", "ai_voice", "AI Voiceover", (".mp3", ".wav"), "tools.ai_voice"),
)


@router.get("/api/tools/outputs")
def list_tool_outputs(x_user_token: Optional[str] = Header(default="default")):
    """Return all recent converted videos, captioned videos, and AI voiceovers + last 3 per tool with saved metadata."""
    tok = (x_user_token or "default").strip() or "default"
    act_by_url: dict[str, dict] = {}
    for mod in ("tools.ratio_converter", "tools.auto_captioner", "tools.ai_voice"):
        for act in get_activities(tok, limit=15, module=mod):
            pl = dict(act.get("payload") or {})
            u = str(pl.get("video_url") or pl.get("audio_url") or "").strip()
            if u and u not in act_by_url:
                act_by_url[u] = {**pl, "topic_or_context": act.get("topic_or_context") or "", "created_at": act.get("created_at") or ""}

    items: list[dict] = []
    by_kind: dict[str, list[dict]] = {"convert": [], "caption": [], "voice": []}
    for kind, folder, label, exts, _ in _TOOL_FOLDERS:
        dpath = os.path.join(PROJECTS_DIR, folder)
        if not os.path.isdir(dpath):
            continue
        folder_items: list[dict] = []
        for fname in os.listdir(dpath):
            if not fname.lower().endswith(exts):
                continue
            fpath = os.path.join(dpath, fname)
            if not os.path.isfile(fpath):
                continue
            try:
                st = os.stat(fpath)
                url = f"/projects/{folder}/{fname}"
                meta = act_by_url.get(url, {})
                entry = {
                    "kind": kind,
                    "label": label,
                    "folder": folder,
                    "filename": fname,
                    "url": url,
                    "size_mb": round(st.st_size / (1024 * 1024), 2),
                    "mtime": st.st_mtime,
                    "created_at": meta.get("created_at") or datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                    "meta": meta,
                }
                folder_items.append(entry)
                items.append(entry)
            except OSError:
                continue
        folder_items.sort(key=lambda x: -float(x.get("mtime") or 0))
        by_kind[kind] = folder_items[:3]

    items.sort(key=lambda x: -float(x.get("mtime") or 0))
    return {"items": items[:30], "recent_by_tool": by_kind}


@router.delete("/api/tools/outputs")
def delete_tool_output(kind: str = Query(...), filename: str = Query(...)):
    """Remove a specific Media Tools output file cleanly."""
    clean_name = os.path.basename((filename or "").strip())
    if not clean_name:
        raise HTTPException(400, "filename is required")
    for k, folder, _, _, _ in _TOOL_FOLDERS:
        if k == kind:
            fpath = os.path.abspath(os.path.join(PROJECTS_DIR, folder, clean_name))
            base = os.path.abspath(os.path.join(PROJECTS_DIR, folder))
            if fpath.startswith(base + os.sep) and os.path.isfile(fpath):
                os.remove(fpath)
                return {"ok": True, "deleted": clean_name}
    raise HTTPException(404, "Media tool output not found")

