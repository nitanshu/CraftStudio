"""Module 6: 1-Click Render (16:9 + 9:16, -14 LUFS Mastering & BGM Auto-Ducking)."""
import json
import os
import shutil
import subprocess
from typing import Optional

from fastapi import APIRouter, File, Header, HTTPException, UploadFile
from PIL import Image, ImageDraw, ImageFont
from pydub import AudioSegment

from core.config import DATA_DIR, EDGE_TTS, LOGO_CIRC, PROJECTS_DIR, ffprobe_duration
from core.db import emit_step_log, log_activity, upsert_project_state
from core.director_fx import extract_callout_for_scene, propose_short_windows, render_callout_png, scene_has_emphasis
from core.media_accel import detect_video_encoder
from core.schemas import RenderReq
from engines import normalize_render_engine, plan_to_engine_scene, render_with_engine
from modules.module5_voiceover import apply_pronunciation_lexicon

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
def module6_render(req: RenderReq, x_user_token: Optional[str] = Header(default="default")):
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    plan_path = os.path.join(pdir, "plan.json")
    if not os.path.exists(plan_path):
        raise HTTPException(404, "Project plan.json not found")
    with open(plan_path) as f:
        plan = json.load(f)

    scenes = plan["scenes"]
    render_engine = normalize_render_engine(req.renderEngine or plan.get("renderEngine") or "three_webgl")
    clips = [os.path.join(pdir, "clips", sc["clip"]) for sc in scenes]

    # Auto-generate missing scene clips right inside Renderer when three_webgl / stock / fallback is selected
    missing_clips = [c for c in clips if not os.path.exists(c)]
    if missing_clips and render_engine not in ("hyperframes", "revideo"):
        from core.schemas import GenerateVisualsReq
        from modules.module4_visuals import module4_generate

        emit_step_log(f"Auto-generating {len(missing_clips)} missing scene clip(s) via {render_engine}...")
        module4_generate(
            GenerateVisualsReq(slug=req.slug, renderEngine=render_engine, mode=render_engine),
            x_user_token=x_user_token,
        )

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

    xfade_d = 0.0 if render_engine in ("hyperframes", "revideo") else 0.5
    starts = []
    cur = 0.0
    for i, d in enumerate(durs):
        starts.append(cur)
        cur += d - (xfade_d if i < len(durs) - 1 else 0.0)
    total_dur = cur

    synced_wav = os.path.join(pdir, "_synced_narration.wav")
    emit_step_log(f"Mixing {len(scenes)} narration tracks into timeline WAV ({total_dur:.1f}s)...")
    master = AudioSegment.silent(duration=int(total_dur * 1000) + 100, frame_rate=24000)
    for idx, sc in enumerate(scenes):
        raw_mp3 = os.path.join(pdir, "audio", f"seg_{idx}.mp3")
        if not os.path.exists(raw_mp3):
            os.makedirs(os.path.join(pdir, "audio"), exist_ok=True)
            spoken = apply_pronunciation_lexicon(sc["narration"])
            subprocess.run([EDGE_TTS, "--voice", plan.get("voice", "en-US-GuyNeural"), "--text", spoken, "--write-media", raw_mp3], check=True)
        win_start = starts[idx] + 0.2
        win_end = (starts[idx + 1] if idx + 1 < len(scenes) else total_dur - 0.8) - 0.3
        max_dur = max(2.0, win_end - win_start)
        adur = ffprobe_duration(raw_mp3)
        use_file = raw_mp3
        if adur > max_dur:
            tempo = min(1.30, adur / max_dur)
            adj_wav = os.path.join(pdir, "audio", f"seg_{idx}_adj.wav")
            subprocess.run(["ffmpeg", "-y", "-i", raw_mp3, "-filter:a", f"atempo={tempo:.4f}", adj_wav], check=True, capture_output=True)
            use_file = adj_wav
        master = master.overlay(AudioSegment.from_file(use_file), position=int(win_start * 1000))
    master.export(synced_wav, format="wav")

    audio_track = synced_wav
    audio_info = {"audio_mastered": False, "lufs_target": None, "bgm_ducked": False}
    if req.master_audio:
        emit_step_log("Mastering audio to -14 LUFS + BGM auto-ducking...")
        mastered_wav = os.path.join(pdir, "_mastered_narration.wav")
        bgm_path = _resolve_bgm(pdir) if req.use_bgm else None
        audio_info = _master_audio(synced_wav, mastered_wav, total_dur, bgm_path, req.bgm_volume)
        if audio_info["audio_mastered"] and os.path.exists(mastered_wav):
            audio_track = mastered_wav

    plan["timeline"] = [
        {"id": sc.get("id", i + 1), "title": sc.get("scene_title") or f"Scene {i + 1}", "start": round(starts[i], 2), "duration": round(durs[i], 2)}
        for i, sc in enumerate(scenes)
    ]
    with open(plan_path, "w") as f:
        json.dump(plan, f, indent=2)

    out_16 = os.path.join(pdir, f"{req.slug}_youtube_16x9.mp4")
    out_9 = os.path.join(pdir, f"{req.slug}_reels_9x16.mp4")

    enc = detect_video_encoder() if req.use_gpu else {"encoder": "libx264", "backend": "cpu", "flags": ["-crf", "18", "-preset", "fast"], "hardware": False}
    v_enc_args = ["-c:v", enc["encoder"], *enc["flags"]]

    if render_engine in ("hyperframes", "revideo"):
        emit_step_log(f"Dispatching full 16:9 & 9:16 composition to {render_engine}...")
        spec_16 = plan_to_engine_scene(plan, aspect_ratio="16:9", durations=durs, audio_path=audio_track, fps=30)
        spec_9 = plan_to_engine_scene(plan, aspect_ratio="9:16", durations=durs, audio_path=audio_track, fps=30)
        try:
            render_with_engine(render_engine, spec_16, out_16, aspect_ratio="16:9", fps=30, audio_path=audio_track)
            emit_step_log(f"Saved {render_engine} 16:9 YouTube -> {os.path.basename(out_16)}")
            render_with_engine(render_engine, spec_9, out_9, aspect_ratio="9:16", fps=30, audio_path=audio_track)
            emit_step_log(f"Saved {render_engine} 9:16 Reels -> {os.path.basename(out_9)}")
            total_dur = max(total_dur, float(ffprobe_duration(out_16) or total_dur))
        except Exception as exc:
            raise HTTPException(500, f"{render_engine} render failed: {exc}")
        bg_png = os.path.join(pdir, "_reel_bg.png")
    else:
        cmd = ["ffmpeg", "-y"]
        for c in clips:
            cmd.extend(["-i", c])
        next_idx = len(clips)

        card_inputs = {}
        if req.motion_cards:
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
            base_f = f"[{i}:v]scale=1280:720,fps=24"
            if req.punch_in_zoom and scene_has_emphasis(scenes[i], i):
                base_f += ",zoompan=z='min(1.10,1+0.0012*in)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=24"
            if i in card_inputs:
                c_idx = card_inputs[i]
                v_prep.append(f"{base_f},format=yuv420p[vb{i}]")
                v_prep.append(f"[vb{i}][{c_idx}:v]overlay=0:0,fps=24,settb=AVTB,setsar=1,format=yuv420p,setpts=PTS-STARTPTS[v{i}]")
            else:
                v_prep.append(f"{base_f},fps=24,settb=AVTB,setsar=1,format=yuv420p,setpts=PTS-STARTPTS[v{i}]")

        xfades = []
        prev = "[v0]"
        offset = durs[0] - xfade_d
        for i in range(1, len(clips)):
            out_lbl = "[vseq]" if i == len(clips) - 1 else f"[vx{i}]"
            xfades.append(f"{prev}[v{i}]xfade=transition=fade:duration={xfade_d}:offset={offset:.3f}{out_lbl}")
            prev = out_lbl
            offset += durs[i] - xfade_d

        fade_st = max(1.0, total_dur - 0.9)
        if os.path.exists(LOGO_CIRC):
            b_idx, a_idx = next_idx, next_idx + 1
            cmd.extend(["-i", LOGO_CIRC, "-i", audio_track])
            fc = ";".join(v_prep + xfades + [
                f"[{b_idx}:v]scale=80:80[badge]",
                f"[vseq][badge]overlay=1120:560,fade=t=out:st={fade_st:.2f}:d=0.9,format=yuv420p[v]",
            ])
        else:
            a_idx = next_idx
            cmd.extend(["-i", audio_track])
            fc = ";".join(v_prep + xfades + [f"[vseq]fade=t=out:st={fade_st:.2f}:d=0.9,format=yuv420p[v]"])

        cmd.extend(["-filter_complex", fc, "-map", "[v]", "-map", f"{a_idx}:a",
                    *v_enc_args, "-c:a", "aac", "-b:a", "192k",
                    "-t", f"{total_dur:.2f}", out_16])
        emit_step_log(f"Running FFmpeg 16:9 render ({enc['encoder']}, {len(clips)} clips, 0.5s xfade)...")
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as exc:
            err_tail = (exc.stderr or "")[-350:]
            raise HTTPException(500, f"16:9 FFmpeg render failed: {err_tail}")
        emit_step_log("Compositing 9:16 vertical Reels / Shorts MP4...")

        bg_png = os.path.join(pdir, "_reel_bg.png")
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

        subprocess.run([
            "ffmpeg", "-y", "-loop", "1", "-i", bg_png, "-i", out_16,
            "-filter_complex", "[1:v]scale=1080:608[vid];[0:v][vid]overlay=0:580:shortest=1[v]",
            "-map", "[v]", "-map", "1:a", *v_enc_args,
            "-pix_fmt", "yuv420p", "-c:a", "copy", out_9
        ], check=True)

    magic_shorts = []
    if req.magic_shorts:
        for sw in propose_short_windows(scenes, starts, durs, max_shorts=3):
            s_out = os.path.join(pdir, f"{req.slug}_short_{sw['id']}.mp4")
            try:
                if render_engine in ("hyperframes", "revideo") and os.path.exists(out_9):
                    subprocess.run([
                        "ffmpeg", "-y", "-ss", f"{sw['start']:.2f}", "-t", f"{sw['duration']:.2f}", "-i", out_9,
                        "-c:v", "copy", "-c:a", "copy", s_out,
                    ], check=True, capture_output=True)
                else:
                    subprocess.run([
                        "ffmpeg", "-y", "-loop", "1", "-i", bg_png,
                        "-ss", f"{sw['start']:.2f}", "-t", f"{sw['duration']:.2f}", "-i", out_16,
                        "-filter_complex", "[1:v]scale=1080:608[vid];[0:v][vid]overlay=0:580:shortest=1[v]",
                        "-map", "[v]", "-map", "1:a", *v_enc_args,
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", s_out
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

    res = {
        "slug": req.slug,
        "renderEngine": render_engine,
        "duration": round(total_dur, 2),
        "video_16x9": f"/projects/{req.slug}/{req.slug}_youtube_16x9.mp4",
        "video_9x16": f"/projects/{req.slug}/{req.slug}_reels_9x16.mp4",
        "encoder": render_engine if render_engine in ("hyperframes", "revideo") else enc["encoder"],
        "hardware_accel": enc["hardware"],
        "magic_shorts": magic_shorts,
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
        video_url=res["video_16x9"],
    )
    return res
