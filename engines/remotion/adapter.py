"""Remotion Data Studio React/TypeScript-to-MP4 Local Render Adapter for CraftStudio."""
import json
import os
import shutil
import subprocess
import tempfile
from typing import Any

from core.cancel_registry import TaskCancelledError, run_cancellable
from core.config import LOGO_CIRC
from engines.remotion.extractor import build_remotion_props
from engines.scene_schema import build_scene_payload

ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
REMOTION_BIN = os.path.join(ENGINE_DIR, "node_modules", ".bin", "remotion")


def render_remotion_video(
    scene_spec: dict[str, Any],
    out_mp4: str,
    aspect_ratio: str = "16:9",
    fps: int = 30,
    audio_path: str = "",
) -> dict[str, Any]:
    """Build typed Remotion props from CraftStudio scene JSON and render MP4 locally."""
    if not os.path.exists(REMOTION_BIN):
        raise RuntimeError(f"Remotion CLI binary not found at {REMOTION_BIN}. Run npm install in engines/remotion.")

    normalized = build_scene_payload(scene_spec, aspect_ratio=aspect_ratio, fps=fps, audio_path=audio_path)
    props = build_remotion_props(normalized)

    out_abs = os.path.abspath(out_mp4)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    tmp_dir = tempfile.mkdtemp(prefix="craft_remotion_")

    try:
        shutil.copytree(os.path.join(ENGINE_DIR, "src"), os.path.join(tmp_dir, "src"))
        shutil.copy2(os.path.join(ENGINE_DIR, "package.json"), os.path.join(tmp_dir, "package.json"))
        shutil.copy2(os.path.join(ENGINE_DIR, "tsconfig.json"), os.path.join(tmp_dir, "tsconfig.json"))
        cfg_src = os.path.join(ENGINE_DIR, "remotion.config.ts")
        if os.path.exists(cfg_src):
            shutil.copy2(cfg_src, os.path.join(tmp_dir, "remotion.config.ts"))

        nm_src = os.path.join(ENGINE_DIR, "node_modules")
        if os.path.exists(nm_src):
            os.symlink(nm_src, os.path.join(tmp_dir, "node_modules"))

        pub_dir = os.path.join(tmp_dir, "public")
        os.makedirs(pub_dir, exist_ok=True)

        logo_src = (
            normalized.get("logoPath")
            or (LOGO_CIRC if os.path.exists(LOGO_CIRC) else os.path.join(ENGINE_DIR, "public", "distributed_craft_logo.png"))
        )
        if logo_src and os.path.exists(logo_src):
            shutil.copy2(logo_src, os.path.join(pub_dir, "distributed_craft_logo.png"))
        else:
            props["showWatermark"] = False

        if audio_path and os.path.exists(audio_path):
            ext = os.path.splitext(audio_path)[1].lower() or ".wav"
            audio_name = f"voiceover{ext}"
            shutil.copy2(audio_path, os.path.join(pub_dir, audio_name))
            props["audioFile"] = audio_name
        else:
            props.pop("audioFile", None)

        props_path = os.path.join(tmp_dir, "props.json")
        with open(props_path, "w", encoding="utf-8") as f:
            json.dump(props, f, indent=2, ensure_ascii=False)

        cmd = [
            REMOTION_BIN,
            "render",
            "src/index.ts",
            "CraftStudioExplainer",
            out_abs,
            f"--props={props_path}",
            "--codec=h264",
            "--crf=18",
        ]
        try:
            proc = run_cancellable(cmd, cwd=tmp_dir, timeout=900)
        except TaskCancelledError:
            raise
        if proc.returncode != 0:
            err_msg = (proc.stderr or proc.stdout or "").strip()[-700:]
            raise RuntimeError(f"Remotion render failed ({proc.returncode}): {err_msg}")
        if not os.path.exists(out_abs) or os.path.getsize(out_abs) < 4096:
            raise RuntimeError(f"Remotion produced empty output at {out_abs}")

        return {
            "ok": True,
            "engine": "remotion",
            "out_mp4": out_abs,
            "aspectRatio": normalized["aspectRatio"],
            "durationSec": normalized["durationSec"],
            "scenes": len(props["scenes"]),
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
