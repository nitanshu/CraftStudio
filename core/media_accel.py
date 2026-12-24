"""Hardware-accelerated FFmpeg encoder detection and framing helpers."""
import subprocess
from functools import lru_cache


@lru_cache(maxsize=1)
def detect_video_encoder() -> dict:
    """Detect best available FFmpeg H.264 hardware encoder, falling back to libx264."""
    try:
        out = subprocess.check_output(["ffmpeg", "-hide_banner", "-encoders"], text=True, stderr=subprocess.DEVNULL)
    except Exception:
        out = ""

    candidates = [
        ("h264_nvenc", "nvenc", ["-preset", "p4", "-cq", "20"]),
        ("h264_amf", "amf", ["-quality", "balanced", "-qp_i", "20", "-qp_p", "22"]),
        ("h264_qsv", "qsv", ["-preset", "fast", "-global_quality", "20"]),
        ("h264_videotoolbox", "videotoolbox", ["-q:v", "65"]),
    ]
    for enc, label, flags in candidates:
        if enc in out:
            # Quick 1-frame probe to ensure hardware device is actually usable
            try:
                subprocess.run(
                    ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.1", "-c:v", enc, "-f", "null", "-"],
                    check=True, capture_output=True, timeout=5,
                )
                return {"encoder": enc, "backend": label, "flags": flags, "hardware": True}
            except Exception:
                continue

    return {"encoder": "libx264", "backend": "cpu", "flags": ["-crf", "18", "-preset", "fast"], "hardware": False}
