"""Deterministic Three.js + Canvas scene HTML composer for Explainer3D."""
import json
import os
import re
from typing import Any, Optional

from engines.explainer3d.catalog import pick_style_for_topic


def _short_label(text: str, max_words: int = 5) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9:/\-\.\+\s&?]", " ", str(text or "")).strip()
    words = [w for w in cleaned.split() if w]
    return " ".join(words[:max_words]) or "Key Concept"


def _build_shots_from_inputs(
    topic: str,
    angle: str = "",
    raw_content: str = "",
    scenes: Optional[list[dict[str, Any]]] = None,
    target_seconds: int = 45,
) -> tuple[list[dict[str, Any]], float]:
    """Convert CraftStudio scenes or topic/notes into evenly paced 3D shots."""
    shots: list[dict[str, Any]] = []
    if scenes:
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
        return shots, round(max(8.0, cursor + 1.5), 2)

    # Generate multi-act breakdown directly from topic / angle / raw_content
    clean_topic = (topic or "Distributed Systems").strip()
    clean_angle = (angle or "First-principles 3D breakdown").strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", (raw_content or "").strip()) if len(s.strip()) > 8]

    act_templates = [
        (_short_label(clean_topic, 5), "Core Concept", sentences[0] if len(sentences) > 0 else f"Why {clean_topic} matters in modern engineering and how its core mechanism works.", ["Problem", "Core Idea"]),
        ("How It Works", "3D Architecture Flow", sentences[1] if len(sentences) > 1 else f"Step by step, {clean_topic} routes data cleanly through isolated stages with zero bottlenecks.", ["Stage 01", "Stage 02", "Stage 03"]),
        ("Key Tradeoffs & Scale", clean_angle[:42], sentences[2] if len(sentences) > 2 else f"At scale, {clean_topic} balances throughput, reliability, and low latency cleanly.", ["Throughput", "Latency", "Reliability"]),
        ("Distributed Craft", "Subscribe for Deep Dives", f"That is {clean_topic} explained clearly in 3D. Subscribe to Distributed Craft for more deep dives.", ["Distributed Craft", "Subscribe"]),
    ]
    total_dur = float(max(20, min(120, target_seconds or 40)))
    each = round(total_dur / len(act_templates), 2)
    cursor = 0.0
    for title, sub, narr, pills in act_templates:
        shots.append({
            "start": round(cursor, 2),
            "duration": each,
            "title": title,
            "subtitle": _short_label(sub, 6),
            "narration": narr,
            "pills": pills,
        })
        cursor += each
    return shots, round(cursor + 1.0, 2)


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
) -> dict[str, Any]:
    """Generate a deterministic Three.js + PhysicalWorld HTML composition tailored to topic & channel style."""
    style = pick_style_for_topic(topic, angle, explicit_style_id=style_id)
    shots, total_dur = _build_shots_from_inputs(
        topic=topic,
        angle=angle,
        raw_content=raw_content,
        scenes=scenes,
        target_seconds=target_seconds,
    )
    if single_scene_index is not None and 0 <= single_scene_index < len(shots):
        one = dict(shots[single_scene_index])
        one["start"] = 0.0
        shots = [one]
        total_dur = max(4.0, float(one["duration"]))

    palette = list(style.get("palette") or ["#FBF9F5", "#14161C", "#2563EB", "#10B981"])
    accent = next((c for c in palette[1:] if c.startswith("#") and c.lower() not in ("#ffffff", "#000000", "#14161c", "#050505")), "#2563EB")
    accent2 = next((c for c in palette[2:] if c.startswith("#") and c.lower() != accent.lower() and c.lower() not in ("#ffffff", "#000000")), "#10B981")
    world_preset = style.get("world_preset") or "gallery-daylight"
    bgm = style.get("bgm") or "editorial_pulse"

    events = []
    for i, s in enumerate(shots):
        t0 = float(s["start"])
        events.append({"t": round(t0 + 0.05, 2), "sfx": "whoosh" if i > 0 else "click", "gain": 0.55})
        events.append({"t": round(t0 + 0.65, 2), "sfx": "pop", "gain": 0.45})
    events.append({"t": round(max(0.5, total_dur - 0.6), 2), "sfx": "chime", "gain": 0.5})

    timed_lines = [{"at": float(s["start"]), "text": s["narration"]} for s in shots if s.get("narration")]

    config_json = json.dumps({
        "id": style["id"],
        "title": topic or style["title"],
        "styleTitle": style["title"],
        "worldPreset": world_preset,
        "accent": accent,
        "accent2": accent2,
        "station": style.get("station") or "03-ai-tech",
        "duration": total_dur,
        "bgm": bgm,
        "lang": language or "en",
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
import {{ TAU, smoothstep, lerp, clamp }} from "/core/runtime/motion.js";
import {{ createPhysicalWorld, drawPhysicalCaption }} from "/core/runtime/physical-world.js";

const CFG = {config_json};

const st = new ExplainerStage({{
  id: CFG.id,
  title: CFG.title,
  duration: CFG.duration,
  fps: 30,
  bg: CFG.worldPreset === "noir-maquette" ? "#0B0F17" : "#FBF9F5",
  chapters: CFG.shots.map((s) => ({{ start: s.start, end: s.start + s.duration, title: s.title }})),
  events: CFG.events,
}});
st.meta.bgm = CFG.bgm;
st.meta.lang = CFG.lang;
st.meta.narration = CFG.narration;

const world = createPhysicalWorld(CFG.worldPreset, {{
  fov: 36,
  shadowSpan: 14,
  floorY: -1.4,
}});

const accentColor = new THREE.Color(CFG.accent);
const accent2Color = new THREE.Color(CFG.accent2);

const baseMat = new THREE.MeshStandardMaterial({{
  color: world.preset.isLight ? 0xf8fafc : 0x1e293b,
  roughness: 0.35,
  metalness: 0.18,
}});
const heroMat = new THREE.MeshStandardMaterial({{
  color: accentColor,
  roughness: 0.25,
  metalness: 0.3,
}});
const secMat = new THREE.MeshStandardMaterial({{
  color: accent2Color,
  roughness: 0.3,
  metalness: 0.25,
}});

// Main deterministic 3D sculpture cluster centered neatly in lower-center stage
const cluster = new THREE.Group();
world.scene.add(cluster);

const towers = [];
const towerCoords = [[-2.6, 0.2], [-0.9, -0.4], [0.9, 0.3], [2.6, -0.2]];
for (let i = 0; i < towerCoords.length; i++) {{
  const [tx, tz] = towerCoords[i];
  const h = 1.6 + (i % 3) * 0.65;
  const geom = new THREE.BoxGeometry(1.05, h, 1.05);
  const mesh = new THREE.Mesh(geom, i === 1 ? heroMat : i === 2 ? secMat : baseMat);
  mesh.position.set(tx, -1.4 + h * 0.5, tz);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  cluster.add(mesh);
  towers.push({{ mesh, baseY: -1.4 + h * 0.5, h, phase: i * 1.1 }});
}}

const ringGeom = new THREE.TorusGeometry(2.95, 0.055, 16, 72);
const ringMesh = new THREE.Mesh(ringGeom, heroMat);
ringMesh.rotation.x = Math.PI * 0.5;
ringMesh.position.y = -0.35;
ringMesh.castShadow = true;
cluster.add(ringMesh);

const orbMesh = new THREE.Mesh(new THREE.SphereGeometry(0.28, 24, 24), secMat);
orbMesh.castShadow = true;
cluster.add(orbMesh);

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
  const localT = clamp(t - shot.start, 0, shot.duration);
  const enter = smoothstep(0, 0.55, localT);

  // Dynamic Three.js camera glide + object animation (strictly deterministic function of t)
  const orbit = (idx * 0.55) + t * 0.48;
  world.camera.position.set(
    Math.sin(orbit) * 4.4,
    (isPort ? 4.2 : 3.2) + Math.cos(t * 0.65) * 0.75,
    (isPort ? 13.4 : 9.8) + Math.sin(t * 0.55) * 1.6
  );
  world.camera.lookAt(Math.sin(t * 0.4) * 0.35, isPort ? 0.4 : 0.1, 0);

  cluster.rotation.y = t * 0.42 + idx * 0.35;
  towers.forEach((tw, ti) => {{
    const bob = Math.sin(t * 2.6 + tw.phase) * 0.32;
    const popScale = lerp(0.55, 1.12, enter);
    tw.mesh.scale.set(1.0, popScale, 1.0);
    tw.mesh.position.y = tw.baseY + bob + (ti === (idx % towers.length) ? 0.35 * enter : 0);
  }});
  ringMesh.rotation.z = Math.sin(t * 0.7) * 0.22;
  const orbAngle = t * 2.1;
  orbMesh.position.set(Math.cos(orbAngle) * 2.95, -0.35 + Math.sin(t * 3.1) * 0.35, Math.sin(orbAngle) * 2.95);

  world.renderToStage(stage);

  // Subtle animated vector telemetry arcs on canvas for constant crisp visual progression
  const ctx = stage.ctx;
  ctx.save();
  ctx.strokeStyle = CFG.accent;
  ctx.globalAlpha = 0.24;
  ctx.lineWidth = 2.5;
  const ringR = (isPort ? 220 : 250) + Math.sin(t * 1.8) * 18;
  ctx.beginPath();
  ctx.arc(W * 0.5, H * (isPort ? 0.54 : 0.57), ringR, t * 0.9, t * 0.9 + Math.PI * 1.25);
  ctx.stroke();
  ctx.restore();

  // Register projected bounds of core 3D sculpture so readcheck keeps text cleanly separated
  const cx = W * 0.5;
  const cy = H * (isPort ? 0.54 : 0.57);
  stage.registerObstacleRect({{
    x0: cx - W * (isPort ? 0.32 : 0.22),
    y0: cy - H * (isPort ? 0.16 : 0.18),
    x1: cx + W * (isPort ? 0.32 : 0.22),
    y1: cy + H * (isPort ? 0.16 : 0.18),
    label: "threejs-cluster",
  }});

  const inkPrimary = world.preset.inkPrimary;
  const inkSecondary = world.preset.inkSecondary;

  // Top Header Zone — strictly clear above the 3D obstacle box
  stage.drawChip(CFG.styleTitle.toUpperCase(), W * 0.5, isPort ? 168 : 88, {{
    size: isPort ? 22 : 18,
    fill: world.preset.isLight ? "rgba(255,255,255,0.9)" : "rgba(15,23,42,0.86)",
    stroke: CFG.accent,
    color: world.preset.isLight ? CFG.accent : "#93C5FD",
    radius: 999,
    padX: 18,
    padY: 8,
  }});

  stage.drawText(shot.title, W * 0.5, isPort ? 255 : 162, {{
    size: isPort ? 54 : 52,
    maxWidth: W - (isPort ? 150 : 280),
    weight: 800,
    align: "center",
    baseline: "middle",
    color: inkPrimary,
    role: "headline",
  }});

  stage.drawText(shot.subtitle, W * 0.5, isPort ? 320 : 222, {{
    size: isPort ? 26 : 24,
    maxWidth: W - (isPort ? 160 : 340),
    weight: 600,
    align: "center",
    baseline: "middle",
    color: inkSecondary,
    role: "subtitle",
  }});

  // Bottom Keyword Pills — safely below 3D cluster and above bottom safe zone
  const pills = (shot.pills || []).slice(0, 3);
  if (pills.length > 0) {{
    const pillY = H - (isPort ? 310 : 168);
    const gap = isPort ? 290 : 310;
    const startX = cx - ((pills.length - 1) * gap) / 2;
    pills.forEach((lbl, pi) => {{
      const px = isPort && pills.length > 2 ? cx : startX + pi * gap;
      const py = isPort && pills.length > 2 ? pillY - (pills.length - 1 - pi) * 62 : pillY;
      stage.drawChip(lbl, px, py, {{
        size: isPort ? 22 : 20,
        fill: world.preset.isLight ? "#FFFFFF" : "#111827",
        stroke: pi === 0 ? CFG.accent : CFG.accent2,
        color: inkPrimary,
        radius: 12,
        padX: 20,
        padY: 10,
      }});
    }});
  }}

  drawPhysicalCaption(stage, shot.narration, world.preset, {{
    y: H - (isPort ? 210 : 88),
    maxWidth: W - (isPort ? 150 : 320),
    size: isPort ? 28 : 24,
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
        "shots": shots,
        "duration": total_dur,
        "bgm": bgm,
        "world_preset": world_preset,
    }
