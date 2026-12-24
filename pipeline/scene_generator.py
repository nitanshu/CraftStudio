"""Local Scene JSON Generator: reads inputs/*.md and outputs scene.json via Gemini text/JSON or Ollama."""
import json
import os
import sys
import urllib.request

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_env(path: str) -> dict:
    env = dict(os.environ)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env.setdefault(k.strip(), v.strip())
    return env


def generate_scene_json(notes_path: str, out_json: str) -> dict:
    env = load_env(os.path.join(BASE_DIR, ".env"))
    with open(notes_path, encoding="utf-8") as f:
        notes = f.read()

    prompt = f"""Convert these verified technical notes into a Remotion Three.js scene.json.
ZERO-HALLUCINATION RULE: Only use exact node IDs, slot ranges, and metrics present in the notes.
Return strict JSON matching keys: meta, nodes, beams, shields, hudStages, captions, camera.

Notes:
{notes}"""

    backend = env.get("LLM_BACKEND", "gemini").lower()
    raw = None
    if backend == "ollama":
        payload = {"model": env.get("OLLAMA_MODEL", "qwen2.5:7b"), "prompt": prompt, "format": "json", "stream": False}
        req = urllib.request.Request(env.get("OLLAMA_URL", "http://127.0.0.1:11434/api/generate"), data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = json.loads(r.read().decode()).get("response")
    else:
        key = env.get("GEMINI_API_KEY", "")
        if not key or key.startswith("your_"):
            raise RuntimeError("Set GEMINI_API_KEY in CraftStudio/.env (or set LLM_BACKEND=ollama).")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={key}"
        body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}}
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = json.loads(r.read().decode())["candidates"][0]["content"]["parts"][0]["text"]

    data = json.loads(raw)
    os.makedirs(os.path.dirname(os.path.abspath(out_json)), exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return data


if __name__ == "__main__":
    notes_in = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE_DIR, "inputs", "redis_cluster_notes.md")
    json_out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(BASE_DIR, "engines", "remotion", "src", "sample", "scene.json")
    generate_scene_json(notes_in, json_out)
    print(f"Wrote {json_out}")
