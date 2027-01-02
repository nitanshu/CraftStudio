"""Live Video Dubbing (Beta) — Optional Studio Pro-only workflow.

Lets creators generate or pick a video first, watch it play with Play/Pause (Space),
Punch-In from any timestamp, and Hold any frame while speaking (H), then combine
all recorded takes cleanly into a separate dubbed MP4 without touching the existing
Scene-by-Scene or AI TTS pipelines.
"""
from datetime import datetime, timezone
import json
import os
import shutil
import subprocess
import tempfile
import time
from typing import Optional

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel

from core.config import DATA_DIR, PROJECTS_DIR, ffprobe_duration
from core.db import emit_step_log, log_activity, upsert_project_state
from core.facecam_pip import _probe_video_dims, build_facecam_assets, extract_facecam_mp4, has_video_stream
from engines import normalize_render_engine, plan_to_engine_scene, render_with_engine
from voiceover.tts_sync import _safe_slug, _transcode_recorded_voice

router = APIRouter(tags=["dubbing"])


class PrepareDubVideoReq(BaseModel):
    aspectRatio: str = "16:9"
    renderEngine: Optional[str] = None


class MuxDubReq(BaseModel):
    polish_audio: bool = True
    use_bgm: bool = False
    bgm_volume: float = 0.10
    include_facecam: bool = True
    facecam_shape: str = "circle"  # circle | rounded
    facecam_position: str = "bottom_left"  # bottom_left | bottom_right


def _load_plan(slug: str) -> tuple[str, str, dict]:
    clean_slug = _safe_slug(slug)
    pdir = os.path.join(PROJECTS_DIR, clean_slug)
    plan_path = os.path.join(pdir, "plan.json")
    if not os.path.exists(plan_path):
        raise HTTPException(404, f"Project '{clean_slug}' plan.json not found.")
    with open(plan_path, encoding="utf-8") as f:
        plan = json.load(f)
    return pdir, plan_path, plan


def _save_plan(plan_path: str, plan: dict) -> None:
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2, ensure_ascii=False)


def _ar_tag(ar: str) -> str:
    return "9x16" if str(ar or "").strip() == "9:16" else "16x9"


def _estimate_scene_durations(scenes: list[dict]) -> list[float]:
    durs: list[float] = []
    for sc in scenes:
        explicit = sc.get("duration_sec")
        if explicit:
            try:
                val = float(explicit)
                if 2.0 <= val <= 45.0:
                    durs.append(round(val, 2))
                    continue
            except (TypeError, ValueError):
                pass
        words = len(str(sc.get("narration") or "").split())
        durs.append(max(5.0, round(words / 2.2 + 1.5, 2)))
    return durs


def _build_timeline(scenes: list[dict], durs: list[float]) -> list[dict]:
    items: list[dict] = []
    cursor = 0.0
    for idx, sc in enumerate(scenes):
        d = round(max(1.0, float(durs[idx] if idx < len(durs) else 8.0)), 2)
        items.append({
            "scene_index": idx,
            "clip": sc.get("clip") or f"{idx + 1}.mp4",
            "title": sc.get("scene_title") or sc.get("title") or f"Scene {idx + 1}",
            "narration": sc.get("narration") or "",
            "start": round(cursor, 2),
            "end": round(cursor + d, 2),
            "duration": d,
        })
        cursor += d
    return items


def _detect_base_video(slug: str, pdir: str, plan: dict) -> tuple[str, str, str, float]:
    """Return (abs_path, url, aspect_ratio, duration) for best available dubbing base video."""
    dub = plan.get("dub_session") if isinstance(plan.get("dub_session"), dict) else {}
    pref_ar = "9:16" if str(dub.get("aspect_ratio") or plan.get("aspectRatio") or "16:9") == "9:16" else "16:9"

    candidates: list[tuple[str, str, str]] = []
    base_p = str(dub.get("base_video_path") or "").strip()
    if base_p and os.path.exists(base_p):
        candidates.append((base_p, dub.get("base_video_url") or f"/projects/{slug}/{os.path.basename(base_p)}", pref_ar))

    for ar, name in (
        ("16:9", f"{slug}_dub_base_16x9.mp4"),
        ("9:16", f"{slug}_dub_base_9x16.mp4"),
        ("16:9", f"{slug}_youtube_16x9.mp4"),
        ("9:16", f"{slug}_reels_9x16.mp4"),
    ):
        fp = os.path.join(pdir, name)
        if os.path.exists(fp) and os.path.getsize(fp) > 1024:
            candidates.append((fp, f"/projects/{slug}/{name}?v={int(os.path.getmtime(fp) * 1000)}", ar))

    if not candidates:
        return "", "", pref_ar, 0.0

    abs_p, url, ar = candidates[0]
    try:
        dur = round(float(ffprobe_duration(abs_p) or 0.0), 2)
    except Exception:
        dur = 0.0
    return abs_p, url, ar, dur


def _resolve_timeline(plan: dict, video_dur: float) -> list[dict]:
    scenes = plan.get("scenes") or []
    dub = plan.get("dub_session") if isinstance(plan.get("dub_session"), dict) else {}
    if dub.get("timeline") and isinstance(dub["timeline"], list):
        return dub["timeline"]

    beat_timings = plan.get("beat_timings")
    if isinstance(beat_timings, list) and len(beat_timings) == len(scenes) and scenes:
        items = []
        for idx, b in enumerate(beat_timings):
            sc = scenes[idx]
            st = float(b.get("startSec") or 0.0)
            dur = float(b.get("durationSec") or 6.0)
            items.append({
                "scene_index": idx,
                "clip": sc.get("clip") or f"{idx + 1}.mp4",
                "title": sc.get("scene_title") or sc.get("title") or f"Scene {idx + 1}",
                "narration": sc.get("narration") or "",
                "start": round(st, 2),
                "end": round(st + dur, 2),
                "duration": round(dur, 2),
            })
        return items

    tl = plan.get("timeline")
    if isinstance(tl, list) and len(tl) == len(scenes) and scenes:
        items = []
        for idx, t in enumerate(tl):
            sc = scenes[idx]
            st = float(t.get("start") or 0.0)
            dur = float(t.get("duration") or 6.0)
            items.append({
                "scene_index": idx,
                "clip": sc.get("clip") or f"{idx + 1}.mp4",
                "title": t.get("title") or sc.get("scene_title") or f"Scene {idx + 1}",
                "narration": sc.get("narration") or "",
                "start": round(st, 2),
                "end": round(st + dur, 2),
                "duration": round(dur, 2),
            })
        return items

    est = _estimate_scene_durations(scenes)
    if video_dur > 0 and sum(est) > 0:
        scale = video_dur / sum(est)
        est = [round(d * scale, 2) for d in est]
    return _build_timeline(scenes, est)


def _format_state(slug: str, pdir: str, plan: dict) -> dict:
    dub = plan.get("dub_session") if isinstance(plan.get("dub_session"), dict) else {}
    abs_p, v_url, ar, v_dur = _detect_base_video(slug, pdir, plan)
    timeline = _resolve_timeline(plan, v_dur)
    existing_rendered = ""
    for name in (f"{slug}_youtube_16x9.mp4", f"{slug}_reels_9x16.mp4"):
        fp = os.path.join(pdir, name)
        if os.path.exists(fp) and os.path.getsize(fp) > 1024:
            existing_rendered = f"/projects/{slug}/{name}?v={int(os.path.getmtime(fp) * 1000)}"
            break
    takes = [t for t in (dub.get("takes") or []) if isinstance(t, dict) and os.path.exists(os.path.join(pdir, "dub_takes", t.get("filename") or ""))]
    return {
        "slug": slug,
        "topic": plan.get("topic") or slug,
        "render_engine": plan.get("renderEngine") or "remotion",
        "aspect_ratio": ar,
        "video_url": v_url,
        "video_is_mute_base": bool(abs_p and "_dub_base_" in os.path.basename(abs_p)),
        "existing_rendered_url": existing_rendered,
        "video_duration": v_dur,
        "dubbed_video_url": dub.get("dubbed_video_url") or "",
        "timeline": timeline,
        "takes": takes,
        "has_facecam_takes": any(bool(t.get("has_facecam")) for t in takes),
        "teleprompter_translations": plan.get("teleprompter_translations") if isinstance(plan.get("teleprompter_translations"), dict) else {},
    }


def _find_bgm_file(pdir: str) -> Optional[str]:
    for folder in (pdir, DATA_DIR):
        for ext in (".mp3", ".wav", ".m4a", ".ogg"):
            cand = os.path.join(folder, f"bgm{ext}")
            if os.path.exists(cand) and os.path.getsize(cand) > 512:
                return cand
    return None


@router.get("/api/dubbing/{slug}/state")
def get_dubbing_state(slug: str, x_user_token: Optional[str] = Header(default="default")):
    clean_slug = _safe_slug(slug)
    pdir, _, plan = _load_plan(clean_slug)
    return _format_state(clean_slug, pdir, plan)


@router.post("/api/dubbing/{slug}/prepare-video")
def prepare_dub_video(
    slug: str,
    req: PrepareDubVideoReq,
    x_user_token: Optional[str] = Header(default="default"),
):
    """Render a mute, visual-only guide video (no AI TTS) for live human voice dubbing."""
    clean_slug = _safe_slug(slug)
    pdir, plan_path, plan = _load_plan(clean_slug)
    scenes = plan.get("scenes") or []
    if not scenes:
        raise HTTPException(400, "Project has no scenes yet. Generate a script first.")

    ar = "9:16" if str(req.aspectRatio or "").strip() == "9:16" else "16:9"
    tag = _ar_tag(ar)
    eng = normalize_render_engine(req.renderEngine or plan.get("renderEngine") or "remotion")
    out_mp4 = os.path.join(pdir, f"{clean_slug}_dub_base_{tag}.mp4")

    durs = _estimate_scene_durations(scenes)
    timeline = _build_timeline(scenes, durs)

    try:
        if eng in ("remotion", "hyperframes", "revideo"):
            emit_step_log(f"Rendering mute dubbing video ({eng}, {ar}, {sum(durs):.1f}s, no AI voice)...")
            scene_payload = plan_to_engine_scene(plan, aspect_ratio=ar, durations=durs, fps=30)
            render_with_engine(eng, scene_payload, out_mp4, aspect_ratio=ar, fps=30, audio_path="")
        else:
            # Fallback: stitch existing clips if present, else render 2.5D CPU scenes
            cdir = os.path.join(pdir, "clips")
            os.makedirs(cdir, exist_ok=True)
            clip_paths = []
            from visual_engines.scene_visuals import _render_inhouse_scene_clip

            for idx, sc in enumerate(scenes):
                cp = os.path.join(cdir, sc.get("clip") or f"{idx + 1}.mp4")
                if not os.path.exists(cp) or os.path.getsize(cp) < 1024:
                    _render_inhouse_scene_clip(sc, plan.get("topic") or clean_slug, cp, dur_s=durs[idx])
                clip_paths.append(cp)
            list_txt = os.path.join(pdir, "_dub_concat.txt")
            try:
                norm_clips = []
                for idx, cp in enumerate(clip_paths):
                    nc = os.path.join(pdir, f"_dub_norm_{idx}.mp4")
                    w, h = (1080, 1920) if ar == "9:16" else (1920, 1080)
                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-i", cp, "-an",
                            "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p,setsar=1",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", nc,
                        ],
                        check=True, capture_output=True, timeout=180,
                    )
                    norm_clips.append(nc)
                with open(list_txt, "w", encoding="utf-8") as lf:
                    for nc in norm_clips:
                        lf.write(f"file '{nc}'\n")
                subprocess.run(
                    ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_txt, "-c", "copy", "-movflags", "+faststart", out_mp4],
                    check=True, capture_output=True, timeout=180,
                )
            finally:
                if os.path.exists(list_txt):
                    os.remove(list_txt)
                for idx in range(len(clip_paths)):
                    nc = os.path.join(pdir, f"_dub_norm_{idx}.mp4")
                    if os.path.exists(nc):
                        os.remove(nc)
    except Exception as exc:
        raise HTTPException(502, f"Could not render mute guide video: {exc}")

    actual_dur = round(float(ffprobe_duration(out_mp4) or sum(durs)), 2)
    ts_ms = int(time.time() * 1000)
    prev_dub = plan.get("dub_session") if isinstance(plan.get("dub_session"), dict) else {}
    keep_takes = prev_dub.get("takes") or [] if prev_dub.get("aspect_ratio") == ar and prev_dub.get("base_video_path") == out_mp4 else []

    plan["dub_session"] = {
        "base_video_path": out_mp4,
        "base_video_url": f"/projects/{clean_slug}/{os.path.basename(out_mp4)}?v={ts_ms}",
        "aspect_ratio": ar,
        "video_duration": actual_dur,
        "timeline": timeline,
        "takes": keep_takes,
        "dubbed_video_url": prev_dub.get("dubbed_video_url") or "",
    }
    _save_plan(plan_path, plan)
    return _format_state(clean_slug, pdir, plan)


@router.post("/api/dubbing/{slug}/take")
async def upload_dub_take(
    slug: str,
    file: UploadFile = File(...),
    start_sec: float = Form(...),
    end_sec: float = Form(...),
    holds_json: str = Form("[]"),
    x_user_token: Optional[str] = Header(default="default"),
):
    """Save a recorded live-dubbing audio take with its video start/end timestamps and hold-frame events."""
    clean_slug = _safe_slug(slug)
    pdir, plan_path, plan = _load_plan(clean_slug)
    tdir = os.path.join(pdir, "dub_takes")
    os.makedirs(tdir, exist_ok=True)

    orig_name = os.path.basename(file.filename or "take.webm")
    ext = os.path.splitext(orig_name)[1].lower()
    if ext not in (".webm", ".ogg", ".opus", ".wav", ".mp3", ".m4a", ".mp4", ".aac", ".flac"):
        ext = ".webm"

    ts_ms = int(time.time() * 1000)
    raw_upload = os.path.join(tdir, f"_upload_{ts_ms}{ext}")
    take_id = f"take_{ts_ms}"
    out_filename = f"{take_id}.mp3"
    out_mp3 = os.path.join(tdir, out_filename)

    take_has_cam = False
    cam_filename = ""
    try:
        content = await file.read()
        if not content or len(content) < 64:
            raise HTTPException(400, "Recorded audio take is empty. Please try recording again.")
        with open(raw_upload, "wb") as f:
            f.write(content)
        if has_video_stream(raw_upload):
            cam_filename = f"{take_id}_cam.mp4"
            try:
                extract_facecam_mp4(raw_upload, os.path.join(tdir, cam_filename), max_size=512)
                take_has_cam = True
            except Exception:
                cam_filename = ""
                take_has_cam = False
        try:
            adur = _transcode_recorded_voice(raw_upload, out_mp3)
        except Exception as exc:
            raise HTTPException(400, str(exc))
    finally:
        if os.path.exists(raw_upload):
            try:
                os.remove(raw_upload)
            except OSError:
                pass

    parsed_holds: list[dict] = []
    try:
        raw_holds = json.loads(holds_json or "[]")
        if isinstance(raw_holds, list):
            for h in raw_holds:
                if not isinstance(h, dict):
                    continue
                at_s = max(0.0, float(h.get("at_sec") if "at_sec" in h else h.get("atSec", 0.0)))
                d_s = float(h.get("duration_sec") if "duration_sec" in h else h.get("durationSec", 0.0))
                if d_s >= 0.15:
                    parsed_holds.append({"at_sec": round(at_s, 3), "duration_sec": round(d_s, 3)})
    except Exception:
        parsed_holds = []

    st = max(0.0, round(float(start_sec), 3))
    en = max(st + 0.05, round(float(end_sec), 3))
    take_obj = {
        "id": take_id,
        "filename": out_filename,
        "audio_url": f"/projects/{clean_slug}/dub_takes/{out_filename}?v={ts_ms}",
        "start_sec": st,
        "end_sec": en,
        "audio_duration": round(float(adur), 3),
        "holds": parsed_holds,
        "has_facecam": take_has_cam,
        "facecam_filename": cam_filename,
        "facecam_url": f"/projects/{clean_slug}/dub_takes/{cam_filename}?v={ts_ms}" if take_has_cam else "",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    dub = plan.get("dub_session") if isinstance(plan.get("dub_session"), dict) else {}
    takes = list(dub.get("takes") or [])
    takes.append(take_obj)
    dub["takes"] = takes
    plan["dub_session"] = dub
    _save_plan(plan_path, plan)
    return {"ok": True, "take": take_obj, "takes": takes}


@router.delete("/api/dubbing/{slug}/take/{take_id}")
def delete_dub_take(
    slug: str,
    take_id: str,
    x_user_token: Optional[str] = Header(default="default"),
):
    clean_slug = _safe_slug(slug)
    pdir, plan_path, plan = _load_plan(clean_slug)
    tdir = os.path.join(pdir, "dub_takes")
    dub = plan.get("dub_session") if isinstance(plan.get("dub_session"), dict) else {}
    takes = list(dub.get("takes") or [])

    if take_id == "all":
        for t in takes:
            for key in ("filename", "facecam_filename"):
                if t.get(key):
                    fp = os.path.join(tdir, t[key])
                    if os.path.exists(fp):
                        try:
                            os.remove(fp)
                        except OSError:
                            pass
        takes = []
    else:
        kept = []
        for t in takes:
            if t.get("id") == take_id:
                for key in ("filename", "facecam_filename"):
                    if t.get(key):
                        fp = os.path.join(tdir, t[key])
                        if os.path.exists(fp):
                            try:
                                os.remove(fp)
                            except OSError:
                                pass
            else:
                kept.append(t)
        takes = kept

    dub["takes"] = takes
    plan["dub_session"] = dub
    _save_plan(plan_path, plan)
    return {"ok": True, "takes": takes}


def _resolve_takes_latest_wins(raw_takes: list[dict], tdir: str) -> tuple[list[dict], list[dict]]:
    """Resolve punch-in overlaps so newer takes overwrite earlier audio from new_start onward."""
    resolved: list[dict] = []
    for raw in raw_takes:
        fp = os.path.join(tdir, raw.get("filename") or "")
        if not os.path.exists(fp):
            continue
        new_start = max(0.0, float(raw.get("start_sec") or 0.0))
        new_end = max(new_start + 0.05, float(raw.get("end_sec") or (new_start + float(raw.get("audio_duration") or 1.0))))
        new_holds = [
            {"at_sec": round(float(h["at_sec"]), 3), "duration_sec": round(float(h["duration_sec"]), 3)}
            for h in (raw.get("holds") or [])
            if float(h.get("duration_sec") or 0.0) >= 0.15
        ]
        updated_prev: list[dict] = []
        for prev in resolved:
            p_start = prev["start_sec"]
            p_end = prev["end_sec"]
            if p_start >= new_start:
                # Completely replaced by newer punch-in take
                continue
            if p_end > new_start:
                # Partially overlapped: keep portion before new_start
                kept_holds = [h for h in prev["holds"] if h["at_sec"] < new_start]
                holds_before = sum(h["duration_sec"] for h in kept_holds)
                trim_dur = max(0.05, round((new_start - p_start) + holds_before, 3))
                prev_copy = dict(prev)
                prev_copy["end_sec"] = round(new_start, 3)
                prev_copy["holds"] = kept_holds
                prev_copy["trim_dur"] = min(prev_copy["audio_duration"], trim_dur)
                updated_prev.append(prev_copy)
            else:
                updated_prev.append(prev)
        cam_fn = str(raw.get("facecam_filename") or "")
        cam_fp = os.path.join(tdir, cam_fn) if cam_fn else ""
        updated_prev.append({
            "id": raw["id"],
            "path": fp,
            "cam_path": cam_fp if (cam_fp and os.path.exists(cam_fp)) else "",
            "start_sec": round(new_start, 3),
            "end_sec": round(new_end, 3),
            "audio_duration": float(raw.get("audio_duration") or 0.0),
            "trim_dur": None,
            "holds": new_holds,
        })
        resolved = updated_prev

    all_holds: list[dict] = []
    for t in resolved:
        for h in t["holds"]:
            all_holds.append(dict(h))
    all_holds.sort(key=lambda x: x["at_sec"])
    return resolved, all_holds


def _apply_video_holds(base_video: str, base_dur: float, holds: list[dict], out_video: str) -> float:
    """Split base_video at hold timestamps, clone-freeze frames via tpad, and concat cleanly."""
    clean_holds: list[dict] = []
    max_at = max(0.05, base_dur - 0.04)
    for h in holds:
        dur = float(h.get("duration_sec") or 0.0)
        if dur < 0.15:
            continue
        raw_at = float(h.get("at_sec") or 0.0)
        clamped_at = min(max_at, max(0.04, raw_at)) if base_dur > 0.2 else raw_at
        if 0.03 <= clamped_at < base_dur:
            clean_holds.append({"at_sec": round(clamped_at, 3), "duration_sec": round(dur, 3)})
    if not clean_holds:
        shutil.copy2(base_video, out_video)
        return base_dur
    clean_holds.sort(key=lambda x: x["at_sec"])

    # Merge holds that sit virtually on the same frame (<0.08s apart)
    merged: list[dict] = []
    for h in clean_holds:
        if merged and abs(h["at_sec"] - merged[-1]["at_sec"]) < 0.08:
            merged[-1]["duration_sec"] = round(merged[-1]["duration_sec"] + h["duration_sec"], 3)
        else:
            merged.append(dict(h))

    boundaries = [0.0] + [h["at_sec"] for h in merged] + [base_dur]
    n_segs = len(boundaries) - 1
    inputs: list[str] = ["-i", base_video]
    fc_parts: list[str] = []
    concat_labels: list[str] = []
    for i in range(n_segs):
        t0 = boundaries[i]
        t1 = boundaries[i + 1]
        pad_d = merged[i]["duration_sec"] if i < len(merged) else 0.0
        pad_filter = f",tpad=stop_mode=clone:stop_duration={pad_d:.3f}" if pad_d > 0 else ""
        fc_parts.append(
            f"[0:v]trim=start={t0:.3f}:end={t1:.3f},setpts=PTS-STARTPTS,fps=30,format=yuv420p,setsar=1{pad_filter}[v{i}]"
        )
        concat_labels.append(f"[v{i}]")
    fc_parts.append(f"{''.join(concat_labels)}concat=n={n_segs}:v=1:a=0[vout]")
    fc = ";".join(fc_parts)

    cmd = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", fc,
        "-map", "[vout]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
        out_video,
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=600)
    return round(float(ffprobe_duration(out_video) or (base_dur + sum(h["duration_sec"] for h in merged))), 3)


@router.post("/api/dubbing/{slug}/mux")
def mux_dubbed_video(
    slug: str,
    req: MuxDubReq,
    x_user_token: Optional[str] = Header(default="default"),
):
    """Combine all live-dubbed voice takes + freeze-frame holds + optional BGM into a new dubbed MP4."""
    clean_slug = _safe_slug(slug)
    pdir, plan_path, plan = _load_plan(clean_slug)
    base_video, _, ar, base_dur = _detect_base_video(clean_slug, pdir, plan)
    if not base_video or not os.path.exists(base_video):
        raise HTTPException(400, "No video available to dub over. Generate a mute video first.")

    dub = plan.get("dub_session") if isinstance(plan.get("dub_session"), dict) else {}
    tdir = os.path.join(pdir, "dub_takes")
    resolved_takes, all_holds = _resolve_takes_latest_wins(dub.get("takes") or [], tdir)
    if not resolved_takes:
        raise HTTPException(400, "Record at least one voice take before exporting the dubbed video.")

    tag = _ar_tag(ar)
    out_mp4 = os.path.join(pdir, f"{clean_slug}_dubbed_{tag}.mp4")
    tmp_video = os.path.join(pdir, f"_dub_vid_ext_{tag}.mp4")
    tmp_audio = os.path.join(pdir, f"_dub_aud_mix_{tag}.wav")
    tmp_bgm = os.path.join(pdir, f"_dub_amb_bgm_{tag}.wav")

    try:
        # 1. Video track (fast copy when no holds, else tpad clone-hold concat)
        has_holds = bool(all_holds)
        if has_holds:
            vid_dur = _apply_video_holds(base_video, base_dur, all_holds, tmp_video)
            vid_src = tmp_video
        else:
            vid_dur = base_dur
            vid_src = base_video

        # 2. Compute shifted timeline positions and total output duration
        placed: list[dict] = []
        max_audio_end = 0.0
        for t in resolved_takes:
            shift = sum(h["duration_sec"] for h in all_holds if h["at_sec"] < t["start_sec"])
            out_start = round(t["start_sec"] + shift, 3)
            eff_dur = float(t["trim_dur"]) if t["trim_dur"] is not None else float(t["audio_duration"])
            max_audio_end = max(max_audio_end, out_start + eff_dur)
            placed.append({**t, "out_start": out_start, "eff_dur": eff_dur})

        final_dur = round(max(vid_dur, max_audio_end, 1.0), 3)

        # 3. Mix takes onto silent timeline via adelay + amix
        inputs: list[str] = ["-f", "lavfi", "-t", f"{final_dur:.3f}", "-i", "anullsrc=r=44100:cl=stereo"]
        fc_parts: list[str] = []
        mix_labels: list[str] = ["[0:a]"]
        for i, t in enumerate(placed, start=1):
            inputs.extend(["-i", t["path"]])
            delay_ms = max(0, int(round(t["out_start"] * 1000)))
            trim_f = f"atrim=0:{t['eff_dur']:.3f},asetpts=PTS-STARTPTS," if t["trim_dur"] is not None else ""
            fc_parts.append(f"[{i}:a]{trim_f}aresample=44100,aformat=channel_layouts=stereo,adelay={delay_ms}|{delay_ms}[a{i}]")
            mix_labels.append(f"[a{i}]")

        n_mix = len(mix_labels)
        vo_chain = f"{''.join(mix_labels)}amix=inputs={n_mix}:normalize=0:duration=first"
        if req.polish_audio:
            vo_chain += ",loudnorm=I=-16:TP=-1.5:LRA=11"
        fc_parts.append(f"{vo_chain}[vo]")

        if req.use_bgm:
            bgm_src = _find_bgm_file(pdir)
            if not bgm_src:
                from core.qa_fixer_fx import generate_ambient_bgm

                generate_ambient_bgm(tmp_bgm, final_dur, bgm_db=-24.0, fade_out_sec=2.5)
                bgm_src = tmp_bgm
            bgm_idx = len(placed) + 1
            inputs.extend(["-stream_loop", "-1", "-i", bgm_src])
            vol = max(0.02, min(0.40, float(req.bgm_volume or 0.10)))
            fade_st = max(0.0, final_dur - 2.5)
            fc_parts.append(
                f"[{bgm_idx}:a]atrim=0:{final_dur:.3f},asetpts=PTS-STARTPTS,aresample=44100,"
                f"aformat=channel_layouts=stereo,volume={vol:.3f},afade=t=out:st={fade_st:.2f}:d=2.5[bgm]"
            )
            fc_parts.append("[vo][bgm]amix=inputs=2:normalize=0:duration=first[aout]")
            map_label = "[aout]"
        else:
            map_label = "[vo]"

        subprocess.run(
            ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc_parts), "-map", map_label, "-ar", "44100", "-ac", "2", tmp_audio],
            check=True, capture_output=True, text=True, timeout=300,
        )

        # 4. Final mux (with optional per-take bottom-left/bottom-right Facecam PiP overlay)
        cam_takes = [t for t in placed if t.get("cam_path") and os.path.exists(t["cam_path"])] if req.include_facecam else []
        facecam_applied = False
        if cam_takes:
            bw, bh = _probe_video_dims(vid_src)
            short_edge = min(bw, bh)
            pip_sz = max(96, min(280, int(round(short_edge * (0.205 if bh > bw else 0.23)))))
            mx = max(12, min(36, int(bw * 0.04)))
            my = max(12, min(36, int(bh * 0.04)))
            cam_pos = str(getattr(req, "facecam_position", "bottom_left") or "bottom_left").strip().lower()
            ov_xy = f"W-w-{mx}:H-h-{my}" if cam_pos == "bottom_right" else f"{mx}:H-h-{my}"
            pip_tmp_dir = tempfile.mkdtemp(prefix="craft_dub_pip_")
            try:
                mask_png = os.path.join(pip_tmp_dir, "mask.png")
                ring_png = os.path.join(pip_tmp_dir, "ring.png")
                build_facecam_assets(pip_sz, req.facecam_shape, mask_png, ring_png)

                v_inputs: list[str] = ["-i", vid_src, "-i", tmp_audio, "-i", mask_png, "-i", ring_png]
                v_fc: list[str] = []
                cur_lbl = "0:v"
                for ci, ct in enumerate(cam_takes):
                    in_idx = 4 + ci
                    v_inputs.extend(["-i", ct["cam_path"]])
                    st_t = float(ct["out_start"])
                    en_t = st_t + float(ct["eff_dur"])
                    trim_f = f"trim=0:{ct['eff_dur']:.3f}," if ct.get("trim_dur") is not None else ""
                    v_fc.append(
                        f"[{in_idx}:v]{trim_f}setpts=PTS-STARTPTS+{st_t:.3f}/TB,"
                        f"crop='min(iw,ih)':'min(iw,ih)',scale={pip_sz}:{pip_sz}:flags=lanczos,"
                        f"fps=30,format=rgba[c_rgb{ci}];"
                        f"[2:v]format=gray,scale={pip_sz}:{pip_sz}[c_m{ci}];"
                        f"[c_rgb{ci}][c_m{ci}]alphamerge[c_cut{ci}];"
                        f"[3:v]format=rgba,scale={pip_sz}:{pip_sz}[c_r{ci}];"
                        f"[c_cut{ci}][c_r{ci}]overlay=0:0:format=auto[pip{ci}];"
                        f"[{cur_lbl}][pip{ci}]overlay={ov_xy}:eof_action=pass:enable='between(t,{st_t:.3f},{en_t:.3f})'[v_ov{ci}]"
                    )
                    cur_lbl = f"v_ov{ci}"

                subprocess.run(
                    [
                        "ffmpeg", "-y", *v_inputs,
                        "-filter_complex", ";".join(v_fc),
                        "-map", f"[{cur_lbl}]", "-map", "1:a:0",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k",
                        "-t", f"{final_dur:.3f}",
                        "-movflags", "+faststart",
                        out_mp4,
                    ],
                    check=True, capture_output=True, text=True, timeout=600,
                )
                facecam_applied = True
            finally:
                shutil.rmtree(pip_tmp_dir, ignore_errors=True)
        else:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", vid_src, "-i", tmp_audio,
                    "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k",
                    "-t", f"{final_dur:.3f}",
                    "-movflags", "+faststart",
                    out_mp4,
                ],
                check=True, capture_output=True, text=True, timeout=300,
            )
    except subprocess.CalledProcessError as exc:
        err = (exc.stderr or exc.stdout or str(exc))[-400:]
        raise HTTPException(502, f"Failed to combine dubbed video: {err}")
    finally:
        for tmp in (tmp_video, tmp_audio, tmp_bgm):
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    ts_ms = int(time.time() * 1000)
    dubbed_url = f"/projects/{clean_slug}/{os.path.basename(out_mp4)}?v={ts_ms}"
    out_dur = round(float(ffprobe_duration(out_mp4) or final_dur), 2)

    dub["dubbed_video_url"] = dubbed_url
    plan["dub_session"] = dub
    _save_plan(plan_path, plan)

    log_activity(
        x_user_token,
        "live_dubbing",
        "mux_dubbed_video",
        topic_or_context=plan.get("topic") or clean_slug,
        slug=clean_slug,
        payload={"dubbed_video_url": dubbed_url, "duration": out_dur, "holds_applied": len(all_holds), "takes_used": len(placed)},
    )
    upsert_project_state(
        x_user_token,
        slug=clean_slug,
        title=plan.get("topic") or clean_slug,
        status="working_on",
        last_module="live_dubbing",
        last_action="dubbed_exported",
        video_url=dubbed_url,
    )
    return {
        "ok": True,
        "dubbed_video_url": dubbed_url,
        "duration": out_dur,
        "holds_applied": len(all_holds),
        "takes_used": len(placed),
        "facecam_applied": facecam_applied,
    }
