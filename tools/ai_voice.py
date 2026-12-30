"""AI Voice Tester tool: Edge-TTS & Gemini TTS synthesis saved into /projects/ai_voice/."""
import base64
import os
import subprocess
import uuid
import wave
from typing import Optional

import requests
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from core.config import EDGE_TTS_CMD, PROJECTS_DIR, ffprobe_duration
from core.db import get_user_keys, log_activity
from tools.auto_captioner import CAPTION_STYLES
from voiceover.tts_sync import apply_pronunciation_lexicon

router = APIRouter(tags=["tools"])

AI_VOICE_DIR = os.path.join(PROJECTS_DIR, "ai_voice")
os.makedirs(AI_VOICE_DIR, exist_ok=True)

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


class ToolsTTSReq(BaseModel):
    text: str
    voice: str = "en-US-AndrewNeural"
    rate: str = "-4%"
    pitch: str = "-2Hz"
    use_lexicon: bool = True


@router.get("/api/tools/voices")
def list_tool_voices(x_user_token: Optional[str] = Header(default="default")):
    keys = get_user_keys(x_user_token)
    return {
        "edge_voices": EDGE_VOICES,
        "gemini_voices": GEMINI_VOICES,
        "has_gemini_key": bool(keys.get("google_ai_studio_key")),
        "caption_styles": list(CAPTION_STYLES.keys()),
    }


@router.post("/api/tools/tts")
def tools_ai_voice(req: ToolsTTSReq, x_user_token: Optional[str] = Header(default="default")):
    """Generate studio voiceover audio using free Edge-TTS or user's Gemini TTS key."""
    os.makedirs(AI_VOICE_DIR, exist_ok=True)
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
        out_path = os.path.join(AI_VOICE_DIR, out_name)
        with wave.open(out_path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(raw_pcm)
        provider = "gemini-tts"
    else:
        out_name = f"voice_{base_id}.mp3"
        out_path = os.path.join(AI_VOICE_DIR, out_name)
        try:
            subprocess.run(
                [
                    *EDGE_TTS_CMD,
                    "--voice", voice,
                    f"--rate={req.rate}",
                    f"--pitch={req.pitch}",
                    "--text", spoken,
                    "--write-media", out_path,
                ],
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as exc:
            raise HTTPException(500, f"Edge-TTS failed: {(exc.stderr or '')[:220]}")
        provider = "edge-tts"

    dur = round(ffprobe_duration(out_path), 1)
    audio_url = f"/projects/ai_voice/{out_name}"
    log_activity(
        x_user_token,
        "tools.ai_voice",
        "ai_voice",
        topic_or_context=f"{voice} ({dur}s)",
        slug="ai_voice",
        payload={
            "filename": out_name,
            "voice": voice,
            "rate": req.rate,
            "pitch": req.pitch,
            "provider": provider,
            "duration": dur,
            "text_preview": text[:400],
            "spoken_text": spoken[:400],
            "audio_url": audio_url,
        },
    )
    return {
        "message": f"Generated {dur}s voiceover via {voice}",
        "audio_url": audio_url,
        "output_dir": AI_VOICE_DIR,
        "voice": voice,
        "provider": provider,
        "duration": dur,
        "spoken_text": spoken,
    }
