"""Module 1: Trend & Video Radar (Free yt-dlp + Google News RSS)."""
import json
import subprocess
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from typing import Optional

from fastapi import APIRouter, Header, HTTPException

from core.cancel_registry import TaskCancelledError, run_cancellable, task_scope
from core.config import YT_DLP_CMD
from core.db import log_activity
from core.schemas import TrendReq

router = APIRouter(tags=["module1"])


@router.post("/api/module1/trends")
def module1_trends(req: TrendReq, x_user_token: Optional[str] = Header(default="default"), x_task_id: Optional[str] = Header(default="")):
    ctx = req.context.strip()
    if not ctx:
        raise HTTPException(400, "Context is required")

    with task_scope(x_user_token, x_task_id, "trends"):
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
            cmd = [*YT_DLP_CMD, "--flat-playlist", "--dump-single-json", "--no-warnings", f"ytsearch8:{ctx}"]
            proc = run_cancellable(cmd, timeout=20)
            data = json.loads(proc.stdout or "{}")
            for e in data.get("entries", [])[:8]:
                raw_url = e.get("webpage_url") or e.get("url") or ""
                vid_id = e.get("id") or ""
                if raw_url and not raw_url.startswith("http"):
                    raw_url = f"https://www.youtube.com/watch?v={raw_url}"
                elif not raw_url and vid_id:
                    raw_url = f"https://www.youtube.com/watch?v={vid_id}"
                videos.append({
                    "title": e.get("title", "Untitled"),
                    "channel": e.get("uploader") or e.get("channel") or "Unknown",
                    "views": e.get("view_count") or 0,
                    "duration": e.get("duration") or 0,
                    "url": raw_url,
                })
        except TaskCancelledError:
            raise HTTPException(499, "Stopped by user.")
        except Exception:
            pass

        if not trends and videos:
            trends = [{"topic": v["title"], "source": "YouTube Search", "url": v["url"]} for v in videos[:5]]

        res = {"context": ctx, "trends": trends, "videos": videos}
        log_activity(x_user_token, "module1_trends", "search_trends", topic_or_context=ctx, payload=res)
        return res
