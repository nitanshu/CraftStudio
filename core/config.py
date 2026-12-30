"""Shared paths, settings, history, and media helpers."""
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from typing import Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(BASE_DIR)
_AI_STUDIO_CANDIDATES = (
    os.path.join(ROOT_DIR, "AI-Content-Studio"),
    os.path.join(os.path.dirname(ROOT_DIR), "AI-Content-Studio"),
)
AI_STUDIO_DIR = next((p for p in _AI_STUDIO_CANDIDATES if os.path.isdir(p)), _AI_STUDIO_CANDIDATES[0])
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
PROJECTS_DIR = os.path.join(OUTPUT_DIR, "projects")
SIMPLE_VIDEOS_DIR = os.path.join(OUTPUT_DIR, "instant_video")
AUTOMATED_DIR = os.path.join(OUTPUT_DIR, "automated")
DATA_DIR = os.path.join(BASE_DIR, "data")
HISTORY_FILE = os.path.join(DATA_DIR, "history.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
AI_STUDIO_CONFIG = os.path.join(AI_STUDIO_DIR, "config.json")
STATIC_DIR = os.path.join(BASE_DIR, "static")

_VENV_CANDIDATES = (
    os.path.join(BASE_DIR, ".venv", "bin"),
    os.path.join(AI_STUDIO_DIR, ".venv", "bin"),
    os.path.dirname(sys.executable),
)
VENV_BIN = next((p for p in _VENV_CANDIDATES if os.path.isdir(p)), _VENV_CANDIDATES[-1])
EDGE_TTS = os.path.join(VENV_BIN, "edge-tts") if os.path.exists(os.path.join(VENV_BIN, "edge-tts")) else "edge-tts"
YT_DLP = os.path.join(VENV_BIN, "yt-dlp") if os.path.exists(os.path.join(VENV_BIN, "yt-dlp")) else "yt-dlp"
EDGE_TTS_CMD: list[str] = [sys.executable, "-m", "edge_tts"] if importlib.util.find_spec("edge_tts") else [EDGE_TTS]
YT_DLP_CMD: list[str] = [sys.executable, "-m", "yt_dlp"] if importlib.util.find_spec("yt_dlp") else [YT_DLP]
_LOGO_CANDIDATES = (
    os.path.join(ROOT_DIR, "Logo and Handler", "DistributedCraft_circle_watermark.png"),
    os.path.expanduser("~/Desktop/Logo and Handler/DistributedCraft_circle_watermark.png"),
    os.path.join(STATIC_DIR, "distributed_craft_logo.png"),
)
LOGO_CIRC = next((p for p in _LOGO_CANDIDATES if os.path.exists(p)), _LOGO_CANDIDATES[-1])
STANDARD_REF = os.path.join(ROOT_DIR, "Redis Cluster", "redis_cluster_final.mp4")

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(PROJECTS_DIR, exist_ok=True)
os.makedirs(SIMPLE_VIDEOS_DIR, exist_ok=True)
os.makedirs(AUTOMATED_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "project"


def load_history() -> list:
    if not os.path.exists(HISTORY_FILE):
        return []
    try:
        with open(HISTORY_FILE) as f:
            return json.load(f)
    except Exception:
        return []


def save_history(items: list) -> None:
    with open(HISTORY_FILE, "w") as f:
        json.dump(items, f, indent=2)


def load_settings() -> dict:
    data = {"gemini_api_key": "", "fal_api_key": "", "vertex_project_id": ""}
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE) as f:
                data.update(json.load(f))
        except Exception:
            pass
    if not data["gemini_api_key"] and os.path.exists(AI_STUDIO_CONFIG):
        try:
            with open(AI_STUDIO_CONFIG) as f:
                cfg = json.load(f)
                data["gemini_api_key"] = cfg.get("GOOGLE_API_KEY", "") or cfg.get("GEMINI_API_KEY", "")
        except Exception:
            pass
    return data


def save_settings_data(data: dict) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(SETTINGS_FILE, "w") as f:
        json.dump(data, f, indent=2)


def mask_key(val: str) -> str:
    if not val:
        return ""
    if len(val) <= 8:
        return "*" * len(val)
    return val[:4] + "..." + val[-4:]


def ffprobe_duration(path: str) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        text=True,
    ).strip()
    return float(out)


def synthesize_edge_tts(
    text: str,
    out_mp3: str,
    voice: str = "en-US-AndrewNeural",
    rate: str = "+0%",
    retries: int = 3,
    reuse_valid: bool = False,
    runner=None,
) -> float:
    """Synthesize MP3 audio via Edge-TTS atomically with retry + non-empty ffprobe validation."""
    out_abs = os.path.abspath(out_mp3)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    if reuse_valid and os.path.exists(out_abs) and os.path.getsize(out_abs) > 128:
        try:
            existing_dur = float(ffprobe_duration(out_abs) or 0.0)
            if existing_dur > 0.05:
                return existing_dur
        except Exception:
            pass

    spoken = str(text or "").strip() or "Next section."
    tmp_mp3 = f"{out_abs}.tmp.mp3"
    last_err: Optional[Exception] = None
    for attempt in range(max(1, int(retries))):
        if os.path.exists(tmp_mp3):
            try:
                os.remove(tmp_mp3)
            except OSError:
                pass
        cmd = [*EDGE_TTS_CMD, "--voice", voice, f"--rate={rate}", "--text", spoken, "--write-media", tmp_mp3]
        try:
            if runner is not None:
                res = runner(cmd, timeout=60)
                if getattr(res, "returncode", 0) != 0:
                    raise subprocess.CalledProcessError(res.returncode, cmd, output=getattr(res, "stdout", ""), stderr=getattr(res, "stderr", ""))
            else:
                subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=60)
            if os.path.exists(tmp_mp3) and os.path.getsize(tmp_mp3) > 128:
                dur = float(ffprobe_duration(tmp_mp3) or 0.0)
                if dur > 0.05:
                    os.replace(tmp_mp3, out_abs)
                    return dur
            last_err = RuntimeError(f"Edge-TTS produced empty audio for {os.path.basename(out_abs)}")
        except Exception as exc:
            # Propagate cooperative cancellation immediately without retrying
            if exc.__class__.__name__ == "TaskCancelledError":
                if os.path.exists(tmp_mp3):
                    try:
                        os.remove(tmp_mp3)
                    except OSError:
                        pass
                raise
            last_err = exc
        if os.path.exists(tmp_mp3):
            try:
                os.remove(tmp_mp3)
            except OSError:
                pass
        if attempt + 1 < retries:
            time.sleep(0.6 * (attempt + 1))

    raise RuntimeError(f"Edge-TTS synthesis failed for {os.path.basename(out_abs)} after {retries} attempts: {last_err}")
