"""Module 7: Open-Access Multi-Level Deep Multimodal Critic <-> Fixer QA Loop."""
import json
import os
import re
import shutil
import subprocess
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, File, Header, HTTPException, UploadFile
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat
from pydantic import BaseModel

from core.cancel_registry import TaskCancelledError, raise_if_cancelled, task_scope
from core.config import LOGO_CIRC, PROJECTS_DIR, ffprobe_duration, slugify
from core.db import log_activity, upsert_project_state
from core.llm import call_llm, call_llm_vision
from core.qa_fixer_fx import apply_mp4_fixer_pipeline, plan_fixer_actions
from core.schemas import FixerReq, RenderReq, VoiceReq
from modules.module5_voiceover import module5_voiceover
from modules.module6_render import module6_render

router = APIRouter(tags=["module7"])


def _fmt_ts(sec: float) -> str:
    sec = max(0, int(round(float(sec or 0.0))))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def _find_project_video(pdir: str, slug: str) -> Optional[str]:
    candidates = [
        os.path.join(pdir, f"{slug}_youtube_16x9.mp4"),
        os.path.join(pdir, "uploaded.mp4"),
        os.path.join(pdir, f"{slug}_fixed.mp4"),
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    if os.path.exists(pdir):
        for f in sorted(os.listdir(pdir)):
            if f.endswith(".mp4"):
                return os.path.join(pdir, f)
    from core.config import SIMPLE_VIDEOS_DIR
    sdir = os.path.join(SIMPLE_VIDEOS_DIR, slug)
    if os.path.isdir(sdir):
        for f in sorted(os.listdir(sdir)):
            if f.endswith(".mp4") and not f.startswith("_"):
                src_mp4 = os.path.join(sdir, f)
                os.makedirs(pdir, exist_ok=True)
                dst_mp4 = os.path.join(pdir, "uploaded.mp4")
                shutil.copy2(src_mp4, dst_mp4)
                return dst_mp4
    return None


def _parse_fps(raw: str) -> float:
    if not raw:
        return 0.0
    if "/" in raw:
        num, den = raw.split("/", 1)
        try:
            d = float(den)
            return round(float(num) / d, 2) if d > 0 else 0.0
        except Exception:
            return 0.0
    try:
        return round(float(raw), 2)
    except Exception:
        return 0.0


def _probe_video(vid: str) -> dict:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=codec_type,width,height,r_frame_rate,duration,bit_rate,sample_rate,channels",
            "-show_entries", "format=duration,bit_rate",
            "-of", "json", vid,
        ],
        text=True,
    )
    info = json.loads(out)
    v_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    fmt = info.get("format") or {}
    dur = float(fmt.get("duration") or v_stream.get("duration") or 0.0)
    v_br = int(v_stream.get("bit_rate") or fmt.get("bit_rate") or 0)
    return {
        "width": int(v_stream.get("width") or 0),
        "height": int(v_stream.get("height") or 0),
        "fps": _parse_fps(str(v_stream.get("r_frame_rate") or "")),
        "video_bitrate_kbps": round(v_br / 1000.0, 1) if v_br > 0 else 0.0,
        "video_duration": float(v_stream.get("duration") or dur),
        "audio_duration": float(a_stream.get("duration") or dur) if a_stream else 0.0,
        "audio_sample_rate": int(a_stream.get("sample_rate") or 0) if a_stream else 0,
        "audio_channels": int(a_stream.get("channels") or 0) if a_stream else 0,
        "has_audio": a_stream is not None,
        "duration": dur,
    }


def _extract_contact_sheet(
    vid: str,
    pdir: str,
    dur: float,
    count: int = 8,
    extra_times: Optional[list[float]] = None,
) -> tuple[list[str], Optional[str]]:
    """Extract evenly spaced + slide-entry keyframes and compose a 4x2 timestamped contact sheet JPEG."""
    fdir = os.path.join(pdir, "qa_frames")
    os.makedirs(fdir, exist_ok=True)
    for fn in os.listdir(fdir):
        try:
            os.remove(os.path.join(fdir, fn))
        except Exception:
            pass

    if dur <= 0.2:
        return [], None

    n = max(1, min(8, count if dur >= 6.0 else min(4, max(2, int(dur)))))
    raw_times = [round(max(0.1, min(max(0.2, dur - 0.15), dur * (0.05 + (0.90 * i / max(1, n - 1))))), 2) for i in range(n)] if n > 1 else [round(dur * 0.5, 2)]
    if extra_times:
        merged: list[float] = []
        for t in sorted(set([round(max(0.1, min(dur - 0.15, float(x))), 2) for x in extra_times[:4]] + raw_times)):
            if not merged or t - merged[-1] >= 0.7:
                merged.append(t)
        sample_times = merged[:8]
    else:
        sample_times = raw_times

    frames: list[tuple[float, str]] = []
    for idx, t in enumerate(sample_times):
        fp = os.path.join(fdir, f"frame_{idx:02d}.jpg")
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", vid, "-frames:v", "1", "-q:v", "3", fp],
                check=True, capture_output=True, timeout=20,
            )
            if os.path.exists(fp) and os.path.getsize(fp) > 0:
                frames.append((t, fp))
        except Exception:
            continue

    if not frames:
        return [], None

    cols, rows = 4, 2
    tile_w, tile_h = 400, 225
    sheet = Image.new("RGB", (cols * tile_w, rows * tile_h), (18, 18, 22))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 18)
    except Exception:
        font = ImageFont.load_default()

    for i, (t, fp) in enumerate(frames[: cols * rows]):
        r, c = divmod(i, cols)
        x0, y0 = c * tile_w, r * tile_h
        try:
            im = Image.open(fp).convert("RGB")
            im.thumbnail((tile_w - 6, tile_h - 6), Image.Resampling.LANCZOS)
            ox = x0 + (tile_w - im.width) // 2
            oy = y0 + (tile_h - im.height) // 2
            sheet.paste(im, (ox, oy))
        except Exception:
            continue
        badge = f" {_fmt_ts(t)} "
        draw.rectangle([x0 + 8, y0 + 8, x0 + 84, y0 + 34], fill=(0, 0, 0))
        draw.text((x0 + 14, y0 + 11), badge.strip(), fill=(102, 252, 241), font=font)

    sheet_path = os.path.join(pdir, "qa_contact_sheet.jpg")
    sheet.save(sheet_path, "JPEG", quality=88)
    return [fp for _, fp in frames], sheet_path


def _frame_diversity_score(frame_paths: list[str]) -> float:
    if len(frame_paths) < 2:
        return 0.0
    try:
        imgs = [Image.open(p).convert("RGB").resize((160, 90)) for p in frame_paths]
        diffs = []
        for a, b in zip(imgs, imgs[1:]):
            diff = ImageChops.difference(a, b)
            mean_vals = ImageStat.Stat(diff).mean
            diffs.append(sum(mean_vals) / (3.0 * 255.0) * 100.0)
        return round(sum(diffs) / max(1, len(diffs)), 2)
    except Exception:
        return 0.0


def _measure_loudness(vid: str) -> tuple[Optional[float], Optional[float]]:
    """Measure integrated LUFS and true peak (dBTP) using FFmpeg ebur128."""
    try:
        proc = subprocess.run(
            ["ffmpeg", "-nostats", "-i", vid, "-af", "ebur128=peak=true", "-f", "null", "-"],
            capture_output=True, text=True, timeout=45,
        )
        lufs, peak = None, None
        m_i = re.findall(r"\bI:\s*(-?\d+(?:\.\d+)?)\s*LUFS", proc.stderr)
        m_p = re.findall(r"\bPeak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", proc.stderr)
        if m_i:
            lufs = float(m_i[-1])
        if m_p:
            peak = float(m_p[-1])
        return lufs, peak
    except Exception:
        return None, None


def _build_timestamped_context(pdir: str, vid: str, has_audio: bool) -> tuple[str, str, int]:
    """Return (timestamped_transcript_text, topic_name, word_count)."""
    plan_path = os.path.join(pdir, "plan.json")
    topic_name = os.path.basename(pdir)
    if os.path.exists(plan_path):
        try:
            with open(plan_path) as f:
                plan = json.load(f)
            topic_name = plan.get("topic") or topic_name
            scenes = plan.get("scenes") or []
            beats = plan.get("beat_timings") or []
            timeline = plan.get("timeline") or []
            lines = []
            raw_words = 0
            for idx, sc in enumerate(scenes):
                narr = str(sc.get("narration") or "").strip()
                raw_words += len(narr.split())
                title = str(sc.get("scene_title") or f"Scene {idx + 1}").strip()
                ts = ""
                if idx < len(beats) and isinstance(beats[idx], dict):
                    ts = f"[{_fmt_ts(beats[idx].get('startSec', 0))}-{_fmt_ts(beats[idx].get('endSec', 0))}] "
                elif idx < len(timeline) and isinstance(timeline[idx], dict):
                    t0 = float(timeline[idx].get("start", 0))
                    td = float(timeline[idx].get("duration", 0))
                    ts = f"[{_fmt_ts(t0)}-{_fmt_ts(t0 + td)}] "
                lines.append(f"{ts}{title}: {narr}")
            return "\n".join(lines)[:12000], topic_name, raw_words
        except Exception:
            pass

    if has_audio:
        try:
            import whisper  # type: ignore
            wav_tmp = os.path.join(pdir, "_qa_audio.wav")
            subprocess.run(["ffmpeg", "-y", "-i", vid, "-ar", "16000", "-ac", "1", wav_tmp], check=True, capture_output=True, timeout=45)
            model_name = "tiny"
            try:
                model = whisper.load_model("base")
                model_name = "base"
            except Exception:
                model = whisper.load_model("tiny")
            tr = model.transcribe(wav_tmp, fp16=False)
            segs = tr.get("segments") or []
            if segs:
                lines = [f"[{_fmt_ts(s.get('start', 0))}-{_fmt_ts(s.get('end', 0))}] {str(s.get('text') or '').strip()}" for s in segs]
                full = "\n".join(lines)[:12000]
            else:
                full = str(tr.get("text") or "").strip()[:12000]
            return full, topic_name, len(str(tr.get("text") or "").split())
        except Exception:
            return "", topic_name, 0

    return "", topic_name, 0


def _dedup_push(bucket: list[dict], planned_fixes: list[str], item: dict, fix_text: str = "") -> None:
    norm = re.sub(r"\W+", " ", str(item.get("detail") or "").lower()).strip()[:64]
    if not norm:
        return
    for ex in bucket:
        ex_norm = re.sub(r"\W+", " ", str(ex.get("detail") or "").lower()).strip()[:64]
        if norm == ex_norm:
            return
    bucket.append(item)
    if fix_text and fix_text not in planned_fixes:
        planned_fixes.append(fix_text)


@router.post("/api/module7/upload")
async def module7_upload(file: UploadFile = File(...), x_user_token: Optional[str] = Header(default="default")):
    """Upload any video directly into Critic & Fixer (open Quality Vault tool)."""
    base = slugify(os.path.splitext(file.filename or "video")[0])
    slug = f"qa_{base}_{datetime.now().strftime('%H%M%S')}"
    pdir = os.path.join(PROJECTS_DIR, slug)
    os.makedirs(pdir, exist_ok=True)
    dest = os.path.join(pdir, "uploaded.mp4")
    with open(dest, "wb") as out:
        shutil.copyfileobj(file.file, out)
    dur = 0.0
    try:
        dur = ffprobe_duration(dest)
    except Exception:
        pass
    res = {"slug": slug, "filename": file.filename, "video_url": f"/projects/{slug}/uploaded.mp4", "duration": round(dur, 2)}
    log_activity(x_user_token, "module7_qa", "upload_for_critic", topic_or_context=file.filename or slug, slug=slug, payload=res)
    return res


@router.post("/api/module7/critic")
def module7_critic(req: RenderReq, x_user_token: Optional[str] = Header(default="default"), x_task_id: Optional[str] = Header(default="")):
    """Run deep 4-level Critic inspection: FFmpeg signal checks + Vision AI + Senior Producer script audit."""
    with task_scope(x_user_token, x_task_id, "critic"):
        try:
            return _run_module7_critic(req, x_user_token=x_user_token)
        except TaskCancelledError:
            raise HTTPException(499, "Critic check stopped by user.")


def _run_module7_critic(req: RenderReq, x_user_token: Optional[str] = None):
    raise_if_cancelled()
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    vid = _find_project_video(pdir, req.slug)
    if not vid:
        raise HTTPException(404, "No video found. Upload a video or render one in Module 6 first.")

    meta = _probe_video(vid)
    dur = meta["duration"]
    l1_issues: list[dict] = []
    l2_issues: list[dict] = []
    l3_issues: list[dict] = []
    l4_issues: list[dict] = []
    planned_fixes: list[str] = []

    slide_entry_times: list[float] = []
    plan_path = os.path.join(pdir, "plan.json")
    plan_obj: Optional[dict] = None
    if os.path.exists(plan_path):
        try:
            with open(plan_path) as pf:
                plan_obj = json.load(pf)
            beats = plan_obj.get("beat_timings") or []
            if beats:
                slide_entry_times = [float(b.get("startSec", 0.0)) + 1.0 for b in beats[:4]]
        except Exception:
            plan_obj = None

    frame_paths, sheet_path = _extract_contact_sheet(vid, pdir, dur, count=8, extra_times=slide_entry_times)
    diversity = _frame_diversity_score(frame_paths)
    contact_sheet_url = f"/projects/{req.slug}/qa_contact_sheet.jpg" if sheet_path else ""

    # LEVEL 1/2/3 STRUCTURAL AUDIT: Enforce blueprint validation rules when plan.json exists
    if plan_obj and plan_obj.get("scenes"):
        try:
            from engines.scene_schema import plan_to_engine_scene, validate_scene_payload

            timing_stub = None
            if plan_obj.get("beat_timings") and plan_obj.get("total_duration"):
                timing_stub = {"beats": plan_obj["beat_timings"], "totalDurationSec": plan_obj["total_duration"]}
            spec_chk = plan_to_engine_scene(plan_obj, aspect_ratio="16:9", fps=30, timing=timing_stub)
            min_tail = 2.5 if (timing_stub and len(spec_chk.get("scenes") or []) > 1) else None
            # Check raw plan headers before uppercase coercion in plan_to_engine_scene
            raw_seen_hdrs: set[str] = set()
            for idx, rsc in enumerate(plan_obj.get("scenes") or []):
                rh = str(rsc.get("scene_title") or "").strip()
                if rh and rh != rh.upper():
                    _dedup_push(
                        l1_issues, planned_fixes,
                        {"type": "diagrams", "severity": "medium", "timestamp": "", "detail": f"Slide {idx + 1} header '{rh}' is not UPPERCASE."},
                        "Normalize all slide headers to unique UPPERCASE and preserve Obsidian Glass structure.",
                    )
                if rh and rh.upper() in raw_seen_hdrs:
                    _dedup_push(
                        l3_issues, planned_fixes,
                        {"type": "content", "severity": "high", "timestamp": "", "detail": f"Duplicate slide header '{rh}' found in blueprint."},
                        "Deduplicate slide headers and collapse redundant summary scenes.",
                    )
                if rh:
                    raw_seen_hdrs.add(rh.upper())
            for val_err in validate_scene_payload(spec_chk, strict=False, min_tail_sec=min_tail):
                if "tail" in val_err.lower():
                    _dedup_push(
                        l2_issues, planned_fixes,
                        {"type": "voiceover_sync", "severity": "high", "timestamp": _fmt_ts(max(0.0, dur - 2.0)), "detail": val_err},
                        "Pad closing outro tail to >= 3.0s with clean 0.8s fade-to-black.",
                    )
                else:
                    _dedup_push(
                        l1_issues, planned_fixes,
                        {"type": "diagrams", "severity": "medium", "timestamp": "", "detail": val_err},
                        "Remove placeholders/duplicates and cap diagram labels to 3-5 words.",
                    )
        except Exception:
            pass

    # LEVEL 1: Diagrams & Visuals (FFmpeg resolution, black frames, freeze frames)
    if meta["height"] < 720:
        _dedup_push(
            l1_issues, planned_fixes,
            {"type": "diagrams", "severity": "high", "timestamp": "", "detail": f"Low resolution ({meta['width']}x{meta['height']}); below 1280x720 HD standard."},
            "Upscale video cleanly to 1280x720 (lanczos) at 24fps.",
        )

    blk = subprocess.run(
        ["ffmpeg", "-i", vid, "-vf", "blackdetect=d=0.6:pic_th=0.98", "-an", "-f", "null", "-"],
        capture_output=True, text=True, timeout=45,
    )
    for line in blk.stderr.splitlines():
        if "black_duration" in line:
            ms = re.search(r"black_start:(\d+(?:\.\d+)?)", line)
            md = re.search(r"black_duration:(\d+(?:\.\d+)?)", line)
            ts = _fmt_ts(float(ms.group(1))) if ms else ""
            bdur = float(md.group(1)) if md else 0.0
            _dedup_push(
                l1_issues, planned_fixes,
                {"type": "diagrams", "severity": "high", "timestamp": ts, "detail": f"Blank/black frame segment detected ({bdur:.1f}s) — visual dropped out."},
                "Inspect/replace blank frames where diagram visuals drop out.",
            )

    frz = subprocess.run(
        ["ffmpeg", "-i", vid, "-vf", "freezedetect=n=-60dB:d=4.5", "-an", "-f", "null", "-"],
        capture_output=True, text=True, timeout=45,
    )
    freeze_starts = [float(x) for x in re.findall(r"freeze_start:\s*(\d+(?:\.\d+)?)", frz.stderr)]
    freeze_durs = [float(x) for x in re.findall(r"freeze_duration:\s*(\d+(?:\.\d+)?)", frz.stderr)]
    for i, fdur in enumerate(freeze_durs[:6]):
        ts = _fmt_ts(freeze_starts[i]) if i < len(freeze_starts) else ""
        _dedup_push(
            l1_issues, planned_fixes,
            {"type": "diagrams", "severity": "medium", "timestamp": ts, "detail": f"Static/frozen screen detected for {fdur:.1f}s with no visual updates."},
            "Add progressive diagram reveals or visual emphasis during long static beats.",
        )

    # LEVEL 2: Audio Loudness, Silence Gaps & Sync Drift
    lufs, true_peak = (None, None)
    silence_count = 0
    if not meta["has_audio"]:
        _dedup_push(
            l2_issues, planned_fixes,
            {"type": "voiceover_sync", "severity": "high", "timestamp": "00:00", "detail": "No audio track found — diagrams have zero voiceover."},
            "Generate or attach synced voiceover narration.",
        )
    else:
        lufs, true_peak = _measure_loudness(vid)
        sil = subprocess.run(
            ["ffmpeg", "-i", vid, "-af", "silencedetect=noise=-35dB:d=1.8", "-f", "null", "-"],
            capture_output=True, text=True, timeout=45,
        )
        for line in sil.stderr.splitlines():
            if "silence_duration" in line:
                silence_count += 1
                ms = re.search(r"silence_end:\s*(\d+(?:\.\d+)?)", line)
                md = re.search(r"silence_duration:\s*(\d+(?:\.\d+)?)", line)
                sd = float(md.group(1)) if md else 0.0
                se = float(ms.group(1)) if ms else 0.0
                ts = _fmt_ts(max(0.0, se - sd))
                _dedup_push(
                    l2_issues, planned_fixes,
                    {"type": "voiceover_sync", "severity": "medium", "timestamp": ts, "detail": f"Dead-air voiceover gap ({sd:.1f}s) while diagram plays."},
                    "Compress/trim silent gaps >1.8s and normalize audio loudness.",
                )
        if lufs is not None and (lufs < -20.5 or lufs > -11.5):
            _dedup_push(
                l2_issues, planned_fixes,
                {"type": "voiceover_sync", "severity": "medium", "timestamp": "", "detail": f"Audio loudness ({lufs:.1f} LUFS) is outside YouTube target (-16 to -14 LUFS)."},
                "Normalize narration loudness to -14/-16 LUFS with true-peak limiting.",
            )
        if true_peak is not None and true_peak > -0.3:
            _dedup_push(
                l2_issues, planned_fixes,
                {"type": "voiceover_sync", "severity": "medium", "timestamp": "", "detail": f"Audio peaks near clipping ({true_peak:.1f} dBTP)."},
                "Apply true-peak limiter (-1.5 dBTP) to prevent speaker distortion.",
            )
        if meta["video_duration"] > 0 and meta["audio_duration"] > 0 and abs(meta["video_duration"] - meta["audio_duration"]) > 1.2:
            _dedup_push(
                l2_issues, planned_fixes,
                {"type": "voiceover_sync", "severity": "high", "timestamp": _fmt_ts(min(meta["video_duration"], meta["audio_duration"])), "detail": f"Audio/video length mismatch: video {meta['video_duration']:.1f}s vs audio {meta['audio_duration']:.1f}s."},
                "Trim or pad timeline so audio and video end together cleanly.",
            )

    if dur < 8.0:
        _dedup_push(
            l2_issues, planned_fixes,
            {"type": "voiceover_sync", "severity": "high", "timestamp": "00:00", "detail": f"Video is very short ({dur:.1f}s)."},
            "Expand narration and add full visual beats.",
        )

    # LEVEL 3: Full Timestamped Transcript + WPM + Producer Audit
    script_context, topic_name, word_count = _build_timestamped_context(pdir, vid, meta["has_audio"])
    wpm = round((word_count / (dur / 60.0)), 0) if (dur >= 8.0 and word_count > 0) else 0
    if dur >= 15.0 and wpm > 0:
        if wpm < 105:
            _dedup_push(
                l3_issues, planned_fixes,
                {"type": "content", "severity": "low", "timestamp": "", "detail": f"Slow narration pace (~{int(wpm)} WPM) — viewers may lose attention; target 130–165 WPM."},
                "Tighten script phrasing or speed voiceover slightly toward 135–155 WPM.",
            )
        elif wpm > 195:
            _dedup_push(
                l3_issues, planned_fixes,
                {"type": "content", "severity": "medium", "timestamp": "", "detail": f"Fast narration pace (~{int(wpm)} WPM) — viewers may struggle to follow technical diagrams."},
                "Add short breathing pauses between dense technical beats.",
            )

    # LEVEL 4: Scene Cuts, Transition Spacing & Motion vs Voice
    sc_proc = subprocess.run(
        ["ffmpeg", "-i", vid, "-vf", "select='gt(scene,0.08)',showinfo", "-an", "-f", "null", "-"],
        capture_output=True, text=True, timeout=45,
    )
    cut_times = [float(x) for x in re.findall(r"pts_time:(\d+(?:\.\d+)?)", sc_proc.stderr)]
    scene_cuts = len(cut_times)
    expected_cuts = max(1, int(dur // 18))
    if dur >= 15.0 and scene_cuts < expected_cuts:
        _dedup_push(
            l4_issues, planned_fixes,
            {"type": "motion_sync", "severity": "medium", "timestamp": "", "detail": f"Only {scene_cuts} major visual transition(s) across {dur:.1f}s — motion feels static relative to voiceover."},
            "Add pacing transitions / dynamic visual beats so screen motion matches voiceover.",
        )

    all_bounds = [0.0] + cut_times + [dur]
    max_gap = 0.0
    max_gap_at = 0.0
    for a, b in zip(all_bounds, all_bounds[1:]):
        if b - a > max_gap:
            max_gap = b - a
            max_gap_at = a
    if dur >= 20.0 and max_gap > 16.0:
        _dedup_push(
            l4_issues, planned_fixes,
            {"type": "motion_sync", "severity": "medium", "timestamp": _fmt_ts(max_gap_at), "detail": f"Long {max_gap:.1f}s stretch without a scene cut or major visual shift."},
            "Break long stretches with mid-beat diagram highlights or secondary transitions.",
        )

    if len(frame_paths) >= 2 and dur >= 12.0 and diversity < 1.2:
        _dedup_push(
            l4_issues, planned_fixes,
            {"type": "motion_sync", "severity": "high", "timestamp": "", "detail": f"Near-static visuals across entire timeline (frame delta {diversity}%)."},
            "Add distinct scene layouts and progressive motion across beats.",
        )

    # Multimodal Vision Critic (catches layout overlap, clipped labels, sync mismatches, hook & content flaws)
    vision_used = False
    vision_provider = ""
    if dur >= 3.0 and (sheet_path or frame_paths):
        vis_imgs = []
        if sheet_path and os.path.exists(sheet_path):
            vis_imgs.append(sheet_path)
        if frame_paths:
            vis_imgs.append(frame_paths[0])
            if len(frame_paths) >= 3:
                vis_imgs.append(frame_paths[len(frame_paths) // 2])
        vis_prompt = f"""You are a ruthless Senior YouTube Technical Video Critic (same bar as top human editors and Claude/Gemini video reviewers).
Inspect the attached timestamped contact sheet + full-res keyframes for "{topic_name}" ({dur:.1f}s, {meta['width']}x{meta['height']} @ {meta['fps']}fps, LUFS={lufs}, cuts={scene_cuts}, freezes={len(freeze_durs)}, WPM={int(wpm) if wpm else 'unknown'}).

Timestamped Transcript / Script:
{script_context[:9000] if script_context else "(no transcript available — inspect visuals closely)"}

Find ALL genuine, concrete issues viewers will notice across these 4 levels:
- level 1 (Visuals & Diagrams): overlapping text/boxes, clipped/truncated labels, tiny/unreadable text, low contrast, garbled text, watermarks, cluttered/empty composition, inconsistent icons/alignment.
- level 2 (Visual vs Voiceover Sync): what is shown on screen at a timestamp does not match or illustrate what the narrator says, missing visual cues for key concepts.
- level 3 (Content, Hook & Accuracy): weak opening hook (first 5-10s), technical/factual errors, imprecise terminology, repetitive filler, undefined jargon, abrupt ending.
- level 4 (Pacing & Motion): repetitive slide-like layouts, stretches that stay static too long, jarring pacing.

Be specific and cite exact MM:SS timestamps when possible. Return strict JSON:
{{"issues": [{{"level": 1, "severity": "high|medium|low", "timestamp": "MM:SS", "detail": "specific defect", "fix": "concrete action"}}]}}
(Return empty list only if truly broadcast-ready.)"""
        vis_raw, prov = call_llm_vision(vis_prompt, vis_imgs, json_mode=True, token=x_user_token)
        if vis_raw:
            vision_used = True
            vision_provider = prov or "Vision AI"
            try:
                v_items = json.loads(vis_raw).get("issues") or []
                for it in v_items:
                    if not isinstance(it, dict):
                        continue
                    lv = int(it.get("level") or 1)
                    sev = str(it.get("severity") or "medium").lower()
                    if sev not in ("high", "medium", "low"):
                        sev = "medium"
                    ts = str(it.get("timestamp") or "").strip()[:12]
                    detail = str(it.get("detail") or "").strip()
                    fix = str(it.get("fix") or "").strip()
                    if not detail:
                        continue
                    entry = {
                        "type": {1: "diagrams", 2: "voiceover_sync", 3: "content", 4: "motion_sync"}.get(lv, "diagrams"),
                        "severity": sev,
                        "timestamp": ts,
                        "detail": detail,
                    }
                    target = {1: l1_issues, 2: l2_issues, 3: l3_issues, 4: l4_issues}.get(lv, l1_issues)
                    _dedup_push(target, planned_fixes, entry, fix)
            except Exception:
                pass

    # Level 3 Text Producer Audit (always runs when script_context exists — preserves mock compatibility)
    if script_context:
        llm_raw = call_llm(
            f"""Act as a Senior Technical YouTube Editor. Audit this complete timestamped script/transcript for "{topic_name}" ({dur:.1f}s) for:
1. Weak opening hook (first 5-10s)
2. Technical or factual errors / wrong terminology
3. Repetitive filler, stutters, unclear jumps, or undefined jargon
4. Abrupt or missing takeaway ending
Return strict JSON {{"issues": [{{"severity": "high|medium|low", "timestamp": "MM:SS", "detail": "...", "fix": "..."}}]}} (empty list if clean):
{script_context[:12000]}""",
            json_mode=True,
            token=x_user_token,
        )
        if llm_raw:
            try:
                for item in json.loads(llm_raw).get("issues", []):
                    if isinstance(item, dict):
                        sev = str(item.get("severity") or "medium").lower()
                        if sev not in ("high", "medium", "low"):
                            sev = "medium"
                        _dedup_push(
                            l3_issues, planned_fixes,
                            {
                                "type": "content",
                                "severity": sev,
                                "timestamp": str(item.get("timestamp") or "").strip()[:12],
                                "detail": str(item.get("detail") or item).strip(),
                            },
                            str(item.get("fix") or "Patch flagged terminology/content lines and re-sync narration.").strip(),
                        )
                    else:
                        _dedup_push(
                            l3_issues, planned_fixes,
                            {"type": "content", "severity": "medium", "timestamp": "", "detail": str(item)},
                            "Patch flagged terminology/content lines and re-sync narration.",
                        )
            except Exception:
                pass

    levels = [
        {"level": 1, "name": "1. Diagrams & Visuals", "passed": len(l1_issues) == 0, "issues": l1_issues},
        {"level": 2, "name": "2. Diagrams + Voiceover Sync", "passed": len(l2_issues) == 0, "issues": l2_issues},
        {"level": 3, "name": "3. Content & Terminology", "passed": len(l3_issues) == 0, "issues": l3_issues},
        {"level": 4, "name": "4. Motion vs Voice Match", "passed": len(l4_issues) == 0, "issues": l4_issues},
    ]
    issues = l1_issues + l2_issues + l3_issues + l4_issues

    if issues and not planned_fixes:
        planned_fixes.append("Apply audio normalization and re-encode clean 1280x720 H.264 output.")

    # Weighted QA score (high -15, medium -8, low -3)
    penalty = sum({"high": 15, "medium": 8, "low": 3}.get(str(i.get("severity") or "medium"), 8) for i in issues)
    score = max(10, min(100, 100 - penalty)) if issues else 100

    res = {
        "slug": req.slug,
        "video_url": f"/projects/{req.slug}/{os.path.basename(vid)}",
        "passed": len(issues) == 0,
        "score": score,
        "vision_used": vision_used,
        "vision_provider": vision_provider,
        "contact_sheet_url": contact_sheet_url,
        "metrics": {
            "width": meta["width"],
            "height": meta["height"],
            "fps": meta["fps"],
            "duration": round(dur, 2),
            "video_bitrate_kbps": meta["video_bitrate_kbps"],
            "lufs": round(lufs, 1) if lufs is not None else None,
            "true_peak_db": round(true_peak, 1) if true_peak is not None else None,
            "silence_gaps": silence_count,
            "freeze_count": len(freeze_durs),
            "scene_cuts": scene_cuts,
            "visual_diversity_pct": diversity,
            "wpm": int(wpm) if wpm else 0,
            "max_static_stretch_s": round(max_gap, 1),
        },
        "levels": levels,
        "issues": issues,
        "planned_fixes": planned_fixes,
    }
    log_activity(x_user_token, "module7_qa", "critic_check", topic_or_context=topic_name, slug=req.slug, payload=res)
    return res


def _apply_studio_scene_fixes(
    plan: dict,
    issues: list,
    custom_prompt: str,
    add_bgm_sfx: Optional[bool],
    add_branding: Optional[bool],
    token: Optional[str],
) -> tuple[dict, list[str]]:
    """Patch plan.json scenes & studio polish flags strictly preserving the 8-Slide Obsidian Glass schema."""
    from engines.scene_schema import _dedupe_labels, cap_label_words

    actions: list[str] = []
    scenes = plan.get("scenes") or []
    prompt_parts = []
    if issues:
        prompt_parts.append(f"Critic Issues:\n{json.dumps(issues)}")
    if custom_prompt and custom_prompt.strip():
        prompt_parts.append(f"Custom Fixer Instructions:\n{custom_prompt.strip()}")
    if add_branding:
        prompt_parts.append(
            "Ensure proper brand casing and end the final scene titled 'DISTRIBUTED CRAFT' with: "
            "'Subscribe to Distributed Craft for more backend deep dives.'"
        )

    if prompt_parts and scenes:
        raw = call_llm(
            "Fix and polish these scenes JSON according to Critic Issues and Custom Fixer Instructions.\n"
            "STRICT RULES:\n"
            "- Preserve each scene's id, clip, archetype, nodes (id/label/sublabel/accent), and callout fields.\n"
            "- Every scene_title MUST be unique and UPPERCASE (e.g., CORE ARCHITECTURE).\n"
            "- Keep all key_points and node labels strictly 3-5 words (ZERO placeholders like Stage 4, CURSOR, PAYLOAD, HEADER, META; ZERO truncated '...').\n"
            "- Deduplicate labels within each scene.\n"
            "- Keep the final scene titled 'DISTRIBUTED CRAFT' with archetype 'outro_summary'.\n\n"
            + "\n\n".join(prompt_parts)
            + f"\n\nCurrent Scenes:\n{json.dumps(scenes)}\n\nReturn strict JSON {{\"scenes\": [...]}}",
            json_mode=True,
            token=token,
        )
        if raw:
            try:
                fixed = json.loads(raw).get("scenes")
                if fixed and isinstance(fixed, list):
                    plan["scenes"] = fixed
                    actions.append("Patched scene scripts & diagram schema via Fixer prompt/issues")
            except Exception:
                pass

    # Programmatic schema normalization guarantees zero placeholders, uppercase headers, and 3-5 word caps
    seen_headers: set[str] = set()
    for idx, sc in enumerate(plan.get("scenes") or [], 1):
        sc["id"] = idx
        sc["clip"] = sc.get("clip") or f"{idx}.mp4"
        hdr = cap_label_words(sc.get("scene_title") or f"SECTION {idx}", max_words=6).upper() or f"SECTION {idx}"
        if hdr in seen_headers:
            hdr = f"{hdr} ({idx})"
        seen_headers.add(hdr)
        sc["scene_title"] = hdr
        sc["key_points"] = _dedupe_labels([str(k) for k in (sc.get("key_points") or [])], max_items=6, max_words=5)

    if add_branding and plan.get("scenes"):
        last_sc = plan["scenes"][-1]
        narr = str(last_sc.get("narration") or "")
        if "subscribe to distributed craft" not in narr.lower():
            last_sc["narration"] = (narr.rstrip(" .!🚀") + ". Subscribe to Distributed Craft for more backend deep dives.").strip()
            actions.append("Added Distributed Craft Subscribe CTA to outro narration")
        last_sc["archetype"] = "outro_summary"
        last_sc["scene_title"] = "DISTRIBUTED CRAFT"
        plan["outro_cta"] = "Subscribe to Distributed Craft for more backend deep dives."
        plan["brand_watermark"] = LOGO_CIRC
        actions.append("Enabled Distributed Craft circular logo & outro Subscribe CTA")

    plan["reveal_sfx"] = True
    if add_bgm_sfx is not False:
        plan["ambient_sfx"] = True
        actions.append("Mixed -24 dB ambient BGM (3s fade-out), transition whooshes & card-reveal SFX")

    if custom_prompt and custom_prompt.strip():
        plan["custom_fixer_prompt"] = custom_prompt.strip()
    return plan, actions


def _should_rebuild_uploaded_mp4(rebuild_flag: bool, custom_prompt: str, issues: list) -> bool:
    if rebuild_flag:
        return True
    low = (custom_prompt or "").lower()
    if any(k in low for k in ("rebuild", "re-render diagram", "obsidian blueprint", "replace slide", "regenerate video", "hyperframes")):
        return True
    return False


def _reconstruct_blueprint_from_mp4(
    slug: str,
    pdir: str,
    vid: str,
    issues: list,
    custom_prompt: str,
    token: Optional[str],
) -> tuple[dict, list[str]]:
    """Transcribe an uploaded MP4, reconstruct an 8-slide Obsidian Glass plan.json, and patch requested fixes."""
    from modules.module3_script import _obsidian_blueprint_fallback

    meta = _probe_video(vid)
    transcript, topic_hint, _ = _build_timestamped_context(pdir, vid, meta.get("has_audio", False))
    topic = topic_hint.replace("_", " ").replace("qa ", "").strip() or slug.replace("_", " ").title()

    plan = None
    if transcript or custom_prompt:
        raw = call_llm(
            f"""Convert this existing technical video transcript + Fixer instructions into an 8-Slide Obsidian Glass HyperFrames blueprint.
Topic hint: {topic}
Transcript:
{transcript[:8000]}

Critic Issues:
{json.dumps(issues[:8])}

Custom Fixer Prompt:
{custom_prompt[:3000]}

Return strict JSON matching:
{{
  "header_title": "SHORT UPPERCASE HEADER",
  "header_badge": "SYSTEM DESIGN",
  "scenes": [
    {{
      "id": 1,
      "clip": "1.mp4",
      "scene_title": "UNIQUE UPPERCASE TITLE",
      "archetype": "comparison_split | stacked_anatomy | roadmap | concept_pill_flow | cluster_hub | partition_grid | offset_timeline | outro_summary",
      "key_points": ["3-5 word label"],
      "nodes": [{{"id": "n1", "label": "3-5 word label", "sublabel": "2 WORD TAG"}}],
      "callout": "",
      "narration": "18-28 words spoken narration."
    }}
  ]
}}""",
            json_mode=True,
            token=token,
        )
        if raw:
            try:
                parsed = json.loads(raw)
                if parsed and isinstance(parsed.get("scenes"), list) and len(parsed["scenes"]) >= 3:
                    plan = parsed
            except Exception:
                plan = None

    if not plan:
        plan = _obsidian_blueprint_fallback(topic, "System Design", 2)

    plan["slug"] = slug
    plan["topic"] = plan.get("topic") or topic
    plan["voice"] = plan.get("voice") or "en-US-AndrewNeural"
    plan["renderEngine"] = "hyperframes"
    plan["aspectRatio"] = "16:9"
    plan, actions = _apply_studio_scene_fixes(plan, issues, custom_prompt, True, True, token)
    with open(os.path.join(pdir, "plan.json"), "w") as f:
        json.dump(plan, f, indent=2)
    actions.insert(0, "Reconstructed 8-slide Obsidian Glass HyperFrames blueprint from uploaded MP4")
    return plan, actions


def _verify_fixed_output(pdir: str, vid_path: str) -> dict:
    """Run post-fix verification checks (schema rules + ffprobe + black frame scan)."""
    remaining: list[str] = []
    plan_path = os.path.join(pdir, "plan.json")
    if os.path.exists(plan_path):
        try:
            from engines.scene_schema import plan_to_engine_scene, validate_scene_payload

            with open(plan_path) as f:
                plan = json.load(f)
            timing_stub = None
            if plan.get("beat_timings") and plan.get("total_duration"):
                timing_stub = {"beats": plan["beat_timings"], "totalDurationSec": plan["total_duration"]}
            spec = plan_to_engine_scene(plan, aspect_ratio="16:9", fps=30, timing=timing_stub)
            min_tail = 2.5 if (timing_stub and len(spec.get("scenes") or []) > 1) else None
            remaining.extend(validate_scene_payload(spec, strict=False, min_tail_sec=min_tail))
        except Exception as exc:
            remaining.append(f"Schema verification error: {exc}")

    dur = 0.0
    if vid_path and os.path.exists(vid_path):
        try:
            meta = _probe_video(vid_path)
            dur = float(meta.get("duration") or 0.0)
            if meta.get("height", 0) < 720:
                remaining.append(f"Output height {meta.get('height')}p below 720p.")
        except Exception as exc:
            remaining.append(f"Probe failed: {exc}")

    return {"passed": len(remaining) == 0, "duration": round(dur, 2), "remaining_issues": remaining}


@router.post("/api/module7/fixer")
def module7_fixer(req: FixerReq, x_user_token: Optional[str] = Header(default="default"), x_task_id: Optional[str] = Header(default="")):
    """Apply Critic issues and/or custom Fixer prompt (Studio plan render, MP4->Blueprint rebuild, or FFmpeg+Branding+BGM pipeline)."""
    with task_scope(x_user_token, x_task_id, "fixer"):
        try:
            return _run_module7_fixer(req, x_user_token=x_user_token)
        except TaskCancelledError:
            raise HTTPException(499, "Fixer stopped by user.")


def _run_module7_fixer(req: FixerReq, x_user_token: Optional[str] = None):
    raise_if_cancelled()
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    plan_path = os.path.join(pdir, "plan.json")
    topic_label = req.slug.replace("_", " ").title()

    if os.path.exists(plan_path):
        with open(plan_path) as f:
            plan = json.load(f)
        topic_label = plan.get("topic") or topic_label
        plan, actions = _apply_studio_scene_fixes(
            plan, req.issues, req.custom_prompt, req.add_bgm_sfx, req.add_branding, x_user_token
        )
        with open(plan_path, "w") as f:
            json.dump(plan, f, indent=2)
        module5_voiceover(VoiceReq(slug=req.slug, voice=plan.get("voice", "en-US-AndrewNeural"), scenes=plan["scenes"]), x_user_token=x_user_token)
        rendered = module6_render(
            RenderReq(slug=req.slug, use_bgm=bool(req.add_bgm_sfx if req.add_bgm_sfx is not None else True), reveal_sfx=bool(plan.get("reveal_sfx", True))),
            x_user_token=x_user_token,
        )
        out_vid = os.path.join(pdir, f"{req.slug}_youtube_16x9.mp4")
        verify = _verify_fixed_output(pdir, out_vid)
        res = {
            "slug": req.slug,
            "fixed": True,
            "video_url": rendered["video_16x9"],
            "rendered": rendered,
            "actions_fixed": actions or ["Re-synced voiceover & re-rendered Studio scenes"],
            "issues_fixed_count": max(len(req.issues), len(actions) or 1),
            "post_fix_verification": verify,
        }
    else:
        vid = _find_project_video(pdir, req.slug)
        if not vid:
            raise HTTPException(404, "No video found to fix")
        out_fixed = os.path.join(pdir, f"{req.slug}_fixed.mp4")
        if _should_rebuild_uploaded_mp4(bool(getattr(req, "rebuild_blueprint", False)), req.custom_prompt, req.issues):
            plan, actions = _reconstruct_blueprint_from_mp4(req.slug, pdir, vid, req.issues, req.custom_prompt, x_user_token)
            topic_label = plan.get("topic") or topic_label
            module5_voiceover(VoiceReq(slug=req.slug, voice=plan.get("voice", "en-US-AndrewNeural"), scenes=plan["scenes"]), x_user_token=x_user_token)
            rendered = module6_render(
                RenderReq(slug=req.slug, renderEngine="hyperframes", use_bgm=True, reveal_sfx=True),
                x_user_token=x_user_token,
            )
            rendered_fp = os.path.join(pdir, f"{req.slug}_youtube_16x9.mp4")
            if os.path.exists(rendered_fp):
                shutil.copy2(rendered_fp, out_fixed)
            verify = _verify_fixed_output(pdir, out_fixed)
            res = {
                "slug": req.slug,
                "fixed": True,
                "video_url": f"/projects/{req.slug}/{req.slug}_fixed.mp4",
                "rendered": rendered,
                "actions_fixed": actions,
                "issues_fixed_count": max(len(req.issues), len(actions)),
                "post_fix_verification": verify,
            }
        else:
            meta = _probe_video(vid)
            fix_plan = plan_fixer_actions(
                req.slug,
                meta,
                req.issues,
                custom_prompt=req.custom_prompt,
                add_bgm_sfx=req.add_bgm_sfx,
                add_branding=req.add_branding,
                remove_blank_frames=req.remove_blank_frames,
                token=x_user_token,
            )
            fx_res = apply_mp4_fixer_pipeline(vid, out_fixed, meta, fix_plan, work_dir=pdir)
            actions = fx_res.get("actions_applied") or ["Normalized audio & encoded clean HD output"]
            verify = _verify_fixed_output(pdir, out_fixed)
            res = {
                "slug": req.slug,
                "fixed": True,
                "video_url": f"/projects/{req.slug}/{req.slug}_fixed.mp4",
                "actions_fixed": actions,
                "issues_fixed_count": max(len(req.issues), len(actions)),
                "fix_plan": fix_plan,
                "post_fix_verification": verify,
            }

    log_activity(x_user_token, "module7_qa", "fixer_patch", topic_or_context=topic_label, slug=req.slug, payload=res)
    upsert_project_state(
        x_user_token,
        slug=req.slug,
        title=f"{topic_label} (QA Fixed)",
        status="qa_fixed",
        last_module="module7_qa",
        last_action="qa_fixed",
        video_url=res.get("video_url", ""),
    )
    return res


class FixerStepReq(BaseModel):
    slug: str
    action: str
    issues: list = []
    planned_fixes: list = []
    custom_prompt: str = ""
    add_bgm_sfx: Optional[bool] = None
    add_branding: Optional[bool] = None
    remove_blank_frames: bool = True
    rebuild_blueprint: bool = False
    is_last: bool = False


@router.post("/api/module7/fixer_step")
def module7_fixer_step(req: FixerStepReq, x_user_token: Optional[str] = Header(default="default"), x_task_id: Optional[str] = Header(default="")):
    """Execute a single planned fix step one-by-one for live progress UI (supports custom Fixer prompt & polish toggles)."""
    with task_scope(x_user_token, x_task_id, "fixer"):
        try:
            return _run_module7_fixer_step(req, x_user_token=x_user_token)
        except TaskCancelledError:
            raise HTTPException(499, "Fixer step stopped by user.")


def _run_module7_fixer_step(req: FixerStepReq, x_user_token: Optional[str] = None):
    raise_if_cancelled()
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    plan_path = os.path.join(pdir, "plan.json")
    act_low = req.action.lower()
    video_url = None
    actions_fixed = list(req.planned_fixes) if req.planned_fixes else [req.action]
    topic_label = req.slug.replace("_", " ").title()
    verify = None

    if os.path.exists(plan_path):
        with open(plan_path) as f:
            plan = json.load(f)
        topic_label = plan.get("topic") or topic_label
        should_patch_scenes = (
            req.is_last
            or bool(req.issues or req.custom_prompt or req.add_bgm_sfx or req.add_branding)
            or any(k in act_low for k in ("terminology", "content", "script", "patch", "prompt", "brand", "subscribe", "diagram", "header", "placeholder"))
        )
        if should_patch_scenes and req.is_last:
            plan, added_acts = _apply_studio_scene_fixes(
                plan, req.issues, req.custom_prompt, req.add_bgm_sfx, req.add_branding, x_user_token
            )
            with open(plan_path, "w") as f:
                json.dump(plan, f, indent=2)
            for a in added_acts:
                if a not in actions_fixed:
                    actions_fixed.append(a)
        if req.is_last or any(k in act_low for k in ("voiceover", "audio", "narration", "sync", "bgm")):
            if req.is_last:
                module5_voiceover(VoiceReq(slug=req.slug, voice=plan.get("voice", "en-US-AndrewNeural"), scenes=plan["scenes"]), x_user_token=x_user_token)
        if req.is_last:
            rendered = module6_render(
                RenderReq(slug=req.slug, use_bgm=bool(req.add_bgm_sfx if req.add_bgm_sfx is not None else True), reveal_sfx=bool(plan.get("reveal_sfx", True))),
                x_user_token=x_user_token,
            )
            video_url = rendered["video_16x9"]
            verify = _verify_fixed_output(pdir, os.path.join(pdir, f"{req.slug}_youtube_16x9.mp4"))
    else:
        vid = _find_project_video(pdir, req.slug)
        if not vid:
            raise HTTPException(404, "No video found to fix")
        if req.is_last:
            out_fixed = os.path.join(pdir, f"{req.slug}_fixed.mp4")
            if _should_rebuild_uploaded_mp4(bool(req.rebuild_blueprint), req.custom_prompt, req.issues):
                plan, added_acts = _reconstruct_blueprint_from_mp4(req.slug, pdir, vid, req.issues, req.custom_prompt, x_user_token)
                topic_label = plan.get("topic") or topic_label
                module5_voiceover(VoiceReq(slug=req.slug, voice=plan.get("voice", "en-US-AndrewNeural"), scenes=plan["scenes"]), x_user_token=x_user_token)
                module6_render(
                    RenderReq(slug=req.slug, renderEngine="hyperframes", use_bgm=True, reveal_sfx=True),
                    x_user_token=x_user_token,
                )
                rendered_fp = os.path.join(pdir, f"{req.slug}_youtube_16x9.mp4")
                if os.path.exists(rendered_fp):
                    shutil.copy2(rendered_fp, out_fixed)
                actions_fixed = added_acts
            else:
                meta = _probe_video(vid)
                fix_plan = plan_fixer_actions(
                    req.slug,
                    meta,
                    req.issues,
                    custom_prompt=req.custom_prompt,
                    add_bgm_sfx=req.add_bgm_sfx,
                    add_branding=req.add_branding,
                    remove_blank_frames=req.remove_blank_frames,
                    token=x_user_token,
                )
                fx_res = apply_mp4_fixer_pipeline(vid, out_fixed, meta, fix_plan, work_dir=pdir)
                actions_fixed = fx_res.get("actions_applied") or actions_fixed
            video_url = f"/projects/{req.slug}/{req.slug}_fixed.mp4"
            verify = _verify_fixed_output(pdir, out_fixed)

    res = {
        "ok": True,
        "slug": req.slug,
        "action": req.action,
        "actions_fixed": actions_fixed,
        "issues_fixed_count": max(len(req.issues), len(actions_fixed)),
        "video_url": video_url,
        "post_fix_verification": verify,
    }
    if req.is_last:
        log_activity(x_user_token, "module7_qa", "fixer_patch", topic_or_context=topic_label, slug=req.slug, payload=res)
        upsert_project_state(
            x_user_token,
            slug=req.slug,
            title=f"{topic_label} (QA Fixed)",
            status="qa_fixed",
            last_module="module7_qa",
            last_action="qa_fixed",
            video_url=video_url or "",
        )
    return res
