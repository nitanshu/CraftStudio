"""Module 2: Content Gap & Demand Agent."""
import json

from typing import Optional

from fastapi import APIRouter, Header
from pydantic import BaseModel

from core.config import load_history, slugify
from core.db import log_activity, upsert_project_state
from core.llm import call_llm
from core.schemas import CreatorAngle, GapReq

router = APIRouter(tags=["module2"])


class GapSelectReq(BaseModel):
    context: str = ""
    title: str
    angle: str = ""
    creator_angle: Optional[CreatorAngle] = None


@router.post("/api/module2/select")
def module2_select_gap(req: GapSelectReq, x_user_token: Optional[str] = Header(default="default")):
    """Record a user-clicked content gap into PostgreSQL activities and project_states."""
    ca_dict = req.creator_angle.model_dump() if req.creator_angle else None
    payload = {"context": req.context, "title": req.title, "angle": req.angle}
    if ca_dict:
        payload["creator_angle"] = ca_dict
    slug = slugify(req.title)
    aid = log_activity(x_user_token, "module2_gaps", "select_gap", topic_or_context=req.title, slug=slug, payload=payload)
    upsert_project_state(
        x_user_token,
        slug=slug,
        title=req.title,
        status="next_to_work_on",
        last_module="module2_gaps",
        last_action="gap_selected",
        meta={"angle": req.angle, "context": req.context},
        creator_angle=ca_dict,
    )
    return {"ok": True, "activity_id": aid, "slug": slug, **payload}


@router.post("/api/module2/gaps")
def module2_gaps(req: GapReq, x_user_token: Optional[str] = Header(default="default")):
    covered = [h.get("topic", "") for h in load_history()]
    prompt = f"""Analyze trending topics and existing YouTube videos for context "{req.context}".
Trending topics: {json.dumps(req.trends[:8])}
Existing videos: {json.dumps(req.videos[:8])}
Already covered by our channel (DO NOT repeat): {json.dumps(covered)}

Find 6 distinct, high-demand MISSING content gaps (angles viewers want that existing videos miss, gloss over, or make unnecessarily long).
Return strict JSON:
{{"gaps": [{{"title": "...", "demand_score": 90, "angle": "...", "recommended_length": "90s or 3m"}}]}}"""
    raw = call_llm(prompt, json_mode=True)
    result = None
    if raw:
        try:
            result = json.loads(raw)
        except Exception:
            result = None
    if not result or not isinstance(result.get("gaps"), list) or len(result["gaps"]) == 0:
        result = {
            "gaps": [
                {"title": f"{req.context}: Real-World Bottlenecks & Failure Modes", "demand_score": 92,
                 "angle": "Visual architecture walkthrough skipping fluff", "recommended_length": "90s – 2m"},
                {"title": f"How {req.context} Works Under the Hood", "demand_score": 89,
                 "angle": "Step-by-step animated breakdown for interviews & production", "recommended_length": "2m – 3m"},
                {"title": f"{req.context} Trade-Offs Nobody Warns You About", "demand_score": 86,
                 "angle": "When to adopt vs avoid in real production systems", "recommended_length": "90s"},
                {"title": f"Debugging a Live {req.context} Outage (Step by Step)", "demand_score": 84,
                 "angle": "Concrete incident timeline, root cause & recovery", "recommended_length": "2m"},
                {"title": f"{req.context} at 10x Scale: What Breaks First?", "demand_score": 82,
                 "angle": "Capacity math, hot spots, and pragmatic fixes", "recommended_length": "90s – 2m"},
                {"title": f"Stop Misconfiguring {req.context}: 5 Silent Traps", "demand_score": 80,
                 "angle": "Default config pitfalls and production-safe settings", "recommended_length": "90s"},
            ]
        }
    log_activity(x_user_token, "module2_gaps", "analyze_gaps", topic_or_context=req.context, payload=result)
    return result
