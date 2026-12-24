"""Module 1: Trend & Video Radar (Free yt-dlp + Google News RSS)."""
import json
import subprocess
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from typing import Optional

from fastapi import APIRouter, Header, HTTPException

from core.config import YT_DLP
from core.db import log_activity
from core.schemas import TrendReq

router = APIRouter(tags=["module1"])


@router.post("/api/module1/trends")
def module1_trends(req: TrendReq, x_user_token: Optional[str] = Header(default="default")):
    ctx = req.context.strip()
    if not ctx:
        raise HTTPException(400, "Context is required")

    trends = []
    try:
        q = urllib.parse.quote(ctx)
        rss_url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
        xml_bytes = urllib.request.urlopen(
            urllib.request.Request(rss_url, headers={"User-Agent": "Mozilla/5.0"}), timeout=10
        ).read()
        root = ET.fromstring(xml_bytes)
        for item in root.findall("./channel/item")[:8]:
            title = (item.findtext("title") or "").split(" - ")[0].strip()
            link = item.findtext("link") or ""
            if title:
                trends.append({"topic": title, "source": "Google News RSS", "url": link})
    except Exception:
        pass

    videos = []
    try:
        cmd = [YT_DLP, "--flat-playlist", "--dump-single-json", "--no-warnings", f"ytsearch8:{ctx}"]
        out = subprocess.check_output(cmd, text=True, timeout=20)
        data = json.loads(out)
        for e in data.get("entries", [])[:8]:
            videos.append({
                "title": e.get("title", "Untitled"),
                "channel": e.get("uploader") or e.get("channel") or "Unknown",
                "views": e.get("view_count") or 0,
                "duration": e.get("duration") or 0,
                "url": e.get("url") or f"https://www.youtube.com/watch?v={e.get('id', '')}",
            })
    except Exception:
        pass

    if not trends and videos:
        trends = [{"topic": v["title"], "source": "YouTube Search", "url": v["url"]} for v in videos[:5]]

    res = {"context": ctx, "trends": trends, "videos": videos}
    log_activity(x_user_token, "module1_trends", "search_trends", topic_or_context=ctx, payload=res)
    return res
