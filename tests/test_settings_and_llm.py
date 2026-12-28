"""Specs for provider API key diagnostics, local-first routing, LLM cache, and budget cap."""
import os
import unittest
from unittest.mock import patch

from tests.helpers import client


class TestSettingsAndLLM(unittest.TestCase):
    def test_settings_diagnostics_and_local_first(self):
        tok = "e2e_diag_tok"
        h = {"X-User-Token": tok}

        r_post = client.post("/api/settings", headers=h, json={
            "google_ai_studio_key": "AIzaDiag1234",
            "fal_api_key": "fal_diag_9999",
            "local_first_mode": False,
            "enable_llm_cache": True,
            "ollama_base_url": "http://127.0.0.1:11434",
            "ollama_model": "qwen2.5:7b",
            "api_budget_cap_usd": 1.25,
        })
        self.assertEqual(r_post.status_code, 200)
        s = r_post.json()
        self.assertFalse(s["local_first_mode"])
        self.assertTrue(s["enable_llm_cache"])
        self.assertEqual(s["ollama_model"], "qwen2.5:7b")
        self.assertEqual(s["api_budget_cap_usd"], 1.25)

        r_hc = client.get("/api/settings/health-check", headers=h)
        self.assertEqual(r_hc.status_code, 200)
        hc = r_hc.json()
        self.assertGreaterEqual(hc["total_count"], 10)
        self.assertLessEqual(hc["ready_count"], hc["total_count"])
        tiers = {c["tier"] for c in hc["checks"]}
        self.assertTrue({"free_local", "free_cloud", "pro_cinema"}.issubset(tiers))
        ids = {c["id"]: c for c in hc["checks"]}
        self.assertTrue(ids["gemini"]["ready"] and ids["fal"]["ready"] and ids["postgres"]["ready"] and ids["ffmpeg_gpu"]["ready"])

        r_clear = client.post("/api/settings", headers=h, json={"local_first_mode": True, "clear_budget_cap": True})
        self.assertEqual(r_clear.status_code, 200)
        self.assertTrue(r_clear.json()["local_first_mode"])
        self.assertIsNone(r_clear.json()["api_budget_cap_usd"])

    def test_llm_cache_hit_and_zero_budget_cap(self):
        from core import llm

        tok = "e2e_llm_guard_tok"
        h = {"X-User-Token": tok}
        client.post("/api/settings", headers=h, json={
            "google_ai_studio_key": "AIzaGuardTest",
            "local_first_mode": False,
            "enable_llm_cache": True,
            "clear_budget_cap": True,
        })

        calls = {"gemini": 0}

        def fake_gemini(prompt, json_mode, key):
            calls["gemini"] += 1
            return ('{"ok": true}', "gemini-2.5-flash")

        with patch.object(llm, "_call_gemini", side_effect=fake_gemini), \
             patch.object(llm, "_call_ollama", return_value=None):
            unique_prompt = f"cache_test_prompt_{os.getpid()}"
            out1 = llm.call_llm(unique_prompt, json_mode=True, token=tok)
            out2 = llm.call_llm(unique_prompt, json_mode=True, token=tok)
            self.assertEqual(out1, '{"ok": true}')
            self.assertEqual(out2, '{"ok": true}')
            self.assertEqual(calls["gemini"], 1)

            client.post("/api/settings", headers=h, json={"api_budget_cap_usd": 0.0})
            out3 = llm.call_llm(unique_prompt + "_uncached", json_mode=True, token=tok)
            self.assertIsNone(out3)
            self.assertEqual(calls["gemini"], 1)
