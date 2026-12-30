"""Targeted unit & API tests for Creator Angle injection and YPP-Safety Gate."""
import json
import os
import shutil
import time
import unittest
from unittest.mock import patch

from core.config import PROJECTS_DIR
from core.db import get_creator_angle, get_ypp_gate_result, upsert_project_state
from critic_and_fixer.prompt_fixer import _apply_studio_scene_fixes
from critic_and_fixer.video_critic import evaluate_ypp_readiness
from engines.scene_schema import build_scene_payload, plan_to_engine_scene
from pipeline import automation_runner as module_jobs
from scripts_and_prompts.retention_checker import simulate_retention_logic
from tests.helpers import client, unique_slug


STRONG_ANGLE = {
    "my_take": "Never expose Redis Cluster behind a NAT gateway without rewriting bus ports explicitly.",
    "real_failure_mode": "At 40k requests per second a silent gossip split froze every cluster write for 9 minutes.",
    "when_not_to_use": "Skip Redis Cluster when your dataset fits comfortably inside 32 GB on one primary.",
    "sign_in_line": "After debugging three production split-brain outages last quarter, here is the real failure rule.",
}


class TestCreatorAngleAndYppGate(unittest.TestCase):
    def test_creator_angle_crud_prompt_injection_and_beat_roles(self):
        slug = unique_slug("ca_prompt")
        pdir = os.path.join(PROJECTS_DIR, slug)
        tok = f"tok_{slug}"
        h = {"X-User-Token": tok}
        captured_prompts: list[str] = []

        def fake_llm(prompt: str, *args, **kwargs):
            captured_prompts.append(prompt)
            return json.dumps({
                "header_title": "REDIS SPLIT BRAIN",
                "header_badge": "SYSTEM DESIGN",
                "scenes": [
                    {
                        "id": 1,
                        "clip": "1.mp4",
                        "scene_title": "SILENT GOSSIP SPLIT",
                        "beat_role": "hook",
                        "narration": "Hello guys! Welcome back. At 40k requests per second a silent gossip split froze every cluster write for 9 minutes.",
                        "visual_prompt": "split brain node diagram",
                    },
                    {
                        "id": 2,
                        "clip": "2.mp4",
                        "scene_title": "PRODUCTION STAKES",
                        "beat_role": "sign_in",
                        "narration": "After debugging three production split-brain outages last quarter, here is the real failure rule. Never expose Redis Cluster behind a NAT gateway without rewriting bus ports explicitly.",
                        "visual_prompt": "nat bus diagram",
                    },
                    {
                        "id": 3,
                        "clip": "3.mp4",
                        "scene_title": "FAILURE BOUNDARY",
                        "beat_role": "failure_mode",
                        "narration": "Real failure mode: Silent bus-port timeouts break quorum voting cleanly when NAT hides node announcements.",
                        "visual_prompt": "quorum timeout diagram",
                    },
                    {
                        "id": 4,
                        "clip": "4.mp4",
                        "scene_title": "BOUNDARY LIMITS",
                        "beat_role": "close",
                        "narration": "Always check cluster announce-bus-port vs skipping Redis Cluster below 32 GB.",
                        "visual_prompt": "comparison matrix",
                    },
                ],
            })

        try:
            # 1. Persist Creator Angle via REST API (X-User-Token)
            r_save = client.post(
                f"/api/projects/{slug}/creator-angle",
                headers=h,
                json={**STRONG_ANGLE, "topic": "Redis Cluster NAT Split Brain"},
            )
            self.assertEqual(r_save.status_code, 200, r_save.text)
            r_get = client.get(f"/api/projects/{slug}/creator-angle", headers=h)
            self.assertEqual(r_get.status_code, 200)
            self.assertEqual(r_get.json()["creator_angle"]["my_take"], STRONG_ANGLE["my_take"])
            self.assertEqual(get_creator_angle(tok, slug)["real_failure_mode"], STRONG_ANGLE["real_failure_mode"])

            # 2. Synthesize script with creator_angle injection
            with patch("scripts_and_prompts.script_generator.call_llm", side_effect=fake_llm), \
                 patch("scripts_and_prompts.retention_checker.call_llm", return_value=None):
                r_sc = client.post(
                    "/api/module3/script",
                    headers=h,
                    json={
                        "topic": "Redis Cluster NAT Split Brain",
                        "context": "Distributed Systems",
                        "target_minutes": 1,
                        "creator_angle": STRONG_ANGLE,
                    },
                )
            self.assertEqual(r_sc.status_code, 200, r_sc.text)
            plan = r_sc.json()
            self.assertTrue(captured_prompts, "LLM prompt must be captured")
            self.assertIn(STRONG_ANGLE["my_take"], captured_prompts[0])
            self.assertIn(STRONG_ANGLE["real_failure_mode"], captured_prompts[0])
            self.assertIn(STRONG_ANGLE["when_not_to_use"], captured_prompts[0])
            self.assertIn(STRONG_ANGLE["sign_in_line"], captured_prompts[0])

            scenes = plan["scenes"]
            beat1_narr = scenes[0]["narration"]
            self.assertFalse(beat1_narr.lower().startswith("hello guys"))
            self.assertFalse("welcome back" in beat1_narr.lower())
            self.assertEqual(scenes[0]["beat_role"], "hook")
            self.assertIn(STRONG_ANGLE["sign_in_line"].rstrip(".!?"), scenes[1]["narration"])
            self.assertNotIn("Real failure mode:", scenes[2]["narration"])
            self.assertEqual(scenes[-1]["beat_role"], "close")
            self.assertIn("vs", scenes[-1]["narration"].lower())

            # Verify when_not_to_use starting with "When..." never produces "when when" or raw prefixes
            when_angle = {**STRONG_ANGLE, "when_not_to_use": "When traffic sits below 500 QPS on one node"}
            with patch("scripts_and_prompts.script_generator.call_llm", side_effect=fake_llm), \
                 patch("scripts_and_prompts.retention_checker.call_llm", return_value=None):
                r_wn = client.post(
                    "/api/module3/script",
                    headers=h,
                    json={
                        "topic": "Redis Cluster NAT Split Brain",
                        "context": "Distributed Systems",
                        "target_minutes": 1,
                        "creator_angle": when_angle,
                    },
                )
            self.assertEqual(r_wn.status_code, 200)
            all_narr = " ".join(s["narration"] for s in r_wn.json()["scenes"])
            self.assertNotIn("when when", all_narr.lower())
            self.assertNotIn("Skip this approach when", all_narr)
            self.assertNotIn("Real failure mode:", all_narr)

            # 3. Unified scene schema preserves optional beat_role
            payload = build_scene_payload({"scenes": [scenes[0]]})
            self.assertEqual(payload["scenes"][0]["beat_role"], "hook")
            single_payload = build_scene_payload(scenes[0])
            self.assertEqual(single_payload["scenes"][0]["beat_role"], "hook")
            engine_scene = plan_to_engine_scene({**plan, "scenes": [scenes[0]]}, scene_index=0)
            self.assertEqual(engine_scene["scenes"][0]["beat_role"], "hook")
        finally:
            shutil.rmtree(pdir, ignore_errors=True)
            shutil.rmtree(os.path.join(PROJECTS_DIR, "redis_cluster_nat_split_brain"), ignore_errors=True)

    def test_retention_checker_penalizes_greetings_and_rewards_failure_hooks(self):
        weak_script = (
            "Hello guys, welcome back! Today what is Redis Cluster? Let us discuss.\n\n"
            "Redis stores keys in memory across nodes."
        )
        strong_script = (
            "Never deploy NAT in front of gossip ports — at 40k RPS our cluster outage dropped writes for 9 minutes because a quorum vote stalled.\n\n"
            "Skip cluster sharding below 32 GB to avoid this trade-off completely."
        )
        with patch("scripts_and_prompts.retention_checker.call_llm", return_value=None):
            res_weak = simulate_retention_logic("Redis", weak_script, token="ret_weak")
            res_strong = simulate_retention_logic("Redis", strong_script, token="ret_strong")

        self.assertTrue(res_weak.get("hook_penalty_applied"))
        self.assertTrue(res_strong.get("hook_bonus_applied"))
        self.assertLess(res_weak["predicted_3s_hold_pct"], res_strong["predicted_3s_hold_pct"])
        self.assertLess(res_weak["overall_retention_score"], res_strong["overall_retention_score"])

    def test_evaluate_ypp_readiness_rules_overlap_and_fixer_wiring(self):
        slug = unique_slug("ypp_gate")
        tok = f"tok_{slug}"
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        try:
            good_beats = [
                {
                    "id": 1,
                    "beat_role": "hook",
                    "scene_title": "GOSSIP SPLIT FAILURE",
                    "narration": "At 40k requests per second a silent gossip split froze every cluster write for 9 minutes behind NAT.",
                },
                {
                    "id": 2,
                    "beat_role": "sign_in",
                    "scene_title": "PROD CONTEXT",
                    "narration": "After debugging three production split-brain outages, never expose Redis Cluster behind NAT without rewriting bus ports explicitly.",
                },
                {
                    "id": 3,
                    "beat_role": "boundary",
                    "scene_title": "WHEN NOT TO USE",
                    "narration": "Use cluster mode above 64 GB, but skip Redis Cluster when your dataset fits comfortably inside 32 GB on one primary.",
                },
            ]

            # Missing optional creator_angle on clean fresh script -> NEEDS_REVIEW (advisory, not BLOCK)
            with patch("critic_and_fixer.video_critic.call_llm", return_value=None):
                res_missing = evaluate_ypp_readiness(slug, good_beats, None, [], token=tok)
            self.assertEqual(res_missing["verdict"], "NEEDS_REVIEW")
            self.assertTrue(any("optional" in r.lower() and "creator angle" in r.lower() for r in res_missing["reasons"]))

            # Short < 8 words field -> flagged
            short_angle = {**STRONG_ANGLE, "my_take": "Keep it simple."}
            with patch("critic_and_fixer.video_critic.call_llm", return_value=None):
                res_short = evaluate_ypp_readiness(slug, good_beats, short_angle, [], token=tok)
            self.assertTrue(any("8+ words" in r.lower() or "8 words" in r.lower() for r in res_short["reasons"]))
            self.assertIn(res_short["verdict"], ("NEEDS_REVIEW", "BLOCK"))

            # High self-similarity against recent script -> penalized & flagged
            recent_clone = [
                {
                    "slug": "old_vid",
                    "topic": "Old Redis Video",
                    "hook": good_beats[0]["narration"],
                    "full_text": " ".join(b["narration"] for b in good_beats),
                }
            ]
            with patch("critic_and_fixer.video_critic.call_llm", return_value=None):
                res_dup = evaluate_ypp_readiness(slug, good_beats, STRONG_ANGLE, recent_clone, token=tok)
            self.assertTrue(any("similarity" in r.lower() or "overlap" in r.lower() for r in res_dup["reasons"]))
            self.assertLessEqual(res_dup["breakdown"]["self_similarity"], 8)

            # Strong fresh script -> PASS + persisted in DB + exposed via route
            fresh_recent = [
                {
                    "slug": "unrelated_vid",
                    "topic": "PostgreSQL B-Tree Vacuum Bloat",
                    "hook": "Why autovacuum falls behind on append-only telemetry tables.",
                    "full_text": "PostgreSQL autovacuum cleans dead tuples across B-Tree indexes during high churn.",
                }
            ]
            llm_pass = json.dumps({
                "breakdown": {
                    "creator_angle_presence": 24,
                    "self_similarity": 19,
                    "hook_originality": 14,
                    "external_overlap": 14,
                    "format_rotation": 9,
                    "policy_risk": 14,
                },
                "reasons": ["Strong concrete production incident and clear boundary rule."],
                "suggested_fixes": [],
            })
            with patch("critic_and_fixer.video_critic.call_llm", return_value=llm_pass):
                r_gate = client.post(
                    "/api/module7/ypp_gate",
                    headers={"X-User-Token": tok},
                    json={"slug": slug, "script_beats": good_beats, "creator_angle": STRONG_ANGLE},
                )
            self.assertEqual(r_gate.status_code, 200, r_gate.text)
            gate = r_gate.json()
            self.assertEqual(gate["verdict"], "PASS")
            self.assertGreaterEqual(gate["readiness_score"], 80)
            self.assertEqual(get_ypp_gate_result(tok, slug)["verdict"], "PASS")

            # Fixer accepts explicit YPP suggested_fixes, and filters UI-only form instructions
            captured_fix_prompt: list[str] = []

            def fake_fix_llm(prompt: str, *a, **kw):
                captured_fix_prompt.append(prompt)
                return json.dumps({"scenes": good_beats})

            with patch("critic_and_fixer.prompt_fixer.call_llm", side_effect=fake_fix_llm):
                _, acts = _apply_studio_scene_fixes(
                    {"scenes": good_beats},
                    [],
                    "",
                    True,
                    False,
                    tok,
                    suggested_fixes=[
                        "Add concrete timeout metric in Beat 1.",
                        "Optionally add a Creator Angle (My Take, Real Failure Mode, When Not to Use, 8+ words each) to boost YPP originality.",
                    ],
                )
            self.assertIn("Add concrete timeout metric in Beat 1.", captured_fix_prompt[0])
            self.assertNotIn("Optionally add a Creator Angle", captured_fix_prompt[0])
            self.assertTrue(any("ypp-safety gate" in a.lower() for a in acts))
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_fixer_does_not_auto_inject_saved_ypp_fixes(self):
        from core.db import save_ypp_gate_result
        from core.schemas import FixerReq
        from critic_and_fixer.prompt_fixer import _run_module7_fixer

        slug = unique_slug("fixer_no_ypp")
        tok = f"tok_{slug}"
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        try:
            beats = [
                {"id": 1, "clip": "1.mp4", "scene_title": "INTRO", "narration": "A clean intro scene with enough text to render."},
            ]
            with open(os.path.join(pdir, "plan.json"), "w") as f:
                json.dump({"slug": slug, "topic": "Test Fixer", "scenes": beats}, f)

            save_ypp_gate_result(tok, slug, {
                "readiness_score": 45,
                "verdict": "NEEDS_REVIEW",
                "breakdown": {"creator_angle_presence": 0, "self_similarity": 15, "hook_originality": 10, "external_overlap": 10, "format_rotation": 5, "policy_risk": 5},
                "reasons": ["Optional Creator Angle not provided"],
                "suggested_fixes": ["STALE_YPP_FIX_SHOULD_NOT_AUTO_INJECT"],
            })

            captured: list[str] = []

            def fake_llm(prompt: str, *a, **kw):
                captured.append(prompt)
                return json.dumps({"scenes": beats})

            with patch("critic_and_fixer.prompt_fixer.call_llm", side_effect=fake_llm), \
                 patch("critic_and_fixer.prompt_fixer.module5_voiceover", return_value={"segments": []}), \
                 patch("critic_and_fixer.prompt_fixer.module6_render", return_value={"video_16x9": f"/projects/{slug}/{slug}_youtube_16x9.mp4"}), \
                 patch("critic_and_fixer.prompt_fixer._verify_fixed_output", return_value={"passed": True, "duration": 5.0, "remaining_issues": []}):
                res = _run_module7_fixer(FixerReq(slug=slug, custom_prompt="Tighten pacing."), x_user_token=tok)

            self.assertTrue(res["fixed"])
            self.assertTrue(captured)
            self.assertNotIn("STALE_YPP_FIX_SHOULD_NOT_AUTO_INJECT", captured[0])
            self.assertIn("Tighten pacing.", captured[0])
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_autopilot_completes_with_ypp_advisory_warning(self):
        tok = unique_slug("tok_ypp_auto")
        h = {"X-User-Token": tok}
        seo_called = [0]
        thumb_called = [0]

        def track_seo(*a, **kw):
            seo_called[0] += 1
            return {"detected_topic": "X", "titles": []}

        def track_thumb(*a, **kw):
            thumb_called[0] += 1
            return {"thumbnails": []}

        with patch.object(module_jobs, "module3_script", return_value={
            "slug": f"{tok}_slug",
            "scenes": [{"clip": "1.mp4", "scene_title": "Intro", "narration": "Hello guys, what is cache?"}],
            "retention": {"overall_retention_score": 60},
        }), patch.object(module_jobs, "module4_generate", return_value={
            "mode": "hyperframes", "clips": [{"filename": "1.mp4", "duration": 6.0}]
        }), patch.object(module_jobs, "module5_voiceover", return_value={
            "segments": [{"clip": "1.mp4", "audio_duration": 4.0, "clip_duration": 6.0, "fits_window": True}]
        }), patch.object(module_jobs, "module6_render", return_value={
            "video_16x9": f"/projects/{tok}_slug/v16.mp4", "video_9x16": "", "duration": 6.0
        }), patch.object(module_jobs, "module7_critic", return_value={
            "passed": True, "levels": [], "issues": [], "planned_fixes": []
        }), patch.object(module_jobs, "suggest_video_metadata", side_effect=track_seo), \
             patch.object(module_jobs, "generate_3_thumbnails", side_effect=track_thumb), \
             patch("critic_and_fixer.video_critic.call_llm", return_value=None):
            r_q = client.post(
                "/api/jobs/automate",
                headers=h,
                json={"topic": "Generic Textbook Cache Overview", "target_minutes": 1, "platform": "youtube"},
            )
            self.assertEqual(r_q.status_code, 200)
            jid = r_q.json()["job"]["id"]
            job = {}
            for _ in range(40):
                job = client.get(f"/api/jobs/{jid}", headers=h).json()
                if job["status"] in ("paused", "completed", "failed"):
                    break
                time.sleep(0.1)

        self.assertEqual(job["status"], "completed", f"YPP advisory must not block autopilot: {job}")
        self.assertEqual(seo_called[0], 1, "Packaging/SEO must still run when YPP check warns")
        self.assertEqual(thumb_called[0], 1, "Thumbnails must still run when YPP check warns")
        steps = {s["key"]: s["status"] for s in job["steps"]}
        self.assertEqual(steps["seo"], "done")
        self.assertEqual(steps["thumbnails"], "done")
        self.assertIn(job["result"]["ypp_gate"]["verdict"], ("BLOCK", "NEEDS_REVIEW"))
        self.assertTrue(job["result"]["ypp_gate"].get("reasons"))

        # Home Dashboard still surfaces the advisory YPP warning
        r_dash = client.get("/api/dashboard", headers=h)
        self.assertEqual(r_dash.status_code, 200)
        alerts = r_dash.json().get("ypp_alerts") or []
        self.assertTrue(any(a["slug"] == f"{tok}_slug" for a in alerts))

    def test_suggest_creator_angle_per_topic(self):
        h = {"X-User-Token": unique_slug("tok_ca_sug")}

        # 1. Deterministic offline suggestions must cite topic and satisfy >= 8 words per core field
        with patch("scripts_and_prompts.script_generator.call_llm", return_value=None):
            r = client.post(
                "/api/module3/suggest-creator-angle",
                headers=h,
                json={"topic": "Kafka Consumer Group Rebalancing", "context": "Distributed Systems"},
            )
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["ok"])
        self.assertEqual(len(body["suggestions"]), 3)
        for sug in body["suggestions"]:
            self.assertIn("Kafka Consumer Group Rebalancing", sug["my_take"])
            self.assertGreaterEqual(len(sug["my_take"].split()), 8)
            self.assertGreaterEqual(len(sug["real_failure_mode"].split()), 8)
            self.assertGreaterEqual(len(sug["when_not_to_use"].split()), 8)
            self.assertGreaterEqual(len(sug["sign_in_line"].split()), 5)

        # 2. LLM suggestion guard replaces short <8 word outputs with topic-grounded fallback
        short_llm = json.dumps({
            "suggestions": [
                {
                    "label": "Custom Rebalance",
                    "my_take": "Too short.",
                    "real_failure_mode": "Stop-the-world rebalance paused all 120 consumers for 45 seconds under burst load.",
                    "when_not_to_use": "Skip eager rebalancing on large partitions where cooperative sticky assignors prevent stalls.",
                    "sign_in_line": "After tuning Kafka consumers in production, avoid default assignors.",
                }
            ]
        })
        with patch("scripts_and_prompts.script_generator.call_llm", return_value=short_llm):
            r_llm = client.post(
                "/api/module3/suggest-creator-angle",
                headers=h,
                json={"topic": "Kafka Consumer Group Rebalancing"},
            )
        self.assertEqual(r_llm.status_code, 200)
        s0 = r_llm.json()["suggestions"][0]
        self.assertEqual(s0["label"], "Custom Rebalance")
        self.assertGreaterEqual(len(s0["my_take"].split()), 8)
        self.assertIn("45 seconds", s0["real_failure_mode"])

    def test_critic_blocks_looped_scenes_raw_labels_doubled_words_and_multi_cta(self):
        slug = unique_slug("ypp_block_dup")
        tok = f"tok_{slug}"
        base_beats = [
            {
                "id": 1,
                "scene_title": "HOOK",
                "narration": "At 40k requests per second our silent gossip split froze every cluster write for 9 minutes behind NAT.",
            },
            {
                "id": 2,
                "scene_title": "PROSE TAKE",
                "narration": "After debugging three production split-brain outages, never expose Redis Cluster behind NAT without rewriting bus ports.",
            },
            {
                "id": 3,
                "scene_title": "BOUNDARY",
                "narration": "Skip Redis Cluster when your dataset fits comfortably inside 32 GB on one primary.",
            },
        ]

        # 1. Looped / duplicate scenes (> 0.7 Jaccard n-gram overlap) -> immediate BLOCK
        looped = base_beats + [dict(base_beats[0], id=4, scene_title="LOOPED HOOK")]
        with patch("critic_and_fixer.video_critic.call_llm", return_value=None):
            res_loop = evaluate_ypp_readiness(slug, looped, STRONG_ANGLE, [], token=tok)
        self.assertEqual(res_loop["verdict"], "BLOCK")
        self.assertTrue(any("duplicate" in r.lower() or "looped" in r.lower() for r in res_loop["reasons"]))

        # 2. Raw metadata label in narration -> immediate BLOCK
        raw_lbl = [
            dict(base_beats[0]),
            {"id": 2, "scene_title": "RAW LBL", "narration": "Real failure mode: Never expose Redis Cluster behind NAT without rewriting bus ports."},
            dict(base_beats[2]),
        ]
        with patch("critic_and_fixer.video_critic.call_llm", return_value=None):
            res_lbl = evaluate_ypp_readiness(slug, raw_lbl, STRONG_ANGLE, [], token=tok)
        self.assertEqual(res_lbl["verdict"], "BLOCK")
        self.assertTrue(any("metadata label" in r.lower() for r in res_lbl["reasons"]))

        # 3. Doubled word ("when when") -> immediate BLOCK
        doubled = [
            dict(base_beats[0]),
            dict(base_beats[1]),
            {"id": 3, "scene_title": "DOUBLED", "narration": "Skip Redis Cluster when when your dataset fits inside 32 GB on one primary."},
        ]
        with patch("critic_and_fixer.video_critic.call_llm", return_value=None):
            res_dw = evaluate_ypp_readiness(slug, doubled, STRONG_ANGLE, [], token=tok)
        self.assertEqual(res_dw["verdict"], "BLOCK")
        self.assertTrue(any("doubled" in r.lower() or "when when" in r.lower() for r in res_dw["reasons"]))

        # 4. Multiple Subscribe CTAs -> immediate BLOCK
        multi_cta = [
            {"id": 1, "scene_title": "HOOK", "narration": base_beats[0]["narration"] + " Subscribe to Distributed Craft for more."},
            dict(base_beats[1]),
            {"id": 3, "scene_title": "END", "narration": base_beats[2]["narration"] + " Subscribe to Distributed Craft for deep dives."},
        ]
        with patch("critic_and_fixer.video_critic.call_llm", return_value=None):
            res_cta = evaluate_ypp_readiness(slug, multi_cta, STRONG_ANGLE, [], token=tok)
        self.assertEqual(res_cta["verdict"], "BLOCK")
        self.assertTrue(any("subscribe cta" in r.lower() for r in res_cta["reasons"]))


if __name__ == "__main__":
    unittest.main()
