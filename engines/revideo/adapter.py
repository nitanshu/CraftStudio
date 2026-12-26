"""Revideo TypeScript makeScene2D + Headless @revideo/renderer Adapter for CraftStudio."""
import json
import os
import subprocess
import tempfile
from typing import Any

from engines.scene_schema import build_scene_payload, validate_scene_payload

ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
RENDER_JS = os.path.join(ENGINE_DIR, "render.mjs")


def render_revideo_video(
    scene_spec: dict[str, Any],
    out_mp4: str,
    aspect_ratio: str = "16:9",
    fps: int = 30,
    audio_path: str = "",
) -> dict[str, Any]:
    """Render a local MP4 via Revideo headless renderVideo() with DISABLE_TELEMETRY=true."""
    if not os.path.exists(RENDER_JS):
        raise RuntimeError(f"Revideo runner not found at {RENDER_JS}")

    normalized = build_scene_payload(scene_spec, aspect_ratio=aspect_ratio, fps=fps, audio_path=audio_path)
    validate_scene_payload(normalized, strict=True)
    out_abs = os.path.abspath(out_mp4)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)

    env = os.environ.copy()
    env["DISABLE_TELEMETRY"] = "true"

    with tempfile.TemporaryDirectory(prefix="rev_build_") as work_dir:
        spec_path = os.path.join(work_dir, "scene.json")
        with open(spec_path, "w") as f:
            json.dump(normalized, f, indent=2)

        proc = subprocess.run(
            ["node", RENDER_JS, "--input", spec_path, "--output", out_abs],
            capture_output=True, text=True, env=env, timeout=300,
        )
        if proc.returncode != 0 or not os.path.exists(out_abs):
            tail = (proc.stderr or proc.stdout or "")[-600:]
            raise RuntimeError(f"Revideo render failed: {tail}")

    return {
        "engine": "revideo",
        "output": out_abs,
        "width": normalized["width"],
        "height": normalized["height"],
        "aspectRatio": normalized["aspectRatio"],
        "durationSec": normalized["durationSec"],
        "fps": normalized["fps"],
    }
