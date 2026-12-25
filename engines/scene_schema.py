"""Unified engine-agnostic scene JSON schema & adapter helpers for CraftStudio.

Supports parallel rendering across:
  - "three_webgl" (default; wraps existing Three.js / WebGL 3D engine)
  - "hyperframes" (HTML/CSS + GSAP + HyperFrames CLI headless MP4 renderer)
  - "revideo"     (TypeScript makeScene2D + headless @revideo/renderer MP4)
"""
import re
from typing import Any, Optional

CANONICAL_RENDER_ENGINES = ("three_webgl", "hyperframes", "revideo")

_ACCENTS = ("#66fcf1", "#10b981", "#38bdf8", "#f59e0b")


def normalize_render_engine(engine: Optional[str]) -> str:
    """Normalize UI/API engine aliases into canonical CraftStudio identifiers."""
    raw = (engine or "three_webgl").strip().lower()
    if raw in ("three_webgl", "threejs_3d", "threejs", "webgl", ""):
        return "three_webgl"
    if raw in ("hyperframes", "hyperframe", "html"):
        return "hyperframes"
    if raw in ("revideo", "revideo_2d"):
        return "revideo"
    if raw in ("comfyui_wan22", "wan22", "wan2.2", "wan2_comfyui", "comfyui"):
        return "comfyui_wan22"
    return raw


def _extract_generic_nodes(scene: dict, fallback_topic: str) -> tuple[list[dict], list[list[int]]]:
    """Derive 3 non-hardcoded pipeline/architecture nodes strictly from scene JSON fields."""
    raw_nodes = scene.get("nodes")
    if isinstance(raw_nodes, list) and len(raw_nodes) >= 2:
        nodes = []
        for idx, nd in enumerate(raw_nodes[:4]):
            nodes.append({
                "id": str(nd.get("id") or f"n{idx + 1}"),
                "label": str(nd.get("label") or f"Stage {idx + 1}")[:24],
                "sublabel": str(nd.get("sublabel") or nd.get("sub") or "ACTIVE")[:24],
                "accent": str(nd.get("accent") or nd.get("color") or _ACCENTS[idx % len(_ACCENTS)]),
            })
        raw_edges = scene.get("edges")
        if isinstance(raw_edges, list) and raw_edges:
            edges = [[int(e[0]), int(e[1])] for e in raw_edges if isinstance(e, (list, tuple)) and len(e) == 2]
        else:
            edges = [[i, i + 1] for i in range(len(nodes) - 1)]
        return nodes, edges

    # Build strictly from scene key_points / title / narration keywords — never domain-hardcoded
    pts = [str(p).strip() for p in (scene.get("key_points") or []) if str(p).strip()]
    if len(pts) < 3:
        nar_clauses = [
            s.strip(" .,:;-")
            for s in re.split(r"[,.;:\n]+", str(scene.get("narration") or ""))
            if len(s.strip()) >= 4
        ]
        for cl in nar_clauses:
            words = cl.split()[:3]
            label = " ".join(words)
            if label and label not in pts:
                pts.append(label)
            if len(pts) >= 3:
                break

    base_title = str(scene.get("scene_title") or scene.get("title") or fallback_topic or "Component").strip()
    defaults = [
        base_title[:22],
        "Process Step",
        "Verified Output",
    ]
    labels = [(pts[i] if i < len(pts) else defaults[i])[:22] for i in range(3)]
    sublabels = ["STAGE 01", "STAGE 02", "STAGE 03"]

    nodes = [
        {
            "id": f"node_{i + 1}",
            "label": labels[i],
            "sublabel": sublabels[i],
            "accent": _ACCENTS[i % len(_ACCENTS)],
        }
        for i in range(3)
    ]
    edges = [[0, 1], [1, 2]]
    return nodes, edges


def build_scene_payload(
    raw_scene: dict,
    aspect_ratio: str = "16:9",
    fps: int = 30,
    audio_path: str = "",
) -> dict[str, Any]:
    """Validate and normalize an explicit generic scene JSON payload for HyperFrames & Revideo."""
    ar = "9:16" if str(aspect_ratio).strip() == "9:16" else "16:9"
    width, height = (1080, 1920) if ar == "9:16" else (1920, 1080)

    title = str(raw_scene.get("title") or raw_scene.get("header_title") or "Untitled Explainer")[:64]
    badge = str(raw_scene.get("badge") or raw_scene.get("header_badge") or "VISUAL BREAKDOWN")[:36]
    global_takeaway = str(raw_scene.get("takeaway") or "").strip()[:120]

    raw_scenes = raw_scene.get("scenes")
    if isinstance(raw_scenes, list) and raw_scenes:
        norm_scenes = []
        t_cur = 0.0
        for idx, sc in enumerate(raw_scenes):
            dur = max(1.5, float(sc.get("durationSec") or sc.get("duration") or 4.0))
            nodes, edges = _extract_generic_nodes(sc, sc.get("title") or sc.get("scene_title") or title)
            caption = str(sc.get("caption") or sc.get("narration") or sc.get("subtitle") or "").strip()
            tk = str(sc.get("takeaway") or global_takeaway or "").strip()[:120]
            norm_scenes.append({
                "id": str(sc.get("id") or f"scene_{idx + 1}"),
                "title": str(sc.get("title") or sc.get("scene_title") or title)[:56],
                "subtitle": str(sc.get("subtitle") or badge)[:48],
                "startSec": round(t_cur, 3),
                "durationSec": round(dur, 3),
                "nodes": nodes,
                "edges": edges,
                "takeaway": tk,
                "caption": caption,
            })
            t_cur += dur
        total_dur = max(1.5, round(float(raw_scene.get("durationSec") or t_cur), 3))
    else:
        dur = max(1.5, float(raw_scene.get("durationSec") or raw_scene.get("duration") or 6.0))
        nodes, edges = _extract_generic_nodes(raw_scene, title)
        norm_scenes = [{
            "id": "scene_1",
            "title": title,
            "subtitle": badge,
            "startSec": 0.0,
            "durationSec": round(dur, 3),
            "nodes": nodes,
            "edges": edges,
            "takeaway": global_takeaway or str(raw_scene.get("caption") or "")[:120],
            "caption": str(raw_scene.get("caption") or raw_scene.get("narration") or "").strip(),
        }]
        total_dur = round(dur, 3)

    captions = raw_scene.get("captions")
    if not isinstance(captions, list) or not captions:
        captions = [
            {
                "start": sc["startSec"],
                "end": round(sc["startSec"] + sc["durationSec"], 3),
                "text": sc["caption"],
            }
            for sc in norm_scenes
            if sc.get("caption")
        ]

    return {
        "title": title,
        "badge": badge,
        "aspectRatio": ar,
        "width": width,
        "height": height,
        "fps": max(15, min(60, int(fps or raw_scene.get("fps") or 30))),
        "durationSec": total_dur,
        "takeaway": global_takeaway or norm_scenes[-1].get("takeaway", ""),
        "audioPath": str(audio_path or raw_scene.get("audioPath") or ""),
        "captions": captions,
        "scenes": norm_scenes,
    }


def plan_to_engine_scene(
    plan: dict,
    aspect_ratio: str = "16:9",
    scene_index: Optional[int] = None,
    durations: Optional[list[float]] = None,
    audio_path: str = "",
    fps: int = 30,
) -> dict[str, Any]:
    """Convert CraftStudio's plan.json (one scene or whole timeline) to canonical engine JSON."""
    topic = str(plan.get("header_title") or plan.get("topic") or "Explainer").strip()
    badge = str(plan.get("header_badge") or plan.get("context") or "OVERVIEW").strip()
    all_scenes = plan.get("scenes") or []

    if scene_index is not None:
        sc = all_scenes[scene_index] if 0 <= scene_index < len(all_scenes) else {}
        dur = (
            float(durations[scene_index])
            if durations and 0 <= scene_index < len(durations)
            else max(4.0, round(len(str(sc.get("narration") or "").split()) / 2.3 + 1.0, 1))
        )
        pts = sc.get("key_points") or []
        return build_scene_payload(
            {
                "title": str(sc.get("scene_title") or topic),
                "badge": badge,
                "durationSec": dur,
                "takeaway": " • ".join(str(x) for x in pts[:2]) if pts else str(sc.get("scene_title") or topic),
                "scenes": [{
                    "id": f"scene_{scene_index + 1}",
                    "title": str(sc.get("scene_title") or topic),
                    "subtitle": badge,
                    "durationSec": dur,
                    "key_points": pts,
                    "narration": str(sc.get("narration") or ""),
                    "caption": str(sc.get("narration") or ""),
                    "takeaway": " • ".join(str(x) for x in pts[:2]),
                }],
            },
            aspect_ratio=aspect_ratio,
            fps=fps,
            audio_path=audio_path,
        )

    compiled_scenes = []
    for idx, sc in enumerate(all_scenes):
        dur = float(durations[idx]) if durations and idx < len(durations) else 8.0
        pts = sc.get("key_points") or []
        compiled_scenes.append({
            "id": f"scene_{idx + 1}",
            "title": str(sc.get("scene_title") or f"Part {idx + 1}"),
            "subtitle": badge,
            "durationSec": dur,
            "key_points": pts,
            "narration": str(sc.get("narration") or ""),
            "caption": str(sc.get("narration") or ""),
            "takeaway": " • ".join(str(x) for x in pts[:2]),
        })

    return build_scene_payload(
        {
            "title": topic,
            "badge": badge,
            "scenes": compiled_scenes,
        },
        aspect_ratio=aspect_ratio,
        fps=fps,
        audio_path=audio_path,
    )

