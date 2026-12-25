"""Simple YouTube Video Automation Module powered by Explainroo (Zero-Key Local Engine)."""
import os
import threading
import time
import uuid
from typing import Any, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from core.cancel_registry import TaskCancelledError, cancel_task, clear_task, is_cancelled, register_task, set_current_task
from core.config import SIMPLE_VIDEOS_DIR, slugify
from core.db import get_activities, log_activity
from engines.explainroo import (
    EXPLAINROO_LOOKS,
    EXPLAINROO_VOICES,
    build_explainroo_files,
    generate_explainroo_video,
)
from engines.explainroo.adapter import EXPLAINROO_BIN, list_explainroo_samples

router = APIRouter(tags=["simple_video"])

_SIMPLE_RUNS: dict[str, dict[str, Any]] = {}
_SIMPLE_LOCK = threading.Lock()


class SimplePreviewReq(BaseModel):
    topic: str
    content: str = ""
    angle: str = ""
    target_seconds: int = 60


class SimpleGenerateReq(BaseModel):
    topic: str
    content: str = ""
    angle: str = ""
    theme: str = "studio"
    aspectRatio: str = "16:9"
    voice: str = "af_heart"
    target_seconds: int = 60
    quality: str = "fast"
    watermark: bool = False
    slug: str = ""
    custom_script_md: Optional[str] = None
    custom_scenes_js: Optional[str] = None


@router.get("/api/simple-video/options")
def get_simple_video_options():
    return {
        "ready": os.path.exists(EXPLAINROO_BIN),
        "looks": list(EXPLAINROO_LOOKS),
        "voices": list(EXPLAINROO_VOICES),
        "default_theme": "studio",
        "default_aspect": "16:9",
        "default_voice": "af_heart",
    }


@router.post("/api/simple-video/preview-script")
def preview_simple_video_script(req: SimplePreviewReq, x_user_token: Optional[str] = Header(default="default")):
    topic = (req.topic or "").strip()
    if not topic:
        raise HTTPException(400, "Topic is required.")
    built = build_explainroo_files(
        topic=topic,
        content=req.content,
        angle=req.angle,
        target_seconds=req.target_seconds,
        token=x_user_token,
    )
    return {
        "slug": slugify(topic),
        "topic": topic,
        "script_md": built["script_md"],
        "scenes_js": built["scenes_js"],
    }


@router.post("/api/simple-video/generate")
def generate_simple_video(req: SimpleGenerateReq, x_user_token: Optional[str] = Header(default="default")):
    topic = (req.topic or "").strip()
    if not topic:
        raise HTTPException(400, "Topic is required.")
    slug = (req.slug or "").strip() or slugify(topic)
    try:
        res = generate_explainroo_video(
            slug=slug,
            topic=topic,
            content=req.content,
            angle=req.angle,
            theme=req.theme,
            aspect_ratio=req.aspectRatio,
            voice=req.voice,
            target_seconds=req.target_seconds,
            quality=req.quality,
            watermark=req.watermark,
            custom_script_md=req.custom_script_md,
            custom_scenes_js=req.custom_scenes_js,
            token=x_user_token,
        )
    except Exception as exc:
        raise HTTPException(500, f"Explainroo video generation failed: {exc}")

    log_activity(
        x_user_token,
        "module_simple_video",
        "generate_explainroo",
        topic_or_context=topic,
        slug=slug,
        payload=res,
    )
    return res


@router.post("/api/simple-video/start")
def start_simple_video_run(req: SimpleGenerateReq, x_user_token: Optional[str] = Header(default="default")):
    topic = (req.topic or "").strip()
    if not topic:
        raise HTTPException(400, "Topic is required.")
    slug = (req.slug or "").strip() or slugify(topic)
    run_id = uuid.uuid4().hex[:10]
    tok = x_user_token or "default"

    with _SIMPLE_LOCK:
        _SIMPLE_RUNS[run_id] = {
            "run_id": run_id,
            "slug": slug,
            "topic": topic,
            "status": "running",
            "progress_pct": 5,
            "stage": "Queuing Explainroo render pipeline...",
            "logs": [{"ts": time.strftime("%H:%M:%S"), "msg": f"Started Simple Video run #{run_id} for '{topic}' ({req.theme}, {req.aspectRatio})"}],
            "result": None,
            "error": None,
        }

    def _on_log(msg: str, pct: int) -> None:
        if is_cancelled(f"simple:{run_id}"):
            raise TaskCancelledError("Simple Video generation cancelled by user.")
        with _SIMPLE_LOCK:
            run = _SIMPLE_RUNS.get(run_id)
            if not run or run.get("status") == "cancelled":
                return
            run["stage"] = msg
            run["progress_pct"] = max(run.get("progress_pct", 0), min(99, int(pct)))
            run["logs"].append({"ts": time.strftime("%H:%M:%S"), "msg": msg})
            if len(run["logs"]) > 120:
                run["logs"] = run["logs"][-120:]

    def _worker() -> None:
        tkey = f"simple:{run_id}"
        register_task(tkey)
        set_current_task(tkey)
        try:
            res = generate_explainroo_video(
                slug=slug,
                topic=topic,
                content=req.content,
                angle=req.angle,
                theme=req.theme,
                aspect_ratio=req.aspectRatio,
                voice=req.voice,
                target_seconds=req.target_seconds,
                quality=req.quality,
                watermark=req.watermark,
                custom_script_md=req.custom_script_md,
                custom_scenes_js=req.custom_scenes_js,
                token=tok,
                log_cb=_on_log,
            )
            if is_cancelled(tkey):
                raise TaskCancelledError("Simple Video generation cancelled by user.")
            log_activity(
                tok,
                "module_simple_video",
                "generate_explainroo",
                topic_or_context=topic,
                slug=slug,
                payload=res,
            )
            with _SIMPLE_LOCK:
                run = _SIMPLE_RUNS.get(run_id)
                if run and run.get("status") != "cancelled":
                    run["status"] = "done"
                    run["progress_pct"] = 100
                    run["stage"] = f"Ready — {res['aspectRatio']} MP4 rendered ({res.get('duration', 0)}s)"
                    run["result"] = res
                    run["logs"].append({"ts": time.strftime("%H:%M:%S"), "msg": f"✅ Saved MP4 to {res['video_url']}"})
        except TaskCancelledError:
            with _SIMPLE_LOCK:
                run = _SIMPLE_RUNS.get(run_id)
                if run:
                    run["status"] = "cancelled"
                    run["stage"] = "Stopped by user"
                    run["logs"].append({"ts": time.strftime("%H:%M:%S"), "msg": "⏹ Generation stopped by user."})
        except Exception as exc:
            with _SIMPLE_LOCK:
                run = _SIMPLE_RUNS.get(run_id)
                if run:
                    if run.get("status") == "cancelled" or is_cancelled(tkey):
                        run["status"] = "cancelled"
                        run["stage"] = "Stopped by user"
                    else:
                        run["status"] = "error"
                        run["stage"] = f"Failed: {exc}"
                        run["error"] = str(exc)
                        run["logs"].append({"ts": time.strftime("%H:%M:%S"), "msg": f"❌ Error: {exc}"})
        finally:
            set_current_task(None)
            clear_task(tkey)

    threading.Thread(target=_worker, daemon=True).start()
    return {"run_id": run_id, "slug": slug, "topic": topic, "status": "running"}


@router.get("/api/simple-video/run/{run_id}")
def get_simple_video_run(run_id: str):
    with _SIMPLE_LOCK:
        run = _SIMPLE_RUNS.get(run_id)
        if not run:
            raise HTTPException(404, "Simple video run not found.")
        return dict(run)


@router.post("/api/simple-video/run/{run_id}/cancel")
def cancel_simple_video_run(run_id: str):
    """Stop an active Explainroo Simple Video generation run and kill its subprocesses."""
    with _SIMPLE_LOCK:
        run = _SIMPLE_RUNS.get(run_id)
        if not run:
            raise HTTPException(404, "Simple video run not found.")
        if run.get("status") == "running":
            run["status"] = "cancelled"
            run["stage"] = "Stopped by user"
            run["logs"].append({"ts": time.strftime("%H:%M:%S"), "msg": "⏹ Generation cancelled by user."})
    c_res = cancel_task(f"simple:{run_id}")
    return {"ok": True, "run_id": run_id, "status": "cancelled", **c_res}


@router.get("/api/simple-video/history")
def simple_video_history(x_user_token: Optional[str] = Header(default="default")):
    acts = get_activities(x_user_token or "default", limit=30, module="module_simple_video")
    items = []
    seen_urls: set[str] = set()
    for a in acts:
        pl = dict(a.get("payload") or {})
        if not pl.get("slug"):
            pl["slug"] = a.get("slug") or ""
        vurl = pl.get("video_url") or ""
        if vurl and vurl not in seen_urls:
            seen_urls.add(vurl)
            items.append(pl)

    # Also surface any locally rendered Explainroo MP4s inside simple_videos/*
    if os.path.isdir(SIMPLE_VIDEOS_DIR):
        for sdir in sorted(os.listdir(SIMPLE_VIDEOS_DIR), reverse=True):
            full_sdir = os.path.join(SIMPLE_VIDEOS_DIR, sdir)
            if not os.path.isdir(full_sdir):
                continue
            for fn in sorted(os.listdir(full_sdir)):
                if "_explainroo_" in fn and fn.endswith(".mp4"):
                    vurl = f"/simple-videos/{sdir}/{fn}"
                    if vurl in seen_urls:
                        continue
                    seen_urls.add(vurl)
                    base = fn[:-4]
                    ar = "9:16" if "_9x16.mp4" in fn else "16:9"
                    cov = f"/simple-videos/{sdir}/{base}.cover.jpg" if os.path.exists(os.path.join(full_sdir, f"{base}.cover.jpg")) else ""
                    srt = f"/simple-videos/{sdir}/{base}.srt" if os.path.exists(os.path.join(full_sdir, f"{base}.srt")) else ""
                    chap = f"/simple-videos/{sdir}/{base}.chapters.txt" if os.path.exists(os.path.join(full_sdir, f"{base}.chapters.txt")) else ""
                    items.append({
                        "slug": sdir,
                        "topic": sdir.replace("_", " ").title(),
                        "theme": "studio",
                        "aspectRatio": ar,
                        "voice": "af_heart",
                        "duration": 0,
                        "video_url": vurl,
                        "cover_url": cov,
                        "srt_url": srt,
                        "chapters_url": chap,
                    })

    return {"items": items, "samples": list_explainroo_samples()}
