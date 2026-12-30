"""Module 3: Dynamic 10s-per-Scene Script & Gemini Prompt Synthesizer."""
import json
import os
import re
import urllib.request
from html.parser import HTMLParser
from typing import Any, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Header, HTTPException

from core.cancel_registry import TaskCancelledError, raise_if_cancelled, set_task_progress, task_scope
from core.config import PROJECTS_DIR, slugify
from core.db import get_channel_project, link_video_to_channel_project, log_activity, upsert_project_state
from core.llm import call_llm
from core.schemas import CreatorAngleSuggestReq, ScriptReq, UrlIngestReq
from scripts_and_prompts.retention_checker import simulate_retention_logic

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


def _is_kids_learning_topic(topic: str, context: str = "") -> bool:
    blob = f"{topic} {context}".lower()
    if re.search(r"\b\d+\s*\+\s*\d+\b", blob):
        return True
    kids_terms = (
        "kids", "child", "children", "preschool", "kindergarten", "abcd", "alphabet",
        "phonics", "123", "learn to count", "counting", "addition", "english speaking",
        "spoken english", "study content", "kids learning", "max the glow train",
    )
    return any(t in blob for t in kids_terms)


def _kids_learning_fallback(topic: str, context: str, mins: int) -> dict:
    """Build an interactive Kids Study / Learning storyboard (Math, ABCD, 123, English Speaking)."""
    low = f"{topic} {context}".lower()
    m_add = re.search(r"(\d{1,2})\s*(?:\+|plus|add(?:s|ed)?\s*(?:to|with)?)\s*(\d{1,2})", low)
    is_english = any(k in low for k in ("english", "speaking", "sentence", "conversation", "grammar", "hello"))
    is_abc = any(k in low for k in ("abc", "alphabet", "phonics", "letter"))
    is_math = bool(m_add or any(k in low for k in ("add", "plus", "sum", "math", "count", "123", "number")))

    if is_english and not m_add:
        scenes = [
            {
                "id": 1, "clip": "1.mp4",
                "scene_title": "ENGLISH SPEAKING CLUB",
                "archetype": "intro_hero",
                "subtitle": "Listen, Smile & Speak Clearly",
                "key_points": ["Daily Greetings", "Polite Words", "Easy Sentences"],
                "narration": f"Welcome to {topic}! Today we will practice friendly everyday English phrases together—listen closely and repeat each line out loud.",
                "visual_prompt": "Bright storybook welcome card for kids English speaking practice.",
            },
            {
                "id": 2, "clip": "2.mp4",
                "scene_title": "GREETING A FRIEND",
                "archetype": "kids_english_speak",
                "key_points": ["Hello! How are you?", "I am happy, thank you!"],
                "cards": [
                    {"role": "ASK", "text": "Hello! How are you?", "color": "#0284c7"},
                    {"role": "REPLY", "text": "I am happy, thank you!", "color": "#16a34a"},
                    {"role": "PRACTICE", "text": "Say it out loud now!", "color": "#f59e0b"},
                ],
                "narration": "When you meet a friend, smile and ask: Hello! How are you? And you can answer warmly: I am happy, thank you!",
                "visual_prompt": "Interactive speech bubbles for greeting practice.",
            },
            {
                "id": 3, "clip": "3.mp4",
                "scene_title": "MAGIC POLITE WORDS",
                "archetype": "kids_alphabet_cards",
                "key_points": ["Please", "Thank You", "Sorry", "Excuse Me"],
                "cards": [
                    {"badge": "1", "word": "Please", "sub": "ASK KINDLY", "icon": "star", "color": "#0284c7"},
                    {"badge": "2", "word": "Thank You", "sub": "SHOW GRATITUDE", "icon": "heart", "color": "#ec4899"},
                    {"badge": "3", "word": "Excuse Me", "sub": "GET ATTENTION", "icon": "sun", "color": "#f59e0b"},
                    {"badge": "4", "word": "You're Welcome", "sub": "KIND REPLY", "icon": "book", "color": "#16a34a"},
                ],
                "narration": "Polite magic words make every conversation shine: Please when you ask, Thank You when someone helps, and Excuse Me to be kind.",
                "visual_prompt": "Colorful flashcards for polite English phrases.",
            },
            {
                "id": 4, "clip": "4.mp4",
                "scene_title": "INTRODUCING YOURSELF",
                "archetype": "kids_english_speak",
                "key_points": ["What is your name?", "My name is Max!"],
                "cards": [
                    {"role": "ASK", "text": "What is your name?", "color": "#0284c7"},
                    {"role": "REPLY", "text": "My name is Max!", "color": "#16a34a"},
                    {"role": "PRACTICE", "text": "Now say your name!", "color": "#f59e0b"},
                ],
                "narration": "Practice introducing yourself clearly: What is your name? Say it with confidence: My name is Max!",
                "visual_prompt": "Speech practice bubbles for introducing yourself.",
            },
            {
                "id": 5, "clip": "5.mp4",
                "scene_title": "SAYING GOODBYE",
                "archetype": "kids_english_speak",
                "key_points": ["See you soon!", "Have a great day!"],
                "cards": [
                    {"role": "ASK", "text": "Goodbye! See you tomorrow!", "color": "#0284c7"},
                    {"role": "REPLY", "text": "Have a great day!", "color": "#16a34a"},
                    {"role": "PRACTICE", "text": "Wave and repeat!", "color": "#f59e0b"},
                ],
                "narration": "Before you head home, wave kindly and say: See you tomorrow! Have a great day!",
                "visual_prompt": "Friendly goodbye speaking dialogue cards.",
            },
            {
                "id": 6, "clip": "6.mp4",
                "scene_title": "DISTRIBUTED CRAFT",
                "archetype": "outro_summary",
                "key_points": ["Great Job Speaking!"],
                "narration": "Awesome speaking practice today! Keep repeating your English sentences every day, and subscribe to Distributed Craft for more fun lessons.",
                "visual_prompt": "Bright kids celebration end screen.",
            },
        ]
    elif is_abc and not m_add:
        scenes = [
            {
                "id": 1, "clip": "1.mp4",
                "scene_title": "LEARN YOUR A B C D",
                "archetype": "intro_hero",
                "subtitle": "Letters, Sounds & Fun Words",
                "key_points": ["Letter A & B", "Letter C & D", "Sound It Out"],
                "narration": f"Welcome to {topic}! Let us explore letters, phonics sounds, and fun picture words step by step.",
                "visual_prompt": "Playful storybook welcome card for learning ABCD.",
            },
            {
                "id": 2, "clip": "2.mp4",
                "scene_title": "A IS FOR APPLE",
                "archetype": "kids_alphabet_cards",
                "key_points": ["Aa — Apple", "Bb — Ball"],
                "cards": [
                    {"badge": "Aa", "word": "Apple", "sub": "AH SOUND", "icon": "apple", "color": "#ef4444"},
                    {"badge": "Bb", "word": "Ball", "sub": "BUH SOUND", "icon": "ball", "color": "#0284c7"},
                ],
                "narration": "A makes the ah sound—A is for crisp red Apple! B makes the buh sound—B is for bouncy blue Ball!",
                "visual_prompt": "Large bright flashcards for Aa Apple and Bb Ball.",
            },
            {
                "id": 3, "clip": "3.mp4",
                "scene_title": "C IS FOR CAT",
                "archetype": "kids_alphabet_cards",
                "key_points": ["Cc — Cat", "Dd — Dog"],
                "cards": [
                    {"badge": "Cc", "word": "Cat", "sub": "KUH SOUND", "icon": "cat", "color": "#f59e0b"},
                    {"badge": "Dd", "word": "Dog", "sub": "DUH SOUND", "icon": "star", "color": "#16a34a"},
                ],
                "narration": "C makes the kuh sound—C is for cute Cat! D makes the duh sound—D is for friendly Dog!",
                "visual_prompt": "Bright phonics cards for Cc Cat and Dd Dog.",
            },
            {
                "id": 4, "clip": "4.mp4",
                "scene_title": "SAY A B C D TOGETHER",
                "archetype": "kids_alphabet_cards",
                "key_points": ["A — Apple", "B — Ball", "C — Cat", "D — Dog"],
                "cards": [
                    {"badge": "A", "word": "Apple", "sub": "1ST LETTER", "icon": "apple", "color": "#ef4444"},
                    {"badge": "B", "word": "Ball", "sub": "2ND LETTER", "icon": "ball", "color": "#0284c7"},
                    {"badge": "C", "word": "Cat", "sub": "3RD LETTER", "icon": "cat", "color": "#f59e0b"},
                    {"badge": "D", "word": "Dog", "sub": "4TH LETTER", "icon": "star", "color": "#16a34a"},
                ],
                "narration": "Now say all four letters out loud together: A for Apple, B for Ball, C for Cat, and D for Dog!",
                "visual_prompt": "4-card A B C D recap grid.",
            },
            {
                "id": 5, "clip": "5.mp4",
                "scene_title": "COUNT ONE TWO THREE",
                "archetype": "kids_counting_grid",
                "key_points": ["1 Star", "2 Stars", "3 Stars"],
                "cards": [
                    {"num": 1, "label": "One", "icon": "star", "color": "#ef4444"},
                    {"num": 2, "label": "Two", "icon": "star", "color": "#0284c7"},
                    {"num": 3, "label": "Three", "icon": "star", "color": "#16a34a"},
                ],
                "narration": "Bonus counting round! Count the glowing stars with me: one star, two stars, and three bright stars!",
                "visual_prompt": "Interactive 1 2 3 counting stars board.",
            },
            {
                "id": 6, "clip": "6.mp4",
                "scene_title": "DISTRIBUTED CRAFT",
                "archetype": "outro_summary",
                "key_points": ["Alphabet Superstar!"],
                "narration": "You learned A, B, C, and D like a superstar! Keep practicing every day and subscribe to Distributed Craft for more learning adventures.",
                "visual_prompt": "Bright kids end screen with Distributed Craft logo.",
            },
        ]
    else:
        a = int(m_add.group(1)) if m_add else 1
        b = int(m_add.group(2)) if m_add else 2
        a = max(1, min(6, a))
        b = max(1, min(6, b))
        res = a + b
        a2 = min(5, a + 1)
        b2 = min(4, b)
        res2 = a2 + b2
        scenes = [
            {
                "id": 1, "clip": "1.mp4",
                "scene_title": f"HOW {a} + {b} MAKES {res}",
                "archetype": "intro_hero",
                "subtitle": "Interactive Visual Math for Kids",
                "key_points": [f"Count {a}", f"Add {b} More", f"Make {res}!"],
                "narration": f"Hi friends! Today we are learning how {a} plus {b} adds together to make {res} using fun interactive pictures.",
                "visual_prompt": f"Bright storybook intro for learning {a} + {b} = {res}.",
            },
            {
                "id": 2, "clip": "2.mp4",
                "scene_title": "STEP 1 COUNT NUMBERS",
                "archetype": "kids_counting_grid",
                "key_points": ["1 Apple", "2 Apples", "3 Apples"],
                "cards": [
                    {"num": 1, "label": "One", "icon": "apple", "color": "#ef4444"},
                    {"num": 2, "label": "Two", "icon": "apple", "color": "#0284c7"},
                    {"num": 3, "label": "Three", "icon": "apple", "color": "#16a34a"},
                ],
                "narration": "First, let us count out loud together: one shiny apple, two shiny apples, and three shiny apples!",
                "visual_prompt": "Interactive 1 2 3 counting board with apples.",
            },
            {
                "id": 3, "clip": "3.mp4",
                "scene_title": f"VISUAL ADDITION {a} + {b}",
                "archetype": "kids_math_add",
                "key_points": [f"{a} Red Apples", f"Plus {b} More", f"Equals {res} Apples"],
                "math": {"a": a, "b": b, "op": "+", "result": res, "item": "apple"},
                "narration": f"Imagine you have {a} sweet apple on the left, and your friend gives you {b} more apples on the right. Count them all together: one, two, three—that equals {res}!",
                "visual_prompt": f"Visual addition tray showing {a} apples plus {b} apples equals {res} apples.",
            },
            {
                "id": 4, "clip": "4.mp4",
                "scene_title": "PRACTICE WITH STARS",
                "archetype": "kids_math_add",
                "key_points": [f"{a2} Gold Stars", f"Plus {b2} More", f"Equals {res2} Stars"],
                "math": {"a": a2, "b": b2, "op": "+", "result": res2, "item": "star"},
                "narration": f"Now let us try one more with golden stars! Put {a2} bright stars together with {b2} more stars, and together you get {res2} shining stars!",
                "visual_prompt": f"Visual addition board showing {a2} stars plus {b2} stars equals {res2} stars.",
            },
            {
                "id": 5, "clip": "5.mp4",
                "scene_title": "SAY THE EQUATION",
                "archetype": "kids_english_speak",
                "key_points": [f"{a} plus {b} equals {res}", "Great counting!"],
                "cards": [
                    {"role": "ASK", "text": f"What is {a} plus {b}?", "color": "#0284c7"},
                    {"role": "REPLY", "text": f"{a} plus {b} equals {res}!", "color": "#16a34a"},
                    {"role": "PRACTICE", "text": "Say it out loud!", "color": "#f59e0b"},
                ],
                "narration": f"Let us say the math sentence out loud together: What is {a} plus {b}? {a} plus {b} equals {res}!",
                "visual_prompt": "Interactive call-and-response math sentence cards.",
            },
            {
                "id": 6, "clip": "6.mp4",
                "scene_title": "DISTRIBUTED CRAFT",
                "archetype": "outro_summary",
                "key_points": ["Math Superstar!"],
                "narration": f"You did amazing today learning how {a} plus {b} equals {res}! Subscribe to Distributed Craft for more fun kids study videos.",
                "visual_prompt": "Warm bright kids learning celebration end screen.",
            },
        ]

    return {
        "header_title": topic.upper()[:28],
        "header_badge": "KIDS STUDY STUDIO",
        "visual_style": "kids_learning_2d",
        "outro_cta": "Great Job! Subscribe to Distributed Craft for More Lessons!",
        "youtube_title": f"{topic} | Fun Interactive Kids Learning Video",
        "youtube_description": f"Interactive visual lesson for kids: {topic}.\n\n#KidsLearning #EarlyEducation #DistributedCraft",
        "youtube_tags": f"{topic.lower()}, kids learning, early education, visual math, abcd, 123, english speaking",
        "instagram_caption": f"Fun visual learning for kids: {topic}! Subscribe to Distributed Craft!",
        "scenes": scenes,
    }


def _obsidian_extended_chapters(subj: str) -> list[dict]:
    """Generate distinct progressive Obsidian Glass deep-dive slides beyond the core 7 beats."""
    specs = [
        ("WRITE PATH FLOW", "concept_pill_flow",
         ["Client Write", "Log Append", "Ack & Commit"],
         [{"id": "w1", "label": "Client Write", "sublabel": "REQUEST IN", "accent": "#66fcf1"},
          {"id": "w2", "label": f"{subj[:14]} Log", "sublabel": "DURABLE APPEND", "accent": "#10b981"},
          {"id": "w3", "label": "Ack Response", "sublabel": "QUORUM SAFE", "accent": "#38bdf8"}],
         f"Every incoming mutation enters the write path cleanly—validated first, appended sequentially to durable storage, and acknowledged only after quorum safety."),
        ("READ PATH & CACHING", "comparison_split",
         ["Cold Disk Read", "Warm Memory Hit"],
         [{"id": "c1", "label": "Cold Disk Seek (Slow)", "sublabel": "CACHE MISS", "accent": "#f59e0b"},
          {"id": "c2", "label": f"{subj[:14]} Hot Cache", "sublabel": "SUB-MS HIT", "accent": "#10b981"}],
         f"Reads hit hot in-memory structures before touching disk, cutting tail latency dramatically when working sets fit in RAM."),
        ("MEMORY & INDEX LAYOUT", "stacked_anatomy",
         ["Page Alignment", "Hash Buckets", "Bloom Filters", "Eviction Ring"],
         [],
         f"Inside {subj}, aligned pages, bloom filters, and bounded eviction keep lookup overhead constant even as total record counts climb."),
        ("CONNECTION POOLING", "concept_pill_flow",
         ["Worker Pool", "Multiplex Socket", "Fast Reuse"],
         [{"id": "cp1", "label": "App Workers", "sublabel": "BOUNDED POOL", "accent": "#66fcf1"},
          {"id": "cp2", "label": "Socket Mux", "sublabel": "ZERO HANDSHAKE", "accent": "#10b981"},
          {"id": "cp3", "label": f"{subj[:14]} Engine", "sublabel": "STEADY CPU", "accent": "#38bdf8"}],
         f"Persistent connection pools eliminate repeated TLS handshakes and prevent idle client sockets from exhausting {subj} server threads."),
        ("CONCURRENCY & LOCKS", "comparison_split",
         ["Coarse Mutex", "Lock-Free Shards"],
         [{"id": "lk1", "label": "Global Lock Contention", "sublabel": "THREAD STALLS", "accent": "#f59e0b"},
          {"id": "lk2", "label": "Shard-Local State", "sublabel": "PARALLEL CORES", "accent": "#10b981"}],
         f"Instead of blocking on a single global mutex, {subj} partitions ownership across cores so concurrent requests run without stepping on each other."),
        ("CONSENSUS & QUORUM", "partition_grid",
         ["Coordinator", "Vote Node A", "Vote Node B", "Vote Node C"],
         [{"id": "q0", "label": "Coordinator", "sublabel": "MAJORITY N/2+1", "accent": "#66fcf1"},
          {"id": "q1", "label": "Node A (Ack)", "sublabel": "QUORUM MEMBER", "accent": "#10b981"},
          {"id": "q2", "label": "Node B (Ack)", "sublabel": "QUORUM MEMBER", "accent": "#10b981"},
          {"id": "q3", "label": "Node C (Lagging)", "sublabel": "ASYNC CATCHUP", "accent": "#f59e0b"}],
         f"Quorum coordination guarantees majority agreement across replicas before confirming state transitions—preventing silent split-brain divergence."),
        ("BACKPRESSURE CONTROL", "concept_pill_flow",
         ["Burst Arrival", "Bounded Queue", "Rate Shedding"],
         [{"id": "bp1", "label": "Traffic Spike", "sublabel": "10X INGRESS", "accent": "#f59e0b"},
          {"id": "bp2", "label": "Token Bucket", "sublabel": "FAIR QUEUE", "accent": "#66fcf1"},
          {"id": "bp3", "label": "Healthy Core", "sublabel": "ZERO OOM", "accent": "#10b981"}],
         f"Bounded queues and early rate shedding stop runaway bursts from triggering memory exhaustion across {subj} workers."),
        ("BATCHING & PIPELINING", "roadmap",
         ["Group Commits", "Frame Pipelining", "Zero-Copy Buffers", "Amortized I/O"],
         [],
         f"Combining group commits with request pipelining amortizes kernel syscalls and disk fsync costs across hundreds of operations."),
        ("SERIALIZATION OVERHEAD", "stacked_anatomy",
         ["Compact Binary Wire", "Schema Versioning", "Zero Alloc Parse", "Compression Frame"],
         [],
         f"A compact binary wire format avoids expensive JSON reflection on hot paths while keeping schema upgrades backwards compatible."),
        ("HOT SHARD MITIGATION", "partition_grid",
         ["Adaptive Router", "Hot Key Split", "Read Replicas", "Local Cache"],
         [{"id": "hs0", "label": "Skewed Key Detector", "sublabel": "TRAFFIC GUARD", "accent": "#f59e0b"},
          {"id": "hs1", "label": "Salted Sub-Keys", "sublabel": "SPREAD WRITES", "accent": "#10b981"},
          {"id": "hs2", "label": "Read Follower", "sublabel": "OFFLOAD BURST", "accent": "#66fcf1"},
          {"id": "hs3", "label": "Edge TTL Cache", "sublabel": "SHIELD CORE", "accent": "#38bdf8"}],
         f"When one viral key saturates a single partition, key salting and short-TTL edge caching spread load evenly before queues back up."),
        ("REBALANCING & SCALING", "offset_timeline",
         ["Cluster Snapshot", "Stream Delta", "Range Handover", "Drain Old Node"],
         [{"id": "rb1", "label": "Snapshot Transfer", "sublabel": "ZERO DOWNTIME", "accent": "#66fcf1"},
          {"id": "rb2", "label": "Delta Catch-Up", "sublabel": "STREAM SYNC", "accent": "#10b981"},
          {"id": "rb3", "label": "Atomic Cutover", "sublabel": "ROUTE UPDATE", "accent": "#38bdf8"},
          {"id": "rb4", "label": "Retire Source", "sublabel": "CLEAN DRAIN", "accent": "#10b981"}],
         f"Live rebalancing streams background snapshots and deltas before atomically flipping routing tables—scaling {subj} capacity with zero outage."),
        ("FAILURE DETECTION", "concept_pill_flow",
         ["Gossip Heartbeat", "Phi Accrual Check", "Isolate Node"],
         [{"id": "fd1", "label": "Gossip Ping", "sublabel": "EVERY 100MS", "accent": "#66fcf1"},
          {"id": "fd2", "label": "Jitter Window", "sublabel": "AVOID FALSE HIT", "accent": "#f59e0b"},
          {"id": "fd3", "label": "Safe Eviction", "sublabel": "FENCE STALE", "accent": "#10b981"}],
         f"Heartbeats paired with adaptive jitter windows detect dead nodes quickly without triggering false failovers during brief GC pauses."),
        ("SPLIT-BRAIN GUARDRAILS", "comparison_split",
         ["Two Active Leaders", "Epoch Fencing Token"],
         [{"id": "sb1", "label": "Stale Leader Writes", "sublabel": "DATA CORRUPTION", "accent": "#f59e0b"},
          {"id": "sb2", "label": "Monotonic Epoch Fence", "sublabel": "STALE REJECTED", "accent": "#10b981"}],
         f"Monotonic fencing tokens ensure a paused former leader cannot overwrite fresher commits after network partitions heal."),
        ("CHECKPOINTS & RECOVERY", "offset_timeline",
         ["Append WAL", "Periodic Snapshot", "Crash Replay", "Ready State"],
         [{"id": "cr1", "label": "Write-Ahead Log", "sublabel": "EVERY COMMIT", "accent": "#66fcf1"},
          {"id": "cr2", "label": "Async Checkpoint", "sublabel": "BOUND REPLAY", "accent": "#10b981"},
          {"id": "cr3", "label": "Ordered Replay", "sublabel": "FAST STARTUP", "accent": "#38bdf8"},
          {"id": "cr4", "label": "Verified Integrity", "sublabel": "CRC CHECKED", "accent": "#10b981"}],
         f"Periodic checkpoints bound recovery replay time after sudden power loss while checksums catch silent disk corruption."),
        ("TAIL LATENCY (P99)", "roadmap",
         ["Hedged Requests", "Bounded GC Pause", "Isolated Slow Lane", "Priority Queues"],
         [],
         f"Even when average latency looks healthy, hedged reads and isolated slow lanes keep {subj}'s p99 latency predictable under load."),
        ("OBSERVABILITY METRICS", "cluster_hub",
         [subj[:20], "P99 Latency", "Queue Depth", "Error Rate", "Saturation", "Trace Spans"],
         [{"id": "om0", "label": subj[:20], "accent": "#66fcf1"},
          {"id": "om1", "label": "P99 Latency", "accent": "#10b981"},
          {"id": "om2", "label": "Queue Depth", "accent": "#38bdf8"},
          {"id": "om3", "label": "Error Rate", "accent": "#f59e0b"},
          {"id": "om4", "label": "CPU & I/O", "accent": "#10b981"},
          {"id": "om5", "label": "Trace Spans", "accent": "#66fcf1"}],
         f"Tracking queue depth, saturation, and distributed trace spans surfaces bottlenecks in {subj} long before users notice timeouts."),
        ("SECURITY & ACCESS CONTROL", "stacked_anatomy",
         ["Mutual TLS Wire", "Scoped RBAC Roles", "Audit Trail Log", "Encrypted At Rest"],
         [],
         f"Production {subj} deployments enforce mTLS between nodes, least-privilege tokens for clients, and immutable audit logs."),
        ("MULTI-REGION TOPOLOGY", "partition_grid",
         ["Global Geo Router", "Region US-East", "Region EU-West", "Region AP-South"],
         [{"id": "mr0", "label": "Geo DNS / Anycast", "sublabel": "NEAREST POP", "accent": "#66fcf1"},
          {"id": "mr1", "label": "US-East Primary", "sublabel": "LOCAL QUORUM", "accent": "#10b981"},
          {"id": "mr2", "label": "EU-West Replica", "sublabel": "ASYNC MIRROR", "accent": "#38bdf8"},
          {"id": "mr3", "label": "AP-South Replica", "sublabel": "READ LOCAL", "accent": "#10b981"}],
         f"Serving reads from local regional replicas cuts cross-ocean round trips while keeping conflict resolution explicit for writes."),
        ("CAPACITY & COST SIZING", "roadmap",
         ["Working Set RAM", "Disk IOPS Headroom", "Network Bandwidth", "30% Burst Buffer"],
         [],
         f"Sizing nodes around working-set RAM, disk IOPS, and a thirty percent burst buffer prevents cascading retries during peak events."),
        ("SCHEMA & VERSION UPGRADES", "concept_pill_flow",
         ["Canary Node", "Dual-Read Rolling", "Cluster Cutover"],
         [{"id": "su1", "label": "Canary Upgrade", "sublabel": "VERIFY METRICS", "accent": "#66fcf1"},
          {"id": "su2", "label": "Rolling Nodes", "sublabel": "COMPAT PROTOCOL", "accent": "#10b981"},
          {"id": "su3", "label": "Clean Rollout", "sublabel": "ZERO DROP", "accent": "#38bdf8"}],
         f"Wire-compatible rolling upgrades and canary checks let teams evolve {subj} clusters without scheduling maintenance windows."),
        ("COMMON PRODUCTION TRAPS", "stacked_anatomy",
         ["Unbounded Timeouts", "Retry Storms", "Missing Jitter", "Unindexed Scans"],
         [],
         f"Most {subj} incidents stem not from engine bugs, but from missing client timeouts, unjittered retry storms, or oversized payloads."),
        ("WHEN TO AVOID IT", "comparison_split",
         ["Sweet Spot Workload", "Wrong Fit Workload"],
         [{"id": "wa1", "label": f"High-Scale {subj[:14]}", "sublabel": "CLEAR ROI", "accent": "#10b981"},
          {"id": "wa2", "label": "Simple Single App", "sublabel": "AVOID OVERKILL", "accent": "#f59e0b"}],
         f"Every architecture carries operational weight: skip {subj} when a simpler single-process store meets latency and durability goals."),
        ("DEPLOYMENT CHECKLIST", "roadmap",
         ["Set Hard Timeouts", "Enable Backups", "Test Failover Drill", "Monitor Saturation"],
         [],
         f"Before shipping {subj} to production, lock down client timeouts, verify automated restore drills, and alert on queue saturation."),
    ]
    out = []
    for title, arch, kps, nodes, nar in specs:
        item = {
            "scene_title": title,
            "archetype": arch,
            "key_points": kps,
            "narration": nar,
            "visual_prompt": f"Obsidian Glass diagram for {title}: {', '.join(kps[:4])}.",
        }
        if nodes:
            item["nodes"] = nodes
        out.append(item)
    return out


def _obsidian_blueprint_fallback(topic: str, context: str, mins: int, target_scenes: Optional[int] = None) -> dict:
    """Build a length-scaled Obsidian Glassdeck technical explainer blueprint for any backend topic."""
    n_scenes = int(target_scenes) if target_scenes and int(target_scenes) >= 3 else max(6, int(mins) * 6)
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

    core_middle = [
        {
            "scene_title": "REAL-WORLD USE CASES",
            "archetype": "roadmap",
            "key_points": s3_kps,
            "narration": s3_vo,
            "visual_prompt": "4 frosted glass icon cards in 2x2 grid.",
        },
        {
            "scene_title": "HOW IT EXECUTES",
            "archetype": "concept_pill_flow",
            "key_points": [n["label"] for n in s4_nodes],
            "nodes": s4_nodes,
            "narration": s4_vo,
            "visual_prompt": "3-step horizontal flow pipeline with glowing connectors.",
        },
        {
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
            "scene_title": "SCALABILITY",
            "archetype": "partition_grid",
            "key_points": ["Smart Client (Routing)", *[s["label"] for s in s6_shards]],
            "nodes": [{"id": "router", "label": "Smart Client (Routing)", "sublabel": "HORIZONTAL SHARDING", "accent": "#66fcf1"}, *s6_shards],
            "narration": f"When a single machine isn't enough, {subj} scales horizontally through partitioning—splitting workloads across distributed nodes automatically.",
            "visual_prompt": "Smart Client branching cleanly into 3 Shard / Node boxes.",
        },
        {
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
    ]
    middle_pool = core_middle + _obsidian_extended_chapters(subj)

    scenes: list[dict] = [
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
    ]
    middle_needed = min(max(0, n_scenes - 3), len(middle_pool))
    for m_idx in range(middle_needed):
        tmpl = dict(middle_pool[m_idx])
        sid = len(scenes) + 1
        tmpl["id"] = sid
        tmpl["clip"] = f"{sid}.mp4"
        scenes.append(tmpl)

    outro_id = len(scenes) + 1
    scenes.append({
        "id": outro_id,
        "clip": f"{outro_id}.mp4",
        "scene_title": "DISTRIBUTED CRAFT",
        "archetype": "outro_summary",
        "key_points": ["Distributed Craft"],
        "narration": f"Structured, scalable, and built for real-world traffic—that's {subj} end to end. Subscribe to Distributed Craft for more backend deep dives.",
        "visual_prompt": "Clean Distributed Craft end screen with logo and glowing Subscribe CTA.",
    })
    return {
        "header_title": subj.upper()[:24],
        "header_badge": f"{(context or 'SYSTEM DESIGN').upper()[:24]}",
        "youtube_title": f"{topic} — Visual Architecture Breakdown",
        "youtube_description": f"Visual breakdown of {topic}: architecture, use cases, scalability, and reliability.\n\n#SystemDesign #DistributedCraft",
        "youtube_tags": f"{topic.lower()}, system design, backend architecture, distributed craft",
        "instagram_caption": f"{topic} explained visually. Subscribe to Distributed Craft!",
        "scenes": scenes,
    }


def _is_paper_sketch_topic(topic: str, context: str = "") -> bool:
    blob = f"{topic} {context}".lower()
    sketch_terms = (
        "paper sketch", "paper-drawn", "paper drawn", "whiteboard", "hand drawn", "hand-drawn",
        "battle of", "war of", "1764", "1757", "1857", "1947", "history", "treaty", "empire",
        "dynasty", "revolution", "biography", "freedom", "buxar", "plassey", "mughal", "maratha",
        "historical", "timeline", "ancient", "civilization", "itihas", "yuddh",
    )
    return any(t in blob for t in sketch_terms)


def _paper_sketch_fallback(topic: str, context: str, mins: int, language: str = "en", target_scenes: Optional[int] = None) -> dict:
    """Build a Whiteboard / Paper-Drawn Ink Sketch storyboard (English or Hindi)."""
    subj = _subject_from_topic(topic)
    is_hi = str(language or "en").strip().lower().startswith("hi")
    n_scenes = int(target_scenes) if target_scenes and int(target_scenes) >= 3 else max(6, int(mins) * 6)
    if is_hi:
        beats = [
            ("OPENING CONTEXT", "comparison_split",
             ["पृष्ठभूमि", "मुख्य कारण"],
             [{"id": "before", "label": "पहले की स्थिति", "sublabel": "पृष्ठभूमि और तनाव", "accent": "#1d4ed8"},
              {"id": "trigger", "label": subj[:24], "sublabel": "निर्णायक मोड़", "accent": "#b45309"}],
             f"आज हम पेपर-ड्रॉन स्केच के ज़रिये {subj} को समझेंगे—यह घटना इतिहास और परिस्थिति दोनों को कैसे बदल गई।",
             f"Hand-drawn ink sketch on warm cream parchment paper introducing {subj} with period map lines, title banner, and subtle fountain-pen crosshatching."),
            ("KEY FORCES", "cluster_hub",
             [subj[:20], "प्रमुख पक्ष", "नेतृत्व", "रणनीति"],
             [{"id": "hub", "label": subj[:20], "accent": "#1e293b"},
              {"id": "s1", "label": "प्रमुख पक्ष", "accent": "#1d4ed8"},
              {"id": "s2", "label": "नेतृत्व", "accent": "#b45309"},
              {"id": "s3", "label": "रणनीति", "accent": "#047857"}],
             f"{subj} के केंद्र में अलग-अलग पक्ष, उनके सेनापति या नेतृत्व और उनकी जमीनी रणनीति थी जिसने पूरा रुख तय किया।",
             f"Cream paper sketchbook diagram showing the key factions, leaders, and strategic positions in {subj} drawn with black ink arrows and brass compass accents."),
            ("TIMELINE SEQUENCE", "concept_pill_flow",
             ["शुरुआत", "मध्य चरण", "निर्णायक मोड़"],
             [{"id": "st1", "label": "शुरुआती कदम", "sublabel": "चरण 01", "accent": "#1d4ed8"},
              {"id": "st2", "label": "टकराव और रणनीति", "sublabel": "चरण 02", "accent": "#b45309"},
              {"id": "st3", "label": "निर्णायक नतीजा", "sublabel": "चरण 03", "accent": "#047857"}],
             "घटनाक्रम तीन साफ चरणों में आगे बढ़ा—तैयारी से लेकर आमने-सामने की निर्णायक स्थिति और अंतिम परिणाम तक।",
             f"Overhead whiteboard paper-drawn horizontal timeline sketch with inked arrows moving from Step 1 to Step 3 for {subj}."),
            ("TURNING POINT", "stacked_anatomy",
             ["योजना और तैयारी", "मुख्य घटना", "अंतिम परिणाम", "ऐतिहासिक असर"],
             [],
             "सबसे बड़ा मोड़ तब आया जब सटीक रणनीति, अनुशासन और जमीनी हालात ने शक्ति का संतुलन पूरी तरह बदल दिया।",
             f"Notebook ink sketch anatomy showing turning point layers: Planning, Main Climax, Immediate Result, and Historical Impact for {subj}."),
            ("AFTERMATH & IMPACT", "roadmap",
             ["राजनीतिक बदलाव", "आर्थिक असर", "नए समझौते", "लंबा प्रभाव"],
             [],
             f"{subj} का असर सिर्फ उसी दौर तक सीमित नहीं रहा—इसने आने वाले दशकों की व्यवस्था, सत्ता और नीतियों की दिशा तय की।",
             f"Four sketched parchment cards illustrating political shift, economic effect, treaties, and long-term legacy of {subj}."),
            ("DISTRIBUTED CRAFT", "outro_summary",
             ["Distributed Craft"],
             [],
             f"यह था {subj} का साफ और आसान विज़ुअल सारांश। ऐसे ही और वीडियो के लिए Distributed Craft को Subscribe करें।",
             "Warm cream parchment end card with Distributed Craft circular logo and inked Subscribe banner."),
        ]
    else:
        beats = [
            ("OPENING CONTEXT", "comparison_split",
             ["Background", "Turning Point"],
             [{"id": "before", "label": "Before the Event", "sublabel": "GROWING TENSION", "accent": "#1d4ed8"},
              {"id": "pivot", "label": subj[:24], "sublabel": "HISTORIC CLASH", "accent": "#b45309"}],
             f"To understand {subj}, start with why tensions boiled over—and how one pivotal confrontation reshaped everything that followed.",
             f"Hand-drawn ink and charcoal sketch on cream parchment paper introducing {subj} with sketched border frame and timeline date stamp."),
            ("KEY FORCES & LEADERS", "cluster_hub",
             [subj[:20], "Key Leaders", "Alliances", "Battleground"],
             [{"id": "hub", "label": subj[:20], "accent": "#1e293b"},
              {"id": "f1", "label": "Key Leaders", "accent": "#1d4ed8"},
              {"id": "f2", "label": "Alliances", "accent": "#b45309"},
              {"id": "f3", "label": "Tactics & Terrain", "accent": "#047857"}],
             f"Several decisive leaders, uneasy alliances, and terrain advantages converged around {subj}, each aiming to control the outcome.",
             f"Paper-drawn ink mind-map sketch connecting {subj} at center to inked leader portraits, alliance banners, and terrain map arrows."),
            ("HOW IT UNFOLDED", "concept_pill_flow",
             ["Opening Move", "Turning Clash", "Final Outcome"],
             [{"id": "m1", "label": "Opening Move", "sublabel": "PHASE 01", "accent": "#1d4ed8"},
              {"id": "m2", "label": "Decisive Clash", "sublabel": "PHASE 02", "accent": "#b45309"},
              {"id": "m3", "label": "Clear Victory", "sublabel": "PHASE 03", "accent": "#047857"}],
             f"The action unfolded in three crisp phases: early positioning, a tense turning clash, and a decisive final breakthrough.",
             f"Whiteboard/paper-drawn three-step ink sequence with curved fountain-pen arrows showing Phase 1 through Phase 3 of {subj}."),
            ("TURNING POINT", "stacked_anatomy",
             ["Command Discipline", "Terrain Position", "Supply & Flanking", "Balance Shifts"],
             [],
             "At the critical moment, tighter coordination and positioning tipped the balance faster than sheer numbers alone.",
             f"Parchment diagram layers drawn in black fountain-pen ink highlighting tactics, positioning, and decisive shift during {subj}."),
            ("TREATY & IMPACT", "roadmap",
             ["Power Shift", "New Agreements", "Revenue & Control", "Lasting Legacy"],
             [],
             f"In the aftermath of {subj}, new agreements redrew authority, revenue control, and the balance of power for generations.",
             f"Four paper-drawn sketch cards showing Political Shift, New Agreements, Administration Control, and Long-Term Legacy of {subj}."),
            ("DISTRIBUTED CRAFT", "outro_summary",
             ["Distributed Craft"],
             [],
             f"That is {subj} sketched out clearly from cause to lasting impact. Subscribe to Distributed Craft for more visual breakdowns.",
             "Clean cream paper-sketch end card with Distributed Craft logo and inked Subscribe CTA."),
        ]

    scenes = []
    # Keep ending outro_summary always last; sample middle beats up to n_scenes - 1
    body_beats = beats[:-1]
    outro = beats[-1]
    chosen = [body_beats[i % len(body_beats)] for i in range(max(1, n_scenes - 1))] + [outro]
    for i, (st, arch, kps, nodes, nar, vis) in enumerate(chosen, 1):
        entry = {
            "id": i,
            "clip": f"{i}.mp4",
            "scene_title": st,
            "archetype": arch,
            "key_points": kps,
            "narration": nar,
            "visual_prompt": vis,
        }
        if nodes:
            entry["nodes"] = nodes
        scenes.append(entry)

    return {
        "header_title": subj.upper()[:24],
        "header_badge": f"{'सारांश' if is_hi else 'PAPER SKETCH'} • {subj.upper()[:18]}",
        "youtube_title": f"{topic} — {'पेपर-ड्रॉन स्केच व्याख्या' if is_hi else 'Paper-Drawn Visual Breakdown'}",
        "youtube_description": f"{topic} explained step-by-step with hand-drawn paper sketch diagrams.\n\n#VisualExplainer #DistributedCraft",
        "youtube_tags": f"{topic.lower()}, paper sketch explainer, visual history, distributed craft",
        "instagram_caption": f"{topic} sketched clearly in 2 minutes ✨ Follow @distributedcraft!",
        "scenes": scenes,
    }


def _normalize_script_language(raw: Any) -> str:
    val = str(raw or "en").strip().lower()
    if val in ("hinglish", "mixed", "hi-en", "hi_en", "en-hi"):
        return "hinglish"
    if val in ("hi", "hindi", "hi-in") or val.startswith("hi"):
        return "hi"
    return "en"


_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


def _story_notes_to_plan(topic: str, context: str, pasted_text: str, mins: int, active_story_mode: str, eff_lang: str) -> Optional[dict]:
    """Turn user-pasted story paragraphs/sentences into structured scenes when offline fallback runs."""
    raw = (pasted_text or "").strip()
    if len(raw) < 25:
        return None
    chunks = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n+|(?<=[.!?।])\s+", raw) if len(p.strip()) >= 8]
    if not chunks:
        return None
    target_n = 5 if active_story_mode == "animated_reel" else max(3, min(8, len(chunks)))
    if len(chunks) > target_n:
        step = max(1, (len(chunks) + target_n - 1) // target_n)
        chunks = [" ".join(chunks[i:i + step]) for i in range(0, len(chunks), step)][:target_n]
    subj = _subject_from_topic(topic)
    is_paper = active_story_mode == "paper_sketch"
    is_reel = active_story_mode == "animated_reel"
    archetypes = ["comparison_split", "concept_pill_flow", "stacked_anatomy", "roadmap", "cluster_hub"]
    scenes = []
    for idx, text in enumerate(chunks, 1):
        words = [w.strip(".,!?:;\"'()।") for w in text.split() if len(w.strip(".,!?:;\"'()।")) >= 2]
        hdr = (" ".join(words[:3]).upper() if eff_lang == "hi" else " ".join(words[:3]).upper()) or f"SCENE {idx}"
        vis_prefix = (
            "Hand-drawn ink & parchment sketch storyboard illustrating: "
            if is_paper
            else ("5-second animated motion scene depicting: " if is_reel else "Clean visual diagram illustrating: ")
        )
        sc_obj = {
            "id": idx,
            "clip": f"{idx}.mp4",
            "scene_title": hdr[:28],
            "archetype": archetypes[(idx - 1) % len(archetypes)],
            "key_points": words[:3] or [subj[:18], f"Part {idx}"],
            "narration": text,
            "visual_prompt": f"{vis_prefix}{topic} — {text[:220]}",
        }
        if is_reel:
            sc_obj["duration_sec"] = 5.0
        scenes.append(sc_obj)
    outro_nar = (
        "ऐसे ही और वीडियो के लिए Distributed Craft को सब्सक्राइब करें।"
        if eff_lang == "hi"
        else (
            "Aise hi aur deep dives ke liye Distributed Craft ko subscribe karein."
            if eff_lang == "hinglish"
            else "Subscribe to Distributed Craft for more visual breakdowns."
        )
    )
    scenes.append({
        "id": len(scenes) + 1,
        "clip": f"{len(scenes) + 1}.mp4",
        "scene_title": "DISTRIBUTED CRAFT",
        "archetype": "outro_summary",
        "key_points": ["Distributed Craft"],
        "narration": outro_nar,
        "visual_prompt": "Clean Distributed Craft end screen with circular logo and Subscribe CTA.",
    })
    return {
        "header_title": subj.upper()[:24],
        "header_badge": f"{(context or 'STORY').upper()[:22]}",
        "youtube_title": f"{topic} — Visual Story",
        "youtube_description": f"{topic}\n\n#DistributedCraft",
        "youtube_tags": f"{topic.lower()}, story, distributed craft",
        "instagram_caption": f"{topic} ✨ Follow @distributedcraft!",
        "scenes": scenes,
    }


def _is_animated_reel_topic(topic: str, context: str = "") -> bool:
    blob = f"{topic} {context}".lower()
    reel_terms = (
        "animated reel", "3d pixar", "pixar style", "2d cartoon", "cartoon story",
        "anime reel", "anime short", "character animation", "baby riding",
        "storybook animation", "cute character", "hindi kahani", "animated story",
    )
    return any(t in blob for t in reel_terms)


def _animated_reel_fallback(topic: str, context: str, mins: int, char_bible_override: Optional[dict] = None) -> dict:
    """Build a Character & Art-Style Bible + 4-6 short 5-second motion shot prompts for animated Reels."""
    subj = _subject_from_topic(topic)
    bible = dict(char_bible_override or {})
    if not bible:
        bible = {
            "character_name": subj[:32],
            "character_look": f"Expressive charming protagonist for '{subj}', large warm eyes, smooth stylized proportions",
            "outfit": "Cozy signature storybook outfit with bright warm accent scarf and clean silhouette",
            "art_style": "3D Pixar-inspired storybook animation blended with soft painterly 2D textures",
            "colors": "Warm golden sunlight, emerald meadow greens, cozy amber and sky-blue accents",
            "lighting": "Soft cinematic rim light with volumetric morning sunbeams",
            "camera_moves": "Gentle dolly-in, smooth lateral tracking pan, expressive close-up reaction",
            "shot_pacing": "5-second energetic visual beats cut cleanly to upbeat music",
        }

    locked_style = (
        f"Character: {bible.get('character_look') or subj}. "
        f"Outfit: {bible.get('outfit') or 'consistent signature outfit'}. "
        f"Art Style: {bible.get('art_style') or '3D Pixar / stylized 2D animation'}. "
        f"Lighting & Colors: {bible.get('lighting') or 'warm rim light'}, {bible.get('colors') or 'vibrant storybook palette'}."
    )
    n_shots = 5 if mins <= 1 else 6
    beats = [
        (f"MEET {subj.upper()[:24]}", "Wide establishing shot with smooth dolly-in introducing the main character bursting with curiosity in a glowing scenic environment.", f"Meet {subj}—the adventure begins right now."),
        ("FIRST MOTION", "Medium tracking shot following playful movement, expressive hair and cloth motion, bright cheerful gaze toward the horizon.", "One small step turns into an unforgettable journey."),
        ("PLAYFUL ACTION", "Dynamic side-angle follow camera capturing joyful motion and playful interaction with props and scenery in golden light.", "Watch how fast the magic starts unfolding."),
        ("EMOTIONAL CLOSE-UP", "Tight close-up framing sparkling eyes, warm joyful smile, subtle bokeh sparkles floating gently in soft rim lighting.", "Every tiny moment shines with storybook wonder."),
        ("MAGIC CLIMAX", "Low-angle sweeping camera rise as magical highlights swirl around the character in triumphant upward motion.", "Together, nothing feels too big to conquer."),
        ("DISTRIBUTED CRAFT", "Gentle pull-back hero pose waving cheerfully under warm sunset glow, clean uncluttered bottom space for channel CTA.", "Subscribe to Distributed Craft for more animated stories."),
    ]
    scenes = []
    for i in range(n_shots):
        title, motion, vo = beats[i % len(beats)]
        scenes.append({
            "id": i + 1,
            "clip": f"{i + 1}.mp4",
            "scene_title": title,
            "duration_sec": 5.0,
            "key_points": [bible.get("character_name", subj)[:24], f"Shot {i + 1} (5s)"],
            "narration": vo,
            "visual_prompt": (
                f"5-second animated motion shot ({i + 1}/{n_shots}): {motion} "
                f"Maintain exact locked character continuity — {locked_style} No messy text or watermarks."
            ),
        })
    return {
        "story_mode": "animated_reel",
        "audio_mode": "music_only",
        "character_bible": bible,
        "header_title": subj.upper()[:24],
        "header_badge": f"ANIMATED REEL • {n_shots}×5S",
        "youtube_title": f"{topic} — Animated Short Story",
        "youtube_description": f"Stylized animated story reel for {topic}.\n\n#Animation #Shorts #DistributedCraft",
        "youtube_tags": f"{topic.lower()}, animated reel, character animation, 3d animation, distributed craft",
        "instagram_caption": f"{topic} — animated character reel ✨ Follow @distributedcraft!",
        "scenes": scenes,
    }


_BANNED_BEAT1_GREETINGS_RE = re.compile(
    r"^\s*(?:(?:hello|hey|hi)\s+(?:guys|everyone|folks|friends|all|there)[!.,:\s]*|"
    r"welcome\s+back(?:\s+to\s+[^.!?\n]+)?[!.,:\s]*|"
    r"in\s+this\s+video[!.,:\s]*|"
    r"today\s+(?:we(?:'re|\s+are)?\s+going\s+to|i(?:'m|\s+am)?\s+going\s+to|we\s+will)\s+(?:talk|cover|learn|look)[^.!?\n]*[!.,:\s]*)+",
    re.IGNORECASE,
)


def _normalize_creator_angle(raw: Any) -> dict[str, str]:
    if hasattr(raw, "model_dump"):
        raw = raw.model_dump()
    if not isinstance(raw, dict):
        return {"my_take": "", "real_failure_mode": "", "when_not_to_use": "", "sign_in_line": ""}
    return {
        "my_take": str(raw.get("my_take") or "").strip(),
        "real_failure_mode": str(raw.get("real_failure_mode") or "").strip(),
        "when_not_to_use": str(raw.get("when_not_to_use") or "").strip(),
        "sign_in_line": str(raw.get("sign_in_line") or "").strip(),
    }


def _strip_banned_beat1_greeting(text: str) -> str:
    cleaned = _BANNED_BEAT1_GREETINGS_RE.sub("", str(text or "")).strip()
    if cleaned and cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned


_RAW_NARRATION_PREFIX_RE = re.compile(
    r"(?:^|(?<=[.!?\n]\s))(?:real\s+failure\s+mode|my\s+take|when\s+not\s+to\s+use|sign[- ]?in\s+line)\s*:\s*",
    re.IGNORECASE,
)
_DOUBLED_WORD_RE = re.compile(r"\b([a-z]{2,})\s+\1\b", re.IGNORECASE)
_SUBSCRIBE_CTA_SENTENCE_RE = re.compile(
    r"\s*[^.!?।]*(?:\bsubscribe\s+to\s+(?:distributed\s+craft|(?:our|the|this)\s+channel)\b|distributed\s+craft\s+को\s+(?:subscribe|सब्सक्राइब)|distributed\s+craft\s+ko\s+subscribe)[^.!?।]*[.!?।]?",
    re.IGNORECASE,
)


def _sanitize_spoken_narration(text: str, strip_cta: bool = False) -> str:
    """Strip leaked metadata labels, doubled consecutive words, and optional Subscribe CTA."""
    s = str(text or "").strip()
    s = _RAW_NARRATION_PREFIX_RE.sub("", s)
    s = _DOUBLED_WORD_RE.sub(lambda m: m.group(1), s)
    if strip_cta:
        s = _SUBSCRIBE_CTA_SENTENCE_RE.sub("", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" ,")
    if s and s[0].islower():
        s = s[0].upper() + s[1:]
    return s


def _dedupe_unique_scenes(scenes: list[dict]) -> list[dict]:
    """Drop duplicate or near-duplicate (>0.7 Jaccard n-gram overlap) scenes without tiling."""
    unique: list[dict] = []
    seen_titles: set[str] = set()
    seen_grams: list[set[tuple[str, ...]]] = []
    seen_raw: set[str] = set()

    for sc in scenes:
        if not isinstance(sc, dict):
            continue
        title = str(sc.get("scene_title") or "").strip().upper()
        narr = str(sc.get("narration") or "").strip()
        norm_narr = re.sub(r"\s+", " ", narr.lower()).strip()
        if norm_narr and norm_narr in seen_raw:
            continue
        toks = re.findall(r"[\w\u0900-\u097F']+", norm_narr)
        grams = (
            {tuple(toks[i : i + 3]) for i in range(len(toks) - 2)}
            if len(toks) >= 3
            else ({tuple(toks)} if toks else set())
        )
        is_near_dup = False
        if grams and len(toks) >= 4:
            for prev in seen_grams:
                union = grams | prev
                if union and (len(grams & prev) / float(len(union))) > 0.7:
                    is_near_dup = True
                    break
        if is_near_dup:
            continue
        if title and title in seen_titles and not norm_narr:
            continue
        if title:
            seen_titles.add(title)
        if norm_narr:
            seen_raw.add(norm_narr)
        if grams:
            seen_grams.append(grams)
        unique.append(dict(sc))
    return unique


def _apply_creator_angle_and_beat_roles(
    scenes: list[dict],
    topic: str,
    creator_angle: dict[str, str],
    is_kids_mode: bool = False,
    is_animated_reel: bool = False,
) -> list[dict]:
    """Assign semantic beat_role labels and sanitize spoken narration without concatenating raw labels."""
    if not scenes:
        return scenes

    my_take = creator_angle.get("my_take", "")
    fail_mode = creator_angle.get("real_failure_mode", "")
    when_not = creator_angle.get("when_not_to_use", "")
    sign_in = creator_angle.get("sign_in_line", "")
    has_ca = any((my_take, fail_mode, when_not, sign_in))
    total = len(scenes)

    # Beat 1 (0-10s): role="hook", strip banned greetings and sanitize narration
    b1 = scenes[0]
    b1["beat_role"] = "hook"
    if not is_animated_reel:
        n1 = _strip_banned_beat1_greeting(b1.get("narration") or "") if (has_ca or not is_kids_mode) else str(b1.get("narration") or "")
        b1["narration"] = _sanitize_spoken_narration(n1, strip_cta=(total > 1))

    # Beat 2 (10-20s): assign semantic beat_role without string concatenation
    if total >= 2:
        b2 = scenes[1]
        if sign_in:
            b2["beat_role"] = "sign_in"
        elif my_take and total > 3:
            b2["beat_role"] = "my_take"
        elif not b2.get("beat_role"):
            b2["beat_role"] = "body"
        b2["narration"] = _sanitize_spoken_narration(b2.get("narration") or "", strip_cta=(total > 2))

    # Body beats: assign semantic roles cleanly without concatenating raw field strings
    body_start = 2 if total >= 4 else 1
    body_end = total - 1 if total >= 2 else total
    body_indices = list(range(body_start, body_end))

    if body_indices:
        if fail_mode:
            scenes[body_indices[0]]["beat_role"] = "failure_mode"
        if when_not:
            scenes[body_indices[-1]]["beat_role"] = "boundary"
        for bi in body_indices:
            if not scenes[bi].get("beat_role"):
                if my_take and bi == body_indices[min(1, len(body_indices) - 1)]:
                    scenes[bi]["beat_role"] = "my_take"
                else:
                    scenes[bi]["beat_role"] = "body"
            scenes[bi]["narration"] = _sanitize_spoken_narration(scenes[bi].get("narration") or "", strip_cta=True)

    # Final Beat: role="close"
    if total >= 2:
        scenes[-1]["beat_role"] = "close"
        scenes[-1]["narration"] = _sanitize_spoken_narration(scenes[-1].get("narration") or "", strip_cta=False)

    valid_roles = {"hook", "sign_in", "my_take", "failure_mode", "boundary", "body", "close"}
    for sc in scenes:
        if sc.get("beat_role") not in valid_roles:
            sc["beat_role"] = "body"
    return scenes


_CAREER_INDUSTRY_RE = re.compile(
    r"\b(career|role|roles|job|jobs|hiring|salary|salaries|pay|compensation|lpa|ctc|"
    r"interview|market|exploded|transition|transitioning|fde|forward deployed|engineer role|"
    r"startup vs|layoff|promotions?|resume|recruiting|demand)\b",
    re.IGNORECASE,
)
_SYSTEM_DESIGN_RE = re.compile(
    r"\b(system design|redis|kafka|dns|database|postgres|mysql|sql|sqlite|mongo|dynamo|shard|sharding|"
    r"replication|quorum|caching|cache|microservice|load balanc|rate limit|message queue|event stream|"
    r"throughput|latency|partitioning|consensus|raft|paxos|distributed system|tls|rbac)\b",
    re.IGNORECASE,
)
_COMPARISON_RE = re.compile(
    r"\b(vs\.?|versus|compared to|difference between|choose between)\b",
    re.IGNORECASE,
)
_FORBIDDEN_LEAK_RE = re.compile(
    r"\b(queues?\s+overflow(?:ed|ing)?|replay\s+safety|staging\s+checks?|observability\s+alerting)\b",
    re.IGNORECASE,
)
_CAREER_INFRA_LEAK_RE = re.compile(
    r"\b(silent\s+retry\s+storms?|downstream\s+writes?|split-?brain|consistent\s+hashing|"
    r"write-ahead\s+log|p99\s+latency)\b",
    re.IGNORECASE,
)
_PAY_TITLE_RE = re.compile(
    r"\b(pay|salary|salaries|compensation|lpa|ctc|earnings?|stipend|\$|₹)\b",
    re.IGNORECASE,
)
_CURRENCY_FIGURE_RE = re.compile(
    r"(?:₹|\$|rs\.?\s*\d+|\b\d+(?:\.\d+)?\s*(?:lpa|lakh|lakhs|crore|crores|usd|inr|rupees?|dollars?|k)\b)",
    re.IGNORECASE,
)
_CTA_ANY_RE = re.compile(r"\bsubscribe\b|सब्सक्राइब", re.IGNORECASE)


def classify_topic_category(topic: str, context: str = "", source_notes: str = "") -> str:
    """Route a script request to system_design, career_industry, comparison, or tool_explainer."""
    primary = f"{topic or ''} {context or ''}".strip()
    if _CAREER_INDUSTRY_RE.search(primary):
        return "career_industry"
    if _SYSTEM_DESIGN_RE.search(primary):
        return "system_design"
    if _COMPARISON_RE.search(primary):
        return "comparison"
    notes_txt = (source_notes or "").strip()
    if _CAREER_INDUSTRY_RE.search(notes_txt):
        return "career_industry"
    if _SYSTEM_DESIGN_RE.search(notes_txt):
        return "system_design"
    if _COMPARISON_RE.search(notes_txt):
        return "comparison"
    return "tool_explainer"


def _strip_early_outros(scenes: list[dict]) -> list[dict]:
    """Ensure only one opening hook (Scene 1) and never keep intermediate close/outro scenes before the end."""
    if len(scenes) <= 1:
        return scenes
    cleaned: list[dict] = []
    last_idx = len(scenes) - 1
    for i, sc in enumerate(scenes):
        if i < last_idx:
            hdr = str(sc.get("scene_title") or "").strip().upper()
            role = str(sc.get("beat_role") or "").strip().lower()
            arch = str(sc.get("archetype") or "").strip().lower()
            if hdr in ("CLOSE", "OUTRO", "END SCREEN") or arch == "outro_summary" or (role == "close" and i > 0):
                narr = str(sc.get("narration") or "").strip()
                if not narr or len(narr.split()) <= 18 or "subscribe" in narr.lower():
                    continue
                sc["beat_role"] = "body"
        cleaned.append(sc)
    return cleaned or scenes[:1]


def validate_generated_script(
    plan: dict,
    topic: str,
    context: str,
    mins: int,
    topic_category: str,
    source_notes: str = "",
    expected_scenes: Optional[int] = None,
    has_raw_scenes: bool = True,
    language: str = "en",
) -> tuple[list[str], list[str]]:
    """Lightweight pre-save validator catching multi-CTA, duplicate/off-topic leaks, missing pay currency, numbering gaps, and length bounds.

    Returns (critical_errors, soft_warnings).
    """
    critical: list[str] = []
    soft: list[str] = []
    scenes = [s for s in (plan.get("scenes") or []) if isinstance(s, dict)]
    if not scenes:
        return ["Generated script contains zero scenes."], soft

    brief_blob = f"{topic} {context} {source_notes}".lower()

    # 1. Subscribe CTA count across all scenes (>1 or non-final)
    cta_indices = [
        idx for idx, s in enumerate(scenes, 1)
        if _CTA_ANY_RE.search(str(s.get("narration") or ""))
    ]
    if len(cta_indices) > 1:
        critical.append(f"Multiple Subscribe/CTA lines found in scenes {cta_indices}; strictly one CTA allowed in final scene.")
    elif len(cta_indices) == 1 and len(scenes) > 1 and cta_indices[0] != len(scenes):
        critical.append(f"Subscribe/CTA appeared early in Scene {cta_indices[0]} instead of final Scene {len(scenes)}.")

    # 2. Duplicate / early outro scenes + off-topic leak checks
    if has_raw_scenes and len(scenes) > 2:
        early_closes = [
            idx for idx, s in enumerate(scenes[:-1], 1)
            if str(s.get("scene_title") or "").strip().upper() in ("CLOSE", "OUTRO")
            or str(s.get("archetype") or "").strip().lower() == "outro_summary"
        ]
        if early_closes:
            critical.append(f"Intermediate closing/outro beat(s) found before final scene at {early_closes}.")

    seen_norms: set[str] = set()
    all_narr = []
    all_visuals = []
    for idx, s in enumerate(scenes, 1):
        narr = str(s.get("narration") or "").strip()
        vis = str(s.get("visual_prompt") or "").strip()
        all_narr.append(narr)
        all_visuals.append(vis)
        norm = re.sub(r"\s+", " ", narr.lower()).strip()
        if norm:
            if norm in seen_norms:
                critical.append(f"Duplicate scene narration detected at Scene {idx}.")
                break
            seen_norms.add(norm)

    combined_text = "\n".join(all_narr + all_visuals)
    leak_match = _FORBIDDEN_LEAK_RE.search(combined_text)
    if leak_match and not _FORBIDDEN_LEAK_RE.search(brief_blob):
        critical.append(f"Forbidden cross-topic leak phrase '{leak_match.group(0)}' appeared outside its brief.")

    if topic_category == "career_industry":
        infra_match = _CAREER_INFRA_LEAK_RE.search("\n".join(all_narr))
        if infra_match and not _CAREER_INFRA_LEAK_RE.search(brief_blob):
            critical.append(f"Off-topic infrastructure/outage terminology '{infra_match.group(0)}' leaked into career_industry script.")

    # 3. Title promises pay/numbers -> verify concrete currency figures appear in spoken narration
    spoken_text = " ".join(all_narr)
    if _PAY_TITLE_RE.search(topic or "") and not _CURRENCY_FIGURE_RE.search(spoken_text):
        critical.append("Title promises pay/numbers, but no concrete currency figures appear in spoken narration.")

    # 4. Scene numbering gaps + word/length bounds (4-7 min target ~600-1000 words)
    raw_ids = [s.get("id") for s in scenes if s.get("id") is not None]
    if len(raw_ids) == len(scenes):
        try:
            int_ids = [int(x) for x in raw_ids]
            if int_ids != list(range(1, len(scenes) + 1)):
                critical.append(f"Scene numbering has gaps or out-of-order IDs: {int_ids[:8]}...")
        except Exception:
            critical.append("Non-integer scene numbering detected.")

    total_words = len(re.findall(r"\S+", spoken_text))
    if mins >= 4 and (total_words < 550 or total_words > 1250):
        soft.append(f"Spoken word count ({total_words}) is outside ~600–1,000 word target for a {mins}-minute script.")
    elif expected_scenes and len(scenes) < max(3, expected_scenes - 2):
        soft.append(f"Generated {len(scenes)} unique scenes out of {expected_scenes} requested.")

    # 5. Hindi language integrity check — require Devanagari content when language="hi"
    eff_lang = _normalize_script_language(language)
    if eff_lang == "hi" and scenes:
        dev_scenes = sum(1 for s in scenes if _DEVANAGARI_RE.search(str(s.get("narration") or "")))
        if (dev_scenes / float(len(scenes))) < 0.4:
            critical.append("Script language was set to Hindi (hi), but generated scenes are not in Hindi Devanagari script.")

    return critical, soft


def _run_module3_script(req: ScriptReq, x_user_token: Optional[str] = None):
    raise_if_cancelled()
    from core.db import get_creator_angle
    from templates_library.templates import DEFAULT_GO_TO_TEMPLATE_ID, get_default_template_id

    slug = slugify(req.topic)
    pdir = os.path.join(PROJECTS_DIR, slug)
    os.makedirs(os.path.join(pdir, "clips"), exist_ok=True)

    creator_angle = _normalize_creator_angle(
        getattr(req, "creator_angle", None) or get_creator_angle(x_user_token, slug) or {}
    )
    has_creator_angle = any(creator_angle.values())

    mins = max(1, min(10, req.target_minutes))
    raw_tpl = (req.template_id or "").strip()
    req_story_mode = (req.story_mode or "").strip().lower()
    eff_lang = _normalize_script_language(getattr(req, "language", "en"))
    is_animated_reel = (
        req_story_mode == "animated_reel"
        or raw_tpl == "animated_character_reel"
        or (not req_story_mode and not raw_tpl and _is_animated_reel_topic(req.topic, req.context))
    )
    is_kids_mode = (not is_animated_reel) and (
        req_story_mode == "kids_learning"
        or raw_tpl == "kids_learning_math_abc"
        or (not req_story_mode and not raw_tpl and _is_kids_learning_topic(req.topic, req.context))
    )
    is_paper_sketch = (not is_animated_reel) and (not is_kids_mode) and (
        req_story_mode == "paper_sketch"
        or raw_tpl in ("paper_drawn_sketch", "instant_video_sketch_studio")
        or (not req_story_mode and not raw_tpl and _is_paper_sketch_topic(req.topic, req.context))
    )
    active_story_mode = (
        "animated_reel"
        if is_animated_reel
        else ("kids_learning" if is_kids_mode else ("paper_sketch" if is_paper_sketch else "tech"))
    )
    active_tpl_id = (
        "animated_character_reel"
        if is_animated_reel
        else (
            "kids_learning_math_abc"
            if is_kids_mode
            else ("paper_drawn_sketch" if is_paper_sketch else (raw_tpl or get_default_template_id()))
        )
    )
    req_slides = getattr(req, "target_slides", None)
    custom_slides = int(req_slides) if req_slides and 3 <= int(req_slides) <= 60 else None

    grounded_notes = (req.source_notes or "").strip()
    if not grounded_notes and (req.source_url or "").strip():
        try:
            grounded_notes = ingest_source_url(req.source_url).get("summary_text", "")
        except Exception:
            grounded_notes = ""

    topic_category = classify_topic_category(req.topic, req.context, grounded_notes)
    brief_blob = f"{req.topic} {req.context} {grounded_notes}".lower()

    # Strip poisoned cross-topic outage boilerplate if any stale Creator Angle carried it into a non-outage topic
    if has_creator_angle and not _FORBIDDEN_LEAK_RE.search(brief_blob):
        for ca_key in ("my_take", "real_failure_mode", "when_not_to_use", "sign_in_line"):
            if _FORBIDDEN_LEAK_RE.search(creator_angle.get(ca_key) or "") or (
                topic_category == "career_industry" and _CAREER_INFRA_LEAK_RE.search(creator_angle.get(ca_key) or "")
            ):
                creator_angle[ca_key] = ""
        has_creator_angle = any(creator_angle.values())

    use_blueprint = (
        (not is_animated_reel)
        and (not is_kids_mode)
        and (not is_paper_sketch)
        and (active_tpl_id == DEFAULT_GO_TO_TEMPLATE_ID)
    )
    est_scenes = (
        custom_slides
        if custom_slides is not None
        else (5 if is_animated_reel else max(6, mins * 6))
    )

    source_block = f"\n\nGrounded Source Material (use exact facts, numbers, dates, and sources from this):\n{grounded_notes[:3500]}\n" if grounded_notes else ""
    creator_angle_block = ""
    if has_creator_angle:
        creator_angle_block = f"""

CREATOR ANGLE & OPINION INJECTION (STRUCTURED CONTEXT):
- Creator Rule of Thumb (my_take): "{creator_angle['my_take']}"
- Real-World Caveat / Tension (real_failure_mode): "{creator_angle['real_failure_mode']}"
- Boundary Condition / Trade-off (when_not_to_use): "{creator_angle['when_not_to_use']}"
- Personal Sign-in for Beat 2 (sign_in_line): "{creator_angle['sign_in_line'] or '(omitted — do not add generic sign-in)'}"

STRICT BEAT RULES & PROSE QUALITY:
- Tag EVERY scene with "beat_role": one of "hook" | "sign_in" | "my_take" | "failure_mode" | "boundary" | "body" | "close".
- Beat 1 (0-10s, beat_role="hook"): Open IMMEDIATELY with concrete tension, data contrast, or real trade-off. STRICTLY BAN greetings ("Hello guys", "Hey guys", "Welcome back", "In this video").
- Beat 2 (10-20s): {f'Set beat_role="sign_in" and weave "{creator_angle["sign_in_line"]}" naturally before stating the video promise.' if creator_angle["sign_in_line"] else 'Skip personal greeting and sharpen the creator take + video promise immediately.'}
- Body Beats: Weave the provided insights naturally into spoken prose across body beats without emitting raw field labels.
- Final Beat (beat_role="close"): Contrast when to pursue/use vs. when not to, ending ONCE with "Subscribe to Distributed Craft".
- NEVER emit raw field labels ("My take:", "Real failure mode:", "When not to use:", "Sign-in line:"), prompt instructions, repeated adjacent words ("when when"), duplicate beats, or mid-video Subscribe CTAs.
"""
    bible_hint = f"\nCharacter Bible Seed: {json.dumps(req.character_bible)}\n" if req.character_bible else ""

    blueprint_instructions = ""
    if is_animated_reel:
        blueprint_instructions = f"""
Follow the Animated Character Reel ("animated_reel") format strictly — NO ByteByteGo tech diagrams or obsidian boxes!
{bible_hint}
- Output a locked top-level "character_bible" object containing: character_name, character_look, outfit, art_style, colors, lighting, camera_moves, shot_pacing, consistent_keyframe_prompt.
- Output 4 to 6 short 5-second visual shots ("duration_sec": 5.0 each).
- Each shot's "visual_prompt" MUST describe dynamic physical action, camera motion, lighting, and repeat the exact locked character appearance and outfit so Image-to-Video models preserve consistency.
- Keep "narration" very brief (optional 5-12 word caption/VO cue) suitable for music-driven animated Reels.
"""
    elif is_kids_mode:
        blueprint_instructions = """
Follow the 6-Slide Interactive Kids Learning Studio format:
- Use cheerful, crystal-clear child-friendly narration (14-24 words per slide).
- Choose archetypes from: intro_hero | kids_counting_grid | kids_math_add | kids_alphabet_cards | kids_english_speak | outro_summary.
- For kids_math_add slides include: "math": {"a": 1, "b": 2, "op": "+", "result": 3, "item": "apple"} (or "star").
- For kids_alphabet_cards slides include: "cards": [{"badge": "Aa", "word": "Apple", "sub": "AH SOUND", "icon": "apple", "color": "#ef4444"}].
- For kids_counting_grid slides include: "cards": [{"num": 1, "label": "One", "icon": "star", "color": "#ef4444"}, ...].
- For kids_english_speak slides include: "cards": [{"role": "ASK", "text": "...", "color": "#0284c7"}, {"role": "REPLY", "text": "...", "color": "#16a34a"}, {"role": "PRACTICE", "text": "Say it out loud!", "color": "#f59e0b"}].
- Slide 6 MUST be "DISTRIBUTED CRAFT" with archetype "outro_summary".
"""
    elif is_paper_sketch:
        blueprint_instructions = f"""
Follow the Whiteboard / Paper-Drawn Ink Sketch Explainer format across ALL {est_scenes} slides (scaled to {mins} minute(s)):
- Visual world: aged warm cream parchment paper with hand-drawn black fountain-pen & charcoal ink sketches, period/concept illustrations, map arrows, and clear inked annotations (NO dark cyber/server obsidian styling!).
- Tailor every scene specifically to the user's topic (e.g. for history like Battle of Buxar 1764: context/background, opposing commanders & alliances, chronological phases, turning point, treaties/impact).
- Pick fitting archetypes from: comparison_split | cluster_hub | concept_pill_flow | stacked_anatomy | roadmap | outro_summary.
- Final slide MUST be "DISTRIBUTED CRAFT" with archetype "outro_summary".
"""
    elif topic_category == "career_industry":
        blueprint_instructions = f"""
TOPIC CATEGORY: CAREER & INDUSTRY ANALYSIS (strictly NO infrastructure outage, SQL, queue overflow, or sharding boilerplate).
Follow this exact progressive narrative structure across ONE unified {est_scenes}-scene script:
1. Hook (Scene 1): Concrete data tension + salary contrast directly relevant to "{req.topic}".
2. Role Definition & Origin: What the role actually is, where it originated, and why it exists inside real enterprises.
3. Role Comparison ("comparison_split"): Side-by-side responsibilities, stakeholders, and success metrics vs traditional SWE.
4. Market Surge Data & Root Cause: Exact hiring metrics, dates/periods, enterprise AI adoption bottlenecks, and survey caveats.
5. Salary Breakdown ("partition_grid" / "roadmap" / "comparison_split"): Verified pay ranges in ₹ LPA / USD with exact sources and sample caveats (e.g. Glassdoor vs Levels.fyi vs experience bands).
6. Skills & Positioning: Concrete system design, production deployment, cloud/security, and customer communication skills needed.
7. Outro (Scene {est_scenes} ONLY): "DISTRIBUTED CRAFT" | archetype "outro_summary" | grounded closing takeaway ending ONCE with "Subscribe to Distributed Craft for more deep dives."
"""
    elif topic_category == "comparison":
        blueprint_instructions = f"""
TOPIC CATEGORY: TECHNICAL / TOOL COMPARISON (no unrelated outage/queue terminology unless explicitly requested in the brief).
Follow ONE unified {est_scenes}-scene comparison structure:
- Hook (Scene 1) -> Problem Context -> Option A Deep Dive -> Option B Deep Dive -> Side-by-Side Trade-offs ("comparison_split") -> Practical Decision Rubric -> Final Outro (Scene {est_scenes}: "DISTRIBUTED CRAFT", ending ONCE with Subscribe CTA).
"""
    elif topic_category == "tool_explainer":
        blueprint_instructions = f"""
TOPIC CATEGORY: TOOL / WORKFLOW EXPLAINER (no unrelated outage, queue overflow, or staging-check terminology unless explicitly requested).
Follow ONE unified {est_scenes}-scene workflow structure:
- Hook (Scene 1, concrete workflow friction) -> Core Concept -> Step-by-Step Architecture/Workflow -> Real Limitations & Edge Cases -> When To Use vs Skip -> Final Outro (Scene {est_scenes}: "DISTRIBUTED CRAFT", ending ONCE with Subscribe CTA).
"""
    else:
        visual_note = " (styled in Obsidian Glassdeck dark #07080c visual cards)" if use_blueprint else ""
        blueprint_instructions = f"""
TOPIC CATEGORY: SYSTEM DESIGN & INFRASTRUCTURE{visual_note} — follow the APACHE KAFKA 101 visual architecture explainer flow across ONE unified {est_scenes}-scene script:
- Slide 1: Topic headline (e.g. "{req.topic.upper()} EXPLAINED") | archetype "intro_hero" | Why it matters + crisp core promise (NEVER title it "OPENING HOOK").
- Slide 2: "ARCHITECTURE ROADMAP" | archetype "roadmap" | 4–6 numbered chapter pills previewing how the video breaks down the system.
- Slides 3 to {max(3, est_scenes - 2)}: Progressive ByteByteGo-style visual chapters covering:
  * Core data/message anatomy ("stacked_anatomy" with 3–4 component layers)
  * End-to-end flow: Source/Producer -> Core Engine/Broker -> Consumer/Output ("concept_pill_flow" with explicit "nodes": [{{"label": "...", "sublabel": "..."}}])
  * Partitioning / scaling / sharding ("partition_grid")
  * Replication / consensus / durability ("offset_timeline")
  * Real-world use cases (4 crisp items, e.g. Log Aggregation, Event Streaming, CDC, Monitoring)
  * Trade-offs / side-by-side comparison ("comparison_split")
- Final Scene ({est_scenes}): "DISTRIBUTED CRAFT" | archetype "outro_summary" | narration ends ONCE with "Subscribe to Distributed Craft for more backend deep dives."
"""

    grounding_rules = """
DATA GROUNDING, SINGLE-PASS, VISUAL STRUCTURE & NO-HYPE RULES (MANDATORY):
- Output ONE cohesive, sequential script from id 1 to final scene — NEVER concatenate two drafts, restart, or include intermediate CLOSE/OUTRO scenes before the final scene.
- NEVER output meta-labels such as "OPENING HOOK", "HOOK", "INTRO", "BODY BEAT 1", "CASE STUDY 1", "BOUNDARY CONDITION", or "REAL FAILURE MODE" as scene_title. Every scene_title MUST be a real viewer-facing headline (2–5 words, UPPERCASE, never ending in a dangling preposition like FOR/AND/OF/TO).
- Provide 3–4 concrete, concise `key_points` per scene (never just 1–2 generic words). For architecture, comparison, pipeline, or hub scenes, ALSO provide 2–4 explicit `nodes` objects (`{"label": "Short Component", "sublabel": "Role / Metric"}`) so diagram renderers can draw real visual flows instead of plain bullet cards.
- NEVER invent, round, or alter stats or timeframes not present in the topic brief or provided notes. If a stat says "year-on-year in June 2026", keep "year-on-year in June 2026" — NEVER rewrite it as "last 24 months".
- NEVER substitute vague hype ("historical ceilings", "doubling their net worth overnight", "completely useless", "overnight wealth") where concrete numbers or nuanced facts belong. State exact sources and sample caveats (e.g. "Glassdoor India, 28 submissions as of Jan 2026").
- Write in a grounded, peer-to-peer, analytical tone — like a senior software engineer explaining reality rather than a clickbait hype reel.
- FORBIDDEN CROSS-TOPIC LEAK PHRASES (unless explicitly in the topic brief): "queues overflowed", "queues overflowing", "replay safety", "staging checks", "observability alerting".
- Scene 1 is the ONLY opening scene (titled after the topic/insight, NEVER "OPENING HOOK"); the final scene is the ONLY outro/CTA containing "Subscribe to Distributed Craft" at most once.
"""

    if eff_lang == "hi":
        lang_instructions = (
            "SCRIPT LANGUAGE REQUIREMENT — HINDI (हिंदी, Devanagari Script MANDATORY):\n"
            "- Write EVERY scene's 'narration', 'scene_title', 'subtitle', 'key_points', 'nodes[].label', 'nodes[].sublabel', "
            "plus 'header_title', 'youtube_title', 'youtube_description', and 'instagram_caption' in natural, engaging conversational Hindi (Devanagari script, e.g. बक्सर का युद्ध 1764, कैशिंग आर्किटेक्चर, तेज़ रिस्पॉन्स).\n"
            "- Common technical acronyms/units (API, SQL, Kafka, Redis, AI, ₹, LPA, USD, %) may stay as-is where natural, but ALL sentences, headings, bullets, and node labels MUST be written in Hindi Devanagari script.\n"
            "- Keep ONLY 'visual_prompt' in detailed English (so AI video / Wan 2.2 / diagram renderers understand exact visual style cleanly)."
        )
    elif eff_lang == "hinglish":
        lang_instructions = (
            "SCRIPT LANGUAGE REQUIREMENT — HINGLISH (Romanized Hindi + English):\n"
            "- Write EVERY scene's 'narration', 'scene_title', 'subtitle', 'key_points', 'nodes[].label', 'nodes[].sublabel', "
            "plus 'header_title', 'youtube_title', 'youtube_description', and 'instagram_caption' in natural conversational Indian Hinglish "
            "(Romanized Hindi blended cleanly with English tech terms — e.g. 'Jab traffic 10x spike hota hai, ek server choke ho jata hai').\n"
            "- Keep ONLY 'visual_prompt' in detailed English."
        )
    else:
        lang_instructions = (
            "SCRIPT LANGUAGE REQUIREMENT — ENGLISH:\n"
            "- Write every scene's 'narration', 'visual_prompt', 'youtube_title', 'youtube_description', and 'instagram_caption' in clear, crisp English."
        )

    target_word_hint = (
        f"Target ~{max(160, mins * 145)}–{max(220, mins * 175)} total spoken words across the script (~600–1,000 spoken words for 4–7 minute explainers)."
        if mins >= 4
        else f"Each scene narration should average 18–28 crisp spoken words tailored to a {mins}-minute video."
    )

    prompt = f"""Create ONE unified, production-grade {'animated character reel' if is_animated_reel else ('paper-drawn sketch explainer' if is_paper_sketch else 'visual explainer')} script for "{req.topic}" (context: "{req.context}", focus angle: "{req.gap_angle}").{source_block}{creator_angle_block}
Target length: {mins} minute(s) = EXACTLY {est_scenes} scenes (sequential beats, ids 1..{est_scenes}). {target_word_hint}
{lang_instructions}
{grounding_rules}
{blueprint_instructions}
{"Each scene MUST specify duration_sec: 5.0 and a rich 5s motion prompt locked to character_bible." if is_animated_reel else "Pick a fitting archetype from: intro_hero | cluster_hub | roadmap | concept_pill_flow | stacked_anatomy | partition_grid | offset_timeline | comparison_split | outro_summary. Every scene_title MUST be unique and UPPERCASE, keeping card/node labels strictly 3-5 words."}

Return strict JSON:
{{
  "header_title": "SHORT UPPERCASE HEADER",
  "header_badge": "SHORT PILL",
  {"\"character_bible\": {\"character_name\": \"...\", \"character_look\": \"...\", \"outfit\": \"...\", \"art_style\": \"...\", \"colors\": \"...\", \"lighting\": \"...\", \"camera_moves\": \"...\", \"shot_pacing\": \"5s energetic beats\"}," if is_animated_reel else ""}
  "youtube_title": "Compelling YouTube title",
  "youtube_description": "Hook + bullets + hashtags",
  "youtube_tags": "comma, separated, tags",
  "instagram_caption": "Reels caption with @distributedcraft",
  "scenes": [
    {{
      "id": 1,
      "clip": "1.mp4",
      "scene_title": "TOPIC-SPECIFIC HEADLINE",
      "archetype": "intro_hero",
      "beat_role": "hook",
      "duration_sec": {5.0 if is_animated_reel else 10.0},
      "key_points": ["Key Insight 1", "Key Insight 2", "Key Insight 3"],
      "nodes": [{{"label": "Component A", "sublabel": "Role or metric"}}, {{"label": "Component B", "sublabel": "Role or metric"}}],
      "narration": "Crisp narration or beat caption.",
      "visual_prompt": "Detailed visual motion/diagram prompt."
    }}
  ]
}}"""
    from core.db import emit_step_log
    set_task_progress(pct=18, done=1, total=4, unit="steps", stage=f"Building unified {topic_category} prompt", remaining_label="3 steps left")
    emit_step_log(f"Prepared unified {topic_category} script prompt ({est_scenes} target beats) for '{req.topic}' — generating single coherent draft...")
    plan = None
    set_task_progress(pct=35, done=2, total=4, unit="steps", stage="Generating unified script & scene prompts", remaining_label="2 steps left")
    raw = call_llm(prompt, json_mode=True, token=x_user_token)
    if raw:
        try:
            plan = json.loads(raw)
            emit_step_log(f"Parsed {len(plan.get('scenes') or [])} structured scenes from LLM JSON")
        except Exception:
            plan = None

    # Lightweight Pre-Save Validation Gate: reject & regenerate ONCE cleanly (never concatenate drafts)
    if plan and isinstance(plan.get("scenes"), list) and plan["scenes"] and (not is_animated_reel) and (not is_kids_mode):
        crit_errs, soft_warns = validate_generated_script(
            plan,
            req.topic,
            req.context,
            mins,
            topic_category,
            source_notes=grounded_notes,
            expected_scenes=est_scenes,
            has_raw_scenes=True,
            language=eff_lang,
        )
        if crit_errs or soft_warns:
            reasons_txt = "; ".join(crit_errs + soft_warns)
            bullet_reasons = "\n".join(f"- {r}" for r in (crit_errs + soft_warns))
            emit_step_log(f"Validation flagged issues ({reasons_txt}) — regenerating one clean replacement script...")
            regen_prompt = f"""{prompt}

VALIDATION REJECTION REASONS FROM PREVIOUS DRAFT (FIX EVERY ONE COMPLETELY IN THIS REPLACEMENT SCRIPT):
{bullet_reasons}
Return one completely new, cohesive JSON script from Scene 1 to final scene."""
            regen_raw = call_llm(regen_prompt, json_mode=True, token=x_user_token)
            if regen_raw:
                try:
                    regen_plan = json.loads(regen_raw)
                    if isinstance(regen_plan, dict) and isinstance(regen_plan.get("scenes"), list) and regen_plan["scenes"]:
                        plan = regen_plan
                        crit_errs, soft_warns = validate_generated_script(
                            plan,
                            req.topic,
                            req.context,
                            mins,
                            topic_category,
                            source_notes=grounded_notes,
                            expected_scenes=est_scenes,
                            has_raw_scenes=True,
                            language=eff_lang,
                        )
                except Exception:
                    pass

            # Re-evaluate non-CTA critical checks if LLM retry was unavailable or kept failing
            non_cta_crit = [e for e in crit_errs if "Subscribe/CTA" not in e and "Intermediate closing" not in e]
            if non_cta_crit:
                err_msg = f"Generated script failed validation checks: {'; '.join(non_cta_crit)}"
                emit_step_log(err_msg)
                upsert_project_state(
                    x_user_token,
                    slug=slug,
                    title=req.topic,
                    status="needs_review",
                    last_module="module3_script",
                    last_action="validation_failed",
                    meta={"errors": non_cta_crit, "topic": req.topic},
                    creator_angle=creator_angle if has_creator_angle else None,
                )
                raise HTTPException(status_code=422, detail=err_msg)

        cleaned_scenes = _dedupe_unique_scenes(_strip_early_outros(plan["scenes"]))
        plan["scenes"] = cleaned_scenes
        if len(cleaned_scenes) < est_scenes:
            warn_msg = f"LLM generated {len(cleaned_scenes)} unique scenes (requested {est_scenes}); returned unique script without duplicating beats."
            plan["script_warning"] = warn_msg
            emit_step_log(warn_msg)
    elif plan and isinstance(plan.get("scenes"), list):
        plan["scenes"] = _dedupe_unique_scenes(plan["scenes"])

    if not plan or not isinstance(plan.get("scenes"), list) or not plan.get("scenes"):
        if grounded_notes and len(grounded_notes) >= 25:
            pasted_plan = _story_notes_to_plan(req.topic, req.context, grounded_notes, mins, active_story_mode, eff_lang)
            if pasted_plan:
                emit_step_log(f"Built {len(pasted_plan['scenes'])}-scene storyboard directly from your pasted story")
                plan = pasted_plan
        if not plan or not isinstance(plan.get("scenes"), list) or not plan.get("scenes"):
            err_detail = (
                f"Script generation failed for '{req.topic}': LLM failed or returned invalid scene JSON. "
                "Configure a working LLM provider/model or paste source notes instead of falling back to unrelated templates."
            )
            emit_step_log(err_detail)
            upsert_project_state(
                x_user_token,
                slug=slug,
                title=req.topic,
                status="needs_review",
                last_module="module3_script",
                last_action="llm_generation_failed",
                meta={"error": err_detail, "topic": req.topic},
                creator_angle=creator_angle if has_creator_angle else None,
            )
            raise HTTPException(status_code=502, detail=err_detail)

    from engines.scene_schema import cap_label_words, _dedupe_labels, _derive_scene_title, _is_archetype_or_generic_title

    hook_focus = (req.gap_angle or req.voice_style or req.context or "Visual architecture breakdown").strip()
    total_scenes_cnt = len(plan.get("scenes") or [])
    total_est_sec = int(sum(float(s.get("duration_sec") or (5 if is_animated_reel else 10)) for s in (plan.get("scenes") or [])))
    length_label = f"{mins} min (~{total_est_sec}s • {total_scenes_cnt} scenes)"

    seen_headers: set[str] = set()
    for idx, sc in enumerate(plan["scenes"], 1):
        sc["id"] = idx
        sc["clip"] = f"{idx}.mp4"
        cleaned_kps = _dedupe_labels(
            [
                str(k)
                for k in (sc.get("key_points") or [])
                if not _is_archetype_or_generic_title(str(k))
            ],
            max_items=6,
            max_words=5,
        )
        sc["key_points"] = cleaned_kps
        raw_hdr = _derive_scene_title(sc.get("scene_title") or "", sc, req.topic, idx - 1)
        raw_hdr = cap_label_words(raw_hdr, max_words=6).upper() or f"SECTION {idx}"
        if raw_hdr in seen_headers:
            raw_hdr = f"{raw_hdr} ({idx})"
        seen_headers.add(raw_hdr)
        sc["scene_title"] = raw_hdr

        sc_dur = int(round(float(sc.get("duration_sec") or (5 if is_animated_reel else 10))))
        raw_vp = str(sc.get("visual_prompt") or f"Visual explainer scene for {raw_hdr}.").strip()
        if "Hook/Focus:" not in raw_vp or "Length:" not in raw_vp:
            meta_tag = f"[Topic: {req.topic} | Hook/Focus: {hook_focus} | Length: {sc_dur}s scene / {length_label}]"
            sc["visual_prompt"] = f"{meta_tag}\n{raw_vp}"
        else:
            sc["visual_prompt"] = raw_vp

    desc_body = str(plan.get("youtube_description") or f"Visual breakdown of {req.topic}.").strip()
    if "Topic:" not in desc_body or "Hook / Focus:" not in desc_body or "Length:" not in desc_body:
        scene_outline = "\n".join(
            f"• Scene {s['id']}: {s['scene_title']}"
            for s in (plan.get("scenes") or [])[:8]
        )
        meta_header = (
            f"Topic: {req.topic}\n"
            f"Hook / Focus: {hook_focus}\n"
            f"Length: {length_label}"
        )
        plan["youtube_description"] = f"{meta_header}\n\n{desc_body}" + (f"\n\n{scene_outline}" if scene_outline and "• " not in desc_body else "")

    # Guarantee final scene ends with AT MOST ONE Subscribe CTA & enforce Creator Angle beat rules
    if plan["scenes"]:
        _apply_creator_angle_and_beat_roles(
            plan["scenes"],
            req.topic,
            creator_angle,
            is_kids_mode=is_kids_mode,
            is_animated_reel=is_animated_reel,
        )
        # Strip any accidental CTA from non-final scenes
        for non_final in plan["scenes"][:-1]:
            non_final["narration"] = _sanitize_spoken_narration(non_final.get("narration") or "", strip_cta=True)
        last_sc = plan["scenes"][-1]
        narr = _sanitize_spoken_narration(last_sc.get("narration") or "", strip_cta=False)
        if is_animated_reel:
            for sc in plan["scenes"]:
                sc.setdefault("duration_sec", 5.0)
        else:
            # Strip any duplicate Subscribe CTA sentences before appending a single clean CTA
            narr_clean = _SUBSCRIBE_CTA_SENTENCE_RE.sub("", narr).strip(" .!।🚀")
            if eff_lang == "hi":
                cta_tail = (
                    "ऐसे ही मज़ेदार बच्चों के सीखने वाले वीडियो के लिए Distributed Craft को सब्सक्राइब करें।"
                    if is_kids_mode
                    else "ऐसे ही और वीडियो के लिए Distributed Craft को सब्सक्राइब करें।"
                )
                sep = "। " if narr_clean else ""
                last_sc["narration"] = f"{narr_clean}{sep}{cta_tail}" if narr_clean else cta_tail
            elif eff_lang == "hinglish":
                cta_tail = (
                    "Aise hi fun kids learning videos ke liye Distributed Craft ko subscribe karein."
                    if is_kids_mode
                    else "Aise hi aur deep dives ke liye Distributed Craft ko subscribe karein."
                )
                last_sc["narration"] = f"{narr_clean}. {cta_tail}".lstrip(". ") if narr_clean else cta_tail
            else:
                cta_tail = (
                    "Subscribe to Distributed Craft for more fun kids study videos."
                    if is_kids_mode
                    else "Subscribe to Distributed Craft for more deep dives."
                )
                last_sc["narration"] = f"{narr_clean}. {cta_tail}".lstrip(". ") if narr_clean else cta_tail
            last_sc["archetype"] = "outro_summary"
            last_sc["scene_title"] = "DISTRIBUTED CRAFT"
            last_sc["beat_role"] = "close"

    if has_creator_angle:
        plan["creator_angle"] = creator_angle

    cp = get_channel_project(x_user_token, int(req.channel_project_id)) if getattr(req, "channel_project_id", None) else None
    cp_defs = (cp or {}).get("defaults") or {}
    eff_engine = req.engine or cp_defs.get("engine") or plan.get("renderEngine") or "hyperframes"
    eff_aspect = req.aspect_ratio or cp_defs.get("aspect_ratio") or plan.get("aspectRatio") or "16:9"
    eff_fov = req.camera_fov or cp_defs.get("camera_fov") or ""
    raw_req_voice = (req.voice or cp_defs.get("voice") or "").strip()
    if eff_lang == "hi" and (not raw_req_voice or raw_req_voice.startswith("en-")):
        eff_voice = "hi-IN-SwaraNeural"
    elif eff_lang == "hinglish" and (not raw_req_voice or raw_req_voice.startswith(("en-US-", "en-GB-"))):
        eff_voice = "en-IN-PrabhatNeural"
    else:
        eff_voice = raw_req_voice or plan.get("voice") or "en-US-AndrewNeural"
    eff_vstyle = req.voice_style or req.gap_angle or cp_defs.get("default_hook") or ""

    plan["language"] = eff_lang
    plan["story_mode"] = active_story_mode
    plan["template_id"] = active_tpl_id
    plan["renderEngine"] = eff_engine
    plan["aspectRatio"] = eff_aspect
    plan["camera_fov"] = eff_fov
    plan["voice"] = eff_voice
    plan["voice_style"] = eff_vstyle
    if is_animated_reel:
        plan["character_bible"] = dict(req.character_bible or plan.get("character_bible") or {})
        plan["audio_mode"] = plan.get("audio_mode") or "music_only"
        plan["visual_style"] = "animated_character_reel"
    elif is_paper_sketch:
        plan["visual_style"] = "paper_sketch_2d"
    else:
        plan["visual_style"] = "kids_learning_2d" if is_kids_mode else (plan.get("visual_style") or "obsidian_2d_glass")
    plan["brand_watermark"] = ""
    plan["ambient_sfx"] = True
    plan["reveal_sfx"] = True
    plan["outro_cta"] = (
        "ऐसे ही और वीडियो के लिए Distributed Craft को सब्सक्राइब करें।"
        if eff_lang == "hi"
        else (
            "Aise hi aur deep dives ke liye Distributed Craft ko subscribe karein."
            if eff_lang == "hinglish"
            else (
                "Great Job! Subscribe to Distributed Craft for More Lessons!"
                if is_kids_mode
                else "Subscribe to Distributed Craft for more backend deep dives."
            )
        )
    )
    plan["slug"] = slug
    plan["topic"] = req.topic
    plan["context"] = req.context
    plan["hook_focus"] = hook_focus
    plan["length_label"] = length_label
    plan["target_minutes"] = mins
    if grounded_notes:
        plan["source_notes"] = grounded_notes
    full_script = "\n\n".join(s.get("narration", "") for s in plan["scenes"])
    set_task_progress(pct=82, done=3, total=4, unit="steps", stage="Checking retention score & saving", remaining_label="1 step left")
    plan["retention"] = simulate_retention_logic(req.topic, full_script, "YouTube", token=x_user_token)
    with open(os.path.join(pdir, "plan.json"), "w") as f:
        json.dump(plan, f, indent=2)
    set_task_progress(pct=100, done=4, total=4, unit="steps", stage="Script ready", remaining_label="Done")
    log_activity(x_user_token, "module3_script", "generate_script", topic_or_context=req.topic, slug=slug, payload=plan)
    upsert_project_state(
        x_user_token,
        slug=slug,
        title=req.topic,
        status="working_on",
        last_module="module3_script",
        last_action="script_ready",
        meta={"scene_count": len(plan["scenes"]), "retention_score": plan["retention"].get("overall_retention_score")},
        creator_angle=creator_angle if has_creator_angle else None,
    )
    if getattr(req, "channel_project_id", None):
        link_video_to_channel_project(
            x_user_token,
            int(req.channel_project_id),
            slug,
            title=req.topic,
            engine=eff_engine,
            settings={
                "aspect_ratio": eff_aspect,
                "engine": eff_engine,
                "template_id": active_tpl_id,
                "camera_fov": eff_fov,
                "story_mode": active_story_mode,
                "voice": eff_voice,
                "voice_style": eff_vstyle,
            },
        )
    return plan


def _build_creator_angle_fallbacks(topic: str, context: str = "", notes: str = "") -> list[dict[str, str]]:
    """Return 3 deterministic, topic-aware Creator Angle options (>= 8 words per core field) without outage leaks."""
    clean_topic = (topic or "").strip() or "this topic"
    ctx = (context or "").strip()
    note_hint = re.sub(r"\s+", " ", (notes or "").strip())[:80].rstrip(".,;:")
    note_clause = f" especially when evaluating {note_hint}" if note_hint else ""
    cat = classify_topic_category(clean_topic, ctx, notes)

    if cat == "career_industry":
        return [
            {
                "label": "Compensation Spread Reality",
                "my_take": f"Do not trust a single headline average for {clean_topic} without separating consulting titles from product-engineering total compensation.",
                "real_failure_mode": f"Small crowd-sourced samples mix entry implementation roles with global AI lab packages, hiding huge variance behind {clean_topic}{note_clause}.",
                "when_not_to_use": f"Skip postings tied to {clean_topic} if the role is disguised pre-sales support with zero ownership of production code.",
                "sign_in_line": f"After breaking down verified market filings and real salary bands behind {clean_topic}, here is what stands out.",
            },
            {
                "label": "Customer Reality Gap",
                "my_take": f"Hiring demand around {clean_topic} spikes because demos look easy while enterprise data silos and workflows stall live rollouts.",
                "real_failure_mode": f"Most teams overestimate model benchmarks while underestimating client security reviews, legacy schemas, and stakeholder friction{note_clause}.",
                "when_not_to_use": f"Avoid pivoting purely for hype if you strongly prefer isolated sprint tickets over live customer debugging.",
                "sign_in_line": f"Before judging the surge in {clean_topic}, look closely at what enterprises actually struggle to ship.",
            },
            {
                "label": "Long-Term Leverage Check",
                "my_take": f"Strong engineers win inside {clean_topic} by combining integration design with crisp executive communication rather than raw algorithmic speed.",
                "real_failure_mode": f"Engineers who only polish toy demos hit a wall once client production constraints require real architectural judgment{note_clause}.",
                "when_not_to_use": f"Hold off on roles lacking clear engineering career ladders or transparent equity and base pay breakdowns.",
                "sign_in_line": f"Here is what hiring managers actually filter for beyond surface job titles in {clean_topic}.",
            },
        ]

    if cat in ("tool_explainer", "comparison"):
        return [
            {
                "label": "Workflow Trade-Off",
                "my_take": f"Adopt {clean_topic} only after measuring whether it removes real team friction rather than just shifting complexity around.",
                "real_failure_mode": f"Teams underestimate day-two maintenance and integration drift when forcing {clean_topic} onto mismatched workflows{note_clause}.",
                "when_not_to_use": f"Skip {clean_topic} when built-in standard tooling already solves your team's problem with lower onboarding overhead.",
                "sign_in_line": f"After comparing how {clean_topic} holds up across real projects, here is the practical dividing line.",
            },
            {
                "label": "Adoption Boundary",
                "my_take": f"Judge {clean_topic} by team velocity six months after launch rather than first-hour demo convenience.",
                "real_failure_mode": f"Early excitement around {clean_topic} often breaks down once custom edge cases outgrow default abstractions{note_clause}.",
                "when_not_to_use": f"Avoid {clean_topic} on short-lived prototypes or small teams where maintenance cost outweighs productivity gains.",
                "sign_in_line": f"Look beyond showcase demos to see where {clean_topic} genuinely earns its complexity budget.",
            },
            {
                "label": "Decision Rubric",
                "my_take": f"Clear ownership matters more than feature checklists when deciding if {clean_topic} fits your engineering workflow.",
                "real_failure_mode": f"Unclear boundaries inside {clean_topic} lead teams to build brittle workarounds instead of using cleaner native patterns{note_clause}.",
                "when_not_to_use": f"Do not migrate to {clean_topic} without proving measurable gains over your current baseline workflow.",
                "sign_in_line": f"Here is the pragmatic checklist to evaluate {clean_topic} without falling for marketing claims.",
            },
        ]

    domain_clause = f" in {ctx} workloads" if ctx and ctx.lower() not in clean_topic.lower() else ""
    return [
        {
            "label": "Architecture Failure Mode",
            "my_take": f"Never deploy {clean_topic}{domain_clause} with default settings before stress-testing failover behavior under realistic traffic.",
            "real_failure_mode": f"Unbounded client retries on {clean_topic} amplified tail latency and stalled downstream requests for minutes under burst traffic{note_clause}.",
            "when_not_to_use": f"Skip {clean_topic} when a single small dataset or simple synchronous service keeps latency under 20 ms without extra moving parts.",
            "sign_in_line": f"After troubleshooting how {clean_topic} behaves under real production load, here is the boundary rule we follow.",
        },
        {
            "label": "Cost & Boundary Rule",
            "my_take": f"Treat {clean_topic} as an operational commitment you only add after exhausting simpler caching, indexing, and batching wins.",
            "real_failure_mode": f"Teams adopting {clean_topic} too early hit subtle state drift and cold-start timeouts that doubled infrastructure spend.",
            "when_not_to_use": f"Avoid {clean_topic} for low-throughput internal tools where operational simplicity outweighs distributed scale benefits.",
            "sign_in_line": f"Before adding {clean_topic} to your stack, look closely at where simple setups break and where they win.",
        },
        {
            "label": "Operational Trade-Off",
            "my_take": f"Most tutorials gloss over how {clean_topic} shifts failure recovery onto your on-call engineers instead of eliminating complexity.",
            "real_failure_mode": f"Misconfigured timeouts inside {clean_topic} masked silent partial failures until latency SLAs broke across downstream callers{note_clause}.",
            "when_not_to_use": f"Do not adopt {clean_topic} unless clear error budgets, health checks, and team ownership are already established.",
            "sign_in_line": f"Here is what benchmarks never show about operating {clean_topic} day to day in real production systems.",
        },
    ]


@router.post("/api/module3/suggest-creator-angle")
def suggest_creator_angle(req: CreatorAngleSuggestReq, x_user_token: Optional[str] = Header(default="default")):
    """Suggest 3 topic-specific Creator Angle presets (My Take, Real Failure Mode, When Not To Use, Sign-In Line)."""
    topic = (req.topic or "").strip()
    if not topic:
        raise HTTPException(400, "Enter a video topic first to suggest Creator Angle options.")

    ctx = (req.context or "").strip()
    notes = (req.notes or "").strip()
    prompt = f"""Generate 3 distinct, authentic Creator Angle options specifically tailored for a video on: "{topic}".
Context / Niche: "{ctx or 'Technical / Educational Explainer'}"
Reference Notes: "{notes[:600] or 'None provided'}"

STRICT RULES (required to pass YouTube Originality & YPP-Safety checks):
1. Every suggestion MUST be specific to "{topic}" — avoid generic boilerplate phrases.
2. Each of `my_take`, `real_failure_mode`, and `when_not_to_use` MUST be 10 to 24 words long (never short vague fragments under 8 words).
3. `real_failure_mode` must name a concrete bug, outage, bottleneck, edge case, or historical/practical consequence.
4. `when_not_to_use` must state a concrete boundary condition, threshold, or trade-off.
5. `sign_in_line` is a brief 1-sentence personal experience lead-in for Beat 2 (8 to 16 words).

Return STRICT JSON:
{{
  "suggestions": [
    {{
      "label": "Short 2-3 word angle tag",
      "my_take": "...",
      "real_failure_mode": "...",
      "when_not_to_use": "...",
      "sign_in_line": "..."
    }}
  ]
}}"""

    fallbacks = _build_creator_angle_fallbacks(topic, ctx, notes)
    parsed: list[dict[str, str]] = []
    raw = call_llm(prompt, json_mode=True, token=x_user_token)
    if raw:
        try:
            data = json.loads(raw)
            items = data.get("suggestions") if isinstance(data, dict) else None
            if isinstance(items, list):
                for idx, item in enumerate(items[:3]):
                    if not isinstance(item, dict):
                        continue
                    fb = fallbacks[idx % len(fallbacks)]
                    mt = str(item.get("my_take") or "").strip()
                    rf = str(item.get("real_failure_mode") or "").strip()
                    wn = str(item.get("when_not_to_use") or "").strip()
                    si = str(item.get("sign_in_line") or "").strip()
                    if len(re.findall(r"\w+", mt)) < 8:
                        mt = fb["my_take"]
                    if len(re.findall(r"\w+", rf)) < 8:
                        rf = fb["real_failure_mode"]
                    if len(re.findall(r"\w+", wn)) < 8:
                        wn = fb["when_not_to_use"]
                    if len(re.findall(r"\w+", si)) < 5:
                        si = fb["sign_in_line"]
                    parsed.append({
                        "label": str(item.get("label") or fb["label"]).strip()[:36],
                        "my_take": mt,
                        "real_failure_mode": rf,
                        "when_not_to_use": wn,
                        "sign_in_line": si,
                    })
        except Exception:
            parsed = []

    suggestions = parsed[:3] if parsed else fallbacks
    return {"ok": True, "topic": topic, "suggestions": suggestions}
