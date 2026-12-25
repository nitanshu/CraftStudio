"""Unified engine-agnostic scene JSON schema & adapter helpers for CraftStudio.

Supports parallel rendering across:
  - "hyperframes" (default; HTML/CSS + GSAP + HyperFrames CLI headless MP4 renderer)
  - "revideo"     (TypeScript makeScene2D + headless @revideo/renderer MP4)
"""
import os
import re
from typing import Any, Optional

CANONICAL_RENDER_ENGINES = ("hyperframes", "revideo")

BYTEBYTEGO_ARCHETYPES = (
    "intro_hero",
    "cluster_hub",
    "roadmap",
    "concept_pill_flow",
    "stacked_anatomy",
    "partition_grid",
    "offset_timeline",
    "comparison_split",
    "outro_summary",
)

_ACCENTS = ("#66fcf1", "#10b981", "#38bdf8", "#f59e0b")
_CRAFTSTUDIO_LOGO = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "static", "craftstudio_logo.png")
)


def normalize_render_engine(engine: Optional[str]) -> str:
    """Normalize UI/API engine aliases into canonical CraftStudio identifiers."""
    raw = (engine or "hyperframes").strip().lower()
    if raw in ("hyperframes", "hyperframe", "html", "three_webgl", "threejs_3d", "threejs", "webgl", ""):
        return "hyperframes"
    if raw in ("revideo", "revideo_2d"):
        return "revideo"
    if raw in ("comfyui_wan22", "wan22", "wan2.2", "wan2_comfyui", "comfyui"):
        return "comfyui_wan22"
    return raw


def _clean_key_points(scene: dict, fallback_title: str = "") -> list[str]:
    """Extract up to 6 concise, non-empty diagram labels strictly from scene JSON fields."""
    pts: list[str] = []
    for raw in (scene.get("key_points") or scene.get("keyPoints") or []):
        if isinstance(raw, dict):
            txt = str(raw.get("label") or raw.get("title") or raw.get("text") or "").strip()
        else:
            txt = str(raw or "").strip()
        txt = re.sub(r"\s+", " ", txt).strip(" -•:")
        if txt and txt not in pts:
            pts.append(txt[:48])
        if len(pts) >= 6:
            break

    if len(pts) < 3:
        nar_clauses = [
            s.strip(" .,:;-")
            for s in re.split(r"[,.;:\n]+", str(scene.get("narration") or scene.get("caption") or ""))
            if len(s.strip()) >= 6
        ]
        for cl in nar_clauses:
            words = cl.split()[:4]
            label = " ".join(words).strip()
            if label and label not in pts:
                pts.append(label[:48])
            if len(pts) >= 4:
                break

    if not pts and fallback_title:
        pts.append(fallback_title[:48])
    return pts[:6]


def select_archetype(scene: dict, idx: int, total: int, prev_archetype: str = "") -> str:
    """Pick a clean visual archetype for a scene without repeating consecutive layouts."""
    explicit = str(scene.get("archetype") or "").strip().lower()
    if explicit in BYTEBYTEGO_ARCHETYPES:
        return explicit

    text = f"{scene.get('scene_title') or scene.get('title') or ''} {scene.get('narration') or ''}".lower()
    candidates: list[str] = []

    if idx == 0 and total >= 2:
        candidates.append("intro_hero")
    if idx == total - 1 and total >= 4:
        candidates.append("outro_summary")

    if any(k in text for k in ("roadmap", "agenda", "overview", "recap", "use case", "essentials", "steps")):
        candidates.append("roadmap")
    if any(k in text for k in ("anatomy", "structure", "format", "layer", "header", "payload", "inside")):
        candidates.append("stacked_anatomy")
    if any(k in text for k in ("partition", "shard", "bucket", "parallel", "queue", "pool", "worker", "group")):
        candidates.append("partition_grid")
    if any(k in text for k in ("offset", "timeline", "checkpoint", "retention", "window", "token", "sequence", "log")):
        candidates.append("offset_timeline")
    if any(k in text for k in (" vs ", "versus", "compare", "before", "after", "replace", "failover", "replica", "limit", "bottleneck")):
        candidates.append("comparison_split")
    if any(k in text for k in ("cluster", "hub", "broker", "router", "gateway", "mesh", "node", "central")):
        candidates.append("cluster_hub")

    rotation = [
        "concept_pill_flow",
        "cluster_hub",
        "stacked_anatomy",
        "partition_grid",
        "offset_timeline",
        "comparison_split",
        "roadmap",
    ]
    candidates.extend([rotation[(idx + j) % len(rotation)] for j in range(len(rotation))])

    for cand in candidates:
        if cand != prev_archetype:
            return cand
    return "concept_pill_flow"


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
    pts = [str(p).strip() for p in (scene.get("key_points") or scene.get("keyPoints") or []) if str(p).strip()]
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
    default_logo = _CRAFTSTUDIO_LOGO if os.path.exists(_CRAFTSTUDIO_LOGO) else ""
    logo_path = str(raw_scene.get("logoPath") if raw_scene.get("logoPath") is not None else default_logo)

    show_hud = bool(raw_scene.get("showHud")) if "showHud" in raw_scene else (ar == "9:16")
    show_captions = bool(raw_scene.get("showCaptions")) if "showCaptions" in raw_scene else (ar == "9:16")

    raw_scenes = raw_scene.get("scenes")
    if isinstance(raw_scenes, list) and raw_scenes:
        norm_scenes = []
        t_cur = 0.0
        prev_arch = ""
        n_total = len(raw_scenes)
        for idx, sc in enumerate(raw_scenes):
            explicit_start = sc.get("startSec")
            explicit_end = sc.get("endSec")
            start_sec = float(explicit_start) if explicit_start is not None else t_cur
            dur = max(1.5, float(sc.get("durationSec") or sc.get("duration") or ((float(explicit_end) - start_sec) if explicit_end is not None else 4.0)))
            end_sec = float(explicit_end) if explicit_end is not None else (start_sec + dur)
            sp_start = float(sc.get("speechStartSec")) if sc.get("speechStartSec") is not None else (start_sec + 0.15)
            sp_end = float(sc.get("speechEndSec")) if sc.get("speechEndSec") is not None else max(sp_start + 0.8, end_sec - 0.3)

            nodes, edges = _extract_generic_nodes(sc, sc.get("title") or sc.get("scene_title") or title)
            caption = str(sc.get("caption") or sc.get("narration") or sc.get("subtitle") or "").strip()
            tk = str(sc.get("takeaway") or global_takeaway or "").strip()[:120]
            arch = select_archetype(sc, idx, n_total, prev_arch)
            prev_arch = arch
            kps = _clean_key_points(sc, sc.get("title") or sc.get("scene_title") or title)
            norm_scenes.append({
                "id": str(sc.get("id") or f"scene_{idx + 1}"),
                "title": str(sc.get("title") or sc.get("scene_title") or title)[:56],
                "subtitle": str(sc.get("subtitle") or badge)[:48],
                "archetype": arch,
                "keyPoints": kps,
                "startSec": round(start_sec, 3),
                "speechStartSec": round(sp_start, 3),
                "speechEndSec": round(sp_end, 3),
                "endSec": round(end_sec, 3),
                "durationSec": round(dur, 3),
                "nodes": nodes,
                "edges": edges,
                "takeaway": tk,
                "caption": caption,
            })
            t_cur = end_sec
        total_dur = max(1.5, round(float(raw_scene.get("durationSec") or t_cur), 3))
    else:
        dur = max(1.5, float(raw_scene.get("durationSec") or raw_scene.get("duration") or 6.0))
        nodes, edges = _extract_generic_nodes(raw_scene, title)
        arch = select_archetype(raw_scene, 0, 1, "")
        kps = _clean_key_points(raw_scene, title)
        norm_scenes = [{
            "id": "scene_1",
            "title": title,
            "subtitle": badge,
            "archetype": arch,
            "keyPoints": kps,
            "startSec": 0.0,
            "speechStartSec": 0.15,
            "speechEndSec": round(max(0.95, dur - 0.3), 3),
            "endSec": round(dur, 3),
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
        "style": str(raw_scene.get("style") or "bytebytego_2d_vector"),
        "showHud": show_hud,
        "showCaptions": show_captions,
        "logoPath": logo_path,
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
    timing: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Convert CraftStudio's plan.json (one scene or whole timeline) to canonical engine JSON."""
    topic = str(plan.get("header_title") or plan.get("topic") or "Explainer").strip()
    badge = str(plan.get("header_badge") or plan.get("context") or "OVERVIEW").strip()
    all_scenes = plan.get("scenes") or []
    ar = "9:16" if str(aspect_ratio).strip() == "9:16" else "16:9"

    beats = (timing.get("beats") if isinstance(timing, dict) else None) or plan.get("beat_timings") or []
    has_exact_beats = isinstance(beats, list) and len(beats) == len(all_scenes) and len(all_scenes) > 0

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
                "style": "bytebytego_2d_vector",
                "showHud": ar == "9:16",
                "showCaptions": ar == "9:16",
                "durationSec": dur,
                "takeaway": " • ".join(str(x) for x in pts[:2]) if pts else str(sc.get("scene_title") or topic),
                "scenes": [{
                    "id": f"scene_{scene_index + 1}",
                    "title": str(sc.get("scene_title") or topic),
                    "subtitle": badge,
                    "archetype": sc.get("archetype"),
                    "durationSec": dur,
                    "key_points": pts,
                    "narration": str(sc.get("narration") or ""),
                    "caption": str(sc.get("narration") or ""),
                    "takeaway": " • ".join(str(x) for x in pts[:2]),
                }],
            },
            aspect_ratio=ar,
            fps=fps,
            audio_path=audio_path,
        )

    compiled_scenes = []
    for idx, sc in enumerate(all_scenes):
        pts = sc.get("key_points") or []
        if has_exact_beats:
            bt = beats[idx]
            dur = float(bt.get("durationSec") or 4.0)
            entry = {
                "id": f"scene_{idx + 1}",
                "title": str(sc.get("scene_title") or bt.get("title") or f"Part {idx + 1}"),
                "subtitle": badge,
                "archetype": sc.get("archetype"),
                "startSec": float(bt.get("startSec") or 0.0),
                "speechStartSec": float(bt.get("speechStartSec") or bt.get("startSec") or 0.0),
                "speechEndSec": float(bt.get("speechEndSec") or bt.get("endSec") or dur),
                "endSec": float(bt.get("endSec") or dur),
                "durationSec": dur,
                "key_points": pts,
                "narration": str(sc.get("narration") or ""),
                "caption": str(sc.get("narration") or ""),
                "takeaway": " • ".join(str(x) for x in pts[:2]),
            }
        else:
            dur = float(durations[idx]) if durations and idx < len(durations) else 8.0
            entry = {
                "id": f"scene_{idx + 1}",
                "title": str(sc.get("scene_title") or f"Part {idx + 1}"),
                "subtitle": badge,
                "archetype": sc.get("archetype"),
                "durationSec": dur,
                "key_points": pts,
                "narration": str(sc.get("narration") or ""),
                "caption": str(sc.get("narration") or ""),
                "takeaway": " • ".join(str(x) for x in pts[:2]),
            }
        compiled_scenes.append(entry)

    payload_in: dict[str, Any] = {
        "title": topic,
        "badge": badge,
        "style": "bytebytego_2d_vector",
        "showHud": ar == "9:16",
        "showCaptions": ar == "9:16",
        "scenes": compiled_scenes,
    }
    if isinstance(timing, dict) and timing.get("totalDurationSec"):
        payload_in["durationSec"] = float(timing["totalDurationSec"])

    return build_scene_payload(
        payload_in,
        aspect_ratio=ar,
        fps=fps,
        audio_path=audio_path,
    )
