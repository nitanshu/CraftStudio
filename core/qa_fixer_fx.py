"""Reusable audio/visual QA polish helpers for Module 7 Fixer (Prompt + Critic + Brand/BGM/SFX)."""
import array
import json
import math
import os
import re
import subprocess
import time
import wave
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

from core.config import EDGE_TTS, LOGO_CIRC, ffprobe_duration, synthesize_edge_tts
from core.llm import call_llm

SAMPLE_RATE = 44100


def _write_stereo_wav(path: str, samples_l: array.array, samples_r: array.array) -> None:
    """Interleave two signed-16 arrays to a stereo PCM WAV file quickly."""
    interleaved = array.array("h", [0] * (len(samples_l) * 2))
    interleaved[0::2] = samples_l
    interleaved[1::2] = samples_r
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(interleaved.tobytes())


def generate_ambient_bgm(out_wav: str, duration_sec: float, bgm_db: float = -24.0, fade_out_sec: float = 3.0) -> str:
    """Synthesize a warm, low-passed ambient dark-tech synth bed with smooth fade-out at the end."""
    chords = (
        (110.00, 164.81, 220.00, 261.63),  # Am7
        (87.31, 174.61, 220.00, 261.63),   # Fmaj7
        (130.81, 196.00, 261.63, 329.63),  # C
        (98.00, 146.83, 196.00, 246.94),   # G
    )
    bar_sec = 4.0
    dur = max(1.0, float(duration_sec))
    n_samples = int(round(dur * SAMPLE_RATE))
    fade_in = max(1, int(min(1.2, dur * 0.2) * SAMPLE_RATE))
    fade_out = max(1, int(min(fade_out_sec, dur * 0.45) * SAMPLE_RATE))
    two_pi = 2.0 * math.pi

    left = array.array("h", [0] * n_samples)
    right = array.array("h", [0] * n_samples)

    for i in range(n_samples):
        t = i / SAMPLE_RATE
        bar_pos = t / bar_sec
        c_idx = int(bar_pos) % len(chords)
        nxt_idx = (c_idx + 1) % len(chords)
        frac = bar_pos - int(bar_pos)
        xf = max(0.0, min(1.0, (frac - 0.80) / 0.20))

        cur_c = chords[c_idx]
        nxt_c = chords[nxt_idx]
        v_l = 0.0
        v_r = 0.0
        for j in range(4):
            amp = 0.14 if j == 0 else (0.09 if j == 1 else 0.055)
            lfo = 0.85 + 0.15 * math.sin(two_pi * (0.18 + j * 0.05) * t)
            s_val = (math.sin(two_pi * cur_c[j] * t + j * 0.4) * (1.0 - xf) + math.sin(two_pi * nxt_c[j] * t + j * 0.4) * xf) * amp * lfo
            pan = 0.5 + (0.12 if j % 2 == 0 else -0.12)
            v_l += s_val * (1.0 - pan * 0.35)
            v_r += s_val * (0.65 + pan * 0.35)

        pulse_phase = (t % 0.5) / 0.5
        arp = math.sin(two_pi * cur_c[(int(t / 0.5) % 3) + 1] * t) * math.exp(-pulse_phase * 5.0) * 0.04

        env = 1.0
        if i < fade_in:
            env *= i / fade_in
        if i >= n_samples - fade_out:
            env *= max(0.0, (n_samples - 1 - i) / fade_out)

        left[i] = max(-32767, min(32767, int((v_l + arp) * env * 32767.0)))
        right[i] = max(-32767, min(32767, int((v_r + arp) * env * 32767.0)))

    raw_tmp = out_wav + ".raw.wav"
    _write_stereo_wav(raw_tmp, left, right)
    try:
        db_val = max(-36.0, min(-12.0, float(bgm_db)))
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", raw_tmp,
                "-af", f"lowpass=f=950,highpass=f=55,volume={db_val:.1f}dB",
                "-ar", str(SAMPLE_RATE), "-ac", "2", "-c:a", "pcm_s16le", out_wav,
            ],
            check=True, capture_output=True, timeout=60,
        )
    finally:
        if os.path.exists(raw_tmp):
            os.remove(raw_tmp)
    return out_wav


def build_sfx_track(
    cut_times: list[float],
    duration_sec: float,
    out_wav: str,
    *,
    reveal_times: Optional[list[float]] = None,
    enable_reveal_sfx: bool = True,
) -> Optional[str]:
    """Render soft slide transition whooshes and optional subtle card-reveal pops synced to timestamps."""
    import random

    dur = max(1.0, float(duration_sec))
    n_total = int(round(dur * SAMPLE_RATE))
    clean_cues: list[float] = []
    for t in sorted(set(round(float(x), 2) for x in cut_times)):
        if 0.25 <= t <= dur - 0.6 and (not clean_cues or t - clean_cues[-1] >= 1.5):
            clean_cues.append(t)

    clean_reveals: list[float] = []
    if enable_reveal_sfx and reveal_times:
        for t in sorted(set(round(float(x), 2) for x in reveal_times)):
            if 0.15 <= t <= dur - 1.0 and all(abs(t - c) >= 0.22 for c in clean_cues) and (not clean_reveals or t - clean_reveals[-1] >= 0.28):
                clean_reveals.append(t)

    if not clean_cues and not clean_reveals:
        return None

    rng = random.Random(42)
    whoosh_len = int(0.28 * SAMPLE_RATE)
    whoosh_wave: list[int] = []
    lp_prev = 0.0
    for k in range(whoosh_len):
        u = k / max(1, whoosh_len - 1)
        env = math.sin(math.pi * u) ** 1.6
        noise = (rng.random() * 2.0 - 1.0) * 0.42
        lp_prev = lp_prev * 0.88 + noise * 0.12
        tone = math.sin(2.0 * math.pi * (180.0 + 140.0 * u) * (k / SAMPLE_RATE)) * 0.22
        sample = (lp_prev + tone) * env * 0.075
        whoosh_wave.append(max(-32767, min(32767, int(sample * 32767.0))))

    pop_len = int(0.055 * SAMPLE_RATE)
    pop_wave: list[int] = []
    for k in range(pop_len):
        t_s = k / SAMPLE_RATE
        env = math.exp(-t_s * 72.0) * min(1.0, k / (0.004 * SAMPLE_RATE))
        sig = (math.sin(2.0 * math.pi * 620.0 * t_s) * 0.65 + math.sin(2.0 * math.pi * 930.0 * t_s) * 0.35) * env * 0.036
        pop_wave.append(max(-32767, min(32767, int(sig * 32767.0))))

    buf = array.array("h", [0] * n_total)
    for t in clean_cues[:80]:
        s0 = max(0, int((t - 0.10) * SAMPLE_RATE))
        for k, v in enumerate(whoosh_wave):
            idx = s0 + k
            if idx < n_total:
                buf[idx] = max(-32767, min(32767, buf[idx] + v))

    for t in clean_reveals[:120]:
        s0 = max(0, int(t * SAMPLE_RATE))
        for k, v in enumerate(pop_wave):
            idx = s0 + k
            if idx < n_total:
                buf[idx] = max(-32767, min(32767, buf[idx] + v))

    _write_stereo_wav(out_wav, buf, buf)
    return out_wav


def synthesize_tts_clip(text: str, voice: str, out_mp3: str) -> float:
    """Synthesize a voiceover segment with Edge-TTS, sanitizing em-dashes and retrying transient closes."""
    spoken = str(text or "").replace("—", ", ").strip()
    if not spoken:
        return 0.0
    return synthesize_edge_tts(spoken, out_mp3, voice=voice or "en-US-AndrewNeural", rate="+0%", retries=4, reuse_valid=False)


def parse_timestamp_voiceover_patches(custom_prompt: str) -> list[dict]:
    """Parse explicit MM:SS-MM:SS narration replacement blocks from a pasted fixer prompt."""
    patches = []
    if not custom_prompt:
        return patches
    pattern = re.compile(
        r"(?:\*\*)?(\d{1,2}):(\d{2})\s*[–\-to]+\s*(?:(\d{1,2}):(\d{2})|(end))(?:\*\*)?\s*:?\s*[\"“]([^\"”\n]{12,500})[\"”]",
        re.IGNORECASE,
    )
    for m in pattern.finditer(custom_prompt):
        s_sec = int(m.group(1)) * 60 + int(m.group(2))
        e_sec = None if m.group(5) else (int(m.group(3)) * 60 + int(m.group(4)))
        patches.append({"start_sec": float(s_sec), "end_sec": float(e_sec) if e_sec is not None else None, "text": m.group(6).strip()})
    return patches


def detect_black_intervals(vid: str, min_dur: float = 0.35) -> list[tuple[float, float]]:
    """Return black/blank frame spans detected by FFmpeg blackdetect."""
    try:
        proc = subprocess.run(
            ["ffmpeg", "-i", vid, "-vf", f"blackdetect=d={min_dur:.2f}:pic_th=0.98", "-an", "-f", "null", "-"],
            capture_output=True, text=True, timeout=45,
        )
        spans = []
        for line in proc.stderr.splitlines():
            if "black_start:" in line and "black_end:" in line:
                ms = re.search(r"black_start:(\d+(?:\.\d+)?)", line)
                me = re.search(r"black_end:(\d+(?:\.\d+)?)", line)
                if ms and me:
                    s, e = float(ms.group(1)), float(me.group(1))
                    if e > s + 0.15:
                        spans.append((s, e))
        return spans[:12]
    except Exception:
        return []


def detect_scene_cuts(vid: str) -> list[float]:
    """Return timestamps where visual frames change meaningfully for UI SFX alignment."""
    try:
        proc = subprocess.run(
            ["ffmpeg", "-i", vid, "-vf", "select='gt(scene,0.08)',showinfo", "-an", "-f", "null", "-"],
            capture_output=True, text=True, timeout=45,
        )
        return [float(x) for x in re.findall(r"pts_time:(\d+(?:\.\d+)?)", proc.stderr)]
    except Exception:
        return []


def create_subscribe_outro_card(
    out_mp4: str,
    cta_title: str = "Subscribe to Distributed Craft",
    cta_subtitle: str = "Subscribe to Distributed Craft for more backend deep dives.",
    logo_path: Optional[str] = None,
    duration_sec: float = 4.5,
    width: int = 1920,
    height: int = 1080,
    fps: float = 30.0,
    work_dir: Optional[str] = None,
) -> str:
    """Render a crisp dark-obsidian Subscribe CTA end-screen video segment (right side kept clear)."""
    w, h = max(640, int(width)), max(360, int(height))
    png_path = os.path.join(work_dir or os.path.dirname(out_mp4), "_dc_outro_card.png")
    img = Image.new("RGB", (w, h), (7, 8, 12))
    draw = ImageDraw.Draw(img)

    # Subtle obsidian grid lines
    step = max(32, int(64 * w / 1920))
    for gx in range(0, w, step):
        draw.line([(gx, 0), (gx, h)], fill=(15, 23, 34), width=1)
    for gy in range(0, h, step):
        draw.line([(0, gy), (w, gy)], fill=(15, 23, 34), width=1)

    sx = w / 1920.0
    sy = h / 1080.0
    try:
        f_tag = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", max(14, int(22 * sy)))
        f_head = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", max(24, int(52 * sy)))
        f_sub = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", max(16, int(28 * sy)))
    except Exception:
        f_tag = f_head = f_sub = ImageFont.load_default()

    # Left/center-bottom-safe card leaving right third clear for YouTube end screen
    card_x0, card_y0 = int(160 * sx), int(300 * sy)
    card_x1, card_y1 = int(1160 * sx), int(780 * sy)
    draw.rounded_rectangle([card_x0, card_y0, card_x1, card_y1], radius=int(26 * sx), fill=(13, 22, 32), outline=(16, 185, 129), width=max(2, int(3 * sx)))

    logo_src = logo_path or (LOGO_CIRC if os.path.exists(LOGO_CIRC) else "")
    text_x = card_x0 + int(48 * sx)
    if logo_src and os.path.exists(logo_src):
        try:
            lsize = int(124 * sy)
            lim = Image.open(logo_src).convert("RGBA").resize((lsize, lsize), Image.Resampling.LANCZOS)
            img.paste(lim, (card_x0 + int(44 * sx), (card_y0 + card_y1 - lsize) // 2), lim)
            text_x = card_x0 + int(44 * sx) + lsize + int(34 * sx)
        except Exception:
            pass

    draw.text((text_x, card_y0 + int(95 * sy)), "DISTRIBUTED CRAFT  •  SUBSCRIBE", fill=(102, 252, 241), font=f_tag)
    draw.text((text_x, card_y0 + int(150 * sy)), cta_title[:48], fill=(248, 250, 252), font=f_head)
    draw.text((text_x, card_y0 + int(245 * sy)), cta_subtitle[:70], fill=(203, 213, 225), font=f_sub)
    img.save(png_path, "PNG")

    fade_st = max(0.5, float(duration_sec) - 0.8)
    subprocess.run(
        [
            "ffmpeg", "-y", "-loop", "1", "-t", f"{max(2.0, duration_sec):.2f}", "-i", png_path,
            "-r", f"{max(24.0, fps):.2f}", "-vf", f"fade=t=out:st={fade_st:.2f}:d=0.80,format=yuv420p",
            "-c:v", "libx264", "-crf", "17", "-preset", "fast", out_mp4,
        ],
        check=True, capture_output=True, timeout=60,
    )
    return out_mp4


def plan_fixer_actions(
    slug: str,
    meta: dict,
    issues: list,
    custom_prompt: str = "",
    add_bgm_sfx: Optional[bool] = None,
    add_branding: Optional[bool] = None,
    remove_blank_frames: bool = True,
    token: Optional[str] = "default",
) -> dict:
    """Resolve Critic findings + optional user custom prompt into concrete structured Fixer actions."""
    low = (custom_prompt or "").lower()
    want_bgm = bool(add_bgm_sfx) if add_bgm_sfx is not None else any(k in low for k in ("bgm", "music", "audio bed", "sfx", "swoosh", "tick", "fade"))
    want_brand = bool(add_branding) if add_branding is not None else any(k in low for k in ("distributed craft", "logo", "subscribe", "channel", "branding"))
    want_outro = ("outro" in low or "subscribe" in low or "end screen" in low) and want_brand
    vo_patches = parse_timestamp_voiceover_patches(custom_prompt)

    plan = {
        "preserve_resolution": meta.get("height", 0) >= 720,
        "normalize_audio": True,
        "trim_silence": True,
        "remove_blank_frames": bool(remove_blank_frames),
        "add_bgm_sfx": want_bgm,
        "bgm_db": -24.0,
        "add_branding": want_brand,
        "add_subscribe_outro": want_outro,
        "outro_cta_title": "Subscribe to Distributed Craft",
        "outro_cta_subtitle": "Subscribe to Distributed Craft for more backend deep dives.",
        "outro_tts_text": "Subscribe to Distributed Craft for more backend deep dives." if want_outro else "",
        "voiceover_patches": vo_patches,
        "notes": [],
    }

    if custom_prompt and custom_prompt.strip():
        llm_raw = call_llm(
            f"""Convert this video Fixer request and Critic issues into strict JSON instructions.
Video: {slug} ({meta.get('width')}x{meta.get('height')}, {meta.get('duration', 0):.1f}s)
Critic issues: {json.dumps(issues[:10])}
User prompt: {custom_prompt[:4000]}

Return strict JSON:
{{"outro_cta_title": "...", "outro_cta_subtitle": "...", "outro_tts_text": "...", "add_bgm_sfx": {json.dumps(want_bgm)}, "add_branding": {json.dumps(want_brand)}, "add_subscribe_outro": {json.dumps(want_outro)}, "notes": ["short action summary"]}}""",
            json_mode=True,
            token=token,
        )
        if llm_raw:
            try:
                parsed = json.loads(llm_raw)
                if isinstance(parsed, dict):
                    for k in ("outro_cta_title", "outro_cta_subtitle", "outro_tts_text"):
                        if parsed.get(k) and isinstance(parsed[k], str):
                            plan[k] = parsed[k].strip()
                    if isinstance(parsed.get("notes"), list):
                        plan["notes"] = [str(x) for x in parsed["notes"][:8] if x]
            except Exception:
                pass
    return plan


def apply_mp4_fixer_pipeline(
    vid: str,
    out_fixed: str,
    meta: dict,
    fix_plan: dict,
    work_dir: str,
) -> dict:
    """Apply resolution-preserving video polish, black-gap bridging, Distributed Craft branding, TTS patches, and BGM/SFX mix."""
    os.makedirs(work_dir, exist_ok=True)
    actions_applied: list[str] = []
    dur = max(0.5, float(meta.get("duration") or 0.0))
    w = int(meta.get("width") or 1280)
    h = int(meta.get("height") or 720)
    fps = float(meta.get("fps") or 30.0) or 30.0
    if fps <= 0:
        fps = 30.0

    # 1. Determine base video filter (preserve >=720p crispness; upscale <720p to 1280x720)
    vf_parts: list[str] = []
    if h < 720 or w < 1280:
        target_w, target_h = 1280, 720
        vf_parts.append("scale=1280:720:flags=lanczos")
        actions_applied.append("Upscaled to crisp 1280x720 HD")
    else:
        # Ensure even dimensions for yuv420p
        target_w = w - (w % 2)
        target_h = h - (h % 2)
        if (target_w, target_h) != (w, h):
            vf_parts.append(f"scale={target_w}:{target_h}")
        actions_applied.append(f"Preserved native {target_w}x{target_h} HD quality")

    # 2. Optional Distributed Craft bottom-right circular logo overlay
    logo_path = LOGO_CIRC if (fix_plan.get("add_branding") and os.path.exists(LOGO_CIRC)) else None
    black_spans = [sp for sp in detect_black_intervals(vid) if sp[0] > 0.25 and (sp[1] - sp[0]) <= 5.0] if fix_plan.get("remove_blank_frames") else []
    cut_times = detect_scene_cuts(vid) if fix_plan.get("add_bgm_sfx") else []

    # 3. Prepare base narration audio (extract or generate silent WAV)
    orig_wav = os.path.join(work_dir, "_fix_orig_audio.wav")
    if meta.get("has_audio"):
        subprocess.run(
            ["ffmpeg", "-y", "-i", vid, "-vn", "-ar", str(SAMPLE_RATE), "-ac", "2", "-c:a", "pcm_s16le", orig_wav],
            check=True, capture_output=True, timeout=60,
        )
    else:
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r={SAMPLE_RATE}:cl=stereo", "-t", f"{dur:.3f}", orig_wav],
            check=True, capture_output=True, timeout=30,
        )

    cur_audio = orig_wav
    # 4. Timestamp-scoped VO patches if prompt provided explicit MM:SS-MM:SS quotes
    vo_patches = fix_plan.get("voiceover_patches") or []
    if vo_patches:
        for pidx, patch in enumerate(vo_patches[:4]):
            s_sec = max(0.0, float(patch["start_sec"]))
            e_sec = float(patch["end_sec"]) if patch.get("end_sec") is not None else min(dur, s_sec + 14.0)
            if s_sec >= dur:
                continue
            mp3_p = os.path.join(work_dir, f"_fix_vo_patch_{pidx}.mp3")
            try:
                p_dur = synthesize_tts_clip(patch["text"], "en-US-AndrewNeural", mp3_p)
                if p_dur > 0.2:
                    patched_wav = os.path.join(work_dir, f"_fix_patched_{pidx}.wav")
                    win_end = min(dur, max(e_sec, s_sec + p_dur))
                    delay_ms = int(round(s_sec * 1000))
                    fc = (
                        f"[0:a]volume=enable='between(t,{s_sec:.2f},{win_end:.2f})':volume=0[base];"
                        f"[1:a]adelay={delay_ms}|{delay_ms}[rep];"
                        f"[base][rep]amix=inputs=2:duration=first:normalize=0[aout]"
                    )
                    subprocess.run(
                        ["ffmpeg", "-y", "-i", cur_audio, "-i", mp3_p, "-filter_complex", fc, "-map", "[aout]", "-ar", str(SAMPLE_RATE), "-ac", "2", patched_wav],
                        check=True, capture_output=True, timeout=60,
                    )
                    cur_audio = patched_wav
                    actions_applied.append(f"Patched voiceover segment ({int(s_sec//60):02d}:{int(s_sec%60):02d})")
            except Exception:
                continue

    # 5. Optional Blank-frame bridging + Distributed Craft bottom-right circular logo + Subscribe CTA Outro
    video_input_main = os.path.join(work_dir, "_fix_main_v.mp4")
    v_inputs = ["-i", vid]
    fc_steps: list[str] = []
    pre_vf = ",".join(vf_parts) + "," if vf_parts else ""
    cur_v_lbl = "[basev]"
    fc_steps.append(f"[0:v]{pre_vf}format=yuv420p{cur_v_lbl}")

    # Bridge any blank/black transition gaps using crisp frame immediately preceding each gap
    bridged_count = 0
    for bidx, (bs, be) in enumerate(black_spans[:4]):
        ref_t = max(0.05, bs - 0.08)
        hold_png = os.path.join(work_dir, f"_fix_hold_{bidx}.png")
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-ss", f"{ref_t:.2f}", "-i", vid, "-frames:v", "1", hold_png],
                check=True, capture_output=True, timeout=15,
            )
            if os.path.exists(hold_png) and os.path.getsize(hold_png) > 0:
                in_idx = len(v_inputs) // 2
                v_inputs.extend(["-i", hold_png])
                next_lbl = f"[vg{bidx}]"
                scale_ref = f"scale={target_w}:{target_h}," if vf_parts else ""
                fc_steps.append(f"[{in_idx}:v]{scale_ref}format=yuv420p[g{bidx}]")
                fc_steps.append(f"{cur_v_lbl}[g{bidx}]overlay=enable='between(t,{bs:.2f},{be:.2f})'{next_lbl}")
                cur_v_lbl = next_lbl
                bridged_count += 1
        except Exception:
            continue

    if bridged_count:
        actions_applied.append(f"Bridged {bridged_count} blank transition frame gap(s) cleanly")

    if logo_path:
        in_idx = len(v_inputs) // 2
        v_inputs.extend(["-i", logo_path])
        badge_px = max(28, int(38 * target_w / 1920))
        pad_x = max(16, int(26 * target_w / 1920))
        pad_y = max(14, int(22 * target_h / 1080))
        fc_steps.append(f"[{in_idx}:v]scale={badge_px}:{badge_px}[logo]")
        fc_steps.append(f"{cur_v_lbl}[logo]overlay=W-w-{pad_x}:H-h-{pad_y}:format=auto[vout]")
        actions_applied.append("Added Distributed Craft bottom-right circular logo")
    else:
        fc_steps.append(f"{cur_v_lbl}copy[vout]")

    subprocess.run(
        ["ffmpeg", "-y", *v_inputs, "-filter_complex", ";".join(fc_steps), "-map", "[vout]", "-an", "-c:v", "libx264", "-crf", "17", "-preset", "fast", video_input_main],
        check=True, capture_output=True, timeout=180,
    )

    # Append 4.5s Subscribe CTA card if requested
    final_v_src = video_input_main
    total_final_dur = dur
    if fix_plan.get("add_subscribe_outro"):
        outro_card = os.path.join(work_dir, "_fix_outro_card.mp4")
        outro_dur = 4.5
        outro_tts_mp3 = os.path.join(work_dir, "_fix_outro_tts.mp3")
        tts_text = fix_plan.get("outro_tts_text") or "Subscribe to the Distributed Craft channel for the next breakdown."
        tts_dur = 0.0
        try:
            tts_dur = synthesize_tts_clip(tts_text, "en-US-AndrewNeural", outro_tts_mp3)
            if tts_dur > 0:
                outro_dur = max(4.2, tts_dur + 1.0)
        except Exception:
            pass
        create_subscribe_outro_card(
            outro_card,
            cta_title=fix_plan.get("outro_cta_title") or "Subscribe to Distributed Craft",
            cta_subtitle=fix_plan.get("outro_cta_subtitle") or "Subscribe for the next deep dive in production systems",
            logo_path=LOGO_CIRC if os.path.exists(LOGO_CIRC) else None,
            duration_sec=outro_dur,
            width=target_w,
            height=target_h,
            fps=fps,
            work_dir=work_dir,
        )
        # Concatenate main video + outro card cleanly
        concat_txt = os.path.join(work_dir, "_fix_concat.txt")
        with open(concat_txt, "w") as cf:
            cf.write(f"file '{video_input_main}'\nfile '{outro_card}'\n")
        combined_v = os.path.join(work_dir, "_fix_combined_v.mp4")
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", combined_v],
            check=True, capture_output=True, timeout=60,
        )
        final_v_src = combined_v
        # Extend audio with outro TTS or silence
        ext_audio = os.path.join(work_dir, "_fix_ext_audio.wav")
        if tts_dur > 0 and os.path.exists(outro_tts_mp3):
            outro_pad_ms = int(round(dur * 1000)) + 250
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", cur_audio, "-i", outro_tts_mp3,
                    "-filter_complex", f"[0:a]apad=pad_dur={outro_dur:.2f}[a0];[1:a]adelay={outro_pad_ms}|{outro_pad_ms}[a1];[a0][a1]amix=inputs=2:duration=first:normalize=0[aout]",
                    "-map", "[aout]", "-t", f"{dur + outro_dur:.3f}", "-ar", str(SAMPLE_RATE), "-ac", "2", ext_audio,
                ],
                check=True, capture_output=True, timeout=60,
            )
        else:
            subprocess.run(
                ["ffmpeg", "-y", "-i", cur_audio, "-af", f"apad=pad_dur={outro_dur:.2f}", "-t", f"{dur + outro_dur:.3f}", "-ar", str(SAMPLE_RATE), "-ac", "2", ext_audio],
                check=True, capture_output=True, timeout=45,
            )
        cur_audio = ext_audio
        total_final_dur = dur + outro_dur
        actions_applied.append("Appended Distributed Craft Subscribe outro card & CTA")

    # 6. Master voiceover + optional procedural -24dB ambient BGM (3.0s fade-out) & UI SFX
    final_audio = os.path.join(work_dir, "_fix_master_audio.wav")
    if fix_plan.get("add_bgm_sfx"):
        bgm_wav = os.path.join(work_dir, "_fix_ambient_bgm.wav")
        sfx_wav = os.path.join(work_dir, "_fix_sfx_bed.wav")
        bgm_db_val = float(fix_plan.get("bgm_db", -24.0))
        generate_ambient_bgm(bgm_wav, total_final_dur, bgm_db=bgm_db_val, fade_out_sec=3.0)
        sfx_made = build_sfx_track(cut_times, total_final_dur, sfx_wav, enable_reveal_sfx=False)
        if sfx_made and os.path.exists(sfx_made):
            fc_a = "[0:a]loudnorm=I=-15:TP=-1.5:LRA=11[vo];[vo][1:a][2:a]amix=inputs=3:duration=first:normalize=0[aout]"
            subprocess.run(
                ["ffmpeg", "-y", "-i", cur_audio, "-i", bgm_wav, "-i", sfx_wav, "-filter_complex", fc_a, "-map", "[aout]", "-ar", str(SAMPLE_RATE), "-ac", "2", final_audio],
                check=True, capture_output=True, timeout=90,
            )
        else:
            fc_a = "[0:a]loudnorm=I=-15:TP=-1.5:LRA=11[vo];[vo][1:a]amix=inputs=2:duration=first:normalize=0[aout]"
            subprocess.run(
                ["ffmpeg", "-y", "-i", cur_audio, "-i", bgm_wav, "-filter_complex", fc_a, "-map", "[aout]", "-ar", str(SAMPLE_RATE), "-ac", "2", final_audio],
                check=True, capture_output=True, timeout=90,
            )
        actions_applied.append(f"Mixed {bgm_db_val:.0f} dB ambient BGM (3s fade-out) & UI transition SFX")
    else:
        af = "silenceremove=stop_periods=-1:stop_duration=2.0:stop_threshold=-35dB,loudnorm=I=-15:TP=-1.5:LRA=11" if not vo_patches else "loudnorm=I=-15:TP=-1.5:LRA=11"
        subprocess.run(
            ["ffmpeg", "-y", "-i", cur_audio, "-af", af, "-ar", str(SAMPLE_RATE), "-ac", "2", final_audio],
            check=True, capture_output=True, timeout=90,
        )
        actions_applied.append("Normalized audio to broadcast -15 LUFS & trimmed dead-air gaps")

    # 7. Mux crisp final MP4 & clean up temporary intermediate files
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", final_v_src, "-i", final_audio,
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out_fixed,
        ],
        check=True, capture_output=True, timeout=120,
    )
    for fn in os.listdir(work_dir):
        if fn.startswith("_fix_") or fn == "_dc_outro_card.png":
            try:
                os.remove(os.path.join(work_dir, fn))
            except Exception:
                pass
    return {"actions_applied": actions_applied, "duration": round(total_final_dur, 2)}
