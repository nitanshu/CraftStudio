"""Unit & API tests for Module 3 (Script Synthesis, 10s Visual Prompts, URL Ingest & Retention)."""
import json
import os
import shutil
import unittest
from unittest.mock import patch

from core.config import PROJECTS_DIR
from tests.helpers import client, make_test_mp3, unique_slug


class TestModule3ScriptAndPrompts(unittest.TestCase):
    def test_script_and_prompt_generation_deterministic_and_llm(self):
        slugs_to_clean = []
        try:
            # 1. LLM JSON synthesis produces 6 dark-obsidian 10s visual prompts for 1-minute target
            mock_6_plan = {
                "header_title": "WRITE CACHE",
                "header_badge": "CACHING • 1M",
                "youtube_title": "Write-Through vs Write-Back Cache",
                "youtube_description": "Write-through vs write-back durability trade-offs.",
                "scenes": [
                    {
                        "id": i,
                        "clip": f"{i}.mp4",
                        "scene_title": f"CACHE STRATEGY {i}",
                        "key_points": [f"Cache Rule {i}", f"Beat {i}"],
                        "narration": f"Scene {i} compares synchronous cache commits against buffered asynchronous flush paths.",
                        "visual_prompt": f"Create a 10-second 16:9 diagram (#07080c) for Beat {i}. Voiceover (10s): \"Beat {i}\"",
                    }
                    for i in range(1, 7)
                ],
            }
            with patch("scripts_and_prompts.script_generator.call_llm", return_value=json.dumps(mock_6_plan)):
                r = client.post("/api/module3/script", headers={"X-User-Token": "test_m3_tok"}, json={
                    "context": "Caching",
                    "topic": "Write-Through vs Write-Back",
                    "gap_angle": "Latency trade-offs under node crash",
                    "target_minutes": 1,
                })
            self.assertEqual(r.status_code, 200, r.text)
            plan = r.json()
            slugs_to_clean.append(plan["slug"])
            self.assertEqual(len(plan["scenes"]), 6)
            self.assertIn("#07080c", plan["scenes"][0]["visual_prompt"])
            self.assertIn("Voiceover (10s):", plan["scenes"][0]["visual_prompt"])
            self.assertIn("overall_retention_score", plan["retention"])

            # 2. LLM JSON synthesis overrides scene narration and visual prompts cleanly
            mock_llm_plan = {
                "header_title": "WRITE CACHE",
                "header_badge": "SYSTEM DESIGN",
                "youtube_title": "Write-Through vs Write-Back Cache",
                "youtube_description": "Hook",
                "youtube_tags": "cache,system design",
                "instagram_caption": "Cache tips @distributedcraft",
                "scenes": [
                    {
                        "id": i,
                        "clip": f"{i}.mp4",
                        "scene_title": f"Cache Beat {i}",
                        "key_points": [f"Point {i}A", f"Point {i}B"],
                        "narration": f"Scene {i} explains synchronous cache persistence cleanly across distributed primaries.",
                        "visual_prompt": f"Create a 10-second 16:9 3D isometric animation (#07080c) showing Beat {i}.",
                    }
                    for i in range(1, 6)
                ],
            }
            with patch("scripts_and_prompts.script_generator.call_llm", return_value=json.dumps(mock_llm_plan)):
                r2 = client.post("/api/module3/script", headers={"X-User-Token": "test_m3_tok"}, json={
                    "context": "Caching",
                    "topic": "Custom LLM Cache Video",
                    "target_minutes": 1,
                })
            self.assertEqual(r2.status_code, 200)
            p2 = r2.json()
            slugs_to_clean.append(p2["slug"])
            self.assertEqual(len(p2["scenes"]), 5)
            self.assertEqual(p2["scenes"][0]["scene_title"], "CACHE BEAT 1")
            self.assertIn("#07080c", p2["scenes"][0]["visual_prompt"])
            self.assertIn("Topic: Custom LLM Cache Video", p2["youtube_description"])
            self.assertIn("Hook / Focus:", p2["youtube_description"])
            self.assertIn("Length:", p2["youtube_description"])
            self.assertIn("Hook/Focus:", p2["scenes"][0]["visual_prompt"])

            # 3. Archetype enum names returned as scene_title by LLM must never leak into headers
            bad_titles_plan = {
                "header_title": "INDEXING",
                "youtube_title": "Cluster vs Non-Cluster",
                "youtube_description": "Overview",
                "scenes": [
                    {"id": 1, "scene_title": "cluster_hub", "key_points": ["Primary Key Order", "Sorted Disk Rows"], "narration": "Clustered index sorts rows cleanly on disk.", "visual_prompt": "Diagram 1"},
                    {"id": 2, "scene_title": "concept_pill_flow", "key_points": ["Separate Pointer Tree"], "narration": "Non-clustered stores pointers separately.", "visual_prompt": "Diagram 2"},
                    {"id": 3, "scene_title": "offset_timeline", "key_points": ["Fast Range Scans"], "narration": "Range queries scan sequentially.", "visual_prompt": "Diagram 3"},
                ],
            }
            with patch("scripts_and_prompts.script_generator.call_llm", return_value=json.dumps(bad_titles_plan)):
                r3 = client.post("/api/module3/script", headers={"X-User-Token": "test_m3_tok"}, json={
                    "context": "Database",
                    "gap_angle": "When to choose which",
                    "topic": "Cluster Indexing Guard",
                    "target_minutes": 1,
                })
            self.assertEqual(r3.status_code, 200)
            p3 = r3.json()
            slugs_to_clean.append(p3["slug"])
            for sc in p3["scenes"]:
                self.assertNotIn(sc["scene_title"], ("CLUSTER_HUB", "CONCEPT_PILL_FLOW", "OFFSET_TIMELINE", "OUTRO_SUMMARY"))
            self.assertIn("Hook / Focus: When to choose which", p3["youtube_description"])
            self.assertIn("Hook/Focus: When to choose which", p3["scenes"][0]["visual_prompt"])
        finally:
            for s in slugs_to_clean:
                shutil.rmtree(os.path.join(PROJECTS_DIR, s), ignore_errors=True)

    def test_url_ingest_github_and_article_mocks(self):
        fake_gh_meta = json.dumps({"default_branch": "main", "description": "Fast cache engine", "stargazers_count": 4200, "language": "Go"})
        fake_readme = "# CacheX\nCacheX pins shards deterministically across nodes."

        def fake_fetch(url, timeout=12):
            return fake_gh_meta if "api.github.com" in url else fake_readme

        with patch("scripts_and_prompts.script_generator._fetch_text", side_effect=fake_fetch):
            r_gh = client.post("/api/module3/ingest", json={"url": "https://github.com/acme/cachex"})
        self.assertEqual(r_gh.status_code, 200, r_gh.text)
        body = r_gh.json()
        self.assertEqual(body["source_type"], "github_repo")
        self.assertIn("4,200 stars", body["summary_text"])

        with patch("scripts_and_prompts.script_generator._fetch_text", return_value="<html><head><title>Sharding Guide</title></head><body><p>Hash slots route cleanly.</p></body></html>"):
            r_art = client.post("/api/module3/ingest", json={"url": "https://example.com/sharding"})
        self.assertEqual(r_art.status_code, 200)
        self.assertEqual(r_art.json()["source_type"], "article")
        self.assertIn("Hash slots route cleanly.", r_art.json()["summary_text"])

    def test_retention_simulation_and_saved_script_persistence(self):
        h = {"X-User-Token": "e2e_test_tok_1"}
        r_ret = client.post("/api/retention/simulate", headers=h, json={
            "topic": "Kafka Partitioning",
            "script_text": "Hey guys, today we are going to talk about Kafka.",
        })
        self.assertEqual(r_ret.status_code, 200)
        score = r_ret.json()["overall_retention_score"]
        self.assertTrue(0 <= score <= 100)

        slug = unique_slug("persist_script")
        pdir = os.path.join(PROJECTS_DIR, slug)
        persist_mock = json.dumps({
            "header_title": "PERSISTENCE CHECK",
            "scenes": [
                {"id": i, "scene_title": f"STEP {i}", "narration": f"Event stream durability beat {i} explains partition persistence."}
                for i in range(1, 7)
            ],
        })
        with patch("scripts_and_prompts.script_generator.call_llm", return_value=persist_mock):
            r3 = client.post("/api/module3/script", headers=h, json={
                "context": "Event Streaming",
                "topic": f"Persistence Check {slug}",
                "target_minutes": 1,
            })
        self.assertEqual(r3.status_code, 200)
        real_slug = r3.json()["slug"]
        real_pdir = os.path.join(PROJECTS_DIR, real_slug)
        try:
            make_test_mp3(os.path.join(real_pdir, "audio", "seg_0.mp3"), duration_s=2)
            edited = list(r3.json()["scenes"])
            edited[0]["narration"] = "Edited narration persisted cleanly."
            r_save = client.post(f"/api/projects/{real_slug}/script", headers=h, json={
                "topic": f"Persistence Check {slug}",
                "context": "Event Streaming",
                "scenes": edited,
            })
            self.assertEqual(r_save.status_code, 200)
            self.assertIn("Edited narration persisted cleanly.", r_save.json()["full_transcript"])
            self.assertTrue(r_save.json()["has_voiceover"])

            r_list = client.get("/api/projects/saved", headers=h)
            self.assertIn(real_slug, [it["slug"] for it in r_list.json()["items"]])

            # Recover cleanly from PostgreSQL even if plan.json is removed from disk
            os.remove(os.path.join(real_pdir, "plan.json"))
            r_prev = client.post("/api/module6/preview_engines", headers=h, json={
                "slug": real_slug,
                "scene_index": 0,
                "aspectRatio": "16:9",
                "engines": ["hyperframes", "revideo"],
            })
            self.assertEqual(r_prev.status_code, 200, r_prev.text)
            self.assertTrue(os.path.exists(os.path.join(real_pdir, "plan.json")))
            self.assertEqual(len(r_prev.json()["previews"]), 2)
        finally:
            try:
                client.post("/api/projects/discard", headers=h, json={"slug": real_slug})
            except Exception:
                pass
            shutil.rmtree(real_pdir, ignore_errors=True)
            shutil.rmtree(pdir, ignore_errors=True)

    def test_non_redis_topic_never_falls_back_to_sharding_or_loops_on_llm_failure(self):
        from core.db import get_project_states

        tok = unique_slug("fde_fail")
        h = {"X-User-Token": tok}
        topic = "Transitioning to a Forward Deployed Engineer Role"

        # 1. LLM returns None -> 502 error + needs_review state, never Redis sharding/quorum template
        with patch("scripts_and_prompts.script_generator.call_llm", return_value=None):
            r_none = client.post("/api/module3/script", headers=h, json={
                "context": "Career Growth",
                "topic": topic,
                "target_minutes": 5,
            })
        self.assertEqual(r_none.status_code, 502, r_none.text)
        body_txt = r_none.text.lower()
        self.assertNotIn("zero-proxy", body_txt)
        self.assertNotIn("deterministic partitioning", body_txt)
        self.assertNotIn("quorum", body_txt)
        states = get_project_states(tok, status="needs_review")
        st = next((x for x in states if x["slug"] == "transitioning_to_a_forward_deployed_engineer_role"), None)
        self.assertIsNotNone(st)
        self.assertEqual(st["status"], "needs_review")

        # 2. LLM returns invalid JSON -> 502 error + needs_review, never Redis sharding fallback
        with patch("scripts_and_prompts.script_generator.call_llm", return_value="{bad-json"):
            r_bad = client.post("/api/module3/script", headers=h, json={
                "context": "Career Growth",
                "topic": topic,
                "target_minutes": 5,
            })
        self.assertEqual(r_bad.status_code, 502)

        # 3. LLM returns fewer unique scenes (6 instead of 30) and extra CTAs -> 1 retry max, never tiles, 1 CTA at end only
        distinct_topics = [
            "Embed directly with client engineering teams during onboarding workshops.",
            "Map messy legacy APIs and undocumented schemas into clear integration milestones.",
            "Ship working minimum viable prototypes inside restricted VPC environments.",
            "Translate executive ambiguity into concrete measurable technical acceptance criteria.",
            "Lead architecture security reviews and production cutover checklists on site.",
            "Build repeatable playbooks so core product engineering inherits clean abstractions.",
        ]
        short_6 = {
            "header_title": "FORWARD DEPLOYED ENG",
            "scenes": [
                {
                    "id": i,
                    "scene_title": f"FDE CHAPTER {i}",
                    "narration": (
                        f"{distinct_topics[i - 1]} Subscribe to Distributed Craft for more deep dives."
                        if i in (2, 6)
                        else distinct_topics[i - 1]
                    ),
                }
                for i in range(1, 7)
            ],
        }
        calls = [0]

        def short_then_none(*args, **kwargs):
            calls[0] += 1
            return json.dumps(short_6) if calls[0] == 1 else None

        try:
            with patch("scripts_and_prompts.script_generator.call_llm", side_effect=short_then_none):
                r_short = client.post("/api/module3/script", headers=h, json={
                    "context": "Career Growth",
                    "topic": topic,
                    "target_minutes": 5,
                })
            self.assertEqual(r_short.status_code, 200, r_short.text)
            self.assertEqual(calls[0], 2, "Should attempt at most one continuation call")
            pl = r_short.json()
            self.assertEqual(len(pl["scenes"]), 6, "Must return shorter unique script instead of tiling scenes to 30")
            self.assertIn("script_warning", pl)
            cta_hits = sum(1 for s in pl["scenes"] if "subscribe to distributed craft" in s["narration"].lower())
            self.assertEqual(cta_hits, 1)
            self.assertIn("subscribe to distributed craft", pl["scenes"][-1]["narration"].lower())
        finally:
            shutil.rmtree(os.path.join(PROJECTS_DIR, "transitioning_to_a_forward_deployed_engineer_role"), ignore_errors=True)
            shutil.rmtree(os.path.join(PROJECTS_DIR, "write_through_vs_write_back"), ignore_errors=True)
            shutil.rmtree(os.path.join(PROJECTS_DIR, "custom_llm_cache_video"), ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

