"""Local Kokoro v1.0 TTS adapter (free, offline narration audio)."""
import os
import sys


def synthesize_kokoro(text: str, out_wav: str, voice: str = "af_heart", lang_code: str = "a") -> str:
    """Generate narration .wav using local Kokoro v1.0 weights."""
    try:
        from kokoro import KPipeline  # type: ignore
        import soundfile as sf  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "Kokoro v1.0 not installed yet. Install locally with: pip install kokoro soundfile"
        ) from exc

    pipeline = KPipeline(lang_code=lang_code)
    chunks = []
    for _, _, audio in pipeline(text, voice=voice, speed=1.0):
        chunks.append(audio)
    if not chunks:
        raise RuntimeError("Kokoro produced no audio chunks")

    import numpy as np  # type: ignore
    full = np.concatenate(chunks)
    os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
    sf.write(out_wav, full, 24000)
    return out_wav


if __name__ == "__main__":
    txt = sys.argv[1] if len(sys.argv) > 1 else "When Node 1 stops answering, Node 2 and Node 3 confirm quorum."
    out = sys.argv[2] if len(sys.argv) > 2 else "narration.wav"
    print("Saved:", synthesize_kokoro(txt, out))
