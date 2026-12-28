"""Channel / Series Projects: group videos in order with per-series default templates, FOV, hooks, engine & voice."""
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from core.db import (
    create_channel_project,
    delete_channel_project,
    get_channel_project,
    get_project_states,
    link_video_to_channel_project,
    list_channel_projects,
    log_activity,
    update_channel_project,
)
from dashboard.auth_and_vault import _collect_all_generated_videos, list_saved_scripts

router = APIRouter(tags=["channel_projects"])


class ChannelProjectCreateReq(BaseModel):
    name: str
    niche: str = ""
    description: str = ""
    defaults: Optional[dict] = None


class ChannelProjectUpdateReq(BaseModel):
    name: Optional[str] = None
    niche: Optional[str] = None
    description: Optional[str] = None
    defaults: Optional[dict] = None
    is_active: Optional[bool] = None


class ChannelProjectVideosReq(BaseModel):
    action: str  # add | remove | move_up | move_down | reorder
    slug: str = ""
    title: str = ""
    video_url: str = ""
    engine: str = ""
    ordered_slugs: Optional[list[str]] = None


def _load_plan_safe(slug: str) -> dict:
    import json
    import os
    from core.config import PROJECTS_DIR
    fp = os.path.join(PROJECTS_DIR, slug, "plan.json")
    if os.path.exists(fp):
        try:
            with open(fp) as f:
                return json.load(f) or {}
        except Exception:
            pass
    return {}


def _hydrate_projects(
    tok: str,
    projects: list[dict],
    saved_items: Optional[list[dict]] = None,
    gen_vids: Optional[list[dict]] = None,
) -> tuple[list[dict], list[dict]]:
    from templates_library.templates import get_template_by_id

    if saved_items is None:
        saved_items = list_saved_scripts(tok).get("items", [])
    saved_map = {it["slug"]: it for it in saved_items}
    states_map = {s["slug"]: s for s in get_project_states(tok, limit=120)}
    if gen_vids is None:
        gen_vids = _collect_all_generated_videos()
    gen_map: dict[str, dict] = {}
    for gv in gen_vids:
        proj_slug = gv.get("project") or ""
        if proj_slug and proj_slug not in gen_map:
            gen_map[proj_slug] = gv

    hydrated = []
    for p in projects:
        item = dict(p)
        p_defs = dict(p.get("defaults") or {})
        raw_vids = list(p.get("video_items") or [])
        out_vids = []
        for idx, rv in enumerate(raw_vids):
            v = dict(rv) if isinstance(rv, dict) else {"slug": str(rv)}
            slug = (v.get("slug") or "").strip()
            if not slug:
                continue
            snap = saved_map.get(slug) or {}
            st = states_map.get(slug) or {}
            gv = gen_map.get(slug) or {}
            plan_d = _load_plan_safe(slug)
            v_set = dict(v.get("settings") or {})

            eff_aspect = v_set.get("aspect_ratio") or plan_d.get("aspectRatio") or snap.get("aspect_ratio") or ("9:16" if snap.get("video_9x16") and not snap.get("video_16x9") else "") or p_defs.get("aspect_ratio") or "16:9"
            eff_eng = v_set.get("engine") or v.get("engine") or plan_d.get("renderEngine") or snap.get("render_engine") or p_defs.get("engine") or "hyperframes"
            eff_tpl_id = v_set.get("template_id") or plan_d.get("template_id") or p_defs.get("template_id") or "obsidian_technical_blueprint"
            tpl_obj = get_template_by_id(eff_tpl_id) if eff_tpl_id else None
            eff_tpl_name = (tpl_obj or {}).get("name") or eff_tpl_id
            eff_fov = v_set.get("camera_fov") or plan_d.get("camera_fov") or p_defs.get("camera_fov") or (tpl_obj or {}).get("camera_angle") or "Static Wide Stage"
            eff_story = v_set.get("story_mode") or plan_d.get("story_mode") or p_defs.get("story_mode") or "tech"
            eff_voice = v_set.get("voice") or plan_d.get("voice") or p_defs.get("voice") or (tpl_obj or {}).get("voice") or "en-US-AndrewNeural"
            eff_vstyle = v_set.get("voice_style") or plan_d.get("voice_style") or plan_d.get("gap_angle") or p_defs.get("default_hook") or (tpl_obj or {}).get("audio_profile") or "Studio Narrator"

            v["order_index"] = idx + 1
            v["title"] = v.get("title") or st.get("title") or snap.get("topic") or slug.replace("_", " ").title()
            v["video_url"] = v.get("video_url") or st.get("video_url") or snap.get("video_16x9") or snap.get("video_9x16") or gv.get("url") or ""
            v["engine"] = eff_eng
            v["scene_count"] = snap.get("scene_count") or len(plan_d.get("scenes") or [])
            v["status"] = st.get("status") or ("ready" if v["video_url"] else "draft")
            v["can_resume"] = bool(snap)
            v["updated_at"] = st.get("updated_at") or snap.get("updated_at") or gv.get("updated_at") or v.get("added_at") or ""
            v["settings"] = {
                "aspect_ratio": eff_aspect,
                "engine": eff_eng,
                "template_id": eff_tpl_id,
                "template_name": eff_tpl_name,
                "camera_fov": eff_fov,
                "story_mode": eff_story,
                "voice": eff_voice,
                "voice_style": eff_vstyle,
            }
            out_vids.append(v)
        item["video_items"] = out_vids
        item["video_count"] = len(out_vids)
        hydrated.append(item)

    # Available videos/projects to link quickly
    available = []
    seen_avail = set()
    for it in saved_items:
        s = it["slug"]
        if s in seen_avail or s.startswith("persistence_check_"):
            continue
        seen_avail.add(s)
        available.append({
            "slug": s,
            "title": it.get("topic") or s.replace("_", " ").title(),
            "video_url": it.get("video_16x9") or it.get("video_9x16") or "",
            "engine": it.get("render_engine") or "",
        })
    for gv in gen_vids:
        s = gv.get("project") or ""
        if not s or s == "tools_output" or s in seen_avail:
            continue
        seen_avail.add(s)
        available.append({
            "slug": s,
            "title": gv.get("title") or s.replace("_", " ").title(),
            "video_url": gv.get("url") or "",
            "engine": "",
        })
    return hydrated, available


@router.get("/api/channel-projects")
def api_list_channel_projects(x_user_token: Optional[str] = Header(default="default")):
    tok = (x_user_token or "default").strip() or "default"
    raw = list_channel_projects(tok)
    projects, available = _hydrate_projects(tok, raw)
    active_proj = next((p for p in projects if p.get("is_active")), projects[0] if projects else None)
    return {
        "projects": projects,
        "active_project": active_proj,
        "available_videos": available,
    }


@router.post("/api/channel-projects")
def api_create_channel_project(req: ChannelProjectCreateReq, x_user_token: Optional[str] = Header(default="default")):
    tok = (x_user_token or "default").strip() or "default"
    name = (req.name or "").strip()
    if not name:
        raise HTTPException(400, "Project name is required.")
    proj = create_channel_project(tok, name=name, niche=req.niche, description=req.description, defaults=req.defaults)
    log_activity(tok, "module_projects", "create_channel_project", topic_or_context=f"{proj['name']} ({proj['niche']})", slug=proj["slug"], payload=proj)
    hydrated, _ = _hydrate_projects(tok, [proj])
    return {"ok": True, "project": hydrated[0]}


@router.patch("/api/channel-projects/{project_id}")
def api_update_channel_project(project_id: int, req: ChannelProjectUpdateReq, x_user_token: Optional[str] = Header(default="default")):
    tok = (x_user_token or "default").strip() or "default"
    updated = update_channel_project(
        tok,
        project_id,
        name=req.name,
        niche=req.niche,
        description=req.description,
        defaults=req.defaults,
        is_active=req.is_active,
    )
    if not updated:
        raise HTTPException(404, "Series project not found.")
    log_activity(tok, "module_projects", "update_channel_project", topic_or_context=updated["name"], slug=updated["slug"], payload=updated)
    hydrated, _ = _hydrate_projects(tok, [updated])
    return {"ok": True, "project": hydrated[0]}


@router.post("/api/channel-projects/{project_id}/activate")
def api_activate_channel_project(project_id: int, x_user_token: Optional[str] = Header(default="default")):
    tok = (x_user_token or "default").strip() or "default"
    updated = update_channel_project(tok, project_id, is_active=True)
    if not updated:
        raise HTTPException(404, "Series project not found.")
    hydrated, _ = _hydrate_projects(tok, [updated])
    return {"ok": True, "project": hydrated[0]}


@router.post("/api/channel-projects/{project_id}/videos")
def api_manage_channel_project_videos(project_id: int, req: ChannelProjectVideosReq, x_user_token: Optional[str] = Header(default="default")):
    tok = (x_user_token or "default").strip() or "default"
    proj = get_channel_project(tok, project_id)
    if not proj:
        raise HTTPException(404, "Series project not found.")
    items = [dict(it) if isinstance(it, dict) else {"slug": str(it)} for it in (proj.get("video_items") or [])]
    act = (req.action or "").strip().lower()
    slug = (req.slug or "").strip()

    if act == "add":
        if not slug:
            raise HTTPException(400, "slug is required to add a video.")
        updated = link_video_to_channel_project(tok, project_id, slug, title=req.title, video_url=req.video_url, engine=req.engine)
    elif act == "remove":
        items = [it for it in items if it.get("slug") != slug]
        updated = update_channel_project(tok, project_id, video_items=items)
    elif act in ("move_up", "move_down"):
        idx = next((i for i, it in enumerate(items) if it.get("slug") == slug), -1)
        if idx >= 0:
            swap = idx - 1 if act == "move_up" else idx + 1
            if 0 <= swap < len(items):
                items[idx], items[swap] = items[swap], items[idx]
        updated = update_channel_project(tok, project_id, video_items=items)
    elif act == "reorder":
        order = req.ordered_slugs or []
        by_slug = {it.get("slug"): it for it in items}
        new_items = [by_slug[s] for s in order if s in by_slug]
        for it in items:
            if it.get("slug") not in order:
                new_items.append(it)
        updated = update_channel_project(tok, project_id, video_items=new_items)
    else:
        raise HTTPException(400, f"Unsupported action '{req.action}'")

    hydrated, _ = _hydrate_projects(tok, [updated])
    return {"ok": True, "project": hydrated[0]}


@router.delete("/api/channel-projects/{project_id}")
def api_delete_channel_project(project_id: int, x_user_token: Optional[str] = Header(default="default")):
    tok = (x_user_token or "default").strip() or "default"
    if not delete_channel_project(tok, project_id):
        raise HTTPException(404, "Series project not found.")
    return {"ok": True, "deleted": project_id}
