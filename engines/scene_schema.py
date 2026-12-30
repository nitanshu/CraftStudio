"""Unified engine-agnostic scene JSON schema, strict validation & copy rules for CraftStudio.

Supports parallel rendering across:
  - "hyperframes" (HTML/CSS + GSAP + HyperFrames CLI headless MP4 renderer)
  - "revideo"     (TypeScript makeScene2D + headless @revideo/renderer MP4)
"""
import logging
import os
import re
from typing import Any, Optional

from core.config import LOGO_CIRC

logger = logging.getLogger(__name__)

CANONICAL_RENDER_ENGINES = ("hyperframes", "revideo", "remotion")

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
    "kids_math_add",
    "kids_alphabet_cards",
    "kids_counting_grid",
    "kids_english_speak",
)

_ACCENTS = ("#66fcf1", "#10b981", "#38bdf8", "#f59e0b")
_DISTRIBUTED_CRAFT_LOGO = LOGO_CIRC if os.path.exists(LOGO_CIRC) else os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "static", "distributed_craft_logo.png")
)

_PLACEHOLDER_RE = re.compile(
    r"(?:^|\b)(?:stage\s*\d+|cursor|payload|header|meta)(?:\b|$)|\[\s*\d+\s*\]",
    re.IGNORECASE,
)

_ARCHETYPE_ENUM_NAMES = {
    "intro_hero",
    "cluster_hub",
    "roadmap",
    "concept_pill_flow",
    "stacked_anatomy",
    "partition_grid",
    "offset_timeline",
    "comparison_split",
    "outro_summary",
    "components",
    "kids_math_add",
    "kids_alphabet_cards",
    "kids_counting_grid",
    "kids_english_speak",
}

_GENERIC_HEADER_NAMES = {
    "introduction",
    "overview",
    "conclusion",
    "timeline",
    "summary",
    "opening hook",
    "opening_hook",
    "hook",
    "opening",
    "intro",
    "body beat",
    "body",
    "sign in",
    "sign_in",
    "my take",
    "my_take",
    "boundary condition",
    "real failure mode",
    "failure mode",
    "close",
    "outro",
    "end screen",
    "topic-specific headline",
}

_META_TITLE_PREFIX_RE = re.compile(
    r"^(?:opening\s*hook|hook|body\s*beat|case\s*study|scene|slide|step|part|"
    r"boundary\s*condition|real\s*failure\s*mode|sign[- ]?in|my\s*take)"
    r"(?:\s+#?\d+)?\s*[:\-–]\s*",
    re.IGNORECASE,
)

_DANGLING_TAIL_WORDS = {
    "for", "and", "or", "of", "to", "with", "in", "on", "at", "by", "from", "the", "a", "an", "into", "vs",
}


def _strip_dangling_tail(text: str) -> str:
    tokens = (text or "").split()
    while len(tokens) > 1 and tokens[-1].lower().strip(",;:-–.") in _DANGLING_TAIL_WORDS:
        tokens.pop()
    return " ".join(tokens).strip(" ,;:-–")


def _is_archetype_or_generic_title(text: str) -> bool:
    clean = re.sub(r"\s*\(\d+\)\s*$", "", (text or "").strip().lower())
    clean = re.sub(r"[:\-–]+$", "", clean).strip()
    clean_u = clean.replace("-", "_").replace(" ", "_")
    return clean_u in _ARCHETYPE_ENUM_NAMES or clean in _GENERIC_HEADER_NAMES


def _derive_scene_title(raw_title: str, sc: dict, fallback_topic: str, idx: int) -> str:
    """Guarantee a real UPPERCASE slide title and never leak archetype enum names or meta labels."""
    cand = _META_TITLE_PREFIX_RE.sub("", str(raw_title or "").strip()).strip()
    cand = _strip_dangling_tail(cand)
    if cand and not _is_archetype_or_generic_title(cand) and not _is_placeholder_text(cand):
        return cand.upper()[:56]
    sub = _strip_dangling_tail(cap_label_words(sc.get("subtitle") or "", max_words=5))
    if sub and not _is_archetype_or_generic_title(sub) and not _is_placeholder_text(sub):
        return sub.upper()[:56]
    if idx == 0 and fallback_topic and not _is_archetype_or_generic_title(fallback_topic):
        return _strip_dangling_tail(cap_label_words(fallback_topic, max_words=6)).upper()[:56]
    for raw_kp in (sc.get("key_points") or sc.get("keyPoints") or []):
        kp = raw_kp.get("label") if isinstance(raw_kp, dict) else str(raw_kp or "")
        kp = _strip_dangling_tail(cap_label_words(_META_TITLE_PREFIX_RE.sub("", kp), max_words=5))
        if kp and not _is_archetype_or_generic_title(kp) and not _is_placeholder_text(kp):
            return kp.upper()[:56]
    narr_words = [
        w.strip(".,!?:;\"'()")
        for w in str(sc.get("narration") or sc.get("caption") or "").split()
        if len(w.strip(".,!?:;\"'()")) >= 3
    ]
    if narr_words:
        return _strip_dangling_tail(" ".join(narr_words[:5])).upper()[:56]
    return f"{fallback_topic} PART {idx + 1}".upper()[:56]


def normalize_render_engine(engine: Optional[str]) -> str:
    """Normalize UI/API engine aliases into canonical CraftStudio identifiers."""
    raw = (engine or "hyperframes").strip().lower()
    if raw in ("hyperframes", "hyperframe", "html", "three_webgl", "threejs_3d", "threejs", "webgl", ""):
        return "hyperframes"
    if raw in ("revideo", "revideo_2d"):
        return "revideo"
    if raw in ("remotion", "remotion_ts", "remotion_2d", "remotion_data"):
        return "remotion"
    return raw


def _content_words(text: str) -> list[str]:
    return [w for w in text.split() if w not in ("->", "→", "&", "/", "•", "-")]


def cap_label_words(text: Any, max_words: int = 5) -> str:
    """Trim diagram/card text to a crisp label while preserving currency/metric phrases intact."""
    cleaned = re.sub(r"[…\.]{2,}", "", str(text or "")).strip(" -•:.,;")
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        return ""
    # Do not truncate phrases containing currency symbols, percentages, or units mid-stat.
    has_metric = bool(re.search(r"[₹$€£%]|\bLPA\b|\bYoY\b", cleaned, re.IGNORECASE))
    limit = max(max_words, 9) if has_metric else max_words
    tokens = cleaned.split()
    kept: list[str] = []
    content_count = 0
    for tok in tokens:
        is_conn = tok in ("->", "→", "&", "/", "•", "-")
        if not is_conn:
            if content_count >= limit:
                break
            content_count += 1
        kept.append(tok)
    return _strip_dangling_tail(" ".join(kept).strip(" ,;:-"))


def _is_placeholder_text(text: str) -> bool:
    s = (text or "").strip()
    if not s:
        return False
    if s.upper() == "KEY":
        return True
    clean_u = re.sub(r"\s*\(\d+\)\s*$", "", s.lower()).replace("-", "_").replace(" ", "_")
    if clean_u in _ARCHETYPE_ENUM_NAMES:
        return True
    return bool(_PLACEHOLDER_RE.search(s))


def _norm_label_key(text: str) -> str:
    return re.sub(r"[^\w\u0900-\u097F]+", "", str(text or "").lower())


def _dedupe_labels(items: list[str], max_items: int = 8, max_words: int = 5) -> list[str]:
    """Deduplicate non-empty labels case-insensitively and drop any banned placeholder strings."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in items:
        label = cap_label_words(raw, max_words=max_words)
        if not label or _is_placeholder_text(label):
            continue
        norm = _norm_label_key(label)
        if not norm or norm in seen:
            continue
        seen.add(norm)
        out.append(label)
        if len(out) >= max_items:
            break
    return out


def _clean_key_points(scene: dict, fallback_title: str = "") -> list[str]:
    """Extract explicit, deduplicated 3-5 word labels strictly from key_points/nodes (never inject narration)."""
    raw_items: list[str] = []
    for raw in (scene.get("key_points") or scene.get("keyPoints") or []):
        if isinstance(raw, dict):
            txt = str(raw.get("label") or raw.get("title") or raw.get("text") or "").strip()
        else:
            txt = str(raw or "").strip()
        if txt:
            raw_items.append(txt)

    if not raw_items and isinstance(scene.get("nodes"), list):
        for nd in scene["nodes"]:
            if isinstance(nd, dict) and nd.get("label"):
                raw_items.append(str(nd["label"]))

    pts = _dedupe_labels(raw_items, max_items=8, max_words=5)
    if not pts and fallback_title:
        fb = cap_label_words(fallback_title, max_words=5)
        if fb and not _is_placeholder_text(fb):
            pts = [fb]
    return pts


def select_archetype(scene: dict, idx: int, total: int, prev_archetype: str = "") -> str:
    """Pick a clean visual archetype without repeating consecutive layouts."""
    explicit = str(scene.get("archetype") or "").strip().lower()
    if explicit in BYTEBYTEGO_ARCHETYPES:
        return explicit

    text = f"{scene.get('scene_title') or scene.get('title') or ''} {scene.get('narration') or ''}".lower()
    candidates: list[str] = []

    if idx == total - 1 and total >= 3:
        candidates.append("outro_summary")
    if idx == 0 and total >= 2 and any(k in text for k in ("vs", "flip", "slow", "fast", "compare", "disk")):
        candidates.append("comparison_split")
    elif idx == 0 and total >= 2:
        candidates.append("intro_hero")

    if any(k in text for k in (" vs ", "versus", "compare", "before", "after", "flips", "disk")):
        candidates.append("comparison_split")
    if any(k in text for k in ("anatomy", "structure", "format", "key-value", "string", "hash", "sorted set")):
        candidates.append("stacked_anatomy")
    if any(k in text for k in ("use case", "roadmap", "agenda", "caching", "session", "leaderboard")):
        candidates.append("roadmap")
    if any(k in text for k in ("ecosystem", "libraries", "cluster", "hub", "broker", "router", "python", "node")):
        candidates.append("cluster_hub")
    if any(k in text for k in ("scal", "shard", "partition", "bucket", "split", "worker")):
        candidates.append("partition_grid")
    if any(k in text for k in ("reliab", "replica", "failover", "persistence", "snapshot", "checkpoint")):
        candidates.append("offset_timeline")

    rotation = [
        "comparison_split",
        "stacked_anatomy",
        "roadmap",
        "concept_pill_flow",
        "cluster_hub",
        "partition_grid",
        "offset_timeline",
    ]
    candidates.extend([rotation[(idx + j) % len(rotation)] for j in range(len(rotation))])

    for cand in candidates:
        if cand != prev_archetype:
            return cand
    return "concept_pill_flow"


def _extract_generic_nodes(scene: dict) -> tuple[list[dict], list[list[int]]]:
    """Extract only explicit, deduplicated diagram nodes from scene JSON (never pad placeholders)."""
    raw_nodes = scene.get("nodes")
    if isinstance(raw_nodes, list) and raw_nodes:
        nodes: list[dict] = []
        seen: set[str] = set()
        for idx, nd in enumerate(raw_nodes[:8]):
            if not isinstance(nd, dict):
                continue
            label = cap_label_words(nd.get("label") or "", max_words=5)
            if not label or _is_placeholder_text(label):
                continue
            norm = _norm_label_key(label)
            if not norm or norm in seen:
                continue
            seen.add(norm)
            sub = cap_label_words(nd.get("sublabel") or nd.get("sub") or "", max_words=5)
            if _is_placeholder_text(sub):
                sub = ""
            nodes.append({
                "id": str(nd.get("id") or f"n{len(nodes) + 1}"),
                "label": label,
                "sublabel": sub,
                "accent": str(nd.get("accent") or nd.get("color") or _ACCENTS[idx % len(_ACCENTS)]),
            })
        raw_edges = scene.get("edges")
        if isinstance(raw_edges, list) and raw_edges:
            edges = [
                [int(e[0]), int(e[1])]
                for e in raw_edges
                if isinstance(e, (list, tuple)) and len(e) == 2
                and 0 <= int(e[0]) < len(nodes) and 0 <= int(e[1]) < len(nodes)
            ]
        else:
            edges = [[i, i + 1] for i in range(max(0, len(nodes) - 1))]
        return nodes, edges

    pts = _clean_key_points(scene)
    nodes = [
        {
            "id": f"node_{i + 1}",
            "label": lbl,
            "sublabel": "",
            "accent": _ACCENTS[i % len(_ACCENTS)],
        }
        for i, lbl in enumerate(pts[:8])
    ]
    edges = [[i, i + 1] for i in range(max(0, len(nodes) - 1))]
    return nodes, edges


def compute_word_reveal_times(
    narration: str,
    labels: list[str],
    speech_start: float,
    speech_end: float,
    *,
    strict_word_timing: bool = False,
) -> list[float]:
    """Compute crisp progressive reveal timestamps anchored immediately at slide entry."""
    if not labels:
        return []
    span = max(0.8, float(speech_end) - float(speech_start))
    # First element ALWAYS anchors immediately so the slide never starts empty
    first_t = round(speech_start + 0.06, 3)
    if len(labels) == 1:
        return [first_t]

    words = re.findall(r"[\w\u0900-\u097F.+#/-]+", (narration or "").lower())
    n_words = max(1, len(words))
    # Non-list slides finish building within the first ~45% of speech (max 3.4s) so diagrams never lag behind
    early_cap = speech_start + (span * 0.88 if strict_word_timing else min(3.4, span * 0.45))

    times: list[float] = [first_t]
    for idx in range(1, len(labels)):
        lbl = labels[idx]
        tokens = [t for t in re.findall(r"[\w\u0900-\u097F]+", lbl.lower()) if len(t) >= 2]
        matched_pos: Optional[int] = None
        if strict_word_timing:
            for tok in tokens:
                for wi, w in enumerate(words):
                    if tok in w:
                        matched_pos = wi
                        break
                if matched_pos is not None:
                    break
        if matched_pos is not None:
            frac = max(0.06, min(0.86, matched_pos / n_words))
            t_sec = speech_start + frac * span
        else:
            frac = idx / max(1, len(labels) - 1)
            t_sec = (speech_start + 0.25) + frac * max(0.4, early_cap - (speech_start + 0.25))
        times.append(round(min(early_cap, t_sec), 3))

    for i in range(1, len(times)):
        min_gap = 0.22 if strict_word_timing else 0.32
        if times[i] <= times[i - 1] + 0.08:
            times[i] = round(min(speech_end - 0.15, times[i - 1] + min_gap), 3)
    return times


def validate_scene_payload(
    payload: dict[str, Any],
    *,
    strict: bool = True,
    min_tail_sec: Optional[float] = None,
) -> list[str]:
    """Validate slide headers, deduplication, copy length, placeholders, and optional audio tail."""
    issues: list[str] = []
    scenes = payload.get("scenes") or []
    if not scenes:
        issues.append("Payload contains zero scenes.")

    seen_headers: set[str] = set()
    for idx, sc in enumerate(scenes):
        raw_title = str(sc.get("title") or "").strip()
        if not raw_title:
            issues.append(f"Slide {idx + 1} is missing a header title.")
            continue
        if raw_title != raw_title.upper():
            issues.append(f"Slide {idx + 1} header '{raw_title}' is not UPPERCASE.")
        h_key = re.sub(r"\s+", " ", raw_title.upper())
        if h_key in seen_headers:
            issues.append(f"Duplicate slide header detected: '{raw_title}'.")
        seen_headers.add(h_key)
        if _is_placeholder_text(raw_title):
            issues.append(f"Slide {idx + 1} header contains banned placeholder text: '{raw_title}'.")

        labels: list[str] = list(sc.get("keyPoints") or [])
        for nd in (sc.get("nodes") or []):
            if isinstance(nd, dict):
                if nd.get("label"):
                    labels.append(str(nd["label"]))
                if nd.get("sublabel"):
                    if _is_placeholder_text(str(nd["sublabel"])):
                        issues.append(f"Slide {idx + 1} node sublabel has placeholder: '{nd['sublabel']}'.")

        seen_labels: set[str] = set()
        for kp in (sc.get("keyPoints") or []):
            norm = _norm_label_key(str(kp))
            if norm in seen_labels:
                issues.append(f"Slide {idx + 1} ('{raw_title}') has duplicate card label '{kp}'.")
            seen_labels.add(norm)

        for lbl in labels:
            s_lbl = str(lbl).strip()
            if _is_placeholder_text(s_lbl):
                issues.append(f"Slide {idx + 1} ('{raw_title}') contains placeholder label '{s_lbl}'.")
            if "..." in s_lbl or "…" in s_lbl:
                issues.append(f"Slide {idx + 1} ('{raw_title}') contains truncated label '{s_lbl}'.")
            if len(_content_words(s_lbl)) > 5:
                issues.append(f"Slide {idx + 1} ('{raw_title}') label exceeds 5 words: '{s_lbl}'.")

    if min_tail_sec is not None and scenes:
        last_sc = scenes[-1]
        sp_end = float(last_sc.get("speechEndSec") or 0.0)
        tot = float(payload.get("durationSec") or 0.0)
        if sp_end > 0 and (tot - sp_end) < float(min_tail_sec) - 0.1:
            issues.append(
                f"Final audio/visual tail is only {tot - sp_end:.2f}s (expected >= {min_tail_sec:.2f}s)."
            )

    if issues:
        for msg in issues:
            logger.warning("Scene validation warning: %s", msg)
        if strict:
            raise ValueError("Scene validation failed:\n- " + "\n- ".join(issues))
    return issues


def build_scene_payload(
    raw_scene: dict,
    aspect_ratio: str = "16:9",
    fps: int = 30,
    audio_path: str = "",
) -> dict[str, Any]:
    """Validate and normalize an explicit generic scene JSON payload for HyperFrames & Revideo."""
    ar = "9:16" if str(aspect_ratio).strip() == "9:16" else "16:9"
    width, height = (1080, 1920) if ar == "9:16" else (1920, 1080)

    title = str(raw_scene.get("title") or raw_scene.get("header_title") or "EXPLAINER").strip().upper()[:64]
    badge = str(raw_scene.get("badge") or raw_scene.get("header_badge") or "SYSTEM DESIGN").strip().upper()[:36]
    global_takeaway = cap_label_words(raw_scene.get("takeaway") or "", max_words=10)
    default_logo = _DISTRIBUTED_CRAFT_LOGO if os.path.exists(_DISTRIBUTED_CRAFT_LOGO) else ""
    outro_logo_path = str(raw_scene.get("logoPath") if raw_scene.get("logoPath") is not None else default_logo)

    show_hud = bool(raw_scene.get("showHud")) if "showHud" in raw_scene else (ar == "9:16")
    show_captions = bool(raw_scene.get("showCaptions")) if "showCaptions" in raw_scene else False
    show_watermark = bool(raw_scene.get("showWatermark", True))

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

            raw_sc_title = str(sc.get("title") or sc.get("scene_title") or title).strip()
            norm_title = _derive_scene_title(raw_sc_title, sc, title, idx)
            nodes, edges = _extract_generic_nodes(sc)
            kps = _clean_key_points(sc, fallback_title=norm_title if not nodes else "")
            narration = str(sc.get("narration") or sc.get("caption") or "").strip()
            arch = select_archetype(sc, idx, n_total, prev_arch)
            prev_arch = arch

            node_first_archs = {"comparison_split", "cluster_hub", "partition_grid", "offset_timeline", "concept_pill_flow"}
            reveal_src = [nd["label"] for nd in nodes] if (arch in node_first_archs and nodes) else (kps if kps else [nd["label"] for nd in nodes])
            reveal_times = sc.get("revealTimes")
            if not isinstance(reveal_times, list) or len(reveal_times) != len(reveal_src):
                reveal_times = compute_word_reveal_times(
                    narration,
                    reveal_src,
                    sp_start,
                    sp_end,
                    strict_word_timing=(arch == "cluster_hub"),
                )

            tk = cap_label_words(sc.get("takeaway") or "", max_words=10)
            sc_obj = {
                "id": str(sc.get("id") or f"scene_{idx + 1}"),
                "title": norm_title,
                "subtitle": cap_label_words(sc.get("subtitle") or "", max_words=6),
                "archetype": arch,
                "keyPoints": kps,
                "revealTimes": reveal_times,
                "startSec": round(start_sec, 3),
                "speechStartSec": round(sp_start, 3),
                "speechEndSec": round(sp_end, 3),
                "endSec": round(end_sec, 3),
                "durationSec": round(dur, 3),
                "nodes": nodes,
                "edges": edges,
                "takeaway": tk,
                "callout": str(sc.get("callout") or "").strip()[:72],
                "caption": narration,
                "beat_role": str(sc.get("beat_role")).strip() if sc.get("beat_role") else None,
            }
            if isinstance(sc.get("math"), dict):
                sc_obj["math"] = sc["math"]
            if isinstance(sc.get("cards"), list):
                sc_obj["cards"] = sc["cards"]
            if sc.get("visualType"):
                sc_obj["visualType"] = str(sc["visualType"]).strip()
            if isinstance(sc.get("chartData"), dict):
                sc_obj["chartData"] = sc["chartData"]
            norm_scenes.append(sc_obj)
            t_cur = end_sec
        total_dur = max(1.5, round(float(raw_scene.get("durationSec") or t_cur), 3))
    else:
        dur = max(1.5, float(raw_scene.get("durationSec") or raw_scene.get("duration") or 6.0))
        nodes, edges = _extract_generic_nodes(raw_scene)
        arch = select_archetype(raw_scene, 0, 1, "")
        kps = _clean_key_points(raw_scene, fallback_title=title if not nodes else "")
        narration = str(raw_scene.get("caption") or raw_scene.get("narration") or "").strip()
        reveal_times = compute_word_reveal_times(narration, kps, 0.15, max(0.95, dur - 0.3))
        norm_scenes = [{
            "id": "scene_1",
            "title": title,
            "subtitle": badge,
            "archetype": arch,
            "keyPoints": kps,
            "revealTimes": reveal_times,
            "startSec": 0.0,
            "speechStartSec": 0.15,
            "speechEndSec": round(max(0.95, dur - 0.3), 3),
            "endSec": round(dur, 3),
            "durationSec": round(dur, 3),
            "nodes": nodes,
            "edges": edges,
            "takeaway": global_takeaway,
            "caption": narration,
            "beat_role": str(raw_scene.get("beat_role")).strip() if raw_scene.get("beat_role") else None,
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

    payload = {
        "title": title,
        "badge": badge,
        "style": str(raw_scene.get("style") or "obsidian_2d_glass"),
        "showHud": show_hud,
        "showCaptions": show_captions,
        "showWatermark": show_watermark,
        "logoPath": outro_logo_path,
        "aspectRatio": ar,
        "width": width,
        "height": height,
        "fps": max(15, min(60, int(fps or raw_scene.get("fps") or 30))),
        "durationSec": total_dur,
        "takeaway": global_takeaway,
        "outroCta": str(raw_scene.get("outroCta") or "Subscribe to Distributed Craft for more backend deep dives.").strip()[:96],
        "audioPath": str(audio_path or raw_scene.get("audioPath") or ""),
        "captions": captions,
        "scenes": norm_scenes,
    }
    return payload


def plan_to_engine_scene(
    plan: dict,
    aspect_ratio: str = "16:9",
    scene_index: Optional[int] = None,
    durations: Optional[list[float]] = None,
    audio_path: str = "",
    fps: int = 30,
    timing: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Convert CraftStudio's plan.json (one scene or whole timeline) to canonical validated engine JSON."""
    topic = str(plan.get("header_title") or plan.get("topic") or "EXPLAINER").strip().upper()
    badge = str(plan.get("header_badge") or plan.get("context") or "OVERVIEW").strip().upper()
    all_scenes = plan.get("scenes") or []
    ar = "9:16" if str(aspect_ratio).strip() == "9:16" else "16:9"

    beats = (timing.get("beats") if isinstance(timing, dict) else None) or plan.get("beat_timings") or []
    has_exact_beats = isinstance(beats, list) and len(beats) == len(all_scenes) and len(all_scenes) > 0

    logo_path = str(plan.get("brand_watermark") or _DISTRIBUTED_CRAFT_LOGO or "")
    outro_cta = str(plan.get("outro_cta") or "Subscribe to Distributed Craft for more backend deep dives.").strip()
    inferred_style = (
        "paper_sketch_2d"
        if (plan.get("story_mode") == "paper_sketch" or plan.get("template_id") in ("paper_drawn_sketch", "instant_video_sketch_studio"))
        else ("kids_learning_2d" if (plan.get("story_mode") == "kids_learning" or plan.get("template_id") == "kids_learning_math_abc") else "obsidian_2d_glass")
    )
    visual_style = str(plan.get("visual_style") or inferred_style)

    if scene_index is not None:
        sc = all_scenes[scene_index] if 0 <= scene_index < len(all_scenes) else {}
        dur = (
            float(durations[scene_index])
            if durations and 0 <= scene_index < len(durations)
            else max(4.0, round(len(str(sc.get("narration") or "").split()) / 2.3 + 1.0, 1))
        )
        pts = sc.get("key_points") or []
        sc_single = {
            "id": f"scene_{scene_index + 1}",
            "title": str(sc.get("scene_title") or topic).upper(),
            "subtitle": cap_label_words(sc.get("subtitle") or "", max_words=6),
            "archetype": sc.get("archetype"),
            "durationSec": dur,
            "key_points": pts,
            "nodes": sc.get("nodes"),
            "edges": sc.get("edges"),
            "callout": str(sc.get("callout") or "").strip()[:72],
            "narration": str(sc.get("narration") or ""),
            "caption": str(sc.get("narration") or ""),
        }
        if isinstance(sc.get("math"), dict):
            sc_single["math"] = sc["math"]
        if isinstance(sc.get("cards"), list):
            sc_single["cards"] = sc["cards"]
        if sc.get("visualType"):
            sc_single["visualType"] = str(sc["visualType"]).strip()
        if isinstance(sc.get("chartData"), dict):
            sc_single["chartData"] = sc["chartData"]
        if sc.get("beat_role"):
            sc_single["beat_role"] = str(sc["beat_role"]).strip()
        return build_scene_payload(
            {
                "title": str(sc.get("scene_title") or topic).upper(),
                "badge": badge,
                "style": visual_style,
                "showHud": ar == "9:16",
                "showCaptions": False,
                "showWatermark": True,
                "logoPath": logo_path,
                "outroCta": outro_cta,
                "durationSec": dur,
                "scenes": [sc_single],
            },
            aspect_ratio=ar,
            fps=fps,
            audio_path=audio_path,
        )

    compiled_scenes = []
    for idx, sc in enumerate(all_scenes):
        pts = sc.get("key_points") or []
        raw_st = str(sc.get("scene_title") or (beats[idx].get("title") if has_exact_beats else "") or f"PART {idx + 1}").strip().upper()
        if has_exact_beats:
            bt = beats[idx]
            dur = float(bt.get("durationSec") or 4.0)
            entry = {
                "id": f"scene_{idx + 1}",
                "title": raw_st,
                "subtitle": cap_label_words(sc.get("subtitle") or "", max_words=6),
                "archetype": sc.get("archetype"),
                "startSec": float(bt.get("startSec") or 0.0),
                "speechStartSec": float(bt.get("speechStartSec") or bt.get("startSec") or 0.0),
                "speechEndSec": float(bt.get("speechEndSec") or bt.get("endSec") or dur),
                "endSec": float(bt.get("endSec") or dur),
                "durationSec": dur,
                "key_points": pts,
                "nodes": sc.get("nodes"),
                "edges": sc.get("edges"),
                "callout": str(sc.get("callout") or "").strip()[:72],
                "narration": str(sc.get("narration") or ""),
                "caption": str(sc.get("narration") or ""),
            }
        else:
            dur = float(durations[idx]) if durations and idx < len(durations) else 8.0
            entry = {
                "id": f"scene_{idx + 1}",
                "title": raw_st,
                "subtitle": cap_label_words(sc.get("subtitle") or "", max_words=6),
                "archetype": sc.get("archetype"),
                "durationSec": dur,
                "key_points": pts,
                "nodes": sc.get("nodes"),
                "edges": sc.get("edges"),
                "callout": str(sc.get("callout") or "").strip()[:72],
                "narration": str(sc.get("narration") or ""),
                "caption": str(sc.get("narration") or ""),
            }
        if isinstance(sc.get("math"), dict):
            entry["math"] = sc["math"]
        if isinstance(sc.get("cards"), list):
            entry["cards"] = sc["cards"]
        if sc.get("visualType"):
            entry["visualType"] = str(sc["visualType"]).strip()
        if isinstance(sc.get("chartData"), dict):
            entry["chartData"] = sc["chartData"]
        if sc.get("beat_role"):
            entry["beat_role"] = str(sc["beat_role"]).strip()
        compiled_scenes.append(entry)

    payload_in: dict[str, Any] = {
        "title": topic,
        "badge": badge,
        "style": visual_style,
        "showHud": ar == "9:16",
        "showCaptions": False,
        "showWatermark": True,
        "logoPath": logo_path,
        "outroCta": outro_cta,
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
