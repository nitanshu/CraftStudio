"""Shared mock inputs, synthetic media builders, and FastAPI TestClient for CraftStudio tests."""
import os
import subprocess
import sys
import uuid

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from fastapi.testclient import TestClient
from app import app

client = TestClient(app)


def unique_slug(prefix: str = "test_proj") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:6]}"


def make_test_mp4(path: str, width: int = 1280, height: int = 720, duration_s: int = 2, with_audio: bool = True) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=#07080c:s={width}x{height}:r=24:d={duration_s}"]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={duration_s}", "-c:a", "aac"]
    cmd += ["-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", path]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return path


def make_test_mp3(path: str, duration_s: int = 2) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration_s}", "-c:a", "libmp3lame", path],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return path


MOCK_RSS_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <item><title>Redis Cluster Hash Slots Explained - Engineering Blog</title><link>https://example.com/redis</link></item>
  <item><title>Kafka Partition Rebalancing Deep Dive - TechDaily</title><link>https://example.com/kafka</link></item>
</channel></rss>"""

MOCK_YTDLP_JSON = {
    "entries": [
        {"id": "vid123", "title": "Distributed Caching in 5 Minutes", "channel": "SysDesignLab", "view_count": 125000, "duration": 310},
        {"id": "vid456", "title": "Consistent Hashing Visually", "uploader": "CraftDev", "view_count": 89000, "duration": 245},
    ]
}

MOCK_GAPS_RESPONSE = {
    "gaps": [
        {"title": "Consistent Hashing Ring Bottlenecks", "demand_score": 94, "angle": "Visual virtual nodes walkthrough", "recommended_length": "90s"},
        {"title": "Kafka Consumer Group Rebalance Storms", "demand_score": 89, "angle": "Step-by-step partition assignment", "recommended_length": "2m"},
    ]
}

