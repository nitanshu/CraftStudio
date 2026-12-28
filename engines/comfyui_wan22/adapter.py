"""ComfyUI Wan 2.2 (Wan2.2-TI2V-5B-Q8_0.gguf) local T2V + I2V clip generator for CraftStudio."""
import json
import mimetypes
import os
import random
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Optional

COMFYUI_DIR = os.environ.get("CRAFTSTUDIO_COMFYUI_DIR", "/mnt/models/comfyui")
COMFYUI_URL = os.environ.get("CRAFTSTUDIO_COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
COMFYUI_START_SCRIPT = os.path.join(COMFYUI_DIR, "start_comfyui.sh")

DEFAULT_UNET = "Wan2.2-TI2V-5B-Q8_0.gguf"
DEFAULT_CLIP = "umt5_xxl_fp8_e4m3fn_scaled.safetensors"
DEFAULT_VAE = "wan2.2_vae.safetensors"
DEFAULT_CLIP_DEVICE = "cpu"  # Keeps RTX 3050 8 GB VRAM free for diffusion denoising
DEFAULT_NEGATIVE_PROMPT = (
    "blurry, distorted, low quality, overexposed, messy text, watermark, artifacts, "
    "flickering, jitter, static freeze, deformed hands, ugly"
)

# Tuned for NVIDIA GeForce RTX 3050 (8 GB VRAM, divisible by 32 for Wan 2.2 5B stride 16)
WAN22_PRESETS: dict[str, dict[str, int]] = {
    "16:9": {"gen_w": 832, "gen_h": 480, "out_w": 1280, "out_h": 720},
    "9:16": {"gen_w": 480, "gen_h": 832, "out_w": 720, "out_h": 1280},
}


def get_wan22_preset(aspect_ratio: str = "16:9") -> dict[str, int]:
    """Return generation & export resolution preset tuned for RTX 3050 8 GB VRAM."""
    ar = "9:16" if (aspect_ratio or "").strip() == "9:16" else "16:9"
    return dict(WAN22_PRESETS[ar])


def _http_json(url: str, data: Optional[dict] = None, timeout: int = 15) -> dict:
    body = json.dumps(data).encode("utf-8") if data is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def upload_comfyui_image(image_path: str, timeout: int = 30) -> str:
    """Upload a local reference image to ComfyUI /upload/image for I2V workflows."""
    if not image_path or not os.path.exists(image_path):
        raise FileNotFoundError(f"Wan 2.2 start_image not found: {image_path}")

    boundary = f"----CraftStudioI2V{uuid.uuid4().hex}"
    fname = os.path.basename(image_path)
    mime = mimetypes.guess_type(fname)[0] or "image/png"
    with open(image_path, "rb") as f:
        img_bytes = f.read()

    parts = [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n".encode("utf-8"),
        (
            f"--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"image\"; filename=\"{fname}\"\r\n"
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("utf-8"),
        img_bytes,
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ]
    body = b"".join(parts)
    req = urllib.request.Request(
        f"{COMFYUI_URL}/upload/image",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        info = json.loads(resp.read().decode("utf-8"))
    up_name = info.get("name") or fname
    up_sub = (info.get("subfolder") or "").strip("/")
    return f"{up_sub}/{up_name}" if up_sub else up_name


def extract_reference_frame(video_path: str, out_png: str, offset_sec: float = 0.25) -> str:
    """Extract a clean reference frame from a rendered clip so subsequent shots stay character-locked."""
    if not video_path or not os.path.exists(video_path):
        raise FileNotFoundError(f"Source clip not found for keyframe extraction: {video_path}")
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-ss", f"{max(0.0, float(offset_sec)):.2f}", "-i", video_path, "-frames:v", "1", "-q:v", "2", out_png],
        check=True,
        capture_output=True,
        timeout=30,
    )
    return out_png


def check_comfyui_wan22_ready() -> dict[str, Any]:
    """Check whether Wan 2.2 GGUF models exist on disk and whether ComfyUI API is reachable."""
    unet_p = os.path.join(COMFYUI_DIR, "models", "diffusion_models", DEFAULT_UNET)
    clip_p = os.path.join(COMFYUI_DIR, "models", "text_encoders", DEFAULT_CLIP)
    vae_p = os.path.join(COMFYUI_DIR, "models", "vae", DEFAULT_VAE)
    gguf_node_p = os.path.join(COMFYUI_DIR, "custom_nodes", "ComfyUI-GGUF", "nodes.py")
    vhs_node_p = os.path.join(COMFYUI_DIR, "custom_nodes", "ComfyUI-VideoHelperSuite", "videohelpersuite", "nodes.py")

    models_ok = all(os.path.exists(p) for p in (unet_p, clip_p, vae_p))
    nodes_ok = all(os.path.exists(p) for p in (gguf_node_p, vhs_node_p))

    server_up = False
    vram_mb = 0
    try:
        stats = _http_json(f"{COMFYUI_URL}/system_stats", timeout=3)
        server_up = True
        devs = stats.get("devices") or []
        if devs:
            vram_mb = int(devs[0].get("vram_total", 0) // (1024 * 1024))
    except Exception:
        server_up = False

    return {
        "models_ok": models_ok,
        "nodes_ok": nodes_ok,
        "server_up": server_up,
        "ready": models_ok and nodes_ok,
        "comfyui_url": COMFYUI_URL,
        "vram_mb": vram_mb,
        "unet": DEFAULT_UNET,
    }


def _free_ollama_vram() -> None:
    """Ask Ollama to unload any VRAM-resident LLM so RTX 3050 8GB has headroom for Wan 2.2."""
    try:
        ps = _http_json("http://127.0.0.1:11434/api/ps", timeout=2)
        for m in ps.get("models") or []:
            name = m.get("name") or m.get("model")
            if name:
                _http_json("http://127.0.0.1:11434/api/generate", data={"model": name, "keep_alive": 0}, timeout=5)
    except Exception:
        pass


def ensure_comfyui_running(wait_seconds: int = 45) -> None:
    """Start local ComfyUI via start_comfyui.sh if port 8188 is not yet listening."""
    _free_ollama_vram()
    status = check_comfyui_wan22_ready()
    if not status["models_ok"]:
        raise RuntimeError(f"Wan 2.2 model files missing under {COMFYUI_DIR}/models")
    if not status["nodes_ok"]:
        raise RuntimeError(f"ComfyUI-GGUF or VideoHelperSuite missing under {COMFYUI_DIR}/custom_nodes")
    if status["server_up"]:
        return

    if not os.path.exists(COMFYUI_START_SCRIPT):
        raise RuntimeError(f"ComfyUI launcher not found at {COMFYUI_START_SCRIPT}")

    log_f = open("/tmp/comfyui_craftstudio.log", "ab")
    subprocess.Popen(
        ["bash", COMFYUI_START_SCRIPT],
        stdout=log_f,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )

    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        try:
            _http_json(f"{COMFYUI_URL}/system_stats", timeout=2)
            return
        except Exception:
            time.sleep(1.5)
    raise RuntimeError("ComfyUI server did not respond on 127.0.0.1:8188 within timeout")


def build_wan22_workflow(
    prompt: str,
    negative_prompt: str = DEFAULT_NEGATIVE_PROMPT,
    width: int = 832,
    height: int = 480,
    length: int = 49,
    fps: int = 24,
    steps: int = 20,
    cfg: float = 5.0,
    shift: float = 8.0,
    seed: Optional[int] = None,
    filename_prefix: str = "craftstudio_wan22",
    clip_device: str = DEFAULT_CLIP_DEVICE,
    start_image_name: Optional[str] = None,
) -> dict[str, Any]:
    """Build a ComfyUI API prompt graph for Wan2.2-TI2V-5B-Q8_0.gguf (T2V or I2V, RTX 3050 8 GB friendly)."""
    # Wan 2.2 5B latent uses stride 16 spatially and 4*n+1 temporally
    w = max(256, int(round(width / 32) * 32))
    h = max(256, int(round(height / 32) * 32))
    n_frames = max(9, ((int(length) - 1) // 4) * 4 + 1)
    use_seed = int(seed if seed is not None else random.randint(1, 2**31 - 1))

    latent_inputs: dict[str, Any] = {
        "vae": ["6", 0],
        "width": w,
        "height": h,
        "length": n_frames,
        "batch_size": 1,
    }
    graph: dict[str, Any] = {
        "1": {
            "class_type": "UnetLoaderGGUF",
            "inputs": {"unet_name": DEFAULT_UNET},
        },
        "2": {
            "class_type": "ModelSamplingSD3",
            "inputs": {"model": ["1", 0], "shift": float(shift)},
        },
        "3": {
            "class_type": "CLIPLoader",
            "inputs": {
                "clip_name": DEFAULT_CLIP,
                "type": "wan",
                "device": clip_device,
            },
        },
        "4": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": prompt, "clip": ["3", 0]},
        },
        "5": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": negative_prompt, "clip": ["3", 0]},
        },
        "6": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": DEFAULT_VAE},
        },
        "7": {
            "class_type": "Wan22ImageToVideoLatent",
            "inputs": latent_inputs,
        },
        "8": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["2", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["7", 0],
                "seed": use_seed,
                "steps": int(steps),
                "cfg": float(cfg),
                "sampler_name": "uni_pc",
                "scheduler": "simple",
                "denoise": 1.0,
            },
        },
        "9": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["8", 0], "vae": ["6", 0]},
        },
        "10": {
            "class_type": "VHS_VideoCombine",
            "inputs": {
                "images": ["9", 0],
                "frame_rate": int(fps),
                "loop_count": 0,
                "filename_prefix": filename_prefix,
                "format": "video/h264-mp4",
                "pix_fmt": "yuv420p",
                "crf": 19,
                "save_metadata": True,
                "pingpong": False,
                "save_output": True,
            },
        },
    }

    if start_image_name and str(start_image_name).strip():
        graph["11"] = {
            "class_type": "LoadImage",
            "inputs": {"image": str(start_image_name).strip()},
        }
        graph["12"] = {
            "class_type": "ImageScale",
            "inputs": {
                "image": ["11", 0],
                "width": w,
                "height": h,
                "upscale_method": "lanczos",
                "crop": "center",
            },
        }
        latent_inputs["start_image"] = ["12", 0]

    return graph


def _find_output_file(history_entry: dict) -> Optional[dict]:
    outputs = history_entry.get("outputs") or {}
    for node_out in outputs.values():
        for key in ("gifs", "videos", "images"):
            items = node_out.get(key) or []
            for item in items:
                fn = item.get("filename") or ""
                if fn.lower().endswith((".mp4", ".webm", ".mov")):
                    return item
    return None


def render_wan22_clip(
    prompt: str,
    out_mp4: str,
    aspect_ratio: str = "16:9",
    dur_s: float = 5.0,
    fps: int = 24,
    steps: int = 16,
    cfg: float = 5.0,
    seed: Optional[int] = None,
    timeout_sec: int = 1200,
    start_image_path: Optional[str] = None,
    clip_device: str = DEFAULT_CLIP_DEVICE,
) -> dict[str, Any]:
    """Generate an MP4 clip via local ComfyUI Wan2.2-TI2V-5B-Q8_0 (T2V or I2V) and save to out_mp4."""
    ensure_comfyui_running()

    preset = get_wan22_preset(aspect_ratio)
    width, height = preset["gen_w"], preset["gen_h"]
    target_w, target_h = preset["out_w"], preset["out_h"]
    # 49 native frames (~2s @ 24fps) keeps RTX 3050 8GB generation ~3-4 min per clip
    raw_frames = max(17, min(49, int(round(max(1.5, min(2.0, dur_s)) * fps)) + 1))
    n_frames = ((raw_frames - 1) // 4) * 4 + 1

    start_image_name: Optional[str] = None
    if start_image_path and os.path.exists(start_image_path):
        start_image_name = upload_comfyui_image(start_image_path)

    prefix = f"cs_wan22_{'i2v' if start_image_name else 't2v'}_{int(time.time())}"
    workflow = build_wan22_workflow(
        prompt=prompt,
        width=width,
        height=height,
        length=n_frames,
        fps=fps,
        steps=steps,
        cfg=cfg,
        seed=seed,
        filename_prefix=prefix,
        clip_device=clip_device,
        start_image_name=start_image_name,
    )

    queued = _http_json(f"{COMFYUI_URL}/prompt", data={"prompt": workflow}, timeout=30)
    prompt_id = queued.get("prompt_id")
    if not prompt_id:
        raise RuntimeError(f"ComfyUI rejected workflow: {queued}")

    deadline = time.time() + timeout_sec
    hist_entry = None
    while time.time() < deadline:
        hist = _http_json(f"{COMFYUI_URL}/history/{prompt_id}", timeout=15)
        if prompt_id in hist:
            hist_entry = hist[prompt_id]
            status = hist_entry.get("status") or {}
            if status.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI execution error: {status}")
            if status.get("completed", False) or hist_entry.get("outputs"):
                break
        time.sleep(2.0)

    if not hist_entry:
        raise RuntimeError(f"ComfyUI Wan 2.2 generation timed out after {timeout_sec}s")

    file_info = _find_output_file(hist_entry)
    if not file_info:
        raise RuntimeError(f"ComfyUI finished without video output: {hist_entry.get('outputs')}")

    src_sub = file_info.get("subfolder") or ""
    src_name = file_info["filename"]
    src_type = file_info.get("type") or "output"
    src_local = os.path.join(COMFYUI_DIR, src_type, src_sub, src_name) if src_sub else os.path.join(COMFYUI_DIR, src_type, src_name)

    out_abs = os.path.abspath(out_mp4)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)

    # Upscale/standardize cleanly to 1280x720 (or 720x1280) 30fps h264 yuv420p for CraftStudio xfade compatibility
    if os.path.exists(src_local):
        source_path = src_local
    else:
        qs = urllib.parse.urlencode({"filename": src_name, "subfolder": src_sub, "type": src_type})
        tmp_dl = out_abs + ".raw.mp4"
        with urllib.request.urlopen(f"{COMFYUI_URL}/view?{qs}", timeout=60) as resp, open(tmp_dl, "wb") as f:
            shutil.copyfileobj(resp, f)
        source_path = tmp_dl

    vf = f"scale={target_w}:{target_h}:flags=lanczos,fps=30,format=yuv420p"
    if dur_s > (n_frames / fps) + 0.25:
        # Smoothly stretch clip duration cleanly across the scene beat
        speed_factor = min(3.0, max(1.0, dur_s / max(1.0, n_frames / fps)))
        vf = f"setpts={speed_factor:.3f}*PTS,{vf}"

    subprocess.run(
        [
            "ffmpeg", "-y", "-i", source_path,
            "-vf", vf,
            "-t", f"{dur_s:.2f}",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-an", out_abs,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    if source_path != src_local and os.path.exists(source_path):
        os.remove(source_path)

    return {
        "engine": "comfyui_wan22",
        "mode": "i2v" if start_image_name else "t2v",
        "start_image": start_image_name or "",
        "clip_device": clip_device,
        "output": out_abs,
        "raw_comfy_output": src_local if os.path.exists(src_local) else src_name,
        "gen_resolution": f"{width}x{height}",
        "output_resolution": f"{target_w}x{target_h}",
        "frames": n_frames,
        "steps": steps,
    }
