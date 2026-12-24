"""Free-first LLM cascade: local Ollama -> User Google AI Studio API key."""
import json
import urllib.request
from typing import Optional

from core.db import get_user_keys


def call_llm(prompt: str, json_mode: bool = True, token: Optional[str] = None) -> Optional[str]:
    """Call local Ollama first ($0), falling back to user's Google AI Studio API key."""
    try:
        payload = {"model": "qwen2.5:7b", "prompt": prompt, "stream": False}
        if json_mode:
            payload["format"] = "json"
        req = urllib.request.Request(
            "http://127.0.0.1:11434/api/generate",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            txt = json.loads(resp.read().decode()).get("response")
            if txt:
                return txt
    except Exception:
        pass

    try:
        key = get_user_keys(token).get("google_ai_studio_key", "")
        if key:
            for model_id in ("gemini-2.5-flash", "gemini-3.5-flash-lite", "gemini-2.0-flash"):
                try:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={key}"
                    body = {"contents": [{"parts": [{"text": prompt}]}]}
                    if json_mode:
                        body["generationConfig"] = {"responseMimeType": "application/json"}
                    req = urllib.request.Request(
                        url,
                        data=json.dumps(body).encode(),
                        headers={"Content-Type": "application/json"},
                    )
                    with urllib.request.urlopen(req, timeout=45) as resp:
                        data = json.loads(resp.read().decode())
                        return data["candidates"][0]["content"]["parts"][0]["text"]
                except Exception:
                    continue
    except Exception:
        pass
    return None
