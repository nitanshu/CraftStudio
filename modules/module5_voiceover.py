"""Module 5: Dedicated Voiceover & Sync Studio + Spoken-Only Pronunciation Lexicon."""
import json
import os
import re
import subprocess
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from core.cancel_registry import TaskCancelledError, raise_if_cancelled, run_cancellable, set_task_progress, task_scope
from core.config import DATA_DIR, EDGE_TTS, PROJECTS_DIR, ffprobe_duration, synthesize_edge_tts
from core.db import emit_step_log, log_activity, upsert_project_state
from core.schemas import VoiceReq

router = APIRouter(tags=["module5"])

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


def _run_module5_voiceover(req: VoiceReq, x_user_token: Optional[str] = None):
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    adir = os.path.join(pdir, "audio")
    os.makedirs(adir, exist_ok=True)
    if req.lexicon_text is not None:
        save_lexicon_text(req.lexicon_text)
    results = []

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
        spoken_text = apply_pronunciation_lexicon(sc["narration"], req.lexicon_text)
        emit_step_log(f"Generating voiceover {idx + 1}/{total_sc} ({sc['clip']}) via {req.voice}...")
        adur = synthesize_edge_tts(
            spoken_text,
            raw_mp3,
            voice=req.voice,
            rate="+0%",
            retries=3,
            reuse_valid=False,
            runner=run_cancellable,
        )
        clip_path = os.path.join(pdir, "clips", sc["clip"])
        cdur = ffprobe_duration(clip_path) if os.path.exists(clip_path) else 10.0
        emit_step_log(f"Voice {idx + 1}/{total_sc} ready: {round(adur, 2)}s audio / {round(cdur, 2)}s clip")
        results.append({
            "id": sc.get("id", idx + 1),
            "clip": sc["clip"],
            "audio_url": f"/projects/{req.slug}/audio/seg_{idx}.mp3",
            "audio_duration": round(adur, 2),
            "clip_duration": round(cdur, 2),
            "fits_window": adur <= (cdur - 0.5),
        })

    plan_path = os.path.join(pdir, "plan.json")
    plan = {}
    if os.path.exists(plan_path):
        with open(plan_path) as f:
            plan = json.load(f)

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
            master_audio_url = f"/projects/{req.slug}/audio/master_voiceover.wav"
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
        with open(plan_path, "w") as f:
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
