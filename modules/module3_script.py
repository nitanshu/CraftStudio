"""Module 3: Dynamic 10s-per-Scene Script & Gemini Prompt Synthesizer."""
import json
import os
import re
import urllib.request
from html.parser import HTMLParser
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Header, HTTPException

from core.cancel_registry import TaskCancelledError, raise_if_cancelled, task_scope
from core.config import PROJECTS_DIR, slugify
from core.db import log_activity, upsert_project_state
from core.llm import call_llm
from core.schemas import ScriptReq, UrlIngestReq
from modules.module_retention import simulate_retention_logic

router = APIRouter(tags=["module3"])


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self._skip = 0
        self.title = ""
        self._in_title = False
        self.chunks = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg", "nav", "footer"):
            self._skip += 1
        elif tag == "title":
            self._in_title = True

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg", "nav", "footer") and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data):
        txt = " ".join(data.split())
        if not txt:
            return
        if self._in_title and not self.title:
            self.title = txt[:160]
        elif self._skip == 0:
            self.chunks.append(txt)


def _fetch_text(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "CraftStudio/2.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(250_000).decode("utf-8", errors="ignore")


def ingest_source_url(url: str) -> dict:
    """Fetch a public GitHub repo or web article and extract grounded technical notes."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(400, "Please provide a valid http:// or https:// URL")

    gh_match = re.match(r"^/([^/]+)/([^/]+?)(?:\.git|/|$)", parsed.path)
    if parsed.netloc.lower() in ("github.com", "www.github.com") and gh_match:
        owner, repo = gh_match.group(1), gh_match.group(2)
        meta = {}
        try:
            meta = json.loads(_fetch_text(f"https://api.github.com/repos/{owner}/{repo}"))
        except Exception:
            pass
        readme = ""
        for branch in (meta.get("default_branch") or "main", "master"):
            try:
                readme = _fetch_text(f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/README.md")
                if readme:
                    break
            except Exception:
                continue
        clean_readme = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", readme)
        clean_readme = re.sub(r"\s+", " ", clean_readme).strip()[:3200]
        desc = meta.get("description") or ""
        stars = meta.get("stargazers_count")
        lang = meta.get("language") or ""
        header = f"GitHub Repo: {owner}/{repo}"
        if stars is not None:
            header += f" ({stars:,} stars, {lang})"
        notes = f"{header}\nDescription: {desc}\nREADME Excerpt: {clean_readme}".strip()
        return {
            "url": url.strip(),
            "source_type": "github_repo",
            "title": f"{owner}/{repo}",
            "suggested_topic": f"{repo} Architecture & How It Works",
            "suggested_angle": desc[:140] or f"Deep dive into {owner}/{repo}",
            "summary_text": notes[:3800],
        }

    html = _fetch_text(url.strip())
    parser = _TextExtractor()
    parser.feed(html)
    body = " ".join(parser.chunks)[:3400]
    title = parser.title or parsed.netloc
    return {
        "url": url.strip(),
        "source_type": "article",
        "title": title,
        "suggested_topic": re.sub(r"\s*[\-|–|—]\s*.*$", "", title)[:80] or "Technical Deep Dive",
        "suggested_angle": f"Grounded breakdown from {parsed.netloc}",
        "summary_text": f"Source ({url.strip()}): {title}\n\n{body}"[:3800],
    }


@router.post("/api/module3/ingest")
def module3_ingest(req: UrlIngestReq):
    try:
        return ingest_source_url(req.url)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(400, f"Could not fetch URL: {exc}")


@router.post("/api/module3/script")
def module3_script(req: ScriptReq, x_user_token: Optional[str] = Header(default="default"), x_task_id: Optional[str] = Header(default="")):
    with task_scope(x_user_token, x_task_id, "script"):
        try:
            return _run_module3_script(req, x_user_token=x_user_token)
        except TaskCancelledError:
            raise HTTPException(499, "Script synthesis stopped by user.")


def _run_module3_script(req: ScriptReq, x_user_token: Optional[str] = None):
    raise_if_cancelled()
    slug = slugify(req.topic)
    pdir = os.path.join(PROJECTS_DIR, slug)
    os.makedirs(os.path.join(pdir, "clips"), exist_ok=True)

    mins = max(1, min(10, req.target_minutes))
    est_scenes = max(5, mins * 6)  # ~10s per Gemini clip (1m=6, 2m=12 scenes)

    grounded_notes = (req.source_notes or "").strip()
    if not grounded_notes and (req.source_url or "").strip():
        try:
            grounded_notes = ingest_source_url(req.source_url).get("summary_text", "")
        except Exception:
            grounded_notes = ""

    source_block = f"\n\nGrounded Source Material (use exact facts, components, and numbers from this):\n{grounded_notes[:3000]}\n" if grounded_notes else ""

    prompt = f"""Create a production-grade visual explainer script for "{req.topic}" (context: "{req.context}", focus angle: "{req.gap_angle}").{source_block}
Target length: {mins} minute(s) = EXACTLY {est_scenes} scenes (beats) optimized for clean 2D vector ByteByteGo-style HyperFrames animation.
Each scene's narration MUST be 20-32 spoken words at natural +0% pace with concrete technical depth and smooth flow into the next scene.
Each scene MUST pick a fitting visual archetype from:
intro_hero | cluster_hub | roadmap | concept_pill_flow | stacked_anatomy | partition_grid | offset_timeline | comparison_split | outro_summary
(Avoid repeating the same archetype on consecutive scenes. Every scene_title MUST be unique and UPPERCASE. End with a single outro_summary scene titled 'DISTRIBUTED CRAFT' whose narration concludes with "Subscribe to Distributed Craft for more backend deep dives.")
Keep key_points strictly to 3-5 words per card (zero raw voiceover snippets, zero placeholders like Stage 4 or CURSOR).
Each scene's visual_prompt should be a concise visual direction describing the obsidian dark-glass diagram layout and motion.

Return strict JSON:
{{
  "header_title": "SHORT UPPERCASE HEADER",
  "header_badge": "SHORT PILL",
  "youtube_title": "Compelling YouTube title",
  "youtube_description": "Hook + bullets + hashtags",
  "youtube_tags": "comma, separated, tags",
  "instagram_caption": "Reels caption with @distributedcraft",
  "scenes": [
    {{
      "id": 1,
      "clip": "1.mp4",
      "scene_title": "Short 3-5 word scene title",
      "archetype": "intro_hero",
      "key_points": ["Short label 1", "Short label 2", "Short label 3"],
      "narration": "20-32 words of concrete technical spoken narration.",
      "visual_prompt": "Clean ByteByteGo 2D vector visual direction for this beat."
    }}
  ]
}}"""
    from core.db import emit_step_log
    emit_step_log(f"Prepared {est_scenes}-scene prompt structure for '{req.topic}' — searching/generating content...")
    plan = None
    raw = call_llm(prompt, json_mode=True, token=x_user_token)
    if raw:
        try:
            plan = json.loads(raw)
            emit_step_log(f"Parsed {len(plan.get('scenes') or [])} structured scenes from LLM JSON")
        except Exception:
            plan = None

    if not plan or "scenes" not in plan:
        emit_step_log("Using verified deterministic system-design storyboard beats fallback")
        beats = [
            ("The Scaling Bottleneck", "Single-node limits vs distributed demand",
             f"A single node for {req.topic} quickly hits CPU and memory limits under heavy traffic, creating a bottleneck and single point of failure.",
             "0-3s: Camera pushes in on a glowing cyan 3D glass server cube labeled 'SINGLE NODE' pulsing red at 98% CPU. 3-7s: Request packets pile up and turn amber as latency spikes. 7-10s: Camera pulls back revealing 3 empty dark-obsidian slots."),
            ("Zero-Proxy Smart Routing", "Direct client-to-node routing in one hop",
             f"Instead of a central proxy, smart clients cache the cluster map locally and route ninety-nine percent of requests straight to the right node.",
             "0-3s: A 'SMART CLIENT' cube appears on the left linked by cyan beams to 3 emerald nodes. 3-7s: Packets shoot directly in 1 hop past a crossed-out 'PROXY' box. 7-10s: Routing table icon locks onto the client."),
            ("Deterministic Partitioning", "Hash-based placement across shards",
             f"Every key passes through a fast hash function so data lands deterministically on its assigned shard, keeping throughput predictable at scale.",
             "0-3s: A 3D beam enters a glowing prism labeled 'HASH(KEY) MOD N'. 3-7s: Colored packets split cleanly into three 3D glass buckets ('SHARD 1', 'SHARD 2', 'SHARD 3'). 7-10s: Co-located packets pulse inside Shard 1."),
            ("Replication & Quorum", "Heartbeats and majority failure confirmation",
             f"Primaries stream updates to replicas while exchanging millisecond heartbeats, so a majority quorum quickly confirms any crashed node.",
             "0-3s: Three Primary cubes link to Replica cubes via emerald streams. 3-7s: Cyan 'PING/PONG' pulses cross the mesh. 7-10s: Primary 1 dims red with 'TIMEOUT' while Primaries 2 and 3 glow 'QUORUM 2/3'."),
            ("Failover & Guardrails", "Replica promotion and write protection",
             f"Once quorum agrees, the replica promotes to primary, clients refresh their map, and write guardrails reduce stale split-brain writes.",
             "0-3s: Red X locks on Primary 1 while Replica 1 rises and turns emerald 'NEW PRIMARY'. 3-7s: Routing beams redirect cleanly inside a green shield ring. 7-10s: Traffic stabilizes with zero dropped flows."),
            ("Production Summary", "High throughput with resilient failover",
             f"That is how {req.topic} scales cleanly: deterministic shards, single-hop routing, gossip heartbeats, and quorum failover. Subscribe to Distributed Craft for more videos like this.",
             "0-3s: Wide 3D orbit around the healthy glowing cluster. 3-7s: Floating badges light up: 'SHARDS', '1-HOP', 'QUORUM', 'GUARDRAILS'. 7-10s: Clean hold on the glowing 3D topology."),
        ]
        scenes = []
        for i in range(est_scenes):
            b_title, b_sub, b_nar, b_vis = beats[i % len(beats)]
            full_prompt = (
                f"Create a 10-second 16:9 3D isometric technical explainer animation on a deep dark obsidian (#07080c) "
                f"background with subtle perspective grid, glowing cyan (#66fcf1) and emerald (#10b981) 3D glass server nodes, "
                f"and crisp sans-serif labels. No logos or watermarks.\n"
                f"Scene {i+1} — {b_title} ({req.topic}):\n"
                f"{b_vis}\n"
                f"Voiceover (10s): \"{b_nar}\""
            )
            scenes.append({
                "id": i + 1,
                "clip": f"{i + 1}.mp4",
                "scene_title": b_title,
                "key_points": [b_sub, f"10s beat • {req.topic}"],
                "narration": b_nar,
                "visual_prompt": full_prompt,
            })
        plan = {
            "header_title": req.topic.upper()[:24],
            "header_badge": f"{req.context.upper()}  •  {mins}M DEEP DIVE",
            "youtube_title": f"{req.topic} — Visual Breakdown ({mins} Min)",
            "youtube_description": f"Visual breakdown of {req.topic}.\n\n#SystemDesign #DistributedSystems",
            "youtube_tags": f"{req.topic.lower()}, {req.context.lower()}, architecture",
            "instagram_caption": f"{req.topic} explained visually ⚡\n\nFollow @distributedcraft!",
            "scenes": scenes,
        }

    from engines.scene_schema import cap_label_words, _dedupe_labels

    seen_headers: set[str] = set()
    for idx, sc in enumerate(plan["scenes"], 1):
        sc["id"] = idx
        sc["clip"] = f"{idx}.mp4"
        raw_hdr = cap_label_words(sc.get("scene_title") or f"SECTION {idx}", max_words=6).upper() or f"SECTION {idx}"
        if raw_hdr in seen_headers:
            raw_hdr = f"{raw_hdr} ({idx})"
        seen_headers.add(raw_hdr)
        sc["scene_title"] = raw_hdr
        sc["key_points"] = _dedupe_labels(
            [str(k) for k in (sc.get("key_points") or [])],
            max_items=6,
            max_words=5,
        )

    # Guarantee final scene ends with Distributed Craft Subscribe CTA & single clean end screen
    if plan["scenes"]:
        last_sc = plan["scenes"][-1]
        narr = str(last_sc.get("narration") or "").strip()
        if "subscribe to distributed craft" not in narr.lower():
            narr_clean = re.sub(r"\s*(?:stay tuned[^.!]*|subscribe[^.!]*)[.!🚀]*$", "", narr, flags=re.IGNORECASE).rstrip(" .!🚀")
            last_sc["narration"] = (narr_clean + ". Subscribe to Distributed Craft for more backend deep dives.").lstrip(". ")
        last_sc["archetype"] = "outro_summary"
        last_sc["scene_title"] = "DISTRIBUTED CRAFT"

    plan["brand_watermark"] = ""
    plan["ambient_sfx"] = True
    plan["outro_cta"] = "Subscribe to Distributed Craft for more backend deep dives."
    plan["slug"] = slug
    plan["topic"] = req.topic
    plan["context"] = req.context
    plan["target_minutes"] = mins
    full_script = "\n\n".join(s.get("narration", "") for s in plan["scenes"])
    plan["retention"] = simulate_retention_logic(req.topic, full_script, "YouTube", token=x_user_token)
    with open(os.path.join(pdir, "plan.json"), "w") as f:
        json.dump(plan, f, indent=2)
    log_activity(x_user_token, "module3_script", "generate_script", topic_or_context=req.topic, slug=slug, payload=plan)
    upsert_project_state(
        x_user_token,
        slug=slug,
        title=req.topic,
        status="working_on",
        last_module="module3_script",
        last_action="script_ready",
        meta={"scene_count": len(plan["scenes"]), "retention_score": plan["retention"].get("overall_retention_score")},
    )
    return plan
