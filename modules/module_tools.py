"""Rapid Media Tools: Auto-Captioner, Ratio Converter (16:9 / 9:16 / 1:1) & AI Voice Studio."""
import base64
import os
import re
import subprocess
import tempfile
import uuid
import wave
from pathlib import Path
from typing import Optional

import pysubs2
import requests
from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel

from core.config import EDGE_TTS, PROJECTS_DIR, ffprobe_duration
from core.db import get_user_keys, log_activity, upsert_project_state
from core.media_accel import detect_video_encoder
from modules.module5_voiceover import apply_pronunciation_lexicon

router = APIRouter(tags=["tools"])

TOOLS_DIR = os.path.join(PROJECTS_DIR, "tools_output")
os.makedirs(TOOLS_DIR, exist_ok=True)

_WHISPER_CACHE = {}

EDGE_VOICES = [
    {"id": "en-US-AndrewNeural", "label": "Andrew (US Male • Tech Narrator, Free)", "provider": "edge-tts"},
    {"id": "en-US-GuyNeural", "label": "Guy (US Male • Broadcast Clear, Free)", "provider": "edge-tts"},
    {"id": "en-US-BrianNeural", "label": "Brian (US Male • Conversational, Free)", "provider": "edge-tts"},
    {"id": "en-US-AriaNeural", "label": "Aria (US Female • Crisp Explainer, Free)", "provider": "edge-tts"},
    {"id": "en-GB-RyanNeural", "label": "Ryan (UK Male • Documentary, Free)", "provider": "edge-tts"},
    {"id": "en-IN-PrabhatNeural", "label": "Prabhat (IN Male • Clear Educator, Free)", "provider": "edge-tts"},
]

GEMINI_VOICES = [
    {"id": "gemini:Kore", "label": "Kore (Gemini AI • Balanced Studio)", "provider": "gemini-tts"},
    {"id": "gemini:Charon", "label": "Charon (Gemini AI • Deep Authoritative)", "provider": "gemini-tts"},
    {"id": "gemini:Puck", "label": "Puck (Gemini AI • Upbeat Explainer)", "provider": "gemini-tts"},
    {"id": "gemini:Aoede", "label": "Aoede (Gemini AI • Warm Female)", "provider": "gemini-tts"},
    {"id": "gemini:Fenrir", "label": "Fenrir (Gemini AI • High Energy)", "provider": "gemini-tts"},
]

CAPTION_STYLES = {
    "Obsidian": {
        "fontname": "Arial Black",
        "fontsize": 50,
        "active_ass": "&H00F1FC66&",  # BGR for #66fcf1 cyan
        "outline": 3,
        "shadow": 1,
        "marginv": 60,
        "emojis": False,
    },
    "Hormozi": {
        "fontname": "Arial Black",
        "fontsize": 56,
        "active_ass": "&H0000D7FF&",  # BGR for gold/yellow
        "outline": 4,
        "shadow": 2,
        "marginv": 75,
        "emojis": True,
    },
    "Podcast": {
        "fontname": "DejaVu Sans",
        "fontsize": 44,
        "active_ass": "&H0066F5F5&",  # warm highlight
        "outline": 2,
        "shadow": 1,
        "marginv": 48,
        "emojis": False,
    },
}

HORMOZI_EMOJIS = {
    "SCALE": "⚡", "FAST": "⚡", "FAILOVER": "🚨", "CRASH": "🚨", "ERROR": "❌",
    "VIRAL": "🔥", "SECRET": "🤫", "MILLION": "💰", "COST": "💰", "REDIS": "⚡",
    "KAFKA": "⚡", "SYSTEM": "🛠️", "DATA": "📊", "ZERO": "🎯",
}

ASPECT_SPECS = {
    "9:16": (1080, 1920, "vertical_9x16"),
    "16:9": (1920, 1080, "horizontal_16x9"),
    "1:1": (1080, 1080, "square_1x1"),
}


class ToolsTTSReq(BaseModel):
    text: str
    voice: str = "en-US-AndrewNeural"
    rate: str = "-4%"
    pitch: str = "-2Hz"
    use_lexicon: bool = True


def _get_whisper(name: str = "base"):
    if name not in _WHISPER_CACHE:
        import whisper  # type: ignore
        _WHISPER_CACHE[name] = whisper.load_model(name)
    return _WHISPER_CACHE[name]


def _save_upload_temp(file: UploadFile) -> str:
    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as tmp:
        while True:
            chunk = file.file.read(1024 * 1024)
            if not chunk:
                break
            tmp.write(chunk)
        return tmp.name


def _generate_ass_subtitles(video_path: str, ass_path: str, style_name: str, language: str, words_per_line: int) -> tuple[int, str]:
    wav_tmp = ass_path + ".wav"
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", video_path, "-vn", "-ar", "16000", "-ac", "1", wav_tmp],
            check=True, capture_output=True,
        )
    except subprocess.CalledProcessError as exc:
        raise HTTPException(400, f"Video has no readable audio track for captions: {exc.stderr.decode(errors='ignore')[:200]}")

    try:
        model = _get_whisper("base")
        lang_opt = None if not language or language.lower() in ("auto", "detect") else language.lower()[:2]
        result = model.transcribe(wav_tmp, word_timestamps=True, fp16=False, language=lang_opt)
    finally:
        Path(wav_tmp).unlink(missing_ok=True)

    words = []
    for seg in result.get("segments", []):
        for w in seg.get("words", []) or []:
            txt = (w.get("word") or "").strip()
            if txt:
                words.append({"word": txt, "start": float(w["start"]), "end": float(w["end"])})

    if not words:
        raise HTTPException(400, "No speech detected in video audio.")

    cfg = CAPTION_STYLES.get(style_name, CAPTION_STYLES["Obsidian"])
    subs = pysubs2.SSAFile()
    subs.info["PlayResX"] = "1920"
    subs.info["PlayResY"] = "1080"
    subs.styles["Default"] = pysubs2.SSAStyle(
        fontname=cfg["fontname"],
        fontsize=cfg["fontsize"],
        primarycolor=pysubs2.Color(255, 255, 255, 0),
        outlinecolor=pysubs2.Color(7, 8, 12, 0),
        backcolor=pysubs2.Color(7, 8, 12, 160),
        bold=True,
        outline=cfg["outline"],
        shadow=cfg["shadow"],
        alignment=2,
        marginv=cfg["marginv"],
        marginl=40,
        marginr=40,
    )

    active_c = f"{{\\c{cfg['active_ass']}}}"
    inactive_c = "{\\c&HFFFFFF&}"
    wpl = max(2, min(8, int(words_per_line or 4)))

    chunks = []
    cur = []
    for w in words:
        cur.append(w)
        if len(cur) >= wpl or (w["end"] - w["start"] > 0.55):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)

    for chunk in chunks:
        for idx, active_w in enumerate(chunk):
            s_ms = max(0, int(active_w["start"] * 1000))
            e_ms = max(s_ms + 80, int(active_w["end"] * 1000))
            parts = []
            for j, w in enumerate(chunk):
                raw_t = w["word"].upper() if style_name == "Hormozi" else w["word"]
                clean = re.sub(r"[^A-Z]", "", w["word"].upper())
                if cfg["emojis"] and clean in HORMOZI_EMOJIS:
                    raw_t = f"{raw_t} {HORMOZI_EMOJIS[clean]}"
                parts.append(f"{active_c if j == idx else inactive_c}{raw_t}{{\\r}}")
            subs.append(pysubs2.SSAEvent(
                start=pysubs2.make_time(ms=s_ms),
                end=pysubs2.make_time(ms=e_ms),
                text=" ".join(parts),
                style="Default",
            ))

    subs.save(ass_path)
    preview_txt = (result.get("text") or "").strip()[:300]
    return len(words), preview_txt


@router.get("/api/tools/voices")
def list_tool_voices(x_user_token: Optional[str] = Header(default="default")):
    keys = get_user_keys(x_user_token)
    return {
        "edge_voices": EDGE_VOICES,
        "gemini_voices": GEMINI_VOICES,
        "has_gemini_key": bool(keys.get("google_ai_studio_key")),
        "caption_styles": list(CAPTION_STYLES.keys()),
    }


@router.post("/api/tools/caption")
def tools_auto_caption(
    file: UploadFile = File(...),
    style: str = Form("Obsidian"),
    language: str = Form("English"),
    words_per_line: int = Form(4),
    x_user_token: Optional[str] = Header(default="default"),
):
    """Transcribe uploaded MP4 with Whisper and burn word-highlighted ASS captions."""
    tmp_in = _save_upload_temp(file)
    base_id = uuid.uuid4().hex[:10]
    ass_path = os.path.join(TOOLS_DIR, f"{base_id}.ass")
    out_name = f"captioned_{base_id}.mp4"
    out_path = os.path.join(TOOLS_DIR, out_name)
    try:
        word_count, preview = _generate_ass_subtitles(tmp_in, ass_path, style, language, words_per_line)
        subs_escaped = os.path.abspath(ass_path).replace("\\", "/").replace(":", "\\:")
        enc = detect_video_encoder()
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", tmp_in,
                "-vf", f"subtitles='{subs_escaped}'",
                "-c:v", enc["encoder"], *enc["flags"],
                "-c:a", "copy", "-movflags", "+faststart",
                out_path,
            ],
            check=True, capture_output=True,
        )
        dur = round(ffprobe_duration(out_path), 1)
        video_url = f"/projects/tools_output/{out_name}"
        log_activity(
            x_user_token, "module_tools", "auto_caption",
            topic_or_context=file.filename or out_name,
            slug="tools_output",
            payload={"style": style, "words": word_count, "video_url": video_url},
        )
        upsert_project_state(
            x_user_token, slug=f"tool_{base_id}", title=f"Captioned: {file.filename or out_name}",
            status="working_on", last_module="module_tools", last_action="auto_caption",
            video_url=video_url, meta={"style": style, "words": word_count},
        )
        return {
            "message": f"Burned {word_count} word-synced captions ({style})",
            "video_url": video_url,
            "word_count": word_count,
            "duration": dur,
            "style": style,
            "transcript_preview": preview,
        }
    except HTTPException:
        raise
    except subprocess.CalledProcessError as exc:
        raise HTTPException(500, f"FFmpeg subtitle burn failed: {exc.stderr.decode(errors='ignore')[:260]}")
    finally:
        Path(tmp_in).unlink(missing_ok=True)
        Path(ass_path).unlink(missing_ok=True)


@router.post("/api/tools/convert")
def tools_ratio_convert(
    file: UploadFile = File(...),
    target_ar: str = Form("9:16"),
    fit_mode: str = Form("blur_bg"),
    x_user_token: Optional[str] = Header(default="default"),
):
    """Convert MP4 cleanly to 9:16 (Reels/Shorts), 16:9 (YouTube), or 1:1 (Square)."""
    tmp_in = _save_upload_temp(file)
    w, h, ar_tag = ASPECT_SPECS.get(target_ar, ASPECT_SPECS["9:16"])
    base_id = uuid.uuid4().hex[:10]
    out_name = f"{ar_tag}_{base_id}.mp4"
    out_path = os.path.join(TOOLS_DIR, out_name)

    if fit_mode == "crop_fill":
        vf = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},format=yuv420p"
    elif fit_mode == "pad_obsidian":
        vf = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=#07080c,format=yuv420p"
    else:
        fit_mode = "blur_bg"
        vf = (
            f"split=2[bg][fg];"
            f"[bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},gblur=sigma=22[b];"
            f"[fg]scale={w}:{h}:force_original_aspect_ratio=decrease[f];"
            f"[b][f]overlay=(W-w)/2:(H-h)/2,format=yuv420p"
        )

    try:
        enc = detect_video_encoder()
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", tmp_in,
                "-vf", vf,
                "-c:v", enc["encoder"], *enc["flags"],
                "-c:a", "copy", "-movflags", "+faststart",
                out_path,
            ],
            check=True, capture_output=True,
        )
        dur = round(ffprobe_duration(out_path), 1)
        video_url = f"/projects/tools_output/{out_name}"
        log_activity(
            x_user_token, "module_tools", "ratio_convert",
            topic_or_context=f"{target_ar} ({fit_mode})",
            slug="tools_output",
            payload={"target_ar": target_ar, "fit_mode": fit_mode, "video_url": video_url},
        )
        upsert_project_state(
            x_user_token, slug=f"tool_{base_id}", title=f"{target_ar} Convert: {file.filename or out_name}",
            status="working_on", last_module="module_tools", last_action="ratio_convert",
            video_url=video_url, meta={"target_ar": target_ar, "fit_mode": fit_mode},
        )
        return {
            "message": f"Converted cleanly to {target_ar} ({w}x{h}, {fit_mode})",
            "video_url": video_url,
            "target_ar": target_ar,
            "fit_mode": fit_mode,
            "duration": dur,
        }
    except subprocess.CalledProcessError as exc:
        raise HTTPException(500, f"FFmpeg ratio conversion failed: {exc.stderr.decode(errors='ignore')[:260]}")
    finally:
        Path(tmp_in).unlink(missing_ok=True)


@router.post("/api/tools/tts")
def tools_ai_voice(req: ToolsTTSReq, x_user_token: Optional[str] = Header(default="default")):
    """Generate studio voiceover audio using free Edge-TTS or user's Gemini TTS key."""
    text = (req.text or "").strip()
    if not text:
        raise HTTPException(400, "Script text is required for AI Voice generation.")

    spoken = apply_pronunciation_lexicon(text) if req.use_lexicon else text
    base_id = uuid.uuid4().hex[:10]
    voice = (req.voice or "en-US-AndrewNeural").strip()

    if voice.startswith("gemini:"):
        g_voice = voice.split(":", 1)[1].strip() or "Kore"
        keys = get_user_keys(x_user_token)
        g_key = keys.get("google_ai_studio_key", "")
        if not g_key:
            raise HTTPException(400, "Google AI Studio API Key is required for Gemini voices. Add it in API Keys or pick a Free Edge-TTS voice.")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent?key={g_key}"
        payload = {
            "contents": [{"parts": [{"text": spoken}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": g_voice}}},
            },
        }
        try:
            resp = requests.post(url, json=payload, timeout=120)
            resp.raise_for_status()
            data = resp.json()
            b64 = data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
            raw_pcm = base64.b64decode(b64)
        except Exception as exc:
            raise HTTPException(502, f"Gemini TTS error: {exc}")

        out_name = f"voice_{base_id}_{g_voice.lower()}.wav"
        out_path = os.path.join(TOOLS_DIR, out_name)
        with wave.open(out_path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(raw_pcm)
        provider = "gemini-tts"
    else:
        out_name = f"voice_{base_id}.mp3"
        out_path = os.path.join(TOOLS_DIR, out_name)
        try:
            subprocess.run(
                [
                    EDGE_TTS,
                    "--voice", voice,
                    f"--rate={req.rate}",
                    f"--pitch={req.pitch}",
                    "--text", spoken,
                    "--write-media", out_path,
                ],
                check=True, capture_output=True, text=True,
            )
        except subprocess.CalledProcessError as exc:
            raise HTTPException(500, f"Edge-TTS failed: {(exc.stderr or '')[:220]}")
        provider = "edge-tts"

    dur = round(ffprobe_duration(out_path), 1)
    audio_url = f"/projects/tools_output/{out_name}"
    log_activity(
        x_user_token, "module_tools", "ai_voice",
        topic_or_context=f"{voice} ({dur}s)",
        slug="tools_output",
        payload={"voice": voice, "provider": provider, "duration": dur, "audio_url": audio_url},
    )
    return {
        "message": f"Generated {dur}s voiceover via {voice}",
        "audio_url": audio_url,
        "voice": voice,
        "provider": provider,
        "duration": dur,
        "spoken_text": spoken,
    }
