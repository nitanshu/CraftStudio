"""AI Video Reverse-Engineer & Analyzer (YouTube / Instagram URL or MP4 Upload)."""
import json
import os
import re
import subprocess
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel

from core.config import PROJECTS_DIR, YT_DLP, slugify
from core.db import get_activities, get_user_keys, log_activity

router = APIRouter(tags=["analyzer"])


class AnalyzeUrlReq(BaseModel):
    url: str
    focus_question: str = ""


def _probe_stream_details(vid: str) -> dict:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate",
            "-show_entries", "format=duration,bit_rate",
            "-of", "json", vid,
        ],
        text=True,
    )
    info = json.loads(out)
    v_s = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    a_s = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    w = int(v_s.get("width") or 0)
    h = int(v_s.get("height") or 0)
    dur = float((info.get("format") or {}).get("duration") or 0.0)

    fps = 24.0
    rate_str = str(v_s.get("r_frame_rate") or "24/1")
    if "/" in rate_str:
        try:
            num, den = [float(x) for x in rate_str.split("/", 1)]
            if den > 0:
                fps = round(num / den, 2)
        except Exception:
            pass

    ar = "16:9"
    if w and h:
        ratio = w / h
        if ratio < 0.75:
            ar = "9:16"
        elif ratio < 1.2:
            ar = "1:1"

    return {
        "width": w,
        "height": h,
        "aspect_ratio": ar,
        "fps": fps,
        "duration": round(dur, 2),
        "video_codec": v_s.get("codec_name") or "unknown",
        "has_audio": a_s is not None,
    }


def _count_scene_cuts(vid: str) -> int:
    try:
        res = subprocess.run(
            ["ffmpeg", "-i", vid, "-vf", "select='gt(scene,0.3)',showinfo", "-an", "-f", "null", "-"],
            capture_output=True, text=True, timeout=60,
        )
        return sum(1 for ln in res.stderr.splitlines() if "pts_time:" in ln)
    except Exception:
        return 0


def _extract_keyframes(vid: str, work_dir: str, slug: str, dur: float) -> tuple[list[str], list[str]]:
    pcts = [0.12, 0.35, 0.60, 0.85]
    urls, paths = [], []
    for idx, p in enumerate(pcts, 1):
        t = max(0.2, min(max(0.5, dur - 0.3), dur * p))
        out_png = os.path.join(work_dir, f"frame_{idx}.png")
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", vid, "-frames:v", "1", "-vf", "scale=720:-2", out_png],
                check=True, capture_output=True, timeout=20,
            )
            if os.path.exists(out_png):
                paths.append(out_png)
                urls.append(f"/projects/{slug}/frame_{idx}.png")
        except Exception:
            continue
    return paths, urls


def _transcribe_audio(vid: str, work_dir: str) -> str:
    wav_tmp = os.path.join(work_dir, "_audio.wav")
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", vid, "-vn", "-ar", "16000", "-ac", "1", wav_tmp],
            check=True, capture_output=True, timeout=45,
        )
        import whisper  # type: ignore
        model = whisper.load_model("tiny")
        res = model.transcribe(wav_tmp, fp16=False)
        return (res.get("text") or "").strip()
    except Exception:
        return ""
    finally:
        if os.path.exists(wav_tmp):
            os.remove(wav_tmp)


def _call_multimodal_analyzer(
    frame_paths: list[str],
    meta: dict,
    telemetry: dict,
    transcript: str,
    focus_question: str,
    token: Optional[str],
) -> Optional[dict]:
    keys = get_user_keys(token)
    prompt = f"""You are an expert Video Reverse-Engineer, Cinematographer & Creative Technologist.
Analyze this video thoroughly (including its visual frames if attached, transcript, and measured telemetry).

Title: {meta.get('title', 'Uploaded Video')}
Creator/Channel: {meta.get('uploader', 'Unknown')}
Platform URL: {meta.get('url', 'Uploaded File')}
Telemetry: {json.dumps(telemetry)}
Transcript ({len(transcript.split())} words):
{transcript[:3500]}

User extra focus: {focus_question or 'General breakdown of text, content, videography, components, and likely 3D/JS/animation stack'}

IMPORTANT HONESTY RULE: A rendered MP4 does NOT contain compiled source code. When estimating tools/JS libraries (Three.js, WebGL shaders, Remotion/React, Manim, After Effects, CapCut), explicitly explain what visual motion/geometry/text cues point to them as inferred probabilities.

Return STRICT valid JSON matching this schema:
{{
  "content_summary": "2-3 sentence summary of what the video teaches and why it retains viewers",
  "hook_analysis": "Exact analysis of the opening 0-3s hook and narrative structure",
  "videography_style": {{
    "camera_motion": "e.g. Isometric orbit / subtle punch-in / static slide / screen-capture",
    "lighting_and_palette": "e.g. Dark obsidian #07080c with neon cyan & emerald rim lighting",
    "caption_and_typography": "e.g. Centered word-highlighted sans-serif captions + top HUD pill",
    "editing_pace": "Assessment of cut frequency and WPM cadence"
  }},
  "visual_components": [
    "List concrete visual building blocks observed (e.g. 3D glass server cubes, glowing data packet beams, HUD banner, retention callout cards)"
  ],
  "tech_stack_estimate": {{
    "confidence_note": "Inferred from rendered frames & motion (source JS/project files are not embedded in MP4).",
    "uses_threejs_or_3d": true,
    "threejs_animation_breakdown": "Detailed description of any 3D meshes, camera easing, spline beams, materials, shaders, or 2D/3D layering used",
    "likely_tools": [
      {{"tool": "Three.js / WebGL or Remotion", "reason": "Why the visuals look built with this"}}
    ]
  }},
  "recreate_in_craftstudio": {{
    "recommended_engine": "threejs_3d",
    "recommended_caption_style": "Obsidian",
    "suggested_topic": "Clean topic title to build in CraftStudio",
    "suggested_angle": "Focused 1-line creative angle",
    "recreation_prompt": "Actionable 1-paragraph CraftStudio/Gemini visual style prompt capturing this video's vibe"
  }}
}}"""

    g_key = keys.get("google_ai_studio_key", "")
    if g_key and frame_paths:
        try:
            from google import genai
            from google.genai import types
            from PIL import Image

            client = genai.Client(api_key=g_key)
            contents: list = [prompt]
            for fp in frame_paths[:4]:
                contents.append(Image.open(fp))
            resp = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=contents,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            txt = getattr(resp, "text", "") or ""
            if txt:
                return json.loads(txt)
        except Exception:
            pass

    from core.llm import call_llm
    raw = call_llm(prompt, json_mode=True, token=token)
    if raw:
        try:
            return json.loads(raw)
        except Exception:
            pass
    return None


def _run_analysis(
    vid_path: str,
    work_dir: str,
    slug: str,
    meta: dict,
    focus_question: str,
    token: Optional[str],
) -> dict:
    stream = _probe_stream_details(vid_path)
    cuts = _count_scene_cuts(vid_path)
    dur = max(0.5, float(stream["duration"] or 1.0))
    avg_cut_s = round(dur / max(1, cuts), 2) if cuts > 0 else round(dur, 1)

    frame_paths, frame_urls = _extract_keyframes(vid_path, work_dir, slug, dur)
    transcript = _transcribe_audio(vid_path, work_dir) if stream["has_audio"] else ""
    words = len(transcript.split()) if transcript else 0
    wpm = int(round((words / dur) * 60)) if words and dur > 0 else 0

    telemetry = {
        **stream,
        "scene_cuts_detected": cuts,
        "avg_seconds_per_cut": avg_cut_s,
        "word_count": words,
        "speaking_wpm": wpm,
    }

    ai = _call_multimodal_analyzer(frame_paths, meta, telemetry, transcript, focus_question, token)
    if not ai:
        title_clean = meta.get("title") or "Analyzed Video"
        ai = {
            "content_summary": f"Analyzed {dur:.1f}s ({stream['aspect_ratio']} @ {stream['fps']}fps) video '{title_clean}' with {cuts} detected visual transitions and {words} spoken words ({wpm} WPM).",
            "hook_analysis": transcript[:180] if transcript else "No speech transcript extracted — add a Google AI Studio key in Settings for multimodal frame-by-frame Vision analysis.",
            "videography_style": {
                "camera_motion": "Detected via frame sequence" + (" (high cut pacing)" if avg_cut_s < 4.0 else " (steady explainer pacing)"),
                "lighting_and_palette": "Inspect extracted keyframes above (configure Google AI Studio key for automated palette & shader audit).",
                "caption_and_typography": f"{stream['width']}x{stream['height']} ({stream['aspect_ratio']})",
                "editing_pace": f"{cuts} cut(s) • avg {avg_cut_s}s per beat • {wpm} WPM narration",
            },
            "visual_components": [
                f"{stream['aspect_ratio']} ({stream['width']}x{stream['height']}) video canvas",
                f"{cuts} scene transition(s) detected via FFmpeg scene filter",
                "Audio narration track" if stream["has_audio"] else "Silent / visual-only stream",
            ],
            "tech_stack_estimate": {
                "confidence_note": "Inferred from stream telemetry & keyframes (compiled MP4 files do not embed source JS/shader code). Add a Google AI Studio key in Settings for Gemini Vision 3D/Three.js inspection.",
                "uses_threejs_or_3d": None,
                "threejs_animation_breakdown": "Enable Gemini Vision (Google AI Studio key) to inspect extracted keyframes for isometric meshes, WebGL shaders, camera orbits, and particle beams.",
                "likely_tools": [
                    {"tool": "FFmpeg / Video Compositor", "reason": f"Encoded {stream['video_codec']} at {stream['fps']} fps"},
                ],
            },
            "recreate_in_craftstudio": {
                "recommended_engine": "threejs_3d",
                "recommended_caption_style": "Obsidian",
                "suggested_topic": title_clean[:60],
                "suggested_angle": f"Visual {stream['aspect_ratio']} breakdown inspired by '{title_clean[:40]}'",
                "recreation_prompt": f"Dark obsidian (#07080c) 3D explainer on '{title_clean}', pacing ~{avg_cut_s}s per scene with crisp HUD overlays.",
            },
        }

    result = {
        "slug": slug,
        "meta": meta,
        "telemetry": telemetry,
        "keyframes": frame_urls,
        "transcript": transcript,
        "analysis": ai,
        "analyzed_at": datetime.now().isoformat(timespec="seconds"),
    }
    log_activity(token, "module_analyzer", "analyze_video", topic_or_context=meta.get("title") or meta.get("url") or slug, slug=slug, payload=result)
    return result


@router.post("/api/analyzer/url")
def analyze_video_url(req: AnalyzeUrlReq, x_user_token: Optional[str] = Header(default="default")):
    """Download & analyze a YouTube, Shorts, or Instagram Reel URL (frames + transcript + videography + 3D/JS stack)."""
    url = (req.url or "").strip()
    if not url or not re.match(r"^https?://", url, re.I):
        raise HTTPException(400, "Paste a valid http/https YouTube or Instagram video URL.")

    slug = f"analyzer_{datetime.now().strftime('%H%M%S')}_{slugify(url[-24:])[:16]}"
    wdir = os.path.join(PROJECTS_DIR, slug)
    os.makedirs(wdir, exist_ok=True)
    vid_out = os.path.join(wdir, "source.mp4")

    # 1. Fetch metadata
    meta = {"url": url, "title": "Video", "uploader": "", "views": None, "likes": None, "description": ""}
    try:
        m_res = subprocess.run(
            [YT_DLP, "--dump-single-json", "--no-playlist", "--no-warnings", url],
            capture_output=True, text=True, timeout=35,
        )
        if m_res.returncode == 0 and m_res.stdout.strip():
            mj = json.loads(m_res.stdout.strip().splitlines()[-1])
            meta.update({
                "title": mj.get("title") or "Video",
                "uploader": mj.get("uploader") or mj.get("channel") or "",
                "views": mj.get("view_count"),
                "likes": mj.get("like_count"),
                "description": (mj.get("description") or "")[:400],
            })
    except Exception:
        pass

    # 2. Download video (capped <=720p for fast local analysis)
    dl_cmd = [
        YT_DLP, "--no-playlist", "--no-warnings",
        "-f", "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720]/b",
        "--merge-output-format", "mp4",
        "-o", vid_out,
        url,
    ]
    dl = subprocess.run(dl_cmd, capture_output=True, text=True, timeout=120)
    if dl.returncode != 0 or not os.path.exists(vid_out):
        err_snip = (dl.stderr or dl.stdout or "")[-260:]
        raise HTTPException(
            400,
            f"Could not download video from URL (Instagram Reels sometimes require login cookies). You can upload the MP4 file directly instead. Details: {err_snip}",
        )

    return _run_analysis(vid_out, wdir, slug, meta, req.focus_question, x_user_token)


@router.post("/api/analyzer/upload")
async def analyze_uploaded_video(
    file: UploadFile = File(...),
    focus_question: str = Form(""),
    x_user_token: Optional[str] = Header(default="default"),
):
    """Analyze an uploaded MP4 (e.g. saved Instagram Reel / YouTube clip)."""
    base = slugify(os.path.splitext(file.filename or "video")[0])
    slug = f"analyzer_{base}_{datetime.now().strftime('%H%M%S')}"
    wdir = os.path.join(PROJECTS_DIR, slug)
    os.makedirs(wdir, exist_ok=True)
    vid_out = os.path.join(wdir, "source.mp4")

    with open(vid_out, "wb") as f:
        while True:
            chunk = file.file.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)

    meta = {"url": "Uploaded MP4", "title": file.filename or slug, "uploader": "Local Upload"}
    return _run_analysis(vid_out, wdir, slug, meta, focus_question, x_user_token)


@router.get("/api/analyzer/history")
def analyzer_history(x_user_token: Optional[str] = Header(default="default")):
    acts = get_activities(x_user_token or "default", limit=15, module="module_analyzer")
    items = []
    for a in acts:
        pl = dict(a.get("payload") or {})
        if not pl.get("slug"):
            pl["slug"] = a.get("slug") or ""
        items.append(pl)
    return {"items": items}
