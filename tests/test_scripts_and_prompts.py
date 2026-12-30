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

    def test_topic_routing_no_outage_leaks_and_pre_save_validation_regeneration(self):
        from scripts_and_prompts.script_generator import classify_topic_category, validate_generated_script

        fde_topic = "Why FDE Jobs Exploded 1,807% in India (And What They Actually Pay)"
        self.assertEqual(classify_topic_category(fde_topic, "Forward Deployed Engineer"), "career_industry")
        self.assertEqual(classify_topic_category("Kafka Consumer Rebalancing", "Streaming"), "system_design")
        self.assertEqual(classify_topic_category("FastAPI vs Django REST", "Backend"), "comparison")
        self.assertEqual(classify_topic_category("Playwright Selector Architecture", "Testing"), "tool_explainer")

        tok = unique_slug("fde_clean_gate")
        h = {"X-User-Token": tok}
        slug = "why_fde_jobs_exploded_1_807_in_india_and_what_they_actually_pay"
        pdir = os.path.join(PROJECTS_DIR, slug)

        # 1. Creator Angle suggestions for career_industry must NEVER leak outage/queue terms
        with patch("scripts_and_prompts.script_generator.call_llm", return_value=None):
            r_ca = client.post("/api/module3/suggest-creator-angle", headers=h, json={"topic": fde_topic, "context": "Career Market"})
        self.assertEqual(r_ca.status_code, 200)
        ca_blob = r_ca.text.lower()
        for bad_term in ("staging checks", "queues overflowed", "replay safety", "observability alerting"):
            self.assertNotIn(bad_term, ca_blob)

        # 2. Pre-save validator catches off-topic leaks, multi-CTA, numbering gaps, and missing currency, then regenerates cleanly
        poisoned_draft = {
            "header_title": "FDE JOBS INDIA",
            "scenes": [
                {"id": 1, "scene_title": "HOOK", "narration": "A misconfiguration bypassed staging checks until queues overflowed. Subscribe to Distributed Craft!"},
                {"id": 3, "scene_title": "SURGE", "narration": "Forward deployed hiring jumped without any numbers mentioned at all."},
                {"id": 4, "scene_title": "CLOSE", "narration": "That wraps up the breakdown. Subscribe to Distributed Craft for more!"},
            ],
        }
        crit, _ = validate_generated_script(poisoned_draft, fde_topic, "Career Market", 5, "career_industry")
        self.assertTrue(any("Subscribe/CTA" in c for c in crit))
        self.assertTrue(any("staging checks" in c.lower() or "queues overflowed" in c.lower() for c in crit))
        self.assertTrue(any("currency" in c.lower() for c in crit))
        self.assertTrue(any("numbering" in c.lower() for c in crit))

        chapter_topics = [
            "FDE job postings in India jumped 1,807 percent year-on-year in June 2026 on Indeed India, while Glassdoor averages ₹12 LPA vs ₹73.6 LPA at the 90th percentile on Levels.fyi.",
            "Originating inside Palantir in 2011, the Forward Deployed Engineer role spread rapidly to OpenAI, Anthropic, and Google Cloud teams deploying complex enterprise AI.",
            "Traditional software engineers build core product modules inside sprint backlogs while customer integration complexity gets pushed onto downstream support queues.",
            "By contrast, an FDE embeds directly with client engineering, security, and operations teams until integrations run reliably in live customer production.",
            "Indeed India tracked nearly 19x growth year-on-year in June 2026, remaining roughly 16x higher in July and over 6x higher through August across major corridors.",
            "Hub demand concentrates heavily across Bengaluru, Hyderabad, Mumbai, Chennai, and Delhi-NCR where global capability centers and funded AI labs cluster.",
            "A widely cited MIT NANDA report found 95 percent of enterprise generative AI pilots failed to produce measurable financial return due to broken last-mile integration.",
            "The 2026 Scaler and CMR survey showed 60 percent of Indian enterprises expect to hire FDE talent within 12 months while 88 percent project rising demand by 2030.",
            "Only around 1 percent of Indian software engineers currently hold FDE titles, explaining why qualified builders command steep scarcity premiums today.",
            "Glassdoor India reports roughly ₹9 to ₹16 LPA with an average near ₹12 LPA base across 28 submissions as of January 2026, skewing toward junior delivery roles.",
            "Levels.fyi India total compensation data tells a starkly different story: ₹16.1 LPA at the 25th percentile and ₹25.3 LPA at the median across verified offers.",
            "At the upper quartile on Levels.fyi India total compensation reaches ₹46.5 LPA at the 75th percentile and ₹73.6 LPA at the 90th percentile including equity.",
            "Notice Levels.fyi lists an overall December 2026 India median near $33,607 USD because global AI product labs pay very differently from legacy consulting shops.",
            "Across funded AI startups and global capability centers, early-career engineers with zero to two years of experience typically earn ₹18 to ₹28 LPA, though true freshers are rare.",
            "Mid-level engineers with three to six years experience occupy the most active hiring band between ₹28 and ₹55 LPA when owning production integration end to end.",
            "Senior and lead FDEs with seven or more years command ₹55 to ₹90+ LPA at frontier AI companies shaping enterprise architecture directly with executives.",
            "First technical pillar: rock-solid system design across brittle legacy ERPs, dirty customer schemas, rate-limited APIs, and strict security perimeters.",
            "Second pillar: hands-on production cloud, VPC networking, IAM permissions, and practical LLM guardrails rather than isolated Jupyter notebook demos.",
            "Third pillar: direct customer communication, translating ambiguous business metrics into clear engineering milestones inside client architecture reviews.",
            "Separate real engineering leverage from pre-sales title inflation, and subscribe to Distributed Craft for more grounded technical deep dives.",
        ]
        clean_20_scenes = [
            {
                "id": i,
                "scene_title": f"FDE MARKET INSIGHT {i}",
                "beat_role": "hook" if i == 1 else ("close" if i == 20 else "body"),
                "duration_sec": 15,
                "key_points": ["1,807% YoY Surge", "₹12–73.6 LPA"] if i == 1 else [f"Point {i}"],
                "narration": chapter_topics[i - 1],
                "visual_prompt": f"Clean typographic card comparing market data for FDE scene {i}.",
            }
            for i in range(1, 21)
        ]
        good_draft = {"header_title": "FDE JOBS INDIA 1807%", "scenes": clean_20_scenes}
        calls = [0]

        def reject_bad_then_accept_good(prompt_txt: str, *args, **kwargs):
            calls[0] += 1
            if calls[0] == 1:
                self.assertIn("year-on-year in June 2026", prompt_txt)
                self.assertIn("CAREER & INDUSTRY ANALYSIS", prompt_txt)
                return json.dumps(poisoned_draft)
            self.assertIn("VALIDATION REJECTION REASONS", prompt_txt)
            return json.dumps(good_draft)

        try:
            with patch("scripts_and_prompts.script_generator.call_llm", side_effect=reject_bad_then_accept_good):
                r_ok = client.post(
                    "/api/module3/script",
                    headers=h,
                    json={
                        "context": "India Tech Hiring",
                        "topic": fde_topic,
                        "target_minutes": 5,
                        "creator_angle": {
                            "my_take": "Glassdoor base averages hide global lab pay bands.",
                            "real_failure_mode": "A misconfiguration bypassed staging checks until queues overflowed.",
                            "when_not_to_use": "Skip this role unless observability alerting and replay safety exist.",
                        },
                    },
                )
            self.assertEqual(r_ok.status_code, 200, r_ok.text)
            self.assertEqual(calls[0], 2, "Should trigger 1 clean replacement regeneration pass")
            out = r_ok.json()
            full_text = " ".join(s["narration"] for s in out["scenes"]) + " " + " ".join(s["visual_prompt"] for s in out["scenes"])
            for bad_term in ("staging checks", "queues overflowed", "replay safety", "observability alerting"):
                self.assertNotIn(bad_term, full_text.lower())
            cta_count = sum(1 for s in out["scenes"] if "subscribe" in s["narration"].lower())
            self.assertEqual(cta_count, 1)
            self.assertEqual(out["scenes"][-1]["beat_role"], "close")
            self.assertIn("₹12 LPA", full_text)
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_hindi_validation_rejects_english_draft_and_preserves_devanagari(self):
        import tempfile
        import subprocess
        from engines.scene_schema import build_scene_payload, validate_scene_payload
        from scripts_and_prompts.script_generator import validate_generated_script

        # 1. Validator flags English-only draft when language="hi"
        eng_plan = {
            "scenes": [
                {"id": 1, "scene_title": "CACHE BASICS", "narration": "Caching speeds up database reads."},
                {"id": 2, "scene_title": "DISTRIBUTED CRAFT", "narration": "Subscribe to Distributed Craft for more."},
            ]
        }
        crit, _ = validate_generated_script(eng_plan, "Redis Caching", "System Design", 1, "system_design", language="hi")
        self.assertTrue(any("Devanagari" in c for c in crit), f"Expected Hindi Devanagari error, got {crit}")

        # 2. Hindi script preserves Devanagari titles, key_points, nodes, and CTA through schema + HyperFrames builder
        hi_plan = {
            "header_title": "रेडिस कैशिंग",
            "scenes": [
                {
                    "id": 1,
                    "clip": "1.mp4",
                    "scene_title": "डेटाबेस लोड",
                    "archetype": "comparison_split",
                    "key_points": ["धीमी डिस्क रीड", "तेज़ मेमोरी कैश"],
                    "nodes": [
                        {"label": "डिस्क डेटाबेस", "sublabel": "धीमा रिस्पॉन्स"},
                        {"label": "रेडिस कैश", "sublabel": "सब-मिलीसेकंड रीड"},
                    ],
                    "narration": "जब हर रिक्वेस्ट सीधे डेटाबेस पर जाती है तो रिस्पॉन्स धीमा हो जाता है।",
                    "visual_prompt": "Dark glass diagram comparing slow disk DB vs fast Redis cache.",
                },
                {
                    "id": 2,
                    "clip": "2.mp4",
                    "scene_title": "कैश फ्लो",
                    "archetype": "concept_pill_flow",
                    "key_points": ["क्लाइंट रिक्वेस्ट", "कैश लुकअप", "तेज़ जवाब"],
                    "nodes": [
                        {"label": "क्लाइंट", "sublabel": "रिक्वेस्ट"},
                        {"label": "रेडिस", "sublabel": "हॉट मेमोरी"},
                        {"label": "जवाब", "sublabel": "तुरंत"},
                    ],
                    "narration": "रेडिस सबसे ज़्यादा इस्तेमाल होने वाला डेटा मेमोरी में रखकर तुरंत जवाब देता है।",
                    "visual_prompt": "Pipeline flow diagram showing client -> Redis -> fast response.",
                },
                {
                    "id": 3,
                    "clip": "3.mp4",
                    "scene_title": "DISTRIBUTED CRAFT",
                    "archetype": "outro_summary",
                    "key_points": ["Distributed Craft"],
                    "narration": "रेडिस से सिस्टम की रफ़्तार कई गुना बढ़ जाती है।",
                    "visual_prompt": "Outro screen with Distributed Craft branding.",
                },
            ],
        }
        with patch("scripts_and_prompts.script_generator.call_llm", return_value=json.dumps(hi_plan)):
            r_hi = client.post(
                "/api/module3/script",
                headers={"X-User-Token": "test_m3_hi_tok"},
                json={"context": "System Design", "topic": "Redis Hindi Test", "language": "hi", "target_minutes": 1},
            )
        self.assertEqual(r_hi.status_code, 200, r_hi.text)
        out = r_hi.json()
        pdir = os.path.join(PROJECTS_DIR, out["slug"])
        try:
            self.assertEqual(out["language"], "hi")
            self.assertEqual(out["voice"], "hi-IN-SwaraNeural")
            self.assertIn("सब्सक्राइब", out["scenes"][-1]["narration"])
            self.assertEqual(out["scenes"][0]["key_points"], ["धीमी डिस्क रीड", "तेज़ मेमोरी कैश"])

            payload = build_scene_payload({"title": out["header_title"], "scenes": [out["scenes"][0]]}, aspect_ratio="16:9")
            self.assertEqual(payload["scenes"][0]["keyPoints"], ["धीमी डिस्क रीड", "तेज़ मेमोरी कैश"])
            self.assertEqual(payload["scenes"][0]["nodes"][0]["label"], "डिस्क डेटाबेस")
            issues = validate_scene_payload(payload, strict=False)
            self.assertEqual(issues, [], f"Unexpected Hindi schema validation issues: {issues}")

            # Verify HyperFrames builder.mjs preserves Devanagari text in rendered HTML
            with tempfile.TemporaryDirectory() as td:
                in_json = os.path.join(td, "scene.json")
                with open(in_json, "w", encoding="utf-8") as f:
                    json.dump(payload, f, ensure_ascii=False)
                out_dir = os.path.join(td, "hf_out")
                subprocess.run(
                    ["node", os.path.abspath("engines/hyperframes/builder.mjs"), "--input", in_json, "--project-dir", out_dir],
                    check=True,
                )
                with open(os.path.join(out_dir, "index.html"), encoding="utf-8") as f:
                    html = f.read()
                self.assertIn("डिस्क डेटाबेस", html)
                self.assertIn("रेडिस कैश", html)
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_hinglish_script_sets_indian_voice_and_cta(self):
        hing_plan = {
            "header_title": "KAFKA HINGLISH",
            "scenes": [
                {
                    "id": 1,
                    "clip": "1.mp4",
                    "scene_title": "KAFKA KYU CHAHIYE",
                    "key_points": ["Traffic Spike", "Async Queue", "Zero Drop"],
                    "narration": "Jab traffic 10x spike hota hai, ek direct server easily choke ho jata hai.",
                    "visual_prompt": "Dark glass architecture diagram showing server overload.",
                },
                {
                    "id": 2,
                    "clip": "2.mp4",
                    "scene_title": "DISTRIBUTED CRAFT",
                    "archetype": "outro_summary",
                    "key_points": ["Distributed Craft"],
                    "narration": "Kafka beech mein ek durable buffer bankar traffic smooth kar deta hai.",
                    "visual_prompt": "Outro screen with Distributed Craft logo.",
                },
            ],
        }
        with patch("scripts_and_prompts.script_generator.call_llm", return_value=json.dumps(hing_plan)):
            r_hing = client.post(
                "/api/module3/script",
                headers={"X-User-Token": "test_m3_hing_tok"},
                json={"context": "System Design", "topic": "Kafka Hinglish Test", "language": "hinglish", "target_minutes": 1},
            )
        self.assertEqual(r_hing.status_code, 200, r_hing.text)
        out = r_hing.json()
        pdir = os.path.join(PROJECTS_DIR, out["slug"])
        try:
            self.assertEqual(out["language"], "hinglish")
            self.assertEqual(out["voice"], "en-IN-PrabhatNeural")
            self.assertIn("subscribe karein", out["scenes"][-1]["narration"].lower())
        finally:
            shutil.rmtree(pdir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

