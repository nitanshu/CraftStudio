"""Local-first LLM & Multimodal Vision cascade with PostgreSQL response cache & API Credit Guard."""
import base64
import hashlib
import json
import mimetypes
import os
import urllib.request
from typing import Optional

from core.db import (
    emit_step_log,
    get_cached_llm_response,
    get_llm_usage_summary,
    get_user_keys,
    record_llm_usage,
    set_cached_llm_response,
)


def _est_tokens(text: str) -> int:
    return max(1, len(text or "") // 4)


def _est_gemini_cost(prompt: str, output: str) -> float:
    in_tok = _est_tokens(prompt)
    out_tok = _est_tokens(output)
    return round((in_tok * 0.15 + out_tok * 0.60) / 1_000_000.0, 6)


def _call_ollama(prompt: str, json_mode: bool, base_url: str, model: str) -> Optional[str]:
    try:
        payload = {"model": model, "prompt": prompt, "stream": False}
        if json_mode:
            payload["format"] = "json"
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}/api/generate",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            txt = json.loads(resp.read().decode()).get("response")
            if txt:
                return txt
    except Exception:
        pass
    return None


def _call_gemini(prompt: str, json_mode: bool, key: str) -> Optional[tuple[str, str]]:
    if not key:
        return None
    for model_id in ("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash"):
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
                txt = data["candidates"][0]["content"]["parts"][0]["text"]
                if txt:
                    return txt, model_id
        except Exception:
            continue
    return None


def call_llm(prompt: str, json_mode: bool = True, token: Optional[str] = None) -> Optional[str]:
    """Route LLM requests respecting Local-First Mode, 24h response cache, and API budget cap."""
    cfg = get_user_keys(token)
    local_first = bool(cfg.get("local_first_mode", True))
    use_cache = bool(cfg.get("enable_llm_cache", True))
    ollama_url = (cfg.get("ollama_base_url") or "http://127.0.0.1:11434").rstrip("/")
    ollama_model = cfg.get("ollama_model") or "qwen2.5:7b"
    gemini_key = cfg.get("google_ai_studio_key", "")
    cap = cfg.get("api_budget_cap_usd")

    cache_key = hashlib.sha256(f"{int(json_mode)}|{prompt}".encode("utf-8")).hexdigest()
    if use_cache:
        try:
            cached = get_cached_llm_response(cache_key)
            if cached:
                saved = _est_gemini_cost(prompt, cached)
                emit_step_log(f"Cache hit ($0) — reused saved response ({len(cached)} chars)")
                record_llm_usage(token, "cache", "cached", _est_tokens(prompt), _est_tokens(cached), saved, cached=True)
                return cached
        except Exception:
            pass

    budget_exhausted = False
    if cap is not None:
        try:
            summary = get_llm_usage_summary(token)
            if summary["total_cost_usd"] >= float(cap):
                budget_exhausted = True
                emit_step_log(f"Budget cap ${cap} reached — routing strictly to local Ollama")
        except Exception:
            pass

    order = ["ollama", "gemini"] if local_first else ["gemini", "ollama"]
    if budget_exhausted:
        order = ["ollama"]

    for provider in order:
        if provider == "ollama":
            emit_step_log(f"Calling local Ollama ({ollama_model}) at {ollama_url}...")
            txt = _call_ollama(prompt, json_mode, ollama_url, ollama_model)
            if txt:
                emit_step_log(f"Ollama ({ollama_model}) returned {len(txt)} chars")
                saved = _est_gemini_cost(prompt, txt)
                try:
                    record_llm_usage(token, "ollama", ollama_model, _est_tokens(prompt), _est_tokens(txt), saved, cached=False)
                    if use_cache:
                        set_cached_llm_response(cache_key, txt, "ollama", saved)
                except Exception:
                    pass
                return txt
            emit_step_log(f"Ollama ({ollama_model}) unavailable/empty — checking next provider...")
        elif provider == "gemini" and gemini_key:
            emit_step_log("Calling Google AI Studio (Gemini Flash cascade)...")
            res = _call_gemini(prompt, json_mode, gemini_key)
            if res:
                txt, model_id = res
                emit_step_log(f"Gemini ({model_id}) returned {len(txt)} chars")
                cost = _est_gemini_cost(prompt, txt)
                try:
                    record_llm_usage(token, "gemini", model_id, _est_tokens(prompt), _est_tokens(txt), cost, cached=False)
                    if use_cache:
                        set_cached_llm_response(cache_key, txt, "gemini", cost)
                except Exception:
                    pass
                return txt

    return None


def _detect_ollama_vision_model(base_url: str) -> Optional[str]:
    try:
        with urllib.request.urlopen(f"{base_url.rstrip('/')}/api/tags", timeout=5) as resp:
            models = json.loads(resp.read().decode()).get("models") or []
        names = [str(m.get("name") or "") for m in models]
        for pref in ("qwen2.5vl", "llama3.2-vision", "llava", "minicpm-v", "moondream"):
            for n in names:
                if pref in n.lower():
                    return n
    except Exception:
        pass
    return None


def _call_gemini_vision(prompt: str, encoded_imgs: list[tuple[str, str]], json_mode: bool, key: str) -> Optional[tuple[str, str]]:
    if not key or not encoded_imgs:
        return None
    parts: list[dict] = [{"text": prompt}]
    for mime, b64 in encoded_imgs:
        parts.append({"inlineData": {"mimeType": mime, "data": b64}})
    body: dict = {"contents": [{"parts": parts}]}
    if json_mode:
        body["generationConfig"] = {"responseMimeType": "application/json"}
    for model_id in ("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash"):
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={key}"
            req = urllib.request.Request(
                url,
                data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=75) as resp:
                data = json.loads(resp.read().decode())
                txt = data["candidates"][0]["content"]["parts"][0]["text"]
                if txt:
                    return txt, model_id
        except Exception:
            continue
    return None


def _call_ollama_vision(prompt: str, encoded_imgs: list[tuple[str, str]], json_mode: bool, base_url: str, model: str) -> Optional[str]:
    try:
        payload: dict = {
            "model": model,
            "prompt": prompt,
            "images": [b64 for _, b64 in encoded_imgs],
            "stream": False,
        }
        if json_mode:
            payload["format"] = "json"
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}/api/generate",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=90) as resp:
            txt = json.loads(resp.read().decode()).get("response")
            if txt:
                return txt
    except Exception:
        pass
    return None


def call_llm_vision(
    prompt: str,
    image_paths: list[str],
    json_mode: bool = True,
    token: Optional[str] = None,
) -> tuple[Optional[str], Optional[str]]:
    """Call multimodal vision LLM (Gemini Vision preferred, local Ollama Vision fallback).

    Returns (response_text, provider_label) or (None, None) when unavailable.
    """
    valid_paths = [p for p in (image_paths or []) if p and os.path.exists(p) and os.path.getsize(p) > 0][:5]
    if not valid_paths:
        return None, None

    encoded_imgs: list[tuple[str, str]] = []
    hasher = hashlib.sha256()
    hasher.update(f"vision|{int(json_mode)}|{prompt}".encode("utf-8"))
    for p in valid_paths:
        with open(p, "rb") as f:
            raw_bytes = f.read()
        hasher.update(raw_bytes)
        mime, _ = mimetypes.guess_type(p)
        if mime not in ("image/jpeg", "image/png", "image/webp"):
            mime = "image/jpeg" if p.lower().endswith((".jpg", ".jpeg")) else "image/png"
        encoded_imgs.append((mime, base64.b64encode(raw_bytes).decode("ascii")))
    cache_key = hasher.hexdigest()

    cfg = get_user_keys(token)
    use_cache = bool(cfg.get("enable_llm_cache", True))
    gemini_key = cfg.get("google_ai_studio_key", "")
    ollama_url = (cfg.get("ollama_base_url") or "http://127.0.0.1:11434").rstrip("/")
    cap = cfg.get("api_budget_cap_usd")

    if use_cache:
        try:
            cached = get_cached_llm_response(cache_key)
            if cached:
                saved = _est_gemini_cost(prompt, cached)
                emit_step_log(f"Vision cache hit ($0) — reused saved audit ({len(cached)} chars)")
                record_llm_usage(token, "cache", "vision_cached", _est_tokens(prompt), _est_tokens(cached), saved, cached=True)
                return cached, "Vision Cache"
        except Exception:
            pass

    budget_exhausted = False
    if cap is not None:
        try:
            summary = get_llm_usage_summary(token)
            if summary["total_cost_usd"] >= float(cap):
                budget_exhausted = True
                emit_step_log(f"Budget cap ${cap} reached — skipping paid Gemini Vision")
        except Exception:
            pass

    if gemini_key and not budget_exhausted:
        emit_step_log(f"Calling Gemini Vision with {len(encoded_imgs)} image(s)...")
        res = _call_gemini_vision(prompt, encoded_imgs, json_mode, gemini_key)
        if res:
            txt, model_id = res
            emit_step_log(f"Gemini Vision ({model_id}) returned {len(txt)} chars")
            cost = round(_est_gemini_cost(prompt, txt) + len(encoded_imgs) * 0.00015, 6)
            try:
                record_llm_usage(token, "gemini", model_id, _est_tokens(prompt), _est_tokens(txt), cost, cached=False)
                if use_cache:
                    set_cached_llm_response(cache_key, txt, f"gemini_vision:{model_id}", cost)
            except Exception:
                pass
            return txt, f"Gemini Vision ({model_id})"

    vis_model = _detect_ollama_vision_model(ollama_url)
    if vis_model:
        emit_step_log(f"Calling local Ollama Vision ({vis_model})...")
        txt = _call_ollama_vision(prompt, encoded_imgs, json_mode, ollama_url, vis_model)
        if txt:
            emit_step_log(f"Ollama Vision ({vis_model}) returned {len(txt)} chars")
            saved = _est_gemini_cost(prompt, txt)
            try:
                record_llm_usage(token, "ollama", vis_model, _est_tokens(prompt), _est_tokens(txt), saved, cached=False)
                if use_cache:
                    set_cached_llm_response(cache_key, txt, f"ollama_vision:{vis_model}", saved)
            except Exception:
                pass
            return txt, f"Ollama Vision ({vis_model})"

    return None, None
