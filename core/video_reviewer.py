"""Post-render automated visual & pacing quality reviewer for generated MP4 videos."""
import json
import os
import subprocess
from typing import Any, Optional

from core.config import BASE_DIR, ffprobe_duration


def _extract_review_frames(vid_path: str, out_dir: str, url_prefix: str, dur: float) -> tuple[list[str], list[dict[str, Any]]]:
    os.makedirs(out_dir, exist_ok=True)
    pcts = (0.10, 0.35, 0.65, 0.88)
    paths, items = [], []
    for idx, p in enumerate(pcts, 1):
        t = round(max(0.2, min(max(0.5, dur - 0.3), dur * p)), 2)
        png_name = f"review_frame_{idx}.png"
        png_path = os.path.join(out_dir, png_name)
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", vid_path, "-frames:v", "1", "-vf", "scale=640:-2", png_path],
                check=True, capture_output=True, timeout=20,
            )
            if os.path.exists(png_path):
                paths.append(png_path)
                items.append({"url": f"{url_prefix.rstrip('/')}/{png_name}", "timestamp": t})
        except Exception:
            continue
    return paths, items


def _frame_diversity_score(frame_paths: list[str]) -> float:
    """Measure average visual pixel delta (0..100) across sampled frames to catch frozen/static renders."""
    if len(frame_paths) < 2:
        return 0.0
    try:
        from PIL import Image, ImageChops, ImageStat

        imgs = [Image.open(p).convert("RGB").resize((160, 90)) for p in frame_paths]
        diffs = []
        for a, b in zip(imgs, imgs[1:]):
            diff = ImageChops.difference(a, b)
            mean_vals = ImageStat.Stat(diff).mean
            diffs.append(sum(mean_vals) / (3.0 * 255.0) * 100.0)
        return round(sum(diffs) / max(1, len(diffs)), 2)
    except Exception:
        return 0.0


def review_generated_video(
    mp4_path: str,
    plan: Optional[dict] = None,
    review_dir: Optional[str] = None,
    url_prefix: str = "",
) -> dict[str, Any]:
    """Inspect a generated MP4 (resolution, audio, scene pacing, visual diversity & sampled keyframes)."""
    if not mp4_path or not os.path.exists(mp4_path):
        return {"ok": False, "passed": False, "score": 0, "issues": ["Rendered MP4 not found on disk."], "frames": []}

    dur = round(float(ffprobe_duration(mp4_path) or 0.0), 2)
    w, h, has_audio = 0, 0, False
    try:
        probe = json.loads(
            subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height", "-of", "json", mp4_path],
                text=True, timeout=15,
            )
        )
        vs = next((s for s in probe.get("streams", []) if s.get("codec_type") == "video"), {})
        as_ = next((s for s in probe.get("streams", []) if s.get("codec_type") == "audio"), None)
        w, h, has_audio = int(vs.get("width") or 0), int(vs.get("height") or 0), as_ is not None
    except Exception:
        pass

    out_dir = review_dir or os.path.join(os.path.dirname(mp4_path), "review")
    if not url_prefix:
        rel = os.path.relpath(out_dir, BASE_DIR).replace("\\", "/")
        if rel.startswith("output/projects/"):
            url_prefix = "/projects/" + rel[len("output/projects/"):]
        elif rel.startswith("output/instant_video/"):
            url_prefix = "/simple-videos/" + rel[len("output/instant_video/"):]
        elif rel.startswith("output/automated/"):
            url_prefix = "/automated/" + rel[len("output/automated/"):]
        elif rel.startswith("output/"):
            url_prefix = "/outputs/" + rel[len("output/"):]
        elif rel.startswith("projects/"):
            url_prefix = "/" + rel
        elif rel.startswith("simple_videos/"):
            url_prefix = "/simple-videos/" + rel[len("simple_videos/"):]
        else:
            url_prefix = ""

    f_paths, f_items = _extract_review_frames(mp4_path, out_dir, url_prefix, dur)
    diversity = _frame_diversity_score(f_paths)

    scenes = (plan or {}).get("scenes") or []
    n_scenes = len(scenes)
    avg_scene_s = round(dur / n_scenes, 1) if n_scenes > 0 and dur > 0 else dur

    issues = []
    if w < 720 or h < 720:
        issues.append(f"Low video resolution ({w}x{h}) below 720p standard.")
    if not has_audio:
        issues.append("No audio track found in generated MP4.")
    if n_scenes > 0 and avg_scene_s > 22.0:
        issues.append(
            f"Slow visual pacing: average {avg_scene_s}s per scene across {n_scenes} scene(s). Split long narrations into <=12s beats."
        )
    if len(f_paths) >= 2 and ((dur >= 12.0 and diversity < 1.2) or diversity < 0.15):
        issues.append(f"Near-static visuals detected across timeline (pixel delta {diversity}%).")

    scenes_js_cand = os.path.join(os.path.dirname(mp4_path), "explainroo_proj", "scenes.js")
    if os.path.exists(scenes_js_cand):
        try:
            with open(scenes_js_cand) as sf:
                sjs = sf.read()
            if "{'lab" in sjs or '{"' in sjs:
                issues.append("Broken serialized object text detected inside scenes.js cell labels.")
            if "Key point 1" in sjs and "Key point 2" in sjs:
                issues.append("Generic placeholder bullets ('Key point 1/2') detected in final takeaways.")
        except Exception:
            pass

    score = max(10, 100 - len(issues) * 25)
    return {
        "ok": dur > 0 and w > 0,
        "passed": len(issues) == 0,
        "score": score,
        "duration": dur,
        "width": w,
        "height": h,
        "has_audio": has_audio,
        "scene_count": n_scenes,
        "avg_seconds_per_scene": avg_scene_s,
        "visual_diversity_pct": diversity,
        "issues": issues,
        "frames": f_items,
    }
