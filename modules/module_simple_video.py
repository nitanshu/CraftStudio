"""Simple YouTube Video Automation Module powered by Explainroo (Zero-Key Local Engine)."""
import os
import threading
import time
import uuid
from typing import Any, Optional

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel

from core.cancel_registry import TaskCancelledError, cancel_task, clear_task, is_cancelled, register_task, set_current_task
from core.config import SIMPLE_VIDEOS_DIR, slugify
from core.db import get_activities, log_activity
from engines.explainroo import (
    EXPLAINROO_FORMATS,
    EXPLAINROO_LANGUAGES,
    EXPLAINROO_LOOKS,
    EXPLAINROO_OUTPUT_FORMATS,
    EXPLAINROO_VOICES,
    build_explainroo_files,
    explainroo_capture_site,
    explainroo_cut_apply,
    explainroo_cut_prepare,
    explainroo_say_preview,
    explainroo_search_icons,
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
    engine: str = "explainroo"
    fmt: str = "narrated-explainer"
    theme: str = "studio"
    aspectRatio: str = "16:9"
    language: str = "en"
    pace: float = 1.0
    voice: str = "af_heart"
    target_seconds: int = 60
    quality: str = "fast"
    music: bool = True
    captions: bool = True
    output_format: str = "mp4"
    transparent: bool = False
    export_player: bool = False
    watermark: bool = False
    slug: str = ""
    custom_script_md: Optional[str] = None
    custom_scenes_js: Optional[str] = None


class SimpleSayReq(BaseModel):
    text: str = "Hello! Welcome to Explainroo inside CraftStudio."
    voice: str = "af_heart"
    speed: float = 1.0


class SimpleCaptureReq(BaseModel):
    url: str
    slug: str = "site_capture"
    mobile: bool = False
    name: str = "site"


class SimpleCutApplyReq(BaseModel):
    video_path: str
    cut_md_text: str
    slug: str = "trimmed_video"


_KOKORO_TO_EDGE_VOICE = {
    "af_heart": "en-US-AriaNeural",
    "af_bella": "en-US-AriaNeural",
    "af_nova": "en-US-JennyNeural",
    "bf_emma": "en-GB-SoniaNeural",
    "am_michael": "en-US-AndrewNeural",
    "am_fenrir": "en-US-ChristopherNeural",
    "bm_george": "en-GB-RyanNeural",
}


def _run_craft_engine_simple(
    req: SimpleGenerateReq,
    slug: str,
    token: str,
    log_cb=None,
) -> dict[str, Any]:
    """Run CraftStudio 4-stage pipeline for non-Explainroo engines inside Simple YouTube Video."""
    from core.config import PROJECTS_DIR, ffprobe_duration
    from core.schemas import GenerateVisualsReq, RenderReq, ScriptReq, VoiceReq
    from engines import normalize_render_engine
    from modules.module3_script import _run_module3_script
    from modules.module4_visuals import _run_module4_generate
    from modules.module5_voiceover import _run_module5_voiceover
    from modules.module6_render import _run_module6_render

    eng = normalize_render_engine(req.engine)
    ar = "9:16" if (req.aspectRatio or "").strip() == "9:16" else "16:9"
    edge_voice = _KOKORO_TO_EDGE_VOICE.get(req.voice, req.voice if "Neural" in (req.voice or "") else "en-US-AndrewNeural")
    mins = max(1, min(3, round((req.target_seconds or 60) / 60)))

    if log_cb:
        log_cb(f"Generating script & storyboard via {eng}...", 15)
    plan = _run_module3_script(
        ScriptReq(
            context=req.angle or "Explainer",
            topic=req.topic,
            gap_angle=req.angle or "",
            target_minutes=mins,
            source_notes=req.content or "",
        ),
        x_user_token=token,
    )
    actual_slug = plan.get("slug") or slug
    scenes = plan.get("scenes") or []

    if log_cb:
        log_cb(f"Synthesizing synced voiceover ({edge_voice})...", 35)
    _run_module5_voiceover(
        VoiceReq(slug=actual_slug, voice=edge_voice, scenes=scenes),
        x_user_token=token,
    )

    if eng != "hyperframes":
        if log_cb:
            log_cb(f"Rendering {len(scenes)} scene visuals with {eng}...", 55)
        _run_module4_generate(
            GenerateVisualsReq(slug=actual_slug, renderEngine=eng, aspectRatio=ar, mode=eng),
            x_user_token=token,
        )

    if log_cb:
        log_cb(f"Mastering final {ar} video via {eng}...", 82)
    render_res = _run_module6_render(
        RenderReq(slug=actual_slug, renderEngine=eng, aspectRatio=ar, master_audio=True, use_bgm=True),
        x_user_token=token,
    )
    vurl = render_res.get("youtube_url") or render_res.get("reels_url") or ""
    out_file = os.path.join(PROJECTS_DIR, actual_slug, os.path.basename(vurl)) if vurl else ""
    dur = round(ffprobe_duration(out_file), 2) if out_file and os.path.exists(out_file) else float(render_res.get("duration") or 0)
    w, h = (1080, 1920) if ar == "9:16" else (1920, 1080)
    return {
        "slug": actual_slug,
        "topic": req.topic,
        "engine": eng,
        "theme": req.theme,
        "aspectRatio": ar,
        "width": w,
        "height": h,
        "voice": edge_voice,
        "duration": dur,
        "video_url": vurl,
        "stills": [],
        "verify": {"ok": True, "issues": []},
    }


@router.get("/api/simple-video/options")
def get_simple_video_options():
    return {
        "ready": os.path.exists(EXPLAINROO_BIN),
        "engines": ["explainroo", "comfyui_wan22", "hyperframes", "revideo", "inhouse_animated"],
        "formats": list(EXPLAINROO_FORMATS),
        "looks": list(EXPLAINROO_LOOKS),
        "languages": list(EXPLAINROO_LANGUAGES),
        "output_formats": list(EXPLAINROO_OUTPUT_FORMATS),
        "voices": list(EXPLAINROO_VOICES),
        "icon_count": len(explainroo_search_icons("", limit=2500)),
        "default_engine": "explainroo",
        "default_format": "narrated-explainer",
        "default_theme": "studio",
        "default_aspect": "16:9",
        "default_language": "en",
        "default_voice": "af_heart",
    }


@router.get("/api/simple-video/icons")
def search_simple_video_icons(q: str = "", limit: int = 48):
    icons = explainroo_search_icons(q, limit=max(1, min(120, int(limit or 48))))
    return {"query": q, "count": len(icons), "icons": icons}


@router.post("/api/simple-video/say")
def say_simple_video_voice(req: SimpleSayReq):
    sdir = os.path.join(SIMPLE_VIDEOS_DIR, "_voice_samples")
    os.makedirs(sdir, exist_ok=True)
    fname = f"{slugify(req.voice or 'af_heart')}_{uuid.uuid4().hex[:6]}.wav"
    out_wav = os.path.join(sdir, fname)
    try:
        explainroo_say_preview(req.text, voice=req.voice, speed=req.speed, out_wav=out_wav)
    except Exception as exc:
        raise HTTPException(500, f"Voice preview failed: {exc}")
    return {"ok": True, "audio_url": f"/simple-videos/_voice_samples/{fname}", "voice": req.voice}


@router.post("/api/simple-video/capture")
def capture_simple_video_site(req: SimpleCaptureReq):
    if not (req.url or "").strip().startswith(("http://", "https://")):
        raise HTTPException(400, "Valid http:// or https:// URL is required.")
    slug = slugify(req.slug or "site_capture")
    try:
        return explainroo_capture_site(slug=slug, url=req.url, mobile=req.mobile, name=req.name)
    except Exception as exc:
        raise HTTPException(500, f"Site capture failed: {exc}")


@router.post("/api/simple-video/cut/prepare")
async def prepare_simple_video_cut(file: UploadFile = File(...), language: str = Form(default="en")):
    cdir = os.path.join(SIMPLE_VIDEOS_DIR, "_cuts")
    os.makedirs(cdir, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex[:8]}_{os.path.basename(file.filename or 'clip.mp4')}"
    vid_path = os.path.join(cdir, safe_name)
    with open(vid_path, "wb") as f:
        f.write(await file.read())
    try:
        res = explainroo_cut_prepare(vid_path, language=language)
        return {"video_path": vid_path, "video_url": f"/simple-videos/_cuts/{safe_name}", **res}
    except Exception as exc:
        raise HTTPException(500, f"Transcript extraction failed: {exc}")


@router.post("/api/simple-video/cut/apply")
def apply_simple_video_cut(req: SimpleCutApplyReq):
    cdir = os.path.join(SIMPLE_VIDEOS_DIR, "_cuts")
    os.makedirs(cdir, exist_ok=True)
    out_name = f"{slugify(req.slug or 'trimmed')}_{uuid.uuid4().hex[:6]}.mp4"
    out_mp4 = os.path.join(cdir, out_name)
    try:
        explainroo_cut_apply(req.video_path, req.cut_md_text, out_mp4=out_mp4)
    except Exception as exc:
        raise HTTPException(500, f"Jump-cut render failed: {exc}")
    return {"ok": True, "video_url": f"/simple-videos/_cuts/{out_name}", "out_mp4": out_mp4}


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
    eng = (req.engine or "explainroo").strip().lower()
    try:
        if eng != "explainroo":
            res = _run_craft_engine_simple(req, slug=slug, token=x_user_token or "default")
        else:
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
                fmt=req.fmt,
                language=req.language,
                pace=req.pace,
                music=req.music,
                captions="auto" if req.captions else False,
                output_format=req.output_format,
                transparent=req.transparent,
                export_player=req.export_player,
            )
            res["engine"] = "explainroo"
    except Exception as exc:
        raise HTTPException(500, f"Video generation ({eng}) failed: {exc}")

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

    eng = (req.engine or "explainroo").strip().lower()
    with _SIMPLE_LOCK:
        _SIMPLE_RUNS[run_id] = {
            "run_id": run_id,
            "slug": slug,
            "topic": topic,
            "engine": eng,
            "status": "running",
            "progress_pct": 5,
            "stage": f"Queuing {eng} render pipeline...",
            "logs": [{"ts": time.strftime("%H:%M:%S"), "msg": f"Started Simple Video run #{run_id} for '{topic}' ({eng}, {req.theme}, {req.aspectRatio})"}],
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
            if eng != "explainroo":
                res = _run_craft_engine_simple(req, slug=slug, token=tok, log_cb=_on_log)
            else:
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
                    fmt=req.fmt,
                    language=req.language,
                    pace=req.pace,
                    music=req.music,
                    captions="auto" if req.captions else False,
                    output_format=req.output_format,
                    transparent=req.transparent,
                    export_player=req.export_player,
                )
                res["engine"] = "explainroo"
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
