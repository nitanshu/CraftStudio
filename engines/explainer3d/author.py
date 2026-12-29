"""Deterministic Three.js + Canvas scene HTML composer for Explainer3D."""
import json
import os
import re
from typing import Any, Optional

from core.llm import call_llm
from engines.explainer3d.catalog import pick_style_for_topic


def _short_label(text: str, max_words: int = 5) -> str:
    cleaned = re.sub(r"[^\w:/\-\.\+\s&?'\u0900-\u097F]", " ", str(text or "")).strip()
    words = [w for w in cleaned.split() if w]
    return " ".join(words[:max_words]) or "Key Concept"


def _infer_archetype(style: dict[str, Any], topic: str, angle: str = "") -> str:
    sid = str(style.get("id") or "").lower()
    station = str(style.get("station") or "").lower()
    blob = f"{sid} {station} {topic} {angle}".lower()

    if any(k in sid for k in (
        "spotlight-map-flyover", "geopolitics-chokepoint", "eastory-frontline-map",
        "polity-year-morph", "border-microcartography", "siege-fortress-diagram",
        "naval-convoy-chart", "ops-room-track", "flotilla-track-diagram",
        "bazbattles-war-parchment", "geohistory-map-chronicle",
    )):
        return "topographic_map"
    if any(k in sid for k in ("aviation-design-chronicle", "aviation-blackbox-radar")):
        return "aviation_corridor"
    if any(k in sid for k in ("vox-halftone", "wealth-compounding", "polymatter-vector-econ", "magnates-corkboard")):
        return "editorial_relief"
    if any(k in sid for k in ("kurzgesagt-cosmos", "astrum-space-odyssey", "blackhole-glsl", "cosmos-ambient-odyssey", "nasa-cosmos-sim", "globaldata-3d-scale")):
        return "cosmos_science"
    if any(k in blob for k in ("strait", "hormuz", "hormones", "geopolit", "chokepoint", "maritime", "shipping", "canal", "port", "island", "crisis", "border", "territory")):
        return "topographic_map"
    if "06-science" in station or any(k in blob for k in ("planet", "space", "cosmos", "orbit", "black hole")):
        return "cosmos_science"
    if any(k in blob for k in ("flight", "aircraft", "aviation", "airline", "radar")):
        return "aviation_corridor"
    if "05-finance" in station or "04-documentary" in station:
        return "editorial_relief"
    return "architecture_iso"


def _default_entities_for_topic(topic: str, angle: str, archetype: str) -> dict[str, Any]:
    low = f"{topic} {angle}".lower()
    if any(k in low for k in ("hormuz", "hormones", "strait", "persian gulf")):
        return {
            "left_label": "IRAN",
            "right_label": "OMAN",
            "center_label": "STRAIT OF HORMUZ",
            "route_label": "21 MILES WIDE",
            "callout_a": "PERSIAN GULF",
            "callout_b": "GULF OF OMAN",
            "metric_badge": "20% WORLD OIL & LNG",
        }
    words = [w.upper() for w in re.findall(r"[A-Za-z0-9]{3,}", topic) if w.lower() not in {"the", "and", "for", "with", "problem", "problems", "issue", "state", "how", "why"}]
    core = " ".join(words[:3]) if words else "KEY TOPIC"
    if archetype == "topographic_map":
        return {
            "left_label": words[0] if len(words) > 0 else "NORTH RIDGE",
            "right_label": words[1] if len(words) > 1 else "SOUTH COAST",
            "center_label": core,
            "route_label": "STRATEGIC CORRIDOR",
            "callout_a": "ENTRY BASIN",
            "callout_b": "OPEN SEA",
            "metric_badge": _short_label(angle or core, 4).upper(),
        }
    if archetype == "aviation_corridor":
        return {
            "left_label": words[0] if len(words) > 0 else "ORIGIN",
            "right_label": words[1] if len(words) > 1 else "DESTINATION",
            "center_label": core,
            "route_label": "FLIGHT PATH",
            "callout_a": "CRUISE ALT",
            "callout_b": "CORRIDOR",
            "metric_badge": "AERODYNAMIC FLOW",
        }
    return {
        "left_label": words[0] if len(words) > 0 else "INPUT",
        "right_label": words[1] if len(words) > 1 else "OUTPUT",
        "center_label": core,
        "route_label": _short_label(angle or "PRIMARY FLOW", 3).upper(),
        "callout_a": "NODE A",
        "callout_b": "NODE B",
        "metric_badge": core,
    }


def _fallback_shots(topic: str, angle: str, raw_content: str, archetype: str, language: str, target_seconds: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    clean_topic = (topic or "Visual Explainer").strip()
    clean_angle = (angle or "Strategic visual breakdown").strip()
    entities = _default_entities_for_topic(clean_topic, clean_angle, archetype)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?\u0964])\s+", (raw_content or "").strip()) if len(s.strip()) > 10]
    low = f"{clean_topic} {clean_angle}".lower()

    if language == "hi":
        acts = [
            (
                _short_label(clean_topic, 5),
                _short_label(clean_angle, 5),
                sentences[0] if len(sentences) > 0 else f"आइए समझते हैं {clean_topic} का पूरा नक्शा और मुख्य संकट।",
                [entities["center_label"][:18], entities["metric_badge"][:18]],
            ),
            (
                "रणनीतिक स्थिति",
                f"{entities['left_label']} और {entities['right_label']} के बीच",
                sentences[1] if len(sentences) > 1 else f"यह संकरा समुद्री रास्ता वैश्विक तेल और व्यापार के लिए बेहद महत्वपूर्ण है।",
                [entities["left_label"], entities["route_label"]],
            ),
            (
                "मुख्य जोखिम और प्रभाव",
                "आपूर्ति और वैश्विक असर",
                sentences[2] if len(sentences) > 2 else f"यहाँ किसी भी रुकावट का सीधा असर वैश्विक ऊर्जा कीमतों और आपूर्ति श्रृंखला पर पड़ता है।",
                [entities["callout_a"], entities["callout_b"]],
            ),
            (
                "Distributed Craft",
                "अगले विश्लेषण के लिए सब्सक्राइब करें",
                f"यही था {clean_topic} का 3D विश्लेषण। ऐसे और वीडियो के लिए Distributed Craft को सब्सक्राइब करें।",
                ["Distributed Craft", "Subscribe"],
            ),
        ]
    elif any(k in low for k in ("hormuz", "hormones", "strait", "persian gulf")):
        acts = [
            (
                "THE CHOKEPOINT",
                "Where Twenty Percent of World Oil Flows",
                sentences[0] if len(sentences) > 0 else "Every day, giant tankers thread a narrow maritime corridor connecting the Persian Gulf to the open ocean: the Strait of Hormuz.",
                ["IRAN NORTH BANK", "OMAN SOUTH BANK"],
            ),
            (
                "JUST 21 MILES WIDE",
                "Two Narrow Shipping Lanes Separated by a Median",
                sentences[1] if len(sentences) > 1 else "At its tightest point between Iran and Oman, the navigable shipping channel squeezes into two-mile-wide inbound and outbound lanes.",
                ["21 MILES ACROSS", "2-MILE LANES"],
            ),
            (
                "WHY TENSIONS ESCALATE",
                "Blockade Risk, Tanker Insurance & Global Supply",
                sentences[2] if len(sentences) > 2 else "Any military friction, drone threat, or blockade instantly spikes tanker insurance and stalls crude oil and LNG shipments bound for Asia and Europe.",
                ["20% OIL & LNG", "GLOBAL PRICE SHOCK"],
            ),
            (
                "THE STRATEGIC REALITY",
                "Subscribe to Distributed Craft",
                f"Because few pipelines bypass it cleanly, Hormuz remains energy's ultimate bottleneck. Subscribe to Distributed Craft for more deep dives.",
                ["DISTRIBUTED CRAFT", "SUBSCRIBE"],
            ),
        ]
    else:
        acts = [
            (
                _short_label(clean_topic, 5),
                _short_label(clean_angle, 6),
                sentences[0] if len(sentences) > 0 else f"Look closely at {clean_topic}: what appears simple from afar hides critical structural pressures underneath.",
                [_short_label(clean_topic, 3), entities["left_label"]],
            ),
            (
                "THE CORE BOTTLENECK",
                _short_label(entities["route_label"], 5),
                sentences[1] if len(sentences) > 1 else f"As volume moves between {entities['left_label']} and {entities['right_label']}, every constraint multiplies pressure across the whole system.",
                [entities["center_label"][:20], entities["callout_a"]],
            ),
            (
                "SYSTEM-WIDE IMPACT",
                _short_label(entities["metric_badge"], 5),
                sentences[2] if len(sentences) > 2 else f"When friction hits this critical junction, ripple effects cascade quickly across dependent routes and stakeholders.",
                [entities["callout_b"], entities["metric_badge"][:20]],
            ),
            (
                "KEY TAKEAWAY",
                "Subscribe to Distributed Craft",
                f"Understanding {clean_topic} comes down to tracking this central bottleneck. Subscribe to Distributed Craft for more deep dives.",
                ["DISTRIBUTED CRAFT", "SUBSCRIBE"],
            ),
        ]

    total_dur = float(max(20, min(120, target_seconds or 40)))
    each = round(total_dur / len(acts), 2)
    shots = []
    cursor = 0.0
    for title, sub, narr, pills in acts:
        shots.append({
            "start": round(cursor, 2),
            "duration": each,
            "title": title,
            "subtitle": _short_label(sub, 7),
            "narration": narr,
            "pills": [str(p)[:24] for p in pills[:3]],
        })
        cursor += each
    return shots, entities


def _synthesize_topic_plan_with_llm(
    topic: str,
    angle: str,
    raw_content: str,
    style: dict[str, Any],
    archetype: str,
    language: str,
    target_seconds: int,
    token: Optional[str] = None,
) -> Optional[tuple[list[dict[str, Any]], dict[str, Any]]]:
    """Use configured CraftStudio LLM to write genuine, concrete topic acts + 3D map/diagram entities."""
    lang_label = "Hindi (Devanagari script)" if language == "hi" else "English"
    num_acts = 4 if (target_seconds or 40) <= 65 else 5
    prompt = f"""You are directing a high-craft {style.get('title', '3D Documentary')} ({style.get('benchmark_handle') or 'Editorial'}) animated explainer video.
Topic: "{topic}"
Hook Angle: "{angle or 'Clear visual first-principles breakdown'}"
Raw Notes: "{(raw_content or '')[:900]}"
Visual Archetype: "{archetype}"
Language: {lang_label}
Target Duration: {target_seconds} seconds across {num_acts} acts.

Rules:
- Notice if the topic has slight speech-to-text typos (for example "State of Hormones" -> Strait of Hormuz; interpret the real intended subject accurately!).
- Write SPECIFIC, concrete historical/geopolitical/scientific/technical facts — NEVER generic filler like "3D Architecture Flow" or "routes data cleanly".
- Keep each `title` bold and punchy (2-5 words, uppercase/headline style).
- Keep `narration` natural spoken documentary prose (~18-28 words per act) in {lang_label}.
- Fill `scene_entities` with real geographic countries, landmarks, or concrete system components for 3D pins!

Return STRICT JSON:
{{
  "scene_entities": {{
    "left_label": "Real country/component A (max 16 chars)",
    "right_label": "Real country/component B (max 16 chars)",
    "center_label": "Central chokepoint/landmark/core (max 22 chars)",
    "route_label": "Main corridor/route name (max 22 chars)",
    "callout_a": "Key point 1 (max 18 chars)",
    "callout_b": "Key point 2 (max 18 chars)",
    "metric_badge": "Headline stat (max 20 chars)"
  }},
  "acts": [
    {{
      "title": "SHORT PUNCHY HEADLINE",
      "subtitle": "Concrete supporting subtitle (max 8 words)",
      "narration": "Crisp factual narration spoken during this 3D camera beat.",
      "pills": ["Fact/Label 1", "Fact/Label 2"]
    }}
  ]
}}"""
    raw = call_llm(prompt, json_mode=True, token=token)
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        raw_acts = parsed.get("acts")
        if not isinstance(raw_acts, list) or len(raw_acts) < 3:
            return None
        default_ent = _default_entities_for_topic(topic, angle, archetype)
        ent_in = parsed.get("scene_entities") if isinstance(parsed.get("scene_entities"), dict) else {}
        entities = {k: str(ent_in.get(k) or default_ent[k])[:24] for k in default_ent}

        total_dur = float(max(20, min(120, target_seconds or 40)))
        each = round(total_dur / len(raw_acts), 2)
        shots = []
        cursor = 0.0
        for act in raw_acts[:6]:
            if not isinstance(act, dict):
                continue
            title = _short_label(act.get("title") or topic, 6)
            sub = _short_label(act.get("subtitle") or angle or topic, 8)
            narr = str(act.get("narration") or "").strip()
            if not narr:
                continue
            pills = [str(p).strip()[:24] for p in (act.get("pills") or []) if str(p).strip()][:3]
            shots.append({
                "start": round(cursor, 2),
                "duration": each,
                "title": title,
                "subtitle": sub,
                "narration": narr,
                "pills": pills or [title[:20]],
            })
            cursor += each
        if len(shots) < 2:
            return None
        return shots, entities
    except Exception:
        return None


def _build_shots_from_inputs(
    topic: str,
    angle: str = "",
    raw_content: str = "",
    scenes: Optional[list[dict[str, Any]]] = None,
    style: Optional[dict[str, Any]] = None,
    archetype: str = "architecture_iso",
    language: str = "en",
    target_seconds: int = 45,
    token: Optional[str] = None,
) -> tuple[list[dict[str, Any]], float, dict[str, Any]]:
    """Convert CraftStudio scenes or topic/notes (via LLM + domain fallback) into paced 3D shots."""
    entities = _default_entities_for_topic(topic, angle, archetype)
    if scenes:
        shots: list[dict[str, Any]] = []
        cursor = 0.0
        for idx, sc in enumerate(scenes):
            dur = float(sc.get("duration") or max(4.5, min(10.0, len(str(sc.get("narration") or "").split()) / 2.3)))
            kps = []
            for raw_kp in (sc.get("key_points") or sc.get("keyPoints") or [])[:3]:
                lbl = raw_kp.get("label") if isinstance(raw_kp, dict) else str(raw_kp or "")
                lbl = _short_label(lbl, 4)
                if lbl:
                    kps.append(lbl)
            title = _short_label(sc.get("scene_title") or sc.get("title") or f"{topic} Part {idx + 1}", 5)
            narr = str(sc.get("narration") or sc.get("caption") or f"Exploring {title}.").strip()
            shots.append({
                "start": round(cursor, 2),
                "duration": round(dur, 2),
                "title": title,
                "subtitle": _short_label(sc.get("subtitle") or angle or topic, 6),
                "narration": narr,
                "pills": kps or [title],
            })
            cursor += dur
        return shots, round(max(8.0, cursor + 1.5), 2), entities

    llm_plan = _synthesize_topic_plan_with_llm(
        topic=topic,
        angle=angle,
        raw_content=raw_content,
        style=style or {},
        archetype=archetype,
        language=language,
        target_seconds=target_seconds,
        token=token,
    )
    if llm_plan:
        shots, llm_entities = llm_plan
        dur = sum(float(s.get("duration") or 6.0) for s in shots)
        return shots, round(dur + 1.0, 2), llm_entities

    shots, entities = _fallback_shots(topic, angle, raw_content, archetype, language, target_seconds)
    dur = sum(float(s.get("duration") or 6.0) for s in shots)
    return shots, round(dur + 1.0, 2), entities


def compose_explainer3d_html(
    out_html_path: str,
    topic: str,
    angle: str = "",
    raw_content: str = "",
    scenes: Optional[list[dict[str, Any]]] = None,
    style_id: Optional[str] = None,
    language: str = "en",
    target_seconds: int = 40,
    single_scene_index: Optional[int] = None,
    token: Optional[str] = None,
) -> dict[str, Any]:
    """Generate a style-matched, topic-driven Three.js + PhysicalWorld HTML composition."""
    style = pick_style_for_topic(topic, angle, explicit_style_id=style_id)
    archetype = _infer_archetype(style, topic, angle)
    shots, total_dur, entities = _build_shots_from_inputs(
        topic=topic,
        angle=angle,
        raw_content=raw_content,
        scenes=scenes,
        style=style,
        archetype=archetype,
        language=language,
        target_seconds=target_seconds,
        token=token,
    )
    if single_scene_index is not None and 0 <= single_scene_index < len(shots):
        one = dict(shots[single_scene_index])
        one["start"] = 0.0
        shots = [one]
        total_dur = max(4.0, float(one["duration"]))

    palette = list(style.get("palette") or ["#0B0E14", "#F8FAFC", "#F59E0B", "#38BDF8"])
    accent = next((c for c in palette[1:] if c.startswith("#") and c.lower() not in ("#ffffff", "#000000", "#14161c", "#050505")), "#F59E0B")
    accent2 = next((c for c in palette[2:] if c.startswith("#") and c.lower() != accent.lower() and c.lower() not in ("#ffffff", "#000000")), "#38BDF8")
    world_preset = "noir-maquette" if archetype == "topographic_map" else (style.get("world_preset") or "gallery-daylight")
    bgm = "docu_drone" if archetype == "topographic_map" else (style.get("bgm") or "editorial_pulse")

    events = []
    for i, s in enumerate(shots):
        t0 = float(s["start"])
        events.append({"t": round(t0 + 0.05, 2), "sfx": "whoosh" if i > 0 else "sub_drop", "gain": 0.55})
        events.append({"t": round(t0 + 0.7, 2), "sfx": "marker" if archetype == "topographic_map" else "pop", "gain": 0.45})
    events.append({"t": round(max(0.5, total_dur - 0.6), 2), "sfx": "chime", "gain": 0.5})

    timed_lines = [{"at": float(s["start"]), "text": s["narration"]} for s in shots if s.get("narration")]

    config_json = json.dumps({
        "id": style["id"],
        "archetype": archetype,
        "title": topic or style["title"],
        "styleTitle": style["title"],
        "worldPreset": world_preset,
        "accent": accent,
        "accent2": accent2,
        "station": style.get("station") or "05-finance-maps",
        "duration": total_dur,
        "bgm": bgm,
        "lang": language or "en",
        "entities": entities,
        "shots": shots,
        "events": events,
        "narration": timed_lines,
    }, ensure_ascii=False)

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{(topic or "CraftStudio 3D Explainer").replace("<", "").replace(">", "")}</title>
<script type="importmap">{{"imports":{{"three":"/node_modules/three/build/three.module.js"}}}}</script>
</head>
<body>
<script type="module">
import * as THREE from "three";
import {{ ExplainerStage }} from "/core/runtime/stage.js";
import {{ TAU, smoothstep, lerp, clamp, noise2D }} from "/core/runtime/motion.js";
import {{ createPhysicalWorld, drawPhysicalCaption }} from "/core/runtime/physical-world.js";

const CFG = {config_json};

const st = new ExplainerStage({{
  id: CFG.id,
  title: CFG.title,
  duration: CFG.duration,
  fps: 30,
  bg: CFG.worldPreset === "noir-maquette" ? "#071526" : "#FBF9F5",
  chapters: CFG.shots.map((s) => ({{ start: s.start, end: s.start + s.duration, title: s.title }})),
  events: CFG.events,
}});
st.meta.bgm = CFG.bgm;
st.meta.lang = CFG.lang;
st.meta.narration = CFG.narration;

const world = createPhysicalWorld(CFG.worldPreset, {{
  fov: 36,
  shadowSpan: 18,
  floor: CFG.archetype !== "topographic_map" && CFG.archetype !== "cosmos_science",
  floorY: -1.4,
}});

const accentColor = new THREE.Color(CFG.accent);
const accent2Color = new THREE.Color(CFG.accent2);

const baseMat = new THREE.MeshStandardMaterial({{
  color: world.preset.isLight ? 0xf8fafc : 0x162436,
  roughness: 0.42,
  metalness: 0.2,
}});
const heroMat = new THREE.MeshStandardMaterial({{
  color: accentColor,
  roughness: 0.28,
  metalness: 0.35,
  emissive: accentColor,
  emissiveIntensity: 0.16,
}});
const secMat = new THREE.MeshStandardMaterial({{
  color: accent2Color,
  roughness: 0.3,
  metalness: 0.25,
}});

let updateArchetype = () => {{}};

if (CFG.archetype === "topographic_map") {{
  // Sculpted Dark Topographic Strait / Coastal Terrain + Glowing Route + Tracking Spotlight + Ship
  world.hemi.intensity = 0.72;
  world.sun.intensity = 1.65;
  world.sun.color.set("#ffe6b3");
  world.sun.position.set(-6, 12, 5);

  const mapGroup = new THREE.Group();
  world.scene.add(mapGroup);

  // Dark bathymetric ocean sheet beneath the sculpted landmasses
  const oceanGeo = new THREE.PlaneGeometry(54, 42, 48, 48).rotateX(-Math.PI / 2);
  const oceanMat = new THREE.MeshStandardMaterial({{
    color: 0x061b2e,
    roughness: 0.24,
    metalness: 0.55,
  }});
  const ocean = new THREE.Mesh(oceanGeo, oceanMat);
  ocean.position.y = -0.18;
  ocean.receiveShadow = true;
  mapGroup.add(ocean);

  // Sculpted dual-coast topographic relief mesh separated by a sinuous strait narrows
  const segX = 112, segZ = 76;
  const terrGeo = new THREE.PlaneGeometry(24, 16, segX, segZ).rotateX(-Math.PI / 2);
  const pos = terrGeo.attributes.position;
  const colors = new Float32Array(pos.count * 3);
  const cDeep = new THREE.Color("#071e31");
  const cShelf = new THREE.Color("#0d5c63");
  const cShore = new THREE.Color("#28464b");
  const cHigh = new THREE.Color("#8b734b");
  const cRidge = new THREE.Color("#d9b36c");

  function straitElevation(x, z) {{
    const channelCenterZ = Math.sin(x * 0.26) * 1.35 + Math.cos(x * 0.14) * 0.45;
    const channelHalfWidth = 1.45 + 0.08 * (x * x);
    const distFromChannel = Math.abs(z - channelCenterZ) - channelHalfWidth;
    if (distFromChannel < -0.5) return -0.35;
    const ridgeNoise =
      noise2D(x * 0.34, z * 0.34, 42) * 1.35 +
      noise2D(x * 0.88, z * 0.88, 91) * 0.45 +
      Math.abs(noise2D(x * 1.6, z * 1.6, 17)) * 0.22;
    const bank = smoothstep(-0.5, 2.4, distFromChannel);
    const edgeTaper = (1 - smoothstep(8.2, 11.8, Math.abs(x))) * (1 - smoothstep(5.4, 7.8, Math.abs(z)));
    return lerp(-0.35, 0.22 + ridgeNoise * bank, bank) * edgeTaper - 0.15 * (1 - edgeTaper);
  }}

  for (let i = 0; i < pos.count; i++) {{
    const x = pos.getX(i);
    const z = pos.getZ(i);
    const y = straitElevation(x, z);
    pos.setY(i, y);

    const col = cDeep.clone();
    if (y > -0.16 && y <= 0.02) col.lerp(cShelf, smoothstep(-0.16, 0.02, y));
    else if (y > 0.02) {{
      col.copy(cShore).lerp(cHigh, smoothstep(0.05, 1.05, y));
      if (y > 0.95) col.lerp(cRidge, smoothstep(0.95, 1.75, y));
      // Crisp topographic contour bands every 0.26 units
      const band = Math.abs(((y * 4.2) % 1) - 0.5);
      if (band < 0.07) col.lerp(cRidge, 0.45);
    }}
    col.toArray(colors, i * 3);
  }}
  terrGeo.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  terrGeo.computeVertexNormals();
  const terrain = new THREE.Mesh(
    terrGeo,
    new THREE.MeshStandardMaterial({{ vertexColors: true, roughness: 0.85, metalness: 0.08 }})
  );
  terrain.castShadow = true;
  terrain.receiveShadow = true;
  mapGroup.add(terrain);

  // Glowing shipping corridor curve threading through the strait narrows
  const routePts = [];
  for (let i = 0; i <= 32; i++) {{
    const u = i / 32;
    const x = lerp(-9.5, 9.5, u);
    const z = Math.sin(x * 0.26) * 1.35 + Math.cos(x * 0.14) * 0.45;
    routePts.push(new THREE.Vector3(x, -0.04, z));
  }}
  const routeCurve = new THREE.CatmullRomCurve3(routePts);
  const routeGeo = new THREE.TubeGeometry(routeCurve, 96, 0.065, 8, false);
  const routeMesh = new THREE.Mesh(
    routeGeo,
    new THREE.MeshStandardMaterial({{
      color: accentColor,
      emissive: accentColor,
      emissiveIntensity: 0.85,
      roughness: 0.25,
    }})
  );
  mapGroup.add(routeMesh);

  // 3D Tanker / Cargo Vessel moving cleanly along the strait
  const vessel = new THREE.Group();
  const hull = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.16, 1.32), new THREE.MeshStandardMaterial({{ color: 0x1e293b, roughness: 0.4 }}));
  hull.position.y = 0.06;
  hull.castShadow = true;
  vessel.add(hull);
  const deck = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.1, 0.9), heroMat);
  deck.position.set(0, 0.17, 0.06);
  vessel.add(deck);
  const bridge = new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.22, 0.24), new THREE.MeshStandardMaterial({{ color: 0xf8fafc, roughness: 0.3 }}));
  bridge.position.set(0, 0.25, -0.42);
  vessel.add(bridge);
  mapGroup.add(vessel);

  // Warm overhead spotlight + soft floor illumination pool tracking the vessel
  const spotLight = new THREE.SpotLight(0xffcb6b, 5.2, 26, Math.PI * 0.2, 0.62, 1.1);
  spotLight.position.set(0, 8.2, 1.5);
  spotLight.castShadow = true;
  mapGroup.add(spotLight);
  mapGroup.add(spotLight.target);

  const poolMesh = new THREE.Mesh(
    new THREE.RingGeometry(0.15, 2.55, 48).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({{ color: accentColor, transparent: true, opacity: 0.16 }})
  );
  poolMesh.position.y = -0.14;
  mapGroup.add(poolMesh);

  const northAnchor = new THREE.Vector3(-1.4, 1.25, -3.6);
  const southAnchor = new THREE.Vector3(0.2, 1.18, 5.2);
  const centerAnchor = new THREE.Vector3(0.0, 0.18, 0.45);

  updateArchetype = (t, shot, idx, isPort) => {{
    const normT = clamp(t / Math.max(1, CFG.duration), 0, 1);
    const focus = routeCurve.getPointAt(clamp(lerp(0.08, 0.92, normT), 0, 1));
    const tan = routeCurve.getTangentAt(clamp(lerp(0.08, 0.92, normT), 0, 1));
    vessel.position.set(focus.x, -0.1, focus.z);
    vessel.rotation.y = Math.atan2(tan.x, tan.z);

    spotLight.position.set(focus.x - 1.2, 7.6, focus.z + 1.8);
    spotLight.target.position.copy(focus);
    poolMesh.position.set(focus.x, -0.14, focus.z);
    poolMesh.scale.setScalar(0.95 + Math.sin(t * 2.5) * 0.12);

    // Multi-act camera choreography across coastal relief -> narrows zoom -> wide strategic atlas
    const orbit = idx * 0.42 + t * 0.16;
    const dist = idx === 1 ? (isPort ? 13.0 : 8.4) : idx === 2 ? (isPort ? 14.5 : 9.6) : (isPort ? 16.5 : 11.4);
    world.camera.position.set(
      lerp(focus.x * 0.35, 0, idx >= 3 ? 0.8 : 0.2) + Math.sin(orbit) * 3.8,
      (isPort ? 7.4 : 6.2) + (idx >= 3 ? 1.8 : 0) + Math.cos(t * 0.4) * 0.35,
      dist + Math.cos(orbit) * 1.4
    );
    world.camera.lookAt(focus.x * 0.45, 0.1, focus.z * 0.4);

    world.renderToStage(st, {{ bgTop: "#05111e", bgBottom: "#0a1e33" }});

    // Subtle Wendover-style top-left radial emblem + corner color stripes
    const ctx = st.ctx;
    const W = st.W, H = st.H;
    const r = isPort ? 52 : 60;
    ctx.save();
    ctx.translate(st.safe.left + r, st.safe.top + r);
    ctx.beginPath();
    ctx.arc(0, 0, r, 0, TAU);
    ctx.fillStyle = "#162638";
    ctx.fill();
    ctx.clip();
    const bands = ["#ed383a", "#ff7429", "#ffad29", "#ffda38", "#fffdf5"];
    for (let bi = 0; bi < 5; bi++) {{
      ctx.fillStyle = bands[bi];
      ctx.beginPath();
      ctx.arc(0, 0, r * (1 - bi * 0.13), 0, TAU);
      ctx.fill();
    }}
    ctx.fillStyle = "#0e1c2b";
    ctx.beginPath();
    ctx.moveTo(-r, 0); ctx.lineTo(-r * 0.4, r * 0.3); ctx.lineTo(0, -r * 0.08);
    ctx.lineTo(r * 0.42, r * 0.32); ctx.lineTo(r, -r * 0.05); ctx.lineTo(r, r); ctx.lineTo(-r, r);
    ctx.fill();
    ctx.restore();

    // Diagonal amber/crimson signature stripes in bottom-right corner
    ctx.save();
    ctx.translate(W, H);
    ctx.rotate(-Math.PI / 4);
    ["#ffda38", "#ffad29", "#ff7429", "#ed383a"].forEach((sc, si) => {{
      ctx.fillStyle = sc;
      const step = isPort ? 16 : 18;
      ctx.fillRect(-320, -step * (5.2 - si), 640, step + 1);
    }});
    ctx.restore();

    // Project 3D landmass & chokepoint anchors to clean Canvas geographic callout tags
    function drawMapTag(anchor, label, colorAccent, yOffset = 0) {{
      const p = anchor.clone().project(world.camera);
      const sx = clamp((p.x + 1) * W * 0.5, st.safe.left + 120, st.safe.right - 120);
      const sy = clamp((1 - p.y) * H * 0.5 + yOffset, H * 0.28, H * 0.72);
      ctx.save();
      ctx.beginPath();
      ctx.arc(sx, sy, 6, 0, TAU);
      ctx.fillStyle = colorAccent;
      ctx.fill();
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 2.5;
      ctx.stroke();

      ctx.font = `900 ${{isPort ? 22 : 20}}px "Arial Black", Arial, sans-serif`;
      const tw = ctx.measureText(label).width;
      const bx = sx - (tw + 26) * 0.5;
      const by = sy - 42;
      ctx.fillStyle = "rgba(4, 8, 15, 0.92)";
      ctx.fillRect(bx, by, tw + 26, 30);
      ctx.fillStyle = colorAccent;
      ctx.fillRect(bx, by + 27, tw + 26, 3);
      ctx.fillStyle = "#f8fafc";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(label, sx, by + 14);
      ctx.restore();
    }}

    drawMapTag(northAnchor, CFG.entities.left_label, "#f59e0b", -12);
    drawMapTag(southAnchor, CFG.entities.right_label, "#38bdf8", 12);
    drawMapTag(centerAnchor, CFG.entities.center_label, CFG.accent, -4);
  }};
}} else if (CFG.archetype === "aviation_corridor") {{
  const planeGroup = new THREE.Group();
  world.scene.add(planeGroup);

  const fuselage = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.22, 3.6, 20).rotateZ(Math.PI * 0.5), baseMat);
  fuselage.castShadow = true;
  planeGroup.add(fuselage);
  const wing = new THREE.Mesh(new THREE.BoxGeometry(0.95, 0.08, 4.2), heroMat);
  wing.position.set(-0.15, 0.02, 0);
  wing.castShadow = true;
  planeGroup.add(wing);
  const tail = new THREE.Mesh(new THREE.BoxGeometry(0.65, 0.85, 0.1), secMat);
  tail.position.set(-1.55, 0.45, 0);
  planeGroup.add(tail);

  const arcPts = [
    new THREE.Vector3(-4.2, -0.5, 1.4),
    new THREE.Vector3(-1.4, 0.9, 0.2),
    new THREE.Vector3(1.6, 1.1, -0.4),
    new THREE.Vector3(4.2, 0.2, -1.2),
  ];
  const arcCurve = new THREE.CatmullRomCurve3(arcPts);
  const arcTube = new THREE.Mesh(new THREE.TubeGeometry(arcCurve, 64, 0.05, 8, false), heroMat);
  world.scene.add(arcTube);

  updateArchetype = (t, shot, idx, isPort) => {{
    const u = (t * 0.22) % 1;
    const pt = arcCurve.getPointAt(u);
    planeGroup.position.copy(pt).add(new THREE.Vector3(0, 0.25 + Math.sin(t * 2.2) * 0.08, 0));
    planeGroup.rotation.z = Math.sin(t * 1.4) * 0.14;
    planeGroup.rotation.y = Math.cos(t * 0.7) * 0.2;
    world.camera.position.set(Math.sin(t * 0.35 + idx * 0.5) * 3.8, isPort ? 4.0 : 3.1, isPort ? 12.8 : 9.4);
    world.camera.lookAt(0, 0.4, 0);
    world.renderToStage(st);
  }};
}} else if (CFG.archetype === "cosmos_science") {{
  const cosmos = new THREE.Group();
  world.scene.add(cosmos);
  const planet = new THREE.Mesh(new THREE.SphereGeometry(1.45, 36, 36), heroMat);
  cosmos.add(planet);
  const orbitRing = new THREE.Mesh(new THREE.TorusGeometry(2.6, 0.06, 16, 80), secMat);
  orbitRing.rotation.x = Math.PI * 0.38;
  cosmos.add(orbitRing);
  const moon = new THREE.Mesh(new THREE.SphereGeometry(0.34, 24, 24), baseMat);
  cosmos.add(moon);

  updateArchetype = (t, shot, idx, isPort) => {{
    planet.rotation.y = t * 0.35;
    orbitRing.rotation.z = t * 0.22;
    const ma = t * 1.45 + idx;
    moon.position.set(Math.cos(ma) * 2.6, Math.sin(ma) * 0.9, Math.sin(ma) * 2.6);
    world.camera.position.set(Math.sin(t * 0.3) * 3.2, isPort ? 3.5 : 2.6, isPort ? 12.4 : 9.2);
    world.camera.lookAt(0, 0, 0);
    world.renderToStage(st);
  }};
}} else {{
  // Modular Isometric Nodes / Editorial Relief Plinths + Streaming Data Buses
  const cluster = new THREE.Group();
  world.scene.add(cluster);
  const nodes = [];
  const coords = [[-2.6, 0.3], [-0.9, -0.5], [0.9, 0.4], [2.6, -0.3]];
  for (let i = 0; i < coords.length; i++) {{
    const [nx, nz] = coords[i];
    const h = 1.2 + (i % 3) * 0.55;
    const m = new THREE.Mesh(new THREE.BoxGeometry(1.0, h, 1.0), i === 1 ? heroMat : i === 2 ? secMat : baseMat);
    m.position.set(nx, -1.4 + h * 0.5, nz);
    m.castShadow = m.receiveShadow = true;
    cluster.add(m);
    nodes.push({{ m, baseY: -1.4 + h * 0.5, phase: i * 1.2 }});
  }}
  const busCurve = new THREE.CatmullRomCurve3(coords.map(([nx, nz], i) => new THREE.Vector3(nx, -0.2 + (i % 2) * 0.35, nz)));
  const bus = new THREE.Mesh(new THREE.TubeGeometry(busCurve, 64, 0.055, 8, false), heroMat);
  cluster.add(bus);
  const packet = new THREE.Mesh(new THREE.SphereGeometry(0.24, 20, 20), secMat);
  cluster.add(packet);

  updateArchetype = (t, shot, idx, isPort) => {{
    const enter = smoothstep(0, 0.55, clamp(t - shot.start, 0, shot.duration));
    cluster.rotation.y = Math.sin(t * 0.35) * 0.35 + idx * 0.25;
    nodes.forEach((nd, ni) => {{
      nd.m.position.y = nd.baseY + Math.sin(t * 2.2 + nd.phase) * 0.16 + (ni === (idx % nodes.length) ? 0.28 * enter : 0);
    }});
    const pt = busCurve.getPointAt((t * 0.4) % 1);
    packet.position.copy(pt);
    world.camera.position.set(Math.sin(t * 0.4 + idx * 0.5) * 4.2, isPort ? 4.2 : 3.2, isPort ? 13.4 : 9.8);
    world.camera.lookAt(0, 0.1, 0);
    world.renderToStage(st);
  }};
}}

function resolveShot(t) {{
  for (let i = CFG.shots.length - 1; i >= 0; i--) {{
    if (t >= CFG.shots[i].start) return [CFG.shots[i], i];
  }}
  return [CFG.shots[0], 0];
}}

st.start((t, stage) => {{
  const W = stage.W || stage.width || 1920;
  const H = stage.H || stage.height || 1080;
  stage.w = W;
  stage.h = H;
  const isPort = H > W;
  const [shot, idx] = resolveShot(t);

  updateArchetype(t, shot, idx, isPort);

  const cx = W * 0.5;
  const cy = H * (isPort ? 0.54 : 0.57);
  stage.registerObstacleRect({{
    x0: cx - W * (isPort ? 0.28 : 0.2),
    y0: cy - H * (isPort ? 0.13 : 0.14),
    x1: cx + W * (isPort ? 0.28 : 0.2),
    y1: cy + H * (isPort ? 0.13 : 0.14),
    label: CFG.archetype,
  }});

  const inkPrimary = CFG.archetype === "topographic_map" ? "#F8FAFC" : world.preset.inkPrimary;
  const inkSecondary = CFG.archetype === "topographic_map" ? "#CBD5E1" : world.preset.inkSecondary;

  const chipText = isPort
    ? (CFG.entities.metric_badge || CFG.styleTitle).toUpperCase().slice(0, 26)
    : `${{CFG.styleTitle.toUpperCase()}} · ${{CFG.entities.metric_badge}}`.slice(0, 56);
  stage.drawChip(chipText, W * 0.5, isPort ? 176 : 86, {{
    size: isPort ? 16 : 17,
    align: "center",
    bg: CFG.archetype === "topographic_map" ? "rgba(6, 12, 22, 0.94)" : (world.preset.isLight ? "rgba(255,255,255,0.94)" : "rgba(15,23,42,0.90)"),
    border: CFG.accent,
    color: CFG.archetype === "topographic_map" ? "#FDE68A" : (world.preset.isLight ? CFG.accent : "#93C5FD"),
    radius: 999,
    padX: 16,
    padY: 8,
  }});

  stage.drawText(shot.title, W * 0.5, isPort ? 260 : 158, {{
    size: isPort ? 52 : 50,
    maxWidth: W - (isPort ? 150 : 280),
    weight: 900,
    align: "center",
    baseline: "middle",
    color: inkPrimary,
    role: "headline",
  }});

  stage.drawText(shot.subtitle, W * 0.5, isPort ? 324 : 216, {{
    size: isPort ? 25 : 23,
    maxWidth: W - (isPort ? 160 : 340),
    weight: 600,
    align: "center",
    baseline: "middle",
    color: inkSecondary,
    role: "subtitle",
  }});

  const pills = (shot.pills || []).slice(0, 3);
  if (pills.length > 0) {{
    const pillY = H - (isPort ? 305 : 165);
    const gap = isPort ? 290 : 330;
    const startX = cx - ((pills.length - 1) * gap) / 2;
    pills.forEach((lbl, pi) => {{
      const px = isPort && pills.length > 2 ? cx : startX + pi * gap;
      const py = isPort && pills.length > 2 ? pillY - (pills.length - 1 - pi) * 62 : pillY;
      stage.drawChip(lbl, px, py, {{
        size: isPort ? 22 : 19,
        align: "center",
        bg: CFG.archetype === "topographic_map" ? "rgba(4, 8, 15, 0.92)" : (world.preset.isLight ? "#FFFFFF" : "#111827"),
        border: pi === 0 ? CFG.accent : CFG.accent2,
        color: inkPrimary,
        radius: 10,
        padX: 18,
        padY: 9,
      }});
    }});
  }}

  drawPhysicalCaption(stage, shot.narration, world.preset, {{
    y: H - (isPort ? 205 : 88),
    maxWidth: W - (isPort ? 150 : 320),
    size: isPort ? 27 : 23,
  }});
}});
</script>
</body>
</html>
"""
    os.makedirs(os.path.dirname(os.path.abspath(out_html_path)), exist_ok=True)
    with open(out_html_path, "w", encoding="utf-8") as f:
        f.write(html)

    return {
        "html_path": out_html_path,
        "style": style,
        "archetype": archetype,
        "entities": entities,
        "shots": shots,
        "duration": total_dur,
        "bgm": bgm,
        "world_preset": world_preset,
    }
