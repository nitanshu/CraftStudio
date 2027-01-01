"""Module 5: Dedicated Voiceover & Sync Studio (Human Per-Scene Recording + AI TTS Fallback + Spoken-Only Lexicon)."""
from datetime import datetime, timezone
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
from typing import Optional

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel

from core.cancel_registry import TaskCancelledError, raise_if_cancelled, run_cancellable, set_task_progress, task_scope
from core.config import DATA_DIR, EDGE_TTS, PROJECTS_DIR, ffprobe_duration, synthesize_edge_tts
from core.db import emit_step_log, log_activity, upsert_project_state
from core.schemas import VoiceReq

router = APIRouter(tags=["module5"])

_SAFE_SLUG_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,160}$")


def _safe_slug(slug: str) -> str:
    clean = str(slug or "").strip()
    if not clean or ".." in clean or "/" in clean or "\\" in clean or not _SAFE_SLUG_RE.match(clean):
        raise HTTPException(400, "Invalid project slug.")
    return clean


def _is_valid_audio_file(path: str) -> bool:
    if not path or not os.path.exists(path) or os.path.getsize(path) <= 128:
        return False
    try:
        return float(ffprobe_duration(path) or 0.0) > 0.05
    except Exception:
        return False


def _transcode_recorded_voice(src_path: str, out_mp3: str) -> float:
    """Transcode & polish uploaded/recorded audio (WebM/OGG/MP4/WAV/MP3/M4A) into clean 192k stereo MP3."""
    os.makedirs(os.path.dirname(os.path.abspath(out_mp3)), exist_ok=True)
    tmp_mp3 = f"{out_mp3}.rec.tmp.mp3"
    try:
        # Probe source duration first; loudnorm can fail on ultra-short (<0.5s) recordings.
        try:
            src_dur = float(ffprobe_duration(src_path) or 0.0)
        except Exception:
            src_dur = 0.0

        attempts = (
            ["highpass=f=75,loudnorm=I=-16:TP=-1.5:LRA=11", "highpass=f=75"]
            if src_dur >= 0.5
            else ["highpass=f=75", None]
        )
        last_err: Optional[Exception] = None
        for af in attempts:
            if os.path.exists(tmp_mp3):
                try:
                    os.remove(tmp_mp3)
                except OSError:
                    pass
            cmd = ["ffmpeg", "-y", "-i", src_path, "-vn"]
            if af:
                cmd.extend(["-af", af])
            cmd.extend(["-ar", "44100", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k", tmp_mp3])
            try:
                subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=120)
                if _is_valid_audio_file(tmp_mp3):
                    dur = float(ffprobe_duration(tmp_mp3))
                    os.replace(tmp_mp3, out_mp3)
                    return dur
                last_err = RuntimeError("Transcoded audio was empty or invalid.")
            except Exception as exc:
                last_err = exc
        raise RuntimeError(f"Could not process recorded audio: {last_err}")
    finally:
        if os.path.exists(tmp_mp3):
            try:
                os.remove(tmp_mp3)
            except OSError:
                pass


def _segment_index_map(existing: list) -> dict[int, dict]:
    by_idx: dict[int, dict] = {}
    for pos, seg in enumerate(existing or []):
        if not isinstance(seg, dict):
            continue
        idx = seg.get("scene_index")
        if idx is None:
            clip = str(seg.get("clip") or "")
            m = re.match(r"^(\d+)\.", clip)
            if m:
                idx = int(m.group(1)) - 1
            elif seg.get("id") is not None:
                try:
                    idx = int(seg["id"]) - 1
                except Exception:
                    idx = pos
            else:
                idx = pos
        try:
            by_idx[int(idx)] = dict(seg)
        except Exception:
            continue
    return by_idx


def _sync_master_if_complete(
    slug: str,
    adir: str,
    plan: dict,
    voice: str,
    lexicon_text: Optional[str] = None,
) -> tuple[str, float]:
    """Build master_voiceover.wav & timing.json purely from existing seg_*.mp3 files if all scenes have audio."""
    scenes = plan.get("scenes") or []
    if not scenes:
        return "", 0.0
    for idx in range(len(scenes)):
        if not _is_valid_audio_file(os.path.join(adir, f"seg_{idx}.mp3")):
            return "", 0.0
    try:
        from engines.hyperframes.adapter import build_master_voiceover_and_timing

        timing = build_master_voiceover_and_timing(
            audio_dir=adir,
            scenes=scenes,
            title=plan.get("topic") or slug,
            voice=voice or plan.get("voice") or "en-US-AndrewNeural",
            fps=30,
            width=1920,
            height=1080,
            rate="+0%",
            lexicon_fn=lambda t: apply_pronunciation_lexicon(t, lexicon_text),
            reuse_existing=True,
        )
        master_url = f"/projects/{slug}/audio/master_voiceover.wav?v={int(time.time() * 1000)}"
        total_duration = round(float(timing.get("totalDurationSec") or 0.0), 2)
        plan["timing_path"] = os.path.join(adir, "timing.json")
        plan["master_audio_path"] = timing.get("masterAudioPath", "")
        plan["beat_timings"] = timing.get("beats", [])
        plan["total_duration"] = total_duration
        emit_step_log(f"Assembled loudnormed master_voiceover.wav & timing.json ({total_duration:.2f}s)")
        return master_url, total_duration
    except Exception as exc:
        emit_step_log(f"Note: master_voiceover.wav skipped ({exc})")
        return "", 0.0


def _sorted_segments(by_idx: dict[int, dict]) -> list[dict]:
    return [by_idx[k] for k in sorted(by_idx.keys())]


def _voice_counts(segments: list[dict]) -> tuple[int, int]:
    rec_cnt = sum(1 for s in segments if str(s.get("source") or "").lower() == "recorded")
    return rec_cnt, len(segments)


class MasterVoiceReq(BaseModel):
    slug: str
    fill_missing_with_tts: bool = False
    voice: str = "en-US-AndrewNeural"
    lexicon_text: Optional[str] = None


class TranslateTeleprompterReq(BaseModel):
    slug: str
    target_language: str = "hi"  # hi | hinglish | en
    force: bool = False


def _gtx_translate(text: str, tl: str = "hi") -> Optional[str]:
    clean = str(text or "").strip()
    if not clean:
        return ""
    try:
        q = urllib.parse.quote(clean)
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl={tl}&dt=t&q={q}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        out = "".join(seg[0] for seg in (data[0] or []) if seg and seg[0]).strip()
        return out or None
    except Exception:
        return None


@router.post("/api/module5/translate-teleprompter")
def translate_teleprompter(
    req: TranslateTeleprompterReq,
    x_user_token: Optional[str] = Header(default="default"),
):
    """Translate scene narrations into Hindi/Hinglish/English for the teleprompter without mutating original script."""
    clean_slug = _safe_slug(req.slug)
    pdir = os.path.join(PROJECTS_DIR, clean_slug)
    plan_path = os.path.join(pdir, "plan.json")
    if not os.path.exists(plan_path):
        raise HTTPException(404, f"Project '{clean_slug}' plan.json not found.")

    with open(plan_path, encoding="utf-8") as f:
        plan = json.load(f)
    scenes = plan.get("scenes") or []
    if not scenes:
        raise HTTPException(400, "Project has no scenes to translate.")

    raw_lang = str(req.target_language or "hi").strip().lower()
    if raw_lang in ("hinglish", "mixed", "hi-en", "hi_en"):
        target_lang = "hinglish"
    elif raw_lang.startswith("hi"):
        target_lang = "hi"
    else:
        target_lang = "en"

    cache_map = plan.get("teleprompter_translations") if isinstance(plan.get("teleprompter_translations"), dict) else {}
    cached_lines = cache_map.get(target_lang)
    if (
        not req.force
        and isinstance(cached_lines, list)
        and len(cached_lines) == len(scenes)
        and all(isinstance(x, str) and x.strip() for x in cached_lines)
    ):
        return {
            "ok": True,
            "slug": clean_slug,
            "target_language": target_lang,
            "lines": cached_lines,
            "cached": True,
            "provider": "cache",
        }

    originals = [str(sc.get("narration") or "").strip() for sc in scenes]
    translated_lines: Optional[list[str]] = None
    provider = ""

    # 1. Primary: conversational translation via configured LLM (Ollama -> Gemini)
    try:
        from core.llm import call_llm

        if target_lang == "hi":
            style_desc = (
                "natural, easy-to-speak conversational Hindi in Devanagari script (हिंदी), "
                "like a friendly Indian YouTube educator. Keep technical acronyms/numbers/units (API, Kafka, Redis, AI, ₹, LPA, %, USD) readable."
            )
        elif target_lang == "hinglish":
            style_desc = (
                "natural, easy-to-speak conversational Indian Hinglish (Romanized Hindi blended cleanly with English tech terms), "
                "like a friendly Indian YouTube educator."
            )
        else:
            style_desc = "clear, natural conversational English suitable for speaking on YouTube."

        prompt = (
            f"Translate each narration line below into {style_desc}\n"
            f"Preserve the exact count ({len(originals)} lines), order, facts, and numbers.\n"
            f"Return STRICT JSON: {{\"lines\": [\"line 1\", \"line 2\", ...]}}\n\n"
            f"Input lines:\n{json.dumps(originals, ensure_ascii=False)}"
        )
        raw = call_llm(prompt, json_mode=True, token=x_user_token)
        if raw:
            parsed = json.loads(raw)
            cand = parsed.get("lines") if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else None)
            if isinstance(cand, list) and len(cand) == len(originals):
                cleaned = [str(x or "").strip() or originals[i] for i, x in enumerate(cand)]
                if any(cleaned):
                    translated_lines = cleaned
                    provider = "llm"
    except Exception:
        translated_lines = None

    # 2. Automatic fallback: free Google Translate endpoint (Hindi / English)
    if not translated_lines and target_lang in ("hi", "en"):
        gtx_out: list[str] = []
        ok_count = 0
        for line in originals:
            if not line:
                gtx_out.append("")
                continue
            tr = _gtx_translate(line, tl=target_lang)
            if tr:
                gtx_out.append(tr)
                ok_count += 1
            else:
                gtx_out.append(line)
        if ok_count > 0:
            translated_lines = gtx_out
            provider = "google_translate"

    if not translated_lines:
        raise HTTPException(
            502,
            "Could not translate teleprompter lines. Check Ollama/Gemini settings or internet connection.",
        )

    cache_map[target_lang] = translated_lines
    plan["teleprompter_translations"] = cache_map
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2, ensure_ascii=False)

    return {
        "ok": True,
        "slug": clean_slug,
        "target_language": target_lang,
        "lines": translated_lines,
        "cached": False,
        "provider": provider,
    }

LEXICON_FILE = os.path.join(DATA_DIR, "lexicon.json")
DEFAULT_LEXICON_TEXT = (
    "kubectl = kube control\n"
    "Nginx = engine x\n"
    "gRPC = G R P C\n"
    "etcd = et see dee\n"
    "SQLite = sequel lite\n"
    "OAuth = oh auth\n"
    "PostgreSQL = post gres Q L\n"
)


class LexiconReq(BaseModel):
    lexicon_text: str = ""


def load_lexicon_text() -> str:
    if os.path.exists(LEXICON_FILE):
        try:
            with open(LEXICON_FILE) as f:
                return json.load(f).get("lexicon_text", DEFAULT_LEXICON_TEXT)
        except Exception:
            pass
    return DEFAULT_LEXICON_TEXT


def save_lexicon_text(text: str) -> str:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(LEXICON_FILE, "w") as f:
        json.dump({"lexicon_text": text}, f, indent=2)
    return text


def apply_pronunciation_lexicon(text: str, lexicon_text: Optional[str] = None) -> str:
    """Replace technical terms ONLY in spoken TTS text, leaving captions/scripts untouched."""
    rules_raw = lexicon_text if lexicon_text is not None else load_lexicon_text()
    out = text or ""
    for line in (rules_raw or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        term, spoken = [p.strip() for p in line.split("=", 1)]
        if term and spoken:
            out = re.sub(rf"(?i)\b{re.escape(term)}\b", spoken, out)
    return out


@router.get("/api/module5/lexicon")
def get_lexicon():
    return {"lexicon_text": load_lexicon_text()}


@router.post("/api/module5/lexicon")
def set_lexicon(req: LexiconReq):
    saved = save_lexicon_text(req.lexicon_text)
    return {"lexicon_text": saved}


@router.post("/api/module5/voiceover")
def module5_voiceover(req: VoiceReq, x_user_token: Optional[str] = Header(default="default"), x_task_id: Optional[str] = Header(default="")):
    with task_scope(x_user_token, x_task_id, "voiceover"):
        try:
            return _run_module5_voiceover(req, x_user_token=x_user_token)
        except TaskCancelledError:
            raise HTTPException(499, "Voiceover generation stopped by user.")
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(502, f"AI voiceover sync failed: {exc}")


@router.post("/api/module5/voiceover/record/{slug}/{scene_index}")
async def record_scene_voiceover(
    slug: str,
    scene_index: int,
    file: UploadFile = File(...),
    language: str = Form("en"),
    narration: Optional[str] = Form(None),
    x_user_token: Optional[str] = Header(default="default"),
):
    """Upload and normalize a user-recorded voice clip for a specific scene (English, Hindi, or mixed)."""
    clean_slug = _safe_slug(slug)
    pdir = os.path.join(PROJECTS_DIR, clean_slug)
    plan_path = os.path.join(pdir, "plan.json")
    if not os.path.exists(plan_path):
        raise HTTPException(404, f"Project '{clean_slug}' plan.json not found.")

    with open(plan_path, encoding="utf-8") as f:
        plan = json.load(f)
    scenes = plan.get("scenes") or []
    if scene_index < 0 or scene_index >= len(scenes):
        raise HTTPException(400, f"Invalid scene_index {scene_index} (project has {len(scenes)} scene(s)).")

    adir = os.path.join(pdir, "audio")
    os.makedirs(adir, exist_ok=True)
    orig_name = os.path.basename(file.filename or "recording.webm")
    ext = os.path.splitext(orig_name)[1].lower()
    if ext not in (".webm", ".ogg", ".opus", ".wav", ".mp3", ".m4a", ".mp4", ".aac", ".flac"):
        ext = ".webm"
    raw_upload = os.path.join(adir, f"_upload_seg_{scene_index}_{int(time.time() * 1000)}{ext}")
    out_mp3 = os.path.join(adir, f"seg_{scene_index}.mp3")

    try:
        content = await file.read()
        if not content or len(content) < 64:
            raise HTTPException(400, "Uploaded recording is empty. Please record again or upload a valid audio file.")
        with open(raw_upload, "wb") as out_f:
            out_f.write(content)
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

    eff_lang = str(language or "").strip().lower()
    if eff_lang not in ("en", "hi", "hinglish", "mixed"):
        eff_lang = str(plan.get("language") or "en").strip().lower()
        if eff_lang not in ("en", "hi", "hinglish", "mixed"):
            eff_lang = "en"
    plan["language"] = eff_lang

    sc = scenes[scene_index]
    if narration is not None and narration.strip():
        sc["narration"] = narration.strip()
        plan["scenes"] = scenes

    clip_name = sc.get("clip") or f"{scene_index + 1}.mp4"
    clip_path = os.path.join(pdir, "clips", clip_name)
    cdur = ffprobe_duration(clip_path) if os.path.exists(clip_path) else max(10.0, round(adur + 0.8, 2))
    ts_ms = int(time.time() * 1000)
    recorded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    seg_entry = {
        "id": sc.get("id", scene_index + 1),
        "scene_index": scene_index,
        "clip": clip_name,
        "audio_url": f"/projects/{clean_slug}/audio/seg_{scene_index}.mp3?v={ts_ms}",
        "audio_duration": round(adur, 2),
        "clip_duration": round(cdur, 2),
        "fits_window": adur <= (cdur - 0.5),
        "source": "recorded",
        "language": eff_lang,
        "recorded_at": recorded_at,
    }

    by_idx = _segment_index_map(plan.get("voiceover_segments") or [])
    by_idx[scene_index] = seg_entry
    segments = _sorted_segments(by_idx)
    plan["voiceover_segments"] = segments
    rec_cnt, seg_cnt = _voice_counts(segments)
    plan["voice_source"] = "recorded" if (seg_cnt > 0 and rec_cnt == seg_cnt) else "hybrid"

    master_audio_url, total_duration = _sync_master_if_complete(
        clean_slug, adir, plan, voice=plan.get("voice") or "en-US-AndrewNeural"
    )
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)

    all_ready = all(_is_valid_audio_file(os.path.join(adir, f"seg_{i}.mp3")) for i in range(len(scenes)))
    res = {
        "ok": True,
        "slug": clean_slug,
        "scene_index": scene_index,
        "segment": seg_entry,
        "segments": segments,
        "recorded_count": rec_cnt,
        "total_scenes": len(scenes),
        "all_recorded": rec_cnt == len(scenes),
        "all_ready": all_ready,
        "master_audio_url": master_audio_url,
        "total_duration": total_duration,
    }
    log_activity(
        x_user_token,
        "module5_voiceover",
        "record_scene_voice",
        topic_or_context=f"Scene {scene_index + 1} ({eff_lang.upper()})",
        slug=clean_slug,
        payload=seg_entry,
    )
    upsert_project_state(
        x_user_token,
        slug=clean_slug,
        status="working_on",
        last_module="module5_voiceover",
        last_action="voiceover_recorded",
    )
    return res


@router.delete("/api/module5/voiceover/record/{slug}/{scene_index}")
def delete_scene_voiceover(
    slug: str,
    scene_index: int,
    x_user_token: Optional[str] = Header(default="default"),
):
    """Remove a recorded/synthesized voice clip for a specific scene."""
    clean_slug = _safe_slug(slug)
    pdir = os.path.join(PROJECTS_DIR, clean_slug)
    plan_path = os.path.join(pdir, "plan.json")
    if not os.path.exists(plan_path):
        raise HTTPException(404, f"Project '{clean_slug}' plan.json not found.")

    with open(plan_path, encoding="utf-8") as f:
        plan = json.load(f)
    scenes = plan.get("scenes") or []
    if scene_index < 0 or scene_index >= len(scenes):
        raise HTTPException(400, f"Invalid scene_index {scene_index}.")

    seg_mp3 = os.path.join(pdir, "audio", f"seg_{scene_index}.mp3")
    if os.path.exists(seg_mp3):
        try:
            os.remove(seg_mp3)
        except OSError:
            pass

    by_idx = _segment_index_map(plan.get("voiceover_segments") or [])
    by_idx.pop(scene_index, None)
    segments = _sorted_segments(by_idx)
    plan["voiceover_segments"] = segments
    rec_cnt, seg_cnt = _voice_counts(segments)
    plan["voice_source"] = "recorded" if (seg_cnt > 0 and rec_cnt == seg_cnt) else ("tts" if (seg_cnt > 0 and rec_cnt == 0) else ("hybrid" if seg_cnt > 0 else ""))
    plan.pop("master_audio_path", None)
    plan.pop("timing_path", None)
    plan.pop("beat_timings", None)

    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)

    return {
        "ok": True,
        "slug": clean_slug,
        "scene_index": scene_index,
        "segments": segments,
        "recorded_count": rec_cnt,
        "total_scenes": len(scenes),
    }


@router.post("/api/module5/voiceover/master")
def master_voiceover(req: MasterVoiceReq, x_user_token: Optional[str] = Header(default="default")):
    """Assemble master_voiceover.wav & timing.json from recorded tracks (optionally filling missing scenes via Edge-TTS)."""
    clean_slug = _safe_slug(req.slug)
    pdir = os.path.join(PROJECTS_DIR, clean_slug)
    adir = os.path.join(pdir, "audio")
    plan_path = os.path.join(pdir, "plan.json")
    if not os.path.exists(plan_path):
        raise HTTPException(404, f"Project '{clean_slug}' plan.json not found.")
    os.makedirs(adir, exist_ok=True)

    with open(plan_path, encoding="utf-8") as f:
        plan = json.load(f)
    scenes = plan.get("scenes") or []
    if not scenes:
        raise HTTPException(400, "Project has no scenes to master.")

    missing = [i for i in range(len(scenes)) if not _is_valid_audio_file(os.path.join(adir, f"seg_{i}.mp3"))]
    if missing and not req.fill_missing_with_tts:
        missing_nums = ", ".join(str(i + 1) for i in missing)
        raise HTTPException(400, f"Missing voice audio for scene(s): {missing_nums}. Record them or enable AI fill for remaining scenes.")

    by_idx = _segment_index_map(plan.get("voiceover_segments") or [])
    filled_indices: list[int] = []
    ts_ms = int(time.time() * 1000)
    for idx in missing:
        sc = scenes[idx]
        raw_mp3 = os.path.join(adir, f"seg_{idx}.mp3")
        spoken_text = apply_pronunciation_lexicon(sc.get("narration") or "", req.lexicon_text)
        emit_step_log(f"Filling unrecorded Scene {idx + 1}/{len(scenes)} via {req.voice}...")
        adur = synthesize_edge_tts(
            spoken_text,
            raw_mp3,
            voice=req.voice,
            rate="+0%",
            retries=3,
            reuse_valid=False,
            runner=run_cancellable,
        )
        clip_name = sc.get("clip") or f"{idx + 1}.mp4"
        clip_path = os.path.join(pdir, "clips", clip_name)
        cdur = ffprobe_duration(clip_path) if os.path.exists(clip_path) else max(10.0, round(adur + 0.8, 2))
        by_idx[idx] = {
            "id": sc.get("id", idx + 1),
            "scene_index": idx,
            "clip": clip_name,
            "audio_url": f"/projects/{clean_slug}/audio/seg_{idx}.mp3?v={ts_ms}",
            "audio_duration": round(adur, 2),
            "clip_duration": round(cdur, 2),
            "fits_window": adur <= (cdur - 0.5),
            "source": "tts",
        }
        filled_indices.append(idx)

    # Ensure every existing audio file on disk is represented in segments metadata
    for idx, sc in enumerate(scenes):
        seg_mp3 = os.path.join(adir, f"seg_{idx}.mp3")
        if idx not in by_idx and _is_valid_audio_file(seg_mp3):
            adur = float(ffprobe_duration(seg_mp3))
            clip_name = sc.get("clip") or f"{idx + 1}.mp4"
            clip_path = os.path.join(pdir, "clips", clip_name)
            cdur = ffprobe_duration(clip_path) if os.path.exists(clip_path) else max(10.0, round(adur + 0.8, 2))
            by_idx[idx] = {
                "id": sc.get("id", idx + 1),
                "scene_index": idx,
                "clip": clip_name,
                "audio_url": f"/projects/{clean_slug}/audio/seg_{idx}.mp3?v={ts_ms}",
                "audio_duration": round(adur, 2),
                "clip_duration": round(cdur, 2),
                "fits_window": adur <= (cdur - 0.5),
                "source": "recorded",
            }

    segments = _sorted_segments(by_idx)
    plan["voiceover_segments"] = segments
    rec_cnt, seg_cnt = _voice_counts(segments)
    plan["voice_source"] = "recorded" if (seg_cnt > 0 and rec_cnt == seg_cnt) else ("tts" if rec_cnt == 0 else "hybrid")

    master_audio_url, total_duration = _sync_master_if_complete(
        clean_slug, adir, plan, voice=req.voice, lexicon_text=req.lexicon_text
    )
    if not master_audio_url:
        raise HTTPException(500, "Failed to assemble master_voiceover.wav from scene audio tracks.")

    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)

    res = {
        "ok": True,
        "slug": clean_slug,
        "segments": segments,
        "master_audio_url": master_audio_url,
        "total_duration": total_duration,
        "recorded_count": rec_cnt,
        "total_scenes": len(scenes),
        "filled_with_tts": filled_indices,
    }
    log_activity(x_user_token, "module5_voiceover", "master_voiceover", topic_or_context=plan.get("topic") or clean_slug, slug=clean_slug, payload=res)
    upsert_project_state(
        x_user_token,
        slug=clean_slug,
        status="working_on",
        last_module="module5_voiceover",
        last_action="voiceover_mastered",
    )
    return res


def _run_module5_voiceover(req: VoiceReq, x_user_token: Optional[str] = None):
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    adir = os.path.join(pdir, "audio")
    os.makedirs(adir, exist_ok=True)
    if req.lexicon_text is not None:
        save_lexicon_text(req.lexicon_text)

    plan_path = os.path.join(pdir, "plan.json")
    plan = {}
    if os.path.exists(plan_path):
        with open(plan_path, encoding="utf-8") as f:
            plan = json.load(f)

    existing_by_idx = _segment_index_map(plan.get("voiceover_segments") or [])
    preserve_rec = bool(getattr(req, "preserve_recorded", True))
    results = []
    ts_ms = int(time.time() * 1000)

    total_sc = len(req.scenes)
    for idx, sc in enumerate(req.scenes):
        raise_if_cancelled()
        set_task_progress(
            pct=max(5, int((idx / max(1, total_sc)) * 84)),
            done=idx,
            total=total_sc,
            unit="voices",
            stage=f"Synthesizing voice {idx + 1}/{total_sc}",
        )
        raw_mp3 = os.path.join(adir, f"seg_{idx}.mp3")
        clip_name = sc.get("clip") or f"{idx + 1}.mp4"
        clip_path = os.path.join(pdir, "clips", clip_name)
        cdur = ffprobe_duration(clip_path) if os.path.exists(clip_path) else 10.0

        prev = existing_by_idx.get(idx) or {}
        if preserve_rec and str(prev.get("source") or "").lower() == "recorded" and _is_valid_audio_file(raw_mp3):
            adur = float(ffprobe_duration(raw_mp3))
            emit_step_log(f"Keeping your recorded voice for Scene {idx + 1}/{total_sc} ({round(adur, 2)}s)")
            results.append({
                **prev,
                "id": sc.get("id", idx + 1),
                "scene_index": idx,
                "clip": clip_name,
                "audio_url": prev.get("audio_url") or f"/projects/{req.slug}/audio/seg_{idx}.mp3?v={ts_ms}",
                "audio_duration": round(adur, 2),
                "clip_duration": round(cdur, 2),
                "fits_window": adur <= (cdur - 0.5),
                "source": "recorded",
            })
            continue

        spoken_text = apply_pronunciation_lexicon(sc["narration"], req.lexicon_text)
        emit_step_log(f"Generating voiceover {idx + 1}/{total_sc} ({clip_name}) via {req.voice}...")
        adur = synthesize_edge_tts(
            spoken_text,
            raw_mp3,
            voice=req.voice,
            rate="+0%",
            retries=3,
            reuse_valid=False,
            runner=run_cancellable,
        )
        emit_step_log(f"Voice {idx + 1}/{total_sc} ready: {round(adur, 2)}s audio / {round(cdur, 2)}s clip")
        results.append({
            "id": sc.get("id", idx + 1),
            "scene_index": idx,
            "clip": clip_name,
            "audio_url": f"/projects/{req.slug}/audio/seg_{idx}.mp3?v={ts_ms}",
            "audio_duration": round(adur, 2),
            "clip_duration": round(cdur, 2),
            "fits_window": adur <= (cdur - 0.5),
            "source": "tts",
        })

    master_audio_url = ""
    total_duration = 0.0
    if req.scenes:
        try:
            set_task_progress(pct=88, done=total_sc, total=total_sc, unit="voices", stage="Mastering audio & timing", remaining_label="Finalizing WAV")
            from engines.hyperframes.adapter import build_master_voiceover_and_timing

            timing = build_master_voiceover_and_timing(
                audio_dir=adir,
                scenes=req.scenes,
                title=plan.get("topic") or req.slug,
                voice=req.voice,
                fps=30,
                width=1920,
                height=1080,
                rate="+0%",
                lexicon_fn=lambda t: apply_pronunciation_lexicon(t, req.lexicon_text),
                reuse_existing=True,
            )
            master_audio_url = f"/projects/{req.slug}/audio/master_voiceover.wav?v={ts_ms}"
            total_duration = round(float(timing.get("totalDurationSec") or 0.0), 2)
            emit_step_log(f"Assembled loudnormed master_voiceover.wav & timing.json ({total_duration:.2f}s)")
            if os.path.exists(plan_path):
                plan["timing_path"] = os.path.join(adir, "timing.json")
                plan["master_audio_path"] = timing.get("masterAudioPath", "")
                plan["beat_timings"] = timing.get("beats", [])
                plan["total_duration"] = total_duration
        except Exception as exc:
            emit_step_log(f"Note: master_voiceover.wav skipped ({exc})")

    if os.path.exists(plan_path):
        plan["scenes"] = req.scenes
        plan["voice"] = req.voice
        plan["voiceover_segments"] = results
        rec_cnt, seg_cnt = _voice_counts(results)
        plan["voice_source"] = "recorded" if (seg_cnt > 0 and rec_cnt == seg_cnt) else ("tts" if rec_cnt == 0 else "hybrid")
        with open(plan_path, "w", encoding="utf-8") as f:
            json.dump(plan, f, indent=2)

    res = {
        "slug": req.slug,
        "segments": results,
        "master_audio_url": master_audio_url,
        "total_duration": total_duration,
    }
    log_activity(x_user_token, "module5_voiceover", "generate_voiceover", topic_or_context=req.voice, slug=req.slug, payload=res)
    upsert_project_state(
        x_user_token,
        slug=req.slug,
        status="working_on",
        last_module="module5_voiceover",
        last_action="voiceover_synced",
    )
    return res
