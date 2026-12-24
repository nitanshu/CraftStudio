"""Director FX: Motion Graphics Callout Cards, Punch-In Zooms & Magic Clipper."""
import os
import re
from typing import Optional
from PIL import Image, ImageDraw, ImageFont

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"


def _load_font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def extract_callout_for_scene(scene: dict) -> Optional[tuple[str, str]]:
    """Extract a concise metric/callout (badge, headline) from scene narration or key_points."""
    nar = (scene.get("narration") or "").strip()
    title = (scene.get("scene_title") or "").strip()
    m = re.search(r"(\b\d+(?:\.\d+)?\s*(?:%|x|ms|s|MB|GB|TB|K|M|B|ops/sec|hop|hops)\b)", nar, re.IGNORECASE)
    if m:
        return (m.group(1).upper(), title[:34] or "KEY METRIC")
    kps = scene.get("key_points") or []
    if kps and isinstance(kps[0], str) and len(kps[0].strip()) >= 6:
        return ("KEY TAKEAWAY", kps[0].strip()[:38])
    return None


def render_callout_png(badge: str, headline: str, out_png: str) -> str:
    """Render a 1280x720 transparent PNG overlay card in the top-left corner."""
    img = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    f_badge = _load_font(FONT_MONO, 18)
    f_head = _load_font(FONT_BOLD, 22)

    bw = draw.textbbox((0, 0), badge, font=f_badge)[2]
    hw = draw.textbbox((0, 0), headline, font=f_head)[2]
    box_w = min(560, max(bw, hw) + 44)
    x0, y0 = 36, 32

    draw.rounded_rectangle(
        [x0, y0, x0 + box_w, y0 + 78],
        radius=12,
        fill=(7, 10, 16, 210),
        outline=(102, 252, 241, 210),
        width=2,
    )
    draw.rectangle([x0, y0 + 10, x0 + 5, y0 + 68], fill=(16, 185, 129, 255))
    draw.text((x0 + 20, y0 + 12), badge, font=f_badge, fill=(102, 252, 241, 255))
    draw.text((x0 + 20, y0 + 38), headline, font=f_head, fill=(244, 244, 245, 255))
    img.save(out_png, "PNG")
    return out_png


def scene_has_emphasis(scene: dict, idx: int) -> bool:
    """Decide if a scene warrants a subtle semantic punch-in zoom."""
    nar = (scene.get("narration") or "").lower()
    if re.search(r"\d+|instead|never|critical|bottleneck|failover|quorum|zero", nar):
        return True
    return idx % 2 == 1


def propose_short_windows(scenes: list, starts: list, durs: list, max_shorts: int = 3) -> list:
    """Score contiguous 30-55s scene windows for Magic Clipper 9:16 Shorts."""
    if not scenes or len(scenes) != len(starts):
        return []

    total_end = starts[-1] + durs[-1]
    if total_end <= 58.0:
        return [{
            "id": 1,
            "title": scenes[0].get("scene_title") or "Full Short Cut",
            "start": 0.0,
            "end": round(total_end, 2),
            "duration": round(total_end, 2),
            "score": 92,
            "reason": "Complete video fits inside 60s Shorts window",
        }]

    candidates = []
    for i in range(len(scenes)):
        st = starts[i]
        for j in range(i, len(scenes)):
            en = starts[j] + durs[j]
            span = en - st
            if span < 28.0:
                continue
            if span > 56.0:
                break
            text = " ".join((scenes[k].get("narration") or "") for k in range(i, j + 1))
            score = 68
            if re.search(r"\d+", text):
                score += 12
            if re.search(r"\?|why|how|secret|bottleneck|failover|scale", text, re.IGNORECASE):
                score += 10
            if 32.0 <= span <= 48.0:
                score += 6
            candidates.append({
                "i": i,
                "j": j,
                "title": scenes[i].get("scene_title") or f"Clip {i + 1}-{j + 1}",
                "start": round(st, 2),
                "end": round(en, 2),
                "duration": round(span, 2),
                "score": min(99, score),
                "reason": f"Scenes {i + 1}–{j + 1} ({round(span)}s high-density beat)",
            })

    candidates.sort(key=lambda c: c["score"], reverse=True)
    chosen = []
    for cand in candidates:
        overlaps = any(not (cand["end"] <= c["start"] + 2.0 or cand["start"] >= c["end"] - 2.0) for c in chosen)
        if not overlaps:
            chosen.append(cand)
        if len(chosen) >= max_shorts:
            break

    for idx, c in enumerate(chosen, 1):
        c["id"] = idx
        c.pop("i", None)
        c.pop("j", None)
    return chosen
