"""HyperFrames HTML/CSS-to-MP4 Local Render Adapter for CraftStudio."""
import json
import os
import shutil
import subprocess
import tempfile
from typing import Any, Callable, Optional

from core.cancel_registry import TaskCancelledError, run_cancellable
from core.config import EDGE_TTS, ffprobe_duration
from engines.scene_schema import build_scene_payload

ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
BUILDER_JS = os.path.join(ENGINE_DIR, "builder.mjs")
HF_BIN = os.path.join(ENGINE_DIR, "node_modules", ".bin", "hyperframes")


def build_master_voiceover_and_timing(
    audio_dir: str,
    scenes: list[dict[str, Any]],
    title: str = "Untitled Explainer",
    voice: str = "en-US-AndrewNeural",
    fps: int = 30,
    width: int = 1920,
    height: int = 1080,
    rate: str = "+0%",
    max_duration_sec: Optional[float] = None,
    lexicon_fn: Optional[Callable[[str], str]] = None,
    reuse_existing: bool = True,
) -> dict[str, Any]:
    """Synthesize per-beat Edge-TTS tracks, assemble loudnormed master WAV, and write timing.json."""
    if not scenes:
        raise ValueError("Cannot build master voiceover without scenes.")

    os.makedirs(audio_dir, exist_ok=True)
    synth: list[tuple[str, float, dict[str, Any]]] = []

    for idx, sc in enumerate(scenes):
        mp3_path = os.path.join(audio_dir, f"seg_{idx}.mp3")
        raw_text = str(sc.get("narration") or sc.get("text") or sc.get("scene_title") or sc.get("title") or "").strip()
        if not raw_text:
            raw_text = f"Scene {idx + 1}."
        spoken_text = lexicon_fn(raw_text) if lexicon_fn else raw_text
        if (not reuse_existing) or (not os.path.exists(mp3_path)) or os.path.getsize(mp3_path) == 0:
            subprocess.run(
                [EDGE_TTS, "--voice", voice, f"--rate={rate}", "--text", spoken_text, "--write-media", mp3_path],
                check=True,
                capture_output=True,
                text=True,
            )
        dur = float(ffprobe_duration(mp3_path) or 0.0)
        if dur <= 0.05:
            raise RuntimeError(f"Synthesized beat audio is empty: {mp3_path}")
        synth.append((mp3_path, dur, sc))

    raw_sum = sum(d for _, d, _ in synth)
    desired_pauses = [
        0.40 if idx == 0 else (1.50 if idx == len(synth) - 1 else 0.70)
        for idx in range(len(synth))
    ]
    lead_in = 0.25
    raw_total = lead_in + raw_sum + sum(desired_pauses)
    if max_duration_sec is not None and raw_total > float(max_duration_sec):
        max_total = float(max_duration_sec)
        scale = max(0.2, (max_total - lead_in - raw_sum) / max(0.1, sum(desired_pauses)))
        desired_pauses = [round(p * scale, 3) for p in desired_pauses]
        total_dur = min(max_total, round(lead_in + raw_sum + sum(desired_pauses), 3))
    else:
        total_dur = round(raw_total, 3)

    beat_timings = []
    delays_ms = []
    cur = 0.0
    for idx, (mp3_path, speech_dur, sc) in enumerate(synth):
        start_sec = cur
        speech_start = cur + (lead_in if idx == 0 else 0.0)
        speech_end = speech_start + speech_dur
        end_sec = total_dur if idx == len(synth) - 1 else (speech_end + desired_pauses[idx])
        delays_ms.append(int(round(speech_start * 1000)))
        beat_timings.append({
            "id": str(sc.get("id") or f"beat_{idx:02d}"),
            "index": idx,
            "title": str(sc.get("scene_title") or sc.get("title") or f"Scene {idx + 1}"),
            "text": str(sc.get("narration") or sc.get("text") or ""),
            "startSec": round(start_sec, 3),
            "speechStartSec": round(speech_start, 3),
            "speechEndSec": round(speech_end, 3),
            "endSec": round(end_sec, 3),
            "durationSec": round(end_sec - start_sec, 3),
            "speechDurationSec": round(speech_dur, 3),
            "audioFile": os.path.basename(mp3_path),
        })
        cur = end_sec

    inputs = []
    filter_parts = []
    mix_labels = []
    for idx, (mp3_path, _, _) in enumerate(synth):
        inputs.extend(["-i", mp3_path])
        d_ms = delays_ms[idx]
        filter_parts.append(
            f"[{idx}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"adelay={d_ms}|{d_ms}[a{idx}]"
        )
        mix_labels.append(f"[a{idx}]")

    mix_chain = (
        f"{''.join(mix_labels)}amix=inputs={len(synth)}:duration=longest:dropout_transition=0:normalize=0,"
        f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100,apad=whole_dur={total_dur:.3f},atrim=0:{total_dur:.3f}[out]"
    )
    filter_complex = ";".join(filter_parts + [mix_chain])

    master_wav = os.path.join(audio_dir, "master_voiceover.wav")
    subprocess.run(
        [
            "ffmpeg", "-y", *inputs,
            "-filter_complex", filter_complex,
            "-map", "[out]",
            "-c:a", "pcm_s16le", "-ar", "44100", "-ac", "2",
            master_wav,
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    actual_dur = float(ffprobe_duration(master_wav) or total_dur)
    timing = {
        "title": title,
        "totalDurationSec": round(total_dur, 3),
        "actualAudioDurationSec": round(actual_dur, 3),
        "fps": int(fps),
        "width": int(width),
        "height": int(height),
        "voice": voice,
        "masterAudioPath": master_wav,
        "beats": beat_timings,
    }
    timing_path = os.path.join(audio_dir, "timing.json")
    with open(timing_path, "w") as f:
        json.dump(timing, f, indent=2)
    return timing


def render_hyperframes_video(
    scene_spec: dict[str, Any],
    out_mp4: str,
    aspect_ratio: str = "16:9",
    fps: int = 30,
    audio_path: str = "",
    low_memory: bool = True,
    project_out_dir: Optional[str] = None,
) -> dict[str, Any]:
    """Build a HyperFrames project from generic scene JSON and render MP4 locally."""
    if not os.path.exists(HF_BIN):
        raise RuntimeError(f"HyperFrames CLI binary not found at {HF_BIN}. Run npm install in engines/hyperframes.")

    normalized = build_scene_payload(scene_spec, aspect_ratio=aspect_ratio, fps=fps, audio_path=audio_path)
    out_abs = os.path.abspath(out_mp4)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)

    env = os.environ.copy()
    env["HYPERFRAMES_NO_TELEMETRY"] = "1"
    env.setdefault("NO_COLOR", "1")

    with tempfile.TemporaryDirectory(prefix="hf_build_") as work_dir:
        spec_path = os.path.join(work_dir, "scene.json")
        proj_dir = os.path.abspath(project_out_dir) if project_out_dir else os.path.join(work_dir, "proj")
        if project_out_dir:
            shutil.rmtree(proj_dir, ignore_errors=True)
            os.makedirs(proj_dir, exist_ok=True)
        raw_out = os.path.join(work_dir, "raw.mp4")

        # If audio_path is mp3/m4a, normalize to wav so HyperFrames audio mixer works cleanly
        if normalized.get("audioPath") and os.path.exists(normalized["audioPath"]):
            wav_tmp = os.path.join(work_dir, "input_audio.wav")
            subprocess.run(
                ["ffmpeg", "-y", "-i", normalized["audioPath"], "-ar", "44100", "-ac", "2", wav_tmp],
                check=True, capture_output=True, text=True,
            )
            normalized["audioPath"] = wav_tmp

        with open(spec_path, "w") as f:
            json.dump(normalized, f, indent=2)

        subprocess.run(
            ["node", BUILDER_JS, "--input", spec_path, "--project-dir", proj_dir],
            check=True, capture_output=True, text=True, env=env,
        )

        render_cmd = [
            HF_BIN, "render",
            "--fps", str(normalized["fps"]),
            "--output", raw_out,
        ]
        if low_memory:
            render_cmd.append("--low-memory-mode")
        render_cmd.append(proj_dir)

        proc = run_cancellable(render_cmd, env=env, timeout=900)
        if proc.returncode != 0 or not os.path.exists(raw_out):
            tail = (proc.stderr or proc.stdout or "")[-500:]
            raise RuntimeError(f"HyperFrames render failed: {tail}")

        shutil.copy2(raw_out, out_abs)

    return {
        "engine": "hyperframes",
        "output": out_abs,
        "width": normalized["width"],
        "height": normalized["height"],
        "aspectRatio": normalized["aspectRatio"],
        "durationSec": normalized["durationSec"],
        "fps": normalized["fps"],
    }
