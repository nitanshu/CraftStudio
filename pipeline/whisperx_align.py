"""Local WhisperX / faster-whisper adapter for word-level timestamps.json -> scene.json captions."""
import json
import os
import sys


def align_audio_to_timestamps(audio_path: str, out_timestamps_json: str, model_size: str = "small", device: str = "cpu") -> list:
    """Extract word-level timestamps from a .wav/.mp3 (Kokoro or user-recorded drop-in)."""
    words_out = []
    try:
        from faster_whisper import WhisperModel  # type: ignore
        model = WhisperModel(model_size, device=device, compute_type="int8")
        segments, _ = model.transcribe(audio_path, word_timestamps=True)
        for seg in segments:
            for w in getattr(seg, "words", []) or []:
                words_out.append({
                    "word": w.word.strip(),
                    "startSec": round(float(w.start), 3),
                    "endSec": round(float(w.end), 3),
                })
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper / whisperx not installed yet. Install with: pip install faster-whisper"
        ) from exc

    os.makedirs(os.path.dirname(os.path.abspath(out_timestamps_json)), exist_ok=True)
    with open(out_timestamps_json, "w", encoding="utf-8") as f:
        json.dump(words_out, f, indent=2)
    return words_out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python whisperx_align.py <audio.wav|mp3> [timestamps.json]")
        sys.exit(1)
    audio_in = sys.argv[1]
    out_json = sys.argv[2] if len(sys.argv) > 2 else "timestamps.json"
    print(f"Aligned {len(align_audio_to_timestamps(audio_in, out_json))} words -> {out_json}")
