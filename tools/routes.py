"""Combined router and output gallery APIs for Creator Media Tools."""
from datetime import datetime
import os
from fastapi import APIRouter, HTTPException, Query

from core.config import PROJECTS_DIR
from tools.ai_voice import router as ai_voice_router
from tools.auto_captioner import router as auto_captioner_router
from tools.ratio_converter import router as ratio_converter_router

router = APIRouter(tags=["tools"])
router.include_router(auto_captioner_router)
router.include_router(ratio_converter_router)
router.include_router(ai_voice_router)

_TOOL_FOLDERS = (
    ("convert", "ratio_converter", "Converted Video", (".mp4", ".mov", ".webm")),
    ("caption", "auto_captioner", "Captioned Video", (".mp4", ".mov", ".webm")),
    ("voice", "ai_voice", "AI Voiceover", (".mp3", ".wav")),
)


@router.get("/api/tools/outputs")
def list_tool_outputs():
    """Return all recent converted videos, captioned videos, and AI voiceovers for the Media Tools gallery."""
    items: list[dict] = []
    for kind, folder, label, exts in _TOOL_FOLDERS:
        dpath = os.path.join(PROJECTS_DIR, folder)
        if not os.path.isdir(dpath):
            continue
        for fname in os.listdir(dpath):
            if not fname.lower().endswith(exts):
                continue
            fpath = os.path.join(dpath, fname)
            if not os.path.isfile(fpath):
                continue
            try:
                st = os.stat(fpath)
                items.append({
                    "kind": kind,
                    "label": label,
                    "folder": folder,
                    "filename": fname,
                    "url": f"/projects/{folder}/{fname}",
                    "size_mb": round(st.st_size / (1024 * 1024), 2),
                    "mtime": st.st_mtime,
                    "created_at": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                })
            except OSError:
                continue
    items.sort(key=lambda x: -float(x.get("mtime") or 0))
    return {"items": items[:30]}


@router.delete("/api/tools/outputs")
def delete_tool_output(kind: str = Query(...), filename: str = Query(...)):
    """Remove a specific Media Tools output file cleanly."""
    clean_name = os.path.basename((filename or "").strip())
    if not clean_name:
        raise HTTPException(400, "filename is required")
    for k, folder, _, _ in _TOOL_FOLDERS:
        if k == kind:
            fpath = os.path.abspath(os.path.join(PROJECTS_DIR, folder, clean_name))
            base = os.path.abspath(os.path.join(PROJECTS_DIR, folder))
            if fpath.startswith(base + os.sep) and os.path.isfile(fpath):
                os.remove(fpath)
                return {"ok": True, "deleted": clean_name}
    raise HTTPException(404, "Media tool output not found")

