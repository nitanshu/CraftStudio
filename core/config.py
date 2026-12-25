"""Shared paths, settings, history, and media helpers."""
import json
import os
import re
import subprocess

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(BASE_DIR)
PROJECTS_DIR = os.path.join(BASE_DIR, "projects")
SIMPLE_VIDEOS_DIR = os.path.join(BASE_DIR, "simple_videos")
DATA_DIR = os.path.join(BASE_DIR, "data")
HISTORY_FILE = os.path.join(DATA_DIR, "history.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
AI_STUDIO_CONFIG = os.path.join(ROOT_DIR, "AI-Content-Studio", "config.json")
STATIC_DIR = os.path.join(BASE_DIR, "static")

VENV_BIN = os.path.join(ROOT_DIR, "AI-Content-Studio", ".venv", "bin")
EDGE_TTS = os.path.join(VENV_BIN, "edge-tts") if os.path.exists(os.path.join(VENV_BIN, "edge-tts")) else "edge-tts"
YT_DLP = os.path.join(VENV_BIN, "yt-dlp") if os.path.exists(os.path.join(VENV_BIN, "yt-dlp")) else "yt-dlp"
_LOGO_CANDIDATES = (
    os.path.join(ROOT_DIR, "Logo and Handler", "DistributedCraft_circle_watermark.png"),
    os.path.expanduser("~/Desktop/Logo and Handler/DistributedCraft_circle_watermark.png"),
    os.path.join(STATIC_DIR, "distributed_craft_logo.png"),
)
LOGO_CIRC = next((p for p in _LOGO_CANDIDATES if os.path.exists(p)), _LOGO_CANDIDATES[-1])
STANDARD_REF = os.path.join(ROOT_DIR, "Redis Cluster", "redis_cluster_final.mp4")

os.makedirs(PROJECTS_DIR, exist_ok=True)
os.makedirs(SIMPLE_VIDEOS_DIR, exist_ok=True)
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
