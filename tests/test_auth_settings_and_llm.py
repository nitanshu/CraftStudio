"""Unit & API tests for PostgreSQL health, token auth, settings diagnostics, social OAuth, and LLM guardrails."""
import os
import unittest
from unittest.mock import patch

from tests.helpers import client


class TestPostgresAuthAndDashboard(unittest.TestCase):
    def test_health_postgres(self):
        r = client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["database"], "postgresql")

    def test_token_keys_and_state_lifecycle(self):
        tok = "e2e_test_tok_1"
        h = {"X-User-Token": tok}

        self.assertEqual(client.post("/api/auth/token", json={"token": tok}).status_code, 200)
        r_k = client.post("/api/settings", headers=h, json={
            "google_ai_studio_key": "AIzaE2E1234",
            "pixabay_api_key": "pix_e2e_5678",
            "stock_api_key": "stk_e2e_9012",
            "fal_api_key": "fal_e2e_3456",
        })
        self.assertEqual(r_k.status_code, 200)
        ks = r_k.json()
        self.assertTrue(ks["has_google_ai_studio_key"] and ks["has_pixabay_key"] and ks["has_stock_key"] and ks["has_fal_key"])

        r_gap = client.post("/api/module2/select", headers=h, json={
            "context": "Kafka",
            "title": "Kafka Partitioning Deep Dive",
            "angle": "Visual producer-to-partition flow",
        })
        self.assertEqual(r_gap.status_code, 200)
        slug = r_gap.json()["slug"]
        dash1 = client.get("/api/dashboard", headers=h).json()
        self.assertTrue(any(s["slug"] == slug and s["status"] == "next_to_work_on" for s in dash1["next_to_work_on"]))

        self.assertEqual(
            client.post("/api/projects/state", headers=h, json={
                "slug": slug,
                "status": "working_on",
                "title": "Kafka Partitioning Deep Dive",
                "video_url": "/projects/system_design_best_practices_and_pitfalls/avoid_single_node_failure.mp4",
            }).status_code,
            200,
        )
        dash2 = client.get("/api/dashboard", headers=h).json()
        self.assertEqual(dash2["working_videos"][0]["slug"], slug)

        self.assertEqual(
            client.post("/api/projects/state", headers=h, json={
                "slug": slug,
                "status": "live",
                "title": "Kafka Partitioning Deep Dive",
                "video_url": "/projects/system_design_best_practices_and_pitfalls/avoid_single_node_failure.mp4",
                "youtube_url": "https://www.youtube.com/watch?v=ckaIw0NRGcQ",
            }).status_code,
            200,
        )
        dash3 = client.get("/api/dashboard", headers=h).json()
        self.assertEqual(dash3["live_videos"][0]["slug"], slug)
        self.assertEqual(dash3["spotlight"]["live"]["slug"], slug)
        self.assertEqual(dash3["spotlight"]["live"]["youtube_url"], "https://www.youtube.com/watch?v=ckaIw0NRGcQ")
        self.assertEqual(dash3["spotlight"]["hero_mode"], "live")
        self.assertEqual(dash3["spotlight"]["hero"]["slug"], slug)

        my_data = client.get("/api/my-data", headers=h).json()
        self.assertTrue(any(lv["slug"] == slug for lv in my_data["live_videos"]))

    def test_dashboard_hero_switches_from_working_to_live_on_approve(self):
        import time
        tok = f"hero_tok_{int(time.time() * 1000)}"
        h = {"X-User-Token": tok}
        self.assertEqual(
            client.post("/api/projects/state", headers=h, json={
                "slug": "active_build_slug",
                "status": "working_on",
                "title": "Active Build Video",
                "video_url": "/static/templates/obsidian_glass_blueprint_demo.mp4",
            }).status_code,
            200,
        )
        d1 = client.get("/api/dashboard", headers=h).json()
        self.assertEqual(d1["spotlight"]["hero_mode"], "working")
        self.assertEqual(d1["spotlight"]["hero"]["slug"], "active_build_slug")

        self.assertEqual(
            client.post("/api/projects/state", headers=h, json={
                "slug": "active_build_slug",
                "status": "live",
                "title": "Active Build Video",
                "video_url": "/static/templates/obsidian_glass_blueprint_demo.mp4",
            }).status_code,
            200,
        )
        d2 = client.get("/api/dashboard", headers=h).json()
        self.assertEqual(d2["spotlight"]["hero_mode"], "live")
        self.assertEqual(d2["spotlight"]["hero"]["slug"], "active_build_slug")


class TestSettingsAndSocialOAuth(unittest.TestCase):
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

    def test_social_oauth_and_dashboard_stats(self):
        h = {"X-User-Token": "e2e_test_tok_1"}
        self.assertEqual(
            client.post("/api/settings", headers=h, json={
                "youtube_client_id": "yt-client-id.apps.googleusercontent.com",
                "youtube_client_secret": "yt-secret-xyz",
                "instagram_client_id": "ig-app-123456",
                "instagram_client_secret": "ig-secret-xyz",
            }).status_code,
            200,
        )
        st = client.get("/api/social/status", headers=h).json()
        self.assertTrue(st["youtube"]["has_oauth_creds"] and st["instagram"]["has_oauth_creds"])

        yt_auth = client.get("/api/social/youtube/auth", headers=h)
        self.assertEqual(yt_auth.status_code, 200)
        self.assertIn("accounts.google.com", yt_auth.json()["auth_url"])

        ig_auth = client.get("/api/social/instagram/auth", headers=h)
        self.assertEqual(ig_auth.status_code, 200)
        self.assertIn("facebook.com", ig_auth.json()["auth_url"])

        dash = client.get("/api/dashboard", headers=h).json()
        self.assertTrue({"social_stats", "chart_series", "trending_videos"}.issubset(dash.keys()))


class TestLLMCacheAndBudget(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()

