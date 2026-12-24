"""HyperFrames HTML/CSS-to-MP4 Local Render Adapter for CraftStudio."""
import json
import os
import shutil
import subprocess
import tempfile
from typing import Any, Optional

from engines.scene_schema import build_scene_payload

ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
BUILDER_JS = os.path.join(ENGINE_DIR, "builder.mjs")
HF_BIN = os.path.join(ENGINE_DIR, "node_modules", ".bin", "hyperframes")


def render_hyperframes_video(
    scene_spec: dict[str, Any],
    out_mp4: str,
    aspect_ratio: str = "16:9",
    fps: int = 30,
    audio_path: str = "",
    low_memory: bool = True,
) -> dict[str, Any]:
    """Build a HyperFrames project from generic scene JSON and render MP4 locally."""
    if not os.path.exists(HF_BIN):
        raise RuntimeError(f"HyperFrames CLI binary not found at {HF_BIN}. Run npm install in engines/hyperframes.")

    normalized = build_scene_payload(scene_spec, aspect_ratio=aspect_ratio, fps=fps, audio_path=audio_path)
    out_abs = os.path.abspath(out_mp4)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)

    env = os.environ.copy()
    env["HYPERFRAMES_NO_TELEMETRY"] = "1"
    env.setdefault("NO_COLOR", "1")

    with tempfile.TemporaryDirectory(prefix="hf_build_") as work_dir:
        spec_path = os.path.join(work_dir, "scene.json")
        proj_dir = os.path.join(work_dir, "proj")
        raw_out = os.path.join(work_dir, "raw.mp4")

        # If audio_path is mp3/m4a, normalize to wav so HyperFrames audio mixer works cleanly
        if normalized.get("audioPath") and os.path.exists(normalized["audioPath"]):
            wav_tmp = os.path.join(work_dir, "input_audio.wav")
            subprocess.run(
                ["ffmpeg", "-y", "-i", normalized["audioPath"], "-ar", "44100", "-ac", "2", wav_tmp],
                check=True, capture_output=True, text=True,
            )
            normalized["audioPath"] = wav_tmp

        with open(spec_path, "w") as f:
            json.dump(normalized, f, indent=2)

        subprocess.run(
            ["node", BUILDER_JS, "--input", spec_path, "--project-dir", proj_dir],
            check=True, capture_output=True, text=True, env=env,
        )

        render_cmd = [
            HF_BIN, "render",
            "--fps", str(normalized["fps"]),
            "--output", raw_out,
        ]
        if low_memory:
            render_cmd.append("--low-memory-mode")
        render_cmd.append(proj_dir)

        proc = subprocess.run(render_cmd, capture_output=True, text=True, env=env, timeout=300)
        if proc.returncode != 0 or not os.path.exists(raw_out):
            tail = (proc.stderr or proc.stdout or "")[-500:]
            raise RuntimeError(f"HyperFrames render failed: {tail}")

        shutil.copy2(raw_out, out_abs)

    return {
        "engine": "hyperframes",
        "output": out_abs,
        "width": normalized["width"],
        "height": normalized["height"],
        "aspectRatio": normalized["aspectRatio"],
        "durationSec": normalized["durationSec"],
        "fps": normalized["fps"],
    }
