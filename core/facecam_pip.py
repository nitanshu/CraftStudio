"""Optional bottom-left / bottom-right Facecam Picture-in-Picture (PiP) compositor for CraftStudio.

Supports Circle and Rounded-Rectangle overlays on top of 16:9 or 9:16 videos,
preserving base audio streams and exact frame timing.
"""
import os
import shutil
import subprocess
import tempfile
from typing import Optional

from PIL import Image, ImageDraw

from core.config import ffprobe_duration


def has_video_stream(path: str) -> bool:
    """Return True if the media file contains a readable video stream (ignoring attached album art)."""
    if not path or not os.path.exists(path) or os.path.getsize(path) < 128:
        return False
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=codec_type,disposition",
                "-of", "default=noprint_wrappers=1",
                path,
            ],
            text=True,
            timeout=15,
        ).strip().lower()
        if "codec_type=video" not in out:
            return False
        if "attached_pic=1" in out:
            return False
        return True
    except Exception:
        return False


def extract_facecam_mp4(src_path: str, out_mp4: str, max_size: int = 512) -> float:
    """Extract and center-crop a webcam/uploaded video track into a silent square H.264 MP4."""
    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    tmp_mp4 = f"{out_mp4}.cam.tmp.mp4"
    size = max(128, int(max_size))
    vf = (
        f"crop='min(iw,ih)':'min(iw,ih)',"
        f"scale={size}:{size}:flags=lanczos,"
        f"fps=30,format=yuv420p,setsar=1"
    )
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", src_path,
                "-an", "-vf", vf,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                tmp_mp4,
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
        )
        os.replace(tmp_mp4, out_mp4)
        return round(float(ffprobe_duration(out_mp4) or 0.0), 3)
    finally:
        if os.path.exists(tmp_mp4):
            try:
                os.remove(tmp_mp4)
            except OSError:
                pass


def slice_facecam_segment(src_mp4: str, out_mp4: str, start_sec: float, end_sec: float) -> float:
    """Slice a silent facecam segment [start_sec, end_sec] aligned to a Podcast-First audio slice."""
    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    dur = max(0.25, float(end_sec) - float(start_sec))
    tmp_mp4 = f"{out_mp4}.seg.tmp.mp4"
    try:
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-ss", f"{max(0.0, start_sec):.3f}",
                "-t", f"{dur:.3f}",
                "-i", src_mp4,
                "-an",
                "-vf", "fps=30,format=yuv420p,setsar=1",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-movflags", "+faststart",
                tmp_mp4,
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=120,
        )
        os.replace(tmp_mp4, out_mp4)
        return round(float(ffprobe_duration(out_mp4) or dur), 3)
    finally:
        if os.path.exists(tmp_mp4):
            try:
                os.remove(tmp_mp4)
            except OSError:
                pass


def build_facecam_assets(size_px: int, shape: str, mask_png: str, ring_png: str) -> None:
    """Create supersampled alpha mask (circle | rounded) and subtle cyan/teal border ring."""
    s = max(64, int(size_px))
    ss = s * 2
    border_w = max(6, int(ss * 0.024))
    pad = max(4, int(ss * 0.015))
    radius = int(ss * 0.14)
    is_circle = str(shape or "circle").strip().lower() != "rounded"

    # Grayscale alpha mask (white = visible facecam, black = transparent)
    mask_hi = Image.new("L", (ss, ss), 0)
    md = ImageDraw.Draw(mask_hi)
    box = [pad, pad, ss - pad - 1, ss - pad - 1]
    if is_circle:
        md.ellipse(box, fill=255)
    else:
        md.rounded_rectangle(box, radius=radius, fill=255)
    mask_hi.resize((s, s), Image.Resampling.LANCZOS).save(mask_png, "PNG")

    # Transparent RGBA ring border
    ring_hi = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring_hi)
    outer_box = [max(0, pad - 2), max(0, pad - 2), min(ss - 1, ss - pad + 1), min(ss - 1, ss - pad + 1)]
    if is_circle:
        rd.ellipse(outer_box, outline=(0, 0, 0, 140), width=border_w + 4)
        rd.ellipse(box, outline=(56, 189, 248, 240), width=border_w)
    else:
        rd.rounded_rectangle(outer_box, radius=radius + 2, outline=(0, 0, 0, 140), width=border_w + 4)
        rd.rounded_rectangle(box, radius=radius, outline=(56, 189, 248, 240), width=border_w)
    ring_hi.resize((s, s), Image.Resampling.LANCZOS).save(ring_png, "PNG")


def _probe_video_dims(path: str) -> tuple[int, int]:
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height",
                "-of", "csv=p=0:s=x", path,
            ],
            text=True,
            timeout=15,
        ).strip()
        w_s, h_s = out.split("x", 1)
        return int(w_s), int(h_s)
    except Exception:
        return 1920, 1080


def overlay_facecam_pip(
    base_mp4: str,
    facecam_mp4: str,
    out_mp4: str,
    shape: str = "circle",
    size_px: Optional[int] = None,
    margin_x: int = 36,
    margin_y: int = 36,
    position: str = "bottom_left",
) -> str:
    """Composite a shaped facecam bubble onto the bottom-left (default) or bottom-right corner of base_mp4."""
    if not os.path.exists(base_mp4) or not os.path.exists(facecam_mp4):
        raise FileNotFoundError("Base video or facecam video not found for PiP overlay.")

    bw, bh = _probe_video_dims(base_mp4)
    if size_px is None:
        # Scale proportionally: ~250px on 1080p landscape, ~220px on 1080x1920 vertical, smaller on 720p/test vids
        short_edge = min(bw, bh)
        eff_size = max(96, min(280, int(round(short_edge * (0.205 if bh > bw else 0.23)))))
    else:
        eff_size = max(64, int(size_px))
    eff_mx = max(12, min(margin_x, int(bw * 0.04)))
    eff_my = max(12, min(margin_y, int(bh * 0.04)))
    pos = str(position or "bottom_left").strip().lower()
    ov_xy = f"W-w-{eff_mx}:H-h-{eff_my}" if pos == "bottom_right" else f"{eff_mx}:H-h-{eff_my}"

    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    tmp_dir = tempfile.mkdtemp(prefix="craft_pip_")
    try:
        mask_png = os.path.join(tmp_dir, "mask.png")
        ring_png = os.path.join(tmp_dir, "ring.png")
        build_facecam_assets(eff_size, shape, mask_png, ring_png)

        fc = (
            f"[1:v]crop='min(iw,ih)':'min(iw,ih)',scale={eff_size}:{eff_size}:flags=lanczos,"
            f"fps=30,format=rgba[cam_rgb];"
            f"[2:v]format=gray,scale={eff_size}:{eff_size}[cam_mask];"
            f"[cam_rgb][cam_mask]alphamerge[cam_cut];"
            f"[3:v]format=rgba,scale={eff_size}:{eff_size}[cam_ring];"
            f"[cam_cut][cam_ring]overlay=0:0:format=auto[pip];"
            f"[0:v][pip]overlay={ov_xy}:eof_action=pass:shortest=0[vout]"
        )
        cmd = [
            "ffmpeg", "-y",
            "-i", base_mp4,
            "-i", facecam_mp4,
            "-i", mask_png,
            "-i", ring_png,
            "-filter_complex", fc,
            "-map", "[vout]",
            "-map", "0:a?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
            "-c:a", "copy",
            "-movflags", "+faststart",
            out_mp4,
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=600)
        return out_mp4
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def build_synced_facecam_from_beats(pdir: str, plan: dict, out_mp4: str) -> Optional[str]:
    """Assemble a beat-aligned facecam video from facecam/seg_*.mp4 or return custom/podcast facecam path."""
    fdir = os.path.join(pdir, "facecam")
    if not os.path.isdir(fdir):
        return None

    custom_cam = os.path.join(fdir, "custom_facecam.mp4")
    if os.path.exists(custom_cam) and os.path.getsize(custom_cam) > 1024:
        return custom_cam

    beats = plan.get("beat_timings") or []
    scenes = plan.get("scenes") or []
    seg_cams = [os.path.join(fdir, f"seg_{i}.mp4") for i in range(len(scenes))]
    if scenes and beats and len(beats) == len(scenes) and all(os.path.exists(p) and os.path.getsize(p) > 512 for p in seg_cams):
        inputs: list[str] = []
        fc_parts: list[str] = []
        labels: list[str] = []
        for i, cp in enumerate(seg_cams):
            inputs.extend(["-i", cp])
            b = beats[i]
            lead_sec = max(0.0, float(b.get("speechStartSec") or 0.0) - float(b.get("startSec") or 0.0))
            target_dur = max(0.25, float(b.get("durationSec") or 1.0))
            try:
                seg_dur = float(ffprobe_duration(cp) or 0.0)
            except Exception:
                seg_dur = 0.0
            tail_pad = max(0.0, target_dur - lead_sec - seg_dur)
            fc_parts.append(
                f"[{i}:v]fps=30,scale=512:512,format=yuv420p,setsar=1,"
                f"tpad=start_mode=clone:start_duration={lead_sec:.3f}:stop_mode=clone:stop_duration={tail_pad + 0.1:.3f},"
                f"trim=0:{target_dur:.3f},setpts=PTS-STARTPTS[c{i}]"
            )
            labels.append(f"[c{i}]")
        fc_parts.append(f"{''.join(labels)}concat=n={len(labels)}:v=1:a=0[camout]")
        subprocess.run(
            [
                "ffmpeg", "-y", *inputs,
                "-filter_complex", ";".join(fc_parts),
                "-map", "[camout]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                out_mp4,
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=600,
        )
        if os.path.exists(out_mp4) and os.path.getsize(out_mp4) > 1024:
            return out_mp4

    pod_cam = os.path.join(fdir, "podcast_facecam.mp4")
    if os.path.exists(pod_cam) and os.path.getsize(pod_cam) > 1024:
        return pod_cam
    return None
