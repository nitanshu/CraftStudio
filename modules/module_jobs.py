"""Background Pipeline Runner & Step-by-Step Job Monitor (8-Stage Automation Queue)."""
import threading
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from core.config import PROJECTS_DIR, slugify
from core.db import (
    create_automation_job,
    get_automation_job,
    list_automation_jobs,
    log_activity,
    set_step_logger,
    update_automation_job,
    upsert_project_state,
)
from core.schemas import FixerReq, GenerateVisualsReq, RenderReq, ScriptReq, VoiceReq
from engines import normalize_render_engine
from engines.explainroo import build_explainroo_files, generate_explainroo_video
from modules.module3_script import module3_script
from modules.module4_visuals import module4_generate
from modules.module5_voiceover import module5_voiceover
from modules.module6_render import module6_render
from modules.module7_qa import module7_critic, module7_fixer
from modules.module_packaging_ai import VideoSuggestReq, suggest_video_metadata
from modules.module_thumbnail import ThumbnailGenReq, generate_3_thumbnails

router = APIRouter(tags=["jobs"])

PIPELINE_STAGES = [
    ("script", "Script & Prompts"),
    ("visuals", "3D & Stock Visuals"),
    ("voiceover", "Voiceover Sync"),
    ("render", "Render 16:9 / 9:16"),
    ("critic", "Critic QA"),
    ("fixer", "Auto Fixer"),
    ("seo", "Title & SEO"),
    ("thumbnails", "Thumbnails (3×)"),
]


class AutomateJobReq(BaseModel):
    topic: str
    angle: str = "Simple visual explainer"
    content: str = ""
    target_minutes: int = 1
    platform: str = "youtube"
    renderEngine: Optional[str] = None
    visual_mode: str = "three_webgl"
    theme: str = "studio"
    quality: str = "fast"
    voice: str = "af_heart"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _hms() -> str:
    return datetime.now().strftime("%H:%M:%S")


def _initial_steps() -> list:
    return [
        {
            "key": k,
            "label": lbl,
            "status": "pending",
            "detail": "Waiting in queue",
            "error": "",
            "logs": [],
            "trace": {},
            "started_at": "",
            "finished_at": "",
        }
        for k, lbl in PIPELINE_STAGES
    ]


def _run_pipeline_job(job_id: int, token: str, req_data: dict) -> None:
    steps = _initial_steps()
    slug = ""
    plan = None
    result: dict = {}
    active_idx = [0]

    def _log(idx: int, msg: str) -> None:
        steps[idx].setdefault("logs", []).append(f"[{_hms()}] {msg}")

    def _sync(active_key: str, job_status: str = "running") -> None:
        update_automation_job(
            job_id,
            slug=slug,
            status=job_status,
            current_step=active_key,
            steps=steps,
            result=result,
        )

    def _stream_log(msg: str) -> None:
        i = active_idx[0]
        _log(i, msg)
        _sync(steps[i]["key"], "running")

    def _mark(idx: int, st: str, detail: str = "", log_line: str = "", error: str = "") -> None:
        active_idx[0] = idx
        if st == "running" and not steps[idx]["started_at"]:
            steps[idx]["started_at"] = _now_iso()
        if st in ("done", "failed", "skipped"):
            steps[idx]["finished_at"] = _now_iso()
        steps[idx]["status"] = st
        if detail:
            steps[idx]["detail"] = detail
        if log_line:
            _log(idx, log_line)
        if error:
            steps[idx]["error"] = error
            _log(idx, f"ERROR: {error}")
        _sync(steps[idx]["key"], "running")

    set_step_logger(_stream_log)
    try:
        from core.db import get_user_keys
        from core.media_accel import detect_video_encoder

        ukeys = get_user_keys(token)
        llm_route = (
            f"Local-First Ollama ({ukeys.get('ollama_model') or 'qwen2.5:7b'}) → Gemini 2.5 Flash fallback"
            if ukeys.get("local_first_mode", True)
            else f"Cloud-First Gemini 2.5 Flash → Ollama ({ukeys.get('ollama_model') or 'qwen2.5:7b'})"
        )

        # Decide whether this automation run uses Explainroo (Simple YouTube Video engine) or standard multi-module flow
        eng_mode = req_data.get("render_engine") or req_data["visual_mode"]
        if eng_mode == "explainroo":
            import json
            import os

            slug = slugify(req_data["topic"])
            result["slug"] = slug
            plat = (req_data.get("platform") or "youtube").lower()
            target_ar = "9:16" if plat == "reel" else "16:9"
            target_sec = max(30, min(240, int(req_data.get("target_minutes") or 1) * 60))
            look = req_data.get("theme") or "studio"
            er_voice = req_data.get("voice") or "af_heart"
            if er_voice.startswith("en-US-"):
                er_voice = "af_heart"

            # STEP 1: Author Explainroo script.md & scenes.js
            _mark(0, "running", "Authoring Explainroo script.md & scenes.js...", f"Routing: {llm_route} -> Explainroo narrated-explainer")
            _sync("script", "running")
            authored = build_explainroo_files(
                topic=req_data["topic"],
                content=req_data.get("content") or "",
                angle=req_data.get("angle") or "",
                target_seconds=target_sec,
                token=token,
            )
            pdir = os.path.join(PROJECTS_DIR, slug)
            os.makedirs(pdir, exist_ok=True)
            sb_scenes = (authored.get("storyboard") or {}).get("scenes") or []
            result["scene_count"] = len(sb_scenes)
            plan = {
                "slug": slug,
                "topic": req_data["topic"],
                "context": req_data.get("angle") or "Simple Video",
                "renderEngine": "explainroo",
                "aspectRatio": target_ar,
                "scenes": [
                    {
                        "id": idx + 1,
                        "clip": f"{idx + 1}.mp4",
                        "scene_title": sc.get("heading") or sc.get("id") or f"Scene {idx + 1}",
                        "narration": sc.get("speech") or "",
                        "visual_prompt": f"Explainroo ({look}): {sc.get('kind', 'steps')}",
                    }
                    for idx, sc in enumerate(sb_scenes)
                ],
            }
            with open(os.path.join(pdir, "plan.json"), "w") as f:
                json.dump(plan, f, indent=2)
            _log(0, f"Authored script.md ({len(authored['script_md'])} chars) & scenes.js ({len(sb_scenes)} scenes)")
            steps[0]["trace"] = {
                "engine": "explainroo",
                "theme": look,
                "script_md": authored["script_md"],
                "scenes_js": authored["scenes_js"],
            }
            _mark(0, "done", f"Authored {len(sb_scenes)} Explainroo scenes")

            # STEP 2-4: Run Explainroo Voice (Kokoro + Whisper), Check + Stills, and Chrome/FFmpeg Render
            _mark(1, "running", f"Running Explainroo ({look} • {target_ar})...", "Step 2/4: Kokoro TTS + Whisper word-sync + Layout check + Render...")
            _sync("visuals", "running")
            er_out = generate_explainroo_video(
                slug=slug,
                topic=req_data["topic"],
                content=req_data.get("content") or "",
                angle=req_data.get("angle") or "",
                theme=look,
                aspect_ratio=target_ar,
                voice=er_voice,
                target_seconds=target_sec,
                quality=req_data.get("quality") or "fast",
                custom_script_md=authored["script_md"],
                custom_scenes_js=authored["scenes_js"],
                token=token,
            )
            steps[1]["trace"] = {"stills": er_out.get("stills") or [], "check": er_out.get("check") or {}}
            _mark(1, "done", f"Layout verified + {len(er_out.get('stills') or [])} stills captured")

            _mark(2, "running", f"Kokoro 82M + Whisper timing ({er_voice})...", "Word-level timestamps synced for cue reveals")
            steps[2]["trace"] = {"voice": er_voice, "voice_info": er_out.get("voice_info") or {}}
            _mark(2, "done", f"Kokoro ({er_voice}) synced")

            _mark(3, "running", f"Finalized Explainroo {target_ar} MP4", f"Rendered {er_out.get('width')}x{er_out.get('height')} MP4 + SRT + Chapters + Cover")
            result["video_16x9"] = er_out.get("video_16x9") or (er_out.get("video_url") if target_ar == "16:9" else "")
            result["video_9x16"] = er_out.get("video_9x16") or (er_out.get("video_url") if target_ar == "9:16" else "")
            result["explainroo"] = er_out
            steps[3]["trace"] = {
                "video_url": er_out.get("video_url"),
                "cover_url": er_out.get("cover_url"),
                "srt_url": er_out.get("srt_url"),
                "chapters_url": er_out.get("chapters_url"),
                "verify": er_out.get("verify"),
            }
            _mark(3, "done", f"Explainroo MP4 ready ({er_out.get('duration')}s)")
            ren = {"video_16x9": result["video_16x9"], "video_9x16": result["video_9x16"]}
        else:
            # STEP 1: Script & Prompts (Standard Multi-Engine Flow)
            _mark(0, "running", "Synthesizing script & retention check...", f"Routing: {llm_route}")
            _log(0, f"Topic: '{req_data['topic']}' • Angle: '{req_data['angle']}' • Target: {req_data['target_minutes']} min (~{req_data['target_minutes']*6} × 10s scenes)")
            _sync("script", "running")
            plan = module3_script(
                ScriptReq(
                    context=req_data["angle"],
                    topic=req_data["topic"],
                    gap_angle=req_data["angle"],
                    target_minutes=req_data["target_minutes"],
                ),
                x_user_token=token,
            )
            slug = plan.get("slug", "")
            result["slug"] = slug
            result["scene_count"] = len(plan.get("scenes") or [])
            ret_score = (plan.get("retention") or {}).get("overall_retention_score")
            hold_pct = (plan.get("retention") or {}).get("predicted_3s_hold_pct")
            _log(0, f"Saved plan.json -> projects/{slug}/plan.json ({result['scene_count']} scenes)")
            _log(0, f"Retention Simulator: {ret_score}/100 • 3s Hold: {hold_pct}%")
            for sc in (plan.get("scenes") or [])[:6]:
                _log(0, f"  {sc.get('clip')}: \"{sc.get('scene_title') or 'Scene'}\" — {(sc.get('narration') or '')[:90]}")
            steps[0]["trace"] = {
                "llm_routing": llm_route,
                "plan_path": f"projects/{slug}/plan.json",
                "header_title": plan.get("header_title", ""),
                "header_badge": plan.get("header_badge", ""),
                "retention_score": ret_score,
                "scenes_preview": [
                    {
                        "clip": s.get("clip"),
                        "title": s.get("scene_title"),
                        "narration": s.get("narration"),
                        "visual_prompt": s.get("visual_prompt"),
                    }
                    for s in (plan.get("scenes") or [])
                ],
            }
            _mark(0, "done", f"Saved {result['scene_count']} scenes" + (f" • Retention {ret_score}/100" if ret_score is not None else ""))

            # STEP 2: 3D & Stock Visuals
            _mark(1, "running", f"Generating {result['scene_count']} clips ({eng_mode})...", f"Visual engine selected: {eng_mode}")
            _log(1, f"Rendering {result['scene_count']} dark-obsidian (#07080c) scenes via {eng_mode}...")
            _sync("visuals", "running")
            vis = module4_generate(GenerateVisualsReq(slug=slug, renderEngine=eng_mode, mode=eng_mode), x_user_token=token)
            clips = vis.get("clips") or []
            for c in clips[:12]:
                _log(1, f"Saved {c.get('filename')} ({c.get('duration')}s) -> {c.get('url')}")
            steps[1]["trace"] = {
                "engine": vis.get("renderEngine", vis.get("mode", eng_mode)),
                "clips": clips,
            }
            _mark(1, "done", f"Saved {len(clips)} clips ({vis.get('renderEngine', eng_mode)})")

            # STEP 3: Voiceover Sync
            _mark(2, "running", f"Synthesizing Edge-TTS ({req_data['voice']})...", f"TTS Engine: edge-tts ({req_data['voice']}) + Spoken-Only Pronunciation Lexicon")
            _sync("voiceover", "running")
            vo = module5_voiceover(
                VoiceReq(slug=slug, voice=req_data["voice"], scenes=plan.get("scenes") or []),
                x_user_token=token,
            )
            segs = vo.get("segments") or []
            for s in segs[:12]:
                sync_flag = "fits window" if s.get("fits_window") else "will atempo-fit"
                _log(2, f"{s.get('clip')}: {s.get('audio_duration')}s audio vs {s.get('clip_duration')}s clip ({sync_flag}) -> {s.get('audio_url')}")
            steps[2]["trace"] = {
                "voice": req_data["voice"],
                "segments": segs,
            }
            _mark(2, "done", f"Saved {len(segs)} synced voice tracks")

            # STEP 4: Render 16:9 / 9:16
            enc_info = detect_video_encoder()
            plat = (req_data.get("platform") or "both").lower()
            target_ar = "16:9" if plat == "youtube" else ("9:16" if plat == "reel" else "both")
            _mark(3, "running", f"Rendering {target_ar} MP4 ({eng_mode})...", f"Engine: {eng_mode} ({target_ar}) • Audio: -14 LUFS loudnorm + BGM ducking")
            _sync("render", "running")
            ren = module6_render(RenderReq(slug=slug, renderEngine=eng_mode, aspectRatio=target_ar, master_audio=True, use_bgm=True), x_user_token=token)
            result["video_16x9"] = ren.get("video_16x9", "")
            result["video_9x16"] = ren.get("video_9x16", "")
            _log(3, f"Saved 16:9 YouTube -> {result['video_16x9']} (duration: {ren.get('duration')}s)")
            _log(3, f"Saved 9:16 Reels -> {result['video_9x16']}")
            steps[3]["trace"] = {
                "encoder": enc_info,
                "audio_mastered": ren.get("audio_mastered"),
                "bgm_ducked": ren.get("bgm_ducked"),
                "video_16x9": result["video_16x9"],
                "video_9x16": result["video_9x16"],
            }
            _mark(3, "done", f"Saved 16:9 & 9:16 ({ren.get('duration', '')}s)")

        # STEP 5: Critic QA (list out all issues)
        _mark(4, "running", "Running 4-level Critic inspection...", "Running FFmpeg blackdetect + silencedetect (-35dB >2.2s) + Terminology LLM audit + Motion vs Voice check")
        _sync("critic", "running")
        crit = module7_critic(RenderReq(slug=slug), x_user_token=token)
        c_issues = crit.get("issues") or []
        c_fixes = crit.get("planned_fixes") or []
        result["critic"] = {
            "passed": bool(crit.get("passed")),
            "issues": c_issues,
            "planned_fixes": c_fixes,
            "levels": crit.get("levels") or [],
        }
        for lv in crit.get("levels") or []:
            lv_status = "PASS" if lv.get("passed") else f"{len(lv.get('issues') or [])} issue(s)"
            _log(4, f"{lv.get('name')}: {lv_status}")
            for iss in lv.get("issues") or []:
                _log(4, f"  • [{iss.get('type')}] {iss.get('detail')}")
        steps[4]["trace"] = result["critic"]
        _mark(4, "done", "Passed all 4 Critic levels" if crit.get("passed") else f"Listed {len(c_issues)} issue(s) for Fixer")

        # STEP 6: Auto Fixer
        if c_issues:
            _mark(5, "running", f"Applying {len(c_fixes)} QA fix(es)...", f"Executing LLM/FFmpeg Fixer patch on {len(c_issues)} issue(s): {'; '.join(c_fixes[:3])}")
            _sync("fixer", "running")
            fx = module7_fixer(FixerReq(slug=slug, issues=c_issues), x_user_token=token)
            result["video_fixed"] = fx.get("video_url", "")
            fx_ren = fx.get("rendered") or {}
            if fx_ren.get("video_16x9"):
                result["video_16x9"] = fx_ren["video_16x9"]
            if fx_ren.get("video_9x16"):
                result["video_9x16"] = fx_ren["video_9x16"]
            _log(5, f"Patched & saved updated video -> {result['video_fixed'] or result['video_16x9']}")
            steps[5]["trace"] = {"planned_fixes": c_fixes, "video_fixed": result["video_fixed"]}
            _mark(5, "done", f"Applied {len(c_fixes)} fix(es) & updated render")
        else:
            steps[5]["trace"] = {"skipped_reason": "Critic passed all 4 levels with 0 issues"}
            _mark(5, "done", "Clean QA — no fixes needed", "Critic passed all 4 levels; skipped redundant re-encode")

        # STEP 7: Title & SEO Suggester
        _mark(6, "running", "Generating YouTube titles, description & tags...", f"Extracting narration from plan.json & prompting {llm_route} for High-CTR/Search/Deep-Dive SEO")
        _sync("seo", "running")
        seo = suggest_video_metadata(VideoSuggestReq(slug=slug, hint_topic=req_data["topic"]), x_user_token=token)
        result["seo"] = {
            "detected_topic": seo.get("detected_topic") or req_data["topic"],
            "titles": seo.get("titles") or [],
            "youtube_description": seo.get("youtube_description") or "",
            "youtube_tags": seo.get("youtube_tags") or "",
            "instagram_caption": seo.get("instagram_caption") or "",
        }
        top_title = (result["seo"]["titles"][0].get("title") if result["seo"]["titles"] else req_data["topic"])
        _log(6, f"Detected topic: {result['seo']['detected_topic']}")
        _log(6, f"Top suggested title: {top_title}")
        steps[6]["trace"] = result["seo"]
        _mark(6, "done", f"Saved {len(result['seo']['titles'])} titles, description & tags")

        # STEP 8: Thumbnail Studio (3x)
        _mark(7, "running", "Generating 3 AI YouTube thumbnails (1280×720)...", "Engine cascade: Gemini Image → Pollinations → Stock → Three.js WebGL → Pillow 1280×720 compositor")
        _sync("thumbnails", "running")
        th = generate_3_thumbnails(
            ThumbnailGenReq(slug=slug, headline=result["seo"]["detected_topic"], subtext="SYSTEM DESIGN", source="auto"),
            x_user_token=token,
        )
        thumbs = th.get("thumbnails") or []
        result["thumbnails"] = thumbs
        for item in thumbs:
            _log(7, f"Saved {item.get('name')} ({item.get('engine')}) -> {item.get('url')}")
        steps[7]["trace"] = {"seed": th.get("seed"), "headline": th.get("headline"), "thumbnails": thumbs}
        _mark(7, "done", f"Saved {len(thumbs)} thumbnail options")

        update_automation_job(
            job_id,
            slug=slug,
            status="completed",
            current_step="completed",
            steps=steps,
            result=result,
        )
        log_activity(token, "module_jobs", "automate_completed", topic_or_context=req_data["topic"], slug=slug, payload=result)
    except Exception as exc:
        err_msg = getattr(exc, "detail", None) or str(exc) or "Unexpected step failure"
        err_msg = str(err_msg)[:600]
        failed_idx = next((i for i, s in enumerate(steps) if s["status"] == "running"), 0)
        failed_key = steps[failed_idx]["key"]
        steps[failed_idx]["status"] = "failed"
        steps[failed_idx]["finished_at"] = _now_iso()
        steps[failed_idx]["detail"] = "Stopped with error"
        steps[failed_idx]["error"] = err_msg
        _log(failed_idx, f"FAILED: {err_msg}")
        for j in range(failed_idx + 1, len(steps)):
            steps[j]["status"] = "skipped"
            steps[j]["detail"] = f"Stopped — previous step ({steps[failed_idx]['label']}) failed"

        update_automation_job(
            job_id,
            slug=slug,
            status="failed",
            current_step=failed_key,
            failed_step=failed_key,
            error_message=err_msg,
            steps=steps,
            result=result,
        )
        if slug:
            upsert_project_state(
                token,
                slug=slug,
                title=req_data["topic"],
                status="working_on",
                last_module="module_jobs",
                last_action=f"failed_{failed_key}",
                meta={"failed_step": failed_key, "error": err_msg[:200]},
            )
        log_activity(
            token, "module_jobs", "automate_failed",
            topic_or_context=req_data["topic"], slug=slug,
            payload={"failed_step": failed_key, "error": err_msg},
        )
    finally:
        set_step_logger(None)


def start_background_job(token: str, req: AutomateJobReq) -> dict:
    tok = (token or "default").strip() or "default"
    topic = (req.topic or "").strip()
    if not topic:
        raise HTTPException(400, "Topic is required to start automation.")
    chosen_engine = normalize_render_engine(req.renderEngine or req.visual_mode)
    job = create_automation_job(
        tok,
        topic=topic,
        angle=req.angle,
        target_minutes=max(1, min(10, int(req.target_minutes or 2))),
        platform=req.platform,
        visual_mode=chosen_engine,
        voice=req.voice,
        steps=_initial_steps(),
    )
    req_data = {
        "topic": topic,
        "angle": req.angle,
        "content": req.content,
        "target_minutes": job["target_minutes"],
        "platform": req.platform,
        "render_engine": chosen_engine,
        "visual_mode": chosen_engine,
        "theme": req.theme,
        "quality": req.quality,
        "voice": req.voice,
    }
    t = threading.Thread(target=_run_pipeline_job, args=(job["id"], tok, req_data), daemon=True)
    t.start()
    return job


@router.post("/api/jobs/automate")
def queue_automate_job(req: AutomateJobReq, x_user_token: Optional[str] = Header(default="default")):
    """Queue a full 8-stage video automation run in the background and return immediately."""
    job = start_background_job(x_user_token or "default", req)
    log_activity(x_user_token, "module_jobs", "automate_queued", topic_or_context=job["topic"], payload={"job_id": job["id"]})
    return {"ok": True, "job": job}


@router.get("/api/jobs")
def get_jobs(x_user_token: Optional[str] = Header(default="default")):
    jobs = list_automation_jobs(x_user_token or "default", limit=30)
    active_count = sum(1 for j in jobs if j.get("status") in ("queued", "running"))
    return {"jobs": jobs, "active_count": active_count}


@router.get("/api/jobs/{job_id}")
def get_single_job(job_id: int, x_user_token: Optional[str] = Header(default="default")):
    job = get_automation_job(x_user_token or "default", job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@router.post("/api/jobs/{job_id}/retry")
def retry_job(job_id: int, x_user_token: Optional[str] = Header(default="default")):
    old = get_automation_job(x_user_token or "default", job_id)
    if not old:
        raise HTTPException(404, "Job not found")
    job = start_background_job(
        x_user_token or "default",
        AutomateJobReq(
            topic=old["topic"],
            angle=old.get("angle") or "Visual architecture walkthrough",
            target_minutes=old.get("target_minutes") or 2,
            platform=old.get("platform") or "both",
            visual_mode=old.get("visual_mode") or "threejs_3d",
            voice=old.get("voice") or "en-US-AndrewNeural",
        ),
    )
    return {"ok": True, "job": job}
