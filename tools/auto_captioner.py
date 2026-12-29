"""Auto-Captioner tool: Whisper word-level timing + styled ASS subtitle burn into /projects/auto_captioner/."""
import os
import re
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Optional

import pysubs2
from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile

from core.config import PROJECTS_DIR, ffprobe_duration
from core.db import log_activity, upsert_project_state
from core.media_accel import detect_video_encoder

router = APIRouter(tags=["tools"])

AUTO_CAPTIONER_DIR = os.path.join(PROJECTS_DIR, "auto_captioner")
os.makedirs(AUTO_CAPTIONER_DIR, exist_ok=True)

_WHISPER_CACHE = {}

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
        "active_ass": "&H0066F5F5&",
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


def _get_whisper(name: str = "base"):
    if name not in _WHISPER_CACHE:
        import whisper  # type: ignore

        _WHISPER_CACHE[name] = whisper.load_model(name)
    return _WHISPER_CACHE[name]


def save_upload_temp(file: UploadFile) -> str:
    """Stream an uploaded MP4 to a temporary local file for FFmpeg processing."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as tmp:
        while True:
            chunk = file.file.read(1024 * 1024)
            if not chunk:
                break
            tmp.write(chunk)
        return tmp.name


def generate_ass_subtitles(video_path: str, ass_path: str, style_name: str, language: str, words_per_line: int) -> tuple[int, str]:
    """Transcribe video audio with Whisper word timestamps and write styled ASS subtitles."""
    wav_tmp = ass_path + ".wav"
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", video_path, "-vn", "-ar", "16000", "-ac", "1", wav_tmp],
            check=True,
            capture_output=True,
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


@router.post("/api/tools/caption")
def tools_auto_caption(
    file: UploadFile = File(...),
    style: str = Form("Obsidian"),
    language: str = Form("English"),
    words_per_line: int = Form(4),
    x_user_token: Optional[str] = Header(default="default"),
):
    """Transcribe uploaded MP4 with Whisper and burn word-highlighted ASS captions."""
    os.makedirs(AUTO_CAPTIONER_DIR, exist_ok=True)
    tmp_in = save_upload_temp(file)
    base_id = uuid.uuid4().hex[:10]
    ass_path = os.path.join(AUTO_CAPTIONER_DIR, f"{base_id}.ass")
    out_name = f"captioned_{base_id}.mp4"
    out_path = os.path.join(AUTO_CAPTIONER_DIR, out_name)
    try:
        word_count, preview = generate_ass_subtitles(tmp_in, ass_path, style, language, words_per_line)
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
            check=True,
            capture_output=True,
        )
        dur = round(ffprobe_duration(out_path), 1)
        video_url = f"/projects/auto_captioner/{out_name}"
        log_activity(
            x_user_token,
            "tools.auto_captioner",
            "auto_caption",
            topic_or_context=file.filename or out_name,
            slug="auto_captioner",
            payload={
                "filename": out_name,
                "source_name": file.filename or out_name,
                "style": style,
                "language": language,
                "words": word_count,
                "word_count": word_count,
                "duration": dur,
                "transcript_preview": preview,
                "video_url": video_url,
            },
        )
        upsert_project_state(
            x_user_token,
            slug=f"caption_{base_id}",
            title=f"Captioned: {file.filename or out_name}",
            status="working_on",
            last_module="tools.auto_captioner",
            last_action="auto_caption",
            video_url=video_url,
            meta={"style": style, "words": word_count},
        )
        return {
            "message": f"Burned {word_count} word-synced captions ({style})",
            "video_url": video_url,
            "output_dir": AUTO_CAPTIONER_DIR,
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
