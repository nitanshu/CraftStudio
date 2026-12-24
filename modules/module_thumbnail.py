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
from modules.module7_qa import _find_project_video

router = APIRouter(tags=["thumbnail_studio"])


class ThumbnailGenReq(BaseModel):
    slug: str = ""
    headline: str = ""
    subtext: str = "SYSTEM DESIGN"
    source: str = "auto"  # auto | pollinations | gemini_image | pixabay | stock_bay | video_frames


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


def _render_threejs_thumbnail_bg(seed: int, variant: int) -> Optional[Image.Image]:
    """Render a crisp 1280x720 3D WebGL isometric artwork background locally with fresh seed angles."""
    three_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "vendor", "three.min.js")
    if not os.path.exists(three_path):
        return None
    try:
        with open(three_path, "r", encoding="utf-8") as f:
            three_src = f.read()
        rng = random.Random(seed + variant * 131)
        cam_x = rng.uniform(5.5, 9.0) * (1 if variant != 2 else -1)
        cam_y = rng.uniform(4.2, 6.4)
        cam_z = rng.uniform(6.5, 9.5)
        accent_main = "#f43f5e" if variant == 1 else "#66fcf1"
        accent_sec = "#10b981" if variant != 2 else "#38bdf8"
        nodes_js = json.dumps([
            {"p": [-3.0 + rng.uniform(-0.4, 0.4), 0.9, -1.0], "c": accent_main},
            {"p": [0.2, 1.3 + rng.uniform(-0.2, 0.3), -2.5], "c": accent_sec},
            {"p": [3.2 + rng.uniform(-0.4, 0.4), 0.8, 0.6], "c": "#10b981"},
            {"p": [-1.2, 0.5, 2.4], "c": "#66fcf1"},
        ])
        html = f"""<!DOCTYPE html><html><body style="margin:0;overflow:hidden;background:#07080c;">
<script>{three_src}</script><script>
const scene=new THREE.Scene(); scene.background=new THREE.Color(0x07080c); scene.fog=new THREE.FogExp2(0x07080c,0.045);
const camera=new THREE.PerspectiveCamera(42,1280/720,0.1,100);
camera.position.set({cam_x:.2f},{cam_y:.2f},{cam_z:.2f}); camera.lookAt(0,0.7,0);
const renderer=new THREE.WebGLRenderer({{antialias:true,preserveDrawingBuffer:true}});
renderer.setSize(1280,720); document.body.appendChild(renderer.domElement);
scene.add(new THREE.AmbientLight(0x88ccff,0.7));
const dl=new THREE.DirectionalLight(0x66fcf1,1.6); dl.position.set(6,12,8); scene.add(dl);
const grid=new THREE.GridHelper(32,32,0x2dd4bf,0x102030); grid.position.y=-1.2; scene.add(grid);
const NODES={nodes_js};
const boxGeo=new THREE.BoxGeometry(1.6,1.6,1.6), edgeGeo=new THREE.EdgesGeometry(boxGeo), coreGeo=new THREE.OctahedronGeometry(0.45,0);
NODES.forEach((n,i)=>{{
  const g=new THREE.Group(); g.position.set(...n.p);
  const col=new THREE.Color(n.c);
  g.add(new THREE.Mesh(boxGeo,new THREE.MeshPhongMaterial({{color:0x0c1926,emissive:col,emissiveIntensity:0.25,transparent:true,opacity:0.88,shininess:100}})));
  g.add(new THREE.LineSegments(edgeGeo,new THREE.LineBasicMaterial({{color:col}})));
  g.add(new THREE.Mesh(coreGeo,new THREE.MeshBasicMaterial({{color:col}})));
  g.rotation.y=i*0.4; scene.add(g);
}});
for(let i=0;i<NODES.length-1;i++){{
  const p0=new THREE.Vector3(...NODES[i].p), p2=new THREE.Vector3(...NODES[i+1].p);
  const mid=p0.clone().add(p2).multiplyScalar(0.5); mid.y+=1.2;
  const curve=new THREE.QuadraticBezierCurve3(p0,mid,p2);
  scene.add(new THREE.Mesh(new THREE.TubeGeometry(curve,32,0.045,8,false),new THREE.MeshBasicMaterial({{color:new THREE.Color(NODES[i].c)}})));
}}
renderer.render(scene,camera);
</script></body></html>"""
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome", headless=True, args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"])
            page = b.new_page(viewport={"width": 1280, "height": 720})
            page.set_content(html, wait_until="load")
            png = page.screenshot(type="png")
            b.close()
        return Image.open(io.BytesIO(png)).convert("RGBA")
    except Exception:
        return None


def _extract_video_frame(vid: Optional[str], sec: float, tmp_png: str) -> Image.Image:
    if vid and os.path.exists(vid):
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{max(0.2, sec):.2f}", "-i", vid, "-vframes", "1", tmp_png],
            check=True, capture_output=True,
        )
        return Image.open(tmp_png).convert("RGBA").resize((1280, 720), Image.Resampling.LANCZOS)
    return Image.new("RGBA", (1280, 720), (10, 16, 26, 255))


def _compose_youtube_thumbnail(
    bg: Image.Image,
    headline: str,
    subtext: str,
    style_idx: int,
    logo: Optional[Image.Image],
) -> Image.Image:
    """Layer razor-sharp YouTube typography and DistributedCraft crest onto an AI/stock background."""
    f_big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 66)
    f_med = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 52)
    f_pill = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 24)

    wrapped = textwrap.wrap(headline, width=15)[:3]
    out = bg.copy()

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
    """Generate 3 fresh AI / stock / keyframe 1280x720 YouTube thumbnail options."""
    slug = req.slug.strip() or "custom_thumbnails"
    pdir = os.path.join(PROJECTS_DIR, slug)
    tdir = os.path.join(pdir, "thumbnails")
    os.makedirs(tdir, exist_ok=True)

    vid = _find_project_video(pdir, slug) if os.path.exists(pdir) else None
    dur = max(3.0, ffprobe_duration(vid)) if vid else 10.0

    keys = get_user_keys(x_user_token)
    headline = (req.headline.strip() or slug.replace("qa_", "").replace("_", " ")).upper()[:44]
    subtext = (req.subtext.strip() or "SYSTEM DESIGN").upper()[:24]
    src = (req.source or "auto").lower()

    ts = int(time.time())
    base_seed = random.randint(1000, 999999)
    ai_prompts = [
        f"Ultra detailed 3D isometric {headline} distributed server cluster artwork, glowing cyan and emerald glass nodes on deep dark obsidian background, cinematic tech lighting, no text, no watermark",
        f"Dramatic futuristic engineering thumbnail background for {headline}, crimson warning glow vs emerald healthy data stream across 3D glass servers, dark obsidian, photorealistic octane render, no text",
        f"Sleek minimalist 3D glowing microchip and distributed network nodes for {headline}, obsidian black background, electric teal rim light, high contrast YouTube tech art, no text",
    ]
    style_names = ["AI Obsidian Split", "AI Alert Contrast", "AI Cyber Centerpiece"]

    logo = Image.open(LOGO_CIRC).convert("RGBA").resize((84, 84), Image.Resampling.LANCZOS) if os.path.exists(LOGO_CIRC) else None
    options = []
    gemini_ok = True

    for i in range(3):
        bg = None
        engine_used = "video_frames"

        if src in ("auto", "gemini_image") and gemini_ok and keys.get("google_ai_studio_key"):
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
            bg = _render_threejs_thumbnail_bg(base_seed, i)
            if bg:
                engine_used = "threejs_3d_ai"
        if bg is None:
            t_pick = dur * (0.15 + i * 0.32)
            bg = _extract_video_frame(vid, t_pick, os.path.join(tdir, f"_f_{ts}_{i}.png"))
            engine_used = "video_frames"

        final_img = _compose_youtube_thumbnail(bg, headline, subtext, i, logo)
        fname = f"thumb_{ts}_opt{i + 1}.png"
        out_path = os.path.join(tdir, fname)
        final_img.save(out_path, "PNG")
        options.append({
            "id": i + 1,
            "name": f"Option {i + 1}: {style_names[i]} ({engine_used})",
            "engine": engine_used,
            "url": f"/projects/{slug}/thumbnails/{fname}",
        })

    res = {"slug": slug, "headline": headline, "seed": base_seed, "thumbnails": options}
    log_activity(x_user_token, "module10_thumbnail", "generate_thumbnails", topic_or_context=headline, slug=slug, payload=res)
    return res
