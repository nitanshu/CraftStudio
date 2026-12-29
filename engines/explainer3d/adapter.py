"""Explainer3D (doorlessai/explainer-video) Runner & CraftStudio Integration Adapter."""
import json
import os
import subprocess
import sys
from typing import Any, Callable, Optional

from core.cancel_registry import TaskCancelledError, get_current_task, is_cancelled, register_process, unregister_process
from core.cleanup import cleanup_project_intermediates
from core.config import SIMPLE_VIDEOS_DIR
from engines.explainer3d.author import compose_explainer3d_html
from engines.explainer3d.catalog import (
    EXPLAINER3D_ROOT,
    get_explainer3d_style,
    list_explainer3d_stations,
    list_explainer3d_styles,
    pick_style_for_topic,
)

BUILD_FILM_MJS = os.path.join(EXPLAINER3D_ROOT, "core", "build-film.mjs")
READCHECK_MJS = os.path.join(EXPLAINER3D_ROOT, "core", "render", "readcheck.mjs")
RENDER_VIDEO_MJS = os.path.join(EXPLAINER3D_ROOT, "core", "render", "render-video.mjs")


def is_explainer3d_ready() -> bool:
    return (
        os.path.exists(BUILD_FILM_MJS)
        and os.path.exists(os.path.join(EXPLAINER3D_ROOT, "node_modules", "three"))
    )


def _run_node(
    script_path: str,
    args: list[str],
    timeout: int = 600,
    line_cb: Optional[Callable[[str], None]] = None,
) -> subprocess.CompletedProcess:
    cmd = ["node", script_path, *args]
    if is_cancelled():
        raise TaskCancelledError("Explainer3D render cancelled by user.")

    env = dict(os.environ)
    env["EXPLAINER_PYTHON"] = sys.executable

    proc = subprocess.Popen(
        cmd,
        cwd=EXPLAINER3D_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        start_new_session=True,
    )
    tkey = get_current_task()
    register_process(proc, tkey)
    lines: list[str] = []
    try:
        if proc.stdout is not None:
            for raw_line in iter(proc.stdout.readline, ""):
                if is_cancelled(tkey):
                    proc.terminate()
                    raise TaskCancelledError("Explainer3D render cancelled by user.")
                lines.append(raw_line)
                clean = raw_line.strip()
                if clean and line_cb is not None:
                    try:
                        line_cb(clean[:220])
                    except TaskCancelledError:
                        proc.terminate()
                        raise
                    except Exception:
                        pass
        if is_cancelled(tkey):
            proc.terminate()
            raise TaskCancelledError("Explainer3D render cancelled by user.")
        rc = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise
    finally:
        unregister_process(proc, tkey)

    return subprocess.CompletedProcess(args=cmd, returncode=rc, stdout="".join(lines), stderr="")


def run_explainer3d_readcheck(target_html_or_style: str, aspect: str = "16:9") -> dict[str, Any]:
    """Run deterministic dual-aspect geometric/overlap Readcheck QA."""
    res = _run_node(READCHECK_MJS, [target_html_or_style, "--aspect", aspect, "--json"], timeout=120)
    txt = res.stdout.strip()
    start = txt.find("{")
    end = txt.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(txt[start : end + 1])
        except Exception:
            pass
    return {"passed": res.returncode == 0, "raw": txt[-500:]}


def render_explainer3d_video(
    scene_spec: dict[str, Any],
    out_mp4: str,
    aspect_ratio: str = "16:9",
    fps: int = 30,
    audio_path: str = "",
    style_id: Optional[str] = None,
    with_voice: bool = True,
    skip_qa: bool = False,
) -> dict[str, Any]:
    """Render a CraftStudio unified scene JSON spec using Three.js Explainer3D."""
    ar = "9:16" if aspect_ratio == "9:16" else "16:9"
    topic = scene_spec.get("topic") or scene_spec.get("title") or "CraftStudio 3D Explainer"
    angle = scene_spec.get("angle") or scene_spec.get("context") or ""
    chosen_style = style_id or scene_spec.get("style_id") or scene_spec.get("explainer3d_style")
    lang = scene_spec.get("language") or "en"
    scenes = scene_spec.get("scenes") or []

    out_abs = os.path.abspath(out_mp4)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    proj_dir = os.path.join(os.path.dirname(out_abs), "explainer3d_proj")
    os.makedirs(proj_dir, exist_ok=True)
    html_path = os.path.join(proj_dir, "index.html")

    authored = compose_explainer3d_html(
        out_html_path=html_path,
        topic=topic,
        angle=angle,
        scenes=scenes,
        style_id=chosen_style,
        language=lang,
    )

    use_voice = with_voice and not (audio_path and os.path.exists(audio_path))
    raw_mp4 = out_abs if not (audio_path and os.path.exists(audio_path)) else f"{out_abs}.silent.mp4"
    if use_voice:
        args = [
            html_path,
            "--aspect",
            ar,
            "--fps",
            str(int(fps or 30)),
            "--out",
            raw_mp4,
        ]
        if skip_qa:
            args.append("--skip-qa")
        res = _run_node(BUILD_FILM_MJS, args, timeout=600)
    else:
        if not skip_qa:
            qa = run_explainer3d_readcheck(html_path, aspect=ar)
            if not qa.get("passed"):
                raise RuntimeError(f"Explainer3D readcheck QA failed ({ar}): {qa}")
        res = _run_node(
            RENDER_VIDEO_MJS,
            [html_path, "--aspect", ar, "--fps", str(int(fps or 30)), "--out", raw_mp4],
            timeout=600,
        )
    if res.returncode != 0 or not os.path.exists(raw_mp4):
        raise RuntimeError(f"explainer3d build failed: {res.stdout[-500:]}")

    if audio_path and os.path.exists(audio_path):
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", raw_mp4,
                "-i", os.path.abspath(audio_path),
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-c:v", "copy",
                "-c:a", "aac", "-b:a", "192k",
                "-shortest",
                out_abs,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if os.path.exists(raw_mp4):
            os.remove(raw_mp4)

    return {
        "engine": "explainer3d",
        "style_id": authored["style"]["id"],
        "style_title": authored["style"]["title"],
        "mp4_path": out_abs,
        "aspect_ratio": ar,
        "duration": authored["duration"],
    }


def generate_explainer3d_scene_clip(
    scene: dict[str, Any],
    topic: str,
    out_mp4: str,
    dur_s: float = 6.0,
    aspect_ratio: str = "16:9",
    style_id: Optional[str] = None,
) -> dict[str, Any]:
    """Render one individual scene clip for Studio Pro scene-by-scene workflows."""
    sc_copy = dict(scene)
    sc_copy["duration"] = max(3.5, float(dur_s or 6.0))
    return render_explainer3d_video(
        scene_spec={"topic": topic, "scenes": [sc_copy], "style_id": style_id},
        out_mp4=out_mp4,
        aspect_ratio=aspect_ratio,
        fps=30,
        with_voice=False,
        skip_qa=False,
    )


def render_explainer3d_style_demo(
    style_id: str,
    out_mp4: str,
    aspect_ratio: str = "16:9",
) -> dict[str, Any]:
    """Render one of the 133 official vendor channel style demos directly."""
    st = get_explainer3d_style(style_id)
    if not st:
        raise ValueError(f"Unknown Explainer3D style: {style_id}")
    ar = "9:16" if aspect_ratio == "9:16" else "16:9"
    out_abs = os.path.abspath(out_mp4)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    res = _run_node(
        BUILD_FILM_MJS,
        [st["id"], "--aspect", ar, "--fps", "30", "--out", out_abs, "--skip-qa"],
        timeout=600,
    )
    if res.returncode != 0 or not os.path.exists(out_abs):
        raise RuntimeError(f"explainer3d style demo render failed: {res.stdout[-500:]}")
    return {"engine": "explainer3d", "style_id": st["id"], "mp4_path": out_abs, "aspect_ratio": ar}


def generate_explainer3d_instant_video(
    slug: str,
    topic: str,
    angle: str = "",
    raw_content: str = "",
    style_id: Optional[str] = None,
    aspect_ratio: str = "16:9",
    language: str = "en",
    target_seconds: int = 40,
    progress_cb: Optional[Callable[[int, str, str, int], None]] = None,
    token: Optional[str] = None,
) -> dict[str, Any]:
    """End-to-end $0 Three.js + Canvas Explainer3D pipeline for Instant Video."""

    def _emit(step_idx: int, name: str, msg: str, pct: int):
        if progress_cb:
            progress_cb(step_idx, name, msg, pct)

    ar = "9:16" if aspect_ratio == "9:16" else "16:9"
    pdir = os.path.join(SIMPLE_VIDEOS_DIR, slug)
    os.makedirs(pdir, exist_ok=True)
    work_dir = os.path.join(pdir, "explainer3d_proj")
    os.makedirs(work_dir, exist_ok=True)
    html_path = os.path.join(work_dir, "index.html")

    _emit(0, "Select 3D Style & Author", f"Authoring Three.js scene ({style_id or 'auto style'})...", 18)
    authored = compose_explainer3d_html(
        out_html_path=html_path,
        topic=topic,
        angle=angle,
        raw_content=raw_content,
        style_id=style_id,
        language=language,
        target_seconds=target_seconds,
        token=token,
    )
    style = authored["style"]

    _emit(1, "Readcheck Dual QA", f"Checking 3D bounding-box occlusion & safe margins ({ar})...", 38)
    qa = run_explainer3d_readcheck(html_path, aspect=ar)

    _emit(2, "Render 3D WebGL + Audio", f"Rendering Three.js 1080p frames + neural voiceover + -14 LUFS mix...", 68)
    out_mp4_name = f"{slug}_explainer3d_{ar.replace(':', 'x')}.mp4"
    out_mp4 = os.path.join(pdir, out_mp4_name)
    res = _run_node(
        BUILD_FILM_MJS,
        [html_path, "--aspect", ar, "--fps", "30", "--out", out_mp4],
        timeout=600,
        line_cb=lambda ln: _emit(2, "Render 3D WebGL + Audio", f"  3D: {ln}", 78),
    )
    if res.returncode != 0 or not os.path.exists(out_mp4):
        raise RuntimeError(f"Explainer3D film render failed: {res.stdout[-500:]}")

    _emit(3, "Verify Output", "Generating review contact sheet & cleaning staging artifacts...", 94)
    from core.video_reviewer import review_generated_video

    video_review = review_generated_video(
        out_mp4,
        plan={"scenes": authored["shots"]},
        review_dir=os.path.join(pdir, "review"),
        url_prefix=f"/simple-videos/{slug}/review",
    )
    srt_path = out_mp4.rsplit(".", 1)[0] + ".srt"
    srt_text = open(srt_path, encoding="utf-8").read() if os.path.exists(srt_path) else ""
    srt_url = f"/simple-videos/{slug}/{os.path.basename(srt_path)}" if os.path.exists(srt_path) else ""
    out_url = f"/simple-videos/{slug}/{out_mp4_name}"

    cleanup_project_intermediates(pdir, keep_audio_mp3=False, keep_script_files=True)
    result_payload = {
        "slug": slug,
        "engine": "explainer3d",
        "style_id": style["id"],
        "style_title": style["title"],
        "archetype": authored.get("archetype") or "topographic_map",
        "topic": topic,
        "angle": angle,
        "aspectRatio": ar,
        "language": language,
        "duration": authored["duration"],
        "video_url": out_url,
        "video_16x9": out_url if ar == "16:9" else "",
        "video_9x16": out_url if ar == "9:16" else "",
        "srt_url": srt_url,
        "srt_text": srt_text,
        "readcheck": qa,
        "video_review": video_review,
        "shots": authored["shots"],
        "youtube_description": f"{topic}\n\nRendered in 3D ({style['title']} preset) via CraftStudio.",
    }
    try:
        with open(os.path.join(work_dir, "meta.json"), "w", encoding="utf-8") as mf:
            json.dump(result_payload, mf, ensure_ascii=False, indent=2)
    except Exception:
        pass
    _emit(3, "Verify Output", "Completed 3D WebGL render!", 100)
    return result_payload
