"""Explainroo CLI Runner & CraftStudio Integration Adapter."""
import json
import os
import shutil
import subprocess
from typing import Any, Callable, Optional

from core.cancel_registry import TaskCancelledError, get_current_task, is_cancelled, register_process, unregister_process
from core.config import SIMPLE_VIDEOS_DIR
from engines.explainroo.author import EXPLAINROO_ROOT, build_explainroo_files

EXPLAINROO_BIN = os.path.join(EXPLAINROO_ROOT, "bin", "explainroo.js")

EXPLAINROO_LOOKS = ("studio", "paper", "clean", "chalk", "blueprint", "midnight", "editorial")
EXPLAINROO_VOICES = (
    "af_heart",
    "am_michael",
    "am_fenrir",
    "af_bella",
    "af_nova",
    "bf_emma",
    "bm_george",
)


def _run_cli(
    args: list[str],
    timeout: int = 300,
    line_cb: Optional[Callable[[str], None]] = None,
) -> subprocess.CompletedProcess:
    cmd = ["node", EXPLAINROO_BIN, *args]
    if is_cancelled():
        raise TaskCancelledError("Simple Video generation cancelled by user.")

    proc = subprocess.Popen(
        cmd,
        cwd=EXPLAINROO_ROOT,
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
                    raise TaskCancelledError("Simple Video generation cancelled by user.")
                lines.append(raw_line)
                clean = raw_line.strip()
                if clean and line_cb is not None and not clean.startswith("{"):
                    try:
                        line_cb(clean[:220])
                    except TaskCancelledError:
                        proc.terminate()
                        raise
                    except Exception:
                        pass
        if is_cancelled(tkey):
            proc.terminate()
            raise TaskCancelledError("Simple Video generation cancelled by user.")
        rc = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise
    finally:
        unregister_process(proc, tkey)
    out_text = "".join(lines)
    return subprocess.CompletedProcess(args=cmd, returncode=rc, stdout=out_text, stderr="")


def list_explainroo_samples() -> list[dict[str, Any]]:
    """List built-in Explainroo example templates plus any locally rendered preview MP4s."""
    examples_dir = os.path.join(EXPLAINROO_ROOT, "examples")
    if not os.path.isdir(examples_dir):
        return []
    preferred = [
        "explainroo-intro",
        "how-dns-works",
        "merge-vs-rebase",
        "callbacks-to-async-await",
        "sqlite-demo",
        "circle-area",
    ]
    all_dirs = [d for d in sorted(os.listdir(examples_dir)) if os.path.isdir(os.path.join(examples_dir, d))]
    ordered = [d for d in preferred if d in all_dirs] + [d for d in all_dirs if d not in preferred]
    samples: list[dict[str, Any]] = []
    for name in ordered[:8]:
        ex_path = os.path.join(examples_dir, name)
        vjson_path = os.path.join(ex_path, "video.json")
        s_path = os.path.join(ex_path, "script.md")
        sc_path = os.path.join(ex_path, "scenes.js")
        if not os.path.exists(vjson_path) or not os.path.exists(s_path):
            continue
        try:
            vcfg = json.load(open(vjson_path))
        except Exception:
            vcfg = {}
        script_md = open(s_path).read() if os.path.exists(s_path) else ""
        scenes_js = open(sc_path).read() if os.path.exists(sc_path) else ""
        sample_slug = f"sample_{name.replace('-', '_')}"
        rendered_dir = os.path.join(SIMPLE_VIDEOS_DIR, sample_slug)
        size = vcfg.get("size") or "16:9"
        size_tag = "9x16" if size == "9:16" else "16x9"
        mp4_name = f"{sample_slug}_explainroo_{size_tag}.mp4"
        mp4_path = os.path.join(rendered_dir, mp4_name)
        cov_name = f"{sample_slug}_explainroo_{size_tag}.cover.jpg"
        srt_name = f"{sample_slug}_explainroo_{size_tag}.srt"
        chap_name = f"{sample_slug}_explainroo_{size_tag}.chapters.txt"
        rendered = os.path.exists(mp4_path)
        samples.append({
            "id": name,
            "slug": sample_slug,
            "topic": vcfg.get("title") or name.replace("-", " ").title(),
            "theme": vcfg.get("theme") or "paper",
            "aspectRatio": size,
            "voice": vcfg.get("voice") or "af_heart",
            "rendered": rendered,
            "video_url": f"/simple-videos/{sample_slug}/{mp4_name}" if rendered else "",
            "cover_url": f"/simple-videos/{sample_slug}/{cov_name}" if os.path.exists(os.path.join(rendered_dir, cov_name)) else "",
            "srt_url": f"/simple-videos/{sample_slug}/{srt_name}" if os.path.exists(os.path.join(rendered_dir, srt_name)) else "",
            "chapters_text": open(os.path.join(rendered_dir, chap_name)).read() if os.path.exists(os.path.join(rendered_dir, chap_name)) else "",
            "script_md": script_md,
            "scenes_js": scenes_js,
        })
    return samples


def _parse_last_json(stdout: str) -> dict:
    for line in reversed((stdout or "").splitlines()):
        s = line.strip()
        if s.startswith("{") and s.endswith("}"):
            try:
                return json.loads(s)
            except Exception:
                continue
    return {}


def generate_explainroo_video(
    slug: str,
    topic: str,
    content: str = "",
    angle: str = "",
    theme: str = "studio",
    aspect_ratio: str = "16:9",
    voice: str = "af_heart",
    target_seconds: int = 60,
    quality: str = "fast",
    watermark: bool = False,
    custom_script_md: Optional[str] = None,
    custom_scenes_js: Optional[str] = None,
    token: Optional[str] = None,
    log_cb: Optional[Callable[[str, int], None]] = None,
) -> dict[str, Any]:
    """Generate an independent Explainroo video inside simple_videos/<slug>/ (isolated from 8-module pipeline)."""
    def _log(msg: str, pct: int) -> None:
        if log_cb is not None:
            try:
                log_cb(msg, pct)
            except Exception:
                pass

    if not os.path.exists(EXPLAINROO_BIN):
        raise RuntimeError(f"Explainroo CLI not found at {EXPLAINROO_BIN}")

    look = theme.strip().lower() if (theme or "").strip().lower() in EXPLAINROO_LOOKS else "studio"
    size = "9:16" if (aspect_ratio or "").strip() == "9:16" else "16:9"
    size_tag = "9x16" if size == "9:16" else "16x9"
    kokoro_voice = (voice or "af_heart").strip() or "af_heart"
    render_quality = "final" if (quality or "").strip().lower() == "final" else "fast"

    pdir = os.path.join(SIMPLE_VIDEOS_DIR, slug)
    er_dir = os.path.join(pdir, "explainroo_proj")
    os.makedirs(pdir, exist_ok=True)

    # 1. Initialize Explainroo project structure if format.js / video.json not present yet
    if not os.path.exists(os.path.join(er_dir, "format.js")):
        if os.path.exists(er_dir):
            shutil.rmtree(er_dir, ignore_errors=True)
        _log(f"[1/6] Initializing Explainroo project ({look} • {size} • {kokoro_voice})...", 10)
        init_res = _run_cli([
            "init", er_dir,
            "--format", "narrated-explainer",
            "--theme", look,
            "--size", size,
            "--title", topic[:80],
            "--voice", kokoro_voice,
        ], timeout=60, line_cb=lambda ln: _log(f"  init: {ln}", 14))
        if init_res.returncode != 0:
            raise RuntimeError(f"explainroo init failed: {(init_res.stderr or init_res.stdout)[-400:]}")

    # 2. Write config video.json cleanly
    wm_val: Any = False
    if isinstance(watermark, str) and watermark.strip():
        wm_val = watermark.strip()[:40]
    elif watermark is True:
        wm_val = "CraftStudio"

    video_cfg = {
        "title": topic[:80],
        "theme": look,
        "size": size,
        "voice": kokoro_voice,
        "music": True,
        "captions": "auto",
        "watermark": wm_val,
        "defaults": "0.6",
    }
    with open(os.path.join(er_dir, "video.json"), "w") as f:
        json.dump(video_cfg, f, indent=2)

    # 3. Author or apply custom script.md + scenes.js
    if custom_script_md and custom_scenes_js:
        script_md = custom_script_md
        scenes_js = custom_scenes_js
        _log("[2/6] Applying edited script.md & scenes.js...", 24)
    else:
        _log(f"[2/6] Authoring Explainroo script.md & scenes.js for '{topic}'...", 20)
        authored = build_explainroo_files(
            topic=topic,
            content=content,
            angle=angle,
            target_seconds=target_seconds,
            token=token,
        )
        script_md = authored["script_md"]
        scenes_js = authored["scenes_js"]

    with open(os.path.join(er_dir, "script.md"), "w") as f:
        f.write(script_md)
    with open(os.path.join(er_dir, "scenes.js"), "w") as f:
        f.write(scenes_js)

    # 4. Synthesize local Kokoro voice & Whisper word-level timing
    _log(f"[3/6] Synthesizing Kokoro voice ({kokoro_voice}) & Whisper word timings...", 34)
    v_res = _run_cli(["voice", er_dir, "--json"], timeout=300, line_cb=lambda ln: _log(f"  voice: {ln}", 42))
    if v_res.returncode != 0:
        raise RuntimeError(f"explainroo voice failed: {(v_res.stderr or v_res.stdout)[-500:]}")
    voice_json = _parse_last_json(v_res.stdout)

    # 5. Layout, font readability & speech check before rendering frames
    _log("[4/6] Running pre-render layout, overflow & speech check...", 52)
    c_res = _run_cli(["check", er_dir, "--json"], timeout=120, line_cb=lambda ln: _log(f"  check: {ln}", 56))
    check_json = _parse_last_json(c_res.stdout)
    if c_res.returncode != 0:
        errs = check_json.get("errors") or check_json
        raise RuntimeError(f"explainroo check reported layout/script errors: {str(errs)[:500]}")

    # 6. Capture key scene stills for instant review
    _log("[4/6] Capturing key scene stills...", 60)
    stills_urls = []
    st_res = _run_cli(["still", er_dir, "--json"], timeout=120)
    if st_res.returncode == 0:
        st_json = _parse_last_json(st_res.stdout)
        cand_files = []
        for fitem in (st_json.get("files") or st_json.get("stills") or []):
            fpath = fitem.get("path") if isinstance(fitem, dict) else str(fitem)
            if fpath:
                abs_p = fpath if os.path.isabs(fpath) else os.path.join(er_dir, fpath)
                if os.path.exists(abs_p):
                    cand_files.append(abs_p)
        if not cand_files:
            for d_cand in (os.path.join(er_dir, "out", "stills"), os.path.join(er_dir, "out")):
                if os.path.exists(d_cand):
                    for fn in sorted(os.listdir(d_cand)):
                        if fn.lower().endswith((".png", ".jpg", ".jpeg")):
                            cand_files.append(os.path.join(d_cand, fn))
        if cand_files:
            dest_stills = os.path.join(pdir, "explainroo_stills")
            os.makedirs(dest_stills, exist_ok=True)
            for abs_p in cand_files[:8]:
                fn = os.path.basename(abs_p)
                shutil.copy2(abs_p, os.path.join(dest_stills, fn))
                url = f"/simple-videos/{slug}/explainroo_stills/{fn}"
                if url not in stills_urls:
                    stills_urls.append(url)

    # 7. Render final MP4 + SRT + chapters + cover into CraftStudio/simple_videos/{slug}/
    out_mp4_name = f"{slug}_explainroo_{size_tag}.mp4"
    out_mp4 = os.path.join(pdir, out_mp4_name)
    _log(f"[5/6] Rendering Explainroo {size} MP4 ({render_quality} quality, Chrome + FFmpeg + BGM)...", 70)
    r_args = ["render", er_dir, "--quality", render_quality, "--workers", "1", "--out", out_mp4, "--json"]
    if not watermark:
        r_args.append("--no-watermark")
    r_res = _run_cli(r_args, timeout=600, line_cb=lambda ln: _log(f"  render: {ln}", 82))
    if r_res.returncode != 0 or not os.path.exists(out_mp4):
        raise RuntimeError(f"explainroo render failed: {(r_res.stderr or r_res.stdout)[-500:]}")
    render_json = _parse_last_json(r_res.stdout)

    # Read generated extras (subtitles, chapters, cover)
    base = out_mp4[:-4]
    srt_url = f"/simple-videos/{slug}/{out_mp4_name[:-4]}.srt" if os.path.exists(f"{base}.srt") else ""
    chapters_url = f"/simple-videos/{slug}/{out_mp4_name[:-4]}.chapters.txt" if os.path.exists(f"{base}.chapters.txt") else ""
    cover_url = f"/simple-videos/{slug}/{out_mp4_name[:-4]}.cover.jpg" if os.path.exists(f"{base}.cover.jpg") else ""
    chapters_txt = open(f"{base}.chapters.txt").read() if os.path.exists(f"{base}.chapters.txt") else ""
    srt_txt = open(f"{base}.srt").read() if os.path.exists(f"{base}.srt") else ""

    # 8. Verify finished MP4 loudness, silence, black frames & visual review frames
    _log("[6/6] Verifying final MP4 loudness, frames & visual pacing...", 94)
    ver_res = _run_cli(["verify", er_dir, "--file", out_mp4, "--json"], timeout=120)
    verify_json = _parse_last_json(ver_res.stdout)
    from core.video_reviewer import review_generated_video

    video_review = review_generated_video(
        out_mp4,
        plan={"scenes": [{"id": i + 1} for i in range(max(1, script_md.count("## ")))]},
        review_dir=os.path.join(pdir, "review"),
        url_prefix=f"/simple-videos/{slug}/review",
    )
    _log(
        f"Visual review: score={video_review.get('score')}/100, diversity={video_review.get('visual_diversity_pct')}%, "
        f"avg_scene={video_review.get('avg_seconds_per_scene')}s",
        98,
    )
    _log("Completed Explainroo render & verification!", 100)

    out_url = f"/simple-videos/{slug}/{out_mp4_name}"
    return {
        "slug": slug,
        "engine": "explainroo",
        "topic": topic,
        "theme": look,
        "aspectRatio": size,
        "voice": kokoro_voice,
        "duration": render_json.get("duration") or 0,
        "width": render_json.get("width") or (1080 if size == "9:16" else 1920),
        "height": render_json.get("height") or (1920 if size == "9:16" else 1080),
        "video_url": out_url,
        "video_16x9": out_url if size == "16:9" else "",
        "video_9x16": out_url if size == "9:16" else "",
        "cover_url": cover_url,
        "srt_url": srt_url,
        "chapters_url": chapters_url,
        "chapters_text": chapters_txt,
        "srt_text": srt_txt,
        "stills": stills_urls,
        "script_md": script_md,
        "scenes_js": scenes_js,
        "video_json": video_cfg,
        "check": check_json,
        "verify": verify_json,
        "voice_info": voice_json,
        "video_review": video_review,
    }
