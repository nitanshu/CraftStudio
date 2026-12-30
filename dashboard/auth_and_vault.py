"""Simple token entry, user activity history, PostgreSQL project states, and Dashboard endpoints."""
import json
import os
import re
import shutil
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel

from core.cancel_registry import cancel_task
from core.cleanup import prune_output_storage
from core.config import AUTOMATED_DIR, BASE_DIR, OUTPUT_DIR, PROJECTS_DIR, SIMPLE_VIDEOS_DIR, ffprobe_duration, load_history, save_history
from core.db import (
    delete_project_data,
    get_activities,
    get_activity_by_id,
    get_creator_angle,
    get_or_create_user,
    get_project_states,
    get_ypp_gate_result,
    list_automation_jobs,
    log_activity,
    save_creator_angle,
    upsert_project_state,
)
from core.schemas import CreatorAngle

router = APIRouter(tags=["auth_activities"])


def _extract_youtube_vid_id(url: str) -> str:
    """Extract canonical YouTube video ID from a watch, short, or embed URL."""
    u = (url or "").strip()
    m = re.search(r"(?:v=|youtu\.be/|/embed/|/shorts/)([A-Za-z0-9_-]{6,})", u)
    return m.group(1) if m else ""


class TokenReq(BaseModel):
    token: str
    display_name: str = ""


class ProjectStateReq(BaseModel):
    slug: str
    status: str  # next_to_work_on | working_on | qa_fixed | live
    title: str = ""
    video_url: str = ""
    youtube_url: str = ""
    creator_angle: Optional[CreatorAngle] = None


class SaveCreatorAngleReq(BaseModel):
    topic: str = ""
    creator_angle: Optional[CreatorAngle] = None
    my_take: str = ""
    real_failure_mode: str = ""
    when_not_to_use: str = ""
    sign_in_line: str = ""


class SaveScriptReq(BaseModel):
    topic: str = ""
    context: str = ""
    scenes: list


class DiscardProjectReq(BaseModel):
    slug: str = ""
    video_url: str = ""


def _build_project_snapshot(
    slug: str,
    fallback_plan: Optional[dict] = None,
    include_media_durations: bool = True,
    persist_fallback: bool = True,
) -> Optional[dict]:
    """Hydrate saved plan, transcript, voiceover audio segments, clips, and renders from disk + DB."""
    pdir = os.path.join(PROJECTS_DIR, slug)
    plan_path = os.path.join(pdir, "plan.json")
    plan = None
    mtime_ts = 0.0
    if os.path.exists(plan_path):
        try:
            with open(plan_path) as f:
                plan = json.load(f)
            mtime_ts = os.stat(plan_path).st_mtime
        except Exception:
            plan = None
    if not plan and fallback_plan:
        plan = dict(fallback_plan)
        if persist_fallback and plan.get("scenes"):
            os.makedirs(pdir, exist_ok=True)
            with open(plan_path, "w") as f:
                json.dump(plan, f, indent=2)
            mtime_ts = os.stat(plan_path).st_mtime
    if not plan:
        return None

    scenes = plan.get("scenes") or []
    plan["slug"] = slug
    full_transcript = "\n\n".join(
        f"Scene {idx + 1} ({s.get('scene_title') or s.get('clip') or f'Scene {idx + 1}'}):\n{s.get('narration', '')}"
        for idx, s in enumerate(scenes)
    ).strip()

    # Check persisted voiceover audio segments on disk
    adir = os.path.join(pdir, "audio")
    cdir = os.path.join(pdir, "clips")
    voice_segs = []
    saved_meta = {s.get("id", i + 1): s for i, s in enumerate(plan.get("voiceover_segments") or [])}
    for idx, sc in enumerate(scenes):
        raw_mp3 = os.path.join(adir, f"seg_{idx}.mp3")
        if os.path.exists(raw_mp3) and os.path.getsize(raw_mp3) > 0:
            prior = saved_meta.get(sc.get("id", idx + 1), {})
            clip_name = sc.get("clip") or f"{idx + 1}.mp4"
            clip_path = os.path.join(cdir, clip_name)
            try:
                adur = prior.get("audio_duration") or (round(ffprobe_duration(raw_mp3), 2) if include_media_durations else 0.0)
            except Exception:
                adur = 0.0
            try:
                if os.path.exists(clip_path):
                    cdur = round(ffprobe_duration(clip_path), 2) if include_media_durations else (prior.get("clip_duration") or 10.0)
                else:
                    cdur = prior.get("clip_duration") or 10.0
            except Exception:
                cdur = 10.0
            voice_segs.append({
                "id": sc.get("id", idx + 1),
                "clip": clip_name,
                "audio_url": f"/projects/{slug}/audio/seg_{idx}.mp3",
                "audio_duration": adur,
                "clip_duration": cdur,
                "fits_window": adur <= (cdur - 0.5) if adur else True,
            })

    existing_clips = []
    clip_items = []
    for idx, sc in enumerate(scenes):
        cname = sc.get("clip") or f"{idx + 1}.mp4"
        cpath = os.path.join(cdir, cname)
        if os.path.exists(cpath):
            existing_clips.append(cname)
            cdur = 0.0
            if include_media_durations:
                try:
                    cdur = round(ffprobe_duration(cpath), 2)
                except Exception:
                    cdur = 0.0
            sync_name = f"_preview_synced_{idx + 1}.mp4"
            sync_path = os.path.join(cdir, sync_name)
            clip_items.append({
                "filename": cname,
                "url": f"/projects/{slug}/clips/{cname}",
                "duration": cdur,
                "engine": sc.get("clips_engine") or plan.get("clips_engine") or "",
                "aspectRatio": sc.get("clips_aspect") or plan.get("clips_aspect") or "",
                "synced_preview_url": f"/projects/{slug}/clips/{sync_name}" if os.path.exists(sync_path) else "",
            })

    v16 = f"/projects/{slug}/{slug}_youtube_16x9.mp4" if os.path.exists(os.path.join(pdir, f"{slug}_youtube_16x9.mp4")) else ""
    v9 = f"/projects/{slug}/{slug}_reels_9x16.mp4" if os.path.exists(os.path.join(pdir, f"{slug}_reels_9x16.mp4")) else ""

    engine_renders = []
    if os.path.exists(pdir):
        for eng in ("hyperframes", "revideo", "inhouse_animated"):
            for ar, tag in (("16:9", "16x9"), ("9:16", "9x16")):
                full_f = f"{slug}_engine_{eng}_{tag}.mp4"
                if os.path.exists(os.path.join(pdir, full_f)):
                    engine_renders.append({"engine": eng, "aspectRatio": ar, "kind": "full", "url": f"/projects/{slug}/{full_f}"})
                prev_f = f"{slug}_preview_{eng}_{tag}.mp4"
                if os.path.exists(os.path.join(pdir, prev_f)):
                    engine_renders.append({"engine": eng, "aspectRatio": ar, "kind": "preview", "url": f"/projects/{slug}/{prev_f}"})

    raw_eng = str(plan.get("renderEngine") or plan.get("clips_engine") or "hyperframes").strip().lower()
    if raw_eng in ("threejs_3d", "three_webgl", "threejs", "webgl", "html", ""):
        norm_eng = "hyperframes"
    else:
        norm_eng = raw_eng

    inferred_mode = str(plan.get("story_mode") or "").strip().lower()
    if not inferred_mode:
        tid = str(plan.get("template_id") or "").strip().lower()
        if tid in ("paper_drawn_sketch", "instant_video_sketch_studio") or plan.get("visual_style") == "paper_sketch_2d":
            inferred_mode = "paper_sketch"
        elif tid == "kids_learning_math_abc" or plan.get("visual_style") == "kids_learning_2d":
            inferred_mode = "kids_learning"
        elif tid == "animated_character_reel" or plan.get("visual_style") == "animated_character_reel":
            inferred_mode = "animated_reel"
        else:
            inferred_mode = "tech"

    inferred_lang = str(plan.get("language") or "").strip().lower()
    if not inferred_lang:
        v_str = str(plan.get("voice") or "").lower()
        has_devanagari = any("\u0900" <= ch <= "\u097f" for sc in scenes for ch in str(sc.get("narration") or ""))
        inferred_lang = "hi" if (v_str.startswith("hi") or has_devanagari) else "en"
    else:
        inferred_lang = "hi" if inferred_lang.startswith("hi") else "en"

    if os.path.isdir(pdir):
        for fname in (f"{slug}_youtube_16x9.mp4", f"{slug}_reels_9x16.mp4", f"{slug}_youtube_16x9_fixed.mp4", f"{slug}_fixed.mp4"):
            fp = os.path.join(pdir, fname)
            if os.path.isfile(fp):
                try:
                    mtime_ts = max(mtime_ts, os.stat(fp).st_mtime)
                except Exception:
                    pass
    mtime = datetime.fromtimestamp(mtime_ts).astimezone().isoformat(timespec="seconds") if mtime_ts > 0 else ""

    return {
        "slug": slug,
        "topic": plan.get("topic") or slug.replace("_", " ").title(),
        "context": plan.get("context") or "",
        "scene_count": len(scenes),
        "target_minutes": int(plan.get("target_minutes") or 2),
        "story_mode": inferred_mode,
        "language": inferred_lang,
        "voice": plan.get("voice") or ("hi-IN-SwaraNeural" if inferred_lang == "hi" else "en-US-AndrewNeural"),
        "voiceover_count": len(voice_segs),
        "has_voiceover": len(voice_segs) > 0,
        "clips_count": len(existing_clips),
        "clips": clip_items,
        "scenes_generated": len(scenes) > 0 and len(existing_clips) >= len(scenes),
        "render_engine": norm_eng,
        "clips_engine": plan.get("clips_engine") or "",
        "clips_aspect": plan.get("clips_aspect") or "",
        "aspect_ratio": plan.get("aspectRatio") or "16:9",
        "full_transcript": full_transcript,
        "plan": plan,
        "creator_angle": plan.get("creator_angle") or get_creator_angle("default", slug) or None,
        "ypp_gate_result": get_ypp_gate_result("default", slug) or plan.get("ypp_gate_result") or None,
        "voiceover_segments": voice_segs,
        "video_16x9": v16,
        "video_9x16": v9,
        "engine_renders": engine_renders,
        "updated_at": mtime or "",
    }


def _collect_saved_scripts_items(tok: str, include_media_durations: bool = False) -> list[dict]:
    """Collect saved script snapshots across activities and project directories."""
    seen = {}
    # 1. Include projects from user's script activities first (most recent order)
    for act in get_activities(tok, limit=60, module="module3_script"):
        slug = (act.get("slug") or "").strip()
        if not slug or slug in seen:
            continue
        snap = _build_project_snapshot(
            slug,
            fallback_plan=act.get("payload") or {},
            include_media_durations=include_media_durations,
            persist_fallback=False,
        )
        if snap:
            if not snap["updated_at"]:
                snap["updated_at"] = act.get("created_at") or ""
            seen[slug] = snap

    # 2. Also discover any project folder on disk with plan.json
    if os.path.exists(PROJECTS_DIR):
        for entry in sorted(os.listdir(PROJECTS_DIR)):
            if entry in seen or entry.startswith(".") or entry in ("tools_output", "auto_captioner", "ratio_converter", "ai_voice"):
                continue
            pfile = os.path.join(PROJECTS_DIR, entry, "plan.json")
            if os.path.exists(pfile):
                snap = _build_project_snapshot(entry, include_media_durations=include_media_durations)
                if snap:
                    seen[entry] = snap

    items = list(seen.values())
    items.sort(key=lambda x: x.get("updated_at") or "", reverse=True)
    return items


@router.get("/api/projects/saved")
def list_saved_scripts(x_user_token: Optional[str] = Header(default="default")):
    """List every saved script & voiceover workspace across projects so work is never lost."""
    tok = (x_user_token or "default").strip() or "default"
    return {"items": _collect_saved_scripts_items(tok, include_media_durations=False)}


@router.get("/api/projects/{slug}/detail")
def get_project_detail(slug: str, x_user_token: Optional[str] = Header(default="default")):
    """Return full saved script, transcript, voiceover tracks, and clips to resume any project."""
    tok = (x_user_token or "default").strip() or "default"
    fallback = None
    for act in get_activities(tok, limit=50, module="module3_script"):
        if (act.get("slug") or "").strip() == slug:
            fallback = act.get("payload") or {}
            break
    snap = _build_project_snapshot(slug, fallback_plan=fallback)
    if not snap:
        raise HTTPException(404, f"Saved project '{slug}' not found")
    return snap


@router.post("/api/projects/{slug}/script")
def save_project_script(slug: str, req: SaveScriptReq, x_user_token: Optional[str] = Header(default="default")):
    """Persist edited script narration back to disk plan.json and user activity state."""
    pdir = os.path.join(PROJECTS_DIR, slug)
    os.makedirs(pdir, exist_ok=True)
    plan_path = os.path.join(pdir, "plan.json")
    plan = {}
    if os.path.exists(plan_path):
        try:
            with open(plan_path) as f:
                plan = json.load(f)
        except Exception:
            plan = {}
    if req.topic:
        plan["topic"] = req.topic
    if req.context:
        plan["context"] = req.context
    plan["slug"] = slug
    plan["scenes"] = req.scenes
    with open(plan_path, "w") as f:
        json.dump(plan, f, indent=2)
    upsert_project_state(
        x_user_token,
        slug=slug,
        title=plan.get("topic") or slug,
        status="working_on",
        last_module="module3_script",
        last_action="script_edited",
        meta={"scene_count": len(req.scenes)},
    )
    return _build_project_snapshot(slug, fallback_plan=plan)


@router.post("/api/auth/token")
def enter_with_token(req: TokenReq):
    tok = req.token.strip()
    if not tok:
        raise HTTPException(400, "Token is required")
    user = get_or_create_user(tok, req.display_name)
    recent = get_activities(tok, limit=10)
    return {"user": user, "recent_count": len(recent)}


@router.get("/api/projects/{slug}/creator-angle")
def get_project_creator_angle(slug: str, x_user_token: Optional[str] = Header(default="default")):
    """Retrieve persisted CreatorAngle JSONB for a project slug."""
    ca = get_creator_angle(x_user_token, slug)
    return {"ok": True, "slug": slug, "creator_angle": ca or {}}


@router.post("/api/projects/{slug}/creator-angle")
def save_project_creator_angle(slug: str, req: SaveCreatorAngleReq, x_user_token: Optional[str] = Header(default="default")):
    """Persist CreatorAngle before script generation."""
    if req.creator_angle is not None:
        ca_dict = req.creator_angle.model_dump()
    else:
        ca_dict = CreatorAngle(
            my_take=req.my_take,
            real_failure_mode=req.real_failure_mode,
            when_not_to_use=req.when_not_to_use,
            sign_in_line=req.sign_in_line,
        ).model_dump()
    row = save_creator_angle(x_user_token, slug, ca_dict, title=req.topic)
    pdir = os.path.join(PROJECTS_DIR, slug)
    plan_path = os.path.join(pdir, "plan.json")
    if os.path.exists(plan_path):
        try:
            with open(plan_path) as f:
                pl = json.load(f) or {}
            pl["creator_angle"] = ca_dict
            with open(plan_path, "w") as f:
                json.dump(pl, f, indent=2)
        except Exception:
            pass
    return {"ok": True, "slug": slug, "creator_angle": ca_dict, "state": row}


@router.post("/api/projects/state")
def update_project_state(req: ProjectStateReq, x_user_token: Optional[str] = Header(default="default")):
    """Promote/move a project or video state (next_to_work_on | working_on | qa_fixed | live)."""
    allowed = {"next_to_work_on", "working_on", "qa_fixed", "live"}
    if req.status not in allowed:
        raise HTTPException(400, f"status must be one of {sorted(allowed)}")
    ca_dict = req.creator_angle.model_dump() if req.creator_angle else None
    row = upsert_project_state(
        x_user_token,
        slug=req.slug,
        title=req.title,
        status=req.status,
        last_module="dashboard",
        last_action=f"marked_{req.status}",
        video_url=req.video_url,
        youtube_url=req.youtube_url,
        creator_angle=ca_dict,
    )
    log_activity(x_user_token, "dashboard", f"state_{req.status}", topic_or_context=req.title or req.slug, slug=req.slug, payload=row)
    return {"ok": True, "state": row}


def _extract_slug_from_video_url(video_url: str) -> str:
    clean_u = (video_url or "").split("?", 1)[0].split("#", 1)[0].strip()
    for prefix in ("/projects/", "/simple-videos/", "/automated/", "/outputs/", "/output/"):
        if clean_u.startswith(prefix):
            rest = clean_u[len(prefix):].lstrip("/")
            if rest:
                return rest.split("/", 1)[0]
    return ""


def _discard_project_impl(tok: str, slug: str = "", video_url: str = "") -> dict:
    clean_slug = (slug or "").strip() or _extract_slug_from_video_url(video_url)
    if not clean_slug or not re.fullmatch(r"[A-Za-z0-9._-]+", clean_slug) or clean_slug in (".", ".."):
        raise HTTPException(400, "Valid project slug or local video URL is required to discard.")

    # Single-file utility outputs (e.g. /projects/tools_output/foo.mp4) remove only that file
    if clean_slug == "tools_output" and video_url:
        clean_u = video_url.split("?", 1)[0].split("#", 1)[0].strip()
        fname = os.path.basename(clean_u)
        fpath = os.path.join(PROJECTS_DIR, "tools_output", fname)
        removed_files = []
        if fname and os.path.isfile(fpath):
            os.remove(fpath)
            removed_files.append(fname)
        return {
            "ok": True,
            "slug": clean_slug,
            "mode": "single_file",
            "deleted_dirs": [],
            "deleted_files": removed_files,
            "deleted_templates": [],
            "deleted_db": {"project_states": 0, "activities": 0, "automation_jobs": 0},
        }

    # Cancel any running/queued jobs tied to this slug first
    for j in list_automation_jobs(tok, limit=50):
        res_slug = (j.get("result") or {}).get("slug") if isinstance(j.get("result"), dict) else ""
        if (j.get("slug") == clean_slug or res_slug == clean_slug) and j.get("status") in ("queued", "running"):
            cancel_task(f"job:{j['id']}")

    deleted_dirs = []
    for root in (PROJECTS_DIR, SIMPLE_VIDEOS_DIR, AUTOMATED_DIR, OUTPUT_DIR):
        target_dir = os.path.join(root, clean_slug)
        if os.path.isdir(target_dir):
            shutil.rmtree(target_dir, ignore_errors=True)
            deleted_dirs.append(target_dir)

    from templates_library.templates import delete_templates_for_slug, mark_slug_discarded
    from instant_video.service import remove_simple_runs_for_slug

    mark_slug_discarded(clean_slug, token=tok)
    deleted_templates = delete_templates_for_slug(clean_slug)
    deleted_simple_runs = remove_simple_runs_for_slug(clean_slug)

    # Prune approved export history
    hist = load_history()
    if hist:
        new_hist = [h for h in hist if (h.get("slug") or "") != clean_slug]
        if len(new_hist) != len(hist):
            save_history(new_hist)

    deleted_db = delete_project_data(tok, clean_slug)
    return {
        "ok": True,
        "slug": clean_slug,
        "mode": "project_cascade",
        "deleted_dirs": deleted_dirs,
        "deleted_templates": deleted_templates,
        "deleted_simple_runs": deleted_simple_runs,
        "deleted_db": deleted_db,
    }


@router.post("/api/projects/discard")
def discard_project(req: DiscardProjectReq, x_user_token: Optional[str] = Header(default="default")):
    """Permanently discard a generated video/project along with its frames, clips, audio, templates, jobs & DB states."""
    tok = (x_user_token or "default").strip() or "default"
    return _discard_project_impl(tok, slug=req.slug, video_url=req.video_url)


@router.delete("/api/projects/{slug}")
def delete_project_by_slug(slug: str, x_user_token: Optional[str] = Header(default="default")):
    """REST alias to discard a project and all associated data by slug."""
    tok = (x_user_token or "default").strip() or "default"
    return _discard_project_impl(tok, slug=slug)


@router.get("/api/activities")
def list_activities(
    token: Optional[str] = Query(default=None),
    module: Optional[str] = Query(default=None),
    limit: int = Query(default=50),
    x_user_token: Optional[str] = Header(default=None),
):
    tok = (x_user_token or token or "default").strip()
    user = get_or_create_user(tok)
    items = get_activities(tok, limit=limit, module=module)
    return {"user": user, "count": len(items), "activities": items}


@router.get("/api/activities/{activity_id}")
def get_single_activity(
    activity_id: int,
    token: Optional[str] = Query(default=None),
    x_user_token: Optional[str] = Header(default=None),
):
    tok = (x_user_token or token or "default").strip()
    item = get_activity_by_id(tok, activity_id)
    if not item:
        raise HTTPException(404, "Activity not found for this token")
    return item


@router.get("/api/dashboard")
def get_dashboard(x_user_token: Optional[str] = Header(default="default")):
    """Return token-scoped live/working/next queues, recent searches/gaps/topics, built videos & QA achievements."""
    tok = (x_user_token or "default").strip() or "default"
    user = get_or_create_user(tok)

    # 1. Recent Searches (module1_trends)
    seen_ctx = set()
    recent_searches = []
    for a in get_activities(tok, limit=40, module="module1_trends"):
        ctx = (a.get("topic_or_context") or "").strip()
        if not ctx or ctx.lower() in seen_ctx:
            continue
        seen_ctx.add(ctx.lower())
        p = a.get("payload") or {}
        recent_searches.append({
            "id": a["id"],
            "context": ctx,
            "trends_count": len(p.get("trends") or []),
            "videos_count": len(p.get("videos") or []),
            "created_at": a["created_at"],
        })
        if len(recent_searches) >= 8:
            break

    # 2. Recent Topics / Scripts (module3_script)
    seen_slug = set()
    recent_topics = []
    for a in get_activities(tok, limit=40, module="module3_script"):
        slug = a.get("slug") or ""
        if not slug or slug in seen_slug or slug.startswith("persistence_check_"):
            continue
        seen_slug.add(slug)
        p = a.get("payload") or {}
        ret = p.get("retention") or {}
        recent_topics.append({
            "id": a["id"],
            "topic": a.get("topic_or_context") or p.get("topic") or slug,
            "slug": slug,
            "scene_count": len(p.get("scenes") or []),
            "retention_score": ret.get("overall_retention_score"),
            "created_at": a["created_at"],
        })
        if len(recent_topics) >= 8:
            break

    # 3. Recent Clicked Content Gaps (module2_gaps -> select_gap)
    seen_gap = set()
    recent_gaps = []
    for a in get_activities(tok, limit=40, module="module2_gaps"):
        if a.get("action") != "select_gap":
            continue
        title = (a.get("topic_or_context") or "").strip()
        if not title or title.lower() in seen_gap:
            continue
        seen_gap.add(title.lower())
        p = a.get("payload") or {}
        recent_gaps.append({
            "id": a["id"],
            "title": title,
            "angle": p.get("angle", ""),
            "context": p.get("context", ""),
            "created_at": a["created_at"],
        })
        if len(recent_gaps) >= 8:
            break

    # 4. Built Videos across CraftStudio/projects/*
    built_videos = []
    if os.path.exists(PROJECTS_DIR):
        for entry in sorted(os.listdir(PROJECTS_DIR)):
            pdir = os.path.join(PROJECTS_DIR, entry)
            if not os.path.isdir(pdir):
                continue
            for fname in sorted(os.listdir(pdir)):
                if not fname.endswith(".mp4"):
                    continue
                if not any(tag in fname for tag in ("_youtube_16x9", "_reels_9x16", "_final", "_fixed", "avoid_single_node")):
                    continue
                fpath = os.path.join(pdir, fname)
                st = os.stat(fpath)
                kind = "9:16 Reels" if "9x16" in fname else ("Fixed QA" if "_fixed" in fname else "16:9 YouTube")
                is_featured = fname in ("avoid_single_node_failure.mp4", "system_design_best_practices_final.mp4")
                built_videos.append({
                    "project": entry,
                    "title": entry.replace("_", " ").title(),
                    "filename": fname,
                    "url": f"/projects/{entry}/{fname}",
                    "kind": kind,
                    "featured": is_featured,
                    "size_mb": round(st.st_size / (1024 * 1024), 1),
                    "mtime": st.st_mtime,
                    "updated_at": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                })
    built_videos.sort(key=lambda x: (not x["featured"], -x["mtime"]))

    # 5. Achievements & QA Stats
    qa_acts = get_activities(tok, limit=100, module="module7_qa")
    audited_slugs = {}
    fixed_slugs = {}
    recent_fixes = []
    for a in qa_acts:
        slug = a.get("slug") or a.get("topic_or_context") or ""
        p = a.get("payload") or {}
        if a.get("action") == "critic_check":
            icount = len(p.get("issues") or [])
            if slug not in audited_slugs:
                audited_slugs[slug] = icount
        elif a.get("action") == "fixer_patch":
            actions = p.get("actions_fixed") or ([p.get("action")] if p.get("action") else ["Audio/Video QA cleanup"])
            icount = int(p.get("issues_fixed_count") or len(actions))
            if slug not in fixed_slugs:
                fixed_slugs[slug] = icount
                recent_fixes.append({
                    "slug": slug,
                    "title": slug.replace("_", " ").title(),
                    "actions_fixed": actions,
                    "issues_count": icount,
                    "video_url": p.get("video_url") or "",
                    "created_at": a["created_at"],
                })

    for bv in built_videos:
        if bv["kind"] == "Fixed QA" and bv["project"] not in fixed_slugs:
            fixed_slugs[bv["project"]] = 1
            recent_fixes.append({
                "slug": bv["project"],
                "title": bv["title"],
                "actions_fixed": ["Normalized audio & encoded clean 1280x720 HD"],
                "issues_count": 1,
                "video_url": bv["url"],
                "created_at": bv["updated_at"],
            })

    achievements = {
        "videos_audited": len(audited_slugs),
        "issues_found": sum(audited_slugs.values()),
        "videos_fixed": len(fixed_slugs),
        "issues_fixed_total": sum(fixed_slugs.values()),
        "recent_fixes": recent_fixes[:8],
    }

    from core.config import slugify

    # 6. Persisted Project States (Most recently updated first!)
    states = get_project_states(tok, limit=50)
    known_slugs = {s["slug"] for s in states}
    # Backfill existing clicked Content Gaps into next_to_work_on if not yet tracked
    for g in recent_gaps:
        g_slug = slugify(g["title"])
        if g_slug not in known_slugs:
            upsert_project_state(
                tok,
                slug=g_slug,
                title=g["title"],
                status="next_to_work_on",
                last_module="module2_gaps",
                last_action="gap_selected",
                meta={"angle": g.get("angle", ""), "context": g.get("context", "")},
            )
            known_slugs.add(g_slug)

    # Bootstrap showcase sample only once on a completely empty workspace
    kafka_showcase_path = os.path.join(PROJECTS_DIR, "kafka_101_full", "kafka_101_full_youtube_16x9.mp4")
    if not known_slugs:
        if any(v["project"] == "system_design_best_practices_and_pitfalls" for v in built_videos):
            best_vid = next(
                (v for v in built_videos if v["filename"] == "avoid_single_node_failure.mp4"),
                next((v for v in built_videos if v["project"] == "system_design_best_practices_and_pitfalls"), None),
            )
            if best_vid:
                upsert_project_state(
                    tok,
                    slug="system_design_best_practices_and_pitfalls",
                    title="Avoid Single Node Failure (System Design)",
                    status="working_on",
                    last_module="module7_qa",
                    last_action="ready_for_youtube",
                    video_url=best_vid["url"],
                )
        elif os.path.exists(kafka_showcase_path):
            upsert_project_state(
                tok,
                slug="kafka_101_full",
                title="Apache Kafka Explained (Kafka 101 Full)",
                status="working_on",
                last_module="module6_render",
                last_action="hyperframes_bytebytego_showcase",
                video_url="/projects/kafka_101_full/kafka_101_full_youtube_16x9.mp4",
                meta={"engine": "hyperframes", "style": "bytebytego_2d_vector", "beats": 18, "duration_sec": 280.1},
            )
    states = get_project_states(tok, limit=50)

    from packaging_and_publish.social_oauth import get_formatted_social_status
    social_stats = get_formatted_social_status(tok)
    yt_info = social_stats.get("youtube") or {}
    yt_recent = sorted(
        yt_info.get("recent_videos") or [],
        key=lambda rv: rv.get("published_at_full") or rv.get("published_at") or "",
        reverse=True,
    )
    yt_by_id = {rv.get("id"): rv for rv in yt_recent if rv.get("id")}
    yt_connected = bool(yt_info.get("connected") and yt_by_id)

    raw_live_states = [s for s in states if s["status"] == "live"]
    if yt_connected:
        verified_live = [
            s for s in raw_live_states
            if _extract_youtube_vid_id(s.get("youtube_url") or "") in yt_by_id
        ]
        state_by_yt_id = {_extract_youtube_vid_id(s.get("youtube_url") or ""): s for s in verified_live}
        live_states = []
        for rv in yt_recent:
            vid = rv.get("id") or ""
            st_match = state_by_yt_id.get(vid)
            live_states.append(st_match or {
                "slug": f"yt_{vid.lower()}",
                "title": rv.get("title") or "YouTube Upload",
                "status": "live",
                "last_module": "youtube_oauth",
                "last_action": "youtube_channel",
                "video_url": "",
                "youtube_url": rv.get("url") or "",
                "meta": {"views": rv.get("views")},
                "updated_at": rv.get("published_at_full") or rv.get("published_at") or "",
            })
        # If user manually pinned another Live state more recently, keep it at top only if not superseded by recent youtube_sync
        latest_rv_id = (yt_recent[0].get("id") or "") if yt_recent else ""
        for s in raw_live_states:
            vid = _extract_youtube_vid_id(s.get("youtube_url") or "")
            if vid == latest_rv_id and s.get("last_action") == "youtube_sync":
                break
    else:
        live_states = raw_live_states
    working_states = [s for s in states if s["status"] in ("working_on", "qa_fixed")]
    next_states = [s for s in states if s["status"] == "next_to_work_on"]

    # Spotlight uses persisted state order first (newest updated always on top!)
    live_vid = None
    if live_states and (live_states[0].get("youtube_url") or live_states[0].get("video_url")):
        ls0 = live_states[0]
        v_url = ls0.get("video_url") or ""
        yt_url = ls0.get("youtube_url") or ""
        live_vid = {
            "title": ls0["title"],
            "url": v_url,
            "youtube_url": yt_url,
            "filename": os.path.basename(v_url) if v_url else "YouTube Live",
            "slug": ls0["slug"],
            "updated_at": ls0["updated_at"],
            "size_mb": "",
        }
    if not live_vid and not working_states and not yt_connected:
        live_vid = next((v for v in built_videos if v["filename"] == "redis_cluster_final.mp4"), None)

    fixed_vid = next((v for v in built_videos if v["kind"] == "Fixed QA"), None)

    working_vid = None
    for ws in working_states:
        v_url = (ws.get("video_url") or "").strip()
        if not v_url:
            continue
        if v_url.startswith("/projects/"):
            disk_path = os.path.join(PROJECTS_DIR, v_url[len("/projects/"):])
            if not os.path.exists(disk_path):
                continue
        elif v_url.startswith("/simple-videos/"):
            disk_path = os.path.join(SIMPLE_VIDEOS_DIR, v_url[len("/simple-videos/"):])
            if not os.path.exists(disk_path):
                continue
        working_vid = {
            "title": ws["title"],
            "url": v_url,
            "filename": os.path.basename(v_url),
            "slug": ws["slug"],
            "last_action": ws["last_action"],
            "updated_at": ws["updated_at"],
            "size_mb": "",
        }
        break
    # Only fall back to sample showcase videos when neither live nor working builds exist
    if not working_vid and not live_vid and os.path.exists(kafka_showcase_path):
        working_vid = {
            "title": "Apache Kafka Explained (Kafka 101 Full)",
            "url": "/projects/kafka_101_full/kafka_101_full_youtube_16x9.mp4",
            "filename": "kafka_101_full_youtube_16x9.mp4",
            "slug": "kafka_101_full",
            "last_action": "hyperframes_bytebytego_showcase",
            "updated_at": "",
            "size_mb": "",
        }
    if not working_vid and not live_vid:
        working_vid = next((v for v in built_videos if v["filename"] == "avoid_single_node_failure.mp4"), next((v for v in built_videos if v["filename"] == "system_design_best_practices_final.mp4"), None))

    # Single hero spotlight for Homepage: show only the latest Working Progress build
    # unless it has been marked Approved/Live (or a Live release is newer / no working exists).
    hero_mode = "live"
    hero_vid = live_vid
    if working_vid:
        w_ts = str(working_vid.get("updated_at") or "")
        l_ts = str((live_vid or {}).get("updated_at") or "")
        if not live_vid or (w_ts and w_ts > l_ts):
            hero_mode = "working"
            hero_vid = working_vid
    if not hero_vid:
        hero_mode = "working" if working_vid else ("live" if live_vid else "empty")
        hero_vid = working_vid or live_vid

    used_contexts = {(g.get("context") or "").strip().lower() for g in recent_gaps if (g.get("context") or "").strip()}
    for s in recent_searches:
        s["used"] = s["context"].strip().lower() in used_contexts

    # 7. Trending Videos (latest scanned videos) + Activity Chart Series (for Highcharts)
    trending_videos = []
    trend_acts = get_activities(tok, limit=10, module="module1_trends")
    for ta in trend_acts:
        vids = (ta.get("payload") or {}).get("videos") or []
        for tv in vids:
            if tv.get("title"):
                trending_videos.append(tv)
        if len(trending_videos) >= 6:
            break

    all_acts = get_activities(tok, limit=150)
    buckets = {}
    for act in reversed(all_acts):
        day = (act.get("created_at") or "")[:10] or "today"
        b = buckets.setdefault(day, {"searches": 0, "gaps": 0, "scripts": 0, "fixes": 0})
        m = act.get("module") or ""
        if m == "module1_trends":
            b["searches"] += 1
        elif m == "module2_gaps":
            b["gaps"] += 1
        elif m == "module3_script":
            b["scripts"] += 1
        elif m == "module7_qa" and act.get("action") == "fixer_patch":
            b["fixes"] += 1

    days_sorted = sorted(buckets.keys())[-7:]
    chart_series = {
        "categories": days_sorted or ["Today"],
        "searches": [buckets[k]["searches"] for k in days_sorted] if days_sorted else [len(recent_searches)],
        "gaps": [buckets[k]["gaps"] for k in days_sorted] if days_sorted else [len(recent_gaps)],
        "scripts": [buckets[k]["scripts"] for k in days_sorted] if days_sorted else [len(recent_topics)],
        "fixes": [buckets[k]["fixes"] for k in days_sorted] if days_sorted else [achievements["videos_fixed"]],
    }

    job_acts = get_activities(tok, limit=30, module="module_jobs")
    ypp_alerts = []
    seen_ypp_slugs: set[str] = set()
    for ja in job_acts:
        if ja.get("action") in ("ypp_gate_warning", "ypp_gate_soft_fail"):
            al_slug = str(ja.get("slug") or "").strip()
            dedup_key = al_slug or str(ja.get("id") or "")
            if dedup_key in seen_ypp_slugs:
                continue
            seen_ypp_slugs.add(dedup_key)
            pl = ja.get("payload") or {}
            topic_str = ja.get("topic_or_context") or al_slug
            ypp_alerts.append({
                "slug": al_slug,
                "title": topic_str,
                "topic": topic_str,
                "verdict": pl.get("verdict") or "NEEDS_REVIEW",
                "readiness_score": pl.get("readiness_score", 0),
                "reasons": pl.get("reasons") or [],
                "suggested_fixes": pl.get("suggested_fixes") or [],
                "created_at": ja.get("created_at") or "",
            })

    # 8. Unified Last Working Data across every workspace (keep last 2-3 items per workspace)
    last_working_data: list[dict] = []
    per_cat_count: dict[str, int] = {}
    seen_work_keys: set[tuple[str, str]] = set()
    _cat_map = {
        "module_analyzer": ("analyzer", "Video Analyzer", "analyzer"),
        "tools.auto_captioner": ("caption", "Auto-Captioner", "tools"),
        "tools.ratio_converter": ("convert", "Ratio Converter", "tools"),
        "tools.ai_voice": ("voice", "AI Voice", "tools"),
        "module7_qa": ("critic", "Critic QA", "7"),
        "module3_script": ("studio", "Studio Pro Script", "3"),
    }
    for act in all_acts:
        mod = act.get("module") or ""
        if mod not in _cat_map:
            continue
        cat_key, cat_label, target_view = _cat_map[mod]
        if per_cat_count.get(cat_key, 0) >= 3:
            continue
        pl = act.get("payload") or {}
        slug = (act.get("slug") or pl.get("slug") or "").strip()
        url = str(pl.get("video_url") or pl.get("audio_url") or "").strip()
        dedup_id = url or slug or str(act.get("id"))
        if (cat_key, dedup_id) in seen_work_keys:
            continue
        # Verify tool output files still exist on disk if a local media URL is attached
        if url.startswith("/projects/"):
            rel_fp = url[len("/projects/"):].lstrip("/")
            if not os.path.isfile(os.path.join(PROJECTS_DIR, rel_fp)):
                continue
        seen_work_keys.add((cat_key, dedup_id))
        per_cat_count[cat_key] = per_cat_count.get(cat_key, 0) + 1

        if cat_key == "analyzer":
            title = (pl.get("meta") or {}).get("title") or act.get("topic_or_context") or slug
            tel = pl.get("telemetry") or {}
            subtitle = f"{tel.get('aspect_ratio') or '—'} • {tel.get('duration') or 0}s"
        elif cat_key == "caption":
            title = pl.get("source_name") or act.get("topic_or_context") or pl.get("filename") or "Captioned MP4"
            subtitle = f"{pl.get('style') or 'Obsidian'} • {pl.get('word_count') or pl.get('words') or 0} words"
        elif cat_key == "convert":
            title = pl.get("source_title") or pl.get("filename") or "Converted MP4"
            subtitle = f"{pl.get('target_ar') or '9:16'} • {pl.get('fit_mode') or 'blur_bg'}"
        elif cat_key == "voice":
            title = pl.get("voice") or act.get("topic_or_context") or "AI Voiceover"
            subtitle = f"{pl.get('duration') or 0}s • {(pl.get('text_preview') or '')[:42]}"
        elif cat_key == "critic":
            title = act.get("topic_or_context") or slug
            subtitle = f"QA Score {pl.get('score', '—')}/100" if act.get("action") == "critic_check" else "QA Fixed"
        else:
            title = act.get("topic_or_context") or slug
            subtitle = f"{len(pl.get('scenes') or [])} scenes"

        last_working_data.append({
            "id": str(act.get("id") or dedup_id),
            "category": cat_key,
            "category_label": cat_label,
            "title": str(title or cat_label)[:80],
            "subtitle": str(subtitle or "").strip(),
            "slug": slug,
            "url": url,
            "view": target_view,
            "created_at": act.get("created_at") or "",
            "payload": pl if cat_key == "analyzer" else {},
        })
        if len(last_working_data) >= 9:
            break

    return {
        "user": user,
        "live_videos": live_states,
        "working_videos": working_states,
        "next_to_work_on": next_states,
        "project_states": states,
        "recent_searches": recent_searches,
        "recent_gaps": recent_gaps,
        "recent_topics": recent_topics,
        "built_videos": built_videos,
        "trending_videos": trending_videos[:6],
        "chart_series": chart_series,
        "social_stats": social_stats,
        "ypp_alerts": ypp_alerts[:5],
        "last_working_data": last_working_data,
        "spotlight": {
            "live": live_vid,
            "fixed": fixed_vid,
            "working": working_vid,
            "hero_mode": hero_mode,
            "hero": hero_vid,
        },
        "achievements": achievements,
    }


def _collect_all_generated_videos() -> list[dict]:
    """Collect every generated MP4 across projects/, simple_videos/, and output/ without duplicates or temp files."""
    videos: list[dict] = []
    seen_urls: set[str] = set()

    def _classify_video(entry: str, fname: str, rel_sub: str = "") -> str:
        if "_reels_9x16" in fname or "9x16" in fname:
            return "9:16 Reels"
        if "_fixed" in fname:
            return "QA Fixed"
        if "_explainroo_" in fname:
            return "Quick Explainer"
        if "_engine_" in fname:
            return "Engine Render"
        if "_preview_" in fname:
            return "Engine Preview"
        if entry == "tools_output" or rel_sub == "tools_output":
            return "Rapid Tool"
        if "_youtube_16x9" in fname or "_hyperframes" in fname or "_final" in fname:
            return "16:9 YouTube"
        return "Generated Video"

    # 1. Projects directory (CraftStudio/projects/*)
    if os.path.isdir(PROJECTS_DIR):
        for entry in sorted(os.listdir(PROJECTS_DIR)):
            pdir = os.path.join(PROJECTS_DIR, entry)
            if not os.path.isdir(pdir) or entry.startswith("analyzer_"):
                continue
            for fname in sorted(os.listdir(pdir)):
                if not fname.endswith(".mp4") or fname.startswith("_") or fname == "uploaded.mp4" or fname.startswith("_tmp"):
                    continue
                if fname.startswith("persisted_") and not fname.endswith("_fixed.mp4"):
                    continue
                fpath = os.path.join(pdir, fname)
                if not os.path.isfile(fpath):
                    continue
                url = f"/projects/{entry}/{fname}"
                if url in seen_urls:
                    continue
                seen_urls.add(url)
                st = os.stat(fpath)
                videos.append({
                    "project": entry,
                    "title": entry.replace("_", " ").title(),
                    "filename": fname,
                    "url": url,
                    "source": "Studio Projects",
                    "kind": _classify_video(entry, fname),
                    "size_mb": round(st.st_size / (1024 * 1024), 1),
                    "mtime": st.st_mtime,
                    "updated_at": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                })

    # 2. Simple Videos (CraftStudio/simple_videos/*)
    if os.path.isdir(SIMPLE_VIDEOS_DIR):
        for entry in sorted(os.listdir(SIMPLE_VIDEOS_DIR)):
            sdir = os.path.join(SIMPLE_VIDEOS_DIR, entry)
            if not os.path.isdir(sdir):
                continue
            for fname in sorted(os.listdir(sdir)):
                if not fname.endswith(".mp4") or fname.startswith("_"):
                    continue
                fpath = os.path.join(sdir, fname)
                url = f"/simple-videos/{entry}/{fname}"
                if url in seen_urls or not os.path.isfile(fpath):
                    continue
                seen_urls.add(url)
                st = os.stat(fpath)
                videos.append({
                    "project": entry,
                    "title": entry.replace("_", " ").title(),
                    "filename": fname,
                    "url": url,
                    "source": "Quick Explainer",
                    "kind": _classify_video(entry, fname),
                    "size_mb": round(st.st_size / (1024 * 1024), 1),
                    "mtime": st.st_mtime,
                    "updated_at": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                })

    # 3. Automated Runs (CraftStudio/output/automated/*/*.mp4)
    if os.path.isdir(AUTOMATED_DIR):
        for entry in sorted(os.listdir(AUTOMATED_DIR)):
            adir = os.path.join(AUTOMATED_DIR, entry)
            if not os.path.isdir(adir):
                continue
            for fname in sorted(os.listdir(adir)):
                if not fname.endswith(".mp4") or fname.startswith("_"):
                    continue
                fpath = os.path.join(adir, fname)
                url = f"/automated/{entry}/{fname}"
                if url in seen_urls or not os.path.isfile(fpath):
                    continue
                seen_urls.add(url)
                st = os.stat(fpath)
                videos.append({
                    "project": entry,
                    "title": entry.replace("_", " ").title(),
                    "filename": fname,
                    "url": url,
                    "source": "Automated Pipeline",
                    "kind": _classify_video(entry, fname),
                    "size_mb": round(st.st_size / (1024 * 1024), 1),
                    "mtime": st.st_mtime,
                    "updated_at": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                })

    # 4. Direct Output Showcases (CraftStudio/output/<showcase>/*.mp4, skipping projects/instant_video/automated)
    if os.path.isdir(OUTPUT_DIR):
        for entry in sorted(os.listdir(OUTPUT_DIR)):
            if entry in ("projects", "instant_video", "automated", "tools"):
                continue
            odir = os.path.join(OUTPUT_DIR, entry)
            if not os.path.isdir(odir):
                continue
            for fname in sorted(os.listdir(odir)):
                if not fname.endswith(".mp4") or fname.startswith("_"):
                    continue
                fpath = os.path.join(odir, fname)
                url = f"/outputs/{entry}/{fname}"
                if url in seen_urls or not os.path.isfile(fpath):
                    continue
                seen_urls.add(url)
                st = os.stat(fpath)
                videos.append({
                    "project": entry,
                    "title": entry.replace("_", " ").title(),
                    "filename": fname,
                    "url": url,
                    "source": "Render Output",
                    "kind": _classify_video(entry, fname),
                    "size_mb": round(st.st_size / (1024 * 1024), 1),
                    "mtime": st.st_mtime,
                    "updated_at": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                })

    videos.sort(key=lambda x: -x["mtime"])
    return videos


@router.post("/api/storage/prune")
def api_prune_storage():
    """Remove transient intermediate WAVs, build caches, and stale test leftovers under output/."""
    res = prune_output_storage(OUTPUT_DIR)
    return {"ok": True, **res}


@router.get("/api/my-data")
def get_my_data(x_user_token: Optional[str] = Header(default="default")):
    """Return organized personal workspace data across Searches, Used Projects, Generated Videos, Analyzer, Jobs & Full Activity Log."""
    tok = (x_user_token or "default").strip() or "default"
    user = get_or_create_user(tok)
    all_acts = get_activities(tok, limit=200)

    # 1. Searches & Selected Gaps
    searches = []
    seen_search = set()
    selected_gaps = []
    seen_gap = set()
    for a in all_acts:
        mod = a.get("module") or ""
        act = a.get("action") or ""
        p = a.get("payload") or {}
        if mod == "module1_trends":
            ctx = (a.get("topic_or_context") or "").strip()
            if ctx and ctx.lower() not in seen_search:
                seen_search.add(ctx.lower())
                searches.append({
                    "id": a["id"],
                    "context": ctx,
                    "trends_count": len(p.get("trends") or []),
                    "videos_count": len(p.get("videos") or []),
                    "top_trends": [t.get("topic", "") for t in (p.get("trends") or [])[:4] if t.get("topic")],
                    "created_at": a["created_at"],
                })
        elif mod == "module2_gaps" and act == "select_gap":
            title = (a.get("topic_or_context") or "").strip()
            if title and title.lower() not in seen_gap:
                seen_gap.add(title.lower())
                selected_gaps.append({
                    "id": a["id"],
                    "title": title,
                    "angle": p.get("angle", ""),
                    "context": p.get("context", ""),
                    "created_at": a["created_at"],
                })

    used_contexts = {(g.get("context") or "").strip().lower() for g in selected_gaps if g.get("context")}
    for s in searches:
        s["used"] = s["context"].lower() in used_contexts

    # 2. Used Projects & Saved Scripts (merge DB project_states + disk snapshots)
    states = get_project_states(tok, limit=100)
    saved_items = _collect_saved_scripts_items(tok, include_media_durations=False)
    saved_map = {it["slug"]: it for it in saved_items}
    used_projects = []
    seen_slugs = set()
    for st in states:
        slug = st["slug"]
        seen_slugs.add(slug)
        snap = saved_map.get(slug) or {}
        used_projects.append({
            "slug": slug,
            "title": st.get("title") or snap.get("topic") or slug.replace("_", " ").title(),
            "status": st.get("status") or "working_on",
            "last_module": st.get("last_module") or "",
            "last_action": st.get("last_action") or "",
            "video_url": st.get("video_url") or snap.get("video_16x9") or snap.get("video_9x16") or "",
            "youtube_url": st.get("youtube_url") or "",
            "scene_count": snap.get("scene_count") or (st.get("meta") or {}).get("scene_count") or 0,
            "has_voiceover": bool(snap.get("has_voiceover")),
            "clips_count": snap.get("clips_count") or 0,
            "can_resume": bool(snap),
            "updated_at": st.get("updated_at") or snap.get("updated_at") or "",
        })
    for slug, snap in saved_map.items():
        if slug in seen_slugs:
            continue
        used_projects.append({
            "slug": slug,
            "title": snap.get("topic") or slug.replace("_", " ").title(),
            "status": "working_on",
            "last_module": "module3_script",
            "last_action": "saved_plan",
            "video_url": snap.get("video_16x9") or snap.get("video_9x16") or "",
            "youtube_url": "",
            "scene_count": snap.get("scene_count") or 0,
            "has_voiceover": bool(snap.get("has_voiceover")),
            "clips_count": snap.get("clips_count") or 0,
            "can_resume": True,
            "updated_at": snap.get("updated_at") or "",
        })

    # 3. Generated Videos across projects, simple_videos & output
    generated_videos = _collect_all_generated_videos()

    # 3b. Live / Approved Videos — verify strictly against YouTube OAuth when connected
    live_videos = []
    yt_recent = []
    yt_connected = False
    try:
        from packaging_and_publish.social_oauth import get_formatted_social_status
        yt_info = get_formatted_social_status(tok).get("youtube") or {}
        yt_recent = yt_info.get("recent_videos") or []
        yt_connected = bool(yt_info.get("connected") and yt_recent)
    except Exception:
        yt_recent = []
        yt_connected = False

    if yt_connected:
        state_by_yt_id = {}
        for st in states:
            if st.get("status") != "live":
                continue
            vid_id = _extract_youtube_vid_id(st.get("youtube_url") or "")
            if vid_id and vid_id not in state_by_yt_id:
                state_by_yt_id[vid_id] = st
        for rv in yt_recent:
            rv_id = (rv.get("id") or "").strip()
            rv_url = (rv.get("url") or "").strip()
            if not rv_url:
                continue
            st_match = state_by_yt_id.get(rv_id)
            snap = saved_map.get(st_match["slug"]) if st_match else None
            v_url = ""
            if st_match:
                v_url = st_match.get("video_url") or (snap or {}).get("video_16x9") or (snap or {}).get("video_9x16") or ""
            live_videos.append({
                "slug": st_match["slug"] if st_match else f"yt_{rv_id}",
                "title": rv.get("title") or (st_match or {}).get("title") or "YouTube Upload",
                "video_url": v_url,
                "youtube_url": rv_url,
                "last_action": "youtube_channel",
                "updated_at": rv.get("published_at") or (st_match or {}).get("updated_at") or "",
                "can_resume": bool(snap),
                "source": "YouTube Channel",
                "views": rv.get("views"),
            })
    else:
        seen_live_keys = set()
        for st in states:
            if st.get("status") != "live":
                continue
            snap = saved_map.get(st["slug"]) or {}
            v_url = st.get("video_url") or snap.get("video_16x9") or snap.get("video_9x16") or ""
            yt_url = st.get("youtube_url") or ""
            key = (st["slug"], yt_url or v_url)
            if key in seen_live_keys:
                continue
            seen_live_keys.add(key)
            live_videos.append({
                "slug": st["slug"],
                "title": st.get("title") or snap.get("topic") or st["slug"].replace("_", " ").title(),
                "video_url": v_url,
                "youtube_url": yt_url,
                "last_action": st.get("last_action") or "live",
                "updated_at": st.get("updated_at") or "",
                "can_resume": bool(snap),
                "source": "YouTube Live" if yt_url else "Approved Release",
            })

    # 4. Video Analyzer History
    analyzer_runs = []
    seen_an = set()
    for a in all_acts:
        if a.get("module") == "module_analyzer":
            slug = a.get("slug") or ""
            if slug and slug not in seen_an:
                seen_an.add(slug)
                p = a.get("payload") or {}
                meta = p.get("meta") or {}
                tel = p.get("telemetry") or {}
                rec = (p.get("analysis") or {}).get("recreate_in_craftstudio") or {}
                analyzer_runs.append({
                    "id": a["id"],
                    "slug": slug,
                    "title": meta.get("title") or a.get("topic_or_context") or slug,
                    "source_url": meta.get("url") or "",
                    "aspect_ratio": tel.get("aspect_ratio") or "",
                    "duration": tel.get("duration") or 0,
                    "recommended_engine": rec.get("recommended_engine") or "",
                    "analyzed_at": p.get("analyzed_at") or a.get("created_at") or "",
                    "payload": p,
                })

    # 5. Background Pipeline Jobs
    pipeline_jobs = list_automation_jobs(tok, limit=40)

    # 5b. User-created Series / Channel Projects (System Design Series, Kids Content, etc.)
    from core.db import list_channel_projects
    from dashboard.channel_projects import _hydrate_projects
    my_projects, _ = _hydrate_projects(
        tok,
        list_channel_projects(tok),
        saved_items=saved_items,
        gen_vids=generated_videos,
    )

    # 6. Full Activity Timeline ("Anything I have done")
    activities = [
        {
            "id": a["id"],
            "module": a.get("module") or "",
            "action": a.get("action") or "",
            "topic_or_context": a.get("topic_or_context") or "",
            "slug": a.get("slug") or "",
            "created_at": a.get("created_at") or "",
        }
        for a in all_acts
    ]

    return {
        "user": user,
        "counts": {
            "searches": len(searches),
            "selected_gaps": len(selected_gaps),
            "my_projects": len(my_projects),
            "used_projects": len(used_projects),
            "live_videos": len(live_videos),
            "generated_videos": len(generated_videos),
            "analyzer_runs": len(analyzer_runs),
            "pipeline_jobs": len(pipeline_jobs),
            "activities": len(activities),
        },
        "searches": searches,
        "selected_gaps": selected_gaps,
        "my_projects": my_projects,
        "used_projects": used_projects,
        "live_videos": live_videos,
        "generated_videos": generated_videos,
        "analyzer_runs": analyzer_runs,
        "pipeline_jobs": pipeline_jobs,
        "activities": activities,
    }
