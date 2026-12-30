"""Background Pipeline Runner & Step-by-Step Job Monitor (8-Stage Automation Queue)."""
import json
import os
import shutil
import threading
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from core.cancel_registry import TaskCancelledError, cancel_task, clear_task, raise_if_cancelled, register_task, set_current_task
from core.cleanup import cleanup_project_intermediates
from core.config import AUTOMATED_DIR, PROJECTS_DIR, slugify
from core.db import (
    create_automation_job,
    get_automation_job,
    get_channel_project,
    get_creator_angle,
    get_recent_scripts,
    link_video_to_channel_project,
    list_automation_jobs,
    log_activity,
    set_step_logger,
    update_automation_job,
    upsert_project_state,
)
from core.schemas import CreatorAngle, FixerReq, GenerateVisualsReq, RenderReq, ScriptReq, VoiceReq
from engines import normalize_render_engine
from scripts_and_prompts.script_generator import module3_script
from visual_engines.scene_visuals import module4_generate
from voiceover.tts_sync import module5_voiceover
from visual_engines.video_renderer import module6_render
from critic_and_fixer.video_critic import evaluate_ypp_readiness, module7_critic
from critic_and_fixer.prompt_fixer import module7_fixer
from packaging_and_publish.seo_and_title import VideoSuggestReq, suggest_video_metadata
from packaging_and_publish.thumbnail_generator import ThumbnailGenReq, generate_3_thumbnails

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
    angle: str = "Visual architecture walkthrough"
    target_minutes: int = 2
    target_slides: Optional[int] = None
    platform: str = "both"
    renderEngine: Optional[str] = None
    visual_mode: str = "hyperframes"
    voice: str = "en-US-AndrewNeural"
    language: str = "en"  # en | hi | hinglish
    preseeded_slug: Optional[str] = None
    preserve_existing_audio: bool = False
    template_id: Optional[str] = None
    story_mode: Optional[str] = None
    audio_mode: Optional[str] = None  # narration | music_only | native_audio
    fal_model: str = "veo3/fast"
    channel_project_id: Optional[int] = None
    reference_thumbnail_url: str = ""
    creator_angle: Optional[CreatorAngle] = None


class RetryJobReq(BaseModel):
    from_step: Optional[str] = None
    resume: bool = True


class FixPipelineReq(BaseModel):
    slug: str
    title: str = ""
    issues: list = []
    planned_fixes: list = []
    custom_prompt: str = ""
    add_bgm_sfx: Optional[bool] = None
    add_branding: Optional[bool] = None
    remove_blank_frames: bool = True
    rebuild_blueprint: bool = False


_STAGE_KEYS = [k for k, _ in PIPELINE_STAGES]


def _stage_index(step_key: Optional[str]) -> int:
    if not step_key:
        return 0
    key = str(step_key).strip().lower()
    if key in _STAGE_KEYS:
        return _STAGE_KEYS.index(key)
    raise HTTPException(400, f"Invalid pipeline step '{step_key}'. Valid steps: {', '.join(_STAGE_KEYS)}")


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


def _merge_resume_steps(old_steps: list, start_idx: int) -> list:
    """Keep completed steps before start_idx intact and reset start_idx..end to pending."""
    merged = _initial_steps()
    by_key = {str(s.get("key") or ""): s for s in (old_steps or []) if isinstance(s, dict)}
    for idx in range(len(merged)):
        key = merged[idx]["key"]
        if idx < start_idx and key in by_key and by_key[key].get("status") == "done":
            prev = by_key[key]
            merged[idx] = {
                "key": key,
                "label": merged[idx]["label"],
                "status": "done",
                "detail": prev.get("detail") or "Completed",
                "error": "",
                "logs": list(prev.get("logs") or []),
                "trace": dict(prev.get("trace") or {}),
                "started_at": prev.get("started_at") or "",
                "finished_at": prev.get("finished_at") or "",
            }
        else:
            merged[idx]["detail"] = "Queued for retry"
    return merged


def _run_pipeline_job(job_id: int, token: str, req_data: dict, resume_state: Optional[dict] = None) -> None:
    import os
    from core.config import ffprobe_duration
    from core.db import get_user_keys, recover_project_plan
    from core.media_accel import detect_video_encoder

    start_idx = int((resume_state or {}).get("start_idx") or 0)
    qa_fix_mode = bool((resume_state or {}).get("qa_fix_mode"))
    steps = _merge_resume_steps((resume_state or {}).get("steps") or [], start_idx) if resume_state else _initial_steps()
    slug = str((resume_state or {}).get("slug") or "").strip()
    result: dict = dict((resume_state or {}).get("result") or {})
    plan = None
    active_idx = [start_idx]

    if start_idx > 0:
        if slug:
            plan = recover_project_plan(slug, token, PROJECTS_DIR)
        if not plan and slug and not qa_fix_mode:
            scenes_prev = ((steps[0].get("trace") or {}).get("scenes_preview")) or []
            if scenes_prev:
                plan = {
                    "slug": slug,
                    "topic": req_data["topic"],
                    "scenes": [
                        {
                            "id": i + 1,
                            "clip": s.get("clip") or f"{i + 1}.mp4",
                            "scene_title": s.get("title") or f"Scene {i + 1}",
                            "narration": s.get("narration") or "",
                            "visual_prompt": s.get("visual_prompt") or "",
                        }
                        for i, s in enumerate(scenes_prev)
                    ],
                }
        if not slug or (not plan and not qa_fix_mode):
            # Cannot safely resume mid-pipeline without project slug & plan; fall back to step 0
            start_idx = 0
            steps = _initial_steps()
            result = {}
            slug = ""
            active_idx[0] = 0
        else:
            result["slug"] = slug
            result["scene_count"] = len((plan or {}).get("scenes") or []) or result.get("scene_count") or 0
            steps[start_idx].setdefault("logs", []).append(
                f"[{_hms()}] ↻ {'Starting QA Fixer automation' if qa_fix_mode else 'Resuming pipeline'} from step '{PIPELINE_STAGES[start_idx][0]}'"
            )

    def _log(idx: int, msg: str) -> None:
        steps[idx].setdefault("logs", []).append(f"[{_hms()}] {msg}")

    def _sync(active_key: str, job_status: str = "running") -> None:
        # Organize completed automated deliverables into output/automated/<slug>/ and prune heavy staging files
        if slug:
            pdir = os.path.join(PROJECTS_DIR, slug)
            if os.path.isdir(pdir):
                cleanup_project_intermediates(pdir, keep_audio_mp3=True, keep_script_files=True)
                auto_dir = os.path.join(AUTOMATED_DIR, slug)
                os.makedirs(auto_dir, exist_ok=True)
                for fn in os.listdir(pdir):
                    if fn.endswith((".mp4", ".json", ".txt", ".srt", ".vtt")) and not fn.startswith("_"):
                        src_f = os.path.join(pdir, fn)
                        if os.path.isfile(src_f):
                            shutil.copy2(src_f, os.path.join(auto_dir, fn))
                tdir = os.path.join(pdir, "thumbnails")
                if os.path.isdir(tdir):
                    shutil.copytree(tdir, os.path.join(auto_dir, "thumbnails"), dirs_exist_ok=True)
                result["automated_dir"] = f"/automated/{slug}"

        update_automation_job(
            job_id,
            slug=slug,
            status=job_status,
            current_step=active_key,
            steps=steps,
            result=result,
        )

    def _stream_log(msg: str) -> None:
        raise_if_cancelled(f"job:{job_id}")
        i = active_idx[0]
        _log(i, msg)
        _sync(steps[i]["key"], "running")

    def _mark(idx: int, st: str, detail: str = "", log_line: str = "", error: str = "") -> None:
        raise_if_cancelled(f"job:{job_id}")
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

    task_key = f"job:{job_id}"
    register_task(task_key)
    set_current_task(task_key)
    set_step_logger(_stream_log)
    try:
        ukeys = get_user_keys(token)
        llm_route = (
            f"Local-First Ollama ({ukeys.get('ollama_model') or 'qwen2.5:7b'}) → Gemini 2.5 Flash fallback"
            if ukeys.get("local_first_mode", True)
            else f"Cloud-First Gemini 2.5 Flash → Ollama ({ukeys.get('ollama_model') or 'qwen2.5:7b'})"
        )

        eng_mode = req_data.get("render_engine") or req_data["visual_mode"]
        plat = (req_data.get("platform") or "both").lower()
        target_ar = "16:9" if plat == "youtube" else ("9:16" if plat == "reel" else "both")
        vis_ar = "9:16" if target_ar == "9:16" else "16:9"

        # STEP 1: Script & Prompts (or use pre-seeded exact script/scenes from Video Analyzer)
        if start_idx <= 0:
            if req_data.get("preseeded_slug"):
                slug = str(req_data["preseeded_slug"]).strip()
                plan = recover_project_plan(slug, token, PROJECTS_DIR)
                if not plan or not plan.get("scenes"):
                    raise RuntimeError(f"Pre-seeded script plan not found for '{slug}'.")
                result["slug"] = slug
                result["scene_count"] = len(plan.get("scenes") or [])
                ret_score = (plan.get("retention") or {}).get("overall_retention_score")
                _mark(0, "running", "Using analyzed blueprint script & diagram scenes...", f"Loaded pre-seeded plan.json -> projects/{slug}/plan.json")
                _sync("script", "running")
                for sc in (plan.get("scenes") or [])[:6]:
                    _log(0, f"  {sc.get('clip')}: \"{sc.get('scene_title') or 'Scene'}\" — {(sc.get('narration') or '')[:90]}")
                steps[0]["trace"] = {
                    "llm_routing": "Video Analyzer Recreation Blueprint",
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
                _mark(0, "done", f"Loaded {result['scene_count']} analyzed scenes")
            else:
                _mark(0, "running", "Synthesizing script & retention check...", f"Routing: {llm_route}")
                _log(0, f"Topic: '{req_data['topic']}' • Angle: '{req_data['angle']}' • Target: {req_data['target_minutes']} min (~{req_data['target_minutes']*6} × 10s scenes)")
                _sync("script", "running")
                plan = module3_script(
                    ScriptReq(
                        context=req_data["angle"],
                        topic=req_data["topic"],
                        gap_angle=req_data["angle"],
                        target_minutes=req_data["target_minutes"],
                        target_slides=req_data.get("target_slides"),
                        template_id=req_data.get("template_id"),
                        story_mode=req_data.get("story_mode"),
                        language=req_data.get("language") or "en",
                        channel_project_id=req_data.get("channel_project_id"),
                        engine=eng_mode,
                        aspect_ratio=vis_ar,
                        camera_fov=req_data.get("camera_fov"),
                        voice=req_data.get("voice"),
                        voice_style=req_data.get("angle"),
                        creator_angle=CreatorAngle(**req_data["creator_angle"]) if isinstance(req_data.get("creator_angle"), dict) else req_data.get("creator_angle"),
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
        if start_idx <= 1:
            vis_mode = "hyperframes_unified" if eng_mode == "hyperframes" else ("remotion_unified" if eng_mode == "remotion" else eng_mode)
            _mark(1, "running", f"Preparing {result['scene_count']} beats ({eng_mode})...", f"Visual engine selected: {eng_mode} ({vis_ar})")
            if eng_mode in ("hyperframes", "remotion"):
                _log(1, f"Preparing {result['scene_count']} {eng_mode} storyboard beats for audio-first unified render...")
            else:
                _log(1, f"Rendering {result['scene_count']} scenes via {eng_mode}...")
            _sync("visuals", "running")
            vis = module4_generate(
                GenerateVisualsReq(
                    slug=slug,
                    renderEngine=eng_mode,
                    aspectRatio=vis_ar,
                    mode=vis_mode,
                    fal_model=req_data.get("fal_model") or "veo3/fast",
                ),
                x_user_token=token,
            )
            clips = vis.get("clips") or []
            for c in clips[:12]:
                _log(1, f"Saved {c.get('filename')} ({c.get('duration')}s) -> {c.get('url')}")
            steps[1]["trace"] = {
                "engine": vis.get("renderEngine", vis.get("mode", eng_mode)),
                "clips": clips,
            }
            _mark(1, "done", f"Prepared {len(clips)} beats ({vis.get('renderEngine', eng_mode)})" if eng_mode in ("hyperframes", "remotion") else f"Saved {len(clips)} clips ({vis.get('renderEngine', eng_mode)})")

        # STEP 3: Voiceover Sync (or music_only / native_audio / preserve extracted reference audio tracks)
        eff_audio_mode = (req_data.get("audio_mode") or (plan or {}).get("audio_mode") or "narration").strip().lower()
        if start_idx <= 2:
            segs = []
            audio_dir = os.path.join(PROJECTS_DIR, slug, "audio")
            all_preserved = bool(
                req_data.get("preserve_existing_audio")
                and all(os.path.exists(os.path.join(audio_dir, f"seg_{i}.mp3")) for i in range(len((plan or {}).get("scenes") or [])))
            )
            if eff_audio_mode in ("music_only", "native_audio"):
                steps[2]["trace"] = {"audio_mode": eff_audio_mode, "skipped_tts": True}
                _mark(2, "done", f"Skipped TTS ({eff_audio_mode} mode)", f"Audio mode '{eff_audio_mode}' active — skipping Edge-TTS narration")
            elif all_preserved:
                _mark(2, "running", "Using extracted reference audio tracks...", "Preserving reference audio segments matched to each scene")
                _sync("voiceover", "running")
                for idx, sc in enumerate((plan or {}).get("scenes") or []):
                    mp3_p = os.path.join(audio_dir, f"seg_{idx}.mp3")
                    adur = round(ffprobe_duration(mp3_p), 2)
                    segs.append({"clip": sc.get("clip", f"{idx + 1}.mp3"), "audio_duration": adur, "clip_duration": adur + 0.5, "fits_window": True, "audio_url": f"/projects/{slug}/audio/seg_{idx}.mp3"})
                steps[2]["trace"] = {"voice": "reference_audio", "segments": segs}
                _mark(2, "done", f"Preserved {len(segs)} reference audio tracks")
            else:
                _mark(2, "running", f"Synthesizing Edge-TTS ({req_data['voice']})...", f"TTS Engine: edge-tts ({req_data['voice']}) + Spoken-Only Pronunciation Lexicon")
                _sync("voiceover", "running")
                vo = module5_voiceover(
                    VoiceReq(slug=slug, voice=req_data["voice"], scenes=(plan or {}).get("scenes") or []),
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
        if start_idx <= 3:
            enc_info = detect_video_encoder()
            render_audio_desc = f"{eng_mode} 2D unified engine • audio-first timing.json • -16 LUFS loudnorm" if eng_mode in ("hyperframes", "remotion") else f"Engine: {eng_mode} ({target_ar}) • Audio: -14 LUFS loudnorm + BGM ducking"
            _mark(3, "running", f"Rendering {target_ar} MP4 ({eng_mode})...", render_audio_desc)
            _sync("render", "running")
            ren = module6_render(
                RenderReq(
                    slug=slug,
                    renderEngine=eng_mode,
                    aspectRatio=target_ar,
                    audio_mode=eff_audio_mode,
                    master_audio=True,
                    use_bgm=True,
                ),
                x_user_token=token,
            )
            result["video_16x9"] = ren.get("video_16x9", "")
            result["video_9x16"] = ren.get("video_9x16", "")
            result["video_review"] = ren.get("video_review") or {}
            _log(3, f"Saved 16:9 YouTube -> {result['video_16x9']} (duration: {ren.get('duration')}s)")
            _log(3, f"Saved 9:16 Reels -> {result['video_9x16']}")
            vr = result["video_review"]
            if vr:
                _log(3, f"Visual Review: score={vr.get('score')}/100, avg_scene={vr.get('avg_seconds_per_scene')}s, diversity={vr.get('visual_diversity_pct')}%")
                for iss in (vr.get("issues") or []):
                    _log(3, f"  ⚠ Review flag: {iss}")
            steps[3]["trace"] = {
                "encoder": enc_info,
                "audio_mastered": ren.get("audio_mastered"),
                "bgm_ducked": ren.get("bgm_ducked"),
                "video_16x9": result["video_16x9"],
                "video_9x16": result["video_9x16"],
            }
            _mark(3, "done", f"Saved {target_ar} ({ren.get('duration', '')}s)")

        # STEP 5: Critic QA (list out all issues)
        if start_idx <= 4:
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
        if start_idx <= 5:
            critic_data = result.get("critic") or steps[4].get("trace") or {}
            c_issues = critic_data.get("issues") or []
            c_fixes = critic_data.get("planned_fixes") or []
            fx_opts = dict((resume_state or {}).get("fixer_opts") or {})
            has_custom_fx = bool(
                (fx_opts.get("custom_prompt") or "").strip()
                or fx_opts.get("add_bgm_sfx")
                or fx_opts.get("add_branding")
                or fx_opts.get("rebuild_blueprint")
            )
            if c_issues or has_custom_fx:
                _mark(5, "running", f"Applying {max(1, len(c_fixes))} QA fix(es)...", f"Executing LLM/FFmpeg Fixer patch ({len(c_issues)} issue(s), custom prompt: {bool((fx_opts.get('custom_prompt') or '').strip())})")
                _sync("fixer", "running")
                fx = module7_fixer(
                    FixerReq(
                        slug=slug,
                        issues=c_issues,
                        custom_prompt=str(fx_opts.get("custom_prompt") or ""),
                        add_bgm_sfx=fx_opts.get("add_bgm_sfx"),
                        add_branding=fx_opts.get("add_branding") if fx_opts.get("add_branding") is not None else True,
                        remove_blank_frames=bool(fx_opts.get("remove_blank_frames", True)),
                        rebuild_blueprint=bool(fx_opts.get("rebuild_blueprint", False)),
                    ),
                    x_user_token=token,
                )
                result["video_fixed"] = fx.get("video_url", "")
                fx_ren = fx.get("rendered") or {}
                if fx_ren.get("video_16x9"):
                    result["video_16x9"] = fx_ren["video_16x9"]
                if fx_ren.get("video_9x16"):
                    result["video_9x16"] = fx_ren["video_9x16"]
                _log(5, f"Patched & saved updated video -> {result['video_fixed'] or result['video_16x9']}")
                steps[5]["trace"] = {"planned_fixes": c_fixes or fx.get("actions_fixed") or [], "video_fixed": result["video_fixed"]}
                _mark(5, "done", f"Applied {max(1, len(c_fixes))} fix(es) & updated render")
            else:
                steps[5]["trace"] = {"skipped_reason": "Critic passed all 4 levels with 0 issues"}
                _mark(5, "done", "Clean QA — no fixes needed", "Critic passed all 4 levels; skipped redundant re-encode")

        # YPP-Safety Gate check after script/QA checks and before packaging/SEO/thumbnails
        if start_idx <= 6 and not (resume_state or {}).get("qa_fix_mode"):
            script_beats = list((plan or {}).get("scenes") or [])
            if not script_beats and slug:
                plan_fp = os.path.join(PROJECTS_DIR, slug, "plan.json")
                if os.path.exists(plan_fp):
                    try:
                        with open(plan_fp, encoding="utf-8") as pf:
                            loaded_plan = json.load(pf)
                            plan = loaded_plan
                            script_beats = list(loaded_plan.get("scenes") or [])
                    except Exception:
                        pass
            if not script_beats:
                preview_scenes = (steps[0].get("trace") or {}).get("scenes_preview") or []
                script_beats = [{"scene_title": s.get("title") or "", "narration": s.get("narration") or ""} for s in preview_scenes if isinstance(s, dict)]

            eff_creator_angle = (
                req_data.get("creator_angle")
                or (plan or {}).get("creator_angle")
                or (get_creator_angle(token, slug) if slug else None)
            )
            recent_scripts = get_recent_scripts(token, limit=30, exclude_slug=slug or "")
            ypp_res = evaluate_ypp_readiness(
                slug or slugify(req_data["topic"]),
                script_beats,
                eff_creator_angle,
                recent_scripts,
                token=token,
            )
            result["ypp_gate"] = ypp_res
            log_idx = 5 if start_idx <= 5 else 4
            _log(log_idx, f"YPP-Safety Gate: {ypp_res.get('verdict')} ({ypp_res.get('readiness_score')}/100)")
            for reason in (ypp_res.get("reasons") or [])[:5]:
                _log(log_idx, f"  • {reason}")

            if ypp_res.get("verdict") != "PASS":
                _log(log_idx, "  ℹ Advisory YPP Originality check flagged issues above (non-blocking — continuing to SEO & Thumbnails).")
                if slug:
                    upsert_project_state(
                        token,
                        slug=slug,
                        title=req_data["topic"],
                        status="working_on",
                        last_module="module_jobs",
                        last_action="ypp_gate_warning",
                        ypp_gate_result=ypp_res,
                    )
                log_activity(
                    token,
                    "module_jobs",
                    "ypp_gate_warning",
                    topic_or_context=req_data["topic"],
                    slug=slug,
                    payload=ypp_res,
                )

        # STEP 7: Title & SEO Suggester
        if start_idx <= 6:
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
        if start_idx <= 7:
            seo_data = result.get("seo") or steps[6].get("trace") or {}
            headline = seo_data.get("detected_topic") or req_data["topic"]
            _mark(7, "running", f"Generating 3 AI thumbnails ({vis_ar})...", "Engine cascade: Reference/Gemini/Pollinations → Pillow compositor")
            _sync("thumbnails", "running")
            th = generate_3_thumbnails(
                ThumbnailGenReq(
                    slug=slug,
                    headline=headline,
                    subtext="YOUTUBE SHORTS" if vis_ar == "9:16" else "SYSTEM DESIGN",
                    source="auto",
                    aspect_ratio=vis_ar,
                    reference_thumbnail_url=str(req_data.get("reference_thumbnail_url") or ""),
                ),
                x_user_token=token,
            )
            thumbs = th.get("thumbnails") or []
            result["thumbnails"] = thumbs
            for item in thumbs:
                _log(7, f"Saved {item.get('name')} ({item.get('engine')}) -> {item.get('url')}")
            steps[7]["trace"] = {"seed": th.get("seed"), "headline": th.get("headline"), "thumbnails": thumbs}
            _mark(7, "done", f"Saved {len(thumbs)} thumbnail options")

        # Organize completed automated deliverables into output/automated/<slug>/ (hardlinked to avoid duplicate bytes) and prune heavy staging files
        if slug:
            pdir = os.path.join(PROJECTS_DIR, slug)
            if os.path.isdir(pdir):
                cleanup_project_intermediates(pdir, keep_audio_mp3=True, keep_script_files=True)
                auto_dir = os.path.join(AUTOMATED_DIR, slug)
                os.makedirs(auto_dir, exist_ok=True)
                for fn in os.listdir(pdir):
                    if fn.endswith((".mp4", ".json", ".txt", ".srt", ".vtt")) and not fn.startswith("_"):
                        src_f = os.path.join(pdir, fn)
                        dst_f = os.path.join(auto_dir, fn)
                        if os.path.isfile(src_f):
                            if os.path.exists(dst_f):
                                os.remove(dst_f)
                            try:
                                os.link(src_f, dst_f)
                            except OSError:
                                shutil.copy2(src_f, dst_f)
                tdir = os.path.join(pdir, "thumbnails")
                if os.path.isdir(tdir):
                    shutil.copytree(tdir, os.path.join(auto_dir, "thumbnails"), dirs_exist_ok=True)
                result["automated_dir"] = f"/automated/{slug}"

        update_automation_job(
            job_id,
            slug=slug,
            status="completed",
            current_step="completed",
            failed_step="",
            error_message="",
            steps=steps,
            result=result,
        )
        if req_data.get("channel_project_id") and slug:
            fin_url = result.get("video_fixed") or result.get("video_youtube") or result.get("video_reels") or ""
            link_video_to_channel_project(
                token,
                int(req_data["channel_project_id"]),
                slug,
                title=req_data["topic"],
                video_url=fin_url,
                engine=eng_mode,
                settings={
                    "aspect_ratio": vis_ar,
                    "engine": eng_mode,
                    "template_id": req_data.get("template_id"),
                    "camera_fov": req_data.get("camera_fov") or "",
                    "story_mode": req_data.get("story_mode") or "tech",
                    "voice": req_data.get("voice") or "",
                    "voice_style": req_data.get("angle") or "",
                },
            )
        log_activity(token, "module_jobs", "automate_completed", topic_or_context=req_data["topic"], slug=slug, payload=result)
    except TaskCancelledError:
        stopped_idx = next((i for i, s in enumerate(steps) if s["status"] == "running"), 0)
        stopped_key = steps[stopped_idx]["key"]
        steps[stopped_idx]["status"] = "skipped"
        steps[stopped_idx]["finished_at"] = _now_iso()
        steps[stopped_idx]["detail"] = "Stopped by user"
        _log(stopped_idx, "⏹ Run stopped by user.")
        for j in range(stopped_idx + 1, len(steps)):
            steps[j]["status"] = "skipped"
            steps[j]["detail"] = "Cancelled"
        if slug:
            cleanup_project_intermediates(os.path.join(PROJECTS_DIR, slug), keep_audio_mp3=True, keep_script_files=True)
        update_automation_job(
            job_id,
            slug=slug,
            status="cancelled",
            current_step=stopped_key,
            failed_step=stopped_key,
            error_message="Stopped by user",
            steps=steps,
            result=result,
        )
        log_activity(token, "module_jobs", "automate_cancelled", topic_or_context=req_data["topic"], slug=slug, payload={"stopped_step": stopped_key})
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

        # Organize completed automated deliverables into output/automated/<slug>/ and prune heavy staging files
        if slug:
            pdir = os.path.join(PROJECTS_DIR, slug)
            if os.path.isdir(pdir):
                cleanup_project_intermediates(pdir, keep_audio_mp3=True, keep_script_files=True)
                auto_dir = os.path.join(AUTOMATED_DIR, slug)
                os.makedirs(auto_dir, exist_ok=True)
                for fn in os.listdir(pdir):
                    if fn.endswith((".mp4", ".json", ".txt", ".srt", ".vtt")) and not fn.startswith("_"):
                        src_f = os.path.join(pdir, fn)
                        if os.path.isfile(src_f):
                            shutil.copy2(src_f, os.path.join(auto_dir, fn))
                tdir = os.path.join(pdir, "thumbnails")
                if os.path.isdir(tdir):
                    shutil.copytree(tdir, os.path.join(auto_dir, "thumbnails"), dirs_exist_ok=True)
                result["automated_dir"] = f"/automated/{slug}"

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
        set_current_task(None)
        clear_task(task_key)


def start_background_job(token: str, req: AutomateJobReq) -> dict:
    tok = (token or "default").strip() or "default"
    topic = (req.topic or "").strip()
    if not topic:
        raise HTTPException(400, "Topic is required to start automation.")
    cp_defaults = {}
    if getattr(req, "channel_project_id", None):
        cp = get_channel_project(tok, int(req.channel_project_id))
        cp_defaults = (cp or {}).get("defaults") or {}
    raw_eng = req.renderEngine or req.visual_mode
    if (not raw_eng or raw_eng == "hyperframes") and cp_defaults.get("engine") and not req.renderEngine:
        raw_eng = cp_defaults.get("engine")
    chosen_engine = normalize_render_engine(raw_eng)
    eff_angle = req.angle if req.angle != "Visual architecture walkthrough" else (cp_defaults.get("default_hook") or req.angle)
    eff_tpl = req.template_id or cp_defaults.get("template_id")
    eff_story = req.story_mode or cp_defaults.get("story_mode")
    raw_lang = str(getattr(req, "language", None) or cp_defaults.get("language") or "en").strip().lower()
    if raw_lang in ("hinglish", "mixed", "hi-en", "hi_en"):
        eff_lang = "hinglish"
    elif raw_lang in ("hi", "hindi", "hi-in") or raw_lang.startswith("hi"):
        eff_lang = "hi"
    else:
        eff_lang = "en"
    eff_voice = req.voice if req.voice != "en-US-AndrewNeural" else (cp_defaults.get("voice") or req.voice)
    if eff_voice == "en-US-AndrewNeural":
        if eff_lang == "hi":
            eff_voice = "hi-IN-SwaraNeural"
        elif eff_lang == "hinglish":
            eff_voice = "en-IN-PrabhatNeural"
    job = create_automation_job(
        tok,
        topic=topic,
        angle=eff_angle,
        target_minutes=max(1, min(10, int(req.target_minutes or cp_defaults.get("target_minutes") or 2))),
        platform=req.platform,
        visual_mode=chosen_engine,
        voice=eff_voice,
        steps=_initial_steps(),
    )
    req_data = {
        "topic": topic,
        "angle": eff_angle,
        "target_minutes": job["target_minutes"],
        "target_slides": getattr(req, "target_slides", None),
        "platform": req.platform,
        "render_engine": chosen_engine,
        "visual_mode": chosen_engine,
        "voice": eff_voice,
        "language": eff_lang,
        "preseeded_slug": req.preseeded_slug,
        "preserve_existing_audio": bool(req.preserve_existing_audio),
        "template_id": eff_tpl,
        "story_mode": eff_story,
        "camera_fov": cp_defaults.get("camera_fov") or "",
        "audio_mode": req.audio_mode,
        "fal_model": req.fal_model or "veo3/fast",
        "channel_project_id": getattr(req, "channel_project_id", None),
        "reference_thumbnail_url": getattr(req, "reference_thumbnail_url", "") or "",
        "creator_angle": req.creator_angle.model_dump() if getattr(req, "creator_angle", None) else None,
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


@router.post("/api/jobs/fix_video")
def queue_qa_fix_job(req: FixPipelineReq, x_user_token: Optional[str] = Header(default="default")):
    """Send an inspected/uploaded video directly from Critic & Prompt Fixer into the Pipeline runner."""
    tok = (x_user_token or "default").strip() or "default"
    slug = (req.slug or "").strip()
    if not slug:
        raise HTTPException(400, "slug is required to send video to automation pipeline.")

    label = (req.title or slug).strip()
    steps = _initial_steps()
    for i in range(4):
        steps[i]["status"] = "skipped"
        steps[i]["detail"] = "Uploaded video provided for QA Fixer"

    has_pre_critic = bool(req.issues or req.planned_fixes)
    if has_pre_critic:
        steps[4]["status"] = "done"
        steps[4]["detail"] = f"Listed {len(req.issues)} issue(s) for Fixer"
        steps[4]["trace"] = {"passed": False, "issues": list(req.issues), "planned_fixes": list(req.planned_fixes)}
        start_idx = 5
    else:
        start_idx = 4

    job = create_automation_job(
        tok,
        topic=f"Fix: {label}",
        angle=(req.custom_prompt or "Critic & Prompt Fixer automation")[:160],
        target_minutes=2,
        platform="youtube",
        visual_mode="hyperframes",
        voice="en-US-AndrewNeural",
        steps=steps,
    )
    req_data = {
        "topic": label,
        "angle": (req.custom_prompt or "Critic & Prompt Fixer automation")[:160],
        "target_minutes": 2,
        "platform": "youtube",
        "render_engine": "hyperframes",
        "visual_mode": "hyperframes",
        "voice": "en-US-AndrewNeural",
    }
    resume_state = {
        "start_idx": start_idx,
        "slug": slug,
        "qa_fix_mode": True,
        "steps": steps,
        "result": {
            "slug": slug,
            "critic": steps[4].get("trace") or {},
        },
        "fixer_opts": {
            "custom_prompt": req.custom_prompt,
            "add_bgm_sfx": req.add_bgm_sfx,
            "add_branding": req.add_branding,
            "remove_blank_frames": req.remove_blank_frames,
            "rebuild_blueprint": req.rebuild_blueprint,
        },
    }
    t = threading.Thread(target=_run_pipeline_job, args=(job["id"], tok, req_data, resume_state), daemon=True)
    t.start()
    log_activity(tok, "module_jobs", "qa_fix_queued", topic_or_context=label, slug=slug, payload={"job_id": job["id"]})
    return {"ok": True, "job": job}


@router.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: int, x_user_token: Optional[str] = Header(default="default")):
    """Stop a queued or running background automation job immediately."""
    tok = x_user_token or "default"
    job = get_automation_job(tok, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    cancel_task(f"job:{job_id}")
    if job.get("status") in ("queued", "running"):
        steps = list(job.get("steps") or [])
        cur_step = job.get("current_step") or "script"
        for st in steps:
            if st.get("status") == "running":
                st["status"] = "skipped"
                st["detail"] = "Stopped by user"
                st["finished_at"] = _now_iso()
            elif st.get("status") == "pending":
                st["status"] = "skipped"
                st["detail"] = "Cancelled"
        job_slug = job.get("slug") or ""
        if job_slug:
            cleanup_project_intermediates(os.path.join(PROJECTS_DIR, job_slug), keep_audio_mp3=True, keep_script_files=True)
        update_automation_job(
            job_id,
            slug=job_slug,
            status="cancelled",
            current_step=cur_step,
            failed_step=cur_step,
            error_message="Stopped by user",
            steps=steps,
            result=job.get("result") or {},
        )
    log_activity(tok, "module_jobs", "automate_cancelled", topic_or_context=job.get("topic") or "", slug=job.get("slug") or "", payload={"job_id": job_id})
    return {"ok": True, "job_id": job_id, "status": "cancelled"}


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
def retry_job(job_id: int, req: Optional[RetryJobReq] = None, x_user_token: Optional[str] = Header(default="default")):
    tok = (x_user_token or "default").strip() or "default"
    old = get_automation_job(tok, job_id)
    if not old:
        raise HTTPException(404, "Job not found")
    if old.get("status") in ("running", "queued"):
        raise HTTPException(409, "Job is already running or queued.")

    resume = True if req is None else bool(req.resume)
    if not resume:
        job = start_background_job(
            tok,
            AutomateJobReq(
                topic=old["topic"],
                angle=old.get("angle") or "Visual architecture walkthrough",
                target_minutes=old.get("target_minutes") or 2,
                platform=old.get("platform") or "both",
                visual_mode=old.get("visual_mode") or "hyperframes",
                voice=old.get("voice") or "en-US-AndrewNeural",
            ),
        )
        return {"ok": True, "resumed_from": "script", "in_place": False, "job": job}

    explicit_step = (req.from_step or "").strip().lower() if req else ""
    if explicit_step:
        start_idx = _stage_index(explicit_step)
        target_step = _STAGE_KEYS[start_idx]
    elif (old.get("failed_step") or "").strip().lower() == "ypp_gate":
        target_step = "seo"
        start_idx = _STAGE_KEYS.index("seo")
    elif (old.get("failed_step") or "").strip().lower() in _STAGE_KEYS:
        target_step = old["failed_step"].strip().lower()
        start_idx = _STAGE_KEYS.index(target_step)
    else:
        first_incomplete = next((s.get("key") for s in (old.get("steps") or []) if s.get("status") != "done" and s.get("key") in _STAGE_KEYS), None)
        target_step = first_incomplete or "script"
        start_idx = _STAGE_KEYS.index(target_step)

    reset_steps = _merge_resume_steps(old.get("steps") or [], start_idx)
    chosen_engine = normalize_render_engine(old.get("visual_mode") or "hyperframes")
    updated = update_automation_job(
        job_id,
        slug=old.get("slug") or "",
        status="queued",
        current_step=target_step,
        failed_step="",
        error_message="",
        steps=reset_steps,
        result=old.get("result") or {},
    )
    req_data = {
        "topic": old["topic"],
        "angle": old.get("angle") or "Visual architecture walkthrough",
        "target_minutes": old.get("target_minutes") or 2,
        "platform": old.get("platform") or "both",
        "render_engine": chosen_engine,
        "visual_mode": chosen_engine,
        "voice": old.get("voice") or "en-US-AndrewNeural",
        "preseeded_slug": None,
        "preserve_existing_audio": False,
        "template_id": None,
    }
    resume_state = {
        "start_idx": start_idx,
        "slug": old.get("slug") or "",
        "steps": old.get("steps") or [],
        "result": old.get("result") or {},
    }
    t = threading.Thread(target=_run_pipeline_job, args=(job_id, tok, req_data, resume_state), daemon=True)
    t.start()
    log_activity(tok, "module_jobs", "automate_retried", topic_or_context=old["topic"], slug=old.get("slug") or "", payload={"job_id": job_id, "resumed_from": target_step})
    return {"ok": True, "resumed_from": target_step, "in_place": True, "job": updated or get_automation_job(tok, job_id)}
