"""Retention Model: 5-Persona Pre-Publish Audience Retention Simulator & Auto-Fixer."""
import json
import os
import re
from typing import Optional

from fastapi import APIRouter, Header

from core.config import PROJECTS_DIR
from core.db import log_activity
from core.llm import call_llm
from core.schemas import RetentionAutoFixReq, RetentionSimulateReq

router = APIRouter(tags=["retention"])

WEAK_OPENERS = (
    "hey guys", "welcome back", "in this video", "today we are going to",
    "today i want to talk", "hello everyone", "what's up guys", "before we start",
    "don't forget to subscribe",
)


def _resolve_script(req_script: str, slug: str) -> str:
    if req_script.strip():
        return req_script.strip()
    if slug:
        plan_path = os.path.join(PROJECTS_DIR, slug, "plan.json")
        if os.path.exists(plan_path):
            with open(plan_path) as f:
                plan = json.load(f)
            return "\n\n".join(s.get("narration", "") for s in plan.get("scenes", []))
    return ""


def simulate_retention_logic(topic: str, script_text: str, platform: str = "YouTube Shorts", token: Optional[str] = None) -> dict:
    """Evaluate script with 5 viewer personas (LLM -> deterministic fallback)."""
    prompt = f"""Evaluate this {platform} script on "{topic}" using 5 viewer personas:
1. Busy Scroller (first 3s hook)
2. Skeptical Fact-Checker (technical accuracy, numbers)
3. Niche Enthusiast (depth, non-obvious insights)
4. Visual & Pacing Critic (sentence length, pattern interrupts)
5. Story & Payoff Viewer (narrative arc, ending payoff)

Script:
{script_text[:3500]}

Return strict JSON:
{{
  "overall_retention_score": 82,
  "predicted_3s_hold_pct": 85,
  "predicted_avg_view_pct": 76,
  "viral_verdict": "Strong Hook • Solid Pacing",
  "optimized_hook": "Sharp 1-sentence opening hook",
  "retention_curve": [{{"second": 0, "retention_pct": 100, "note": "Hook"}}, {{"second": 15, "retention_pct": 84, "note": "Core"}}, {{"second": 30, "retention_pct": 76, "note": "Payoff"}}],
  "critical_drop_offs": [{{"second": 14, "reason": "..."}}],
  "persona_verdicts": [{{"persona_name": "Busy Scroller", "hook_score": 84, "completion_probability": 78, "drop_off_reason": "...", "exact_fix": "..."}}],
  "actionable_rewrites": ["..."]
}}"""
    raw = call_llm(prompt, json_mode=True, token=token)
    if raw:
        try:
            data = json.loads(raw)
            if "overall_retention_score" in data:
                data["topic"] = topic
                data["platform"] = platform
                data["engine_used"] = "llm"
                return data
        except Exception:
            pass

    # Deterministic offline retention fallback
    words = len(re.findall(r"\w+", script_text or ""))
    dur = round(max(10.0, words / 2.5), 1)
    lower = (script_text or "").lower().strip()
    has_weak = any(w in lower[:120] for w in WEAK_OPENERS)
    has_nums = bool(re.search(r"\d+", script_text or ""))
    has_q = "?" in (script_text or "")[:180]
    sentences = [s.strip() for s in re.split(r"[.!?]+", script_text or "") if s.strip()]
    long_s = [s for s in sentences if len(s.split()) > 24]

    hold_3s = 56 if has_weak else (86 if (has_nums or has_q) else 76)
    avg_view = max(38, min(88, hold_3s - (10 if len(long_s) >= 2 else 5)))
    overall = int(round(hold_3s * 0.45 + avg_view * 0.55))

    curve = []
    for i in range(7):
        sec = round((dur / 6.0) * i, 1)
        pct = 100 if i == 0 else max(28, int(round(hold_3s - (hold_3s - avg_view) * (i / 6.0))))
        curve.append({"second": sec, "retention_pct": pct, "note": "Hook" if i == 0 else ("Payoff" if i == 6 else "Beat")})

    drop_sec = 2.5 if has_weak else round(min(dur * 0.48, 15.0), 1)
    drop_reason = (
        "Generic greeting in first 3 seconds triggers immediate swipe-away."
        if has_weak
        else "Mid-section needs a concrete metric or pattern interrupt to hold attention."
    )
    return {
        "topic": topic,
        "platform": platform,
        "estimated_duration_sec": dur,
        "overall_retention_score": overall,
        "predicted_3s_hold_pct": hold_3s,
        "predicted_avg_view_pct": avg_view,
        "viral_verdict": "High Retention Potential" if overall >= 78 else "Needs Stronger Hook & Pacing",
        "optimized_hook": f"Most engineers miss the real bottleneck in {topic} — here is how it actually works under load.",
        "retention_curve": curve,
        "critical_drop_offs": [{"second": drop_sec, "reason": drop_reason}],
        "persona_verdicts": [
            {"persona_name": "Busy Scroller", "hook_score": hold_3s, "completion_probability": avg_view,
             "drop_off_reason": drop_reason, "exact_fix": "Open with a concrete number or bold architectural contrast in the first 3 seconds."},
            {"persona_name": "Skeptical Fact-Checker", "hook_score": 82 if has_nums else 65, "completion_probability": 78,
             "drop_off_reason": "Needs explicit numbers/protocols." if not has_nums else "Metrics grounded cleanly.",
             "exact_fix": "Cite exact slot ranges, ports, or latency bounds."},
            {"persona_name": "Visual & Pacing Critic", "hook_score": 80 if len(long_s) < 2 else 64, "completion_probability": 75,
             "drop_off_reason": f"{len(long_s)} long sentence(s) >24 words." if long_s else "Crisp sentence cadence.",
             "exact_fix": "Keep each 10s visual beat to 22-26 crisp spoken words."},
        ],
        "actionable_rewrites": [
            "Lead with the bottleneck or counter-intuitive fact in second 1.",
            "Insert a visual state change (failover, shard split, or metric spike) every 8-10 seconds.",
        ],
        "engine_used": "heuristic_fallback",
    }


@router.post("/api/retention/simulate")
def simulate_retention(req: RetentionSimulateReq, x_user_token: Optional[str] = Header(default="default")):
    text = _resolve_script(req.script_text, req.slug)
    res = simulate_retention_logic(req.topic, text, req.platform, token=x_user_token)
    log_activity(x_user_token, "retention_lab", "simulate_retention", topic_or_context=req.topic, slug=req.slug, payload=res)
    return res


@router.post("/api/retention/autofix")
def autofix_retention(req: RetentionAutoFixReq, x_user_token: Optional[str] = Header(default="default")):
    text = _resolve_script(req.script_text, req.slug)
    sim = simulate_retention_logic(req.topic, text, req.platform, token=x_user_token)
    rewritten = call_llm(
        f"""Rewrite this {req.platform} script on "{req.topic}" to maximize 3-second hook hold and fix these drop-offs:
Optimized hook suggestion: {sim.get('optimized_hook')}
Fixes: {json.dumps(sim.get('actionable_rewrites'))}
Original script:
{text}
Return JSON: {{"rewritten_script": "..."}}""",
        json_mode=True,
        token=x_user_token,
    )
    new_text = text
    if rewritten:
        try:
            new_text = json.loads(rewritten).get("rewritten_script") or text
        except Exception:
            pass
    if new_text == text and text:
        lines = text.splitlines()
        lines[0] = sim.get("optimized_hook", lines[0])
        new_text = "\n".join(lines)

    if req.slug:
        plan_path = os.path.join(PROJECTS_DIR, req.slug, "plan.json")
        if os.path.exists(plan_path):
            with open(plan_path) as f:
                plan = json.load(f)
            parts = [p.strip() for p in new_text.split("\n\n") if p.strip()]
            for i, sc in enumerate(plan.get("scenes", [])):
                if i < len(parts):
                    sc["narration"] = parts[i]
            with open(plan_path, "w") as f:
                json.dump(plan, f, indent=2)

    after = simulate_retention_logic(req.topic, new_text, req.platform, token=x_user_token)
    res = {"rewritten_script": new_text, "before": sim, "after": after}
    log_activity(x_user_token, "retention_lab", "autofix_retention", topic_or_context=req.topic, slug=req.slug, payload=res)
    return res
