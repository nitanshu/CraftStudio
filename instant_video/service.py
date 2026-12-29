"""Simple YouTube Video Automation Module powered by Explainroo (Zero-Key Local Engine)."""
import os
import threading
import time
import uuid
from typing import Any, Optional

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel

from core.cancel_registry import TaskCancelledError, cancel_task, clear_task, is_cancelled, register_task, set_current_task
from core.config import DATA_DIR, SIMPLE_VIDEOS_DIR, slugify
from core.db import get_activities, log_activity
from engines.explainer3d import (
    generate_explainer3d_instant_video,
    is_explainer3d_ready,
    list_explainer3d_stations,
    list_explainer3d_styles,
    render_explainer3d_style_demo,
)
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
from engines.explainroo.adapter import EXPLAINROO_BIN, EXPLAINROO_VOICES_BY_LANG, list_explainroo_samples, resolve_explainroo_voice

router = APIRouter(tags=["simple_video"])

_SIMPLE_RUNS: dict[str, dict[str, Any]] = {}
_SIMPLE_LOCK = threading.Lock()


class SimplePreviewReq(BaseModel):
    topic: str
    content: str = ""
    angle: str = ""
    language: str = "en"
    target_seconds: int = 60


class SimpleSuggestAngleReq(BaseModel):
    topic: str
    language: str = "en"


class SimpleGenerateReq(BaseModel):
    topic: str
    content: str = ""
    angle: str = ""
    engine: str = "explainroo"
    style_id: str = ""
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
    channel_project_id: Optional[int] = None


class SimpleSayReq(BaseModel):
    text: str = "Hello! Welcome to Explainroo inside CraftStudio."
    voice: str = "af_heart"
    language: str = "en"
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


class SimpleRetryReq(BaseModel):
    voice: Optional[str] = None
    language: Optional[str] = None
    quality: Optional[str] = None
    custom_script_md: Optional[str] = None
    custom_scenes_js: Optional[str] = None


_SIMPLE_RUNS_FILE = os.path.join(DATA_DIR, "simple_runs.json")
_EXPLAINROO_STEP_LABELS = (
    "01 Init Project",
    "02 Script & Scenes",
    "03 Voice & Timing",
    "04 Layout & Stills",
    "05 Render Video",
    "06 Verify Output",
)
_CRAFT_STEP_LABELS = (
    "01 Script & Storyboard",
    "02 Voiceover Sync",
    "03 Scene Visuals",
    "04 Master & Export",
)
_EXPLAINER3D_STEP_LABELS = (
    "01 Select 3D Style & Author",
    "02 Readcheck Dual QA",
    "03 Render 3D WebGL + Audio",
    "04 Verify Output",
)


def _init_steps(eng: str) -> list[dict[str, Any]]:
    if eng == "explainroo":
        labels = _EXPLAINROO_STEP_LABELS
    elif eng == "explainer3d":
        labels = _EXPLAINER3D_STEP_LABELS
    else:
        labels = _CRAFT_STEP_LABELS
    return [{"id": idx + 1, "label": lbl, "status": "pending"} for idx, lbl in enumerate(labels)]


def _persist_simple_runs() -> None:
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        # Keep most recent 40 runs
        items = list(_SIMPLE_RUNS.items())[-40:]
        with open(_SIMPLE_RUNS_FILE, "w") as f:
            json.dump(dict(items), f, indent=2)
    except Exception:
        pass


def _load_simple_runs() -> None:
    if not os.path.exists(_SIMPLE_RUNS_FILE):
        return
    try:
        with open(_SIMPLE_RUNS_FILE) as f:
            data = json.load(f)
        if isinstance(data, dict):
            _SIMPLE_RUNS.update(data)
    except Exception:
        pass


def remove_simple_runs_for_slug(slug: str) -> int:
    """Remove any tracked Instant Video runs belonging to a discarded project slug."""
    clean = (slug or "").strip()
    if not clean:
        return 0
    to_del = [rid for rid, run in _SIMPLE_RUNS.items() if isinstance(run, dict) and (run.get("slug") == clean)]
    for rid in to_del:
        cancel_task(f"simple:{rid}")
        _SIMPLE_RUNS.pop(rid, None)
    if to_del:
        _persist_simple_runs()
    return len(to_del)


_load_simple_runs()


_KOKORO_TO_EDGE_VOICE = {
    "af_heart": "en-US-AriaNeural",
    "af_bella": "en-US-AriaNeural",
    "af_nova": "en-US-JennyNeural",
    "bf_emma": "en-GB-SoniaNeural",
    "am_michael": "en-US-AndrewNeural",
    "am_fenrir": "en-US-ChristopherNeural",
    "bm_george": "en-GB-RyanNeural",
    "hf_alpha": "hi-IN-SwaraNeural",
    "hf_beta": "hi-IN-SwaraNeural",
    "hm_omega": "hi-IN-MadhurNeural",
    "hm_psi": "hi-IN-MadhurNeural",
}


def _run_craft_engine_simple(
    req: SimpleGenerateReq,
    slug: str,
    token: str,
    log_cb=None,
    start_step: int = 1,
    step_cb=None,
) -> dict[str, Any]:
    """Run CraftStudio 4-stage pipeline for non-Explainroo engines inside Simple YouTube Video."""
    import json as _json
    from core.config import PROJECTS_DIR, ffprobe_duration
    from core.schemas import GenerateVisualsReq, RenderReq, ScriptReq, VoiceReq
    from engines import normalize_render_engine
    from scripts_and_prompts.script_generator import _run_module3_script
    from visual_engines.scene_visuals import _run_module4_generate
    from voiceover.tts_sync import _run_module5_voiceover
    from visual_engines.video_renderer import _run_module6_render

    def _step(idx: int, label: str) -> None:
        if step_cb is not None:
            try:
                step_cb(idx, label)
            except Exception:
                pass

    eng = normalize_render_engine(req.engine)
    ar = "9:16" if (req.aspectRatio or "").strip() == "9:16" else "16:9"
    eff_lang = "hi" if str(getattr(req, "language", "en") or "en").strip().lower().startswith("hi") else "en"
    raw_voice = (req.voice or "").strip()
    mapped_voice = _KOKORO_TO_EDGE_VOICE.get(raw_voice, raw_voice if "Neural" in raw_voice else "en-US-AndrewNeural")
    if eff_lang == "hi" and not mapped_voice.startswith("hi-"):
        wants_male = raw_voice.startswith(("am_", "bm_", "hm_"))
        edge_voice = "hi-IN-MadhurNeural" if wants_male else "hi-IN-SwaraNeural"
    else:
        edge_voice = mapped_voice
    mins = max(1, min(3, round((req.target_seconds or 60) / 60)))
    resume_from = max(1, int(start_step or 1))
    pdir = os.path.join(PROJECTS_DIR, slug)
    plan_path = os.path.join(pdir, "plan.json")

    _step(1, "Script & Storyboard")
    if resume_from > 1 and os.path.exists(plan_path):
        with open(plan_path) as f:
            plan = _json.load(f)
        if log_cb:
            log_cb(f"Reusing saved script & storyboard ({len(plan.get('scenes') or [])} scenes)...", 20)
    else:
        if log_cb:
            log_cb(f"Generating script & storyboard ({eff_lang.upper()}) via {eng}...", 15)
        is_paper_theme = (req.theme or "").strip().lower() == "paper"
        tpl_id = "paper_drawn_sketch" if is_paper_theme else ("obsidian_technical_blueprint" if eng == "hyperframes" else "")
        s_mode = "paper_sketch" if is_paper_theme else ""
        plan = _run_module3_script(
            ScriptReq(
                context=req.angle or "Explainer",
                topic=req.topic,
                gap_angle=req.angle or "",
                target_minutes=mins,
                source_notes=req.content or "",
                language=eff_lang,
                engine=eng,
                aspect_ratio=ar,
                voice=edge_voice,
                template_id=tpl_id,
                story_mode=s_mode,
            ),
            x_user_token=token,
        )
    actual_slug = plan.get("slug") or slug
    scenes = plan.get("scenes") or []
    actual_pdir = os.path.join(PROJECTS_DIR, actual_slug)

    _step(2, "Voiceover Sync")
    audio_ready = all(
        os.path.exists(os.path.join(actual_pdir, "audio", f"seg_{i}.mp3"))
        for i in range(len(scenes))
    ) if scenes else False
    if resume_from > 2 and audio_ready:
        if log_cb:
            log_cb("Reusing synthesized voiceover tracks from checkpoint...", 45)
    else:
        if log_cb:
            log_cb(f"Synthesizing synced voiceover ({edge_voice})...", 35)
        _run_module5_voiceover(
            VoiceReq(slug=actual_slug, voice=edge_voice, scenes=scenes),
            x_user_token=token,
        )

    _step(3, "Scene Visuals")
    if eng != "hyperframes":
        clips_ready = all(
            os.path.exists(os.path.join(actual_pdir, "clips", sc.get("clip", f"{i+1}.mp4")))
            for i, sc in enumerate(scenes)
        ) if scenes else False
        if resume_from > 3 and clips_ready and plan.get("clips_engine") == eng:
            if log_cb:
                log_cb(f"Reusing {len(scenes)} {eng} scene clips from checkpoint...", 75)
        else:
            if log_cb:
                log_cb(f"Rendering {len(scenes)} scene visuals with {eng}...", 55)
            _run_module4_generate(
                GenerateVisualsReq(slug=actual_slug, renderEngine=eng, aspectRatio=ar, mode=eng),
                x_user_token=token,
            )

    _step(4, "Master & Export")
    if log_cb:
        log_cb(f"Mastering final {ar} video via {eng}...", 82)
    render_res = _run_module6_render(
        RenderReq(slug=actual_slug, renderEngine=eng, aspectRatio=ar, master_audio=True, use_bgm=True),
        x_user_token=token,
    )
    vurl = (
        render_res.get("video_16x9")
        or render_res.get("video_9x16")
        or render_res.get("youtube_url")
        or render_res.get("reels_url")
        or ""
    )
    out_file = os.path.join(PROJECTS_DIR, actual_slug, os.path.basename(vurl)) if vurl else ""
    dur = round(ffprobe_duration(out_file), 2) if out_file and os.path.exists(out_file) else float(render_res.get("duration") or 0)
    w, h = (1080, 1920) if ar == "9:16" else (1920, 1080)
    scene_prompts = [
        {
            "id": sc.get("id") or i + 1,
            "title": sc.get("scene_title") or f"Scene {i + 1}",
            "duration_sec": sc.get("duration_sec") or 10,
            "prompt": sc.get("visual_prompt") or "",
        }
        for i, sc in enumerate(plan.get("scenes") or [])
    ]
    return {
        "slug": actual_slug,
        "topic": req.topic,
        "angle": req.angle,
        "target_seconds": req.target_seconds,
        "engine": eng,
        "theme": req.theme,
        "aspectRatio": ar,
        "width": w,
        "height": h,
        "voice": edge_voice,
        "duration": dur,
        "video_url": vurl,
        "youtube_description": plan.get("youtube_description") or "",
        "scene_prompts": scene_prompts,
        "stills": [],
        "verify": {"ok": True, "issues": []},
    }


@router.get("/api/simple-video/options")
def get_simple_video_options():
    styles_3d = list_explainer3d_styles()
    return {
        "ready": os.path.exists(EXPLAINROO_BIN),
        "explainer3d_ready": is_explainer3d_ready(),
        "explainer3d_styles_count": len(styles_3d),
        "explainer3d_stations": list_explainer3d_stations(),
        "engines": ["explainroo", "explainer3d", "comfyui_wan22", "hyperframes", "revideo", "inhouse_animated"],
        "formats": list(EXPLAINROO_FORMATS),
        "looks": list(EXPLAINROO_LOOKS),
        "languages": list(EXPLAINROO_LANGUAGES),
        "output_formats": list(EXPLAINROO_OUTPUT_FORMATS),
        "voices": list(EXPLAINROO_VOICES),
        "voices_by_language": {k: list(v) for k, v in EXPLAINROO_VOICES_BY_LANG.items()},
        "icon_count": len(explainroo_search_icons("", limit=2500)),
        "default_engine": "explainroo",
        "default_format": "narrated-explainer",
        "default_theme": "studio",
        "default_aspect": "16:9",
        "default_language": "en",
        "default_voice": "af_heart",
    }


@router.get("/api/explainer3d/styles")
def get_explainer3d_styles(q: str = "", station: str = "", limit: int = 200):
    """Return the 133 doorlessai/explainer-video Three.js channel styles with optional search & station filter."""
    styles = list_explainer3d_styles()
    st_filter = (station or "").strip().lower()
    if st_filter and st_filter != "all":
        styles = [s for s in styles if (s.get("station") or "").lower() == st_filter]
    query = (q or "").strip().lower()
    if query:
        styles = [
            s for s in styles
            if query in " ".join([
                s.get("id", ""),
                s.get("title", ""),
                s.get("tagline", ""),
                s.get("station_title", ""),
                s.get("benchmark_channel", ""),
                s.get("benchmark_handle", ""),
                " ".join(s.get("best_for") or []),
            ]).lower()
        ]
    max_n = max(1, min(200, int(limit or 200)))
    return {
        "ready": is_explainer3d_ready(),
        "total": len(list_explainer3d_styles()),
        "count": len(styles[:max_n]),
        "stations": list_explainer3d_stations(),
        "styles": styles[:max_n],
    }


class Explainer3DDemoReq(BaseModel):
    style_id: str
    aspectRatio: str = "16:9"


@router.post("/api/explainer3d/render-demo")
def api_render_explainer3d_demo(req: Explainer3DDemoReq):
    """Render (or return cached) 1080p MP4 preview for one of the 133 Three.js channel styles."""
    sid = (req.style_id or "").strip()
    if not sid:
        raise HTTPException(400, "style_id is required")
    ar = "9:16" if req.aspectRatio == "9:16" else "16:9"
    demo_dir = os.path.join(SIMPLE_VIDEOS_DIR, "_explainer3d_demos")
    os.makedirs(demo_dir, exist_ok=True)
    fname = f"{sid}_{ar.replace(':', 'x')}.mp4"
    out_mp4 = os.path.join(demo_dir, fname)
    if not (os.path.exists(out_mp4) and os.path.getsize(out_mp4) > 1000):
        try:
            render_explainer3d_style_demo(sid, out_mp4, aspect_ratio=ar)
        except Exception as exc:
            raise HTTPException(500, f"Demo render failed: {exc}")
    return {"ok": True, "style_id": sid, "aspectRatio": ar, "demo_url": f"/simple-videos/_explainer3d_demos/{fname}"}


class Explainer3DRecommendReq(BaseModel):
    topic: str
    angle: str = ""
    limit: int = 4


@router.post("/api/explainer3d/recommend")
def api_recommend_explainer3d_styles(req: Explainer3DRecommendReq):
    """Recommend top matching Three.js 3D styles from the 133-style catalog for a topic."""
    from engines.explainer3d.catalog import recommend_styles_for_topic

    q = (req.topic or "").strip()
    if not q:
        raise HTTPException(400, "topic is required")
    recs = recommend_styles_for_topic(q, req.angle or "", limit=req.limit or 4)
    return {"ok": True, "topic": q, "styles": recs}


@router.get("/api/simple-video/icons")
def search_simple_video_icons(q: str = "", limit: int = 48):
    icons = explainroo_search_icons(q, limit=max(1, min(120, int(limit or 48))))
    return {"query": q, "count": len(icons), "icons": icons}


@router.post("/api/simple-video/say")
def say_simple_video_voice(req: SimpleSayReq):
    sdir = os.path.join(SIMPLE_VIDEOS_DIR, "_voice_samples")
    os.makedirs(sdir, exist_ok=True)
    v = resolve_explainroo_voice(req.language, req.voice)
    fname = f"{slugify(v)}_{uuid.uuid4().hex[:6]}.wav"
    out_wav = os.path.join(sdir, fname)
    try:
        explainroo_say_preview(req.text, voice=v, speed=req.speed, out_wav=out_wav, language=req.language)
    except Exception as exc:
        raise HTTPException(500, f"Voice preview failed: {exc}")
    return {"ok": True, "audio_url": f"/simple-videos/_voice_samples/{fname}", "voice": v, "language": req.language}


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
        language=req.language,
    )
    return {
        "slug": slugify(topic),
        "topic": topic,
        "angle": req.angle,
        "target_seconds": req.target_seconds,
        "youtube_description": built.get("youtube_description") or "",
        "scene_prompts": built.get("scene_prompts") or [],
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
        if eng == "explainer3d":
            res = generate_explainer3d_instant_video(
                slug=slug,
                topic=topic,
                angle=req.angle,
                raw_content=req.content,
                style_id=req.style_id or None,
                aspect_ratio=req.aspectRatio,
                language=req.language,
                target_seconds=req.target_seconds,
                token=x_user_token,
            )
        elif eng != "explainroo":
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
        f"generate_{eng}",
        topic_or_context=topic,
        slug=slug,
        payload=res,
    )
    return res


def _launch_simple_worker(run_id: str, req: SimpleGenerateReq, slug: str, tok: str, start_step: int = 1) -> None:
    eng = (req.engine or "explainroo").strip().lower()
    topic = (req.topic or "").strip()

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

    def _on_step(step_idx: int, step_name: str) -> None:
        with _SIMPLE_LOCK:
            run = _SIMPLE_RUNS.get(run_id)
            if not run or run.get("status") == "cancelled":
                return
            run["current_step"] = int(step_idx)
            run["current_step_name"] = step_name
            for st in run.get("steps") or []:
                sid = int(st.get("id") or 0)
                if sid < step_idx:
                    st["status"] = "done"
                elif sid == step_idx:
                    st["status"] = "running"
            _persist_simple_runs()

    def _worker() -> None:
        tkey = f"simple:{run_id}"
        register_task(tkey)
        set_current_task(tkey)
        try:
            if eng == "explainer3d":
                def _e3d_prog(s_idx: int, s_name: str, s_msg: str, pct: int):
                    _on_step(s_idx + 1, s_name)
                    _on_log(s_msg, pct)

                res = generate_explainer3d_instant_video(
                    slug=slug,
                    topic=topic,
                    angle=req.angle,
                    raw_content=req.content,
                    style_id=req.style_id or None,
                    aspect_ratio=req.aspectRatio,
                    language=req.language,
                    target_seconds=req.target_seconds,
                    progress_cb=_e3d_prog,
                    token=tok,
                )
            elif eng != "explainroo":
                res = _run_craft_engine_simple(req, slug=slug, token=tok, log_cb=_on_log, start_step=start_step, step_cb=_on_step)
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
                    start_step=start_step,
                    step_cb=_on_step,
                )
                res["engine"] = "explainroo"
            if is_cancelled(tkey):
                raise TaskCancelledError("Simple Video generation cancelled by user.")
            log_activity(
                tok,
                "module_simple_video",
                f"generate_{eng}",
                topic_or_context=topic,
                slug=slug,
                payload=res,
            )
            if getattr(req, "channel_project_id", None):
                try:
                    from core.db import link_video_to_channel_project
                    link_video_to_channel_project(
                        tok,
                        int(req.channel_project_id),
                        slug,
                        title=res.get("topic") or topic,
                        video_url=res.get("video_url") or "",
                        engine=res.get("engine") or eng,
                        settings={
                            "aspect_ratio": res.get("aspectRatio") or req.aspectRatio,
                            "engine": res.get("engine") or eng,
                            "template_id": "instant_video_sketch_studio",
                            "camera_fov": "2D Canvas Sketch Stage",
                            "story_mode": "tech",
                            "voice": res.get("voice") or req.voice,
                            "voice_style": f"{req.theme} · {req.pace}x · {req.fmt}",
                        },
                    )
                except Exception:
                    pass
            with _SIMPLE_LOCK:
                run = _SIMPLE_RUNS.get(run_id)
                if run and run.get("status") != "cancelled":
                    run["status"] = "done"
                    run["progress_pct"] = 100
                    run["failed_step"] = None
                    run["failed_step_name"] = ""
                    for st in run.get("steps") or []:
                        st["status"] = "done"
                    run["stage"] = f"Ready — {res['aspectRatio']} rendered ({res.get('duration', 0)}s)"
                    run["result"] = res
                    run["logs"].append({"ts": time.strftime("%H:%M:%S"), "msg": f"✅ Saved output to {res['video_url']}"})
                    _persist_simple_runs()
        except TaskCancelledError:
            with _SIMPLE_LOCK:
                run = _SIMPLE_RUNS.get(run_id)
                if run:
                    cur_step = int(run.get("current_step") or 1)
                    run["status"] = "cancelled"
                    run["failed_step"] = cur_step
                    run["failed_step_name"] = run.get("current_step_name") or f"Step {cur_step}"
                    for st in run.get("steps") or []:
                        if int(st.get("id") or 0) == cur_step:
                            st["status"] = "cancelled"
                    run["stage"] = f"Stopped by user at Step {cur_step}"
                    run["logs"].append({"ts": time.strftime("%H:%M:%S"), "msg": f"⏹ Generation stopped by user at Step {cur_step}."})
                    _persist_simple_runs()
        except Exception as exc:
            with _SIMPLE_LOCK:
                run = _SIMPLE_RUNS.get(run_id)
                if run:
                    cur_step = int(run.get("current_step") or 1)
                    if run.get("status") == "cancelled" or is_cancelled(tkey):
                        run["status"] = "cancelled"
                        run["failed_step"] = cur_step
                        run["failed_step_name"] = run.get("current_step_name") or f"Step {cur_step}"
                        run["stage"] = f"Stopped by user at Step {cur_step}"
                    else:
                        run["status"] = "error"
                        run["failed_step"] = cur_step
                        run["failed_step_name"] = run.get("current_step_name") or f"Step {cur_step}"
                        for st in run.get("steps") or []:
                            if int(st.get("id") or 0) == cur_step:
                                st["status"] = "failed"
                        run["stage"] = f"Failed at Step {cur_step} ({run['failed_step_name']}): {exc}"
                        run["error"] = str(exc)
                        run["logs"].append({"ts": time.strftime("%H:%M:%S"), "msg": f"❌ Error at Step {cur_step} ({run['failed_step_name']}): {exc}"})
                    _persist_simple_runs()
        finally:
            set_current_task(None)
            clear_task(tkey)

    threading.Thread(target=_worker, daemon=True).start()


@router.post("/api/simple-video/start")
def start_simple_video_run(req: SimpleGenerateReq, x_user_token: Optional[str] = Header(default="default")):
    topic = (req.topic or "").strip()
    if not topic:
        raise HTTPException(400, "Topic is required.")
    slug = (req.slug or "").strip() or slugify(topic)
    run_id = uuid.uuid4().hex[:10]
    tok = x_user_token or "default"

    eng = (req.engine or "explainroo").strip().lower()
    req_dump = req.model_dump()
    req_dump["slug"] = slug
    with _SIMPLE_LOCK:
        _SIMPLE_RUNS[run_id] = {
            "run_id": run_id,
            "slug": slug,
            "topic": topic,
            "engine": eng,
            "token": tok,
            "request": req_dump,
            "status": "running",
            "progress_pct": 5,
            "current_step": 1,
            "current_step_name": "Init Project" if eng == "explainroo" else "Script & Storyboard",
            "failed_step": None,
            "failed_step_name": "",
            "steps": _init_steps(eng),
            "stage": f"Queuing {eng} render pipeline...",
            "logs": [{"ts": time.strftime("%H:%M:%S"), "msg": f"Started Simple Video run #{run_id} for '{topic}' ({eng}, {req.theme}, {req.aspectRatio})"}],
            "result": None,
            "error": None,
        }
        _persist_simple_runs()

    _launch_simple_worker(run_id, req, slug=slug, tok=tok, start_step=1)
    return {"run_id": run_id, "slug": slug, "topic": topic, "status": "running"}


@router.post("/api/simple-video/run/{run_id}/retry")
def retry_simple_video_run(
    run_id: str,
    overrides: Optional[SimpleRetryReq] = None,
    x_user_token: Optional[str] = Header(default="default"),
):
    """Resume a failed or cancelled Simple Video / Explainroo run from its failed step."""
    with _SIMPLE_LOCK:
        run = _SIMPLE_RUNS.get(run_id)
        if not run:
            raise HTTPException(404, "Simple video run not found.")
        if run.get("status") == "running":
            raise HTTPException(409, "Run is already active.")
        req_dict = dict(run.get("request") or {})
        if not req_dict.get("topic"):
            raise HTTPException(400, "Saved request payload missing; start a fresh run instead.")
        if overrides is not None:
            for k, v in overrides.model_dump(exclude_none=True).items():
                req_dict[k] = v
        req_obj = SimpleGenerateReq(**req_dict)
        slug = run.get("slug") or slugify(req_obj.topic)
        tok = x_user_token or run.get("token") or "default"
        resume_step = max(1, int(run.get("failed_step") or run.get("current_step") or 1))
        resume_name = run.get("failed_step_name") or run.get("current_step_name") or f"Step {resume_step}"
        run["request"] = req_obj.model_dump()
        run["status"] = "running"
        run["error"] = None
        run["failed_step"] = None
        run["failed_step_name"] = ""
        run["current_step"] = resume_step
        run["current_step_name"] = resume_name
        steps = run.get("steps") or _init_steps((req_obj.engine or "explainroo").strip().lower())
        for st in steps:
            sid = int(st.get("id") or 0)
            if sid < resume_step:
                st["status"] = "done"
            elif sid == resume_step:
                st["status"] = "running"
            else:
                st["status"] = "pending"
        run["steps"] = steps
        run["stage"] = f"Retrying from Step {resume_step} ({resume_name})..."
        run["progress_pct"] = max(5, min(85, int((resume_step - 1) * 15)))
        run["logs"].append({"ts": time.strftime("%H:%M:%S"), "msg": f"↻ Retrying run #{run_id} from Step {resume_step} ({resume_name})..."})
        _persist_simple_runs()

    _launch_simple_worker(run_id, req_obj, slug=slug, tok=tok, start_step=resume_step)
    return {"ok": True, "run_id": run_id, "slug": slug, "status": "running", "resume_step": resume_step, "resume_step_name": resume_name}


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
            cur_step = int(run.get("current_step") or 1)
            run["status"] = "cancelled"
            run["failed_step"] = cur_step
            run["failed_step_name"] = run.get("current_step_name") or f"Step {cur_step}"
            for st in run.get("steps") or []:
                if int(st.get("id") or 0) == cur_step:
                    st["status"] = "cancelled"
            run["stage"] = f"Stopped by user at Step {cur_step}"
            run["logs"].append({"ts": time.strftime("%H:%M:%S"), "msg": f"⏹ Generation cancelled by user at Step {cur_step}."})
            _persist_simple_runs()
    c_res = cancel_task(f"simple:{run_id}")
    return {"ok": True, "run_id": run_id, "status": "cancelled", **c_res}


def _simple_media_exists(url: str) -> bool:
    """Verify that a saved /simple-videos/ or /projects/ MP4 exists and is non-empty on disk."""
    from core.config import PROJECTS_DIR

    u = (url or "").strip().split("?", 1)[0]
    if u.startswith("/simple-videos/"):
        rel = u[len("/simple-videos/"):].lstrip("/")
        fpath = os.path.join(SIMPLE_VIDEOS_DIR, rel)
    elif u.startswith("/projects/"):
        rel = u[len("/projects/"):].lstrip("/")
        fpath = os.path.join(PROJECTS_DIR, rel)
    else:
        return False
    return os.path.isfile(fpath) and os.path.getsize(fpath) > 0


def _simple_media_mtime(url: str) -> float:
    from core.config import PROJECTS_DIR

    u = (url or "").strip().split("?", 1)[0]
    if u.startswith("/simple-videos/"):
        fpath = os.path.join(SIMPLE_VIDEOS_DIR, u[len("/simple-videos/"):].lstrip("/"))
    elif u.startswith("/projects/"):
        fpath = os.path.join(PROJECTS_DIR, u[len("/projects/"):].lstrip("/"))
    else:
        return 0.0
    try:
        return os.path.getmtime(fpath) if os.path.isfile(fpath) else 0.0
    except Exception:
        return 0.0


def _attach_simple_project_files(item: dict) -> dict:
    slug = (item.get("slug") or "").strip()
    if slug:
        proj_dir = os.path.join(SIMPLE_VIDEOS_DIR, slug, "explainroo_proj")
        s_md = os.path.join(proj_dir, "script.md")
        sc_js = os.path.join(proj_dir, "scenes.js")
        if os.path.exists(s_md):
            try:
                item["script_md"] = open(s_md).read()
            except Exception:
                pass
        if os.path.exists(sc_js):
            try:
                item["scenes_js"] = open(sc_js).read()
            except Exception:
                pass
    if item.get("cover_url") and not _simple_media_exists(item.get("cover_url") or ""):
        item["cover_url"] = ""
    return item


@router.post("/api/simple-video/suggest-angle")
def suggest_simple_video_angles(req: SimpleSuggestAngleReq, x_user_token: Optional[str] = Header(default="default")):
    """Generate 3 crisp Hook Angle / Focus options & starter key points for Instant Video."""
    import json as _json
    from core.llm import call_llm

    topic = (req.topic or "").strip()
    if not topic:
        raise HTTPException(400, "Enter a video topic first to get hook & focus suggestions.")

    prompt = f"""Suggest 3 distinct, high-retention video angles & focus notes for a short Instant Video on: "{topic}".
Return STRICT JSON:
{{
  "suggestions": [
    {{
      "label": "Short 2-4 word pill label",
      "hook_angle": "Focused 1-line hook angle / target viewer promise",
      "key_points": "2-3 concise factual sentences or bullets to feed script generation"
    }}
  ]
}}"""
    parsed = None
    raw = call_llm(prompt, json_mode=True, token=x_user_token)
    if raw:
        try:
            data = _json.loads(raw)
            if isinstance(data, dict) and isinstance(data.get("suggestions"), list):
                parsed = []
                for s in data["suggestions"]:
                    if not isinstance(s, dict) or not (s.get("hook_angle") or "").strip():
                        continue
                    kp = s.get("key_points")
                    kp_str = "\n".join(str(x).strip() for x in kp if str(x).strip()) if isinstance(kp, list) else str(kp or "").strip()
                    parsed.append({
                        "label": str(s.get("label") or "Angle").strip()[:36],
                        "hook_angle": str(s.get("hook_angle") or "").strip(),
                        "key_points": kp_str,
                    })
                parsed = parsed[:3] or None
        except Exception:
            parsed = None

    if not parsed:
        parsed = [
            {
                "label": "First-Principles Visual",
                "hook_angle": f"Visual step-by-step mental model of {topic} in 60 seconds",
                "key_points": (
                    f"1. Why traditional approaches struggle before {topic}.\n"
                    f"2. Core architecture & step-by-step data flow inside {topic}.\n"
                    f"3. Real-world production trade-offs and when to use {topic}."
                ),
            },
            {
                "label": "Problem → Breakthrough",
                "hook_angle": f"The exact bottleneck that forced engineers to invent {topic}",
                "key_points": (
                    f"Start with the failure scenario without {topic}. Show how {topic} solves it cleanly "
                    f"with concrete components, then highlight scale and reliability wins."
                ),
            },
            {
                "label": "Beginner & Interview Prep",
                "hook_angle": f"Crystal-clear breakdown of {topic} for interviews & daily engineering",
                "key_points": (
                    f"Define {topic} simply, walk through 3 key moving parts visually, and close with a "
                    f"memorable rule of thumb."
                ),
            },
        ]

    return {"ok": True, "topic": topic, "suggestions": parsed}


@router.get("/api/simple-video/history")
def simple_video_history(
    x_user_token: Optional[str] = Header(default="default"),
    engine: Optional[str] = None,
    limit: int = 3,
):
    acts = get_activities(x_user_token or "default", limit=50, module="module_simple_video")
    items = []
    seen_urls: set[str] = set()
    want_engine = (engine or "").strip().lower()
    for a in acts:
        pl = dict(a.get("payload") or {})
        if not pl.get("slug"):
            pl["slug"] = a.get("slug") or ""
        vurl = pl.get("video_url") or ""
        if not vurl or vurl in seen_urls or "_backup" in vurl:
            continue
        if not _simple_media_exists(vurl):
            continue
        if "_explainer3d_" in vurl and not pl.get("engine"):
            pl["engine"] = "explainer3d"
        if want_engine and (pl.get("engine") or "explainroo").lower() != want_engine:
            continue
        seen_urls.add(vurl)
        items.append(_attach_simple_project_files(pl))

    # Surface locally rendered Instant Video / Explainer3D MP4s inside simple_videos/* (only non-backup files that exist)
    if os.path.isdir(SIMPLE_VIDEOS_DIR):
        import json as _json
        for sdir in sorted(os.listdir(SIMPLE_VIDEOS_DIR), reverse=True):
            full_sdir = os.path.join(SIMPLE_VIDEOS_DIR, sdir)
            if not os.path.isdir(full_sdir) or sdir.startswith("_"):
                continue
            meta_file = os.path.join(full_sdir, "explainer3d_proj", "meta.json")
            meta_disk: dict = {}
            if os.path.exists(meta_file):
                try:
                    meta_disk = _json.load(open(meta_file, encoding="utf-8")) or {}
                except Exception:
                    meta_disk = {}
            for fn in sorted(os.listdir(full_sdir)):
                is_3d = "_explainer3d_" in fn and fn.endswith(".mp4")
                is_2d = "_explainroo_" in fn and fn.endswith(".mp4")
                if (is_3d or is_2d) and "_backup" not in fn:
                    detected_eng = "explainer3d" if is_3d else "explainroo"
                    if want_engine and detected_eng != want_engine:
                        continue
                    vurl = f"/simple-videos/{sdir}/{fn}"
                    if vurl in seen_urls or not _simple_media_exists(vurl):
                        continue
                    seen_urls.add(vurl)
                    base = fn[:-4]
                    ar = "9:16" if "_9x16.mp4" in fn else "16:9"
                    cov = f"/simple-videos/{sdir}/{base}.cover.jpg" if os.path.exists(os.path.join(full_sdir, f"{base}.cover.jpg")) else ""
                    srt = f"/simple-videos/{sdir}/{base}.srt" if os.path.exists(os.path.join(full_sdir, f"{base}.srt")) else ""
                    chap = f"/simple-videos/{sdir}/{base}.chapters.txt" if os.path.exists(os.path.join(full_sdir, f"{base}.chapters.txt")) else ""
                    rev_dir = os.path.join(full_sdir, "review")
                    rev_frames = []
                    if os.path.isdir(rev_dir):
                        rev_frames = [
                            f"/simple-videos/{sdir}/review/{rf}"
                            for rf in sorted(os.listdir(rev_dir))
                            if rf.endswith((".png", ".jpg", ".webp"))
                        ][:6]
                    entry = {
                        "slug": sdir,
                        "engine": detected_eng,
                        "topic": meta_disk.get("topic") or sdir.replace("_", " ").title(),
                        "angle": meta_disk.get("angle") or "",
                        "style_id": meta_disk.get("style_id") or "",
                        "style_title": meta_disk.get("style_title") or ("Explainer3D" if is_3d else ""),
                        "theme": meta_disk.get("theme") or "studio",
                        "aspectRatio": meta_disk.get("aspectRatio") or ar,
                        "voice": meta_disk.get("voice") or "af_heart",
                        "duration": meta_disk.get("duration") or 0,
                        "video_url": vurl,
                        "cover_url": cov,
                        "srt_url": srt,
                        "chapters_url": chap,
                        "video_review": meta_disk.get("video_review") or ({"frames": rev_frames} if rev_frames else None),
                    }
                    items.append(_attach_simple_project_files(entry))

    items.sort(key=lambda x: _simple_media_mtime(x.get("video_url") or ""), reverse=True)
    max_items = max(1, min(20, int(limit or 3)))
    items = items[:max_items]

    real_samples = [
        sp for sp in list_explainroo_samples()
        if sp.get("rendered") and sp.get("video_url") and _simple_media_exists(sp.get("video_url"))
    ][:3]
    return {"items": items, "samples": real_samples}
