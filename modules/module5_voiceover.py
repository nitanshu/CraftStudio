"""Module 5: Dedicated Voiceover & Sync Studio + Spoken-Only Pronunciation Lexicon."""
import json
import os
import re
import subprocess
from typing import Optional

from fastapi import APIRouter, Header
from pydantic import BaseModel

from core.config import DATA_DIR, EDGE_TTS, PROJECTS_DIR, ffprobe_duration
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
def module5_voiceover(req: VoiceReq, x_user_token: Optional[str] = Header(default="default")):
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    adir = os.path.join(pdir, "audio")
    os.makedirs(adir, exist_ok=True)
    if req.lexicon_text is not None:
        save_lexicon_text(req.lexicon_text)
    results = []

    total_sc = len(req.scenes)
    for idx, sc in enumerate(req.scenes):
        raw_mp3 = os.path.join(adir, f"seg_{idx}.mp3")
        spoken_text = apply_pronunciation_lexicon(sc["narration"], req.lexicon_text)
        emit_step_log(f"Generating voiceover {idx + 1}/{total_sc} ({sc['clip']}) via {req.voice}...")
        subprocess.run([EDGE_TTS, "--voice", req.voice, "--text", spoken_text, "--write-media", raw_mp3], check=True)
        adur = ffprobe_duration(raw_mp3)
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
    if os.path.exists(plan_path):
        with open(plan_path) as f:
            plan = json.load(f)
        plan["scenes"] = req.scenes
        plan["voice"] = req.voice
        plan["voiceover_segments"] = results
        with open(plan_path, "w") as f:
            json.dump(plan, f, indent=2)

    res = {"slug": req.slug, "segments": results}
    log_activity(x_user_token, "module5_voiceover", "generate_voiceover", topic_or_context=req.voice, slug=req.slug, payload=res)
    upsert_project_state(
        x_user_token,
        slug=req.slug,
        status="working_on",
        last_module="module5_voiceover",
        last_action="voiceover_synced",
    )
    return res
