"""End-to-end validation suite for CraftStudio PostgreSQL state machine, APIs, and retention."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from app import app

client = TestClient(app)


def test_health_postgres():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["database"] == "postgresql"


def test_token_keys_and_state_lifecycle():
    tok = "e2e_test_tok_1"
    h = {"X-User-Token": tok}

    # 1. Enter with token & save multi-provider keys
    assert client.post("/api/auth/token", json={"token": tok}).status_code == 200
    r_k = client.post("/api/settings", headers=h, json={
        "google_ai_studio_key": "AIzaE2E1234",
        "pixabay_api_key": "pix_e2e_5678",
        "stock_api_key": "stk_e2e_9012",
        "fal_api_key": "fal_e2e_3456",
    })
    assert r_k.status_code == 200
    ks = r_k.json()
    assert ks["has_google_ai_studio_key"] and ks["has_pixabay_key"] and ks["has_stock_key"] and ks["has_fal_key"]

    # 2. Content gap selection -> state = next_to_work_on
    r_gap = client.post("/api/module2/select", headers=h, json={
        "context": "Kafka",
        "title": "Kafka Partitioning Deep Dive",
        "angle": "Visual producer-to-partition flow",
    })
    assert r_gap.status_code == 200
    slug = r_gap.json()["slug"]
    dash1 = client.get("/api/dashboard", headers=h).json()
    assert any(s["slug"] == slug and s["status"] == "next_to_work_on" for s in dash1["next_to_work_on"])

    # 3. Promote to working_on -> then live -> verify newest live sits on TOP!
    assert client.post("/api/projects/state", headers=h, json={
        "slug": slug, "status": "working_on", "title": "Kafka Partitioning Deep Dive",
        "video_url": "/projects/system_design_best_practices_and_pitfalls/avoid_single_node_failure.mp4",
    }).status_code == 200
    dash2 = client.get("/api/dashboard", headers=h).json()
    assert dash2["working_videos"][0]["slug"] == slug

    assert client.post("/api/projects/state", headers=h, json={
        "slug": slug, "status": "live", "title": "Kafka Partitioning Deep Dive",
        "video_url": "/projects/system_design_best_practices_and_pitfalls/avoid_single_node_failure.mp4",
    }).status_code == 200
    dash3 = client.get("/api/dashboard", headers=h).json()
    assert dash3["live_videos"][0]["slug"] == slug
    assert dash3["spotlight"]["live"]["slug"] == slug

    # 4. Retention Simulator + Auto-Fix
    r_ret = client.post("/api/retention/simulate", headers=h, json={
        "topic": "Kafka Partitioning",
        "script_text": "Hey guys, today we are going to talk about Kafka.",
    })
    assert r_ret.status_code == 200 and 0 <= r_ret.json()["overall_retention_score"] <= 100
