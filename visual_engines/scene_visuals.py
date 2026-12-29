"""Module 4: Scene Visuals Generator (HyperFrames, Revideo, ComfyUI Wan 2.2, Gemini Veo, fal.ai, 2.5D Fallback, Upload)."""
import json
import math
import os
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
from typing import List, Optional

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from PIL import Image, ImageDraw, ImageFont

from core.cancel_registry import TaskCancelledError, raise_if_cancelled, run_cancellable, set_task_progress, task_scope
from core.config import PROJECTS_DIR, ffprobe_duration, synthesize_edge_tts
from core.db import emit_step_log, get_user_keys, log_activity, recover_project_plan, upsert_project_state
from core.schemas import GenerateSingleSceneReq, GenerateVisualsReq
from engines import normalize_render_engine, plan_to_engine_scene, render_with_engine
from engines.comfyui_wan22 import extract_reference_frame, render_wan22_clip
from engines.explainer3d.adapter import generate_explainer3d_scene_clip

router = APIRouter(tags=["module4"])


def _draw_iso_cube(d: ImageDraw.Draw, cx: int, cy: int, rx: int, ry: int, h: int,
                   top_col, left_col, right_col, edge_col, glow_col=None):
    """Draw a 3D isometric server block centered at (cx, cy) with glowing edges."""
    top = [(cx, cy - ry), (cx + rx, cy), (cx, cy + ry), (cx - rx, cy)]
    left = [(cx - rx, cy), (cx, cy + ry), (cx, cy + ry + h), (cx - rx, cy + h)]
    right = [(cx + rx, cy), (cx, cy + ry), (cx, cy + ry + h), (cx + rx, cy + h)]
    if glow_col:
        d.ellipse([cx - rx - 14, cy + h - 8, cx + rx + 14, cy + ry + h + 18], outline=glow_col, width=3)
    d.polygon(left, fill=left_col, outline=edge_col)
    d.polygon(right, fill=right_col, outline=edge_col)
    d.polygon(top, fill=top_col, outline=edge_col)
    for k in range(2):
        dy = int(h * (0.32 + k * 0.34))
        d.line([(cx - rx + 10, cy + dy + 4), (cx - 10, cy + ry + dy - 4)], fill=edge_col, width=2)
        d.line([(cx + 10, cy + ry + dy - 4), (cx + rx - 10, cy + dy + 4)], fill=edge_col, width=2)


def _render_inhouse_scene_clip(scene: dict, topic: str, out_mp4: str, dur_s: float = 10.0):
    """Render a full-screen 1280x720 24fps 2.5D isometric 3D-cube & glowing packet flow animation."""
    W, H, FPS = 1280, 720, 24
    total_frames = max(48, int(round(dur_s * FPS)))
    tmp_dir = out_mp4 + "_frames"
    shutil.rmtree(tmp_dir, ignore_errors=True)
    os.makedirs(tmp_dir, exist_ok=True)
    if os.path.exists(out_mp4):
        os.remove(out_mp4)
    f_hud = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    f_lbl = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 17)
    f_sub = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 14)

    sid = scene.get("id", 1)
    stitle = (scene.get("scene_title") or f"{topic} — Scene {sid}").upper()[:42]
    pts = scene.get("key_points") or []
    sub_hud = "  •  ".join(str(x) for x in pts[:2])[:68]

    low = stitle.lower()
    if any(k in low for k in ("fail", "fault", "resilien", "recover", "quorum")):
        layout = "failover"
    elif any(k in low for k in ("scal", "perf", "load", "traffic", "shard", "partition")):
        layout = "sharding"
    elif any(k in low for k in ("secur", "priv", "auth", "lock", "guard")):
        layout = "shield"
    elif any(k in low for k in ("component", "module", "break", "rout")):
        layout = "pipeline"
    else:
        layout = ["sharding", "pipeline", "mesh", "failover"][(sid - 1) % 4]

    if layout == "sharding":
        nodes = [
            (640, 210, "Cluster Client", "Zero Proxy", "cyan"),
            (280, 445, "Node 1", "Shard A", "cyan"),
            (640, 495, "Node 2", "Shard B", "emerald"),
            (1000, 445, "Node 3", "Shard C", "cyan"),
        ]
        edges = [(0, 1), (0, 2), (0, 3), (1, 2), (2, 3)]
    elif layout == "pipeline":
        nodes = [
            (210, 385, "Client", "Requests", "cyan"),
            (490, 315, "Gateway", "Auth & Route", "emerald"),
            (780, 425, "Service", "Core Logic", "cyan"),
            (1060, 345, "Storage", "State / DB", "amber"),
        ]
        edges = [(0, 1), (1, 2), (2, 3), (1, 3)]
    elif layout == "failover":
        nodes = [
            (240, 370, "Client", "Auto-Reroute", "cyan"),
            (620, 240, "Primary", "Failing Node", "red"),
            (620, 495, "Replica", "Promoted", "emerald"),
            (1010, 370, "Quorum", "2/3 Confirm", "cyan"),
        ]
        edges = [(0, 1), (0, 2), (1, 3), (2, 3), (1, 2)]
    elif layout == "shield":
        nodes = [
            (230, 380, "External", "Untrusted", "amber"),
            (640, 360, "Zero-Trust", "TLS + Policy", "emerald"),
            (1030, 260, "Data Vault", "Encrypted", "cyan"),
            (1030, 475, "Audit Log", "Verified", "cyan"),
        ]
        edges = [(0, 1), (1, 2), (1, 3), (2, 3)]
    else:
        nodes = [
            (640, 200, "Ingress", "Edge", "cyan"),
            (320, 380, "Module A", "Worker", "emerald"),
            (960, 380, "Module B", "Worker", "emerald"),
            (640, 535, "Consensus", "Sync Bus", "cyan"),
        ]
        edges = [(0, 1), (0, 2), (1, 3), (2, 3), (1, 2)]

    PAL = {
        "cyan": ((28, 86, 110), (14, 42, 60), (20, 58, 80), (102, 252, 241), (102, 252, 241)),
        "emerald": ((22, 92, 74), (12, 48, 40), (16, 66, 54), (16, 185, 129), (16, 185, 129)),
        "amber": ((110, 74, 22), (56, 36, 12), (76, 50, 16), (245, 158, 11), (245, 158, 11)),
        "red": ((120, 28, 46), (60, 14, 24), (82, 20, 34), (244, 63, 94), (244, 63, 94)),
    }

    for i in range(total_frames):
        if i % 12 == 0:
            raise_if_cancelled()
        p = i / total_frames
        t = i / FPS
        img = Image.new("RGB", (W, H), (6, 8, 13))
        d = ImageDraw.Draw(img)

        for gx in range(-640, W + 640, 110):
            d.line([(gx, H), (gx + 520, 140)], fill=(13, 21, 34), width=1)
            d.line([(gx, 140), (gx + 520, H)], fill=(13, 21, 34), width=1)

        for e_idx, (a_i, b_i) in enumerate(edges):
            ax, ay = nodes[a_i][0], nodes[a_i][1] + 24
            bx, by = nodes[b_i][0], nodes[b_i][1] + 24
            is_fail_edge = (layout == "failover" and (a_i == 1 or b_i == 1) and p > 0.45)
            lane_col = (140, 35, 55) if is_fail_edge else (28, 78, 96)
            d.line([(ax, ay), (bx, by)], fill=lane_col, width=5)

            if not is_fail_edge:
                for k in range(2):
                    frac = (t * 0.65 + e_idx * 0.21 + k * 0.5) % 1.0
                    px = ax + (bx - ax) * frac
                    py = ay + (by - ay) * frac
                    tx = ax + (bx - ax) * max(0.0, frac - 0.12)
                    ty = ay + (by - ay) * max(0.0, frac - 0.12)
                    pkt_col = (16, 185, 129) if (layout == "failover" and (a_i == 2 or b_i == 2)) else (102, 252, 241)
                    d.line([(tx, ty), (px, py)], fill=pkt_col, width=6)
                    d.ellipse([px - 8, py - 8, px + 8, py + 8], fill=(240, 255, 255))

        for n_idx, (nx, ny, lbl, sublbl, st) in enumerate(nodes):
            bob = int(4 * math.sin(t * 2.2 + n_idx * 1.3))
            cur_st = st
            if layout == "failover" and n_idx == 1 and p > 0.45:
                cur_st = "red"
            elif layout == "failover" and n_idx == 2 and p > 0.55:
                cur_st = "emerald"
            tc, lc, rc, ec, gc = PAL[cur_st]
            _draw_iso_cube(d, nx, ny + bob, 66, 33, 52, tc, lc, rc, ec, gc)

            if layout == "failover" and n_idx == 1 and p > 0.45:
                d.line([(nx - 26, ny + bob - 18), (nx + 26, ny + bob + 34)], fill=(244, 63, 94), width=6)
                d.line([(nx + 26, ny + bob - 18), (nx - 26, ny + bob + 34)], fill=(244, 63, 94), width=6)

            lw = d.textbbox((0, 0), lbl, font=f_lbl)[2]
            sw = d.textbbox((0, 0), sublbl, font=f_sub)[2]
            d.text((nx - lw // 2, ny + bob + 94), lbl, font=f_lbl, fill=(240, 244, 248))
            d.text((nx - sw // 2, ny + bob + 116), sublbl, font=f_sub, fill=ec)

        hw = max(420, d.textbbox((0, 0), stitle, font=f_hud)[2] + 64)
        hx1, hx2 = (W - hw) // 2, (W + hw) // 2
        d.rounded_rectangle([hx1, 24, hx2, 74], radius=12, fill=(10, 18, 28), outline=(102, 252, 241), width=2)
        tw = d.textbbox((0, 0), stitle, font=f_hud)[2]
        d.text(((W - tw) // 2, 36), stitle, font=f_hud, fill=(240, 244, 248))
        if sub_hud:
            sw2 = d.textbbox((0, 0), sub_hud, font=f_sub)[2]
            d.text(((W - sw2) // 2, 84), sub_hud, font=f_sub, fill=(102, 252, 241))

        img.save(os.path.join(tmp_dir, f"f_{i:04d}.png"))

    subprocess.run([
        "ffmpeg", "-y", "-framerate", str(FPS), "-i", os.path.join(tmp_dir, "f_%04d.png"),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", out_mp4
    ], check=True, capture_output=True)
    shutil.rmtree(tmp_dir, ignore_errors=True)


FAL_AI_MODELS: dict[str, dict[str, str]] = {
    "veo3/fast": {
        "t2v": "https://queue.fal.run/fal-ai/veo3/fast",
        "i2v": "https://queue.fal.run/fal-ai/veo3/fast/image-to-video",
        "duration": "6s",
    },
    "kling-video": {
        "t2v": "https://queue.fal.run/fal-ai/kling-video/v2/master/text-to-video",
        "i2v": "https://queue.fal.run/fal-ai/kling-video/v2/master/image-to-video",
        "duration": "5",
    },
    "hailuo": {
        "t2v": "https://queue.fal.run/fal-ai/minimax/hailuo-02/standard/text-to-video",
        "i2v": "https://queue.fal.run/fal-ai/minimax/hailuo-02/standard/image-to-video",
        "duration": "6",
    },
}


def _resolve_fal_model_key(model: Optional[str]) -> str:
    raw = (model or "veo3/fast").strip().lower()
    if "kling" in raw:
        return "kling-video"
    if "hailuo" in raw or "minimax" in raw:
        return "hailuo"
    return "veo3/fast"


def _local_image_to_data_uri(image_path: str) -> str:
    import base64
    import mimetypes

    mime = mimetypes.guess_type(image_path)[0] or "image/png"
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _render_fal_ai_clip(
    prompt: str,
    out_mp4: str,
    fal_key: str,
    aspect_ratio: str = "16:9",
    model: str = "veo3/fast",
    image_url: str = "",
    start_image_path: str = "",
) -> dict:
    """Generate a 16:9 or 9:16 T2V/I2V scene clip via fal.ai REST queue API (Veo 3 / Kling / Hailuo)."""
    ar = "9:16" if (aspect_ratio or "").strip() == "9:16" else "16:9"
    mkey = _resolve_fal_model_key(model)
    cfg = FAL_AI_MODELS[mkey]

    resolved_img_url = (image_url or "").strip()
    if not resolved_img_url and start_image_path and os.path.exists(start_image_path):
        resolved_img_url = _local_image_to_data_uri(start_image_path)

    is_i2v = bool(resolved_img_url)
    endpoint = cfg["i2v"] if is_i2v else cfg["t2v"]
    body: dict = {
        "prompt": prompt,
        "aspect_ratio": ar,
        "duration": cfg["duration"],
    }
    if is_i2v:
        body["image_url"] = resolved_img_url

    payload = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=payload,
        headers={"Authorization": f"Key {fal_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        queued = json.loads(resp.read().decode("utf-8"))

    status_url = queued.get("status_url")
    response_url = queued.get("response_url")
    if not status_url or not response_url:
        raise RuntimeError(f"Unexpected fal.ai response: {queued}")

    for _ in range(90):
        raise_if_cancelled()
        time.sleep(3)
        s_req = urllib.request.Request(status_url, headers={"Authorization": f"Key {fal_key}"})
        with urllib.request.urlopen(s_req, timeout=20) as sr:
            st = json.loads(sr.read().decode("utf-8"))
        if st.get("status") == "COMPLETED":
            break
        if st.get("status") in ("FAILED", "ERROR"):
            raise RuntimeError(f"fal.ai job failed: {st}")
    else:
        raise RuntimeError("fal.ai generation timed out")

    r_req = urllib.request.Request(response_url, headers={"Authorization": f"Key {fal_key}"})
    with urllib.request.urlopen(r_req, timeout=30) as rr:
        res_data = json.loads(rr.read().decode("utf-8"))
    video_url = (res_data.get("video") or {}).get("url")
    if not video_url:
        raise RuntimeError(f"fal.ai missing video URL: {res_data}")
    urllib.request.urlretrieve(video_url, out_mp4)
    return {"model": mkey, "aspect_ratio": ar, "mode": "i2v" if is_i2v else "t2v", "endpoint": endpoint}


def _render_gemini_veo_clip(prompt: str, out_mp4: str, gemini_key: str, vertex_project_id: str = "") -> None:
    """Generate a scene clip via Google GenAI / Vertex AI Veo."""
    from google import genai

    if vertex_project_id:
        client = genai.Client(vertexai=True, project=vertex_project_id, location="us-central1")
        model_name = "veo-3.0-generate-001"
    else:
        client = genai.Client(api_key=gemini_key)
        veo_models = [m.name.replace("models/", "") for m in client.models.list() if "veo" in m.name.lower()]
        if not veo_models:
            raise RuntimeError(
                "No Veo video models are enabled on this AI Studio API key (free AI Studio keys cannot run Veo; "
                "requires a paid Tier-1+ AI Studio billing project or Vertex AI GCP Project ID)."
            )
        model_name = veo_models[0]

    op = client.models.generate_videos(model=model_name, prompt=prompt)
    for _ in range(90):
        if op.done:
            break
        time.sleep(4)
        op = client.operations.get(op)
    if not op.done or not getattr(op, "response", None):
        raise RuntimeError("Gemini Veo generation did not complete in time")
    vids = getattr(op.response, "generated_videos", None) or []
    if not vids:
        raise RuntimeError("Gemini Veo returned no videos")
    vid = vids[0].video
    client.files.download(file=vid)
    vid.save(out_mp4)


_BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _download_video_file(url: str, out_mp4: str, referer: str = "") -> None:
    """Download a remote MP4 stream using browser-like headers so CDNs do not block Python-urllib with 403."""
    headers = {"User-Agent": _BROWSER_UA, "Accept": "*/*"}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp, open(out_mp4, "wb") as out:
        shutil.copyfileobj(resp, out)


def _render_pixabay_clip(query: str, out_mp4: str, api_key: str, scene_idx: int = 0) -> None:
    """Fetch a 1280x720 stock clip from Pixabay Video API."""
    words = [w for w in query.split() if len(w) > 2][:4]
    candidates = [" ".join(words), " ".join(words[:2]), "technology network"]
    hits = []
    for cand in candidates:
        cand = cand.strip()
        if not cand:
            continue
        q = urllib.parse.quote(cand)
        url = f"https://pixabay.com/api/videos/?key={api_key.strip()}&q={q}&per_page=8"
        with urllib.request.urlopen(
            urllib.request.Request(url, headers={"User-Agent": _BROWSER_UA, "Referer": "https://pixabay.com/"}),
            timeout=20,
        ) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        hits = data.get("hits") or []
        if hits:
            break
    if not hits:
        raise RuntimeError(f"Pixabay returned no videos for '{query}'")
    chosen = hits[scene_idx % len(hits)]
    vid_url = (chosen.get("videos", {}).get("medium") or chosen.get("videos", {}).get("small") or {}).get("url")
    if not vid_url:
        raise RuntimeError("Pixabay hit missing video URL")
    _download_video_file(vid_url, out_mp4, referer="https://pixabay.com/")


def _render_stock_bay_clip(query: str, out_mp4: str, api_key: str, scene_idx: int = 0) -> None:
    """Fetch a 1280x720 stock clip from Pexels / Stock Bay Video API."""
    words = [w for w in query.split() if len(w) > 2][:4]
    cand = " ".join(words) or "technology"
    q = urllib.parse.quote(cand)
    url = f"https://api.pexels.com/videos/search?query={q}&per_page=6&orientation=landscape"
    req = urllib.request.Request(url, headers={"Authorization": api_key.strip(), "User-Agent": _BROWSER_UA})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    vids = data.get("videos") or []
    if not vids:
        raise RuntimeError(f"Stock Bay returned no videos for '{q}'")
    chosen = vids[scene_idx % len(vids)]
    files = chosen.get("video_files") or []
    hd = next((f for f in files if f.get("width", 0) >= 1280), files[0] if files else None)
    if not hd or not hd.get("link"):
        raise RuntimeError("Stock Bay hit missing video link")
    _download_video_file(hd["link"], out_mp4, referer="https://www.pexels.com/")


@router.post("/api/module4/generate")
def module4_generate(req: GenerateVisualsReq, x_user_token: Optional[str] = Header(default="default"), x_task_id: Optional[str] = Header(default="")):
    """Generate all scene videos using selected engine (HyperFrames, Revideo, Wan 2.2, Pixabay, Stock Bay, Gemini Veo, fal.ai, or 2.5D Fallback)."""
    with task_scope(x_user_token, x_task_id, "visuals"):
        try:
            return _run_module4_generate(req, x_user_token=x_user_token)
        except TaskCancelledError:
            raise HTTPException(499, "Scene generation stopped by user.")


def _build_wan22_scene_prompt(sc: dict, topic: str, character_bible: Optional[dict] = None, story_mode: str = "") -> str:
    """Build a visual diffusion prompt suitable for Wan 2.2 (embedding locked character or paper-sketch traits)."""
    raw_vp = str(sc.get("visual_prompt") or "").strip()
    narration = str(sc.get("narration") or "").strip()
    title = str(sc.get("scene_title") or "").strip()
    low = raw_vp.lower()
    is_slide_boilerplate = any(
        tok in low for tok in ("obsidian", "frosted-glass", "frosted glass", "2d vector", "archetype", "glass card", "pill flow")
    )
    bible_prefix = ""
    if character_bible and isinstance(character_bible, dict):
        parts = [
            character_bible.get("character_look"),
            character_bible.get("outfit"),
            character_bible.get("art_style"),
            character_bible.get("lighting"),
        ]
        clean_parts = [str(p).strip() for p in parts if p]
        if clean_parts:
            bible_prefix = "Consistent character & style: " + "; ".join(clean_parts) + ". "

    style_prefix = ""
    if (story_mode or "").strip().lower() == "paper_sketch" and "parchment" not in low and "paper" not in low:
        style_prefix = "Hand-drawn ink and pencil sketch illustration on aged cream parchment paper, crisp historical storyboard motion: "

    if raw_vp and not is_slide_boilerplate:
        prefix = f"{bible_prefix}{style_prefix}"
        if prefix and "consistent character" not in low:
            return f"{prefix}{raw_vp}"
        return f"{style_prefix}{raw_vp}"
    core = narration or title or topic
    return (
        f"{bible_prefix}{style_prefix or 'Vibrant animated cinematic scene with smooth camera motion and expressive lighting: '}"
        f"{topic}. {core[:220]}. High detail, fluid motion, rich atmosphere, clean frame without text overlays."
    )


def _compute_scene_durations(plan: dict, adir: str) -> list[float]:
    is_reel_mode = (plan.get("story_mode") or "").strip().lower() == "animated_reel"
    audio_mode = (plan.get("audio_mode") or "narration").strip().lower()
    scene_durs = []
    for idx, sc in enumerate(plan.get("scenes") or []):
        seg_mp3 = os.path.join(adir, f"seg_{idx}.mp3")
        if audio_mode == "narration" and os.path.exists(seg_mp3):
            scene_durs.append(max(2.0, round(ffprobe_duration(seg_mp3) + 0.8, 2)))
        elif is_reel_mode or sc.get("duration_sec"):
            d_val = float(sc.get("duration_sec") or 5.0)
            scene_durs.append(max(2.0, min(12.0, round(d_val, 2))))
        else:
            words = len(str(sc.get("narration") or "").split())
            scene_durs.append(max(6.0, round(words / 2.3 + 1.0, 1)))
    return scene_durs


def _validate_engine_keys(mode: str, keys: dict) -> None:
    if mode == "fal_ai" and not keys.get("fal_api_key"):
        raise HTTPException(400, "fal.ai API Key not set for this token. Add it in Settings & APIs first.")
    if mode == "gemini_veo" and not (keys.get("google_ai_studio_key") or keys.get("vertex_project_id")):
        raise HTTPException(400, "Google AI Studio Key or Vertex Project ID not set. Add it in Settings & APIs first.")
    if mode == "pixabay" and not keys.get("pixabay_api_key"):
        raise HTTPException(400, "Pixabay API Key not set for this token. Add it in Settings & APIs first.")
    if mode == "stock_bay" and not keys.get("stock_api_key"):
        raise HTTPException(400, "Stock Bay (Pexels) API Key not set for this token. Add it in Settings & APIs first.")


def _render_single_scene_clip(
    plan: dict,
    idx: int,
    mode: str,
    ar: str,
    keys: dict,
    slug: str,
    cdir: str,
    scene_durs: list[float],
    fal_model: str = "veo3/fast",
    image_url: str = "",
    start_image_path: str = "",
) -> str:
    """Render one scene clip (0-based idx) using the selected engine and return engine_used."""
    sc = plan["scenes"][idx]
    dur = scene_durs[idx]
    out_mp4 = os.path.join(cdir, sc["clip"])
    if os.path.exists(out_mp4):
        os.remove(out_mp4)

    engine_used = mode
    topic = plan.get("topic", slug)
    char_bible = plan.get("character_bible") if isinstance(plan.get("character_bible"), dict) else None
    ref_img = (
        (start_image_path or "").strip()
        or str(sc.get("start_image_path") or "").strip()
        or str(plan.get("reference_image_path") or "").strip()
    )
    resolved_img_url = (image_url or "").strip() or str(sc.get("image_url") or "").strip() or str(plan.get("reference_image_url") or "").strip()

    if mode == "fal_ai":
        use_fal_model = fal_model or str(plan.get("fal_model") or "veo3/fast")
        _render_fal_ai_clip(
            _build_wan22_scene_prompt(sc, topic, char_bible, story_mode=str(plan.get("story_mode") or "")),
            out_mp4,
            keys["fal_api_key"],
            aspect_ratio=ar,
            model=use_fal_model,
            image_url=resolved_img_url,
            start_image_path=ref_img,
        )
    elif mode == "gemini_veo":
        _render_gemini_veo_clip(
            sc.get("visual_prompt") or topic,
            out_mp4,
            keys.get("google_ai_studio_key", ""),
            keys.get("vertex_project_id", ""),
        )
    elif mode == "pixabay":
        _render_pixabay_clip(sc.get("scene_title") or topic, out_mp4, keys["pixabay_api_key"], scene_idx=idx)
    elif mode == "stock_bay":
        _render_stock_bay_clip(sc.get("scene_title") or topic, out_mp4, keys["stock_api_key"], scene_idx=idx)
    elif mode == "comfyui_wan22":
        render_wan22_clip(
            prompt=_build_wan22_scene_prompt(sc, topic, char_bible, story_mode=str(plan.get("story_mode") or "")),
            out_mp4=out_mp4,
            aspect_ratio=ar,
            dur_s=dur,
            start_image_path=ref_img or None,
        )
        # Lock Scene 1 character keyframe for I2V across Shots 2..N in multi-shot projects
        pdir = os.path.dirname(cdir)
        auto_ref = os.path.join(pdir, "character_ref.png")
        if idx == 0 and not ref_img and os.path.exists(out_mp4):
            try:
                extract_reference_frame(out_mp4, auto_ref, offset_sec=0.35)
                plan["reference_image_path"] = auto_ref
            except Exception:
                pass
    elif mode in ("hyperframes", "revideo"):
        scene_payload = plan_to_engine_scene(plan, aspect_ratio=ar, scene_index=idx, durations=scene_durs, fps=30)
        render_with_engine(mode, scene_payload, out_mp4, aspect_ratio=ar, fps=30)
    elif mode == "explainer3d":
        generate_explainer3d_scene_clip(
            sc,
            topic,
            out_mp4,
            dur_s=dur,
            aspect_ratio=ar,
            style_id=plan.get("explainer3d_style") or None,
        )
    else:
        engine_used = "inhouse_animated"
        _render_inhouse_scene_clip(sc, topic, out_mp4, dur_s=dur)
    return engine_used


def _build_synced_scene_preview(clip_mp4: str, audio_mp3: str, out_preview_mp4: str) -> dict:
    """Mux a single scene clip with its voiceover so users can check visual-audio sync immediately."""
    cdur = ffprobe_duration(clip_mp4)
    adur = ffprobe_duration(audio_mp3)
    if os.path.exists(out_preview_mp4):
        os.remove(out_preview_mp4)

    if adur > cdur + 0.05:
        pad_s = round(adur - cdur + 0.15, 2)
        cmd = [
            "ffmpeg", "-y",
            "-i", clip_mp4,
            "-i", audio_mp3,
            "-vf", f"tpad=stop_mode=clone:stop_duration={pad_s}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k",
            "-map", "0:v:0", "-map", "1:a:0",
            "-t", f"{adur:.2f}",
            "-movflags", "+faststart",
            out_preview_mp4,
        ]
    else:
        cmd = [
            "ffmpeg", "-y",
            "-i", clip_mp4,
            "-i", audio_mp3,
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "128k",
            "-map", "0:v:0", "-map", "1:a:0",
            "-movflags", "+faststart",
            out_preview_mp4,
        ]

    subprocess.run(cmd, check=True, capture_output=True)
    return {
        "audio_duration": round(adur, 2),
        "clip_duration": round(cdur, 2),
        "sync_delta_sec": round(cdur - adur, 2),
        "fits_window": adur <= (cdur + 0.15),
    }


def _run_module4_generate(req: GenerateVisualsReq, x_user_token: Optional[str] = None):
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    plan_path = os.path.join(pdir, "plan.json")
    plan = recover_project_plan(req.slug, x_user_token, PROJECTS_DIR)
    if not plan:
        raise HTTPException(404, "Run Script & Prompts (Module 3) first — no script found for this project.")

    keys = get_user_keys(x_user_token)
    mode = normalize_render_engine(req.renderEngine or req.mode)
    ar = "9:16" if (req.aspectRatio or "").strip() == "9:16" else "16:9"
    plan["renderEngine"] = mode
    plan["aspectRatio"] = ar
    if getattr(req, "style_id", None):
        plan["explainer3d_style"] = str(req.style_id).strip()
    with open(plan_path, "w") as f:
        json.dump(plan, f, indent=2)

    _validate_engine_keys(mode, keys)

    cdir = os.path.join(pdir, "clips")
    adir = os.path.join(pdir, "audio")
    os.makedirs(cdir, exist_ok=True)
    os.makedirs(adir, exist_ok=True)

    # Fast unified storyboard path for audio-first ByteByteGo HyperFrames automation
    if (req.mode or "").strip().lower() == "hyperframes_unified":
        from engines.scene_schema import select_archetype

        prev_arch = ""
        n_total = len(plan["scenes"])
        storyboard = []
        for idx, sc in enumerate(plan["scenes"]):
            arch = select_archetype(sc, idx, n_total, prev_arch)
            prev_arch = arch
            sc["archetype"] = arch
            sc["clips_engine"] = "hyperframes_unified"
            words = len(str(sc.get("narration") or "").split())
            est_dur = max(4.0, round(words / 2.3 + 1.0, 1))
            storyboard.append({
                "filename": sc["clip"],
                "url": "",
                "duration": est_dur,
                "engine": "hyperframes_unified",
                "archetype": arch,
                "aspectRatio": ar,
            })
        plan["renderEngine"] = "hyperframes"
        plan["clips_engine"] = "hyperframes_unified"
        plan["clips_aspect"] = ar
        with open(plan_path, "w") as f:
            json.dump(plan, f, indent=2)
        emit_step_log(f"Prepared {len(storyboard)} ByteByteGo HyperFrames storyboard beats ({ar}) for unified audio-first render.")
        res = {
            "slug": req.slug,
            "mode": "hyperframes_unified",
            "renderEngine": "hyperframes",
            "clips_engine": "hyperframes_unified",
            "aspectRatio": ar,
            "clips": storyboard,
        }
        log_activity(x_user_token, "module4_visuals", "prepare_hyperframes_unified", topic_or_context=plan.get("topic", req.slug), slug=req.slug, payload=res)
        upsert_project_state(
            x_user_token,
            slug=req.slug,
            title=plan.get("topic", req.slug),
            status="working_on",
            last_module="module4_visuals",
            last_action="storyboard_hyperframes_unified",
        )
        return res

    if mode == "explainroo":
        storyboard = []
        for idx, sc in enumerate(plan["scenes"]):
            words = len(str(sc.get("narration") or "").split())
            est_dur = max(4.0, round(words / 2.3 + 1.0, 1))
            sc["clips_engine"] = "explainroo"
            storyboard.append({
                "filename": sc["clip"],
                "url": "",
                "duration": est_dur,
                "engine": "explainroo",
                "aspectRatio": ar,
            })
        plan["renderEngine"] = "explainroo"
        plan["clips_engine"] = "explainroo"
        plan["clips_aspect"] = ar
        with open(plan_path, "w") as f:
            json.dump(plan, f, indent=2)
        emit_step_log(f"Prepared {len(storyboard)} Explainroo storyboard scenes ({ar}) — click Step 2 to render with Kokoro + Rough.js.")
        res = {
            "slug": req.slug,
            "mode": "explainroo",
            "renderEngine": "explainroo",
            "clips_engine": "explainroo",
            "aspectRatio": ar,
            "clips": storyboard,
        }
        log_activity(x_user_token, "module4_visuals", "prepare_explainroo", topic_or_context=plan.get("topic", req.slug), slug=req.slug, payload=res)
        upsert_project_state(
            x_user_token,
            slug=req.slug,
            title=plan.get("topic", req.slug),
            status="working_on",
            last_module="module4_visuals",
            last_action="storyboard_explainroo",
        )
        return res

    scene_durs = _compute_scene_durations(plan, adir)

    generated = []
    total_scenes = len(plan["scenes"])
    for idx, sc in enumerate(plan["scenes"]):
        raise_if_cancelled()
        set_task_progress(
            pct=max(5, int((idx / max(1, total_scenes)) * 92)),
            done=idx,
            total=total_scenes,
            unit="clips",
            stage=f"Generating clip {idx + 1}/{total_scenes} ({mode})",
        )
        dur = scene_durs[idx]
        out_mp4 = os.path.join(cdir, sc["clip"])
        existing_ok = (
            req.skip_existing
            and os.path.exists(out_mp4)
            and sc.get("clips_engine") == mode
            and (not sc.get("clips_aspect") or sc.get("clips_aspect") == ar)
        )
        if existing_ok:
            engine_used = sc.get("clips_engine") or mode
            emit_step_log(f"Skipping clip {idx + 1}/{total_scenes} ({sc['clip']}) — already generated via {engine_used}.")
        else:
            emit_step_log(f"Rendering clip {idx + 1}/{total_scenes} ({sc['clip']} • {dur}s) via {mode}...")
            try:
                engine_used = _render_single_scene_clip(
                    plan, idx, mode, ar, keys, req.slug, cdir, scene_durs,
                    fal_model=getattr(req, "fal_model", "veo3/fast"),
                    image_url=getattr(req, "image_url", None) or "",
                    start_image_path=getattr(req, "start_image_path", None) or "",
                )
            except Exception as exc:
                raise HTTPException(status_code=502, detail=str(exc))
            sc["clips_engine"] = engine_used
            sc["clips_aspect"] = ar

        sync_info = {}
        synced_preview_url = ""
        audio_url = ""
        seg_mp3 = os.path.join(adir, f"seg_{idx}.mp3")
        if os.path.exists(seg_mp3):
            audio_url = f"/projects/{req.slug}/audio/seg_{idx}.mp3"
            sync_name = f"_preview_synced_{idx + 1}.mp4"
            sync_path = os.path.join(cdir, sync_name)
            try:
                if not existing_ok or not os.path.exists(sync_path):
                    sync_info = _build_synced_scene_preview(out_mp4, seg_mp3, sync_path)
                else:
                    adur = ffprobe_duration(seg_mp3)
                    cdur = ffprobe_duration(out_mp4)
                    sync_info = {
                        "audio_duration": round(adur, 2),
                        "clip_duration": round(cdur, 2),
                        "sync_delta_sec": round(cdur - adur, 2),
                        "fits_window": adur <= (cdur + 0.15),
                    }
                synced_preview_url = f"/projects/{req.slug}/clips/{sync_name}"
            except Exception:
                pass

        generated.append({
            "filename": sc["clip"],
            "url": f"/projects/{req.slug}/clips/{sc['clip']}",
            "duration": round(ffprobe_duration(out_mp4), 2),
            "engine": engine_used,
            "aspectRatio": ar,
            "audio_url": audio_url,
            "synced_preview_url": synced_preview_url,
            "audio_duration": sync_info.get("audio_duration"),
            "sync_delta_sec": sync_info.get("sync_delta_sec"),
            "fits_window": sync_info.get("fits_window"),
            "reused": bool(existing_ok),
        })

    plan["renderEngine"] = mode
    plan["clips_engine"] = mode
    plan["clips_aspect"] = ar
    with open(plan_path, "w") as f:
        json.dump(plan, f, indent=2)

    res = {"slug": req.slug, "mode": mode, "renderEngine": mode, "clips_engine": mode, "aspectRatio": ar, "clips": generated}
    log_activity(x_user_token, "module4_visuals", f"generate_{mode}", topic_or_context=plan.get("topic", req.slug), slug=req.slug, payload=res)
    upsert_project_state(
        x_user_token,
        slug=req.slug,
        title=plan.get("topic", req.slug),
        status="working_on",
        last_module="module4_visuals",
        last_action=f"visuals_{mode}",
    )
    return res


@router.post("/api/module4/generate_scene")
def module4_generate_scene(req: GenerateSingleSceneReq, x_user_token: Optional[str] = Header(default="default"), x_task_id: Optional[str] = Header(default="")):
    """Generate one individual scene clip and mux a voiceover-synced preview immediately."""
    with task_scope(x_user_token, x_task_id, f"visual_scene_{req.scene_index}"):
        try:
            return _run_module4_generate_scene(req, x_user_token=x_user_token)
        except TaskCancelledError:
            raise HTTPException(499, "Single scene generation stopped by user.")


def _run_module4_generate_scene(req: GenerateSingleSceneReq, x_user_token: Optional[str] = None):
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    plan_path = os.path.join(pdir, "plan.json")
    plan = recover_project_plan(req.slug, x_user_token, PROJECTS_DIR)
    if not plan:
        raise HTTPException(404, "Run Script & Prompts (Module 3) first — no script found for this project.")

    scenes = plan.get("scenes") or []
    idx = int(req.scene_index)
    if idx < 0 or idx >= len(scenes):
        raise HTTPException(400, f"Invalid scene_index {idx}; project has {len(scenes)} scene(s).")

    keys = get_user_keys(x_user_token)
    mode = normalize_render_engine(req.renderEngine or req.mode)
    ar = "9:16" if (req.aspectRatio or "").strip() == "9:16" else "16:9"
    if getattr(req, "style_id", None):
        plan["explainer3d_style"] = str(req.style_id).strip()
        with open(plan_path, "w") as f:
            json.dump(plan, f, indent=2)
    _validate_engine_keys(mode, keys)

    sc = scenes[idx]
    if req.prompt_override and req.prompt_override.strip():
        sc["visual_prompt"] = req.prompt_override.strip()

    cdir = os.path.join(pdir, "clips")
    adir = os.path.join(pdir, "audio")
    os.makedirs(cdir, exist_ok=True)
    os.makedirs(adir, exist_ok=True)

    # Optionally synthesize voiceover for ONLY this scene if missing so clip length matches speech
    seg_mp3 = os.path.join(adir, f"seg_{idx}.mp3")
    voice_segment = None
    voice_used = (req.voice or plan.get("voice") or "en-US-AndrewNeural").strip()
    if not os.path.exists(seg_mp3) and req.ensure_voiceover and (sc.get("narration") or "").strip():
        try:
            from voiceover.tts_sync import apply_pronunciation_lexicon

            spoken = apply_pronunciation_lexicon(sc["narration"])
            emit_step_log(f"Synthesizing voiceover for Scene {idx + 1} via {voice_used}...")
            synthesize_edge_tts(
                spoken,
                seg_mp3,
                voice=voice_used,
                rate="+0%",
                retries=2,
                reuse_valid=True,
                runner=run_cancellable,
            )
        except Exception as exc:
            emit_step_log(f"Note: Single-scene TTS skipped for Scene {idx + 1} ({exc})")

    raise_if_cancelled()
    scene_durs = _compute_scene_durations(plan, adir)
    out_mp4 = os.path.join(cdir, sc["clip"])
    set_task_progress(pct=25, done=1, total=3, unit="steps", stage=f"Rendering Scene {idx + 1} via {mode}", remaining_label="2 steps left")
    emit_step_log(f"Rendering Scene {idx + 1}/{len(scenes)} ({sc['clip']} • {scene_durs[idx]}s) via {mode}...")
    try:
        engine_used = _render_single_scene_clip(
            plan, idx, mode, ar, keys, req.slug, cdir, scene_durs,
            fal_model=getattr(req, "fal_model", "veo3/fast"),
            image_url=getattr(req, "image_url", None) or "",
            start_image_path=getattr(req, "start_image_path", None) or "",
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    cdur = round(ffprobe_duration(out_mp4), 2)
    sc["clips_engine"] = engine_used
    sc["clips_aspect"] = ar

    sync_info = {}
    synced_preview_url = ""
    audio_url = ""
    if os.path.exists(seg_mp3):
        audio_url = f"/projects/{req.slug}/audio/seg_{idx}.mp3"
        sync_name = f"_preview_synced_{idx + 1}.mp4"
        sync_path = os.path.join(cdir, sync_name)
        try:
            sync_info = _build_synced_scene_preview(out_mp4, seg_mp3, sync_path)
            synced_preview_url = f"/projects/{req.slug}/clips/{sync_name}"
        except Exception as exc:
            emit_step_log(f"Note: Synced preview mux skipped for Scene {idx + 1} ({exc})")
            adur = ffprobe_duration(seg_mp3)
            sync_info = {
                "audio_duration": round(adur, 2),
                "clip_duration": cdur,
                "sync_delta_sec": round(cdur - adur, 2),
                "fits_window": adur <= (cdur + 0.15),
            }

        voice_segment = {
            "id": sc.get("id", idx + 1),
            "clip": sc["clip"],
            "audio_url": audio_url,
            "audio_duration": sync_info.get("audio_duration", round(ffprobe_duration(seg_mp3), 2)),
            "clip_duration": cdur,
            "fits_window": bool(sync_info.get("fits_window", True)),
        }
        v_list = list(plan.get("voiceover_segments") or [])
        replaced = False
        for vi, existing_v in enumerate(v_list):
            if existing_v.get("clip") == sc["clip"]:
                v_list[vi] = voice_segment
                replaced = True
                break
        if not replaced:
            v_list.append(voice_segment)
        plan["voiceover_segments"] = v_list

    generated_count = sum(1 for s in scenes if os.path.exists(os.path.join(cdir, s["clip"])))
    all_scenes_generated = len(scenes) > 0 and generated_count >= len(scenes)

    plan["renderEngine"] = mode
    plan["aspectRatio"] = ar
    if all_scenes_generated or not plan.get("clips_engine"):
        plan["clips_engine"] = engine_used
        plan["clips_aspect"] = ar
    with open(plan_path, "w") as f:
        json.dump(plan, f, indent=2)

    clip_info = {
        "filename": sc["clip"],
        "url": f"/projects/{req.slug}/clips/{sc['clip']}",
        "duration": cdur,
        "engine": engine_used,
        "aspectRatio": ar,
        "audio_url": audio_url,
        "synced_preview_url": synced_preview_url,
        "audio_duration": sync_info.get("audio_duration"),
        "sync_delta_sec": sync_info.get("sync_delta_sec"),
        "fits_window": sync_info.get("fits_window"),
    }
    res = {
        "slug": req.slug,
        "scene_index": idx,
        "mode": mode,
        "renderEngine": mode,
        "aspectRatio": ar,
        "clip": clip_info,
        "voice_segment": voice_segment,
        "generated_count": generated_count,
        "total_scenes": len(scenes),
        "all_scenes_generated": all_scenes_generated,
    }
    log_activity(x_user_token, "module4_visuals", f"generate_scene_{mode}", topic_or_context=f"{plan.get('topic', req.slug)} • Scene {idx + 1}", slug=req.slug, payload=res)
    upsert_project_state(
        x_user_token,
        slug=req.slug,
        title=plan.get("topic", req.slug),
        status="working_on",
        last_module="module4_visuals",
        last_action=f"scene_{idx + 1}_{mode}",
    )
    return res


@router.post("/api/module4/upload")
async def module4_upload(slug: str = Form(...), files: List[UploadFile] = File(...), x_user_token: Optional[str] = Header(default="default")):
    cdir = os.path.join(PROJECTS_DIR, slug, "clips")
    os.makedirs(cdir, exist_ok=True)
    saved = []
    for f in files:
        dest = os.path.join(cdir, f.filename)
        with open(dest, "wb") as out:
            shutil.copyfileobj(f.file, out)
        dur = 0.0
        try:
            dur = ffprobe_duration(dest)
        except Exception:
            pass
        saved.append({"filename": f.filename, "duration": round(dur, 2)})
    res = {"slug": slug, "clips": saved}
    plan_p = os.path.join(PROJECTS_DIR, slug, "plan.json")
    if os.path.exists(plan_p):
        try:
            with open(plan_p) as pf:
                pl = json.load(pf)
            pl["clips_engine"] = "uploaded"
            with open(plan_p, "w") as pf:
                json.dump(pl, pf, indent=2)
        except Exception:
            pass
    log_activity(x_user_token, "module4_visuals", "upload_clips", topic_or_context=slug, slug=slug, payload=res)
    upsert_project_state(
        x_user_token,
        slug=slug,
        status="working_on",
        last_module="module4_visuals",
        last_action="clips_uploaded",
    )
    return res


@router.post("/api/module4/upload_reference_image")
async def module4_upload_reference_image(
    slug: str = Form(...),
    file: UploadFile = File(...),
    x_user_token: Optional[str] = Header(default="default"),
):
    """Upload a character keyframe still for Wan 2.2 / fal.ai Image-to-Video character consistency."""
    pdir = os.path.join(PROJECTS_DIR, slug)
    os.makedirs(pdir, exist_ok=True)
    ext = os.path.splitext(file.filename or "character_ref.png")[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        ext = ".png"
    dest = os.path.join(pdir, f"character_ref{ext}")
    with open(dest, "wb") as out:
        shutil.copyfileobj(file.file, out)
    plan_p = os.path.join(pdir, "plan.json")
    if os.path.exists(plan_p):
        try:
            with open(plan_p) as pf:
                pl = json.load(pf)
            pl["reference_image_path"] = dest
            pl["reference_image_url"] = f"/projects/{slug}/character_ref{ext}"
            with open(plan_p, "w") as pf:
                json.dump(pl, pf, indent=2)
        except Exception:
            pass
    return {
        "ok": True,
        "slug": slug,
        "reference_image_path": dest,
        "reference_image_url": f"/projects/{slug}/character_ref{ext}",
    }
