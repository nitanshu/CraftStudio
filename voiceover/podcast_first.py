"""Podcast-First / Record-First Studio Pro workflow.

Lets creators record (or upload) their full voiceover naturally first — in Hindi,
Hinglish, or English — with zero moving screens or timers. CraftStudio then:
  1. Polishes audio (-16 LUFS, highpass=75Hz) & optionally trims long silences (>1.5s)
  2. Transcribes with local Whisper sentence/word timestamps
  3. Groups the transcript into natural visual scenes (with English or Match-Spoken slide text)
  4. Slices the recording into exact seg_*.mp3 tracks + master_voiceover.wav + timing.json
  5. Saves a complete plan.json ready for Remotion / HyperFrames / Revideo rendering
"""
from datetime import datetime, timezone
import json
import os
import re
import subprocess
import time
from typing import Any, Optional

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile

from core.config import PROJECTS_DIR, ffprobe_duration, slugify
from core.db import emit_step_log, log_activity, upsert_project_state
from core.facecam_pip import extract_facecam_mp4, has_video_stream, slice_facecam_segment
from engines import normalize_render_engine
from engines.hyperframes.adapter import build_master_voiceover_and_timing
from engines.scene_schema import _dedupe_labels, _derive_scene_title, cap_label_words

router = APIRouter(tags=["podcast"])

_ALLOWED_ARCHETYPES = {
    "intro_hero",
    "cluster_hub",
    "roadmap",
    "concept_pill_flow",
    "stacked_anatomy",
    "partition_grid",
    "offset_timeline",
    "comparison_split",
    "outro_summary",
}


def _safe_project_slug(raw_slug: str, topic: str) -> str:
    cand = (raw_slug or "").strip()
    if cand and not any(x in cand for x in ("..", "/", "\\")) and re.match(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,160}$", cand):
        return cand
    base = slugify(topic or f"podcast_{int(time.time())}")[:80]
    return base if re.match(r"^[a-zA-Z0-9]", base) else f"podcast_{int(time.time())}"


def _prepare_podcast_audio(
    raw_path: str,
    master_mp3: str,
    wav_16k: str,
    trim_silences: bool = True,
) -> tuple[float, float, bool]:
    """Polish recorded audio (-16 LUFS) and optionally trim pauses >1.5s.

    Returns (raw_duration_sec, clean_duration_sec, actually_trimmed).
    """
    try:
        raw_dur = float(ffprobe_duration(raw_path) or 0.0)
    except Exception:
        raw_dur = 0.0

    def _run_polish(with_trim: bool) -> float:
        if os.path.exists(master_mp3):
            try:
                os.remove(master_mp3)
            except OSError:
                pass
        filters = ["highpass=f=75"]
        if with_trim:
            filters.append("silenceremove=stop_periods=-1:stop_duration=1.5:stop_silence=0.35:stop_threshold=-38dB")
        if raw_dur >= 0.5:
            filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")
        af = ",".join(filters)
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", raw_path, "-vn",
                "-af", af,
                "-ar", "44100", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k",
                master_mp3,
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
        )
        return float(ffprobe_duration(master_mp3) or 0.0)

    actually_trimmed = False
    clean_dur = 0.0
    if trim_silences:
        try:
            clean_dur = _run_polish(with_trim=True)
            if clean_dur >= 0.5:
                actually_trimmed = (raw_dur - clean_dur) >= 0.25
            else:
                clean_dur = _run_polish(with_trim=False)
        except Exception:
            clean_dur = _run_polish(with_trim=False)
    else:
        clean_dur = _run_polish(with_trim=False)

    if clean_dur <= 0.1:
        raise RuntimeError("Processed audio was empty or unreadable. Please record again or upload a valid audio file.")

    # Export 16kHz mono WAV for fast local Whisper transcription
    subprocess.run(
        ["ffmpeg", "-y", "-i", master_mp3, "-vn", "-ar", "16000", "-ac", "1", wav_16k],
        check=True,
        capture_output=True,
        text=True,
        timeout=180,
    )
    return round(raw_dur, 2), round(clean_dur, 2), actually_trimmed


def _transcribe_with_whisper(
    wav_16k: str,
    spoken_language: str = "auto",
    model_name: str = "base",
    clean_duration: float = 10.0,
    topic: str = "Podcast Video",
) -> tuple[list[dict[str, Any]], str]:
    """Run local Whisper transcription returning timestamped segments and detected language."""
    from tools.auto_captioner import _get_whisper

    safe_model = "small" if str(model_name or "").strip().lower() == "small" else "base"
    raw_lang = str(spoken_language or "auto").strip().lower()
    lang_opt: Optional[str] = None
    if raw_lang in ("hi", "hindi", "hi-in"):
        lang_opt = "hi"
    elif raw_lang in ("en", "english", "en-us", "en-in"):
        lang_opt = "en"
    else:
        lang_opt = None  # auto / hinglish

    model = _get_whisper(safe_model)
    result = model.transcribe(wav_16k, word_timestamps=True, fp16=False, language=lang_opt)
    detected_lang = str(result.get("language") or lang_opt or "en")

    segments: list[dict[str, Any]] = []
    for seg in (result.get("segments") or []):
        txt = str(seg.get("text") or "").strip()
        if not txt:
            continue
        st = max(0.0, float(seg.get("start") or 0.0))
        en = max(st + 0.1, min(clean_duration, float(seg.get("end") or (st + 1.0))))
        segments.append({
            "index": len(segments),
            "start": round(st, 3),
            "end": round(en, 3),
            "text": txt,
        })

    if not segments:
        segments.append({
            "index": 0,
            "start": 0.0,
            "end": round(max(1.0, clean_duration), 3),
            "text": f"Voice recording for {topic}.",
        })
    return segments, detected_lang


def _deterministic_group_segments(
    segments: list[dict[str, Any]],
    topic: str,
    target_scene_sec: float = 13.0,
) -> list[dict[str, Any]]:
    """Group Whisper segments deterministically into contiguous ~10-16s visual chapters."""
    groups: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    for seg in segments:
        cur.append(seg)
        span = seg["end"] - cur[0]["start"]
        if span >= target_scene_sec:
            groups.append(cur)
            cur = []
    if cur:
        if groups and (cur[-1]["end"] - cur[0]["start"]) < 3.5:
            groups[-1].extend(cur)
        else:
            groups.append(cur)

    rotation = ["intro_hero", "roadmap", "concept_pill_flow", "comparison_split", "stacked_anatomy", "partition_grid", "offset_timeline"]
    out: list[dict[str, Any]] = []
    n_tot = len(groups)
    for idx, grp in enumerate(groups):
        nar = " ".join(s["text"] for s in grp).strip()
        if idx == n_tot - 1 and n_tot >= 3:
            arch = "outro_summary"
        else:
            arch = rotation[idx % len(rotation)]
        raw_words = [w.strip(".,!?:;\"'()।") for w in nar.split() if len(w.strip(".,!?:;\"'()।")) >= 3]
        kp_chunks = _dedupe_labels(
            [" ".join(raw_words[k : k + 3]) for k in range(0, min(len(raw_words), 9), 3) if raw_words[k : k + 3]],
            max_items=4,
            max_words=5,
        )
        title_seed = topic if idx == 0 else ("DISTRIBUTED CRAFT" if arch == "outro_summary" else "")
        sc_stub = {"narration": nar, "key_points": kp_chunks}
        title = _derive_scene_title(title_seed, sc_stub, topic, idx)
        out.append({
            "segment_indices": [s["index"] for s in grp],
            "scene_title": cap_label_words(title, max_words=6).upper(),
            "archetype": arch,
            "key_points": kp_chunks or [cap_label_words(topic, max_words=4)],
            "nodes": [],
            "visual_prompt": f"Clean visual explainer diagram for {title}: {', '.join(kp_chunks[:3]) or topic}.",
        })
    return out


def _group_segments_into_scenes(
    segments: list[dict[str, Any]],
    topic: str,
    spoken_language: str,
    visual_language: str,
    token: Optional[str] = None,
) -> tuple[list[dict[str, Any]], str]:
    """Use LLM to group Whisper transcript into clean visual scenes, with deterministic fallback."""
    if not segments:
        return [], "fallback"

    n_seg = len(segments)
    lines_txt = "\n".join(f"[{s['index']}] ({s['start']:.1f}s - {s['end']:.1f}s): {s['text']}" for s in segments)
    is_en_visuals = str(visual_language or "en").strip().lower() != "match"

    if is_en_visuals:
        vis_lang_rule = (
            "ON-SCREEN VISUAL LANGUAGE — ENGLISH (MANDATORY):\n"
            "- Even if the spoken audio is Hindi or Hinglish, write EVERY 'scene_title', 'key_points', "
            "'nodes[].label', 'nodes[].sublabel', and 'visual_prompt' in crisp, concise ENGLISH (great for Indian tech YouTube!).\n"
            "- Never change or translate the audio itself — only create clean English slide labels summarizing what the speaker said."
        )
    else:
        vis_lang_rule = (
            f"ON-SCREEN VISUAL LANGUAGE — MATCH SPOKEN ({spoken_language}):\n"
            "- Write EVERY 'scene_title', 'key_points', and 'nodes' label matching the spoken language "
            "(Hindi Devanagari if Hindi was spoken, Hinglish if Hinglish, English if English).\n"
            "- Keep ONLY 'visual_prompt' in detailed English."
        )

    prompt = f"""You are editing a YouTube explainer video from a creator's recorded voiceover ("{topic}").
Group the timestamped transcript lines below into natural visual scenes (~8–22 seconds per scene, changing scene whenever the topic/point shifts).

STRICT RULES:
1. Cover EVERY transcript segment index from 0 to {n_seg - 1} in STRICT ascending contiguous order with ZERO gaps and ZERO overlaps.
2. NEVER output meta-labels like "OPENING HOOK", "HOOK", "INTRO", "BODY BEAT", "SCENE 1". Use crisp viewer-facing headlines (2–5 words, UPPERCASE).
3. Provide 2–4 concise `key_points` per scene (3–5 words each) and optional `nodes` (`[{{"label": "...", "sublabel": "..."}}]`) for flows/comparisons.
4. Pick a fitting `archetype` from: intro_hero | cluster_hub | roadmap | concept_pill_flow | stacked_anatomy | partition_grid | offset_timeline | comparison_split | outro_summary.
5. {vis_lang_rule}

Timestamped Transcript:
{lines_txt}

Return STRICT JSON:
{{
  "scenes": [
    {{
      "segment_indices": [0, 1],
      "scene_title": "SHORT HEADLINE",
      "archetype": "intro_hero",
      "key_points": ["Point 1", "Point 2", "Point 3"],
      "nodes": [{{"label": "Component A", "sublabel": "Role"}}],
      "visual_prompt": "Clean visual diagram prompt in English."
    }}
  ]
}}"""

    try:
        from core.llm import call_llm

        raw = call_llm(prompt, json_mode=True, token=token)
        if raw:
            parsed = json.loads(raw)
            cand_scenes = parsed.get("scenes") if isinstance(parsed, dict) else None
            if isinstance(cand_scenes, list) and cand_scenes:
                flat_indices: list[int] = []
                valid = True
                for sc in cand_scenes:
                    idxs = sc.get("segment_indices")
                    if not isinstance(idxs, list) or not idxs:
                        valid = False
                        break
                    for i_val in idxs:
                        flat_indices.append(int(i_val))
                if valid and flat_indices == list(range(n_seg)):
                    return cand_scenes, "llm"
    except Exception:
        pass

    return _deterministic_group_segments(segments, topic=topic), "fallback"


def _slice_audio_segment(src_mp3: str, out_mp3: str, start_sec: float, end_sec: float) -> float:
    dur = max(0.25, end_sec - start_sec)
    fade_d = min(0.025, dur * 0.15)
    fade_out_st = max(0.0, dur - fade_d)
    af = f"afade=t=in:st=0:d={fade_d:.3f},afade=t=out:st={fade_out_st:.3f}:d={fade_d:.3f}"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-ss", f"{start_sec:.3f}",
            "-t", f"{dur:.3f}",
            "-i", src_mp3,
            "-af", af,
            "-ar", "44100", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k",
            out_mp3,
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return round(float(ffprobe_duration(out_mp3) or dur), 2)


@router.post("/api/podcast/transcribe-and-plan")
async def podcast_transcribe_and_plan(
    file: UploadFile = File(...),
    topic: str = Form("My Podcast Video"),
    slug: str = Form(""),
    spoken_language: str = Form("auto"),  # auto | hi | en | hinglish
    visual_language: str = Form("en"),  # en | match
    whisper_model: str = Form("base"),  # base | small
    trim_silences: str = Form("true"),
    render_engine: str = Form("remotion"),
    aspect_ratio: str = Form("16:9"),
    x_user_token: Optional[str] = Header(default="default"),
):
    """Turn a single recorded/uploaded podcast audio track into synced scenes, prompts, and audio-first timing."""
    clean_topic = (topic or "").strip() or "My Podcast Video"
    clean_slug = _safe_project_slug(slug, clean_topic)
    pdir = os.path.join(PROJECTS_DIR, clean_slug)
    adir = os.path.join(pdir, "audio")
    os.makedirs(adir, exist_ok=True)
    os.makedirs(os.path.join(pdir, "clips"), exist_ok=True)

    orig_name = os.path.basename(file.filename or "podcast.webm")
    ext = os.path.splitext(orig_name)[1].lower()
    if ext not in (".webm", ".ogg", ".opus", ".wav", ".mp3", ".m4a", ".mp4", ".aac", ".flac"):
        ext = ".webm"

    raw_audio = os.path.join(adir, f"_podcast_raw{ext}")
    master_mp3 = os.path.join(adir, "podcast_master.mp3")
    wav_16k = os.path.join(adir, "_podcast_16k.wav")
    fdir = os.path.join(pdir, "facecam")
    facecam_master = os.path.join(fdir, "podcast_facecam.mp4")
    do_trim = str(trim_silences).strip().lower() not in ("0", "false", "no", "off")
    eff_visual_lang = "match" if str(visual_language or "en").strip().lower() == "match" else "en"
    eff_engine = normalize_render_engine(render_engine or "remotion")
    eff_ar = "9:16" if str(aspect_ratio or "16:9").strip() == "9:16" else "16:9"
    has_cam = False
    facecam_url = ""

    try:
        content = await file.read()
        if not content or len(content) < 64:
            raise HTTPException(400, "Recorded audio is empty. Please record again or upload a valid audio file.")
        with open(raw_audio, "wb") as out_f:
            out_f.write(content)

        # Optional Facecam detection: if recorded/uploaded media contains a video stream, preserve lip-sync
        has_cam = has_video_stream(raw_audio)
        if has_cam:
            do_trim = False
            emit_step_log("Detected facecam video track — disabling audio-only silence trim to preserve lip-sync...")
            try:
                os.makedirs(fdir, exist_ok=True)
                extract_facecam_mp4(raw_audio, facecam_master, max_size=512)
            except Exception as cam_exc:
                emit_step_log(f"Note: Facecam extraction skipped ({cam_exc})")
                has_cam = False

        emit_step_log("Polishing podcast audio (-16 LUFS) & trimming long silences..." if do_trim else "Polishing podcast audio (-16 LUFS)...")
        try:
            raw_dur, clean_dur, actually_trimmed = _prepare_podcast_audio(raw_audio, master_mp3, wav_16k, trim_silences=do_trim)
        except Exception as exc:
            raise HTTPException(400, f"Could not process podcast audio: {exc}")

        emit_step_log(f"Transcribing with local Whisper ({whisper_model}, lang={spoken_language})...")
        try:
            segments, detected_lang = _transcribe_with_whisper(
                wav_16k,
                spoken_language=spoken_language,
                model_name=whisper_model,
                clean_duration=clean_dur,
                topic=clean_topic,
            )
        except Exception as exc:
            raise HTTPException(502, f"Whisper transcription failed: {exc}")

        eff_spoken_lang = (
            "hi"
            if str(spoken_language).lower().startswith("hi") or detected_lang == "hi"
            else ("hinglish" if str(spoken_language).lower() == "hinglish" else ("en" if detected_lang == "en" else str(spoken_language or "auto")))
        )

        emit_step_log(f"Grouping {len(segments)} timestamped lines into visual scenes (visual_language={eff_visual_lang})...")
        grouped, grouping_provider = _group_segments_into_scenes(
            segments,
            topic=clean_topic,
            spoken_language=eff_spoken_lang,
            visual_language=eff_visual_lang,
            token=x_user_token,
        )

        # Clean stale seg_*.mp3 (and facecam/seg_*.mp4) files beyond new scene count
        for fn in os.listdir(adir):
            m = re.match(r"^seg_(\d+)\.mp3$", fn)
            if m and int(m.group(1)) >= len(grouped):
                try:
                    os.remove(os.path.join(adir, fn))
                except OSError:
                    pass
        if has_cam and os.path.isdir(fdir):
            for fn in os.listdir(fdir):
                m = re.match(r"^seg_(\d+)\.mp4$", fn)
                if m and int(m.group(1)) >= len(grouped):
                    try:
                        os.remove(os.path.join(fdir, fn))
                    except OSError:
                        pass

        ts_ms = int(time.time() * 1000)
        if has_cam and os.path.exists(facecam_master):
            facecam_url = f"/projects/{clean_slug}/facecam/podcast_facecam.mp4?v={ts_ms}"
        final_scenes: list[dict[str, Any]] = []
        vo_segments: list[dict[str, Any]] = []
        seen_titles: set[str] = set()

        for idx, grp in enumerate(grouped):
            idxs = [int(i) for i in grp["segment_indices"] if 0 <= int(i) < len(segments)]
            if not idxs:
                continue
            grp_segs = [segments[i] for i in idxs]
            slice_start = 0.0 if idx == 0 else max(0.0, grp_segs[0]["start"])
            if idx + 1 < len(grouped):
                next_idxs = [int(i) for i in grouped[idx + 1]["segment_indices"] if 0 <= int(i) < len(segments)]
                slice_end = segments[next_idxs[0]]["start"] if next_idxs else grp_segs[-1]["end"]
            else:
                slice_end = clean_dur
            slice_end = max(slice_start + 0.3, min(clean_dur, slice_end))

            narration = " ".join(s["text"] for s in grp_segs).strip()
            kps = _dedupe_labels(
                [str(k) for k in (grp.get("key_points") or [])],
                max_items=5,
                max_words=5,
            )
            arch = str(grp.get("archetype") or "concept_pill_flow").strip().lower()
            if arch not in _ALLOWED_ARCHETYPES:
                arch = "outro_summary" if (idx == len(grouped) - 1 and len(grouped) >= 3) else "concept_pill_flow"

            sc_title = _derive_scene_title(str(grp.get("scene_title") or ""), {"key_points": kps, "narration": narration}, clean_topic, idx)
            sc_title = cap_label_words(sc_title, max_words=6).upper() or f"PART {idx + 1}"
            if sc_title in seen_titles:
                sc_title = f"{sc_title} ({idx + 1})"
            seen_titles.add(sc_title)

            seg_mp3 = os.path.join(adir, f"seg_{idx}.mp3")
            adur = _slice_audio_segment(master_mp3, seg_mp3, slice_start, slice_end)
            if has_cam and os.path.exists(facecam_master):
                try:
                    slice_facecam_segment(facecam_master, os.path.join(fdir, f"seg_{idx}.mp4"), slice_start, slice_end)
                except Exception:
                    pass
            clip_name = f"{idx + 1}.mp4"
            nodes = grp.get("nodes") if isinstance(grp.get("nodes"), list) else []

            sc_obj = {
                "id": idx + 1,
                "clip": clip_name,
                "scene_title": sc_title,
                "archetype": arch,
                "key_points": kps or [cap_label_words(sc_title, max_words=4)],
                "nodes": nodes[:6],
                "narration": narration,
                "visual_prompt": str(grp.get("visual_prompt") or f"Visual explainer diagram for {sc_title}: {', '.join(kps[:3])}."),
                "duration_sec": round(adur, 2),
                "source_start_sec": round(slice_start, 2),
                "source_end_sec": round(slice_end, 2),
            }
            final_scenes.append(sc_obj)
            vo_segments.append({
                "id": idx + 1,
                "scene_index": idx,
                "clip": clip_name,
                "audio_url": f"/projects/{clean_slug}/audio/seg_{idx}.mp3?v={ts_ms}",
                "audio_duration": adur,
                "clip_duration": round(adur + 0.6, 2),
                "fits_window": True,
                "source": "recorded",
                "language": eff_spoken_lang,
                "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            })

        timing = build_master_voiceover_and_timing(
            audio_dir=adir,
            scenes=final_scenes,
            title=clean_topic,
            voice="recorded",
            fps=30,
            width=1080 if eff_ar == "9:16" else 1920,
            height=1920 if eff_ar == "9:16" else 1080,
            reuse_existing=True,
        )

        full_transcript = " ".join(s["text"] for s in segments).strip()
        plan_path = os.path.join(pdir, "plan.json")
        existing_plan: dict[str, Any] = {}
        if os.path.exists(plan_path):
            try:
                with open(plan_path, encoding="utf-8") as pf:
                    existing_plan = json.load(pf)
            except Exception:
                existing_plan = {}

        plan = {
            **existing_plan,
            "slug": clean_slug,
            "topic": clean_topic,
            "context": existing_plan.get("context") or "Podcast-First Explainer",
            "header_title": cap_label_words(clean_topic, max_words=5).upper(),
            "language": eff_spoken_lang,
            "visual_language": eff_visual_lang,
            "renderEngine": eff_engine,
            "aspectRatio": eff_ar,
            "voice_source": "recorded",
            "podcast_mode": True,
            "podcast_audio_url": f"/projects/{clean_slug}/audio/podcast_master.mp3?v={ts_ms}",
            "podcast_transcript": full_transcript,
            "has_facecam": bool(has_cam),
            "facecam_url": facecam_url,
            "facecam_shape": existing_plan.get("facecam_shape") or "circle",
            "scenes": final_scenes,
            "voiceover_segments": vo_segments,
            "timing_path": os.path.join(adir, "timing.json"),
            "master_audio_path": timing.get("masterAudioPath", ""),
            "beat_timings": timing.get("beats", []),
            "total_duration": round(float(timing.get("totalDurationSec") or clean_dur), 2),
        }
        with open(plan_path, "w", encoding="utf-8") as f:
            json.dump(plan, f, indent=2, ensure_ascii=False)

        log_activity(
            x_user_token,
            "podcast_first",
            "transcribe_and_plan",
            topic_or_context=clean_topic,
            slug=clean_slug,
            payload={
                "scenes": len(final_scenes),
                "spoken_language": eff_spoken_lang,
                "visual_language": eff_visual_lang,
                "raw_duration": raw_dur,
                "clean_duration": clean_dur,
                "silence_trimmed": actually_trimmed,
                "grouping_provider": grouping_provider,
            },
        )
        upsert_project_state(
            x_user_token,
            slug=clean_slug,
            title=clean_topic,
            status="working_on",
            last_module="podcast_first",
            last_action="podcast_scenes_ready",
            meta={"scene_count": len(final_scenes), "voice_source": "recorded"},
        )
        return {
            "ok": True,
            "slug": clean_slug,
            "plan": plan,
            "segments": vo_segments,
            "transcript": full_transcript,
            "silence_trimmed": actually_trimmed,
            "raw_duration": raw_dur,
            "clean_duration": clean_dur,
            "whisper_model": "small" if str(whisper_model).lower() == "small" else "base",
            "grouping_provider": grouping_provider,
            "spoken_language": eff_spoken_lang,
            "visual_language": eff_visual_lang,
            "has_facecam": bool(has_cam),
            "facecam_url": facecam_url,
        }
    finally:
        for tmp in (raw_audio, wav_16k):
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
