"""Explainroo CLI Runner & CraftStudio Integration Adapter."""
import json
import os
import shutil
import subprocess
from typing import Any, Callable, Optional

from core.cancel_registry import TaskCancelledError, get_current_task, is_cancelled, register_process, unregister_process
from core.config import SIMPLE_VIDEOS_DIR
from engines.explainroo.author import EXPLAINROO_ROOT, build_explainroo_files, build_explainroo_metadata

EXPLAINROO_BIN = os.path.join(EXPLAINROO_ROOT, "bin", "explainroo.js")

EXPLAINROO_LOOKS = ("studio", "paper", "clean", "chalk", "blueprint", "midnight", "editorial")
EXPLAINROO_FORMATS = ("narrated-explainer", "product-launch", "product-ad", "vertical-short")
EXPLAINROO_LANGUAGES = ("en", "hi", "es", "fr", "it", "pt-br", "ja", "zh")
EXPLAINROO_OUTPUT_FORMATS = ("mp4", "mov", "webm", "gif")
EXPLAINROO_VOICES_BY_LANG: dict[str, tuple[str, ...]] = {
    "en": ("af_heart", "am_michael", "am_fenrir", "af_bella", "af_nova", "bf_emma", "bm_george"),
    "hi": ("hf_alpha", "hf_beta", "hm_omega", "hm_psi"),
    "es": ("ef_dora", "em_alex", "em_santa"),
    "fr": ("ff_siwis",),
    "it": ("if_sara", "im_nicola"),
    "pt-br": ("pf_dora", "pm_alex", "pm_santa"),
    "ja": ("jf_alpha", "jf_gongitsune", "jf_nezumi", "jf_tebukuro", "jm_kumo"),
    "zh": ("zf_xiaobei", "zf_xiaoni", "zf_xiaoxiao", "zf_xiaoyi", "zm_yunjian", "zm_yunxi", "zm_yunxia", "zm_yunyang"),
}
EXPLAINROO_VOICES = EXPLAINROO_VOICES_BY_LANG["en"]


def resolve_explainroo_voice(language: str, voice: str) -> str:
    """Ensure the chosen Kokoro voice matches the target Explainroo language."""
    lang = (language or "en").strip().lower()
    allowed = EXPLAINROO_VOICES_BY_LANG.get(lang) or EXPLAINROO_VOICES_BY_LANG["en"]
    v = (voice or "").strip()
    if v in allowed:
        return v
    # Preserve male/female preference when falling back across languages
    wants_male = v.startswith(("am_", "bm_", "hm_", "em_", "im_", "pm_", "jm_", "zm_"))
    if wants_male:
        for cand in allowed:
            if len(cand) > 1 and cand[1] == "m":
                return cand
    return allowed[0]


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
    watermark: Any = False,
    custom_script_md: Optional[str] = None,
    custom_scenes_js: Optional[str] = None,
    token: Optional[str] = None,
    log_cb: Optional[Callable[[str, int], None]] = None,
    fmt: str = "narrated-explainer",
    language: str = "en",
    pace: float = 1.0,
    music: bool = True,
    captions: Any = "auto",
    output_format: str = "mp4",
    transparent: bool = False,
    export_player: bool = False,
    generate_sheet: bool = True,
    start_step: int = 1,
    step_cb: Optional[Callable[[int, str], None]] = None,
) -> dict[str, Any]:
    """Generate an independent Explainroo video inside simple_videos/<slug>/ (isolated from 8-module pipeline)."""
    def _log(msg: str, pct: int) -> None:
        if log_cb is not None:
            try:
                log_cb(msg, pct)
            except Exception:
                pass

    def _step(idx: int, label: str) -> None:
        if step_cb is not None:
            try:
                step_cb(idx, label)
            except Exception:
                pass

    if not os.path.exists(EXPLAINROO_BIN):
        raise RuntimeError(f"Explainroo CLI not found at {EXPLAINROO_BIN}")

    look = theme.strip().lower() if (theme or "").strip().lower() in EXPLAINROO_LOOKS else "studio"
    size = "9:16" if (aspect_ratio or "").strip() == "9:16" else "16:9"
    size_tag = "9x16" if size == "9:16" else "16x9"
    chosen_fmt = fmt.strip().lower() if (fmt or "").strip().lower() in EXPLAINROO_FORMATS else "narrated-explainer"
    chosen_lang = language.strip().lower() if (language or "").strip().lower() in EXPLAINROO_LANGUAGES else "en"
    kokoro_voice = resolve_explainroo_voice(chosen_lang, voice)
    render_quality = "final" if (quality or "").strip().lower() == "final" else "fast"
    chosen_pace = max(0.7, min(1.5, float(pace or 1.0)))
    chosen_out_fmt = output_format.strip().lower() if (output_format or "").strip().lower() in EXPLAINROO_OUTPUT_FORMATS else "mp4"
    use_transparent = bool(transparent and chosen_out_fmt in ("mov", "webm"))

    pdir = os.path.join(SIMPLE_VIDEOS_DIR, slug)
    er_dir = os.path.join(pdir, "explainroo_proj")
    os.makedirs(pdir, exist_ok=True)

    resume_from = max(1, int(start_step or 1))

    # 1. Initialize Explainroo project structure if format.js / video.json not present yet
    _step(1, "Init Project")
    if resume_from <= 1 or not os.path.exists(os.path.join(er_dir, "format.js")):
        if not os.path.exists(os.path.join(er_dir, "format.js")):
            if os.path.exists(er_dir):
                shutil.rmtree(er_dir, ignore_errors=True)
            _log(f"[1/6] Initializing Explainroo ({chosen_fmt} • {look} • {size} • {chosen_lang} • {kokoro_voice})...", 10)
            init_res = _run_cli([
                "init", er_dir,
                "--format", chosen_fmt,
                "--theme", look,
                "--size", size,
                "--language", chosen_lang,
                "--pace", f"{chosen_pace:.2f}",
                "--title", topic[:80],
                "--voice", kokoro_voice,
            ], timeout=60, line_cb=lambda ln: _log(f"  init: {ln}", 14))
            if init_res.returncode != 0:
                raise RuntimeError(f"explainroo init failed: {(init_res.stderr or init_res.stdout)[-400:]}")
    else:
        _log("[1/6] Reusing initialized Explainroo project...", 14)

    # 2. Write config video.json cleanly (always reflect latest language/voice/look/pace)
    wm_val: Any = False
    if isinstance(watermark, str) and watermark.strip():
        wm_val = watermark.strip()[:40]
    elif watermark is True:
        wm_val = "Distributed Craft"

    cap_val: Any = "auto"
    if captions is False or str(captions).strip().lower() in ("false", "0", "none", "off"):
        cap_val = False
    elif isinstance(captions, str) and captions.strip():
        cap_val = captions.strip()

    video_cfg = {
        "title": topic[:80],
        "theme": look,
        "size": size,
        "language": chosen_lang,
        "pace": round(chosen_pace, 2),
        "voice": kokoro_voice,
        "music": bool(music),
        "captions": cap_val,
        "watermark": wm_val,
        "defaults": "0.6",
    }
    with open(os.path.join(er_dir, "video.json"), "w") as f:
        json.dump(video_cfg, f, indent=2)

    # 3. Author or apply custom script.md + scenes.js
    _step(2, "Script & Scenes")
    script_path = os.path.join(er_dir, "script.md")
    scenes_path = os.path.join(er_dir, "scenes.js")
    if custom_script_md and custom_scenes_js:
        script_md = custom_script_md
        scenes_js = custom_scenes_js
        _log("[2/6] Applying edited script.md & scenes.js...", 24)
        with open(script_path, "w") as f:
            f.write(script_md)
        with open(scenes_path, "w") as f:
            f.write(scenes_js)
    elif resume_from > 2 and os.path.exists(script_path) and os.path.exists(scenes_path):
        script_md = open(script_path).read()
        scenes_js = open(scenes_path).read()
        _log("[2/6] Reusing existing script.md & scenes.js from checkpoint...", 28)
    else:
        _log(f"[2/6] Authoring Explainroo script.md & scenes.js for '{topic}'...", 20)
        authored = build_explainroo_files(
            topic=topic,
            content=content,
            angle=angle,
            target_seconds=target_seconds,
            token=token,
            language=chosen_lang,
        )
        script_md = authored["script_md"]
        scenes_js = authored["scenes_js"]
        with open(script_path, "w") as f:
            f.write(script_md)
        with open(scenes_path, "w") as f:
            f.write(scenes_js)

    # 4. Synthesize local Kokoro voice & Whisper word-level timing
    _step(3, "Voice & Timing")
    voice_build_dir = os.path.join(er_dir, "build", "voice")
    if resume_from > 3 and os.path.isdir(voice_build_dir) and os.listdir(voice_build_dir):
        _log("[3/6] Reusing synthesized Kokoro voice & Whisper timing from checkpoint...", 48)
        voice_json = {"resumed": True}
    else:
        _log(f"[3/6] Synthesizing Kokoro voice ({kokoro_voice}) & Whisper word timings...", 34)
        v_res = _run_cli(["voice", er_dir, "--json"], timeout=300, line_cb=lambda ln: _log(f"  voice: {ln}", 42))
        if v_res.returncode != 0:
            raise RuntimeError(f"explainroo voice failed: {(v_res.stderr or v_res.stdout)[-500:]}")
        voice_json = _parse_last_json(v_res.stdout)

    # 5. Layout, font readability & speech check before rendering frames
    _step(4, "Layout Check & Stills")
    stills_urls = []
    sheet_url = ""
    if resume_from > 4:
        _log("[4/6] Reusing pre-render check & stills from checkpoint...", 64)
        check_json = {"resumed": True}
        dest_stills = os.path.join(pdir, "explainroo_stills")
        if os.path.isdir(dest_stills):
            stills_urls = [f"/simple-videos/{slug}/explainroo_stills/{fn}" for fn in sorted(os.listdir(dest_stills)) if fn.lower().endswith((".png", ".jpg", ".jpeg"))][:8]
        cand_sh_saved = os.path.join(pdir, f"{slug}_sheet_{size_tag}.jpg")
        if os.path.exists(cand_sh_saved):
            sheet_url = f"/simple-videos/{slug}/{os.path.basename(cand_sh_saved)}"
    else:
        _log("[4/6] Running pre-render layout, overflow & speech check...", 52)
        c_res = _run_cli(["check", er_dir, "--json"], timeout=120, line_cb=lambda ln: _log(f"  check: {ln}", 56))
        check_json = _parse_last_json(c_res.stdout)
        if c_res.returncode != 0:
            errs = check_json.get("errors") or check_json
            raise RuntimeError(f"explainroo check reported layout/script errors: {str(errs)[:500]}")

        # 6. Capture key scene stills for instant review
        _log("[4/6] Capturing key scene stills...", 60)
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

        # 6b. Contact sheet (optional)
        if generate_sheet:
            sh_res = _run_cli(["sheet", er_dir, "--json"], timeout=120)
            if sh_res.returncode == 0:
                for cand_sh in (
                    os.path.join(er_dir, "out", f"sheet-{size}.jpg"),
                    os.path.join(er_dir, "out", "sheet.jpg"),
                ):
                    if os.path.exists(cand_sh):
                        dest_sh = os.path.join(pdir, f"{slug}_sheet_{size_tag}.jpg")
                        shutil.copy2(cand_sh, dest_sh)
                        sheet_url = f"/simple-videos/{slug}/{os.path.basename(dest_sh)}"
                        break

    # 7. Render final MP4/MOV/WebM/GIF + SRT + VTT + chapters + cover into CraftStudio/simple_videos/{slug}/
    _step(5, "Render Video")
    ext = chosen_out_fmt if chosen_out_fmt in ("mp4", "mov", "webm", "gif") else "mp4"
    out_mp4_name = f"{slug}_explainroo_{size_tag}.{ext}"
    out_mp4 = os.path.join(pdir, out_mp4_name)
    if resume_from > 5 and os.path.exists(out_mp4):
        _log(f"[5/6] Reusing rendered {ext.upper()} from checkpoint...", 88)
        render_json = {"duration": 0}
    else:
        _log(f"[5/6] Rendering Explainroo {size} {ext.upper()} ({render_quality} quality, Chrome + FFmpeg + Synth Music)...", 70)
        r_args = ["render", er_dir, "--format", ext, "--quality", render_quality, "--workers", "1", "--out", out_mp4, "--json"]
        if use_transparent:
            r_args.append("--transparent")
        if not watermark:
            r_args.append("--no-watermark")
        r_res = _run_cli(r_args, timeout=600, line_cb=lambda ln: _log(f"  render: {ln}", 82))
        if r_res.returncode != 0 or not os.path.exists(out_mp4):
            raise RuntimeError(f"explainroo render failed: {(r_res.stderr or r_res.stdout)[-500:]}")
        render_json = _parse_last_json(r_res.stdout)

    # Read generated extras (subtitles, chapters, cover)
    base = out_mp4.rsplit(".", 1)[0]
    srt_url = f"/simple-videos/{slug}/{os.path.basename(base)}.srt" if os.path.exists(f"{base}.srt") else ""
    vtt_url = f"/simple-videos/{slug}/{os.path.basename(base)}.vtt" if os.path.exists(f"{base}.vtt") else ""
    chapters_url = f"/simple-videos/{slug}/{os.path.basename(base)}.chapters.txt" if os.path.exists(f"{base}.chapters.txt") else ""
    cover_url = f"/simple-videos/{slug}/{os.path.basename(base)}.cover.jpg" if os.path.exists(f"{base}.cover.jpg") else ""
    chapters_txt = open(f"{base}.chapters.txt").read() if os.path.exists(f"{base}.chapters.txt") else ""
    srt_txt = open(f"{base}.srt").read() if os.path.exists(f"{base}.srt") else ""

    # 7b. Export standalone interactive Web Player if requested
    player_url = ""
    if export_player:
        player_dir = os.path.join(pdir, "player")
        exp_args = ["export", er_dir, "--out", player_dir, "--json"]
        if not watermark:
            exp_args.append("--no-watermark")
        exp_res = _run_cli(exp_args, timeout=120)
        if exp_res.returncode == 0 and os.path.exists(os.path.join(player_dir, "index.html")):
            player_url = f"/simple-videos/{slug}/player/index.html"

    # 8. Verify finished file loudness, silence, black frames & visual review frames
    _step(6, "Verify Output")
    _log("[6/6] Verifying final output loudness, frames & visual pacing...", 94)
    ver_res = _run_cli(["verify", er_dir, "--file", out_mp4, "--json"], timeout=120) if ext in ("mp4", "mov", "webm") else None
    verify_json = _parse_last_json(ver_res.stdout) if ver_res else {"ok": True}
    from core.video_reviewer import review_generated_video

    video_review = (
        review_generated_video(
            out_mp4,
            plan={"scenes": [{"id": i + 1} for i in range(max(1, script_md.count("## ")))]},
            review_dir=os.path.join(pdir, "review"),
            url_prefix=f"/simple-videos/{slug}/review",
        )
        if ext != "gif"
        else {"ok": True, "score": 100, "issues": []}
    )
    _log(
        f"Visual review: score={video_review.get('score')}/100, diversity={video_review.get('visual_diversity_pct')}%, "
        f"avg_scene={video_review.get('avg_seconds_per_scene')}s",
        98,
    )
    _log("Completed Explainroo render & verification!", 100)

    out_url = f"/simple-videos/{slug}/{out_mp4_name}"
    meta_info = build_explainroo_metadata(topic, angle=angle, target_seconds=target_seconds, script_md=script_md)
    from core.cleanup import cleanup_project_intermediates

    cleanup_project_intermediates(pdir, keep_audio_mp3=False, keep_script_files=True)
    return {
        "slug": slug,
        "engine": "explainroo",
        "format": chosen_fmt,
        "output_format": ext,
        "transparent": use_transparent,
        "language": chosen_lang,
        "pace": round(chosen_pace, 2),
        "topic": topic,
        "angle": angle,
        "target_seconds": target_seconds,
        "theme": look,
        "aspectRatio": size,
        "voice": kokoro_voice,
        "duration": render_json.get("duration") or 0,
        "width": render_json.get("width") or (1080 if size == "9:16" else 1920),
        "height": render_json.get("height") or (1920 if size == "9:16" else 1080),
        "video_url": out_url,
        "video_16x9": out_url if size == "16:9" else "",
        "video_9x16": out_url if size == "9:16" else "",
        "youtube_description": meta_info["youtube_description"],
        "scene_prompts": meta_info["scene_prompts"],
        "cover_url": cover_url,
        "srt_url": srt_url,
        "vtt_url": vtt_url,
        "chapters_url": chapters_url,
        "sheet_url": sheet_url,
        "player_url": player_url,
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


def explainroo_search_icons(query: str = "", limit: int = 40) -> list[str]:
    """Search Explainroo's 1,854 built-in Lucide vector icons."""
    lucide_path = os.path.join(EXPLAINROO_ROOT, "engine", "icons", "lucide.json")
    if not os.path.exists(lucide_path):
        return []
    try:
        with open(lucide_path) as f:
            raw = json.load(f)
        icon_map = raw.get("icons") if isinstance(raw, dict) and isinstance(raw.get("icons"), dict) else raw
        keys = sorted(icon_map.keys()) if isinstance(icon_map, dict) else []
    except Exception:
        return []
    q = (query or "").strip().lower()
    if not q:
        return keys[:limit]
    terms = [t for t in q.split() if t]
    exact = [k for k in keys if all(t in k.lower() for t in terms)]
    if exact:
        return exact[:limit]
    any_match = [k for k in keys if any(t in k.lower() for t in terms)]
    return any_match[:limit]


def explainroo_say_preview(text: str, voice: str = "af_heart", speed: float = 1.0, out_wav: str = "", language: str = "en") -> str:
    """Synthesize a quick Kokoro voice sample using `explainroo say`."""
    if not os.path.exists(EXPLAINROO_BIN):
        raise RuntimeError(f"Explainroo CLI not found at {EXPLAINROO_BIN}")
    os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
    sp = max(0.7, min(1.5, float(speed or 1.0)))
    resolved_voice = resolve_explainroo_voice(language, voice)
    default_sample = "नमस्ते! क्राफ्ट स्टूडियो के एक्सप्लेनरू मोड में आपका स्वागत है।" if language == "hi" else "Hello from Explainroo Studio!"
    res = _run_cli(["say", (text or default_sample).strip()[:240], "--voice", resolved_voice, "--speed", f"{sp:.2f}", "--out", out_wav], timeout=90)
    if res.returncode != 0 or not os.path.exists(out_wav):
        raise RuntimeError(f"explainroo say failed: {(res.stderr or res.stdout)[-300:]}")
    return out_wav


def explainroo_capture_site(slug: str, url: str, mobile: bool = False, name: str = "site") -> dict[str, Any]:
    """Capture screenshots, palette, fonts & text from a live URL into an Explainroo project."""
    if not os.path.exists(EXPLAINROO_BIN):
        raise RuntimeError(f"Explainroo CLI not found at {EXPLAINROO_BIN}")
    pdir = os.path.join(SIMPLE_VIDEOS_DIR, slug)
    er_dir = os.path.join(pdir, "explainroo_proj")
    os.makedirs(pdir, exist_ok=True)
    if not os.path.exists(os.path.join(er_dir, "video.json")):
        _run_cli(["init", er_dir, "--title", slug[:60]], timeout=45)
    args = ["capture", er_dir, url.strip(), "--name", name or "site", "--json"]
    if mobile:
        args.append("--mobile")
    res = _run_cli(args, timeout=120)
    if res.returncode != 0:
        raise RuntimeError(f"explainroo capture failed: {(res.stderr or res.stdout)[-400:]}")
    data = _parse_last_json(res.stdout)
    return {"ok": True, "slug": slug, "capture": data}


def explainroo_cut_prepare(video_path: str, language: str = "en") -> dict[str, Any]:
    """Extract spoken words & silence spans from an MP4 into <name>.cut.md via `explainroo cut`."""
    if not os.path.exists(EXPLAINROO_BIN):
        raise RuntimeError(f"Explainroo CLI not found at {EXPLAINROO_BIN}")
    if not os.path.exists(video_path):
        raise RuntimeError(f"Video file not found: {video_path}")
    args = ["cut", video_path, "--force", "--language", language or "en"]
    res = _run_cli(args, timeout=180)
    base = video_path.rsplit(".", 1)[0]
    cut_md = f"{base}.cut.md"
    if res.returncode != 0 or not os.path.exists(cut_md):
        raise RuntimeError(f"explainroo cut failed: {(res.stderr or res.stdout)[-400:]}")
    return {"ok": True, "cut_md_path": cut_md, "cut_md": open(cut_md).read()}


def explainroo_cut_apply(video_path: str, cut_md_text: str, out_mp4: str) -> dict[str, Any]:
    """Write edited .cut.md and apply jump-cuts via `explainroo cut <video> --apply`."""
    if not os.path.exists(EXPLAINROO_BIN):
        raise RuntimeError(f"Explainroo CLI not found at {EXPLAINROO_BIN}")
    if not os.path.exists(video_path):
        raise RuntimeError(f"Video file not found: {video_path}")
    base = video_path.rsplit(".", 1)[0]
    cut_md = f"{base}.cut.md"
    with open(cut_md, "w") as f:
        f.write(cut_md_text or "")
    res = _run_cli(["cut", video_path, "--apply", "--out", out_mp4], timeout=180)
    if res.returncode != 0 or not os.path.exists(out_mp4):
        raise RuntimeError(f"explainroo cut --apply failed: {(res.stderr or res.stdout)[-400:]}")
    return {"ok": True, "out_mp4": out_mp4}
