"""Specs for token auth, dashboard state lifecycle, spotlight modes, and social OAuth."""
import time
import unittest

from tests.helpers import client


class TestDashboardAndAuth(unittest.TestCase):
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

    def test_youtube_sync_fetches_latest_upload_and_promotes_to_latest_live(self):
        from unittest.mock import patch
        from core.db import upsert_social_connection

        tok = f"yt_sync_tok_{int(time.time() * 1000)}"
        h = {"X-User-Token": tok}
        client.post("/api/auth/token", json={"token": tok})
        upsert_social_connection(
            tok,
            "youtube",
            account_name="Distributed Craft",
            access_token="fake_access_token",
            refresh_token="fake_refresh_token",
            stats={"subscribers": 100, "views": 500, "total_videos": 5, "recent_videos": []},
        )
        # Seed an older working_on project so we prove Sync YouTube promotes the latest upload to Latest Live
        client.post(
            "/api/projects/state",
            headers=h,
            json={"slug": "older_working_draft", "status": "working_on", "title": "Older WIP", "video_url": "/static/templates/obsidian_glass_blueprint_demo.mp4"},
        )

        mock_stats = (
            "Distributed Craft",
            {
                "views": 1200,
                "subscribers": 250,
                "total_videos": 7,
                "channel_handle": "@DistributedCraft",
                "avatar_url": "",
                "recent_videos": [
                    {
                        "id": "latestVid999",
                        "title": "Newest Uploaded Distributed Lock Architecture",
                        "thumbnail": "",
                        "published_at": "2026-12-29",
                        "published_at_full": "2026-12-29T14:00:00Z",
                        "views": 42,
                        "likes": 10,
                        "comments": 2,
                        "url": "https://www.youtube.com/watch?v=latestVid999",
                    },
                    {
                        "id": "olderVid111",
                        "title": "Older Uploaded Video",
                        "thumbnail": "",
                        "published_at": "2026-12-20",
                        "published_at_full": "2026-12-20T10:00:00Z",
                        "views": 500,
                        "likes": 30,
                        "comments": 4,
                        "url": "https://www.youtube.com/watch?v=olderVid111",
                    },
                ],
            },
        )
        with patch("packaging_and_publish.social_oauth._fetch_youtube_stats", return_value=mock_stats):
            res = client.post("/api/social/refresh", headers=h)
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertIn("youtube", body["refreshed"])
        self.assertEqual(body["latest_video"]["id"], "latestVid999")

        dash = client.get("/api/dashboard", headers=h).json()
        self.assertEqual(dash["spotlight"]["hero_mode"], "live")
        self.assertEqual(dash["spotlight"]["hero"]["title"], "Newest Uploaded Distributed Lock Architecture")
        self.assertEqual(dash["spotlight"]["hero"]["youtube_url"], "https://www.youtube.com/watch?v=latestVid999")
        self.assertEqual(dash["live_videos"][0]["title"], "Newest Uploaded Distributed Lock Architecture")

    def test_youtube_sync_recovers_after_token_refresh(self):
        from datetime import datetime, timezone
        from unittest.mock import patch
        from core.db import upsert_social_connection

        tok = f"yt_refresh_ok_{int(time.time() * 1000)}"
        h = {"X-User-Token": tok}
        client.post("/api/auth/token", json={"token": tok})
        upsert_social_connection(
            tok,
            "youtube",
            account_name="Distributed Craft",
            access_token="expired_token",
            refresh_token="valid_refresh_token",
            stats={"subscribers": 10, "views": 100, "total_videos": 2, "recent_videos": []},
        )
        fresh_stats = (
            "Distributed Craft",
            {
                "views": 250,
                "subscribers": 25,
                "total_videos": 3,
                "channel_handle": "@DistributedCraft",
                "avatar_url": "",
                "recent_videos": [],
            },
        )
        exp = datetime(2026, 12, 31, 0, 0, tzinfo=timezone.utc)
        with patch(
            "packaging_and_publish.social_oauth._fetch_youtube_stats",
            side_effect=[RuntimeError("401 Unauthorized"), fresh_stats],
        ) as mock_fetch, patch(
            "packaging_and_publish.social_oauth._refresh_google_access_token_detailed",
            return_value=("fresh_access_token", exp, ""),
        ) as mock_refresh:
            res = client.post("/api/social/refresh", headers=h)
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertIn("youtube", body["refreshed"])
        self.assertEqual(body["youtube"]["subscribers"], 25)
        self.assertEqual(body["youtube"]["total_videos"], 3)
        self.assertEqual(mock_fetch.call_count, 2)
        mock_refresh.assert_called_once()

    def test_youtube_sync_returns_401_on_invalid_grant(self):
        from unittest.mock import patch
        from core.db import upsert_social_connection

        tok = f"yt_refresh_401_{int(time.time() * 1000)}"
        h = {"X-User-Token": tok}
        client.post("/api/auth/token", json={"token": tok})
        upsert_social_connection(
            tok,
            "youtube",
            account_name="Distributed Craft",
            access_token="expired_token",
            refresh_token="revoked_refresh_token",
            stats={"subscribers": 10, "views": 100, "total_videos": 2, "recent_videos": []},
        )
        with patch(
            "packaging_and_publish.social_oauth._fetch_youtube_stats",
            side_effect=RuntimeError("401 Unauthorized"),
        ), patch(
            "packaging_and_publish.social_oauth._refresh_google_access_token_detailed",
            return_value=(None, None, "invalid_grant: Token has been expired or revoked."),
        ):
            res = client.post("/api/social/refresh", headers=h)
        self.assertEqual(res.status_code, 401, res.text)
        self.assertIn("reconnect YouTube", res.json()["detail"])
