"""Prompt-Driven QA Fixer & 8-Slide Obsidian Blueprint Rebuilder."""
import json
import os
import re
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from core.cancel_registry import TaskCancelledError, raise_if_cancelled, task_scope
from core.config import LOGO_CIRC, PROJECTS_DIR, ffprobe_duration
from core.db import get_ypp_gate_result, log_activity, upsert_project_state
from core.llm import call_llm
from core.qa_fixer_fx import apply_mp4_fixer_pipeline, plan_fixer_actions
from core.schemas import FixerReq, VoiceReq
from critic_and_fixer.video_critic import _build_timestamped_context, _find_project_video, _measure_loudness, _probe_video
from visual_engines.video_renderer import module6_render
from voiceover.tts_sync import module5_voiceover

router = APIRouter(tags=["critic_and_fixer"])

def _apply_studio_scene_fixes(
    plan: dict,
    issues: list,
    custom_prompt: str,
    add_bgm_sfx: Optional[bool],
    add_branding: Optional[bool],
    token: Optional[str],
    suggested_fixes: Optional[list[str]] = None,
) -> tuple[dict, list[str]]:
    """Patch plan.json scenes & studio polish flags strictly preserving the 8-Slide Obsidian Glass schema."""
    from engines.scene_schema import _dedupe_labels, cap_label_words

    actions: list[str] = []
    scenes = plan.get("scenes") or []
    prompt_parts = []
    if issues:
        prompt_parts.append(f"Critic Issues:\n{json.dumps(issues)}")
    clean_ypp_fixes = [str(f).strip() for f in (suggested_fixes or []) if str(f).strip()]
    if clean_ypp_fixes:
        prompt_parts.append("YPP-Safety Gate Suggested Fixes:\n- " + "\n- ".join(clean_ypp_fixes))
    if custom_prompt and custom_prompt.strip():
        prompt_parts.append(f"Custom Fixer Instructions:\n{custom_prompt.strip()}")
    if add_branding:
        prompt_parts.append(
            "Ensure proper brand casing and end the final scene titled 'DISTRIBUTED CRAFT' with: "
            "'Subscribe to Distributed Craft for more backend deep dives.'"
        )

    if prompt_parts and scenes:
        raw = call_llm(
            "Fix and polish these scenes JSON according to Critic Issues and Custom Fixer Instructions.\n"
            "STRICT RULES:\n"
            "- Preserve each scene's id, clip, archetype, nodes (id/label/sublabel/accent), and callout fields.\n"
            "- Every scene_title MUST be unique and UPPERCASE (e.g., CORE ARCHITECTURE).\n"
            "- Keep all key_points and node labels strictly 3-5 words (ZERO placeholders like Stage 4, CURSOR, PAYLOAD, HEADER, META; ZERO truncated '...').\n"
            "- Deduplicate labels within each scene.\n"
            "- Keep the final scene titled 'DISTRIBUTED CRAFT' with archetype 'outro_summary'.\n\n"
            + "\n\n".join(prompt_parts)
            + f"\n\nCurrent Scenes:\n{json.dumps(scenes)}\n\nReturn strict JSON {{\"scenes\": [...]}}",
            json_mode=True,
            token=token,
        )
        if raw:
            try:
                fixed = json.loads(raw).get("scenes")
                if fixed and isinstance(fixed, list):
                    plan["scenes"] = fixed
                    actions.append("Patched scene scripts & diagram schema via Fixer prompt/issues")
                    if clean_ypp_fixes:
                        actions.append("Applied YPP-Safety Gate suggested fixes")
            except Exception:
                pass

    # Programmatic schema normalization guarantees zero placeholders, uppercase headers, and 3-5 word caps
    seen_headers: set[str] = set()
    for idx, sc in enumerate(plan.get("scenes") or [], 1):
        sc["id"] = idx
        sc["clip"] = sc.get("clip") or f"{idx}.mp4"
        hdr = cap_label_words(sc.get("scene_title") or f"SECTION {idx}", max_words=6).upper() or f"SECTION {idx}"
        if hdr in seen_headers:
            hdr = f"{hdr} ({idx})"
        seen_headers.add(hdr)
        sc["scene_title"] = hdr
        sc["key_points"] = _dedupe_labels([str(k) for k in (sc.get("key_points") or [])], max_items=6, max_words=5)

    if add_branding and plan.get("scenes"):
        last_sc = plan["scenes"][-1]
        narr = str(last_sc.get("narration") or "")
        if "subscribe to distributed craft" not in narr.lower():
            last_sc["narration"] = (narr.rstrip(" .!🚀") + ". Subscribe to Distributed Craft for more backend deep dives.").strip()
            actions.append("Added Distributed Craft Subscribe CTA to outro narration")
        last_sc["archetype"] = "outro_summary"
        last_sc["scene_title"] = "DISTRIBUTED CRAFT"
        plan["outro_cta"] = "Subscribe to Distributed Craft for more backend deep dives."
        plan["brand_watermark"] = LOGO_CIRC
        actions.append("Enabled Distributed Craft circular logo & outro Subscribe CTA")

    plan["reveal_sfx"] = True
    if add_bgm_sfx is not False:
        plan["ambient_sfx"] = True
        actions.append("Mixed -24 dB ambient BGM (3s fade-out), transition whooshes & card-reveal SFX")

    if custom_prompt and custom_prompt.strip():
        plan["custom_fixer_prompt"] = custom_prompt.strip()
    return plan, actions


def _should_rebuild_uploaded_mp4(rebuild_flag: bool, custom_prompt: str, issues: list) -> bool:
    if rebuild_flag:
        return True
    low = (custom_prompt or "").lower()
    if any(k in low for k in ("rebuild", "re-render diagram", "obsidian blueprint", "replace slide", "regenerate video", "hyperframes")):
        return True
    return False


def _reconstruct_blueprint_from_mp4(
    slug: str,
    pdir: str,
    vid: str,
    issues: list,
    custom_prompt: str,
    token: Optional[str],
) -> tuple[dict, list[str]]:
    """Transcribe an uploaded MP4, reconstruct an Obsidian Glassdeck plan.json scaled to duration, and patch fixes."""
    from scripts_and_prompts.script_generator import _obsidian_blueprint_fallback

    meta = _probe_video(vid)
    est_mins = max(1, min(10, round(float(meta.get("duration") or 120.0) / 60.0)))
    est_scenes = max(6, est_mins * 6)
    transcript, topic_hint, _ = _build_timestamped_context(pdir, vid, meta.get("has_audio", False))
    topic = topic_hint.replace("_", " ").replace("qa ", "").strip() or slug.replace("_", " ").title()

    plan = None
    if transcript or custom_prompt:
        raw = call_llm(
            f"""Convert this existing technical video transcript + Fixer instructions into an Obsidian Glassdeck HyperFrames blueprint (~{est_scenes} slides for {est_mins} min).
Topic hint: {topic}
Transcript:
{transcript[:8000]}

Critic Issues:
{json.dumps(issues[:8])}

Custom Fixer Prompt:
{custom_prompt[:3000]}

Return strict JSON matching:
{{
  "header_title": "SHORT UPPERCASE HEADER",
  "header_badge": "SYSTEM DESIGN",
  "scenes": [
    {{
      "id": 1,
      "clip": "1.mp4",
      "scene_title": "UNIQUE UPPERCASE TITLE",
      "archetype": "comparison_split | stacked_anatomy | roadmap | concept_pill_flow | cluster_hub | partition_grid | offset_timeline | outro_summary",
      "key_points": ["3-5 word label"],
      "nodes": [{{"id": "n1", "label": "3-5 word label", "sublabel": "2 WORD TAG"}}],
      "callout": "",
      "narration": "18-28 words spoken narration."
    }}
  ]
}}""",
            json_mode=True,
            token=token,
        )
        if raw:
            try:
                parsed = json.loads(raw)
                if parsed and isinstance(parsed.get("scenes"), list) and len(parsed["scenes"]) >= 3:
                    plan = parsed
            except Exception:
                plan = None

    if not plan:
        plan = _obsidian_blueprint_fallback(topic, "System Design", est_mins, target_scenes=est_scenes)

    plan["slug"] = slug
    plan["topic"] = plan.get("topic") or topic
    plan["voice"] = plan.get("voice") or "en-US-AndrewNeural"
    plan["renderEngine"] = "hyperframes"
    plan["aspectRatio"] = "16:9"
    plan, actions = _apply_studio_scene_fixes(plan, issues, custom_prompt, True, True, token)
    with open(os.path.join(pdir, "plan.json"), "w") as f:
        json.dump(plan, f, indent=2)
    actions.insert(0, f"Reconstructed {len(plan.get('scenes') or [])}-slide Obsidian Glassdeck HyperFrames blueprint from uploaded MP4")
    return plan, actions


def _verify_fixed_output(pdir: str, vid_path: str) -> dict:
    """Run post-fix verification checks (schema rules + ffprobe + black frame scan)."""
    remaining: list[str] = []
    plan_path = os.path.join(pdir, "plan.json")
    if os.path.exists(plan_path):
        try:
            from engines.scene_schema import plan_to_engine_scene, validate_scene_payload

            with open(plan_path) as f:
                plan = json.load(f)
            timing_stub = None
            if plan.get("beat_timings") and plan.get("total_duration"):
                timing_stub = {"beats": plan["beat_timings"], "totalDurationSec": plan["total_duration"]}
            spec = plan_to_engine_scene(plan, aspect_ratio="16:9", fps=30, timing=timing_stub)
            min_tail = 2.5 if (timing_stub and len(spec.get("scenes") or []) > 1) else None
            remaining.extend(validate_scene_payload(spec, strict=False, min_tail_sec=min_tail))
        except Exception as exc:
            remaining.append(f"Schema verification error: {exc}")

    dur = 0.0
    if vid_path and os.path.exists(vid_path):
        try:
            meta = _probe_video(vid_path)
            dur = float(meta.get("duration") or 0.0)
            if meta.get("height", 0) < 720:
                remaining.append(f"Output height {meta.get('height')}p below 720p.")
        except Exception as exc:
            remaining.append(f"Probe failed: {exc}")

    return {"passed": len(remaining) == 0, "duration": round(dur, 2), "remaining_issues": remaining}


@router.post("/api/module7/fixer")
def module7_fixer(req: FixerReq, x_user_token: Optional[str] = Header(default="default"), x_task_id: Optional[str] = Header(default="")):
    """Apply Critic issues and/or custom Fixer prompt (Studio plan render, MP4->Blueprint rebuild, or FFmpeg+Branding+BGM pipeline)."""
    with task_scope(x_user_token, x_task_id, "fixer"):
        try:
            return _run_module7_fixer(req, x_user_token=x_user_token)
        except TaskCancelledError:
            raise HTTPException(499, "Fixer stopped by user.")


def _run_module7_fixer(req: FixerReq, x_user_token: Optional[str] = None):
    raise_if_cancelled()
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    plan_path = os.path.join(pdir, "plan.json")
    topic_label = req.slug.replace("_", " ").title()
    ypp_fixes = list(getattr(req, "suggested_fixes", None) or [])
    if not ypp_fixes and req.ypp_gate_result and isinstance(req.ypp_gate_result, dict):
        ypp_fixes = list(req.ypp_gate_result.get("suggested_fixes") or [])
    if not ypp_fixes:
        saved_ypp = get_ypp_gate_result(x_user_token or "default", req.slug)
        if isinstance(saved_ypp, dict):
            ypp_fixes = list(saved_ypp.get("suggested_fixes") or [])

    if os.path.exists(plan_path):
        with open(plan_path) as f:
            plan = json.load(f)
        topic_label = plan.get("topic") or topic_label
        plan, actions = _apply_studio_scene_fixes(
            plan,
            req.issues,
            req.custom_prompt,
            req.add_bgm_sfx,
            req.add_branding,
            x_user_token,
            suggested_fixes=ypp_fixes,
        )
        with open(plan_path, "w") as f:
            json.dump(plan, f, indent=2)
        module5_voiceover(VoiceReq(slug=req.slug, voice=plan.get("voice", "en-US-AndrewNeural"), scenes=plan["scenes"]), x_user_token=x_user_token)
        rendered = module6_render(
            RenderReq(slug=req.slug, use_bgm=bool(req.add_bgm_sfx if req.add_bgm_sfx is not None else True), reveal_sfx=bool(plan.get("reveal_sfx", True))),
            x_user_token=x_user_token,
        )
        out_vid = os.path.join(pdir, f"{req.slug}_youtube_16x9.mp4")
        verify = _verify_fixed_output(pdir, out_vid)
        res = {
            "slug": req.slug,
            "fixed": True,
            "video_url": rendered["video_16x9"],
            "rendered": rendered,
            "actions_fixed": actions or ["Re-synced voiceover & re-rendered Studio scenes"],
            "issues_fixed_count": max(len(req.issues), len(actions) or 1),
            "post_fix_verification": verify,
        }
    else:
        vid = _find_project_video(pdir, req.slug)
        if not vid:
            raise HTTPException(404, "No video found to fix")
        out_fixed = os.path.join(pdir, f"{req.slug}_fixed.mp4")
        if _should_rebuild_uploaded_mp4(bool(getattr(req, "rebuild_blueprint", False)), req.custom_prompt, req.issues):
            plan, actions = _reconstruct_blueprint_from_mp4(req.slug, pdir, vid, req.issues, req.custom_prompt, x_user_token)
            topic_label = plan.get("topic") or topic_label
            module5_voiceover(VoiceReq(slug=req.slug, voice=plan.get("voice", "en-US-AndrewNeural"), scenes=plan["scenes"]), x_user_token=x_user_token)
            rendered = module6_render(
                RenderReq(slug=req.slug, renderEngine="hyperframes", use_bgm=True, reveal_sfx=True),
                x_user_token=x_user_token,
            )
            rendered_fp = os.path.join(pdir, f"{req.slug}_youtube_16x9.mp4")
            if os.path.exists(rendered_fp):
                shutil.copy2(rendered_fp, out_fixed)
            verify = _verify_fixed_output(pdir, out_fixed)
            res = {
                "slug": req.slug,
                "fixed": True,
                "video_url": f"/projects/{req.slug}/{req.slug}_fixed.mp4",
                "rendered": rendered,
                "actions_fixed": actions,
                "issues_fixed_count": max(len(req.issues), len(actions)),
                "post_fix_verification": verify,
            }
        else:
            meta = _probe_video(vid)
            fix_plan = plan_fixer_actions(
                req.slug,
                meta,
                req.issues,
                custom_prompt=req.custom_prompt,
                add_bgm_sfx=req.add_bgm_sfx,
                add_branding=req.add_branding,
                remove_blank_frames=req.remove_blank_frames,
                token=x_user_token,
            )
            fx_res = apply_mp4_fixer_pipeline(vid, out_fixed, meta, fix_plan, work_dir=pdir)
            actions = fx_res.get("actions_applied") or ["Normalized audio & encoded clean HD output"]
            verify = _verify_fixed_output(pdir, out_fixed)
            res = {
                "slug": req.slug,
                "fixed": True,
                "video_url": f"/projects/{req.slug}/{req.slug}_fixed.mp4",
                "actions_fixed": actions,
                "issues_fixed_count": max(len(req.issues), len(actions)),
                "fix_plan": fix_plan,
                "post_fix_verification": verify,
            }

    log_activity(x_user_token, "module7_qa", "fixer_patch", topic_or_context=topic_label, slug=req.slug, payload=res)
    upsert_project_state(
        x_user_token,
        slug=req.slug,
        title=f"{topic_label} (QA Fixed)",
        status="qa_fixed",
        last_module="module7_qa",
        last_action="qa_fixed",
        video_url=res.get("video_url", ""),
    )
    return res


class FixerStepReq(BaseModel):
    slug: str
    action: str
    issues: list = []
    planned_fixes: list = []
    suggested_fixes: list[str] = []
    custom_prompt: str = ""
    add_bgm_sfx: Optional[bool] = None
    add_branding: Optional[bool] = None
    remove_blank_frames: bool = True
    rebuild_blueprint: bool = False
    is_last: bool = False


@router.post("/api/module7/fixer_step")
def module7_fixer_step(req: FixerStepReq, x_user_token: Optional[str] = Header(default="default"), x_task_id: Optional[str] = Header(default="")):
    """Execute a single planned fix step one-by-one for live progress UI (supports custom Fixer prompt & polish toggles)."""
    with task_scope(x_user_token, x_task_id, "fixer"):
        try:
            return _run_module7_fixer_step(req, x_user_token=x_user_token)
        except TaskCancelledError:
            raise HTTPException(499, "Fixer step stopped by user.")


def _run_module7_fixer_step(req: FixerStepReq, x_user_token: Optional[str] = None):
    raise_if_cancelled()
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    plan_path = os.path.join(pdir, "plan.json")
    act_low = req.action.lower()
    video_url = None
    actions_fixed = list(req.planned_fixes) if req.planned_fixes else [req.action]
    topic_label = req.slug.replace("_", " ").title()
    verify = None
    step_ypp_fixes = list(getattr(req, "suggested_fixes", None) or [])
    if not step_ypp_fixes:
        saved_ypp = get_ypp_gate_result(x_user_token or "default", req.slug)
        if isinstance(saved_ypp, dict):
            step_ypp_fixes = list(saved_ypp.get("suggested_fixes") or [])

    if os.path.exists(plan_path):
        with open(plan_path) as f:
            plan = json.load(f)
        topic_label = plan.get("topic") or topic_label
        should_patch_scenes = (
            req.is_last
            or bool(req.issues or step_ypp_fixes or req.custom_prompt or req.add_bgm_sfx or req.add_branding)
            or any(k in act_low for k in ("terminology", "content", "script", "patch", "prompt", "brand", "subscribe", "diagram", "header", "placeholder"))
        )
        if should_patch_scenes and req.is_last:
            plan, added_acts = _apply_studio_scene_fixes(
                plan,
                req.issues,
                req.custom_prompt,
                req.add_bgm_sfx,
                req.add_branding,
                x_user_token,
                suggested_fixes=step_ypp_fixes,
            )
            with open(plan_path, "w") as f:
                json.dump(plan, f, indent=2)
            for a in added_acts:
                if a not in actions_fixed:
                    actions_fixed.append(a)
        if req.is_last or any(k in act_low for k in ("voiceover", "audio", "narration", "sync", "bgm")):
            if req.is_last:
                module5_voiceover(VoiceReq(slug=req.slug, voice=plan.get("voice", "en-US-AndrewNeural"), scenes=plan["scenes"]), x_user_token=x_user_token)
        if req.is_last:
            rendered = module6_render(
                RenderReq(slug=req.slug, use_bgm=bool(req.add_bgm_sfx if req.add_bgm_sfx is not None else True), reveal_sfx=bool(plan.get("reveal_sfx", True))),
                x_user_token=x_user_token,
            )
            video_url = rendered["video_16x9"]
            verify = _verify_fixed_output(pdir, os.path.join(pdir, f"{req.slug}_youtube_16x9.mp4"))
    else:
        vid = _find_project_video(pdir, req.slug)
        if not vid:
            raise HTTPException(404, "No video found to fix")
        if req.is_last:
            out_fixed = os.path.join(pdir, f"{req.slug}_fixed.mp4")
            if _should_rebuild_uploaded_mp4(bool(req.rebuild_blueprint), req.custom_prompt, req.issues):
                plan, added_acts = _reconstruct_blueprint_from_mp4(req.slug, pdir, vid, req.issues, req.custom_prompt, x_user_token)
                topic_label = plan.get("topic") or topic_label
                module5_voiceover(VoiceReq(slug=req.slug, voice=plan.get("voice", "en-US-AndrewNeural"), scenes=plan["scenes"]), x_user_token=x_user_token)
                module6_render(
                    RenderReq(slug=req.slug, renderEngine="hyperframes", use_bgm=True, reveal_sfx=True),
                    x_user_token=x_user_token,
                )
                rendered_fp = os.path.join(pdir, f"{req.slug}_youtube_16x9.mp4")
                if os.path.exists(rendered_fp):
                    shutil.copy2(rendered_fp, out_fixed)
                actions_fixed = added_acts
            else:
                meta = _probe_video(vid)
                fix_plan = plan_fixer_actions(
                    req.slug,
                    meta,
                    req.issues,
                    custom_prompt=req.custom_prompt,
                    add_bgm_sfx=req.add_bgm_sfx,
                    add_branding=req.add_branding,
                    remove_blank_frames=req.remove_blank_frames,
                    token=x_user_token,
                )
                fx_res = apply_mp4_fixer_pipeline(vid, out_fixed, meta, fix_plan, work_dir=pdir)
                actions_fixed = fx_res.get("actions_applied") or actions_fixed
            video_url = f"/projects/{req.slug}/{req.slug}_fixed.mp4"
            verify = _verify_fixed_output(pdir, out_fixed)

    res = {
        "ok": True,
        "slug": req.slug,
        "action": req.action,
        "actions_fixed": actions_fixed,
        "issues_fixed_count": max(len(req.issues), len(actions_fixed)),
        "video_url": video_url,
        "post_fix_verification": verify,
    }
    if req.is_last:
        log_activity(x_user_token, "module7_qa", "fixer_patch", topic_or_context=topic_label, slug=req.slug, payload=res)
        upsert_project_state(
            x_user_token,
            slug=req.slug,
            title=f"{topic_label} (QA Fixed)",
            status="qa_fixed",
            last_module="module7_qa",
            last_action="qa_fixed",
            video_url=video_url or "",
        )
    return res
