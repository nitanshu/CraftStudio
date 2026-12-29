"""Aspect Ratio Converter tool: 9:16 / 16:9 / 1:1 re-framing into /projects/ratio_converter/."""
import os
import subprocess
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel

from core.config import PROJECTS_DIR, STATIC_DIR, ffprobe_duration
from core.db import log_activity, upsert_project_state
from core.media_accel import detect_video_encoder
from tools.auto_captioner import save_upload_temp

router = APIRouter(tags=["tools"])

RATIO_CONVERTER_DIR = os.path.join(PROJECTS_DIR, "ratio_converter")
os.makedirs(RATIO_CONVERTER_DIR, exist_ok=True)

ASPECT_SPECS = {
    "9:16": (1080, 1920, "vertical_9x16"),
    "16:9": (1920, 1080, "horizontal_16x9"),
    "1:1": (1080, 1080, "square_1x1"),
}


class ConvertSourceReq(BaseModel):
    source_url: str = ""
    source_slug: str = ""
    title: str = ""
    target_ar: str = "9:16"
    fit_mode: str = "blur_bg"


class RebuildRatioReq(BaseModel):
    source_slug: str = ""
    youtube_url: str = ""
    title: str = ""
    target_ar: str = "9:16"
    engine: str = "hyperframes"
    voice: str = "en-US-AndrewNeural"
    thumbnail_url: str = ""


def _resolve_local_source_path(source_url: str = "", source_slug: str = "") -> str:
    """Resolve a safe local MP4 path from /projects/..., /static/... or a saved project slug."""
    url = (source_url or "").strip().split("#")[0].split("?")[0]
    for prefix, base_dir in (("/projects/", PROJECTS_DIR), ("/static/", STATIC_DIR)):
        if url.startswith(prefix):
            rel = url[len(prefix):]
            candidate = os.path.abspath(os.path.join(base_dir, rel))
            if candidate.startswith(os.path.abspath(base_dir) + os.sep) and os.path.isfile(candidate):
                return candidate
    if source_slug:
        from templates_library.templates import _find_project_demo_source
        found = _find_project_demo_source(source_slug.strip())
        if found and os.path.isfile(found):
            return found
    return ""


def _convert_video_file(
    src_path: str,
    label: str,
    target_ar: str,
    fit_mode: str,
    x_user_token: Optional[str],
) -> dict:
    """Run FFmpeg aspect-ratio conversion on a local MP4 and persist output + project state."""
    os.makedirs(RATIO_CONVERTER_DIR, exist_ok=True)
    w, h, ar_tag = ASPECT_SPECS.get(target_ar, ASPECT_SPECS["9:16"])
    base_id = uuid.uuid4().hex[:10]
    out_name = f"{ar_tag}_{base_id}.mp4"
    out_path = os.path.join(RATIO_CONVERTER_DIR, out_name)

    if fit_mode == "crop_fill":
        vf = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},format=yuv420p"
    elif fit_mode == "pad_obsidian":
        vf = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=#07080c,format=yuv420p"
    else:
        fit_mode = "blur_bg"
        vf = (
            f"split=2[bg][fg];"
            f"[bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},gblur=sigma=22[b];"
            f"[fg]scale={w}:{h}:force_original_aspect_ratio=decrease[f];"
            f"[b][f]overlay=(W-w)/2:(H-h)/2,format=yuv420p"
        )

    try:
        enc = detect_video_encoder()
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", src_path,
                "-vf", vf,
                "-c:v", enc["encoder"], *enc["flags"],
                "-c:a", "copy", "-movflags", "+faststart",
                out_path,
            ],
            check=True,
            capture_output=True,
        )
        dur = round(ffprobe_duration(out_path), 1)
        video_url = f"/projects/ratio_converter/{out_name}"
        log_activity(
            x_user_token,
            "tools.ratio_converter",
            "ratio_convert",
            topic_or_context=f"{target_ar} ({fit_mode})",
            slug="ratio_converter",
            payload={
                "filename": out_name,
                "source_title": label or out_name,
                "target_ar": target_ar,
                "fit_mode": fit_mode,
                "duration": dur,
                "video_url": video_url,
            },
        )
        upsert_project_state(
            x_user_token,
            slug=f"convert_{base_id}",
            title=f"{target_ar} Convert: {label or out_name}",
            status="working_on",
            last_module="tools.ratio_converter",
            last_action="ratio_convert",
            video_url=video_url,
            meta={"target_ar": target_ar, "fit_mode": fit_mode},
        )
        return {
            "message": f"Converted cleanly to {target_ar} ({w}x{h}, {fit_mode})",
            "video_url": video_url,
            "output_dir": RATIO_CONVERTER_DIR,
            "target_ar": target_ar,
            "fit_mode": fit_mode,
            "duration": dur,
        }
    except subprocess.CalledProcessError as exc:
        raise HTTPException(500, f"FFmpeg ratio conversion failed: {exc.stderr.decode(errors='ignore')[:260]}")


@router.post("/api/tools/convert")
def tools_ratio_convert(
    file: UploadFile = File(...),
    target_ar: str = Form("9:16"),
    fit_mode: str = Form("blur_bg"),
    x_user_token: Optional[str] = Header(default="default"),
):
    """Convert uploaded MP4 cleanly to 9:16 (Reels/Shorts), 16:9 (YouTube), or 1:1 (Square)."""
    tmp_in = save_upload_temp(file)
    try:
        return _convert_video_file(tmp_in, file.filename or "upload.mp4", target_ar, fit_mode, x_user_token)
    finally:
        Path(tmp_in).unlink(missing_ok=True)


@router.post("/api/tools/convert-source")
def tools_ratio_convert_source(
    req: ConvertSourceReq,
    x_user_token: Optional[str] = Header(default="default"),
):
    """Convert an existing CraftStudio project/template video URL directly to 9:16, 16:9, or 1:1."""
    src_path = _resolve_local_source_path(req.source_url, req.source_slug)
    if not src_path:
        raise HTTPException(
            404,
            "No local MP4 file found for this video. Upload the MP4 in Ratio Converter or re-generate it in the target ratio.",
        )
    return _convert_video_file(src_path, req.title or req.source_slug or os.path.basename(src_path), req.target_ar, req.fit_mode, x_user_token)


def _start_native_rebuild_job(
    *,
    topic: str,
    target_ar: str,
    preseeded_slug: Optional[str],
    engine: str,
    voice: str,
    thumbnail_url: str,
    x_user_token: Optional[str],
) -> dict:
    from pipeline.automation_runner import AutomateJobReq, start_background_job

    tok = (x_user_token or "default").strip() or "default"
    has_audio = bool(
        preseeded_slug and os.path.isdir(os.path.join(PROJECTS_DIR, preseeded_slug, "audio"))
        and any(f.endswith((".mp3", ".wav")) for f in os.listdir(os.path.join(PROJECTS_DIR, preseeded_slug, "audio")))
    )
    plat = "reel" if target_ar == "9:16" else "youtube"
    job = start_background_job(
        tok,
        AutomateJobReq(
            topic=topic,
            angle=f"Native {target_ar} vertical Short rebuild preserving exact content & thumbnail" if target_ar == "9:16" else f"Native {target_ar} YouTube rebuild preserving exact content & thumbnail",
            target_minutes=1 if target_ar == "9:16" else 2,
            platform=plat,
            renderEngine=engine or "hyperframes",
            visual_mode=engine or "hyperframes",
            voice=voice or "en-US-AndrewNeural",
            preseeded_slug=preseeded_slug or None,
            preserve_existing_audio=has_audio,
            reference_thumbnail_url=thumbnail_url or "",
        ),
    )
    log_activity(
        x_user_token,
        "tools.ratio_converter",
        "rebuild_native_ratio",
        topic_or_context=f"{topic} ({target_ar})",
        slug=preseeded_slug or "",
        payload={"job_id": job["id"], "target_ar": target_ar, "preseeded_slug": preseeded_slug},
    )
    return {
        "ok": True,
        "rebuild_mode": "native_short" if target_ar == "9:16" else "native_youtube",
        "target_ar": target_ar,
        "preseeded_slug": preseeded_slug,
        "job": job,
        "message": f"Queued native {target_ar} rebuild + matching thumbnail for '{topic}' (Job #{job['id']}).",
    }


@router.post("/api/tools/rebuild-ratio")
def tools_rebuild_native_ratio(
    req: RebuildRatioReq,
    x_user_token: Optional[str] = Header(default="default"),
):
    """Rebuild an existing YouTube video or CraftStudio project as a genuine native 9:16 Short (or 16:9) + matching thumbnail."""
    target_ar = "16:9" if req.target_ar == "16:9" else "9:16"
    slug = (req.source_slug or "").strip()
    preseeded = None
    topic = (req.title or "").strip()
    eng = (req.engine or "hyperframes").strip()
    voice = (req.voice or "en-US-AndrewNeural").strip()

    if slug and os.path.isfile(os.path.join(PROJECTS_DIR, slug, "plan.json")):
        preseeded = slug
        try:
            import json
            with open(os.path.join(PROJECTS_DIR, slug, "plan.json")) as f:
                pl = json.load(f) or {}
            topic = topic or str(pl.get("topic") or slug)
            eng = str(pl.get("renderEngine") or eng)
            voice = str(pl.get("voice") or voice)
        except Exception:
            pass
    elif req.youtube_url and req.youtube_url.strip().startswith(("http://", "https://")):
        # Analyze exact YouTube video (transcript + keyframes + scenes) to rebuild exact same content in 9:16
        try:
            from video_analyzer.analyzer import AnalyzeUrlReq, _analyze_video_url_impl

            an = _analyze_video_url_impl(AnalyzeUrlReq(url=req.youtube_url.strip()), x_user_token)
            preseeded = an.get("recreation_slug") or an.get("slug") or None
            topic = topic or str(an.get("title") or "YouTube Short Rebuild")
        except Exception:
            preseeded = None

    if not topic:
        topic = slug.replace("_", " ").title() if slug else "Rebuilt YouTube Short"

    return _start_native_rebuild_job(
        topic=topic,
        target_ar=target_ar,
        preseeded_slug=preseeded,
        engine=eng,
        voice=voice,
        thumbnail_url=req.thumbnail_url or "",
        x_user_token=x_user_token,
    )


@router.post("/api/tools/rebuild-upload")
def tools_rebuild_uploaded_ratio(
    file: UploadFile = File(...),
    target_ar: str = Form("9:16"),
    engine: str = Form("hyperframes"),
    voice: str = Form("en-US-AndrewNeural"),
    x_user_token: Optional[str] = Header(default="default"),
):
    """Analyze an uploaded MP4 and rebuild its exact content natively as a 9:16 YouTube Short (or 16:9) + matching thumbnail."""
    from core.config import slugify
    from datetime import datetime
    from video_analyzer.analyzer import _run_analysis

    target = "16:9" if target_ar == "16:9" else "9:16"
    base = slugify(os.path.splitext(file.filename or "video")[0]) or "upload"
    slug = f"rebuild_{base}_{datetime.now().strftime('%H%M%S')}"
    wdir = os.path.join(PROJECTS_DIR, slug)
    os.makedirs(wdir, exist_ok=True)
    vid_out = os.path.join(wdir, "source.mp4")

    with open(vid_out, "wb") as f:
        while True:
            chunk = file.file.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)

    an = _run_analysis(
        vid_out,
        wdir,
        slug,
        {"url": "Uploaded MP4", "title": os.path.splitext(file.filename or base)[0], "uploader": "Local Upload"},
        f"Exact native {target} rebuild",
        x_user_token,
    )
    preseeded = an.get("recreation_slug") or an.get("slug") or slug
    topic = str(an.get("title") or base.replace("_", " ").title())
    return _start_native_rebuild_job(
        topic=topic,
        target_ar=target,
        preseeded_slug=preseeded,
        engine=engine,
        voice=voice,
        thumbnail_url="",
        x_user_token=x_user_token,
    )
