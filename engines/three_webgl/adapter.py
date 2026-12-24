"""Three.js + WebGL 3D Scene Renderer via headless Chrome + FFmpeg.

Renders 1280x720 24fps dark-obsidian 3D isometric/perspective architecture
scenes (glass server cubes, glowing edges, curved particle beams, 3D camera
orbit, and crisp HUD banner) matching the DistributedCraft visual standard.
"""
import json
import os
import subprocess
from typing import Optional

from core.config import BASE_DIR

THREE_JS_PATH = os.path.join(BASE_DIR, "static", "vendor", "three.min.js")


def _detect_scene_spec(scene: dict, topic: str) -> dict:
    """Pick 3D topology, node labels, and HUD text from scene narration/prompt."""
    vp = (scene.get("visual_prompt") or "").lower()
    nar = (scene.get("narration") or "").lower()
    combined = f"{vp} {nar}"

    title = topic[:48].upper()
    subtitle = "DISTRIBUTED ARCHITECTURE"
    mode = "mesh"
    nodes = [
        {"label": "NODE A", "sub": "PRIMARY", "pos": [-3.6, 0.8, 0.8], "color": "#2dd4bf"},
        {"label": "NODE B", "sub": "REPLICA", "pos": [0.0, 1.4, -2.2], "color": "#38bdf8"},
        {"label": "NODE C", "sub": "WORKER", "pos": [3.6, 0.8, 0.8], "color": "#10b981"},
        {"label": "ROUTER", "sub": "CLIENT", "pos": [0.0, 0.6, 3.2], "color": "#66fcf1"},
    ]
    edges = [(3, 0), (3, 1), (3, 2), (0, 1), (1, 2), (2, 0)]
    fail_idx = -1

    if any(k in combined for k in ["fail", "quorum", "timeout", "crash", "outage", "dead", "down"]):
        mode = "failover"
        subtitle = "QUORUM FAILOVER & RECOVERY"
        nodes = [
            {"label": "PRIMARY 1", "sub": "FAILED", "pos": [-3.8, 0.9, -0.8], "color": "#f43f5e"},
            {"label": "PRIMARY 2", "sub": "QUORUM OK", "pos": [0.0, 1.3, -2.4], "color": "#2dd4bf"},
            {"label": "PRIMARY 3", "sub": "QUORUM OK", "pos": [3.8, 0.9, -0.8], "color": "#2dd4bf"},
            {"label": "REPLICA 1", "sub": "PROMOTED", "pos": [-2.2, 0.7, 2.5], "color": "#10b981"},
        ]
        edges = [(1, 2), (1, 3), (2, 3), (0, 1)]
        fail_idx = 0
    elif any(k in combined for k in ["slot", "shard", "partition", "hash", "route", "crc16"]):
        mode = "sharding"
        subtitle = "HASH SLOT ROUTING & SHARDING"
        nodes = [
            {"label": "SMART CLIENT", "sub": "ZERO PROXY", "pos": [-4.4, 1.0, 0.0], "color": "#66fcf1"},
            {"label": "SHARD 1", "sub": "0 - 5460", "pos": [2.2, 1.8, -2.4], "color": "#2dd4bf"},
            {"label": "SHARD 2", "sub": "5461 - 10922", "pos": [2.6, 1.0, 0.4], "color": "#38bdf8"},
            {"label": "SHARD 3", "sub": "10923 - 16383", "pos": [2.2, 0.4, 3.0], "color": "#10b981"},
        ]
        edges = [(0, 1), (0, 2), (0, 3), (1, 2), (2, 3)]
    elif any(k in combined for k in ["stream", "queue", "kafka", "broker", "pipeline", "throughput", "ingest"]):
        mode = "pipeline"
        subtitle = "HIGH-THROUGHPUT DATA PIPELINE"
        nodes = [
            {"label": "PRODUCER", "sub": "EVENTS", "pos": [-4.8, 0.9, 0.0], "color": "#66fcf1"},
            {"label": "BROKER", "sub": "PARTITION", "pos": [-1.6, 1.2, -0.4], "color": "#38bdf8"},
            {"label": "CONSUMER", "sub": "WORKERS", "pos": [1.6, 1.0, 0.4], "color": "#2dd4bf"},
            {"label": "STORAGE", "sub": "COMMIT LOG", "pos": [4.8, 0.9, 0.0], "color": "#10b981"},
        ]
        edges = [(0, 1), (1, 2), (2, 3), (0, 2)]
    elif any(k in combined for k in ["split-brain", "split brain", "guard", "lock", "replica", "consistency", "security"]):
        mode = "shield"
        subtitle = "CONSISTENCY & WRITE GUARDRAILS"
        nodes = [
            {"label": "GATEWAY", "sub": "AUTH + RATE", "pos": [-4.0, 1.0, 0.0], "color": "#66fcf1"},
            {"label": "LEADER", "sub": "MIN-REPLICAS", "pos": [0.0, 1.3, 0.0], "color": "#10b981"},
            {"label": "REPLICA A", "sub": "SYNC", "pos": [3.6, 1.4, -2.0], "color": "#38bdf8"},
            {"label": "REPLICA B", "sub": "SYNC", "pos": [3.6, 0.6, 2.0], "color": "#2dd4bf"},
        ]
        edges = [(0, 1), (1, 2), (1, 3), (2, 3)]

    return {
        "title": title,
        "subtitle": subtitle,
        "mode": mode,
        "nodes": nodes,
        "edges": edges,
        "fail_idx": fail_idx,
    }


def _build_html(three_js_src: str, spec: dict, duration_s: float) -> str:
    spec_json = json.dumps(spec)
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1280px; height: 720px; overflow: hidden;
    background: #07080c; font-family: 'Inter', 'DejaVu Sans', sans-serif;
  }}
  canvas {{ display: block; width: 1280px; height: 720px; }}
  #hud {{
    position: fixed; top: 22px; left: 50%; transform: translateX(-50%);
    padding: 12px 32px; border-radius: 12px;
    background: rgba(10, 18, 28, 0.86);
    border: 1.5px solid rgba(102, 252, 241, 0.7);
    box-shadow: 0 0 28px rgba(45, 212, 191, 0.25);
    text-align: center; pointer-events: none;
  }}
  #hud-title {{
    color: #f0f4f8; font-size: 20px; font-weight: 800; letter-spacing: 0.08em;
  }}
  #hud-sub {{
    color: #66fcf1; font-size: 12px; font-weight: 700; letter-spacing: 0.16em;
    margin-top: 4px;
  }}
</style>
</head>
<body>
<div id="hud">
  <div id="hud-title">{spec["title"]}</div>
  <div id="hud-sub">{spec["subtitle"]}</div>
</div>
<script>{three_js_src}</script>
<script>
const SPEC = {spec_json};
const DURATION = {duration_s:.3f};

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x07080c);
scene.fog = new THREE.FogExp2(0x07080c, 0.042);

const camera = new THREE.PerspectiveCamera(42, 1280 / 720, 0.1, 100);
const renderer = new THREE.WebGLRenderer({{
  antialias: true,
  preserveDrawingBuffer: true,
  powerPreference: 'high-performance'
}});
renderer.setSize(1280, 720);
renderer.setPixelRatio(1);
document.body.appendChild(renderer.domElement);

// Lights
scene.add(new THREE.AmbientLight(0x88ccff, 0.65));
const dirLight = new THREE.DirectionalLight(0x66fcf1, 1.3);
dirLight.position.set(6, 12, 8);
scene.add(dirLight);
const rimLight = new THREE.PointLight(0x10b981, 1.6, 25);
rimLight.position.set(-6, 5, -5);
scene.add(rimLight);

// Perspective Floor Grid
const grid = new THREE.GridHelper(32, 32, 0x2dd4bf, 0x112233);
grid.position.y = -1.2;
scene.add(grid);

// Ambient starfield particles
const starGeo = new THREE.BufferGeometry();
const starCount = 240;
const starPos = new Float32Array(starCount * 3);
for (let i = 0; i < starCount; i++) {{
  starPos[i*3] = (Math.sin(i * 12.9898) * 18);
  starPos[i*3+1] = (Math.cos(i * 78.233) * 6 + 3.5);
  starPos[i*3+2] = (Math.sin(i * 39.425) * 16 - 2);
}}
starGeo.setAttribute('position', new THREE.BufferAttribute(starPos, 3));
const stars = new THREE.Points(starGeo, new THREE.PointsMaterial({{ color: 0x38bdf8, size: 0.08, transparent: true, opacity: 0.6 }}));
scene.add(stars);

function makeLabelSprite(title, sub, colorHex) {{
  const c = document.createElement('canvas');
  c.width = 512; c.height = 160;
  const ctx = c.getContext('2d');
  ctx.fillStyle = 'rgba(10, 18, 28, 0.85)';
  ctx.strokeStyle = colorHex;
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.roundRect(16, 16, 480, 128, 18);
  ctx.fill();
  ctx.stroke();

  ctx.fillStyle = '#f0f4f8';
  ctx.font = 'bold 34px sans-serif';
  ctx.textAlign = 'center';
  ctx.fillText(title, 256, 72);

  ctx.fillStyle = colorHex;
  ctx.font = 'bold 24px monospace';
  ctx.fillText(sub, 256, 114);

  const tex = new THREE.CanvasTexture(c);
  const mat = new THREE.SpriteMaterial({{ map: tex, transparent: true }});
  const sp = new THREE.Sprite(mat);
  sp.scale.set(2.8, 0.88, 1);
  return sp;
}}

const nodeGroups = [];
const boxGeo = new THREE.BoxGeometry(1.45, 1.45, 1.45);
const edgesGeo = new THREE.EdgesGeometry(boxGeo);
const coreGeo = new THREE.OctahedronGeometry(0.38, 0);

SPEC.nodes.forEach((n, idx) => {{
  const g = new THREE.Group();
  g.position.set(n.pos[0], n.pos[1], n.pos[2]);

  const col = new THREE.Color(n.color);
  const glassMat = new THREE.MeshPhongMaterial({{
    color: 0x0d1b2a,
    emissive: col,
    emissiveIntensity: 0.18,
    transparent: true,
    opacity: 0.86,
    shininess: 90
  }});
  const cube = new THREE.Mesh(boxGeo, glassMat);
  g.add(cube);

  const wire = new THREE.LineSegments(edgesGeo, new THREE.LineBasicMaterial({{ color: col }}));
  wire.scale.set(1.01, 1.01, 1.01);
  g.add(wire);

  const core = new THREE.Mesh(coreGeo, new THREE.MeshBasicMaterial({{ color: col }}));
  g.add(core);

  if (idx === SPEC.fail_idx) {{
    const xMat = new THREE.MeshBasicMaterial({{ color: 0xf43f5e }});
    const barGeo = new THREE.BoxGeometry(1.9, 0.16, 0.16);
    const b1 = new THREE.Mesh(barGeo, xMat); b1.rotation.z = Math.PI / 4; b1.position.z = 0.85;
    const b2 = new THREE.Mesh(barGeo, xMat); b2.rotation.z = -Math.PI / 4; b2.position.z = 0.85;
    g.add(b1); g.add(b2);
  }}

  const label = makeLabelSprite(n.label, n.sub, n.color);
  label.position.set(0, -1.35, 0);
  g.add(label);

  scene.add(g);
  nodeGroups.push({{ group: g, cube, core, baseY: n.pos[1], idx }});
}});

// Optional guardrail ring for shield mode
let shieldRing = null;
if (SPEC.mode === 'shield') {{
  const ringGeo = new THREE.TorusGeometry(2.3, 0.04, 16, 64);
  shieldRing = new THREE.Mesh(ringGeo, new THREE.MeshBasicMaterial({{ color: 0x10b981, transparent: true, opacity: 0.7 }}));
  shieldRing.rotation.x = Math.PI / 2;
  shieldRing.position.set(0, 1.2, 0);
  scene.add(shieldRing);
}}

// Curved glowing links + animated data packets
const packetLinks = [];
const packetGeo = new THREE.SphereGeometry(0.14, 16, 16);

SPEC.edges.forEach((e, idx) => {{
  const p0 = new THREE.Vector3(...SPEC.nodes[e[0]].pos);
  const p2 = new THREE.Vector3(...SPEC.nodes[e[1]].pos);
  const mid = p0.clone().add(p2).multiplyScalar(0.5);
  mid.y += 0.9 + (idx % 2) * 0.45;
  const curve = new THREE.QuadraticBezierCurve3(p0, mid, p2);

  const tubeGeo = new THREE.TubeGeometry(curve, 32, 0.03, 8, false);
  const tubeMat = new THREE.MeshBasicMaterial({{
    color: (e[0] === SPEC.fail_idx || e[1] === SPEC.fail_idx) ? 0xf43f5e : 0x2dd4bf,
    transparent: true,
    opacity: 0.35
  }});
  scene.add(new THREE.Mesh(tubeGeo, tubeMat));

  const pktCol = (e[0] === SPEC.fail_idx || e[1] === SPEC.fail_idx) ? 0xf43f5e : 0x66fcf1;
  const pkt1 = new THREE.Mesh(packetGeo, new THREE.MeshBasicMaterial({{ color: pktCol }}));
  const pkt2 = new THREE.Mesh(packetGeo, new THREE.MeshBasicMaterial({{ color: 0x10b981 }}));
  scene.add(pkt1);
  scene.add(pkt2);
  packetLinks.push({{ curve, pkt1, pkt2, offset: idx * 0.23 }});
}});

window.renderFrame = function(t) {{
  const p = Math.min(1, Math.max(0, t / Math.max(0.1, DURATION)));
  // Smooth cinematic 3D orbit
  const angle = -0.35 + p * 0.7;
  const radius = 11.2 - Math.sin(p * Math.PI) * 1.1;
  camera.position.set(Math.sin(angle) * radius, 4.4 + Math.sin(p * Math.PI * 2) * 0.35, Math.cos(angle) * radius);
  camera.lookAt(0, 0.6, 0);

  nodeGroups.forEach((ng) => {{
    ng.group.position.y = ng.baseY + Math.sin(t * 2.1 + ng.idx * 1.4) * 0.14;
    ng.cube.rotation.y = t * 0.35 + ng.idx * 0.5;
    ng.core.rotation.x = t * 1.2;
    ng.core.rotation.y = t * 1.5;
  }});

  if (shieldRing) {{
    shieldRing.rotation.z = t * 0.8;
    const s = 1 + Math.sin(t * 3.0) * 0.04;
    shieldRing.scale.set(s, s, 1);
  }}

  packetLinks.forEach((pl) => {{
    const u1 = (t * 0.55 + pl.offset) % 1;
    const u2 = (t * 0.55 + pl.offset + 0.5) % 1;
    pl.pkt1.position.copy(pl.curve.getPointAt(u1));
    pl.pkt2.position.copy(pl.curve.getPointAt(u2));
  }});

  stars.rotation.y = t * 0.03;
  renderer.render(scene, camera);
}};

window.renderFrame(0);
</script>
</body>
</html>"""


def render_threejs_scene_clip(scene: dict, topic: str, out_mp4: str, dur_s: float = 8.0, fps: int = 24) -> None:
    """Render a 1280x720 WebGL Three.js 3D scene clip to MP4 via headless Chrome + FFmpeg."""
    if not os.path.exists(THREE_JS_PATH):
        raise FileNotFoundError(f"Missing local Three.js bundle: {THREE_JS_PATH}")

    with open(THREE_JS_PATH, "r", encoding="utf-8") as f:
        three_js_src = f.read()

    spec = _detect_scene_spec(scene, topic)
    html = _build_html(three_js_src, spec, dur_s)

    from playwright.sync_api import sync_playwright

    total_frames = max(24, int(round(dur_s * fps)))
    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(fps), "-i", "-",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
        out_mp4,
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                channel="chrome",
                headless=True,
                args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"],
            )
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.set_content(html, wait_until="load")
            for i in range(total_frames):
                t = i / fps
                page.evaluate(f"window.renderFrame({t:.4f})")
                jpg_bytes = page.screenshot(type="jpeg", quality=90)
                if proc.stdin:
                    proc.stdin.write(jpg_bytes)
            browser.close()
    finally:
        if proc.stdin:
            proc.stdin.close()
            proc.stdin = None
        _, stderr = proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg encode failed: {stderr.decode('utf-8', errors='ignore')[-400:]}")



def render_threejs_video(
    scene_spec: dict,
    out_mp4: str,
    aspect_ratio: str = "16:9",
    fps: int = 24,
    audio_path: str = "",
) -> dict:
    """Uniform engine-router wrapper matching HyperFrames & Revideo adapters."""
    from engines.scene_schema import build_scene_payload

    normalized = build_scene_payload(scene_spec, aspect_ratio=aspect_ratio, fps=fps, audio_path=audio_path)
    out_abs = os.path.abspath(out_mp4)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    scenes = normalized.get("scenes") or [{}]
    first_sc = scenes[0]
    dur_s = float(normalized.get("durationSeconds") or first_sc.get("durationSeconds") or 8.0)
    raw_mp4 = out_abs if (aspect_ratio != "9:16" and not audio_path) else out_abs + "._raw3d.mp4"
    render_threejs_scene_clip(
        {
            "visual_prompt": first_sc.get("prompt") or first_sc.get("title") or "",
            "narration": first_sc.get("caption") or normalized.get("subtitle") or "",
        },
        normalized.get("topic") or "System Design",
        raw_mp4,
        dur_s=dur_s,
        fps=int(fps or 24),
    )
    if raw_mp4 != out_abs:
        vf = "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=#07080c" if aspect_ratio == "9:16" else "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=#07080c"
        cmd = ["ffmpeg", "-y", "-i", raw_mp4]
        if audio_path and os.path.exists(audio_path):
            cmd += ["-i", audio_path, "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", out_abs]
        else:
            cmd += ["-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", out_abs]
        subprocess.run(cmd, check=True, capture_output=True)
        if os.path.exists(raw_mp4):
            os.remove(raw_mp4)
    return {
        "engine": "three_webgl",
        "out_mp4": out_abs,
        "aspect_ratio": aspect_ratio,
        "width": 1080 if aspect_ratio == "9:16" else 1920,
        "height": 1920 if aspect_ratio == "9:16" else 1080,
    }
