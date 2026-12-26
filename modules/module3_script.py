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


def _subject_from_topic(topic: str) -> str:
    s = re.sub(r"^(?:what\s+is\s+|how\s+does\s+|intro\s+to\s+)", "", str(topic or "").strip(), flags=re.IGNORECASE)
    s = re.sub(r"[?!.]+$", "", s).strip()
    return s or str(topic or "System").strip()


def _obsidian_blueprint_fallback(topic: str, context: str, mins: int) -> dict:
    """Build a crisp 8-slide Obsidian Glass technical explainer blueprint for any backend topic."""
    subj = _subject_from_topic(topic)
    low = f"{topic} {context}".lower()
    is_db = any(k in low for k in ("database", "postgres", "mysql", "sql", "sqlite", "mongo", "dynamo"))
    is_queue = any(k in low for k in ("kafka", "queue", "rabbit", "stream", "pulsar", "event"))

    if is_db:
        s1_left = {"id": "raw", "label": "Flat Files (Slow Scan)", "sublabel": "FULL FILE SEEK", "accent": "#f59e0b"}
        s1_right = {"id": "db", "label": f"{subj} Indexes (Fast)", "sublabel": "STRUCTURED LOOKUP", "accent": "#10b981"}
        s1_vo = f"Reading raw files forces applications to scan every line from disk. A {subj.lower()} organizes records with indexes—giving you reliable, millisecond queries."
        s2_kps = ["Tables & Schemas", "B-Tree Indexes", "Query Planner", "Write-Ahead Log"]
        s2_callout = 'SELECT id, name FROM users WHERE id = 42;'
        s2_vo = f"At its core, a {subj.lower()} pairs structured storage with fast B-tree indexes, a query planner, and a write-ahead log so reads and writes stay consistent."
        s3_kps = ["Transactions", "User Profiles", "Analytics", "Audit Logs"]
        s3_vo = f"Teams rely on {subj.lower()} systems for ACID transactions, storing user accounts, powering product analytics, and keeping tamper-safe audit logs."
        s4_nodes = [
            {"id": "q", "label": "SQL Query", "sublabel": "CLIENT REQUEST", "accent": "#66fcf1"},
            {"id": "plan", "label": "Index Lookup", "sublabel": "QUERY PLANNER", "accent": "#10b981"},
            {"id": "res", "label": "Verified Rows", "sublabel": "ACID COMMIT", "accent": "#38bdf8"},
        ]
        s4_vo = f"When a query arrives, the planner picks an index, fetches matching pages in milliseconds, and commits changes safely without corrupting concurrent writes."
        s6_shards = [
            {"id": "s1", "label": "Shard / Node 1", "sublabel": "RANGE A - H", "accent": "#10b981"},
            {"id": "s2", "label": "Shard / Node 2", "sublabel": "RANGE I - P", "accent": "#66fcf1"},
            {"id": "s3", "label": "Shard / Node 3", "sublabel": "RANGE Q - Z", "accent": "#10b981"},
        ]
    elif is_queue:
        s1_left = {"id": "tight", "label": "Tight Coupling (Fragile)", "sublabel": "BLOCKING RPC", "accent": "#f59e0b"}
        s1_right = {"id": "async", "label": f"{subj} Log (Resilient)", "sublabel": "DECOUPLED STREAM", "accent": "#10b981"}
        s1_vo = f"Direct service-to-service calls stall whenever traffic spikes. {subj} buffers events in an append-only log—decoupling producers from downstream consumers."
        s2_kps = ["Topics", "Partitions", "Offsets", "Consumer Groups"]
        s2_callout = "topic: orders | partition: 2 | offset: 1048"
        s2_vo = f"At its core, {subj} organizes events into topics split across ordered partitions, tracking each consumer group's exact offset checkpoint."
        s3_kps = ["Event Streaming", "Async Jobs", "Log Aggregation", "CDC Sync"]
        s3_vo = f"Engineering teams use {subj} for real-time event streaming, background job queues, centralized log pipelines, and change data capture."
        s4_nodes = [
            {"id": "p", "label": "Producer", "sublabel": "APPEND EVENT", "accent": "#66fcf1"},
            {"id": "b", "label": "Partition Log", "sublabel": "SEQUENTIAL DISK", "accent": "#10b981"},
            {"id": "c", "label": "Consumer", "sublabel": "PARALLEL READ", "accent": "#38bdf8"},
        ]
        s4_vo = f"Producers append batches sequentially to partition logs while independent consumers read at their own pace with consistently low latency."
        s6_shards = [
            {"id": "s1", "label": "Partition 0", "sublabel": "KEYS A - H", "accent": "#10b981"},
            {"id": "s2", "label": "Partition 1", "sublabel": "KEYS I - P", "accent": "#66fcf1"},
            {"id": "s3", "label": "Partition 2", "sublabel": "KEYS Q - Z", "accent": "#10b981"},
        ]
    else:
        s1_left = {"id": "manual", "label": "Ad-Hoc Path (Slow)", "sublabel": "SINGLE BOTTLENECK", "accent": "#f59e0b"}
        s1_right = {"id": "opt", "label": f"App → {subj} (Fast)", "sublabel": "OPTIMIZED ENGINE", "accent": "#10b981"}
        s1_vo = f"Traditional setups slow down under heavy load and manual coordination. {subj} streamlines execution—delivering predictable latency and cleaner scale."
        s2_kps = ["Core Engine", "State Store", "Routing Layer", "Metadata Log"]
        s2_callout = f"{subj.lower().replace(' ', '_')}.execute(key='user:42')"
        s2_vo = f"At its core, {subj} combines a lightweight execution engine, fast state lookup, smart routing, and a durable metadata log."
        s3_kps = ["High Throughput", "Low Latency", "Data Sync", "Real-Time APIs"]
        s3_vo = f"Developers adopt {subj} for high-throughput services, low-latency lookups, reliable state sync, and responsive real-time APIs."
        s4_nodes = [
            {"id": "req", "label": "Request", "sublabel": "CLIENT CALL", "accent": "#66fcf1"},
            {"id": "eng", "label": f"{subj} Core", "sublabel": "FAST EXECUTION", "accent": "#10b981"},
            {"id": "res", "label": "Instant Response", "sublabel": "LOW LATENCY", "accent": "#38bdf8"},
        ]
        s4_vo = f"Requests flow cleanly through {subj}'s core engine with minimal lock contention, keeping response times predictable even during traffic bursts."
        s6_shards = [
            {"id": "s1", "label": "Shard / Node 1", "sublabel": "RANGE 1 - 33%", "accent": "#10b981"},
            {"id": "s2", "label": "Shard / Node 2", "sublabel": "RANGE 34 - 66%", "accent": "#66fcf1"},
            {"id": "s3", "label": "Shard / Node 3", "sublabel": "RANGE 67 - 100%", "accent": "#10b981"},
        ]

    scenes = [
        {
            "id": 1,
            "clip": "1.mp4",
            "scene_title": f"WHAT IS {subj.upper()}?",
            "archetype": "comparison_split",
            "key_points": [s1_left["label"], s1_right["label"]],
            "nodes": [s1_left, s1_right],
            "narration": s1_vo,
            "visual_prompt": f"Obsidian split comparison: {s1_left['label']} vs {s1_right['label']}.",
        },
        {
            "id": 2,
            "clip": "2.mp4",
            "scene_title": "CORE ARCHITECTURE",
            "archetype": "stacked_anatomy",
            "key_points": s2_kps,
            "callout": s2_callout,
            "narration": s2_vo,
            "visual_prompt": f"Key/core lookup diagram branching into 4 slots + callout {s2_callout}.",
        },
        {
            "id": 3,
            "clip": "3.mp4",
            "scene_title": "REAL-WORLD USE CASES",
            "archetype": "roadmap",
            "key_points": s3_kps,
            "narration": s3_vo,
            "visual_prompt": "4 frosted glass icon cards in 2x2 grid.",
        },
        {
            "id": 4,
            "clip": "4.mp4",
            "scene_title": "HOW IT EXECUTES",
            "archetype": "concept_pill_flow",
            "key_points": [n["label"] for n in s4_nodes],
            "nodes": s4_nodes,
            "narration": s4_vo,
            "visual_prompt": "3-step horizontal flow pipeline with glowing connectors.",
        },
        {
            "id": 5,
            "clip": "5.mp4",
            "scene_title": "ECOSYSTEM",
            "archetype": "cluster_hub",
            "key_points": [subj[:20], "Python", "Java", "Node.js", "Go", "Ruby"],
            "nodes": [
                {"id": "hub", "label": subj[:20], "accent": "#66fcf1"},
                {"id": "py", "label": "Python", "accent": "#66fcf1"},
                {"id": "java", "label": "Java", "accent": "#10b981"},
                {"id": "node", "label": "Node.js", "accent": "#66fcf1"},
                {"id": "go", "label": "Go", "accent": "#10b981"},
                {"id": "rb", "label": "Ruby", "accent": "#66fcf1"},
            ],
            "narration": f"It integrates cleanly with mature SDKs for Python, Java, Node.js, Go, and Ruby—so you can drop {subj} into an existing stack in minutes.",
            "visual_prompt": f"Central {subj} hub connected to Python, Java, Node.js, Go, Ruby icons revealing as spoken.",
        },
        {
            "id": 6,
            "clip": "6.mp4",
            "scene_title": "SCALABILITY",
            "archetype": "partition_grid",
            "key_points": ["Smart Client (Routing)", *[s["label"] for s in s6_shards]],
            "nodes": [{"id": "router", "label": "Smart Client (Routing)", "sublabel": "HORIZONTAL SHARDING", "accent": "#66fcf1"}, *s6_shards],
            "narration": f"When a single machine isn't enough, {subj} scales horizontally through partitioning—splitting workloads across distributed nodes automatically.",
            "visual_prompt": "Smart Client branching cleanly into 3 Shard / Node boxes.",
        },
        {
            "id": 7,
            "clip": "7.mp4",
            "scene_title": "RELIABILITY",
            "archetype": "offset_timeline",
            "key_points": ["Primary Node", "Replica Node 1", "Replica Node 2", "Disk Persistence"],
            "nodes": [
                {"id": "pri", "label": "Primary Node", "sublabel": "READ / WRITE", "accent": "#66fcf1"},
                {"id": "rep1", "label": "Replica Node 1", "sublabel": "AUTO FAILOVER", "accent": "#10b981"},
                {"id": "rep2", "label": "Replica Node 2", "sublabel": "ASYNC REPLICATION", "accent": "#10b981"},
                {"id": "disk", "label": "Disk Persistence", "sublabel": "WAL & SNAPSHOTS", "accent": "#38bdf8"},
            ],
            "narration": f"Production workloads demand durability. {subj} pairs disk persistence with primary-replica replication and automatic failover to stay online.",
            "visual_prompt": "Primary Node arrows to Replica Nodes plus Disk Persistence underneath.",
        },
        {
            "id": 8,
            "clip": "8.mp4",
            "scene_title": "DISTRIBUTED CRAFT",
            "archetype": "outro_summary",
            "key_points": ["Distributed Craft"],
            "narration": f"Structured, scalable, and built for real-world traffic—that's {subj} in under two minutes. Subscribe to Distributed Craft for more backend deep dives.",
            "visual_prompt": "Clean Distributed Craft end screen with logo and glowing Subscribe CTA.",
        },
    ]
    return {
        "header_title": subj.upper()[:24],
        "header_badge": f"{(context or 'SYSTEM DESIGN').upper()[:24]}",
        "youtube_title": f"{topic} — Visual Architecture Breakdown",
        "youtube_description": f"Visual breakdown of {topic}: architecture, use cases, scalability, and reliability.\n\n#SystemDesign #DistributedCraft",
        "youtube_tags": f"{topic.lower()}, system design, backend architecture, distributed craft",
        "instagram_caption": f"{topic} explained visually. Subscribe to Distributed Craft!",
        "scenes": scenes,
    }


def _run_module3_script(req: ScriptReq, x_user_token: Optional[str] = None):
    raise_if_cancelled()
    from modules.module_templates import DEFAULT_GO_TO_TEMPLATE_ID, get_default_template_id

    slug = slugify(req.topic)
    pdir = os.path.join(PROJECTS_DIR, slug)
    os.makedirs(os.path.join(pdir, "clips"), exist_ok=True)

    mins = max(1, min(10, req.target_minutes))
    active_tpl_id = (req.template_id or "").strip() or get_default_template_id()
    use_blueprint = (active_tpl_id == DEFAULT_GO_TO_TEMPLATE_ID) and (req.template_id is not None or mins >= 2)
    est_scenes = 8 if use_blueprint else max(5, mins * 6)

    grounded_notes = (req.source_notes or "").strip()
    if not grounded_notes and (req.source_url or "").strip():
        try:
            grounded_notes = ingest_source_url(req.source_url).get("summary_text", "")
        except Exception:
            grounded_notes = ""

    source_block = f"\n\nGrounded Source Material (use exact facts, components, and numbers from this):\n{grounded_notes[:3000]}\n" if grounded_notes else ""

    blueprint_instructions = ""
    if use_blueprint:
        blueprint_instructions = """
Follow the 8-Slide Obsidian Glass Tech Blueprint strictly:
- Slide 1: "WHAT IS <TOPIC>?" | archetype "comparison_split" | 2 nodes comparing Legacy/Slow path vs <Topic>/Fast path.
- Slide 2: "CORE ARCHITECTURE" | archetype "stacked_anatomy" | 4 key_points (3-5 words each) + 1 concrete "callout" example (e.g. a real SQL query, CLI command, or key lookup).
- Slide 3: "REAL-WORLD USE CASES" | archetype "roadmap" | 4 key_points (1-3 words each) for 4 icon cards.
- Slide 4: "HOW IT EXECUTES" (or "WHY IT'S FAST") | archetype "concept_pill_flow" | 3 horizontal flow nodes with short sublabels.
- Slide 5: "ECOSYSTEM" | archetype "cluster_hub" | nodes: [central <Topic> hub, 4-5 real stack languages/integrations].
- Slide 6: "SCALABILITY" | archetype "partition_grid" | nodes: [1 Smart Client / Router node, 3 Shard / Node boxes with ranges in sublabel].
- Slide 7: "RELIABILITY" | archetype "offset_timeline" | nodes: [Primary Node, Replica Node 1, Replica Node 2 (ASYNC REPLICATION), Disk Persistence].
- Slide 8: "DISTRIBUTED CRAFT" | archetype "outro_summary" | narration ends with "Subscribe to Distributed Craft for more backend deep dives."
"""

    prompt = f"""Create a production-grade visual explainer script for "{req.topic}" (context: "{req.context}", focus angle: "{req.gap_angle}").{source_block}
Target length: {mins} minute(s) = EXACTLY {est_scenes} scenes (beats) optimized for clean 2D obsidian frosted-glass HyperFrames animation.
{blueprint_instructions}
Each scene's narration MUST be 18-28 spoken words at natural +0% pace with concrete technical depth.
Each scene MUST pick a fitting visual archetype from:
intro_hero | cluster_hub | roadmap | concept_pill_flow | stacked_anatomy | partition_grid | offset_timeline | comparison_split | outro_summary
(Every scene_title MUST be unique and UPPERCASE. Never put truncated VO sentences, 'Stage N', 'CURSOR', 'PAYLOAD', or duplicate labels in key_points/nodes — keep all card/node labels strictly 3-5 words.)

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
      "scene_title": "WHAT IS EXAMPLE?",
      "archetype": "comparison_split",
      "key_points": ["Legacy Path (Slow)", "Modern Path (Fast)"],
      "nodes": [{{"id": "n1", "label": "Legacy Path (Slow)", "sublabel": "DISK SCAN"}}, {{"id": "n2", "label": "Modern Path (Fast)", "sublabel": "INDEXED"}}],
      "callout": "",
      "narration": "18-28 words of concrete technical spoken narration.",
      "visual_prompt": "Clean obsidian frosted-glass 2D vector layout."
    }}
  ]
}}"""
    from core.db import emit_step_log
    emit_step_log(f"Prepared {est_scenes}-scene prompt structure for '{req.topic}' (template: {active_tpl_id}) — searching/generating content...")
    plan = None
    raw = call_llm(prompt, json_mode=True, token=x_user_token)
    if raw:
        try:
            plan = json.loads(raw)
            emit_step_log(f"Parsed {len(plan.get('scenes') or [])} structured scenes from LLM JSON")
        except Exception:
            plan = None

    if not plan or "scenes" not in plan:
        if use_blueprint:
            emit_step_log("Using verified 8-Slide Obsidian Glass Blueprint storyboard fallback")
            plan = _obsidian_blueprint_fallback(req.topic, req.context, mins)
        else:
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
                 f"That is how {req.topic} scales cleanly: deterministic shards, single-hop routing, gossip heartbeats, and quorum failover. Subscribe to Distributed Craft for more backend deep dives.",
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

    plan["template_id"] = active_tpl_id
    plan["brand_watermark"] = ""
    plan["ambient_sfx"] = True
    plan["reveal_sfx"] = True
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
