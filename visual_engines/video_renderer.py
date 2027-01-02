"""Module 6: 1-Click Render (16:9 + 9:16, -14 LUFS Mastering & BGM Auto-Ducking)."""
import json
import os
import shutil
import subprocess
from typing import Optional

from fastapi import APIRouter, File, Header, HTTPException, UploadFile
from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel
from pydub import AudioSegment

from core.cancel_registry import TaskCancelledError, raise_if_cancelled, set_task_progress, task_scope
from core.config import DATA_DIR, EDGE_TTS, LOGO_CIRC, PROJECTS_DIR, ffprobe_duration, synthesize_edge_tts
from core.db import emit_step_log, log_activity, recover_project_plan, upsert_project_state
from core.director_fx import extract_callout_for_scene, propose_short_windows, render_callout_png, scene_has_emphasis
from core.media_accel import detect_video_encoder
from core.schemas import RenderReq
from engines import normalize_render_engine, plan_to_engine_scene, render_with_engine
from voiceover.tts_sync import apply_pronunciation_lexicon

router = APIRouter(tags=["module6"])
DEFAULT_BGM_PATH = os.path.join(DATA_DIR, "bgm_default.mp3")


def _resolve_bgm(pdir: str) -> Optional[str]:
    for cand in (os.path.join(pdir, "bgm.mp3"), DEFAULT_BGM_PATH):
        if os.path.exists(cand) and os.path.getsize(cand) > 0:
            return cand
    return None


@router.get("/api/module6/bgm")
def get_bgm_status(slug: str = ""):
    pdir = os.path.join(PROJECTS_DIR, slug) if slug else ""
    bgm = _resolve_bgm(pdir) if pdir else (DEFAULT_BGM_PATH if os.path.exists(DEFAULT_BGM_PATH) else None)
    return {"has_bgm": bool(bgm), "bgm_name": os.path.basename(bgm) if bgm else None}


@router.post("/api/module6/bgm")
async def upload_bgm(file: UploadFile = File(...), slug: str = ""):
    os.makedirs(DATA_DIR, exist_ok=True)
    target = os.path.join(PROJECTS_DIR, slug, "bgm.mp3") if slug else DEFAULT_BGM_PATH
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as f:
        shutil.copyfileobj(file.file, f)
    return {"ok": True, "bgm_name": file.filename, "scope": slug or "default"}


def _resolve_facecam_info(slug: str) -> dict:
    if not slug:
        return {"has_facecam": False, "facecam_url": "", "source": ""}
    pdir = os.path.join(PROJECTS_DIR, slug)
    fdir = os.path.join(pdir, "facecam")
    for source, fname in (("custom", "custom_facecam.mp4"), ("podcast", "podcast_facecam.mp4")):
        fp = os.path.join(fdir, fname)
        if os.path.exists(fp) and os.path.getsize(fp) > 1024:
            return {
                "has_facecam": True,
                "facecam_url": f"/projects/{slug}/facecam/{fname}?v={int(os.path.getmtime(fp) * 1000)}",
                "source": source,
            }
    return {"has_facecam": False, "facecam_url": "", "source": ""}


@router.get("/api/module6/facecam")
def get_facecam_status(slug: str = ""):
    return _resolve_facecam_info(slug.strip())


@router.post("/api/module6/facecam")
async def upload_facecam(file: UploadFile = File(...), slug: str = ""):
    from core.facecam_pip import extract_facecam_mp4, has_video_stream

    clean_slug = slug.strip()
    if not clean_slug or ".." in clean_slug or "/" in clean_slug:
        raise HTTPException(400, "Valid project slug is required.")
    pdir = os.path.join(PROJECTS_DIR, clean_slug)
    fdir = os.path.join(pdir, "facecam")
    os.makedirs(fdir, exist_ok=True)
    ext = os.path.splitext(file.filename or "facecam.mp4")[1].lower()
    if ext not in (".mp4", ".webm", ".mov", ".m4v", ".mkv"):
        ext = ".mp4"
    raw_tmp = os.path.join(fdir, f"_upload_cam{ext}")
    out_mp4 = os.path.join(fdir, "custom_facecam.mp4")
    try:
        with open(raw_tmp, "wb") as f:
            shutil.copyfileobj(file.file, f)
        if not has_video_stream(raw_tmp):
            raise HTTPException(400, "Uploaded file does not contain a readable video track.")
        dur = extract_facecam_mp4(raw_tmp, out_mp4, max_size=512)
    finally:
        if os.path.exists(raw_tmp):
            try:
                os.remove(raw_tmp)
            except OSError:
                pass
    info = _resolve_facecam_info(clean_slug)
    return {"ok": True, "duration": dur, **info}


@router.delete("/api/module6/facecam")
def delete_facecam(slug: str = ""):
    clean_slug = slug.strip()
    if not clean_slug or ".." in clean_slug or "/" in clean_slug:
        raise HTTPException(400, "Valid project slug is required.")
    fdir = os.path.join(PROJECTS_DIR, clean_slug, "facecam")
    if os.path.isdir(fdir):
        shutil.rmtree(fdir, ignore_errors=True)
    plan_p = os.path.join(PROJECTS_DIR, clean_slug, "plan.json")
    if os.path.exists(plan_p):
        try:
            with open(plan_p, encoding="utf-8") as pf:
                pl = json.load(pf)
            pl["has_facecam"] = False
            pl["facecam_url"] = ""
            with open(plan_p, "w", encoding="utf-8") as pf:
                json.dump(pl, pf, indent=2, ensure_ascii=False)
        except Exception:
            pass
    return {"ok": True, "has_facecam": False, "facecam_url": "", "source": ""}


def _master_audio(synced_wav: str, mastered_wav: str, total_dur: float, bgm_path: Optional[str], bgm_volume: float) -> dict:
    """Apply optional BGM sidechain auto-ducking and -14 LUFS broadcast loudnorm."""
    vol = max(0.02, min(0.45, float(bgm_volume)))
    try:
        if bgm_path and os.path.exists(bgm_path):
            fc = (
                f"[1:a]aloop=loop=-1:size=2000000000,atrim=0:{total_dur:.2f},volume={vol:.3f}[bgm];"
                f"[bgm][0:a]sidechaincompress=threshold=0.02:ratio=6:attack=20:release=250[ducked];"
                f"[0:a][ducked]amix=inputs=2:duration=first:normalize=0,"
                f"loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
            )
            subprocess.run(
                ["ffmpeg", "-y", "-i", synced_wav, "-i", bgm_path, "-filter_complex", fc, "-map", "[aout]", mastered_wav],
                check=True, capture_output=True,
            )
            return {"audio_mastered": True, "lufs_target": -14, "bgm_ducked": True}
        subprocess.run(
            ["ffmpeg", "-y", "-i", synced_wav, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", mastered_wav],
            check=True, capture_output=True,
        )
        return {"audio_mastered": True, "lufs_target": -14, "bgm_ducked": False}
    except Exception:
        return {"audio_mastered": False, "lufs_target": None, "bgm_ducked": False}


@router.post("/api/module6/render")
def module6_render(req: RenderReq, x_user_token: Optional[str] = Header(default="default"), x_task_id: Optional[str] = Header(default="")):
    with task_scope(x_user_token, x_task_id, "render"):
        try:
            return _run_module6_render(req, x_user_token=x_user_token)
        except TaskCancelledError:
            raise HTTPException(499, "Studio render stopped by user.")


def _clip_has_audio(clip_path: str) -> bool:
    if not clip_path or not os.path.exists(clip_path):
        return False
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type", "-of", "csv=p=0", clip_path],
            text=True,
            timeout=10,
        )
        return "audio" in (out or "").lower()
    except Exception:
        return False


def _build_music_only_track(pdir: str, total_dur: float, use_bgm: bool) -> tuple[str, dict]:
    """Build a music-only master WAV (uploaded BGM or generated ambient bed) without Edge-TTS."""
    out_wav = os.path.join(pdir, "_mastered_music_only.wav")
    bgm_path = _resolve_bgm(pdir) if use_bgm else None
    if bgm_path and os.path.exists(bgm_path):
        fade_st = max(0.2, total_dur - 1.8)
        subprocess.run(
            [
                "ffmpeg", "-y", "-stream_loop", "-1", "-i", bgm_path,
                "-t", f"{total_dur:.2f}",
                "-af", f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_st:.2f}:d=1.6,loudnorm=I=-16:TP=-1.5:LRA=11",
                "-ar", "48000", "-ac", "2", out_wav,
            ],
            check=True,
            capture_output=True,
        )
        return out_wav, {"audio_mastered": True, "lufs_target": -16, "bgm_ducked": False, "audio_mode": "music_only"}

    from core.qa_fixer_fx import generate_ambient_bgm

    generate_ambient_bgm(out_wav, total_dur, bgm_db=-18.0, fade_out_sec=1.8)
    return out_wav, {"audio_mastered": True, "lufs_target": -18, "bgm_ducked": False, "audio_mode": "music_only"}


def _build_native_audio_track(pdir: str, clips: list[str], starts: list[float], durs: list[float], total_dur: float, use_bgm: bool, bgm_volume: float) -> tuple[str, dict]:
    """Assemble clips' own native audio tracks cleanly along timeline starts without forced Edge-TTS."""
    native_wav = os.path.join(pdir, "_native_clips_audio.wav")
    master = AudioSegment.silent(duration=int(total_dur * 1000) + 120, frame_rate=48000)
    native_hits = 0
    for idx, cpath in enumerate(clips):
        if not _clip_has_audio(cpath):
            continue
        tmp_seg = os.path.join(pdir, f"_native_seg_{idx}.wav")
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-i", cpath, "-vn", "-ar", "48000", "-ac", "2", "-t", f"{durs[idx]:.2f}", tmp_seg],
                check=True,
                capture_output=True,
                timeout=30,
            )
            seg_audio = AudioSegment.from_file(tmp_seg)
            master = master.overlay(seg_audio, position=max(0, int(starts[idx] * 1000)))
            native_hits += 1
        except Exception:
            continue
        finally:
            if os.path.exists(tmp_seg):
                os.remove(tmp_seg)

    if native_hits == 0 and use_bgm:
        wav, info = _build_music_only_track(pdir, total_dur, use_bgm=True)
        info["audio_mode"] = "native_audio"
        info["native_tracks_used"] = 0
        return wav, info

    master.export(native_wav, format="wav")
    bgm_path = _resolve_bgm(pdir) if use_bgm else None
    mastered_wav = os.path.join(pdir, "_mastered_narration.wav")
    info = _master_audio(native_wav, mastered_wav, total_dur, bgm_path, bgm_volume)
    info["audio_mode"] = "native_audio"
    info["native_tracks_used"] = native_hits
    return (mastered_wav if (info.get("audio_mastered") and os.path.exists(mastered_wav)) else native_wav), info


def _run_module6_render(req: RenderReq, x_user_token: Optional[str] = None):
    raise_if_cancelled()
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    plan_path = os.path.join(pdir, "plan.json")
    plan = recover_project_plan(req.slug, x_user_token, PROJECTS_DIR)
    if not plan:
        raise HTTPException(404, "Project script not found — synthesize a script first.")

    scenes = plan["scenes"]
    render_engine = normalize_render_engine(req.renderEngine or plan.get("renderEngine") or "hyperframes")
    raw_ar = (req.aspectRatio or plan.get("aspectRatio") or "16:9").strip().lower()
    target_ar = raw_ar if raw_ar in ("16:9", "9:16", "both") else "16:9"
    want_16 = target_ar in ("16:9", "both")
    want_9 = target_ar in ("9:16", "both")

    clips = [os.path.join(pdir, "clips", sc["clip"]) for sc in scenes]
    clips_engine = normalize_render_engine(plan["clips_engine"]) if plan.get("clips_engine") and plan.get("clips_engine") != "uploaded" else (plan.get("clips_engine") or "")
    clips_aspect = (plan.get("clips_aspect") or "").strip()
    req_ar_single = "9:16" if target_ar == "9:16" else "16:9"

    # Regenerate scene clips if any are missing OR if the user switched render engine (unless custom clips were uploaded)
    missing_clips = [c for c in clips if not os.path.exists(c)]
    engine_mismatch = (
        clips_engine != "uploaded"
        and (
            (bool(clips_engine) and clips_engine != render_engine)
            or (not clips_engine and not missing_clips and render_engine != "hyperframes")
        )
    )
    if (missing_clips or engine_mismatch) and render_engine not in ("hyperframes", "revideo", "remotion", "explainroo"):
        from core.schemas import GenerateVisualsReq
        from visual_engines.scene_visuals import module4_generate

        reason = f"switching clips engine ({clips_engine or 'legacy'} → {render_engine})" if (engine_mismatch and not missing_clips) else f"generating {len(missing_clips)} missing scene clip(s) via {render_engine}"
        emit_step_log(f"Auto-{reason} ({target_ar})...")
        module4_generate(
            GenerateVisualsReq(
                slug=req.slug,
                renderEngine=render_engine,
                aspectRatio=req_ar_single,
                mode=render_engine,
            ),
            x_user_token=x_user_token,
        )
        plan = recover_project_plan(req.slug, x_user_token, PROJECTS_DIR) or plan
        scenes = plan["scenes"]
        clips_engine = plan.get("clips_engine") or render_engine
        clips_aspect = plan.get("clips_aspect") or req_ar_single

    all_clips_ready = all(os.path.exists(c) for c in clips)
    durs = []
    for idx, sc in enumerate(scenes):
        c = clips[idx]
        if os.path.exists(c):
            durs.append(ffprobe_duration(c))
        else:
            seg_mp3 = os.path.join(pdir, "audio", f"seg_{idx}.mp3")
            if os.path.exists(seg_mp3):
                durs.append(max(4.0, round(ffprobe_duration(seg_mp3) + 0.8, 2)))
            else:
                durs.append(max(6.0, round(len(sc.get("narration", "").split()) / 2.3 + 1.0, 1)))

    # Reuse xfade stitch ONLY when clips match the requested engine (or were custom-uploaded) and aspect.
    raw_audio_mode = (req.audio_mode or plan.get("audio_mode") or "narration").strip().lower()
    audio_mode = raw_audio_mode if raw_audio_mode in ("narration", "music_only", "native_audio") else "narration"

    # For HyperFrames & Remotion (unless custom uploaded clips exist), ALWAYS render ONE unified audio-first composition.
    if render_engine in ("hyperframes", "remotion") and clips_engine != "uploaded":
        use_clip_stitch = False
    elif render_engine == "revideo":
        use_clip_stitch = bool(
            all_clips_ready
            and (clips_engine == "uploaded" or (clips_engine == render_engine and (not clips_aspect or clips_aspect == req_ar_single)))
        )
    else:
        use_clip_stitch = all_clips_ready

    xfade_d = 0.5 if use_clip_stitch else 0.0
    starts = []
    cur = 0.0
    for i, d in enumerate(durs):
        starts.append(cur)
        cur += d - (xfade_d if i < len(durs) - 1 else 0.0)
    total_dur = cur

    synced_wav = os.path.join(pdir, "_synced_narration.wav")
    timing_data = None
    audio_info = {"audio_mastered": False, "lufs_target": None, "bgm_ducked": False, "audio_mode": audio_mode}

    out_16 = os.path.join(pdir, f"{req.slug}_youtube_16x9.mp4")
    out_9 = os.path.join(pdir, f"{req.slug}_reels_9x16.mp4")
    rendered_16 = ""
    rendered_9 = ""
    enc = detect_video_encoder() if req.use_gpu else {"encoder": "libx264", "backend": "cpu", "flags": ["-crf", "18", "-preset", "fast"], "hardware": False}
    magic_shorts = []

    if render_engine == "explainroo":
        from core.config import SIMPLE_VIDEOS_DIR
        from engines.explainroo.adapter import render_explainroo_video

        er_lang = "hi" if str(plan.get("language") or "en").strip().lower().startswith("hi") else "en"
        er_look = (
            (req.explainroo_look or plan.get("explainroo_look") or "").strip().lower()
            or ("paper" if str(plan.get("story_mode") or "").lower() == "paper_sketch" else "studio")
        )
        er_voice = (
            (req.explainroo_voice or plan.get("explainroo_voice") or "").strip()
            or ("hf_alpha" if er_lang == "hi" else "af_heart")
        )
        er_quality = (req.explainroo_quality or plan.get("explainroo_quality") or "fast").strip().lower()
        er_pace = float(req.explainroo_pace or plan.get("explainroo_pace") or 1.0)
        er_ar = "9:16" if (want_9 and not want_16) else "16:9"
        content_lines = "\n\n".join(
            f"## {sc.get('scene_title') or f'Scene {i + 1}'}\n{sc.get('narration') or ''}"
            for i, sc in enumerate(scenes)
        )
        plan["renderEngine"] = "explainroo"
        plan["explainroo_look"] = er_look
        plan["explainroo_voice"] = er_voice
        plan["explainroo_quality"] = er_quality
        plan["explainroo_pace"] = er_pace
        with open(plan_path, "w") as f:
            json.dump(plan, f, indent=2)

        def _er_log(msg: str, pct_val: int) -> None:
            set_task_progress(pct=max(5, min(95, int(pct_val))), stage=f"Explainroo: {msg[:80]}")
            emit_step_log(f"Explainroo: {msg}")

        er_res = render_explainroo_video(
            slug=req.slug,
            topic=plan.get("topic") or req.slug.replace("_", " "),
            content=content_lines,
            angle=plan.get("gap_angle") or plan.get("voice_style") or "",
            theme=er_look,
            aspect_ratio=er_ar,
            voice=er_voice,
            target_seconds=max(45, min(300, int(round(total_dur or 60)))),
            quality=er_quality,
            watermark=False,
            token=x_user_token,
            language=er_lang,
            pace=er_pace,
            music=bool(req.use_bgm),
            generate_sheet=False,
            log_cb=_er_log,
        )
        src_rel = er_res.get("video_url") or ""
        size_tag = "9x16" if er_ar == "9:16" else "16x9"
        src_abs = os.path.join(SIMPLE_VIDEOS_DIR, req.slug, f"{req.slug}_explainroo_{size_tag}.mp4")
        if not os.path.exists(src_abs) and src_rel.startswith("/simple-videos/"):
            src_abs = os.path.join(SIMPLE_VIDEOS_DIR, src_rel[len("/simple-videos/"):])
        if not os.path.exists(src_abs):
            raise HTTPException(500, "Explainroo render did not produce an MP4 output.")

        dst_abs = out_9 if er_ar == "9:16" else out_16
        shutil.copy2(src_abs, dst_abs)
        if er_ar == "9:16":
            rendered_9 = f"/projects/{req.slug}/{req.slug}_reels_9x16.mp4"
        else:
            rendered_16 = f"/projects/{req.slug}/{req.slug}_youtube_16x9.mp4"
        total_dur = max(total_dur, float(ffprobe_duration(dst_abs) or er_res.get("duration") or total_dur))
        audio_info = {
            "audio_mastered": True,
            "lufs_target": -16,
            "bgm_ducked": bool(req.use_bgm),
            "audio_mode": f"kokoro:{er_voice}",
        }
        set_task_progress(pct=92, done=3, total=4, unit="steps", stage="Finalizing Explainroo MP4", remaining_label="1 step left")
        engine_renders = []
        if rendered_16 and os.path.exists(out_16):
            shutil.copy2(out_16, os.path.join(pdir, f"{req.slug}_engine_explainroo_16x9.mp4"))
        if rendered_9 and os.path.exists(out_9):
            shutil.copy2(out_9, os.path.join(pdir, f"{req.slug}_engine_explainroo_9x16.mp4"))
        for eng in ("hyperframes", "revideo", "remotion", "explainroo", "inhouse_animated"):
            for ar_lbl, tag in (("16:9", "16x9"), ("9:16", "9x16")):
                ef = f"{req.slug}_engine_{eng}_{tag}.mp4"
                if os.path.exists(os.path.join(pdir, ef)):
                    engine_renders.append({"engine": eng, "aspectRatio": ar_lbl, "kind": "full", "url": f"/projects/{req.slug}/{ef}"})
                pf = f"{req.slug}_preview_{eng}_{tag}.mp4"
                if os.path.exists(os.path.join(pdir, pf)):
                    engine_renders.append({"engine": eng, "aspectRatio": ar_lbl, "kind": "preview", "url": f"/projects/{req.slug}/{pf}"})
        from core.video_reviewer import review_generated_video

        primary_mp4 = out_16 if (rendered_16 and os.path.exists(out_16)) else (out_9 if (rendered_9 and os.path.exists(out_9)) else "")
        video_review = review_generated_video(
            primary_mp4,
            plan=plan,
            review_dir=os.path.join(pdir, "review"),
            url_prefix=f"/projects/{req.slug}/review",
        ) if primary_mp4 else {"ok": False, "passed": False, "issues": ["No MP4 output"], "frames": []}
        res = {
            "slug": req.slug,
            "renderEngine": "explainroo",
            "aspectRatio": target_ar,
            "audio_mode": audio_info.get("audio_mode"),
            "duration": round(total_dur, 2),
            "video_16x9": rendered_16,
            "video_9x16": rendered_9,
            "engine_renders": engine_renders,
            "encoder": "explainroo",
            "hardware_accel": enc["hardware"],
            "magic_shorts": [],
            "video_review": video_review,
            **audio_info,
        }
        log_activity(x_user_token, "module6_render", "render_video", topic_or_context=plan.get("topic", req.slug), slug=req.slug, payload=res)
        upsert_project_state(
            x_user_token,
            slug=req.slug,
            title=plan.get("topic", req.slug),
            status="working_on",
            last_module="module6_render",
            last_action="rendered",
            video_url=rendered_16 or rendered_9,
        )
        return res

    set_task_progress(pct=15, done=1, total=4, unit="steps", stage="Mixing & mastering audio track", remaining_label="3 steps left")
    if audio_mode == "music_only" and use_clip_stitch:
        emit_step_log(f"Building music-only BGM track ({total_dur:.1f}s) — skipping forced Edge-TTS narration...")
        audio_track, audio_info = _build_music_only_track(pdir, total_dur, use_bgm=req.use_bgm)
    elif audio_mode == "native_audio" and use_clip_stitch:
        emit_step_log(f"Assembling native clip audio tracks ({total_dur:.1f}s) without Edge-TTS override...")
        audio_track, audio_info = _build_native_audio_track(
            pdir, clips, starts, durs, total_dur, use_bgm=req.use_bgm, bgm_volume=req.bgm_volume
        )
    elif render_engine in ("hyperframes", "remotion") and not use_clip_stitch:
        from engines.hyperframes.adapter import build_master_voiceover_and_timing

        audio_dir = os.path.join(pdir, "audio")
        emit_step_log(f"Building audio-first master_voiceover.wav & timing.json ({len(scenes)} beats, +0% natural pace)...")
        timing_data = build_master_voiceover_and_timing(
            audio_dir=audio_dir,
            scenes=scenes,
            title=plan.get("topic") or req.slug,
            voice=plan.get("voice", "en-US-AndrewNeural"),
            fps=30,
            width=1920 if want_16 else 1080,
            height=1080 if want_16 else 1920,
            rate="+0%",
            lexicon_fn=apply_pronunciation_lexicon,
            reuse_existing=True,
        )
        audio_track = timing_data["masterAudioPath"]
        total_dur = float(timing_data["totalDurationSec"])
        starts = [float(b["startSec"]) for b in timing_data["beats"]]
        durs = [float(b["durationSec"]) for b in timing_data["beats"]]
        plan["timing_path"] = os.path.join(audio_dir, "timing.json")
        plan["master_audio_path"] = audio_track
        plan["beat_timings"] = timing_data["beats"]
        audio_info = {"audio_mastered": True, "lufs_target": -16, "bgm_ducked": False}

        bgm_path = _resolve_bgm(pdir) if req.use_bgm else None
        if req.master_audio and bgm_path:
            emit_step_log("Ducking BGM under master_voiceover.wav with 3.0s fade-out...")
            mastered_wav = os.path.join(pdir, "_mastered_narration.wav")
            duck_info = _master_audio(audio_track, mastered_wav, total_dur, bgm_path, req.bgm_volume)
            if duck_info["audio_mastered"] and os.path.exists(mastered_wav):
                audio_track = mastered_wav
                audio_info = duck_info
        elif req.master_audio and (req.use_bgm or plan.get("ambient_sfx", True)):
            from core.qa_fixer_fx import build_sfx_track, generate_ambient_bgm

            emit_step_log("Mixing -24 dB ambient BGM (1.2s fade-in, 3.0s fade-out), transition whooshes & soft card-reveal SFX...")
            amb_wav = os.path.join(pdir, "audio", "_ambient_bgm.wav")
            sfx_wav = os.path.join(pdir, "audio", "_ui_sfx.wav")
            mixed_wav = os.path.join(pdir, "_mastered_narration.wav")
            try:
                generate_ambient_bgm(amb_wav, total_dur, bgm_db=-24.0, fade_out_sec=3.0)
                spec_for_sfx = plan_to_engine_scene(plan, aspect_ratio="16:9" if want_16 else "9:16", durations=durs, fps=30, timing=timing_data)
                card_reveals = [
                    float(rt)
                    for sc_s in (spec_for_sfx.get("scenes") or [])
                    for rt in (sc_s.get("revealTimes") or [])
                ]
                sfx_enabled = bool(getattr(req, "reveal_sfx", True) and plan.get("reveal_sfx", True))
                sfx_made = build_sfx_track(
                    starts[1:],
                    total_dur,
                    sfx_wav,
                    reveal_times=card_reveals,
                    enable_reveal_sfx=sfx_enabled,
                )
                if sfx_made and os.path.exists(sfx_made):
                    fc = "[0:a]loudnorm=I=-15:TP=-1.5:LRA=11[vo];[vo][1:a][2:a]amix=inputs=3:duration=first:normalize=0[aout]"
                    subprocess.run(["ffmpeg", "-y", "-i", audio_track, "-i", amb_wav, "-i", sfx_wav, "-filter_complex", fc, "-map", "[aout]", mixed_wav], check=True, capture_output=True)
                else:
                    fc = "[0:a]loudnorm=I=-15:TP=-1.5:LRA=11[vo];[vo][1:a]amix=inputs=2:duration=first:normalize=0[aout]"
                    subprocess.run(["ffmpeg", "-y", "-i", audio_track, "-i", amb_wav, "-filter_complex", fc, "-map", "[aout]", mixed_wav], check=True, capture_output=True)
                if os.path.exists(mixed_wav):
                    audio_track = mixed_wav
                    audio_info = {"audio_mastered": True, "lufs_target": -15, "bgm_ducked": True}
            except Exception:
                pass
    else:
        emit_step_log(f"Mixing {len(scenes)} narration tracks into timeline WAV ({total_dur:.1f}s)...")
        master = AudioSegment.silent(duration=int(total_dur * 1000) + 100, frame_rate=24000)
        for idx, sc in enumerate(scenes):
            raw_mp3 = os.path.join(pdir, "audio", f"seg_{idx}.mp3")
            spoken = apply_pronunciation_lexicon(sc["narration"])
            adur = synthesize_edge_tts(
                spoken,
                raw_mp3,
                voice=plan.get("voice", "en-US-AndrewNeural"),
                rate="+0%",
                retries=3,
                reuse_valid=True,
            )
            win_start = starts[idx] + 0.2
            win_end = (starts[idx + 1] if idx + 1 < len(scenes) else total_dur - 0.8) - 0.3
            max_dur = max(2.0, win_end - win_start)
            use_file = raw_mp3
            if adur > max_dur:
                tempo = min(1.30, adur / max_dur)
                adj_wav = os.path.join(pdir, "audio", f"seg_{idx}_adj.wav")
                subprocess.run(["ffmpeg", "-y", "-i", raw_mp3, "-filter:a", f"atempo={tempo:.4f}", adj_wav], check=True, capture_output=True)
                use_file = adj_wav
            master = master.overlay(AudioSegment.from_file(use_file), position=int(win_start * 1000))
        master.export(synced_wav, format="wav")

        audio_track = synced_wav
        if req.master_audio:
            emit_step_log("Mastering audio to -14 LUFS + BGM auto-ducking...")
            mastered_wav = os.path.join(pdir, "_mastered_narration.wav")
            bgm_path = _resolve_bgm(pdir) if req.use_bgm else None
            audio_info = _master_audio(synced_wav, mastered_wav, total_dur, bgm_path, req.bgm_volume)
            if audio_info["audio_mastered"] and os.path.exists(mastered_wav):
                audio_track = mastered_wav

    plan["renderEngine"] = render_engine
    plan["audio_mode"] = audio_mode
    plan["timeline"] = [
        {"id": sc.get("id", i + 1), "title": sc.get("scene_title") or f"Scene {i + 1}", "start": round(starts[i], 2), "duration": round(durs[i], 2)}
        for i, sc in enumerate(scenes)
    ]
    with open(plan_path, "w") as f:
        json.dump(plan, f, indent=2)

    v_enc_args = ["-c:v", enc["encoder"], *enc["flags"]]
    bg_png = os.path.join(pdir, "_reel_bg.png")

    def _build_reel_bg():
        bg = Image.new("RGBA", (1080, 1920), (7, 8, 12, 255))
        bd = ImageDraw.Draw(bg)
        f_t = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 64)
        f_b = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 26)
        ht = plan.get("header_title", req.slug.upper())
        hb = plan.get("header_badge", "SYSTEM DESIGN")
        tw = bd.textbbox((0, 0), ht, font=f_t)[2]
        bd.text(((1080 - tw) / 2, 250), ht, font=f_t, fill=(240, 244, 248, 255))
        pw = bd.textbbox((0, 0), hb, font=f_b)[2]
        bd.rounded_rectangle([(1080 - pw) // 2 - 24, 360, (1080 + pw) // 2 + 24, 420], radius=14, fill=(14, 34, 42, 255), outline=(102, 252, 241, 220), width=3)
        bd.text(((1080 - pw) / 2, 376), hb, font=f_b, fill=(102, 252, 241, 255))
        if os.path.exists(LOGO_CIRC):
            lg = Image.open(LOGO_CIRC).convert("RGBA").resize((100, 100), Image.Resampling.LANCZOS)
            bg.paste(lg, (260, 1280), lg)
        bd.text((385, 1300), "DistributedCraft", font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 38), fill=(240, 244, 248, 255))
        bd.text((385, 1350), "@distributedcraft", font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 30), fill=(102, 252, 241, 240))
        bg.convert("RGB").save(bg_png, "PNG")

    if render_engine in ("hyperframes", "revideo", "remotion") and not use_clip_stitch:
        set_task_progress(pct=45, done=2, total=4, unit="steps", stage=f"Rendering {target_ar} timeline via {render_engine}", remaining_label="2 steps left")
        emit_step_log(f"Dispatching unified {target_ar} composition to {render_engine}...")
        try:
            if want_16:
                spec_16 = plan_to_engine_scene(plan, aspect_ratio="16:9", durations=durs, audio_path=audio_track, fps=30, timing=timing_data)
                render_with_engine(render_engine, spec_16, out_16, aspect_ratio="16:9", fps=30, audio_path=audio_track)
                rendered_16 = f"/projects/{req.slug}/{req.slug}_youtube_16x9.mp4"
                emit_step_log(f"Saved {render_engine} 16:9 -> {os.path.basename(out_16)}")
                total_dur = max(total_dur, float(ffprobe_duration(out_16) or total_dur))
            if want_9:
                spec_9 = plan_to_engine_scene(plan, aspect_ratio="9:16", durations=durs, audio_path=audio_track, fps=30, timing=timing_data)
                render_with_engine(render_engine, spec_9, out_9, aspect_ratio="9:16", fps=30, audio_path=audio_track)
                rendered_9 = f"/projects/{req.slug}/{req.slug}_reels_9x16.mp4"
                emit_step_log(f"Saved {render_engine} 9:16 -> {os.path.basename(out_9)}")
                if not want_16:
                    total_dur = max(total_dur, float(ffprobe_duration(out_9) or total_dur))
        except Exception as exc:
            raise HTTPException(500, f"{render_engine} render failed: {exc}")
    else:
        # Detect source clip dimensions (1920x1080 / 1280x720 / 1080x1920)
        clip_w, clip_h = 1280, 720
        try:
            pr = subprocess.check_output(
                ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", clips[0]],
                text=True,
            )
            st0 = (json.loads(pr).get("streams") or [{}])[0]
            if int(st0.get("width") or 0) > 0 and int(st0.get("height") or 0) > 0:
                clip_w, clip_h = int(st0["width"]), int(st0["height"])
        except Exception:
            pass
        clips_are_vertical = clip_h > clip_w
        stitch_w, stitch_h = (1080, 1920) if clips_are_vertical else (clip_w, clip_h)
        fps_str = "30" if clip_w >= 1920 or clips_are_vertical else "24"

        cmd = ["ffmpeg", "-y"]
        for c in clips:
            cmd.extend(["-i", c])
        next_idx = len(clips)

        card_inputs = {}
        if req.motion_cards and not clips_are_vertical:
            for i, sc in enumerate(scenes):
                co = extract_callout_for_scene(sc)
                if co:
                    c_png = os.path.join(pdir, f"_card_{i}.png")
                    render_callout_png(co[0], co[1], c_png)
                    cmd.extend(["-i", c_png])
                    card_inputs[i] = next_idx
                    next_idx += 1

        v_prep = []
        for i in range(len(clips)):
            base_f = f"[{i}:v]scale={stitch_w}:{stitch_h},fps={fps_str}"
            if req.punch_in_zoom and not clips_are_vertical and scene_has_emphasis(scenes[i], i):
                base_f += f",zoompan=z='min(1.10,1+0.0012*in)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={stitch_w}x{stitch_h}:fps={fps_str}"
            if i in card_inputs:
                c_idx = card_inputs[i]
                v_prep.append(f"{base_f},format=yuv420p[vb{i}]")
                v_prep.append(f"[vb{i}][{c_idx}:v]overlay=0:0,fps={fps_str},settb=AVTB,setsar=1,format=yuv420p,setpts=PTS-STARTPTS[v{i}]")
            else:
                v_prep.append(f"{base_f},fps={fps_str},settb=AVTB,setsar=1,format=yuv420p,setpts=PTS-STARTPTS[v{i}]")

        xfades = []
        prev = "[v0]"
        offset = durs[0] - xfade_d
        for i in range(1, len(clips)):
            out_lbl = "[vseq]" if i == len(clips) - 1 else f"[vx{i}]"
            xfades.append(f"{prev}[v{i}]xfade=transition=fade:duration={xfade_d}:offset={offset:.3f}{out_lbl}")
            prev = out_lbl
            offset += durs[i] - xfade_d

        fade_st = max(1.0, total_dur - 0.9)
        if os.path.exists(LOGO_CIRC) and not clips_are_vertical:
            b_idx, a_idx = next_idx, next_idx + 1
            cmd.extend(["-i", LOGO_CIRC, "-i", audio_track])
            badge_x = max(40, stitch_w - 160)
            badge_y = max(40, stitch_h - 160)
            fc = ";".join(v_prep + xfades + [
                f"[{b_idx}:v]scale=80:80[badge]",
                f"{prev}[badge]overlay={badge_x}:{badge_y},fade=t=out:st={fade_st:.2f}:d=0.9,format=yuv420p[v]",
            ])
        else:
            a_idx = next_idx
            cmd.extend(["-i", audio_track])
            fc = ";".join(v_prep + xfades + [f"{prev}fade=t=out:st={fade_st:.2f}:d=0.9,format=yuv420p[v]"])

        # Stitch only what was requested to keep CPU/GPU/RAM minimal
        if want_16 or not clips_are_vertical:
            stitch_target = out_16 if want_16 else os.path.join(pdir, "_tmp_16_for_9.mp4")
            cmd.extend(["-filter_complex", fc, "-map", "[v]", "-map", f"{a_idx}:a",
                        *v_enc_args, "-c:a", "aac", "-b:a", "192k",
                        "-t", f"{total_dur:.2f}", stitch_target])
            emit_step_log(f"Stitching {len(clips)} scenes ({enc['encoder']}, {stitch_w}x{stitch_h}, 0.5s xfade)...")
            set_task_progress(pct=50, done=2, total=4, unit="steps", stage=f"Stitching {len(clips)} scenes", remaining_label="2 steps left")
            try:
                subprocess.run(cmd, check=True, capture_output=True, text=True)
            except subprocess.CalledProcessError as exc:
                err_tail = (exc.stderr or "")[-350:]
                raise HTTPException(500, f"Scene stitch FFmpeg render failed: {err_tail}")
            if want_16:
                rendered_16 = f"/projects/{req.slug}/{req.slug}_youtube_16x9.mp4"

            if want_9:
                emit_step_log("Exporting 9:16 vertical Reels / Shorts MP4...")
                _build_reel_bg()
                subprocess.run([
                    "ffmpeg", "-y", "-loop", "1", "-i", bg_png, "-i", stitch_target,
                    "-filter_complex", "[1:v]scale=1080:608[vid];[0:v][vid]overlay=0:580:shortest=1[v]",
                    "-map", "[v]", "-map", "1:a", *v_enc_args,
                    "-pix_fmt", "yuv420p", "-c:a", "copy", out_9
                ], check=True)
                rendered_9 = f"/projects/{req.slug}/{req.slug}_reels_9x16.mp4"
                if not want_16 and os.path.exists(stitch_target):
                    os.remove(stitch_target)
        else:
            # Native vertical scenes stitched straight to 9:16 out_9
            cmd.extend(["-filter_complex", fc, "-map", "[v]", "-map", f"{a_idx}:a",
                        *v_enc_args, "-c:a", "aac", "-b:a", "192k",
                        "-t", f"{total_dur:.2f}", out_9])
            emit_step_log(f"Stitching {len(clips)} vertical scenes natively ({stitch_w}x{stitch_h})...")
            try:
                subprocess.run(cmd, check=True, capture_output=True, text=True)
            except subprocess.CalledProcessError as exc:
                err_tail = (exc.stderr or "")[-350:]
                raise HTTPException(500, f"9:16 FFmpeg stitch failed: {err_tail}")
            rendered_9 = f"/projects/{req.slug}/{req.slug}_reels_9x16.mp4"

    magic_shorts = []
    set_task_progress(pct=90, done=3, total=4, unit="steps", stage="Finalizing MP4 & thumbnails", remaining_label="1 step left")
    if req.magic_shorts and rendered_9:
        for sw in propose_short_windows(scenes, starts, durs, max_shorts=3):
            s_out = os.path.join(pdir, f"{req.slug}_short_{sw['id']}.mp4")
            try:
                subprocess.run([
                    "ffmpeg", "-y", "-ss", f"{sw['start']:.2f}", "-t", f"{sw['duration']:.2f}", "-i", out_9,
                    "-c:v", "copy", "-c:a", "copy", s_out,
                ], check=True, capture_output=True)
                magic_shorts.append({
                    **sw,
                    "video_url": f"/projects/{req.slug}/{req.slug}_short_{sw['id']}.mp4",
                })
            except Exception:
                continue
        plan["magic_shorts"] = magic_shorts
        with open(plan_path, "w") as f:
            json.dump(plan, f, indent=2)

    # Track engine render URL without duplicating identical final MP4 files on disk
    engine_renders = []
    if rendered_16 and os.path.exists(out_16):
        engine_renders.append({"engine": render_engine, "aspectRatio": "16:9", "kind": "full", "url": rendered_16})
    if rendered_9 and os.path.exists(out_9):
        engine_renders.append({"engine": render_engine, "aspectRatio": "9:16", "kind": "full", "url": rendered_9})

    for eng in ("hyperframes", "revideo", "remotion", "explainroo", "comfyui_wan22", "inhouse_animated"):
        for ar_lbl, tag in (("16:9", "16x9"), ("9:16", "9x16")):
            ef = f"{req.slug}_engine_{eng}_{tag}.mp4"
            if os.path.exists(os.path.join(pdir, ef)) and eng != render_engine:
                engine_renders.append({"engine": eng, "aspectRatio": ar_lbl, "kind": "full", "url": f"/projects/{req.slug}/{ef}"})
            pf = f"{req.slug}_preview_{eng}_{tag}.mp4"
            if os.path.exists(os.path.join(pdir, pf)):
                engine_renders.append({"engine": eng, "aspectRatio": ar_lbl, "kind": "preview", "url": f"/projects/{req.slug}/{pf}"})

    # Optional Bottom-Left / Bottom-Right Facecam PiP Overlay (only runs when user recorded/attached a facecam)
    facecam_applied = False
    if bool(getattr(req, "include_facecam", True)):
        from core.facecam_pip import build_synced_facecam_from_beats, overlay_facecam_pip

        cam_tmp_track = os.path.join(pdir, "_tmp_facecam_track.mp4")
        try:
            cam_src = build_synced_facecam_from_beats(pdir, plan, cam_tmp_track)
            if cam_src and os.path.exists(cam_src):
                cam_pos = str(getattr(req, "facecam_position", "bottom_left") or "bottom_left").strip().lower()
                emit_step_log(f"Compositing optional {cam_pos.replace('_', '-')} facecam bubble ({req.facecam_shape})...")
                for target_mp4 in (out_16 if rendered_16 and os.path.exists(out_16) else "", out_9 if rendered_9 and os.path.exists(out_9) else ""):
                    if not target_mp4:
                        continue
                    tmp_pip = target_mp4 + ".pip.tmp.mp4"
                    overlay_facecam_pip(
                        target_mp4,
                        cam_src,
                        tmp_pip,
                        shape=getattr(req, "facecam_shape", "circle") or "circle",
                        position=cam_pos,
                    )
                    os.replace(tmp_pip, target_mp4)
                facecam_applied = True
        except Exception as cam_exc:
            emit_step_log(f"Note: Facecam PiP overlay skipped ({cam_exc})")
        finally:
            if os.path.exists(cam_tmp_track):
                try:
                    os.remove(cam_tmp_track)
                except OSError:
                    pass

    from core.video_reviewer import review_generated_video
    from core.cleanup import cleanup_project_intermediates

    primary_mp4 = out_16 if (rendered_16 and os.path.exists(out_16)) else (out_9 if (rendered_9 and os.path.exists(out_9)) else "")
    video_review = review_generated_video(
        primary_mp4,
        plan=plan,
        review_dir=os.path.join(pdir, "review"),
        url_prefix=f"/projects/{req.slug}/review",
    ) if primary_mp4 else {"ok": False, "passed": False, "issues": ["No MP4 output"], "frames": []}

    # Prune heavy temporary WAVs and render scratch caches right after final export
    cleanup_project_intermediates(pdir, keep_audio_mp3=True, keep_script_files=True)

    res = {
        "slug": req.slug,
        "renderEngine": render_engine,
        "aspectRatio": target_ar,
        "audio_mode": audio_mode,
        "duration": round(total_dur, 2),
        "video_16x9": rendered_16,
        "video_9x16": rendered_9,
        "engine_renders": engine_renders,
        "encoder": render_engine if (render_engine in ("hyperframes", "revideo", "remotion") and not use_clip_stitch) else enc["encoder"],
        "hardware_accel": enc["hardware"],
        "magic_shorts": magic_shorts,
        "video_review": video_review,
        "facecam_applied": facecam_applied,
        **audio_info,
    }
    log_activity(x_user_token, "module6_render", "render_video", topic_or_context=plan.get("topic", req.slug), slug=req.slug, payload=res)
    upsert_project_state(
        x_user_token,
        slug=req.slug,
        title=plan.get("topic", req.slug),
        status="working_on",
        last_module="module6_render",
        last_action="rendered",
        video_url=rendered_16 or rendered_9,
    )
    return res


class PreviewEnginesReq(BaseModel):
    slug: str
    scene_index: int = 0
    aspectRatio: str = "16:9"
    engines: Optional[list] = None


@router.post("/api/module6/preview_engines")
def preview_across_engines(req: PreviewEnginesReq, x_user_token: Optional[str] = Header(default="default"), x_task_id: Optional[str] = Header(default="")):
    """Sequentially render a single sample scene across hyperframes, revideo & 2.5D CPU for side-by-side look testing."""
    with task_scope(x_user_token, x_task_id, "compare"):
        try:
            return _run_preview_across_engines(req, x_user_token=x_user_token)
        except TaskCancelledError:
            raise HTTPException(499, "Engine comparison stopped by user.")


def _run_preview_across_engines(req: PreviewEnginesReq, x_user_token: Optional[str] = None):
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    plan = recover_project_plan(req.slug, x_user_token, PROJECTS_DIR)
    if not plan:
        raise HTTPException(404, "Project script not found — synthesize a script first.")

    scenes = plan.get("scenes") or []
    if not scenes:
        raise HTTPException(400, "Project has no scenes")
    sidx = max(0, min(len(scenes) - 1, int(req.scene_index or 0)))
    sc = scenes[sidx]

    ar = "9:16" if (req.aspectRatio or "").strip() == "9:16" else "16:9"
    ar_tag = "9x16" if ar == "9:16" else "16x9"
    audio_mp3 = os.path.join(pdir, "audio", f"seg_{sidx}.mp3")
    audio_src = audio_mp3 if os.path.exists(audio_mp3) else ""
    dur = max(4.0, round(ffprobe_duration(audio_src) + 0.8, 1)) if audio_src else 6.0

    req_engines = [normalize_render_engine(e) for e in (req.engines or ["remotion", "hyperframes", "revideo", "inhouse_animated"])]
    durs = [dur] * len(scenes)
    previews = []

    for eng in req_engines:
        out_name = f"{req.slug}_preview_{eng}_{ar_tag}.mp4"
        out_path = os.path.join(pdir, out_name)
        emit_step_log(f"Comparison preview ({eng} • {ar} • Scene {sidx + 1})...")
        try:
            if eng in ("hyperframes", "revideo", "remotion"):
                spec = plan_to_engine_scene(plan, aspect_ratio=ar, scene_index=sidx, durations=durs, audio_path=audio_src, fps=30)
                render_with_engine(eng, spec, out_path, aspect_ratio=ar, fps=30, audio_path=audio_src)
            else:
                from visual_engines.scene_visuals import _render_inhouse_scene_clip

                raw_vid = os.path.join(pdir, f"_tmp_2d_prev_{ar_tag}.mp4")
                _render_inhouse_scene_clip(sc, plan.get("topic", req.slug), raw_vid, dur_s=dur)
                if ar == "9:16":
                    vf = "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=#07080c"
                else:
                    vf = "scale=1280:720"
                if audio_src:
                    subprocess.run([
                        "ffmpeg", "-y", "-i", raw_vid, "-i", audio_src,
                        "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", out_path,
                    ], check=True, capture_output=True)
                else:
                    subprocess.run([
                        "ffmpeg", "-y", "-i", raw_vid, "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", out_path,
                    ], check=True, capture_output=True)
                if os.path.exists(raw_vid):
                    os.remove(raw_vid)

            previews.append({
                "engine": eng,
                "aspectRatio": ar,
                "kind": "preview",
                "scene_index": sidx,
                "duration": dur,
                "url": f"/projects/{req.slug}/{out_name}",
                "ok": True,
            })
        except Exception as exc:
            previews.append({"engine": eng, "aspectRatio": ar, "kind": "preview", "ok": False, "error": str(exc)[:240]})

    return {"slug": req.slug, "scene_index": sidx, "aspectRatio": ar, "previews": previews}
