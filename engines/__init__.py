"""Unified Parallel Rendering Engine Router for CraftStudio.

Routes between:
  1. "hyperframes" (default HTML/CSS + GSAP -> HyperFrames CLI + FFmpeg local MP4)
  2. "revideo"     (TypeScript makeScene2D + @revideo/renderer headless renderVideo())
  3. "explainer3d" (Three.js + WebGL + 133 channel styles via doorlessai/explainer-video)
"""
from typing import Any, Optional

from engines.explainer3d.adapter import render_explainer3d_video
from engines.hyperframes.adapter import render_hyperframes_video
from engines.revideo.adapter import render_revideo_video
from engines.scene_schema import (
    CANONICAL_RENDER_ENGINES,
    build_scene_payload,
    normalize_render_engine,
    plan_to_engine_scene,
)

__all__ = [
    "CANONICAL_RENDER_ENGINES",
    "build_scene_payload",
    "normalize_render_engine",
    "plan_to_engine_scene",
    "render_explainer3d_video",
    "render_hyperframes_video",
    "render_revideo_video",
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
    """Dispatch a normalized scene JSON render to HyperFrames, Revideo, or Explainer3D."""
    eng = normalize_render_engine(render_engine)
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
    if eng == "explainer3d":
        return render_explainer3d_video(
            scene_spec=scene_spec,
            out_mp4=out_mp4,
            aspect_ratio=aspect_ratio,
            fps=fps,
            audio_path=audio_path,
        )
    raise ValueError(f"Unsupported engine target: {render_engine}")
