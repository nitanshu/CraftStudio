"""Catalog loader & topic matcher for all 133 vendor Three.js / Canvas channel styles."""
import glob
import json
import os
from functools import lru_cache
from typing import Any, Optional

EXPLAINER3D_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
EXPLAINER3D_STYLES_DIR = os.path.join(EXPLAINER3D_ROOT, "styles")
EXPLAINER3D_CARDS_DIR = os.path.join(EXPLAINER3D_ROOT, "docs", "cards")


def _hex_brightness(hex_color: str) -> float:
    h = (hex_color or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return 0.5
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    except ValueError:
        return 0.5


def infer_world_preset(style: dict[str, Any]) -> str:
    """Pick the matching Physical World lighting preset from a style's palette and station."""
    palette = style.get("palette") or []
    bg = palette[0] if palette else "#0B0F17"
    station = style.get("station") or ""
    sid = style.get("id") or ""
    bright = _hex_brightness(bg)
    if bright < 0.35 or any(k in sid for k in ("noir", "fern", "lemmino", "coldfusion", "blackhole", "macmave", "cyberpunk")):
        return "noir-maquette"
    if any(k in sid for k in ("space", "cosmos", "astrum", "nasa", "globe", "ocean")):
        return "stratosphere-noon"
    if station == "01-product-launch":
        return "gallery-daylight"
    if station in ("05-finance-maps", "07-courses-books"):
        return "sunlit-concrete"
    return "gallery-daylight" if bright >= 0.7 else "stratosphere-noon"


@lru_cache(maxsize=1)
def list_explainer3d_styles() -> list[dict[str, Any]]:
    """Load and normalize all 133 channel styles from vendor/styles/*/style.json."""
    items: list[dict[str, Any]] = []
    pattern = os.path.join(EXPLAINER3D_STYLES_DIR, "*", "style.json")
    for path in sorted(glob.glob(pattern)):
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
        except Exception:
            continue
        sid = raw.get("id") or os.path.basename(os.path.dirname(path))
        card_path = os.path.join(EXPLAINER3D_CARDS_DIR, f"{sid}.webp")
        bench = raw.get("benchmarkChannel") or {}
        demo_html = os.path.join(EXPLAINER3D_STYLES_DIR, sid, "demo", "index.html")
        items.append({
            "id": sid,
            "order": int(raw.get("order") or 999),
            "station": raw.get("station") or "03-ai-tech",
            "station_title": raw.get("stationTitleEn") or "AI & Tech",
            "title": raw.get("titleEn") or sid,
            "tagline": raw.get("taglineEn") or "",
            "palette": raw.get("palette") or ["#FBF9F5", "#14161C", "#2563EB"],
            "bgm": raw.get("bgm") or "editorial_pulse",
            "best_for": raw.get("bestForEn") or [],
            "demo_title": raw.get("demoTitleEn") or raw.get("titleEn") or sid,
            "duration": int(raw.get("duration") or 20),
            "supports": raw.get("supports") or ["16:9", "9:16"],
            "tech": raw.get("tech") or ["Three.js WebGL", "Canvas HUD"],
            "benchmark_channel": bench.get("name") or "",
            "benchmark_handle": bench.get("handle") or "",
            "benchmark_subs": bench.get("subscribersDisplay") or "",
            "card_url": f"/explainer3d-cards/{sid}.webp" if os.path.exists(card_path) else "",
            "has_demo": os.path.exists(demo_html),
            "world_preset": infer_world_preset(raw),
        })
    items.sort(key=lambda x: (x["order"], x["id"]))
    return items


def get_explainer3d_style(style_id: Optional[str]) -> Optional[dict[str, Any]]:
    sid = (style_id or "").strip().lower()
    if not sid:
        return None
    for st in list_explainer3d_styles():
        if st["id"].lower() == sid:
            return st
    return None


def list_explainer3d_stations() -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for st in list_explainer3d_styles():
        sid = st["station"]
        if sid not in by_id:
            by_id[sid] = {"id": sid, "title": st["station_title"], "count": 0}
        by_id[sid]["count"] += 1
    return sorted(by_id.values(), key=lambda x: x["id"])


_TOPIC_STYLE_RULES: list[tuple[tuple[str, ...], str]] = [
    (("strait", "hormuz", "hormones", "chokepoint", "maritime", "shipping", "tanker", "canal", "suez", "panama", "persian gulf", "red sea", "trade route", "state of", "problem of", "crisis", "blockade", "sanction", "geopolit", "territor", "port", "island"), "spotlight-map-flyover"),
    (("aviation", "flight", "airline", "aircraft", "plane", "airport", "radar", "cutaway", "corridor"), "aviation-design-chronicle"),
    (("history", "war", "battle", "buxar", "empire", "civilization", "ancient", "map", "border", "country", "nation", "geography", "urban", "colonial"), "vox-halftone"),
    (("redis", "kafka", "database", "sql", "postgres", "cache", "dns", "api", "microservice", "kubernetes", "docker", "cloud", "system design"), "system-arch-iso"),
    (("llm", "transformer", "neural", "gpt", "ai", "agent", "machine learning", "model"), "llm-transformer-3d"),
    (("cpu", "chip", "gpu", "silicon", "hardware", "transistor", "circuit"), "branch-hardware-3d"),
    (("algorithm", "sort", "graph", "tree", "dijkstra", "binary", "hash", "code", "o(n)"), "algorithm-manim-canvas"),
    (("saas", "product", "launch", "startup", "app", "cli", "sdk", "github"), "saas-spatial-tour"),
    (("space", "cosmos", "planet", "black hole", "star", "galaxy", "universe", "quantum"), "kurzgesagt-cosmos"),
    (("scam", "crime", "fraud", "ponzi", "heist", "investigation", "collapse", "mystery"), "fern-3d-crime-room"),
    (("finance", "money", "inflation", "stock", "wealth", "economy", "market", "chart"), "wealth-scale-skyscraper"),
    (("kids", "math", "add", "count", "alphabet", "english", "school", "learn"), "clean-vector-explainer"),
    (("book", "books", "habit", "habits", "psychology", "mindset", "productivity", "course", "study", "atomic", "summary", "philosophy"), "mindset-minimal-ink"),
]

_GEOPOLITICAL_SUPPORT_BOOST: dict[str, tuple[int, str]] = {
    "spotlight-map-flyover": (36, "Top match for straits, maritime routes, territorial tensions & regional crises"),
    "vox-halftone": (30, "Editorial halftone & relief map framing for policy, conflict & geography"),
    "geopolitics-chokepoint": (28, "3D geopolitical globe & chokepoint corridors for trade/energy tensions"),
    "aviation-design-chronicle": (22, "Cinematic 3D terrain & strategic corridor cutaway staging"),
    "eastory-frontline-map": (16, "Day-by-day territorial control & animated regional map"),
    "polity-year-morph": (14, "Political boundary and state-level geographic shifts"),
}

_GEO_TRIGGER_TOKENS = (
    "strait", "hormuz", "hormones", "geopolit", "chokepoint", "maritime", "shipping",
    "tanker", "canal", "suez", "panama", "persian", "gulf", "crisis", "problem",
    "state", "border", "territory", "territorial", "sanction", "blockade", "island",
    "port", "region", "country", "nation", "conflict", "oil", "trade", "diplomacy",
)


def recommend_styles_for_topic(topic: str, angle: str = "", limit: int = 4) -> list[dict[str, Any]]:
    """Score all 133 channel styles against topic/angle and return top matching Three.js styles with reasons."""
    import re
    styles = list_explainer3d_styles()
    if not styles:
        return []
    blob = f"{topic} {angle}".lower()
    tokens = {w for w in re.findall(r"[a-z0-9]{3,}", blob) if w not in {"the", "and", "for", "with", "how", "why", "what", "that", "this", "from"}}
    explicit_primary = pick_style_for_topic(topic, angle).get("id")
    has_geo_signal = any(gt in blob for gt in _GEO_TRIGGER_TOKENS)

    scored: list[tuple[int, dict[str, Any], str]] = []
    for st in styles:
        score = 45
        reason_parts = []
        sid = st.get("id", "")
        if explicit_primary and sid == explicit_primary:
            score += 40
            reason_parts.append("Direct topic & visual format match")

        if has_geo_signal and sid in _GEOPOLITICAL_SUPPORT_BOOST:
            boost, geo_why = _GEOPOLITICAL_SUPPORT_BOOST[sid]
            score += boost
            if geo_why not in reason_parts:
                reason_parts.append(geo_why)

        haystack = " ".join([
            sid,
            st.get("title", ""),
            st.get("tagline", ""),
            st.get("station_title", ""),
            st.get("benchmark_channel", ""),
            " ".join(st.get("best_for") or []),
        ]).lower()
        hits = [tok for tok in tokens if tok in haystack]
        if hits:
            score += min(32, len(hits) * 9)
            reason_parts.append(f"Matches: {', '.join(sorted(hits)[:3])}")

        if not reason_parts:
            reason_parts.append(f"{st.get('station_title', '3D')} visual look ({st.get('benchmark_handle') or 'Studio'})")
        scored.append((min(99, score), st, " • ".join(reason_parts)))

    scored.sort(key=lambda item: (-item[0], item[1].get("order", 999)))
    out = []
    for sc, st, why in scored[:max(1, min(8, limit))]:
        out.append({**st, "match_score": sc, "why": why})
    return out


def pick_style_for_topic(topic: str, angle: str = "", explicit_style_id: Optional[str] = None) -> dict[str, Any]:
    """Return explicit style when chosen, or best matching Three.js channel style for topic."""
    if explicit_style_id:
        found = get_explainer3d_style(explicit_style_id)
        if found:
            return found
    blob = f"{topic} {angle}".lower()
    for keywords, target_id in _TOPIC_STYLE_RULES:
        if any(kw in blob for kw in keywords):
            found = get_explainer3d_style(target_id)
            if found:
                return found
    all_styles = list_explainer3d_styles()
    if all_styles:
        return get_explainer3d_style("vox-halftone") or get_explainer3d_style("mindset-minimal-ink") or all_styles[0]
    return {
        "id": "spotlight-map-flyover",
        "station": "05-finance-maps",
        "station_title": "Finance, History & Geopolitics Maps",
        "title": "Dark Topographic Spotlight Map",
        "tagline": "Dark topographic map terrain with dramatic spotlight & route arcs",
        "palette": ["#0B0E14", "#F8FAFC", "#F59E0B", "#38BDF8", "#10B981"],
        "bgm": "editorial_pulse",
        "world_preset": "noir-topography",
    }
