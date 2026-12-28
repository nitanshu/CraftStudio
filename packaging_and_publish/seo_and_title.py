"""Module 9: Open Video Review -> YouTube Title, Description & SEO Suggester."""
import json
import os
import subprocess
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from core.config import PROJECTS_DIR, ffprobe_duration
from core.db import log_activity
from core.llm import call_llm
from critic_and_fixer.video_critic import _find_project_video

router = APIRouter(tags=["packaging_ai"])


class VideoSuggestReq(BaseModel):
    slug: str
    hint_topic: str = ""


def _extract_transcript(pdir: str, vid: str) -> str:
    plan_path = os.path.join(pdir, "plan.json")
    if os.path.exists(plan_path):
        with open(plan_path) as f:
            plan = json.load(f)
        txt = " ".join(s.get("narration", "") for s in plan.get("scenes", [])).strip()
        if txt:
            return txt
    try:
        import whisper  # type: ignore
        wav_tmp = os.path.join(pdir, "_seo_audio.wav")
        subprocess.run(["ffmpeg", "-y", "-i", vid, "-ar", "16000", "-ac", "1", wav_tmp], check=True, capture_output=True)
        model = whisper.load_model("tiny")
        return (model.transcribe(wav_tmp, fp16=False).get("text") or "").strip()
    except Exception:
        return ""


@router.post("/api/module9/suggest_metadata")
def suggest_video_metadata(req: VideoSuggestReq, x_user_token: Optional[str] = Header(default="default")):
    """Review uploaded or rendered video and suggest YouTube Titles, Description, Tags & Reel Caption."""
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    vid = _find_project_video(pdir, req.slug)
    if not vid:
        raise HTTPException(404, "No video found. Upload a video first.")

    dur = round(ffprobe_duration(vid), 1)
    transcript = _extract_transcript(pdir, vid)
    topic_guess = req.hint_topic.strip() or req.slug.replace("qa_", "").replace("_", " ").title()

    prompt = f"""You are a YouTube packaging strategist for DistributedCraft (System Design & Distributed Systems channel).
Review this video transcript (duration {dur}s, topic hint: "{topic_guess}"):
{transcript[:3500]}

Return strict JSON:
{{
  "detected_topic": "Clean topic name",
  "titles": [
    {{"style": "High-CTR Hook", "title": "..."}},
    {{"style": "Search & SEO", "title": "..."}},
    {{"style": "Engineering Deep-Dive", "title": "..."}}
  ],
  "youtube_description": "Full ready-to-paste YouTube description with hook, key takeaways bullets, and hashtags",
  "youtube_tags": "comma, separated, seo, tags",
  "instagram_caption": "Short Instagram Reels caption with @distributedcraft"
}}"""
    data = None
    raw = call_llm(prompt, json_mode=True, token=x_user_token)
    if raw:
        try:
            data = json.loads(raw)
        except Exception:
            data = None

    if not data or not data.get("titles"):
        clean = topic_guess.replace("Qa ", "").strip()
        data = {
            "detected_topic": clean,
            "titles": [
                {"style": "High-CTR Hook", "title": f"How {clean} Actually Scales (Architecture Breakdown)"},
                {"style": "Search & SEO", "title": f"{clean} Explained in {max(1, int(round(dur)))} Seconds — Visual System Design"},
                {"style": "Engineering Deep-Dive", "title": f"{clean}: Routing, Sharding & Failover Without the Fluff"},
            ],
            "youtube_description": (
                f"In this visual breakdown ({dur}s), we walk through {clean} step by step:\n\n"
                f"• Core architecture & bottleneck elimination\n"
                f"• Routing, partitioning & reliability trade-offs\n"
                f"• Failover & production best practices\n\n"
                f"#SystemDesign #DistributedSystems #DistributedCraft"
            ),
            "youtube_tags": f"{clean.lower()}, system design, distributed systems, software architecture, backend engineering",
            "instagram_caption": f"{clean} explained visually ⚡\n\nFollow @distributedcraft for more System Design breakdowns!",
        }

    res = {"slug": req.slug, "duration": dur, "transcript_preview": transcript[:260], **data}
    log_activity(x_user_token, "module9_seo", "suggest_metadata", topic_or_context=data.get("detected_topic", req.slug), slug=req.slug, payload=res)
    return res
