"""AI Video Reverse-Engineer & Analyzer (YouTube / Instagram URL or MP4 Upload)."""
import json
import math
import os
import re
import subprocess
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field

from core.cancel_registry import TaskCancelledError, raise_if_cancelled, run_cancellable, task_scope
from core.config import PROJECTS_DIR, YT_DLP_CMD, ffprobe_duration, slugify
from core.db import get_activities, get_user_keys, log_activity, upsert_project_state

router = APIRouter(tags=["analyzer"])


class AnalyzeUrlReq(BaseModel):
    url: str
    focus_question: str = ""


class InitiateSimilarReq(BaseModel):
    analysis_slug: str = ""
    topic: str
    angle: str = ""
    engine: str = "hyperframes"  # explainroo | hyperframes | revideo | fal_ai | inhouse_animated
    aspect_ratio: str = "16:9"
    voice: str = "en-US-AndrewNeural"
    audio_mode: str = "clone_tts"  # clone_tts | extract_original_audio | music_only | native_audio
    transcript_mode: str = "same_transcript"  # same_transcript | adapted_script
    story_mode: Optional[str] = None  # tech | kids_learning | animated_reel
    character_bible: Optional[dict] = None
    fal_model: str = "veo3/fast"
    script_text: str = ""
    scenes: list[dict] = Field(default_factory=list)
    action: str = "start_automation"  # start_automation | load_studio


def _probe_stream_details(vid: str) -> dict:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate",
            "-show_entries", "format=duration,bit_rate",
            "-of", "json", vid,
        ],
        text=True,
    )
    info = json.loads(out)
    v_s = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    a_s = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    w = int(v_s.get("width") or 0)
    h = int(v_s.get("height") or 0)
    dur = float((info.get("format") or {}).get("duration") or 0.0)

    fps = 24.0
    rate_str = str(v_s.get("r_frame_rate") or "24/1")
    if "/" in rate_str:
        try:
            num, den = [float(x) for x in rate_str.split("/", 1)]
            if den > 0:
                fps = round(num / den, 2)
        except Exception:
            pass

    ar = "16:9"
    if w and h:
        ratio = w / h
        if ratio < 0.75:
            ar = "9:16"
        elif ratio < 1.2:
            ar = "1:1"

    return {
        "width": w,
        "height": h,
        "aspect_ratio": ar,
        "fps": fps,
        "duration": round(dur, 2),
        "video_codec": v_s.get("codec_name") or "unknown",
        "has_audio": a_s is not None,
    }


def _count_scene_cuts(vid: str) -> int:
    try:
        res = subprocess.run(
            ["ffmpeg", "-i", vid, "-vf", "select='gt(scene,0.3)',showinfo", "-an", "-f", "null", "-"],
            capture_output=True, text=True, timeout=60,
        )
        return sum(1 for ln in res.stderr.splitlines() if "pts_time:" in ln)
    except Exception:
        return 0


def _extract_keyframes(vid: str, work_dir: str, slug: str, dur: float) -> tuple[list[str], list[str]]:
    pcts = [0.12, 0.35, 0.60, 0.85]
    urls, paths = [], []
    for idx, p in enumerate(pcts, 1):
        t = max(0.2, min(max(0.5, dur - 0.3), dur * p))
        out_png = os.path.join(work_dir, f"frame_{idx}.png")
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", vid, "-frames:v", "1", "-vf", "scale=720:-2", out_png],
                check=True, capture_output=True, timeout=20,
            )
            if os.path.exists(out_png):
                paths.append(out_png)
                urls.append(f"/projects/{slug}/frame_{idx}.png")
        except Exception:
            continue
    return paths, urls


def _transcribe_audio(vid: str, work_dir: str) -> str:
    wav_tmp = os.path.join(work_dir, "_audio.wav")
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", vid, "-vn", "-ar", "16000", "-ac", "1", wav_tmp],
            check=True, capture_output=True, timeout=45,
        )
        import whisper  # type: ignore
        model = whisper.load_model("tiny")
        res = model.transcribe(wav_tmp, fp16=False)
        return (res.get("text") or "").strip()
    except Exception:
        return ""
    finally:
        if os.path.exists(wav_tmp):
            os.remove(wav_tmp)


def _inspect_visual_style(frame_paths: list[str]) -> dict:
    """Measure pixel flatness, colorfulness & scene diversity so cartoons/3D aren't confused with tech diagrams."""
    if not frame_paths:
        return {"is_flat_diagram": False, "bg_uniformity": 0.0, "color_richness": 0.0, "summary": "No frames inspected"}
    try:
        from collections import Counter
        from PIL import Image

        fracs = []
        distinct_ratios = []
        sats = []
        for fp in frame_paths[:4]:
            im = Image.open(fp).convert("RGB").resize((120, 68))
            pixels = list(im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata())
            q = [(r >> 4, g >> 4, b >> 4) for r, g, b in pixels]
            cnt = Counter(q)
            top_cnt = cnt.most_common(1)[0][1]
            fracs.append(top_cnt / max(1, len(q)))
            distinct_ratios.append(len(cnt) / max(1, len(q)))

            hsv_pixels = list(im.convert("HSV").get_flattened_data() if hasattr(im, "get_flattened_data") else im.convert("HSV").getdata())
            sats.append(sum(s for _, s, _ in hsv_pixels) / (255.0 * max(1, len(hsv_pixels))))

        avg_bg = round(sum(fracs) / len(fracs), 3)
        avg_sat = round(sum(sats) / len(sats), 3)
        color_richness = round(sum(distinct_ratios) / len(distinct_ratios), 3)
        # Painterly/3D animated scenes either have low solid-canvas uniformity OR high color richness + saturation
        is_colorful_scene = avg_sat >= 0.34 and color_richness >= 0.035 and avg_bg < 0.85
        is_flat = avg_bg >= 0.72 and not is_colorful_scene
        if is_flat:
            note = (
                f"Flat solid-canvas 2D diagram explainer ({int(avg_bg * 100)}% uniform solid background across frames — matches Explainroo 2D studio style, NOT 3D WebGL cubes)"
            )
        elif is_colorful_scene or avg_bg < 0.45:
            note = (
                f"Rich colorful/illustrated scene composition ({int(avg_bg * 100)}% dominant tone, {int(avg_sat * 100)}% saturation — animated cartoon / 3D visual media)"
            )
        else:
            note = f"Rich textured/gradient/3D scene composition ({int(avg_bg * 100)}% dominant tone)"
        return {
            "is_flat_diagram": is_flat,
            "is_colorful_scene": is_colorful_scene,
            "bg_uniformity": avg_bg,
            "mean_saturation": avg_sat,
            "color_richness": color_richness,
            "summary": note,
        }
    except Exception:
        return {"is_flat_diagram": False, "bg_uniformity": 0.0, "color_richness": 0.0, "summary": "Visual measurement unavailable"}


def _clean_transcript_text(transcript: str) -> str:
    """Clean obvious Whisper-tiny ASR garbles & third-party channel newsletter plugs without losing topic content."""
    txt = re.sub(r"\s+", " ", (transcript or "").strip())
    if not txt:
        return ""
    replacements = [
        (r"\bMcAfka'?s?\b", "Kafka's"),
        (r"\bKafka power\b", "Kafka powers"),
        (r"\bhandles its message\b", "handles is a message"),
        (r"\bleader follow-?up model\b", "leader-follower model"),
        (r"\badvanced store in real[- ]time\b", "event store and real-time"),
        (r"\bby[- ]sized\b", "bite-sized"),
        (r"\bpetitions\b", "partitions"),
        (r"\bpetition\b", "partition"),
        (r"\bpractitioners\b", "partitioners"),
        (r"\bpredictions among themselves\b", "partitions among themselves"),
        (r"\bin the pandemic\b", "independently"),
        (r"\bleft up in case\b", "left off in case"),
        (r"\bthis space retention\b", "disk-based retention"),
        (r"\btransitioning to craft\b", "transitioning to KRaft"),
        (r"\bbuilding consensus mechanism\b", "built-in consensus mechanism"),
    ]
    for pat, rep in replacements:
        txt = re.sub(pat, rep, txt, flags=re.I)
    # Remove trailing promotional sponsor/channel plugs so recreated scripts don't promote another channel
    txt = re.sub(
        r"(?:If you like (?:our|a) videos?.*|"
        r"(?:Check out|Visit|Sign up|Get free)\s+[^\n]*?(?:bytebytego|bibago|newsletter|\.com)[^\n]*|"
        r"(?:Don't forget to\s+)?Subscribe\b.*)$",
        "",
        txt,
        flags=re.I,
    ).strip()
    return txt


def _call_multimodal_analyzer(
    frame_paths: list[str],
    meta: dict,
    telemetry: dict,
    transcript: str,
    focus_question: str,
    token: Optional[str],
    visual_style: Optional[dict] = None,
) -> Optional[dict]:
    keys = get_user_keys(token)
    v_note = (visual_style or {}).get("summary") or "Inspect frames directly"
    prompt = f"""You are an expert Video Reverse-Engineer, Cinematographer, Character Designer & Creative Technologist.
Analyze this video thoroughly (including its visual frames if attached, transcript, and measured telemetry).

Title: {meta.get('title', 'Uploaded Video')}
Creator/Channel: {meta.get('uploader', 'Unknown')}
Platform URL: {meta.get('url', 'Uploaded File')}
Telemetry: {json.dumps(telemetry)}
Measured Frame Style: {v_note}
Transcript ({len(transcript.split())} words):
{transcript[:3500]}

User extra focus: {focus_question or 'General breakdown of style category (2D cartoon / 3D Pixar / anime / tech diagram), characters, videography, components, and recreation stack'}

IMPORTANT HONESTY & CLASSIFICATION RULES:
- First classify `"visual_style_category"` honestly from the frames: `"2d_cartoon"`, `"3d_pixar"`, `"anime"`, `"tech_diagram"`, or `"live_action"`.
- If the frames show cartoon/Pixar/anime characters, storytelling scenes, animals, or kids entertainment, set `"is_animated_reel": true`, do NOT default to ByteByteGo tech diagrams, extract a full `"character_art_bible"` (character look, outfit, colors, lighting, camera moves, shot pacing), generate 4-6 short 5-second `"shot_prompts"`, and recommend `"fal_ai"` for character I2V.
- Clean 2D tech icons/arrows/boxes on a solid background (e.g. ByteByteGo diagrams) should set `"visual_style_category": "tech_diagram"`, `"is_animated_reel": false`, `"uses_threejs_or_3d": false`, and recommend `"explainroo"`.

Return STRICT valid JSON matching this schema:
{{
  "visual_style_category": "tech_diagram | 2d_cartoon | 3d_pixar | anime | live_action",
  "is_animated_reel": false,
  "content_summary": "2-3 sentence summary of what the video shows/teaches and why it retains viewers",
  "hook_analysis": "Exact analysis of the opening 0-3s hook and narrative structure",
  "videography_style": {{
    "camera_motion": "e.g. Smooth character follow pan / 3D orbit / Flat 2D animated canvas",
    "lighting_and_palette": "Actual colors and lighting observed",
    "caption_and_typography": "Actual typography or subtitle style observed (or none)",
    "editing_pace": "Assessment of cut frequency and WPM cadence"
  }},
  "character_art_bible": {{
    "character_name": "Main character / subject",
    "character_look": "Facial features, hair, proportions, expression",
    "outfit": "Exact clothing, colors, and props held",
    "art_style": "e.g. 2D Cel-Shaded Cartoon / 3D Pixar / Anime / Tech Vector",
    "colors": "Dominant environment & character palette",
    "lighting": "Lighting mood observed",
    "camera_moves": "Recurring camera framing & transitions",
    "shot_pacing": "Typical seconds per cut",
    "consistent_keyframe_prompt": "Single keyframe character sheet prompt for Image-to-Video lock"
  }},
  "shot_prompts": [
    {{
      "shot": 1,
      "duration_sec": 5,
      "scene_title": "OPENING SHOT",
      "motion_prompt": "5-second visual motion prompt preserving exact character appearance & camera move",
      "narration": "Optional short caption/dialogue beat"
    }}
  ],
  "visual_components": [
    "Concrete visual building blocks observed"
  ],
  "tech_stack_estimate": {{
    "confidence_note": "Inferred from rendered frames & motion (source project files are not embedded in MP4).",
    "uses_threejs_or_3d": false,
    "threejs_animation_breakdown": "Accurate description of 2D cartoon rigging vs 3D Pixar CGI vs 2D vector diagrams",
    "likely_tools": [
      {{"tool": "Adobe Animate / Blender 3D / ComfyUI Wan 2.2 / Explainroo Canvas", "reason": "Why the visuals look built with this"}}
    ]
  }},
  "recreate_in_craftstudio": {{
    "recommended_engine": "explainroo | hyperframes | revideo | fal_ai",
    "recommended_caption_style": "auto",
    "suggested_topic": "Clean topic title to build in CraftStudio",
    "suggested_angle": "Focused 1-line creative angle",
    "recreation_prompt": "Actionable 1-paragraph visual style prompt matching this video"
  }}
}}"""

    from core.llm import call_llm, call_llm_vision

    if frame_paths:
        vis_raw, _provider = call_llm_vision(prompt, frame_paths[:4], json_mode=True, token=token)
        if vis_raw:
            try:
                return json.loads(vis_raw)
            except Exception:
                pass

    raw = call_llm(prompt, json_mode=True, token=token)
    if raw:
        try:
            return json.loads(raw)
        except Exception:
            pass
    return None


def _detect_animated_character_reel(
    ai: dict,
    meta: dict,
    transcript: str,
    focus_question: str,
    visual_style: Optional[dict],
) -> tuple[bool, str]:
    """Detect whether the analyzed video is a 2D cartoon / 3D Pixar / anime animated character reel."""
    cat = str(ai.get("visual_style_category") or "").strip().lower()
    if ai.get("is_animated_reel") is True or cat in ("2d_cartoon", "3d_pixar", "anime"):
        return True, (cat if cat in ("2d_cartoon", "3d_pixar", "anime") else "2d_cartoon")
    if cat == "tech_diagram" or bool((visual_style or {}).get("is_flat_diagram")):
        return False, "tech_diagram"

    blob = " ".join([
        str(meta.get("title") or ""),
        str(meta.get("uploader") or ""),
        str(meta.get("description") or ""),
        str(focus_question or ""),
        str(ai.get("content_summary") or ""),
        str(transcript or "")[:600],
    ]).lower()
    tech_terms = ("kafka", "redis", "postgres", "kubernetes", "docker", "microservice", "system design", "database", "sql", "api", "latency")
    if any(t in blob for t in tech_terms):
        return False, "tech_diagram"

    cartoon_terms = ("2d cartoon", "cartoon", "pixar", "3d animation", "anime", "kahani", "kahaniya", "story", "toons", "baby riding", "animated reel", "animated short", "fairytale", "village story")
    if any(c in blob for c in cartoon_terms):
        if "pixar" in blob or "3d" in blob:
            return True, "3d_pixar"
        if "anime" in blob:
            return True, "anime"
        return True, "2d_cartoon"
    return False, cat or "tech_diagram"


def _extract_character_bible(ai: dict, topic: str, style_cat: str, palette: str) -> dict:
    raw = ai.get("character_art_bible") if isinstance(ai.get("character_art_bible"), dict) else {}
    vstyle = ai.get("videography_style") or {}
    art_map = {
        "2d_cartoon": "Stylized 2D Storybook Cartoon Animation",
        "3d_pixar": "3D Pixar-Style Stylized CGI Character Animation",
        "anime": "Expressive Cel-Shaded Anime Character Animation",
    }
    art_style = str(raw.get("art_style") or art_map.get(style_cat, "Stylized Animated Character Art")).strip()
    char_look = str(raw.get("character_look") or f"Expressive animated protagonist inspired by '{topic[:48]}'").strip()
    outfit = str(raw.get("outfit") or "Consistent signature outfit & accessories held cleanly across all shots").strip()
    colors = str(raw.get("colors") or palette).strip()
    lighting = str(raw.get("lighting") or "Warm storybook key light with crisp silhouette separation").strip()
    camera_moves = str(raw.get("camera_moves") or vstyle.get("camera_motion") or "Smooth follow pans, medium close-ups & establishing shots").strip()
    shot_pacing = str(raw.get("shot_pacing") or vstyle.get("editing_pace") or "5s crisp visual beats").strip()
    return {
        "character_name": str(raw.get("character_name") or topic[:32]).strip(),
        "character_look": char_look,
        "outfit": outfit,
        "art_style": art_style,
        "colors": colors,
        "lighting": lighting,
        "camera_moves": camera_moves,
        "shot_pacing": shot_pacing,
        "consistent_keyframe_prompt": str(
            raw.get("consistent_keyframe_prompt")
            or f"{art_style}, {char_look}, wearing {outfit}, {lighting}, {colors}, clean single character reference frame."
        ).strip(),
    }


def _split_transcript_into_scenes(
    transcript: str,
    topic: str,
    visual_components: list[str],
    style_prompt: str,
    palette: str,
    target_scenes: Optional[int] = None,
) -> list[dict]:
    """Segment the cleaned transcript into crisp ~10-12s beats (~26 words max per scene) so visuals never freeze."""
    clean = _clean_transcript_text(transcript)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean) if len(s.strip()) >= 8]
    if not sentences:
        count = max(4, min(8, target_scenes or 5))
        comps = visual_components or ["Isometric architecture nodes", "Glowing data packet flow", "Key metric takeaway"]
        return [
            {
                "id": i + 1,
                "clip": f"{i + 1}.mp4",
                "scene_title": (comps[i % len(comps)][:36] or f"Scene {i + 1}"),
                "key_points": [comps[i % len(comps)][:42], topic[:32]],
                "narration": f"In step {i + 1} of {topic}, notice how {comps[i % len(comps)].lower()} fits cleanly into the architecture flow.",
                "diagram_type": "Diagram Beat",
                "visual_prompt": f"Create a 10-second animated scene ({palette}): {comps[i % len(comps)]}. Style: {style_prompt[:180]}",
                "duration_sec": 10,
            }
            for i in range(count)
        ]

    # Group sentences strictly keeping each scene <= 34 words (~12-14s max per visual cut!)
    chunks: list[str] = []
    cur = ""
    for sent in sentences:
        cur_words = len(cur.split())
        sent_words = len(sent.split())
        if cur and (cur_words + sent_words > 34 or cur_words >= 24):
            chunks.append(cur.strip())
            cur = sent
        else:
            cur = f"{cur} {sent}".strip()
    if cur.strip():
        chunks.append(cur.strip())

    if target_scenes and len(chunks) < target_scenes and len(sentences) >= target_scenes:
        # Re-bucket evenly if user gave a short transcript with many short sentences
        n_scenes = min(target_scenes, len(sentences))
        chunks = ["" for _ in range(n_scenes)]
        for idx, sent in enumerate(sentences):
            bucket = min(n_scenes - 1, (idx * n_scenes) // len(sentences))
            chunks[bucket] = (chunks[bucket] + " " + sent).strip()

    chunks = chunks[:28]  # Safety cap so a 10-min reference stays bounded
    comps = visual_components or ["Core System Flow", "Active Nodes & Routing", "Verification & Result"]
    scenes = []
    for i, text in enumerate(chunks):
        words = text.split()
        dur_s = max(6, min(15, round(len(words) / 2.4 + 1.0)))
        comp = comps[i % len(comps)]
        scene_lbl = " ".join(words[:5]).rstrip(".,!?:;") or f"Scene {i + 1}"
        scenes.append({
            "id": i + 1,
            "clip": f"{i + 1}.mp4",
            "scene_title": scene_lbl[:42],
            "key_points": [comp[:42], f"Beat {i + 1}"],
            "narration": text,
            "diagram_type": comp[:32],
            "visual_prompt": (
                f"Create a {dur_s}-second technical explainer animation matching reference palette ({palette}): "
                f"illustrate '{comp}' while matching spoken beat '{scene_lbl}'. {style_prompt[:160]}"
            ),
            "duration_sec": dur_s,
        })
    return scenes


def _build_recreation_blueprint(
    ai: dict,
    meta: dict,
    telemetry: dict,
    transcript: str,
    visual_style: Optional[dict] = None,
    focus_question: str = "",
    token: Optional[str] = None,
) -> dict:
    """Enrich analysis output with honest engine routing (Explainroo / HyperFrames / Wan 2.2 / fal.ai) + Character Bible for Reels."""
    rec = dict(ai.get("recreate_in_craftstudio") or {})
    tech = ai.get("tech_stack_estimate") or {}
    vstyle = ai.get("videography_style") or {}
    comps = ai.get("visual_components") or []

    is_animated, style_cat = _detect_animated_character_reel(ai, meta, transcript, focus_question, visual_style)
    is_flat = bool((visual_style or {}).get("is_flat_diagram")) and not is_animated
    uses_3d = tech.get("uses_threejs_or_3d")
    raw_eng = str(rec.get("recommended_engine") or "").strip().lower()
    keys = get_user_keys(token)
    has_fal = bool((keys.get("fal_api_key") or "").strip())

    if is_animated:
        rec_engine = "fal_ai" if has_fal else "hyperframes"
    elif is_flat or uses_3d is False:
        rec_engine = "explainroo"
    elif raw_eng in ("explainroo", "hyperframes", "revideo", "fal_ai", "inhouse_animated"):
        rec_engine = raw_eng
    else:
        rec_engine = "hyperframes"

    ar = "9:16" if telemetry.get("aspect_ratio") == "9:16" else "16:9"
    wpm = int(telemetry.get("speaking_wpm") or 145)
    topic = rec.get("suggested_topic") or meta.get("title") or "Explainer Breakdown"
    palette = vstyle.get("lighting_and_palette") or (
        "Warm stylized animated palette with expressive character lighting"
        if is_animated
        else "Clean dark slate #18181b canvas with bright accent icons"
    )
    recreation_prompt = rec.get("recreation_prompt") or f"Animated {ar} reel on '{topic}' with synchronized motion beats."

    cleaned_transcript = _clean_transcript_text(transcript)
    character_bible = _extract_character_bible(ai, topic, style_cat, palette) if is_animated else None

    if is_animated:
        ai_shots = [s for s in (ai.get("shot_prompts") or []) if isinstance(s, dict)]
        locked_desc = (
            f"{character_bible['art_style']}. Character: {character_bible['character_look']}. "
            f"Outfit: {character_bible['outfit']}. Lighting: {character_bible['lighting']}."
        )
        if ai_shots:
            scenes = []
            for idx, sh in enumerate(ai_shots[:6], 1):
                mp = str(sh.get("motion_prompt") or f"5s animated motion shot {idx} for {topic}").strip()
                scenes.append({
                    "id": idx,
                    "clip": f"{idx}.mp4",
                    "scene_title": str(sh.get("scene_title") or f"SHOT {idx}")[:36],
                    "key_points": [character_bible["character_name"][:24], f"Shot {idx} (5s)"],
                    "narration": str(sh.get("narration") or f"Beat {idx} of {topic}.").strip(),
                    "diagram_type": style_cat,
                    "visual_prompt": f"5-second animated motion shot: {mp} Consistent reference — {locked_desc}",
                    "duration_sec": 5,
                })
        else:
            from scripts_and_prompts.script_generator import _animated_reel_fallback

            scenes = _animated_reel_fallback(topic, focus_question or style_cat, 1, char_bible_override=character_bible)["scenes"]
            for s in scenes:
                s["diagram_type"] = style_cat
        adapted_scenes = scenes[:5]
    else:
        scenes = _split_transcript_into_scenes(
            transcript=cleaned_transcript,
            topic=topic,
            visual_components=comps,
            style_prompt=recreation_prompt,
            palette=palette,
        )
        if len(cleaned_transcript.split()) > 150:
            step = max(1, len(scenes) // 6)
            adapted_scenes = [dict(scenes[i], id=idx + 1, clip=f"{idx + 1}.mp4") for idx, i in enumerate(range(0, len(scenes), step)[:6])]
        else:
            adapted_scenes = scenes

    full_script = "\n\n".join(s["narration"] for s in scenes)
    adapted_script = "\n\n".join(s["narration"] for s in adapted_scenes)
    rec_voice = "af_heart" if rec_engine == "explainroo" else "en-US-AndrewNeural"

    engine_names = {
        "explainroo": "Explainroo (Kokoro + 2D Studio Diagrams)",
        "hyperframes": "HyperFrames (HTML + GSAP)",
        "revideo": "Revideo (TS Scene2D)",
        "fal_ai": "fal.ai Cloud Video (Veo 3 / Kling / Hailuo I2V)",
        "inhouse_animated": "Fast 2.5D CPU Animator",
    }

    feasibility_summary = (
        f"Animated {style_cat.replace('_', ' ')} detected — routed to {engine_names.get(rec_engine, rec_engine)} ({ar}, "
        f"{len(scenes)}×5s shots with Character & Art-Style Bible; note: multi-character frame-accurate lip-sync requires dedicated 2D puppet rigs)."
        if is_animated
        else f"Yes — {engine_names.get(rec_engine, rec_engine)} is the closest match ({ar}, "
        f"{len(scenes)} visual beats at ~10-12s/scene; {visual_style.get('summary') if visual_style else 'clean synced diagrams & voiceover'})."
    )

    return {
        **rec,
        "can_recreate": True,
        "is_animated_reel": is_animated,
        "visual_style_category": style_cat,
        "story_mode": "animated_reel" if is_animated else "tech",
        "character_art_bible": character_bible,
        "feasibility_summary": feasibility_summary,
        "recommended_engine": rec_engine,
        "recommended_aspect_ratio": ar,
        "recommended_voice": rec_voice,
        "recommended_audio_mode": "music_only" if is_animated else "clone_tts",
        "recommended_caption_style": "auto" if rec_engine == "explainroo" else (rec.get("recommended_caption_style") or "Obsidian"),
        "recommended_audio_profile": (
            "Music-Only / Native Audio + I2V shot flow"
            if is_animated
            else f"{'Kokoro af_heart' if rec_engine == 'explainroo' else 'Edge-TTS Neural'} (~{wpm} WPM) + -14 LUFS mastering"
        ),
        "can_reuse_source_audio": bool(telemetry.get("has_audio")),
        "suggested_topic": topic,
        "suggested_angle": rec.get("suggested_angle") or f"Recreated {ar} style inspired by '{topic[:40]}'",
        "recreation_prompt": recreation_prompt,
        "full_transcript_script": full_script,
        "adapted_script": adapted_script,
        "scenes": scenes,
        "adapted_scenes": adapted_scenes,
    }


def _run_analysis(
    vid_path: str,
    work_dir: str,
    slug: str,
    meta: dict,
    focus_question: str,
    token: Optional[str],
) -> dict:
    stream = _probe_stream_details(vid_path)
    raise_if_cancelled()
    cuts = _count_scene_cuts(vid_path)
    dur = max(0.5, float(stream["duration"] or 1.0))
    avg_cut_s = round(dur / max(1, cuts), 2) if cuts > 0 else round(dur, 1)

    raise_if_cancelled()
    frame_paths, frame_urls = _extract_keyframes(vid_path, work_dir, slug, dur)
    visual_style = _inspect_visual_style(frame_paths)
    raise_if_cancelled()
    raw_transcript = _transcribe_audio(vid_path, work_dir) if stream["has_audio"] else ""
    transcript = _clean_transcript_text(raw_transcript)
    words = len(transcript.split()) if transcript else 0
    wpm = int(round((words / dur) * 60)) if words and dur > 0 else 0
    raise_if_cancelled()

    telemetry = {
        **stream,
        "scene_cuts_detected": cuts,
        "avg_seconds_per_cut": avg_cut_s,
        "word_count": words,
        "speaking_wpm": wpm,
        "flat_diagram_score": visual_style.get("bg_uniformity", 0.0),
    }

    ai = _call_multimodal_analyzer(frame_paths, meta, telemetry, transcript, focus_question, token, visual_style=visual_style)
    if not ai:
        title_clean = meta.get("title") or "Analyzed Video"
        is_flat = bool(visual_style.get("is_flat_diagram"))
        ai = {
            "content_summary": f"Analyzed {dur:.1f}s ({stream['aspect_ratio']} @ {stream['fps']}fps) video '{title_clean}' with {cuts} detected visual transitions and {words} spoken words ({wpm} WPM).",
            "hook_analysis": transcript[:180] if transcript else "No speech transcript extracted — add a Google AI Studio key in Settings for multimodal frame-by-frame Vision analysis.",
            "videography_style": {
                "camera_motion": "Flat 2D vector diagram canvas" if is_flat else ("High-cut pacing" if avg_cut_s < 4.0 else "Steady explainer pacing"),
                "lighting_and_palette": visual_style.get("summary") or "Inspect extracted keyframes above.",
                "caption_and_typography": f"{stream['width']}x{stream['height']} ({stream['aspect_ratio']})",
                "editing_pace": f"{cuts} cut(s) • avg {avg_cut_s}s per beat • {wpm} WPM narration",
            },
            "visual_components": [
                f"{stream['aspect_ratio']} ({stream['width']}x{stream['height']}) video canvas",
                "Flat 2D diagram icons & dashed flow connectors" if is_flat else f"{cuts} scene transition(s) detected via FFmpeg",
                "Audio narration track" if stream["has_audio"] else "Silent / visual-only stream",
            ],
            "tech_stack_estimate": {
                "confidence_note": "Inferred from stream telemetry & pixel structure (compiled MP4 files do not embed source JS/shader code).",
                "uses_threejs_or_3d": (False if is_flat else None),
                "threejs_animation_breakdown": (
                    "2D solid-background vector diagram animation detected (not Three.js 3D meshes). Explainroo Studio matches this aesthetic best."
                    if is_flat
                    else "Enable Gemini Vision (Google AI Studio key) to inspect extracted keyframes for 3D geometry vs 2D composition."
                ),
                "likely_tools": [
                    {"tool": "Explainroo Studio / 2D Vector Animator" if is_flat else "FFmpeg / Video Compositor", "reason": visual_style.get("summary", "")},
                ],
            },
            "recreate_in_craftstudio": {
                "recommended_engine": "explainroo" if is_flat else "hyperframes",
                "recommended_caption_style": "auto" if is_flat else "Obsidian",
                "suggested_topic": title_clean[:60],
                "suggested_angle": f"Visual {stream['aspect_ratio']} breakdown inspired by '{title_clean[:40]}'",
                "recreation_prompt": f"{'2D clean diagram studio' if is_flat else 'Dark obsidian (#07080c) 3D'} explainer on '{title_clean}' with crisp synchronized visual beats.",
            },
        }
    elif visual_style.get("is_flat_diagram"):
        # Enforce ground-truth pixel measurement so text-only Ollama doesn't misclassify flat 2D diagrams as Three.js
        tech = ai.setdefault("tech_stack_estimate", {})
        tech["uses_threejs_or_3d"] = False

    ai["recreate_in_craftstudio"] = _build_recreation_blueprint(
        ai, meta, telemetry, transcript, visual_style=visual_style, focus_question=focus_question, token=token
    )

    result = {
        "slug": slug,
        "meta": meta,
        "telemetry": telemetry,
        "keyframes": frame_urls,
        "transcript": transcript,
        "analysis": ai,
        "analyzed_at": datetime.now().isoformat(timespec="seconds"),
    }
    try:
        with open(os.path.join(work_dir, "analysis_report.json"), "w", encoding="utf-8") as rf:
            json.dump(result, rf, indent=2, default=str)
    except Exception:
        pass
    log_activity(token, "module_analyzer", "analyze_video", topic_or_context=meta.get("title") or meta.get("url") or slug, slug=slug, payload=result)
    return result


@router.post("/api/analyzer/url")
def analyze_video_url(req: AnalyzeUrlReq, x_user_token: Optional[str] = Header(default="default"), x_task_id: Optional[str] = Header(default="")):
    """Download & analyze a YouTube, Shorts, or Instagram Reel URL (frames + transcript + videography + 3D/JS stack)."""
    with task_scope(x_user_token, x_task_id, "analyzer"):
        try:
            return _analyze_video_url_impl(req, x_user_token)
        except TaskCancelledError:
            raise HTTPException(499, "Video analysis stopped by user.")


def _analyze_video_url_impl(req: AnalyzeUrlReq, x_user_token: Optional[str]):
    url = (req.url or "").strip()
    if not url or not re.match(r"^https?://", url, re.I):
        raise HTTPException(400, "Paste a valid http/https YouTube or Instagram video URL.")

    slug = f"analyzer_{datetime.now().strftime('%H%M%S')}_{slugify(url[-24:])[:16]}"
    wdir = os.path.join(PROJECTS_DIR, slug)
    os.makedirs(wdir, exist_ok=True)
    vid_out = os.path.join(wdir, "source.mp4")

    # 1. Fetch metadata
    meta = {"url": url, "title": "Video", "uploader": "", "views": None, "likes": None, "description": ""}
    try:
        m_res = run_cancellable(
            [*YT_DLP_CMD, "--dump-single-json", "--no-playlist", "--no-warnings", url],
            timeout=35,
        )
        if m_res.returncode == 0 and m_res.stdout.strip():
            mj = json.loads(m_res.stdout.strip().splitlines()[-1])
            meta.update({
                "title": mj.get("title") or "Video",
                "uploader": mj.get("uploader") or mj.get("channel") or "",
                "views": mj.get("view_count"),
                "likes": mj.get("like_count"),
                "description": (mj.get("description") or "")[:400],
            })
    except TaskCancelledError:
        raise
    except Exception:
        pass

    # 2. Download video (capped <=720p for fast local analysis)
    dl_cmd = [
        *YT_DLP_CMD, "--no-playlist", "--no-warnings",
        "-f", "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720]/b",
        "--merge-output-format", "mp4",
        "-o", vid_out,
        url,
    ]
    dl = run_cancellable(dl_cmd, timeout=120)
    if dl.returncode != 0 or not os.path.exists(vid_out):
        err_snip = (dl.stderr or dl.stdout or "")[-260:]
        raise HTTPException(
            400,
            f"Could not download video from URL (Instagram Reels sometimes require login cookies). You can upload the MP4 file directly instead. Details: {err_snip}",
        )

    return _run_analysis(vid_out, wdir, slug, meta, req.focus_question, x_user_token)


@router.post("/api/analyzer/upload")
def analyze_uploaded_video(
    file: UploadFile = File(...),
    focus_question: str = Form(""),
    x_user_token: Optional[str] = Header(default="default"),
    x_task_id: Optional[str] = Header(default=""),
):
    """Analyze an uploaded MP4 (e.g. saved Instagram Reel / YouTube clip)."""
    base = slugify(os.path.splitext(file.filename or "video")[0])
    slug = f"analyzer_{base}_{datetime.now().strftime('%H%M%S')}"
    wdir = os.path.join(PROJECTS_DIR, slug)
    os.makedirs(wdir, exist_ok=True)
    vid_out = os.path.join(wdir, "source.mp4")

    with open(vid_out, "wb") as f:
        while True:
            chunk = file.file.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)

    meta = {"url": "Uploaded MP4", "title": file.filename or slug, "uploader": "Local Upload"}
    with task_scope(x_user_token, x_task_id, "analyzer"):
        try:
            return _run_analysis(vid_out, wdir, slug, meta, focus_question, x_user_token)
        except TaskCancelledError:
            raise HTTPException(499, "Video analysis stopped by user.")


@router.get("/api/analyzer/history")
def analyzer_history(x_user_token: Optional[str] = Header(default="default")):
    """Return the last 3 distinct video analysis reports for the user token, hydrating from disk when available."""
    tok = (x_user_token or "default").strip() or "default"
    acts = get_activities(tok, limit=25, module="module_analyzer")
    items: list[dict] = []
    seen: set[str] = set()
    for a in acts:
        pl = dict(a.get("payload") or {})
        slug = (pl.get("slug") or a.get("slug") or "").strip()
        if not slug or slug in seen:
            continue
        seen.add(slug)
        report_fp = os.path.join(PROJECTS_DIR, slug, "analysis_report.json")
        if os.path.isfile(report_fp):
            try:
                with open(report_fp, encoding="utf-8") as rf:
                    disk_pl = json.load(rf)
                if isinstance(disk_pl, dict) and disk_pl.get("slug"):
                    pl = disk_pl
            except Exception:
                pass
        if not pl.get("slug"):
            pl["slug"] = slug
        if not pl.get("analyzed_at") and a.get("created_at"):
            pl["analyzed_at"] = a.get("created_at")
        items.append(pl)
        if len(items) >= 3:
            break
    return {"items": items}


@router.post("/api/analyzer/initiate")
def initiate_from_analysis(req: InitiateSimilarReq, x_user_token: Optional[str] = Header(default="default")):
    """Create a CraftStudio or Explainroo project directly from an analyzed video's script, diagrams & audio options."""
    topic = (req.topic or "").strip()
    if not topic:
        raise HTTPException(400, "Topic is required to initiate video creation.")

    tok = x_user_token or "default"
    eng = (req.engine or "hyperframes").strip().lower()
    ar = "9:16" if (req.aspect_ratio or "").strip() == "9:16" else "16:9"
    scenes = [dict(s) for s in (req.scenes or []) if isinstance(s, dict)]

    # Build clean scene list from script_text if user edited the full script box without scene items
    if not scenes:
        raw_txt = (req.script_text or "").strip() or f"Visual walkthrough of {topic}."
        scenes = _split_transcript_into_scenes(
            transcript=raw_txt,
            topic=topic,
            visual_components=["Core Architecture", "Animated Flow", "Summary Takeaway"],
            style_prompt=req.angle or "Dark obsidian 3D visual breakdown",
            palette="Dark obsidian #07080c with glowing cyan #66fcf1 & emerald #10b981",
            target_scenes=5,
        )

    full_script = (req.script_text or "").strip() or "\n\n".join(str(s.get("narration") or "").strip() for s in scenes)

    # 1. Explainroo path (completely standalone under simple_videos/)
    if eng == "explainroo":
        from engines.explainroo import build_explainroo_files
        from instant_video.service import SimpleGenerateReq, start_simple_video_run

        er_voice = req.voice if (req.voice or "").startswith(("af_", "am_", "bf_", "bm_")) else "af_heart"
        target_sec = max(35, min(180, sum(int(s.get("duration_sec") or 10) for s in scenes)))
        if req.action == "load_studio":
            built = build_explainroo_files(
                topic=topic,
                content=full_script,
                angle=req.angle,
                target_seconds=target_sec,
                token=tok,
            )
            return {
                "ok": True,
                "mode": "explainroo_load",
                "topic": topic,
                "angle": req.angle,
                "content": full_script,
                "aspect_ratio": ar,
                "voice": er_voice,
                "script_md": built["script_md"],
                "scenes_js": built["scenes_js"],
            }

        started = start_simple_video_run(
            SimpleGenerateReq(
                topic=topic,
                content=full_script,
                angle=req.angle,
                theme="studio",
                aspectRatio=ar,
                voice=er_voice,
                target_seconds=target_sec,
                quality="fast",
            ),
            x_user_token=tok,
        )
        return {"ok": True, "mode": "explainroo", **started}

    # 2. CraftStudio Multi-Engine path (hyperframes | revideo | fal_ai | inhouse_animated)
    from engines import normalize_render_engine
    from dashboard.auth_and_vault import _build_project_snapshot
    from pipeline.automation_runner import AutomateJobReq, start_background_job
    from scripts_and_prompts.retention_checker import simulate_retention_logic

    norm_eng = normalize_render_engine(eng)
    target_slug = f"{slugify(topic)}_{datetime.now().strftime('%H%M%S')}"
    pdir = os.path.join(PROJECTS_DIR, target_slug)
    os.makedirs(os.path.join(pdir, "clips"), exist_ok=True)
    os.makedirs(os.path.join(pdir, "audio"), exist_ok=True)

    norm_scenes = []
    for idx, sc in enumerate(scenes, 1):
        norm_scenes.append({
            "id": idx,
            "clip": f"{idx}.mp4",
            "scene_title": str(sc.get("scene_title") or f"Scene {idx}")[:48],
            "key_points": sc.get("key_points") or [topic[:32], f"Scene {idx}"],
            "narration": str(sc.get("narration") or "").strip() or f"Visualizing step {idx} of {topic}.",
            "visual_prompt": str(sc.get("visual_prompt") or f"Create a 10-second 3D explainer animation for {topic} scene {idx}."),
        })

    # Optional: Slice original reference video's audio cleanly per scene when audio_mode == extract_original_audio
    preserve_audio = False
    if req.audio_mode == "extract_original_audio" and req.analysis_slug:
        src_vid = os.path.join(PROJECTS_DIR, req.analysis_slug, "source.mp4")
        if os.path.exists(src_vid):
            src_dur = max(1.0, float(ffprobe_duration(src_vid) or 0.0))
            slice_dur = max(1.0, src_dur / max(1, len(norm_scenes)))
            sliced_ok = True
            for i in range(len(norm_scenes)):
                ss = round(i * slice_dur, 2)
                seg_out = os.path.join(pdir, "audio", f"seg_{i}.mp3")
                try:
                    subprocess.run(
                        ["ffmpeg", "-y", "-ss", str(ss), "-t", f"{slice_dur:.2f}", "-i", src_vid, "-vn", "-c:a", "libmp3lame", "-q:a", "4", seg_out],
                        check=True, capture_output=True, timeout=25,
                    )
                except Exception:
                    sliced_ok = False
                    break
            preserve_audio = sliced_ok and all(os.path.exists(os.path.join(pdir, "audio", f"seg_{i}.mp3")) for i in range(len(norm_scenes)))

    voice_id = req.voice if (req.voice or "").startswith("en-") else "en-US-AndrewNeural"
    eff_story_mode = (req.story_mode or ("animated_reel" if eng in ("fal_ai",) else "tech")).strip().lower()
    eff_audio_mode = "music_only" if req.audio_mode == "music_only" else ("native_audio" if req.audio_mode == "native_audio" else ("narration" if eff_story_mode != "animated_reel" else "music_only"))
    ref_frame = os.path.join(PROJECTS_DIR, req.analysis_slug, "frame_1.png") if req.analysis_slug else ""
    copied_ref = ""
    if eff_story_mode == "animated_reel" and ref_frame and os.path.exists(ref_frame):
        import shutil
        copied_ref = os.path.join(pdir, "character_ref.png")
        shutil.copy2(ref_frame, copied_ref)

    plan = {
        "slug": target_slug,
        "topic": topic,
        "context": req.angle or "Analyzed Video Recreation",
        "gap_angle": req.angle or "Recreated from Video Analyzer",
        "story_mode": eff_story_mode,
        "audio_mode": eff_audio_mode,
        "fal_model": req.fal_model or "veo3/fast",
        "character_bible": dict(req.character_bible or {}) if req.character_bible else None,
        "reference_image_path": copied_ref,
        "renderEngine": norm_eng,
        "aspectRatio": ar,
        "voice": voice_id,
        "source_analysis_slug": req.analysis_slug,
        "transcript_mode": req.transcript_mode,
        "header_title": topic.upper()[:24],
        "header_badge": f"{'ANIMATED REEL' if eff_story_mode == 'animated_reel' else 'RECREATION'}  •  {ar}",
        "scenes": norm_scenes,
        "retention": simulate_retention_logic(topic, full_script, "YouTube" if ar == "16:9" else "Reels", token=tok),
    }
    with open(os.path.join(pdir, "plan.json"), "w") as f:
        json.dump(plan, f, indent=2)

    log_activity(tok, "module3_script", "recreate_from_analyzer", topic_or_context=topic, slug=target_slug, payload=plan)
    upsert_project_state(
        tok,
        slug=target_slug,
        title=topic,
        status="working_on",
        last_module="module_analyzer",
        last_action="recreation_blueprint_initiated",
        meta={"source_analysis_slug": req.analysis_slug, "engine": norm_eng, "aspectRatio": ar, "story_mode": eff_story_mode},
    )

    if req.action == "load_studio":
        snap = _build_project_snapshot(target_slug, fallback_plan=plan)
        return {"ok": True, "mode": "studio_snapshot", "slug": target_slug, "snapshot": snap}

    job = start_background_job(
        tok,
        AutomateJobReq(
            topic=topic,
            angle=req.angle or "Video Analyzer recreation",
            target_minutes=max(1, min(5, round(len(norm_scenes) / 6.0) or 1)),
            platform="reel" if ar == "9:16" else "youtube",
            renderEngine=norm_eng,
            visual_mode=norm_eng,
            voice=voice_id,
            preseeded_slug=target_slug,
            preserve_existing_audio=preserve_audio,
            story_mode=eff_story_mode,
            audio_mode=eff_audio_mode,
            fal_model=req.fal_model or "veo3/fast",
        ),
    )
    return {
        "ok": True,
        "mode": "automation_job",
        "slug": target_slug,
        "preserve_existing_audio": preserve_audio,
        "job": job,
    }
