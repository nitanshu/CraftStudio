"""Unified Parallel Rendering Engine Router for CraftStudio.

Routes between:
  1. "three_webgl" (default Three.js / WebGL 3D engine — non-destructive default)
  2. "hyperframes" (HTML/CSS + GSAP -> HyperFrames CLI + FFmpeg local MP4)
  3. "revideo"     (TypeScript makeScene2D + @revideo/renderer headless renderVideo())
"""
from typing import Any, Optional

from engines.hyperframes.adapter import render_hyperframes_video
from engines.revideo.adapter import render_revideo_video
from engines.scene_schema import (
    CANONICAL_RENDER_ENGINES,
    build_scene_payload,
    normalize_render_engine,
    plan_to_engine_scene,
)
from engines.three_webgl.adapter import render_threejs_scene_clip, render_threejs_video

__all__ = [
    "CANONICAL_RENDER_ENGINES",
    "build_scene_payload",
    "normalize_render_engine",
    "plan_to_engine_scene",
    "render_hyperframes_video",
    "render_revideo_video",
    "render_threejs_scene_clip",
    "render_threejs_video",
    "render_with_engine",
]


def render_with_engine(
    render_engine: Optional[str],
    scene_spec: dict[str, Any],
    out_mp4: str,
    aspect_ratio: str = "16:9",
    fps: int = 30,
    audio_path: str = "",
) -> dict[str, Any]:
    """Dispatch a normalized scene JSON render to Three.js WebGL, HyperFrames, or Revideo."""
    eng = normalize_render_engine(render_engine)
    if eng == "three_webgl":
        return render_threejs_video(
            scene_spec=scene_spec,
            out_mp4=out_mp4,
            aspect_ratio=aspect_ratio,
            fps=fps,
            audio_path=audio_path,
        )
    if eng == "hyperframes":
        return render_hyperframes_video(
            scene_spec=scene_spec,
            out_mp4=out_mp4,
            aspect_ratio=aspect_ratio,
            fps=fps,
            audio_path=audio_path,
        )
    if eng == "revideo":
        return render_revideo_video(
            scene_spec=scene_spec,
            out_mp4=out_mp4,
            aspect_ratio=aspect_ratio,
            fps=fps,
            audio_path=audio_path,
        )
    raise ValueError(f"Unsupported engine target: {render_engine}")
