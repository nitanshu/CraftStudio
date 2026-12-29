"""Module 10: AI & Internet Multi-Source 3-Option Thumbnail Studio."""
import io
import json
import os
import random
import subprocess
import textwrap
import time
import urllib.parse
import urllib.request
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from PIL import Image, ImageDraw, ImageEnhance, ImageFont
from pydantic import BaseModel

from core.config import LOGO_CIRC, PROJECTS_DIR, ffprobe_duration
from core.db import get_user_keys, log_activity
from critic_and_fixer.video_critic import _find_project_video

router = APIRouter(tags=["thumbnail_studio"])


class ThumbnailGenReq(BaseModel):
    slug: str = ""
    headline: str = ""
    subtext: str = "SYSTEM DESIGN"
    source: str = "auto"  # auto | pollinations | gemini_image | pixabay | stock_bay | video_frames
    aspect_ratio: str = "16:9"  # 16:9 | 9:16
    reference_thumbnail_url: str = ""


def _fit_cover(im: Image.Image, target_w: int, target_h: int) -> Image.Image:
    """Scale and center-crop an image cleanly to fill target_w x target_h with zero distortion or blurry bars."""
    src = im.convert("RGBA")
    sw, sh = src.size
    if sw <= 0 or sh <= 0:
        return Image.new("RGBA", (target_w, target_h), (10, 16, 26, 255))
    scale = max(target_w / sw, target_h / sh)
    nw, nh = max(target_w, int(round(sw * scale))), max(target_h, int(round(sh * scale)))
    resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
    left = max(0, (nw - target_w) // 2)
    top = max(0, (nh - target_h) // 2)
    return resized.crop((left, top, left + target_w, top + target_h))


def _fetch_reference_image(ref_url: str, target_w: int, target_h: int) -> Optional[Image.Image]:
    """Load an existing YouTube/project thumbnail URL or local file and re-compose cleanly into target dimensions."""
    u = (ref_url or "").strip()
    if not u:
        return None
    try:
        if u.startswith("/projects/"):
            p = os.path.join(PROJECTS_DIR, u[len("/projects/"):].lstrip("/"))
            if os.path.isfile(p):
                return _fit_cover(Image.open(p), target_w, target_h)
        elif u.startswith(("http://", "https://")):
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 CraftStudio/2.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read()
            if len(raw) > 1000:
                return _fit_cover(Image.open(io.BytesIO(raw)), target_w, target_h)
    except Exception:
        return None
    return None


def _fetch_gemini_image(prompt: str, api_key: str) -> Optional[Image.Image]:
    """Generate a thumbnail background via Google AI Studio image model (requires billed quota)."""
    if not api_key:
        return None
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        r = client.models.generate_content(
            model="gemini-2.5-flash-image",
            contents=prompt,
            config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
        )
        for cand in getattr(r, "candidates", []) or []:
            for part in getattr(cand.content, "parts", []) or []:
                inline = getattr(part, "inline_data", None)
                if inline and getattr(inline, "data", None):
                    return Image.open(io.BytesIO(inline.data)).convert("RGBA").resize((1280, 720), Image.Resampling.LANCZOS)
    except Exception:
        return None
    return None


def _fetch_pollinations_image(prompt: str, seed: int) -> Optional[Image.Image]:
    """Fetch a 1280x720 AI artwork image from Pollinations.ai and crop bottom watermark strip."""
    q = urllib.parse.quote(prompt)
    url = f"https://image.pollinations.ai/prompt/{q}?width=1280&height=780&nologo=true&seed={seed}"
    for attempt in range(2):
        try:
            if attempt > 0:
                time.sleep(2.0)
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 CraftStudio/2.0"})
            with urllib.request.urlopen(req, timeout=35) as resp:
                raw = resp.read()
            if len(raw) > 5000:
                im = Image.open(io.BytesIO(raw)).convert("RGBA")
                # Crop bottom 9% strip unconditionally so any provider watermark badge is removed
                w, h = im.size
                im = im.crop((0, 0, w, int(h * 0.91)))
                return im.resize((1280, 720), Image.Resampling.LANCZOS)
        except Exception:
            continue
    return None


def _fetch_pixabay_photo(query: str, api_key: str, idx: int) -> Optional[Image.Image]:
    if not api_key:
        return None
    try:
        q = urllib.parse.quote(" ".join(query.split()[:4]) + " technology server")
        url = f"https://pixabay.com/api/?key={api_key}&q={q}&image_type=illustration&per_page=6"
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "CraftStudio/2.0"}), timeout=15) as r:
            hits = json.loads(r.read().decode()).get("hits") or []
        if hits:
            pick = hits[idx % len(hits)].get("largeImageURL")
            if pick:
                raw = urllib.request.urlopen(urllib.request.Request(pick, headers={"User-Agent": "Mozilla/5.0"}), timeout=15).read()
                return Image.open(io.BytesIO(raw)).convert("RGBA").resize((1280, 720), Image.Resampling.LANCZOS)
    except Exception:
        return None
    return None


def _fetch_stock_bay_photo(query: str, api_key: str, idx: int) -> Optional[Image.Image]:
    if not api_key:
        return None
    try:
        q = urllib.parse.quote(" ".join(query.split()[:4]) + " dark technology")
        url = f"https://api.pexels.com/v1/search?query={q}&per_page=6&orientation=landscape"
        req = urllib.request.Request(url, headers={"Authorization": api_key, "User-Agent": "CraftStudio/2.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            photos = json.loads(r.read().decode()).get("photos") or []
        if photos:
            pick = (photos[idx % len(photos)].get("src") or {}).get("large2x")
            if pick:
                raw = urllib.request.urlopen(urllib.request.Request(pick, headers={"User-Agent": "Mozilla/5.0"}), timeout=15).read()
                return Image.open(io.BytesIO(raw)).convert("RGBA").resize((1280, 720), Image.Resampling.LANCZOS)
    except Exception:
        return None
    return None


def _extract_video_frame(vid: Optional[str], sec: float, tmp_png: str) -> Image.Image:
    if vid and os.path.exists(vid):
        for try_sec in (max(0.2, sec), 0.1):
            subprocess.run(
                ["ffmpeg", "-y", "-ss", f"{try_sec:.2f}", "-i", vid, "-frames:v", "1", tmp_png],
                check=False, capture_output=True,
            )
            if os.path.exists(tmp_png):
                return Image.open(tmp_png).convert("RGBA").resize((1280, 720), Image.Resampling.LANCZOS)
    return Image.new("RGBA", (1280, 720), (10, 16, 26, 255))


def _compose_youtube_thumbnail(
    bg: Image.Image,
    headline: str,
    subtext: str,
    style_idx: int,
    logo: Optional[Image.Image],
    aspect_ratio: str = "16:9",
) -> Image.Image:
    """Layer razor-sharp YouTube/Shorts typography and DistributedCraft crest onto a 16:9 or 9:16 canvas."""
    is_vertical = aspect_ratio == "9:16"
    tw, th = (1080, 1920) if is_vertical else (1280, 720)
    out = _fit_cover(bg, tw, th)

    if is_vertical:
        f_big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 78)
        f_pill = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 30)
        wrapped = textwrap.wrap(headline, width=14)[:4]
        grad = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        gd = ImageDraw.Draw(grad)
        for y_pos in range(860):
            alpha = int(242 * (1.0 - y_pos / 860.0) ** 1.25)
            gd.line([(0, y_pos), (tw, y_pos)], fill=(7, 8, 12, alpha))
        for y_pos in range(th - 380, th):
            alpha = int(225 * ((y_pos - (th - 380)) / 380.0) ** 1.2)
            gd.line([(0, y_pos), (tw, y_pos)], fill=(7, 8, 12, alpha))
        out = Image.alpha_composite(out, grad)
        d = ImageDraw.Draw(out)
        sw = d.textbbox((0, 0), subtext, font=f_pill)[2]
        d.rounded_rectangle([64, 110, 114 + sw, 168], radius=12, fill=(14, 38, 46, 245), outline=(102, 252, 241, 255), width=3)
        d.text((88, 124), subtext, font=f_pill, fill=(102, 252, 241, 255))
        y = 220
        for idx, line in enumerate(wrapped):
            col = (102, 252, 241, 255) if idx == len(wrapped) - 1 else (255, 255, 255, 255)
            d.text((67, y + 4), line, font=f_big, fill=(0, 0, 0, 220))
            d.text((64, y), line, font=f_big, fill=col)
            y += 98
        if logo:
            vlogo = logo.resize((108, 108), Image.Resampling.LANCZOS)
            out.paste(vlogo, (64, th - 170), vlogo)
        return out.convert("RGB")

    f_big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 66)
    f_med = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 52)
    f_pill = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 24)

    wrapped = textwrap.wrap(headline, width=15)[:3]

    if style_idx == 0:
        # Left dark gradient spotlight + bold cyan/white headline
        grad = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
        gd = ImageDraw.Draw(grad)
        for x in range(800):
            alpha = int(245 * max(0.0, 1.0 - (x / 800.0) ** 1.45))
            gd.line([(x, 0), (x, 720)], fill=(7, 8, 12, alpha))
        out = Image.alpha_composite(out, grad)
        d = ImageDraw.Draw(out)
        sw = d.textbbox((0, 0), subtext, font=f_pill)[2]
        d.rounded_rectangle([54, 68, 94 + sw, 114], radius=10, fill=(14, 38, 46, 245), outline=(102, 252, 241, 255), width=2)
        d.text((74, 78), subtext, font=f_pill, fill=(102, 252, 241, 255))
        y = 152
        for idx, line in enumerate(wrapped):
            col = (102, 252, 241, 255) if idx == len(wrapped) - 1 else (255, 255, 255, 255)
            d.text((57, y + 3), line, font=f_big, fill=(0, 0, 0, 210))
            d.text((54, y), line, font=f_big, fill=col)
            y += 84
        if logo:
            out.paste(logo, (54, 586), logo)

    elif style_idx == 1:
        # Dramatic vignette + bottom emerald/obsidian glass strip + crimson top hook pill
        out = ImageEnhance.Contrast(ImageEnhance.Brightness(out).enhance(0.82)).enhance(1.12)
        d = ImageDraw.Draw(out)
        d.rounded_rectangle([48, 44, 470, 98], radius=10, fill=(159, 18, 57, 242), outline=(251, 113, 133, 255), width=2)
        d.text((72, 58), "PRODUCTION ARCHITECTURE", font=f_pill, fill=(255, 241, 242, 255))
        d.rounded_rectangle([48, 466, 1232, 672], radius=18, fill=(7, 8, 12, 228), outline=(16, 185, 129, 255), width=3)
        y = 492
        for idx, line in enumerate(wrapped[:2]):
            col = (255, 255, 255, 255) if idx == 0 else (16, 185, 129, 255)
            d.text((78, y), line, font=f_med, fill=col)
            y += 72
        if logo:
            out.paste(logo, (1120, 526), logo)

    else:
        # Center bottom vignette + glowing top-center power typography
        grad = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
        gd = ImageDraw.Draw(grad)
        for y_pos in range(420):
            alpha = int(235 * (1.0 - y_pos / 420.0) ** 1.3)
            gd.line([(0, y_pos), (1280, y_pos)], fill=(7, 8, 12, alpha))
        out = Image.alpha_composite(out, grad)
        d = ImageDraw.Draw(out)
        y = 54
        for idx, line in enumerate(wrapped[:2]):
            tw = d.textbbox((0, 0), line, font=f_big)[2]
            col = (102, 252, 241, 255) if idx == 1 else (255, 255, 255, 255)
            d.text(((1280 - tw) // 2 + 3, y + 3), line, font=f_big, fill=(0, 0, 0, 220))
            d.text(((1280 - tw) // 2, y), line, font=f_big, fill=col)
            y += 82
        if logo:
            out.paste(logo, (1146, 588), logo)

    return out.convert("RGB")


@router.post("/api/module10/thumbnails")
def generate_3_thumbnails(req: ThumbnailGenReq, x_user_token: Optional[str] = Header(default="default")):
    """Generate 3 fresh AI / stock / keyframe 1280x720 (or 1080x1920 9:16 Shorts) thumbnail options."""
    slug = req.slug.strip() or "custom_thumbnails"
    pdir = os.path.join(PROJECTS_DIR, slug)
    tdir = os.path.join(pdir, "thumbnails")
    os.makedirs(tdir, exist_ok=True)

    target_ar = "9:16" if (req.aspect_ratio or "").strip() == "9:16" else "16:9"
    out_w, out_h = (1080, 1920) if target_ar == "9:16" else (1280, 720)

    vid = _find_project_video(pdir, slug) if os.path.exists(pdir) else None
    dur = max(3.0, ffprobe_duration(vid)) if vid else 10.0

    keys = get_user_keys(x_user_token)
    headline = (req.headline.strip() or slug.replace("qa_", "").replace("_", " ")).upper()[:44]
    subtext = (req.subtext.strip() or ("YOUTUBE SHORTS" if target_ar == "9:16" else "SYSTEM DESIGN")).upper()[:24]
    src = (req.source or "auto").lower()

    ts = int(time.time())
    base_seed = random.randint(1000, 999999)
    ai_prompts = [
        f"Ultra detailed 3D isometric {headline} distributed server cluster artwork, glowing cyan and emerald glass nodes on deep dark obsidian background, cinematic tech lighting, no text, no watermark",
        f"Dramatic futuristic engineering thumbnail background for {headline}, crimson warning glow vs emerald healthy data stream across 3D glass servers, dark obsidian, photorealistic octane render, no text",
        f"Sleek minimalist 3D glowing microchip and distributed network nodes for {headline}, obsidian black background, electric teal rim light, high contrast YouTube tech art, no text",
    ]
    style_names = [
        "Recreated Match" if req.reference_thumbnail_url else "AI Obsidian Split",
        "AI Alert Contrast",
        "AI Cyber Centerpiece",
    ]

    logo = Image.open(LOGO_CIRC).convert("RGBA").resize((84, 84), Image.Resampling.LANCZOS) if os.path.exists(LOGO_CIRC) else None
    options = []
    gemini_ok = True

    for i in range(3):
        bg = None
        engine_used = "video_frames"

        if i == 0 and req.reference_thumbnail_url:
            bg = _fetch_reference_image(req.reference_thumbnail_url, out_w, out_h)
            if bg:
                engine_used = "matched_thumbnail"

        if bg is None and src in ("auto", "gemini_image") and gemini_ok and keys.get("google_ai_studio_key"):
            bg = _fetch_gemini_image(ai_prompts[i], keys["google_ai_studio_key"])
            if bg:
                engine_used = "gemini_image"
            else:
                gemini_ok = False

        if bg is None and src in ("auto", "pollinations"):
            if i > 0:
                time.sleep(1.5)
            bg = _fetch_pollinations_image(ai_prompts[i], seed=base_seed + i * 77)
            if bg:
                engine_used = "pollinations_ai"

        if bg is None and src in ("auto", "pixabay") and keys.get("pixabay_api_key"):
            bg = _fetch_pixabay_photo(headline, keys["pixabay_api_key"], i + (base_seed % 4))
            if bg:
                engine_used = "pixabay"

        if bg is None and src in ("auto", "stock_bay") and keys.get("stock_api_key"):
            bg = _fetch_stock_bay_photo(headline, keys["stock_api_key"], i + (base_seed % 4))
            if bg:
                engine_used = "stock_bay"

        if bg is None:
            t_pick = dur * (0.15 + i * 0.32)
            bg = _extract_video_frame(vid, t_pick, os.path.join(tdir, f"_f_{ts}_{i}.png"))
            engine_used = "video_frames"

        final_img = _compose_youtube_thumbnail(bg, headline, subtext, i, logo, aspect_ratio=target_ar)
        fname = f"thumb_{ts}_opt{i + 1}.png"
        out_path = os.path.join(tdir, fname)
        final_img.save(out_path, "PNG")
        options.append({
            "id": i + 1,
            "name": f"Option {i + 1}: {style_names[i]} ({engine_used})",
            "engine": engine_used,
            "aspect_ratio": target_ar,
            "url": f"/projects/{slug}/thumbnails/{fname}",
        })

    res = {"slug": slug, "headline": headline, "aspect_ratio": target_ar, "seed": base_seed, "thumbnails": options}
    log_activity(x_user_token, "module10_thumbnail", "generate_thumbnails", topic_or_context=headline, slug=slug, payload=res)
    return res
