"""Module 8: Packaging, Auto-Chapters, Export Pack ZIP & Channel Memory."""
import io
import json
import os
import zipfile
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import StreamingResponse
from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel

from core.config import LOGO_CIRC, PROJECTS_DIR, ffprobe_duration, load_history, save_history
from core.db import log_activity, upsert_project_state
from core.llm import call_llm
from core.schemas import PackageReq

router = APIRouter(tags=["module8"])


def _fmt_chap_ts(sec: float) -> str:
    s = max(0, int(round(sec)))
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _fmt_srt_ts(sec: float) -> str:
    ms_total = max(0, int(round(sec * 1000)))
    h, rem = divmod(ms_total, 3600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _build_chapters_and_srt(pdir: str, plan: dict) -> tuple[str, str]:
    scenes = plan.get("scenes") or []
    timeline = plan.get("timeline")
    if not timeline or len(timeline) != len(scenes):
        timeline = []
        cur = 0.0
        for i, sc in enumerate(scenes):
            cpath = os.path.join(pdir, "clips", sc.get("clip", ""))
            dur = ffprobe_duration(cpath) if os.path.exists(cpath) else 10.0
            timeline.append({
                "id": sc.get("id", i + 1),
                "title": sc.get("scene_title") or f"Scene {i + 1}",
                "start": round(cur, 2),
                "duration": round(dur, 2),
            })
            cur += max(1.0, dur - 0.5)

    chap_lines = []
    last_chap_sec = -10.0
    for idx, item in enumerate(timeline):
        st = float(item.get("start", 0.0))
        if idx == 0:
            st = 0.0
        elif st - last_chap_sec < 10.0:
            continue
        chap_lines.append(f"{_fmt_chap_ts(st)} {item.get('title') or f'Scene {idx + 1}'}")
        last_chap_sec = st
    chapters_txt = "\n".join(chap_lines) if len(chap_lines) >= 3 else "\n".join(
        f"{_fmt_chap_ts(float(it.get('start', 0.0)))} {it.get('title') or f'Scene {i + 1}'}"
        for i, it in enumerate(timeline)
    )

    srt_blocks = []
    for idx, (sc, item) in enumerate(zip(scenes, timeline), 1):
        st = float(item.get("start", 0.0))
        en = st + max(1.5, float(item.get("duration", 10.0)) - 0.4)
        nar = (sc.get("narration") or "").strip()
        if nar:
            srt_blocks.append(f"{idx}\n{_fmt_srt_ts(st)} --> {_fmt_srt_ts(en)}\n{nar}\n")
    return chapters_txt, "\n".join(srt_blocks)


@router.post("/api/module8/package")
def module8_package(req: PackageReq, x_user_token: Optional[str] = Header(default="default")):
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    plan_path = os.path.join(pdir, "plan.json")
    if not os.path.exists(plan_path):
        raise HTTPException(404, "Project plan.json not found")
    with open(plan_path) as f:
        plan = json.load(f)

    changed = False
    for field in ("youtube_title", "youtube_description", "youtube_tags", "instagram_caption"):
        val = getattr(req, field, None)
        if val is not None:
            plan[field] = val
            changed = True
    if changed:
        with open(plan_path, "w") as f:
            json.dump(plan, f, indent=2)

    chapters_txt, _ = _build_chapters_and_srt(pdir, plan)

    if req.approve:
        hist = load_history()
        hist = [h for h in hist if h.get("slug") != req.slug]
        hist.insert(0, {
            "slug": req.slug,
            "topic": plan.get("topic"),
            "context": plan.get("context"),
            "youtube_title": plan.get("youtube_title"),
            "approved_at": datetime.now().isoformat(timespec="seconds"),
        })
        save_history(hist)

    v16 = f"/projects/{req.slug}/{req.slug}_youtube_16x9.mp4" if os.path.exists(os.path.join(pdir, f"{req.slug}_youtube_16x9.mp4")) else ""
    v9 = f"/projects/{req.slug}/{req.slug}_reels_9x16.mp4" if os.path.exists(os.path.join(pdir, f"{req.slug}_reels_9x16.mp4")) else ""
    vfixed = f"/projects/{req.slug}/{req.slug}_fixed.mp4" if os.path.exists(os.path.join(pdir, f"{req.slug}_fixed.mp4")) else ""
    v_best = vfixed or v16 or v9
    if not v_best and os.path.isdir(pdir):
        for fn in sorted(os.listdir(pdir)):
            if fn.endswith(".mp4") and not fn.startswith("_"):
                v_best = f"/projects/{req.slug}/{fn}"
                break

    res = {
        "slug": req.slug,
        "youtube_title": plan.get("youtube_title"),
        "youtube_description": plan.get("youtube_description"),
        "youtube_tags": plan.get("youtube_tags"),
        "instagram_caption": plan.get("instagram_caption"),
        "chapters_txt": chapters_txt,
        "magic_shorts": plan.get("magic_shorts") or [],
        "packaging_lab": plan.get("packaging_lab"),
        "video_16x9": v16,
        "video_9x16": v9,
        "video_fixed": vfixed,
        "video_preview_url": v_best,
        "export_zip_url": f"/api/module8/export/{req.slug}",
        "history": load_history(),
    }
    log_activity(x_user_token, "module8_package", "package_approve" if req.approve else "package_preview", topic_or_context=plan.get("topic", req.slug), slug=req.slug, payload=res)
    if req.approve:
        upsert_project_state(
            x_user_token,
            slug=req.slug,
            title=plan.get("youtube_title") or plan.get("topic") or req.slug,
            status="live",
            last_module="module8_package",
            last_action="published_live",
            video_url=v_best,
        )
    return res


class PackagingLabReq(BaseModel):
    slug: str


class ThumbnailReq(BaseModel):
    slug: str
    overlay_text: str = ""
    badge_text: str = "SYSTEM DESIGN"


@router.post("/api/module8/packaging-lab")
def module8_packaging_lab(req: PackagingLabReq, x_user_token: Optional[str] = Header(default="default")):
    """Generate CTR-ranked A/B title variants, SEO tags, pinned comment, and Thumbnail Studio concepts."""
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    plan_path = os.path.join(pdir, "plan.json")
    if not os.path.exists(plan_path):
        raise HTTPException(404, "Project plan.json not found")
    with open(plan_path) as f:
        plan = json.load(f)

    topic = plan.get("topic") or req.slug
    context = plan.get("context") or "System Design"
    summary = " ".join((s.get("scene_title") or "") for s in (plan.get("scenes") or [])[:6])

    prompt = f"""You are a YouTube CTR & SEO Packaging Strategist for a technical channel (DistributedCraft).
Topic: "{topic}" (Context: "{context}", Key beats: {summary})

Return strict JSON ONLY:
{{
  "title_variants": [
    {{"title": "Punchy <60-char curiosity/architecture title", "predicted_ctr_score": 88, "angle": "Curiosity Gap"}},
    {{"title": "How X Actually Scales (Deep Dive)", "predicted_ctr_score": 84, "angle": "Mechanism"}},
    {{"title": "Why Single-Node X Fails at Scale", "predicted_ctr_score": 81, "angle": "Pain Point"}},
    {{"title": "X Architecture Explained Visually", "predicted_ctr_score": 78, "angle": "Visual Clarity"}}
  ],
  "seo_tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6"],
  "pinned_comment": "Engaging question for viewers in the comments",
  "thumbnail_concepts": [
    {{
      "concept_name": "High-Contrast Architecture Split",
      "overlay_text": "1-HOP ROUTING",
      "emotion_trigger": "Clarity + Speed",
      "predicted_ctr_score": 89,
      "visual_prompt": "Dark obsidian (#07080c) 3D glass server cluster, glowing cyan (#66fcf1) beam vs crossed-out red proxy"
    }},
    {{
      "concept_name": "Failure vs Quorum Shield",
      "overlay_text": "ZERO DOWNTIME",
      "emotion_trigger": "Resilience",
      "predicted_ctr_score": 85,
      "visual_prompt": "Red X over crashed primary node, emerald shield ring around promoted replica"
    }},
    {{
      "concept_name": "Scale Bottleneck Metric",
      "overlay_text": "1M OPS/SEC",
      "emotion_trigger": "Scale Proof",
      "predicted_ctr_score": 82,
      "visual_prompt": "Glowing neon throughput counter over 3-shard 3D topology"
    }}
  ]
}}"""
    lab = None
    raw = call_llm(prompt, json_mode=True, token=x_user_token)
    if raw:
        try:
            parsed = json.loads(raw)
            if "title_variants" in parsed and "thumbnail_concepts" in parsed:
                lab = parsed
        except Exception:
            lab = None

    if not lab:
        short_topic = topic[:36]
        lab = {
            "title_variants": [
                {"title": f"How {short_topic} Actually Works", "predicted_ctr_score": 87, "angle": "Mechanism"},
                {"title": f"Why {short_topic} Beats Traditional Scaling", "predicted_ctr_score": 84, "angle": "Contrast"},
                {"title": f"{short_topic} Explained in 3D", "predicted_ctr_score": 81, "angle": "Visual Clarity"},
                {"title": f"The Secret Behind {short_topic}", "predicted_ctr_score": 78, "angle": "Curiosity"},
            ],
            "seo_tags": [topic.lower(), context.lower(), "system design", "distributed systems", "architecture", "engineering"],
            "pinned_comment": f"Which part of {topic} surprised you most? Drop your architecture questions below!",
            "thumbnail_concepts": [
                {
                    "concept_name": "Obsidian 3D Cluster Split",
                    "overlay_text": "HOW IT SCALES",
                    "emotion_trigger": "Clarity",
                    "predicted_ctr_score": 88,
                    "visual_prompt": f"Dark obsidian (#07080c) 3D glass nodes for {topic} with glowing cyan (#66fcf1) data beams",
                },
                {
                    "concept_name": "Bottleneck vs Solution",
                    "overlay_text": "ZERO BOTTLENECK",
                    "emotion_trigger": "Curiosity",
                    "predicted_ctr_score": 84,
                    "visual_prompt": f"Red overloaded single node vs emerald 3-shard cluster for {topic}",
                },
                {
                    "concept_name": "Failover Guardrail",
                    "overlay_text": "99.99% UPTIME",
                    "emotion_trigger": "Reliability",
                    "predicted_ctr_score": 81,
                    "visual_prompt": f"Emerald shield ring protecting 3D glass server cluster for {topic}",
                },
            ],
        }

    plan["packaging_lab"] = lab
    with open(plan_path, "w") as f:
        json.dump(plan, f, indent=2)
    log_activity(x_user_token, "module8_package", "packaging_lab", topic_or_context=topic, slug=req.slug, payload=lab)
    return {"slug": req.slug, **lab}


@router.post("/api/module8/thumbnail")
def module8_generate_thumbnail(req: ThumbnailReq):
    """Render a 1280x720 DistributedCraft dark-obsidian Thumbnail PNG."""
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    plan_path = os.path.join(pdir, "plan.json")
    if not os.path.exists(plan_path):
        raise HTTPException(404, "Project plan.json not found")
    with open(plan_path) as f:
        plan = json.load(f)

    out_png = os.path.join(pdir, f"{req.slug}_thumbnail.png")
    img = Image.new("RGBA", (1280, 720), (7, 8, 12, 255))
    draw = ImageDraw.Draw(img)

    # Subtle cyan perspective grid lines
    for x in range(0, 1280, 80):
        draw.line([(x, 0), (x, 720)], fill=(102, 252, 241, 18), width=1)
    for y in range(0, 720, 80):
        draw.line([(0, y), (1280, y)], fill=(102, 252, 241, 18), width=1)

    # Accent 3D glass-style node boxes on the right
    for idx, (bx, by, col) in enumerate([(820, 170, (102, 252, 241, 200)), (990, 290, (16, 185, 129, 200)), (810, 410, (102, 252, 241, 200))]):
        draw.rounded_rectangle([bx, by, bx + 190, by + 110], radius=16, fill=(14, 24, 34, 220), outline=col, width=3)
        draw.text((bx + 24, by + 42), f"NODE 0{idx + 1}", font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 24), fill=col)
    draw.line([(915, 280), (1085, 290)], fill=(102, 252, 241, 180), width=4)
    draw.line([(1085, 400), (905, 410)], fill=(16, 185, 129, 180), width=4)

    f_badge = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 26)
    f_big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 72)
    f_sub = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 34)

    badge = (req.badge_text or plan.get("header_badge") or "SYSTEM DESIGN").upper()[:28]
    draw.rounded_rectangle([70, 90, 70 + min(640, len(badge) * 18 + 48), 146], radius=12, fill=(14, 34, 42, 240), outline=(102, 252, 241, 220), width=2)
    draw.text((92, 104), badge, font=f_badge, fill=(102, 252, 241, 255))

    overlay = (req.overlay_text or plan.get("header_title") or plan.get("topic") or req.slug).upper()[:34]
    words = overlay.split()
    lines, cur = [], ""
    for w in words:
        if len(cur + " " + w) <= 16:
            cur = (cur + " " + w).strip()
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    y_txt = 200
    for ln in lines[:3]:
        draw.text((70, y_txt), ln, font=f_big, fill=(244, 244, 245, 255))
        y_txt += 88

    draw.text((70, 560), "DistributedCraft", font=f_sub, fill=(16, 185, 129, 255))
    if os.path.exists(LOGO_CIRC):
        lg = Image.open(LOGO_CIRC).convert("RGBA").resize((90, 90), Image.Resampling.LANCZOS)
        img.paste(lg, (1120, 570), lg)

    img.convert("RGB").save(out_png, "PNG")
    return {"slug": req.slug, "thumbnail_url": f"/projects/{req.slug}/{req.slug}_thumbnail.png"}


@router.get("/api/module8/export/{slug}")
def module8_export_zip(slug: str):
    pdir = os.path.join(PROJECTS_DIR, slug)
    plan_path = os.path.join(pdir, "plan.json")
    if not os.path.exists(plan_path):
        raise HTTPException(404, "Project plan.json not found")
    with open(plan_path) as f:
        plan = json.load(f)

    chapters_txt, srt_txt = _build_chapters_and_srt(pdir, plan)
    yt_title = plan.get("youtube_title") or plan.get("topic") or slug
    yt_desc = plan.get("youtube_description") or ""
    yt_tags = plan.get("youtube_tags") or ""
    ig_cap = plan.get("instagram_caption") or ""

    youtube_txt = (
        f"TITLE:\n{yt_title}\n\n"
        f"DESCRIPTION:\n{yt_desc}\n\n"
        f"CHAPTERS:\n{chapters_txt}\n\n"
        f"TAGS:\n{yt_tags}\n"
    )
    social_md = (
        f"# Social Distribution Copy — {yt_title}\n\n"
        f"## YouTube Shorts / Instagram Reels\n{ig_cap}\n\n"
        f"## X / Twitter\n{yt_title}\n\n{chapters_txt}\n\n"
        f"## LinkedIn\nNew visual breakdown: {yt_title}\n\n{yt_desc}\n"
    )
    manifest = {
        "slug": slug,
        "topic": plan.get("topic"),
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "files": ["youtube.txt", "chapters.txt", "captions.srt", "social_copy.md"],
    }

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname in (f"{slug}_youtube_16x9.mp4", f"{slug}_reels_9x16.mp4", f"{slug}_thumbnail.png"):
            fpath = os.path.join(pdir, fname)
            if os.path.exists(fpath):
                zf.write(fpath, arcname=fname)
                manifest["files"].append(fname)
        for sw in (plan.get("magic_shorts") or []):
            sname = f"{slug}_short_{sw.get('id')}.mp4"
            spath = os.path.join(pdir, sname)
            if os.path.exists(spath):
                zf.write(spath, arcname=sname)
                manifest["files"].append(sname)
        zf.writestr("youtube.txt", youtube_txt)
        zf.writestr("chapters.txt", chapters_txt)
        zf.writestr("captions.srt", srt_txt)
        zf.writestr("social_copy.md", social_md)
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))

    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{slug}_export_pack.zip"'},
    )


@router.get("/api/history")
def get_history():
    return {"history": load_history()}
