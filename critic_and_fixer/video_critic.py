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
from core.db import (
    get_activities,
    get_creator_angle,
    get_recent_scripts,
    log_activity,
    save_ypp_gate_result,
    upsert_project_state,
)
from core.llm import call_llm, call_llm_vision
from core.qa_fixer_fx import apply_mp4_fixer_pipeline, plan_fixer_actions
from core.schemas import CreatorAngle, RenderReq, YppGateResult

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
            intra_chk = _detect_intra_script_defects(plan_obj.get("scenes") or [])
            if intra_chk["duplicate_pairs"]:
                _dedup_push(
                    l3_issues, planned_fixes,
                    {"type": "content", "severity": "high", "timestamp": "", "detail": f"Looped/duplicate scenes detected ({', '.join(intra_chk['duplicate_pairs'][:3])})."},
                    "Replace duplicated beats with unique topic-specific scenes.",
                )
            if intra_chk["raw_label_hits"] or intra_chk["doubled_word_hits"]:
                _dedup_push(
                    l3_issues, planned_fixes,
                    {"type": "content", "severity": "high", "timestamp": "", "detail": "Spoken narration contains raw metadata labels or doubled consecutive words."},
                    "Rewrite affected narration naturally without field labels or doubled words.",
                )
            if len(intra_chk["cta_scene_indices"]) > 1:
                _dedup_push(
                    l3_issues, planned_fixes,
                    {"type": "content", "severity": "high", "timestamp": "", "detail": f"Subscribe CTA appears in {len(intra_chk['cta_scene_indices'])} scenes; keep it only in the final scene."},
                    "Strip Subscribe CTAs from all non-final scenes.",
                )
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

    # Optional YPP-Safety Gate audit when script plan exists
    ypp_gate = None
    plan_path = os.path.join(pdir, "plan.json")
    if os.path.exists(plan_path):
        try:
            with open(plan_path, encoding="utf-8") as pf:
                plan_obj = json.load(pf)
            c_angle = plan_obj.get("creator_angle") or get_creator_angle(x_user_token, req.slug)
            recent = get_recent_scripts(x_user_token, limit=30, exclude_slug=req.slug)
            ypp_gate = evaluate_ypp_readiness(
                req.slug,
                plan_obj.get("scenes") or [],
                c_angle,
                recent,
                token=x_user_token,
            )
        except Exception:
            ypp_gate = None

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
        "ypp_gate": ypp_gate,
    }
    log_activity(x_user_token, "module7_qa", "critic_check", topic_or_context=topic_name, slug=req.slug, payload=res)
    return res


YPP_CATEGORY_MAX = {
    "creator_angle_presence": 25,
    "self_similarity": 20,
    "hook_originality": 15,
    "external_overlap": 15,
    "format_rotation": 10,
    "policy_risk": 15,
}
_BANNED_YPP_OPENERS_RE = re.compile(
    r"^\s*(?:hello\s+(?:guys|everyone|friends)|hi\s+(?:guys|everyone|there)|hey\s+(?:guys|everyone)|"
    r"welcome\s+back|welcome\s+to|in\s+this\s+video|today\s+we(?:\s+are|'re)\s+going\s+to|what\s+is\s+[a-z0-9\s\-]{2,40}\?)",
    re.IGNORECASE,
)


def _tokenize_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", (text or "").lower())


def _ngram_set(tokens: list[str], n: int = 3) -> set[tuple[str, ...]]:
    if len(tokens) < n:
        return {tuple(tokens)} if tokens else set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def _jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    union = a | b
    return len(a & b) / float(len(union)) if union else 0.0


def _classify_hook_pattern(beat1_text: str) -> str:
    txt = (beat1_text or "").strip()
    low = txt.lower()
    if not low:
        return "empty"
    if _BANNED_YPP_OPENERS_RE.search(low):
        return "greeting_or_definition"
    if re.search(r"\b(crashed|outage|failed|bug|incident|broke|dropped|lost|down|latency|p99|timeout)\b", low):
        return "failure_story"
    if low.endswith("?") or re.match(r"^(why|how|when|stop|never|don't)\b", low):
        return "provocative_question"
    if re.search(r"\b\d+(?:\.\d+)?\s*(?:%|ms|x|kb|mb|gb|requests|req/s)\b", low):
        return "numeric_claim"
    if re.search(r"\b(most engineers|stop using|wrong|myth|overkill|actually|never use|instead of)\b", low):
        return "contrarian_take"
    return "statement"


_RAW_METADATA_LABEL_RE = re.compile(
    r"\b(?:real\s+failure\s+mode|my\s+take|when\s+not\s+to\s+use|sign[- ]?in\s+line)\s*:",
    re.IGNORECASE,
)
_DOUBLED_WORD_RE = re.compile(r"\b([a-z]{2,})\s+\1\b", re.IGNORECASE)
_SUBSCRIBE_CTA_RE = re.compile(
    r"\bsubscribe\s+to\s+(?:distributed\s+craft|(?:our|the|this)\s+channel)\b",
    re.IGNORECASE,
)


def _detect_intra_script_defects(beats: list[dict]) -> dict:
    """Inspect pairwise intra-script beat similarity, leaked raw metadata labels, doubled words, and repeated CTAs."""
    duplicate_pairs: list[str] = []
    max_intra_overlap = 0.0
    raw_label_hits: list[str] = []
    doubled_word_hits: list[str] = []
    cta_scene_indices: list[int] = []

    norm_lines: list[str] = []
    tok_lists: list[list[str]] = []
    bi_sets: list[set[tuple[str, ...]]] = []
    tri_sets: list[set[tuple[str, ...]]] = []

    for idx, b in enumerate(beats, 1):
        narr = str(b.get("narration") or "").strip()
        m_lbl = _RAW_METADATA_LABEL_RE.search(narr)
        if m_lbl:
            raw_label_hits.append(f"Scene {idx}: '{m_lbl.group(0).strip()}'")
        for m_dw in _DOUBLED_WORD_RE.finditer(narr):
            doubled_word_hits.append(f"Scene {idx}: '{m_dw.group(0)}'")
        if _SUBSCRIBE_CTA_RE.search(narr):
            cta_scene_indices.append(idx)

        norm = re.sub(r"\s+", " ", narr.lower()).strip()
        toks = _tokenize_words(narr)
        norm_lines.append(norm)
        tok_lists.append(toks)
        bi_sets.append(_ngram_set(toks, 2))
        tri_sets.append(_ngram_set(toks, 3))

    n = len(beats)
    for i in range(n):
        if not norm_lines[i]:
            continue
        for j in range(i + 1, n):
            if not norm_lines[j]:
                continue
            if norm_lines[i] == norm_lines[j]:
                ov = 1.0
            elif len(tok_lists[i]) >= 4 and len(tok_lists[j]) >= 4:
                j2 = _jaccard(bi_sets[i], bi_sets[j])
                j3 = _jaccard(tri_sets[i], tri_sets[j])
                ov = max(j2, j3)
            else:
                ov = 0.0
            if ov > max_intra_overlap:
                max_intra_overlap = ov
            if ov > 0.7:
                duplicate_pairs.append(f"Scenes {i + 1}&{j + 1} ({int(round(ov * 100))}%)")

    return {
        "duplicate_pairs": duplicate_pairs,
        "max_intra_overlap": round(max_intra_overlap, 3),
        "raw_label_hits": raw_label_hits,
        "doubled_word_hits": doubled_word_hits,
        "cta_scene_indices": cta_scene_indices,
    }


def _angle_keywords(text: str) -> set[str]:
    stop = {
        "that", "this", "with", "from", "when", "what", "which", "have", "your",
        "they", "their", "about", "into", "more", "than", "only", "used", "using",
        "because", "where", "should", "would", "could", "there", "these", "those",
    }
    return {w for w in _tokenize_words(text) if len(w) >= 4 and w not in stop}


def evaluate_ypp_readiness(
    project_id: str,
    script_beats: list,
    creator_angle: Optional[dict],
    recent_scripts: Optional[list] = None,
    token: Optional[str] = None,
) -> dict:
    """Compute an internal YPP-Readiness Score (0-100) using deterministic checks + LLM auditor."""
    angle_dict = {}
    if isinstance(creator_angle, CreatorAngle):
        angle_dict = creator_angle.model_dump()
    elif isinstance(creator_angle, dict):
        angle_dict = {
            "my_take": str(creator_angle.get("my_take") or "").strip(),
            "real_failure_mode": str(creator_angle.get("real_failure_mode") or "").strip(),
            "when_not_to_use": str(creator_angle.get("when_not_to_use") or "").strip(),
            "sign_in_line": str(creator_angle.get("sign_in_line") or "").strip(),
        }

    beats = [b for b in (script_beats or []) if isinstance(b, dict)]
    full_script_text = " ".join(str(b.get("narration") or "").strip() for b in beats).strip()
    beat1_text = str(beats[0].get("narration") or "").strip() if beats else ""
    beat1_pattern = _classify_hook_pattern(beat1_text)

    det_reasons: list[str] = []
    det_fixes: list[str] = []

    # 1. Deterministic Creator Angle completeness (< 8 words / empty check + script presence)
    required_labels = {
        "my_take": "My Take",
        "real_failure_mode": "Real Failure Mode",
        "when_not_to_use": "When Not to Use",
    }
    short_or_empty: list[str] = []
    empty_fields: list[str] = []
    ignored_fields: list[str] = []
    script_tokens = set(_tokenize_words(full_script_text))

    for field, label in required_labels.items():
        val = str(angle_dict.get(field) or "").strip()
        words = _tokenize_words(val)
        if not val:
            empty_fields.append(label)
            short_or_empty.append(f"{label} (empty)")
        elif len(words) < 8:
            short_or_empty.append(f"{label} ({len(words)} words < 8)")
        else:
            kws = _angle_keywords(val)
            if kws and script_tokens and not (kws & script_tokens):
                ignored_fields.append(label)

    angle_completely_missing = len(empty_fields) == 3
    if angle_completely_missing:
        det_reasons.append(
            "Optional Creator Angle not provided (My Take, Real Failure Mode, When Not to Use) — adding your own take helps reduce YPP originality risk."
        )
        det_fixes.append(
            "Optionally add a Creator Angle (My Take, Real Failure Mode, When Not to Use, 8+ words each) to boost YPP originality."
        )
    elif short_or_empty:
        det_reasons.append(
            f"Optional Creator Angle could be stronger: {', '.join(short_or_empty)} (8+ words recommended per field)."
        )
        det_fixes.append(
            f"Optionally expand {', '.join(short_or_empty)} to concrete >= 8-word insights."
        )
    if ignored_fields:
        det_reasons.append(f"Script ignored Creator Angle fields: {', '.join(ignored_fields)} were not woven into narration.")
        det_fixes.append(f"Rewrite Beat 1 and body beats to explicitly incorporate {', '.join(ignored_fields)}.")

    # 2. Deterministic Self-Similarity (Jaccard token + 3-gram overlap vs last 30 scripts)
    cur_tokens = _tokenize_words(full_script_text)
    cur_tok_set = set(cur_tokens)
    cur_3grams = _ngram_set(cur_tokens, 3)
    max_overlap = 0.0
    most_similar_label = ""
    recent_list = list(recent_scripts or [])
    recent_patterns: list[str] = []

    for rec in recent_list[:30]:
        if isinstance(rec, dict):
            rec_text = str(rec.get("full_text") or rec.get("narration") or "").strip()
            rec_hook = str(rec.get("hook") or "").strip()
            rec_name = str(rec.get("topic") or rec.get("slug") or "recent video").strip()
        else:
            rec_text = str(rec or "").strip()
            rec_hook = rec_text[:180]
            rec_name = "recent script"
        if rec_hook:
            recent_patterns.append(_classify_hook_pattern(rec_hook))
        if not rec_text or not cur_tokens:
            continue
        r_tokens = _tokenize_words(rec_text)
        if not r_tokens:
            continue
        tok_j = _jaccard(cur_tok_set, set(r_tokens))
        tri_j = _jaccard(cur_3grams, _ngram_set(r_tokens, 3))
        combined = 0.65 * tri_j + 0.35 * tok_j
        if combined > max_overlap:
            max_overlap = combined
            most_similar_label = rec_name

    if max_overlap >= 0.45:
        det_reasons.append(
            f"High self-similarity ({int(round(max_overlap * 100))}% overlap) with prior upload \"{most_similar_label}\"; risks YouTube repetitious-content flags."
        )
        det_fixes.append("Rewrite examples, analogies, and beat structure with fresh failure-mode details specific to this topic.")
    elif max_overlap >= 0.30:
        det_reasons.append(
            f"Moderate phrasing overlap ({int(round(max_overlap * 100))}%) with \"{most_similar_label}\"."
        )
        det_fixes.append("Vary sentence openers and swap out repeated transition templates.")

    # 3. Deterministic Format Rotation (consecutive Beat 1 pattern check)
    consecutive_same_hook = bool(recent_patterns and beat1_pattern != "empty" and recent_patterns[0] == beat1_pattern)
    if consecutive_same_hook:
        det_reasons.append(
            f"Format rotation warning: Beat 1 repeats the same '{beat1_pattern}' hook pattern as your immediately preceding script."
        )
        det_fixes.append("Open Beat 1 with a contrasting hook structure (e.g., outage number, contrarian rule, or boundary case).")

    # 4. Beat 1 greeting / textbook definition + duplicate narration check
    has_banned_opener = bool(_BANNED_YPP_OPENERS_RE.search(beat1_text))
    if has_banned_opener:
        det_reasons.append("Beat 1 opens with a generic greeting or textbook definition instead of a sharp failure mode or Creator Take.")
        det_fixes.append("Replace Beat 1 greeting/definition with an immediate real_failure_mode or opinionated my_take sentence.")

    seen_lines = [str(b.get("narration") or "").strip().lower() for b in beats if str(b.get("narration") or "").strip()]
    duplicate_beats = len(seen_lines) - len(set(seen_lines))

    # 4b. Intra-script duplicate/loop detector, leaked metadata labels, doubled words, and multiple Subscribe CTAs
    intra = _detect_intra_script_defects(beats)
    intra_duplicate_block = bool(intra["duplicate_pairs"])
    narration_artifact_block = bool(intra["raw_label_hits"] or intra["doubled_word_hits"])
    multi_cta_block = len(intra["cta_scene_indices"]) > 1

    if intra_duplicate_block:
        det_reasons.append(
            f"Intra-script duplicate/near-duplicate scenes detected ({', '.join(intra['duplicate_pairs'][:4])}); looped template beats are blocked."
        )
        det_fixes.append("Replace duplicated/looped beats with distinct, topic-specific narration for every scene.")
    elif duplicate_beats > 0:
        det_reasons.append(f"Script repeats {duplicate_beats} identical beat line(s), increasing repetitious/templated content risk.")
        det_fixes.append("Make every scene's narration distinct and add concrete proof points.")

    if intra["raw_label_hits"]:
        det_reasons.append(f"Raw metadata label leaked into spoken narration ({', '.join(intra['raw_label_hits'][:3])}).")
        det_fixes.append("Weave Creator Angle insights naturally into spoken prose without raw field prefixes.")
    if intra["doubled_word_hits"]:
        det_reasons.append(f"Doubled consecutive words in spoken narration ({', '.join(intra['doubled_word_hits'][:4])}).")
        det_fixes.append("Clean up accidental repeated words (such as 'when when') from narration.")
    if multi_cta_block:
        det_reasons.append(
            f"Subscribe CTA appears in {len(intra['cta_scene_indices'])} scenes ({intra['cta_scene_indices']}); must appear at most once in the final scene."
        )
        det_fixes.append("Keep the Subscribe CTA only once at the end of the final scene.")

    # Deterministic category scores before LLM audit
    presence_score = 25
    if angle_completely_missing:
        presence_score = 0
    else:
        presence_score -= len(empty_fields) * 10
        under8_only = len(short_or_empty) - len(empty_fields)
        presence_score -= under8_only * 8
        presence_score -= len(ignored_fields) * 6
    presence_score = max(0, min(25, presence_score))

    if max_overlap >= 0.65 or intra_duplicate_block:
        sim_score = 2
    elif max_overlap >= 0.45:
        sim_score = 6
    elif max_overlap >= 0.30:
        sim_score = 12
    else:
        sim_score = max(14, int(round(20 * (1.0 - max_overlap))))

    hook_score = 13
    if has_banned_opener:
        hook_score -= 7
    if beat1_pattern in ("failure_story", "contrarian_take", "numeric_claim"):
        hook_score = min(15, hook_score + 2)
    elif beat1_pattern == "empty":
        hook_score = 0
    hook_score = max(0, min(15, hook_score))

    ext_score = 13 if len(cur_tokens) >= 25 else 8
    rot_score = 4 if consecutive_same_hook else 9
    pol_score = 14
    if duplicate_beats > 0:
        pol_score -= min(8, duplicate_beats * 4)
    if intra_duplicate_block or narration_artifact_block or multi_cta_block:
        pol_score = min(pol_score, 3)
    if angle_completely_missing and max_overlap >= 0.45:
        pol_score -= 6
    elif not full_script_text:
        pol_score = 4
    pol_score = max(0, min(15, pol_score))

    breakdown = {
        "creator_angle_presence": presence_score,
        "self_similarity": sim_score,
        "hook_originality": hook_score,
        "external_overlap": ext_score,
        "format_rotation": rot_score,
        "policy_risk": pol_score,
    }
    llm_reasons: list[str] = []
    llm_fixes: list[str] = []

    # 5. LLM Auditor call via core/llm.py
    if full_script_text:
        audit_prompt = f"""Act as a strict YouTube Partner Program (YPP) Originality & Repetitious Content Safety Auditor.
Evaluate whether this technical script demonstrates authentic human authorship (creator's angle, real edge case, non-templated hook, low repetition risk).

Creator Angle Input:
{json.dumps(angle_dict, indent=2)}

Deterministic Signals:
- Missing/short Creator Angle fields: {short_or_empty or "none"}
- Ignored Creator Angle fields: {ignored_fields or "none"}
- Max Jaccard overlap vs creator's last 30 scripts: {round(max_overlap, 3)} ({most_similar_label or "n/a"})
- Beat 1 hook pattern: {beat1_pattern} (consecutive repeat: {consecutive_same_hook})
- Banned greeting/textbook Beat 1: {has_banned_opener}

Script Beats:
{json.dumps([{"id": b.get("id"), "beat_role": b.get("beat_role"), "scene_title": b.get("scene_title"), "narration": b.get("narration")} for b in beats], indent=2)[:9000]}

Score these 6 exact integer categories (respect max caps):
- creator_angle_presence: 0-25
- self_similarity: 0-20 (20 = fresh/unique, 0 = cloned)
- hook_originality: 0-15
- external_overlap: 0-15 (15 = original commentary vs generic textbook summary)
- format_rotation: 0-10
- policy_risk: 0-15 (15 = YPP safe, <=6 = high repetitious/reused policy risk)

Return strict JSON:
{{"breakdown": {{"creator_angle_presence": 0, "self_similarity": 0, "hook_originality": 0, "external_overlap": 0, "format_rotation": 0, "policy_risk": 0}}, "reasons": ["..."], "suggested_fixes": ["..."]}}"""
        raw_audit = call_llm(audit_prompt, json_mode=True, token=token)
        if raw_audit:
            try:
                parsed = json.loads(raw_audit)
                llm_bd = parsed.get("breakdown") or {}
                if isinstance(llm_bd, dict):
                    for k, max_v in YPP_CATEGORY_MAX.items():
                        if k in llm_bd and isinstance(llm_bd[k], (int, float)):
                            llm_val = max(0, min(max_v, int(round(float(llm_bd[k])))))
                            breakdown[k] = min(breakdown[k], llm_val) if (
                                (k == "creator_angle_presence" and (short_or_empty or ignored_fields))
                                or (k == "self_similarity" and max_overlap >= 0.30)
                                or (k == "format_rotation" and consecutive_same_hook)
                                or (k == "hook_originality" and has_banned_opener)
                                or (k == "policy_risk" and duplicate_beats > 0)
                            ) else llm_val
                for r in parsed.get("reasons") or []:
                    rs = str(r).strip()
                    if rs:
                        llm_reasons.append(rs)
                for fx in parsed.get("suggested_fixes") or []:
                    fxs = str(fx).strip()
                    if fxs:
                        llm_fixes.append(fxs)
            except Exception:
                pass

    all_reasons: list[str] = []
    for item in det_reasons + llm_reasons:
        if item and item not in all_reasons:
            all_reasons.append(item)
    all_fixes: list[str] = []
    for item in det_fixes + llm_fixes:
        if item and item not in all_fixes:
            all_fixes.append(item)

    readiness_score = max(0, min(100, sum(int(breakdown[k]) for k in YPP_CATEGORY_MAX)))
    weak_cats = [k for k, max_v in YPP_CATEGORY_MAX.items() if breakdown[k] < (max_v * 0.5)]
    high_policy_risk = breakdown["policy_risk"] < (YPP_CATEGORY_MAX["policy_risk"] * 0.5)
    ignored_provided_angle = (not angle_completely_missing) and (len(ignored_fields) >= 2)
    non_angle_score = readiness_score - int(breakdown["creator_angle_presence"])

    immediate_block = intra_duplicate_block or narration_artifact_block or multi_cta_block
    if (
        immediate_block
        or high_policy_risk
        or ignored_provided_angle
        or (not angle_completely_missing and readiness_score < 60)
        or (angle_completely_missing and non_angle_score < 45)
    ):
        verdict = "BLOCK"
    elif readiness_score >= 80 and not weak_cats and not short_or_empty:
        verdict = "PASS"
    else:
        verdict = "NEEDS_REVIEW"

    gate_obj = YppGateResult(
        readiness_score=readiness_score,
        verdict=verdict,
        breakdown=breakdown,
        reasons=all_reasons or (["Ready for packaging and publication."] if verdict == "PASS" else ["Review script originality and Creator Angle alignment."]),
        suggested_fixes=all_fixes,
    )
    gate_dict = gate_obj.model_dump()
    if project_id:
        try:
            save_ypp_gate_result(token or "default", project_id, gate_dict)
        except Exception:
            pass
    return gate_dict


class YppGateReq(BaseModel):
    slug: str
    script_beats: Optional[list] = None
    creator_angle: Optional[CreatorAngle] = None


@router.post("/api/module7/ypp_gate")
def module7_ypp_gate(req: YppGateReq, x_user_token: Optional[str] = Header(default="default")):
    """Run deterministic + LLM YPP-Readiness evaluation for a project and persist verdict."""
    tok = (x_user_token or "default").strip() or "default"
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    plan_path = os.path.join(pdir, "plan.json")
    plan_obj: dict = {}
    if os.path.exists(plan_path):
        try:
            with open(plan_path, encoding="utf-8") as f:
                plan_obj = json.load(f)
        except Exception:
            plan_obj = {}

    beats = req.script_beats if req.script_beats is not None else (plan_obj.get("scenes") or [])
    c_angle = (
        req.creator_angle.model_dump()
        if req.creator_angle is not None
        else (plan_obj.get("creator_angle") or get_creator_angle(tok, req.slug))
    )
    recent = get_recent_scripts(tok, limit=30, exclude_slug=req.slug)
    res = evaluate_ypp_readiness(req.slug, beats, c_angle, recent, token=tok)
    log_activity(tok, "module7_qa", "ypp_gate_check", topic_or_context=plan_obj.get("topic") or req.slug, slug=req.slug, payload=res)
    return res


@router.get("/api/module7/history")
def module7_qa_history(x_user_token: Optional[str] = Header(default="default")):
    """Return the last 3 distinct Critic & Fixer QA sessions so users can resume recent QA work."""
    tok = (x_user_token or "default").strip() or "default"
    acts = get_activities(tok, limit=30, module="module7_qa")
    by_slug: dict[str, dict] = {}
    order: list[str] = []
    for a in acts:
        slug = (a.get("slug") or "").strip()
        if not slug:
            continue
        pl = dict(a.get("payload") or {})
        act_name = a.get("action") or ""
        if slug not in by_slug:
            if len(order) >= 3:
                continue
            order.append(slug)
            by_slug[slug] = {
                "slug": slug,
                "topic": a.get("topic_or_context") or slug.replace("_", " ").title(),
                "score": pl.get("score"),
                "passed": pl.get("passed"),
                "video_url": "",
                "fixed_video_url": "",
                "issues": [],
                "planned_fixes": [],
                "levels": [],
                "ypp_gate": None,
                "post_fix_verification": None,
                "updated_at": a.get("created_at") or "",
            }
        rec = by_slug[slug]
        if act_name == "critic_check":
            rec["score"] = pl.get("score", rec["score"])
            rec["passed"] = pl.get("passed", rec["passed"])
            rec["video_url"] = pl.get("video_url") or rec["video_url"]
            rec["issues"] = pl.get("issues") or rec["issues"]
            rec["planned_fixes"] = pl.get("planned_fixes") or rec["planned_fixes"]
            rec["levels"] = pl.get("levels") or rec["levels"]
            if pl.get("ypp_gate"):
                rec["ypp_gate"] = pl["ypp_gate"]
        elif act_name == "fixer_patch":
            rec["fixed_video_url"] = pl.get("video_url") or rec["fixed_video_url"]
            if pl.get("post_fix_verification"):
                rec["post_fix_verification"] = pl["post_fix_verification"]
        elif act_name == "ypp_gate_check" and not rec["ypp_gate"]:
            rec["ypp_gate"] = pl
    return {"items": [by_slug[s] for s in order]}


