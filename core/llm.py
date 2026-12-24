"""Local-first LLM cascade with PostgreSQL response cache & API Credit Guard."""
import hashlib
import json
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
