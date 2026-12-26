"""ComfyUI Wan 2.2 (Wan2.2-TI2V-5B-Q8_0.gguf) local video clip generator for CraftStudio."""
import json
import os
import random
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Optional

COMFYUI_DIR = os.environ.get("CRAFTSTUDIO_COMFYUI_DIR", "/mnt/models/comfyui")
COMFYUI_URL = os.environ.get("CRAFTSTUDIO_COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
COMFYUI_START_SCRIPT = os.path.join(COMFYUI_DIR, "start_comfyui.sh")

DEFAULT_UNET = "Wan2.2-TI2V-5B-Q8_0.gguf"
DEFAULT_CLIP = "umt5_xxl_fp8_e4m3fn_scaled.safetensors"
DEFAULT_VAE = "wan2.2_vae.safetensors"
DEFAULT_NEGATIVE_PROMPT = (
    "blurry, distorted, low quality, overexposed, messy text, watermark, artifacts, "
    "flickering, jitter, static freeze, deformed hands, ugly"
)


def _http_json(url: str, data: Optional[dict] = None, timeout: int = 15) -> dict:
    body = json.dumps(data).encode("utf-8") if data is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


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
    clip_device: str = "cpu",
) -> dict[str, Any]:
    """Build a ComfyUI API prompt graph for Wan2.2-TI2V-5B-Q8_0.gguf (RTX 3050 8GB friendly)."""
    # Wan 2.2 5B latent uses stride 16 spatially and 4*n+1 temporally
    w = max(256, int(round(width / 32) * 32))
    h = max(256, int(round(height / 32) * 32))
    n_frames = max(9, ((int(length) - 1) // 4) * 4 + 1)
    use_seed = int(seed if seed is not None else random.randint(1, 2**31 - 1))

    return {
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
            "inputs": {
                "vae": ["6", 0],
                "width": w,
                "height": h,
                "length": n_frames,
                "batch_size": 1,
            },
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
) -> dict[str, Any]:
    """Generate an MP4 clip via local ComfyUI Wan2.2-TI2V-5B-Q8_0 and save to out_mp4."""
    ensure_comfyui_running()

    is_vertical = (aspect_ratio or "").strip() == "9:16"
    # Safe 8GB VRAM resolution for Wan 2.2 5B (divisible by 32)
    width, height = (480, 832) if is_vertical else (832, 480)
    # 49 native frames (~2s @ 24fps) keeps RTX 3050 8GB generation ~3-4 min per clip
    raw_frames = max(17, min(49, int(round(max(1.5, min(2.0, dur_s)) * fps)) + 1))
    n_frames = ((raw_frames - 1) // 4) * 4 + 1

    prefix = f"cs_wan22_{int(time.time())}"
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
    target_w, target_h = (720, 1280) if is_vertical else (1280, 720)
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
        "output": out_abs,
        "raw_comfy_output": src_local if os.path.exists(src_local) else src_name,
        "gen_resolution": f"{width}x{height}",
        "output_resolution": f"{target_w}x{target_h}",
        "frames": n_frames,
        "steps": steps,
    }
