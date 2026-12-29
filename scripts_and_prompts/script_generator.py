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
    middle_needed = max(0, n_scenes - 3)
    for m_idx in range(middle_needed):
        tmpl = dict(middle_pool[m_idx % len(middle_pool)])
        sid = len(scenes) + 1
        tmpl["id"] = sid
        tmpl["clip"] = f"{sid}.mp4"
        if m_idx >= len(middle_pool):
            tmpl["scene_title"] = f"{tmpl['scene_title']} ({sid})"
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
        words = [w.strip(".,!?:;\"'()") for w in text.split() if len(w.strip(".,!?:;\"'()")) >= 2]
        hdr = f"SCENE {idx}" if eff_lang == "hi" else (" ".join(words[:3]).upper() or f"SCENE {idx}")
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
    scenes.append({
        "id": len(scenes) + 1,
        "clip": f"{len(scenes) + 1}.mp4",
        "scene_title": "DISTRIBUTED CRAFT",
        "archetype": "outro_summary",
        "key_points": ["Distributed Craft"],
        "narration": (
            "ऐसे ही और वीडियो के लिए Distributed Craft को Subscribe करें।"
            if eff_lang == "hi"
            else "Subscribe to Distributed Craft for more visual breakdowns."
        ),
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
        ("OPENING HOOK", "Wide establishing shot with smooth dolly-in introducing the main character bursting with curiosity in a glowing scenic environment.", f"Meet {subj}—the adventure begins right now."),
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


def _apply_creator_angle_and_beat_roles(
    scenes: list[dict],
    topic: str,
    creator_angle: dict[str, str],
    is_kids_mode: bool = False,
    is_animated_reel: bool = False,
) -> list[dict]:
    """Enforce Beat 1/2/Body/Close rules and assign semantic beat_role labels."""
    if not scenes:
        return scenes

    my_take = creator_angle.get("my_take", "")
    fail_mode = creator_angle.get("real_failure_mode", "")
    when_not = creator_angle.get("when_not_to_use", "")
    sign_in = creator_angle.get("sign_in_line", "")
    has_ca = any((my_take, fail_mode, when_not, sign_in))
    total = len(scenes)

    # Beat 1 (0-10s): role="hook", ban greetings, open with real_failure_mode or my_take
    b1 = scenes[0]
    b1["beat_role"] = "hook"
    if not is_animated_reel:
        n1 = _strip_banned_beat1_greeting(b1.get("narration") or "") if (has_ca or not is_kids_mode) else str(b1.get("narration") or "")
        lead = fail_mode or my_take
        if lead and lead.lower() not in n1.lower():
            lead_clean = lead.rstrip(" .!")
            n1 = f"{lead_clean}. {n1}".strip() if n1 else f"{lead_clean}."
        elif not n1:
            n1 = f"Most teams hit a hidden failure mode in {topic} before traffic even doubles."
        b1["narration"] = n1

    # Beat 2 (10-20s): sign_in (only if provided) + promise, or my_take
    if total >= 2:
        b2 = scenes[1]
        if sign_in:
            b2["beat_role"] = "sign_in"
            n2 = str(b2.get("narration") or "").strip()
            if sign_in.lower() not in n2.lower():
                sign_clean = sign_in.rstrip(" .!")
                promise = n2 if n2 else f"Today we break down how {topic} actually holds up in production."
                b2["narration"] = f"{sign_clean} — {promise}"
        elif my_take and total > 3:
            b2["beat_role"] = "my_take"
            n2 = str(b2.get("narration") or "").strip()
            if my_take.lower() not in n2.lower():
                b2["narration"] = f"{my_take.rstrip(' .!')}. {n2}".strip()
        elif not b2.get("beat_role"):
            b2["beat_role"] = "body"

    # Body beats: weave real_failure_mode ("failure_mode") & when_not_to_use ("boundary") into >= 2 beats
    body_start = 2 if total >= 4 else 1
    body_end = total - 1 if total >= 2 else total
    body_indices = list(range(body_start, body_end))

    if body_indices:
        fail_idx = body_indices[0]
        scenes[fail_idx]["beat_role"] = "failure_mode"
        if fail_mode and fail_mode.lower() not in str(scenes[fail_idx].get("narration") or "").lower():
            cur = str(scenes[fail_idx].get("narration") or "").strip()
            scenes[fail_idx]["narration"] = f"Real failure mode: {fail_mode.rstrip(' .!')}. {cur}".strip()

        if body_indices:
            bound_idx = body_indices[-1]
            scenes[bound_idx]["beat_role"] = "boundary"
            if when_not and when_not.lower() not in str(scenes[bound_idx].get("narration") or "").lower():
                cur_b = str(scenes[bound_idx].get("narration") or "").strip()
                prefix = when_not.rstrip(" .!")
                if not re.match(r"^(?:skip|avoid|never|do not|don't)\b", prefix, re.IGNORECASE):
                    prefix = f"Skip this approach when {prefix[0].lower() + prefix[1:] if len(prefix) > 1 else prefix}"
                scenes[bound_idx]["narration"] = f"{prefix}. {cur_b}".strip()

        for bi in body_indices:
            if not scenes[bi].get("beat_role"):
                if my_take and bi == body_indices[min(1, len(body_indices) - 1)]:
                    scenes[bi]["beat_role"] = "my_take"
                    if my_take.lower() not in str(scenes[bi].get("narration") or "").lower():
                        scenes[bi]["narration"] = f"{my_take.rstrip(' .!')}. {scenes[bi].get('narration', '')}".strip()
                else:
                    scenes[bi]["beat_role"] = "body"
    elif total == 2 and when_not:
        if not scenes[0].get("beat_role"):
            scenes[0]["beat_role"] = "hook"

    # Final Beat: role="close", contrast when to use vs when not to use
    if total >= 2:
        blast = scenes[-1]
        blast["beat_role"] = "close"
        narr_last = str(blast.get("narration") or "").strip()
        if when_not and not is_animated_reel and "vs" not in narr_last.lower():
            wn_clean = when_not.rstrip(" .!")
            if re.match(r"^(?:skip|avoid|never|do not|don't)\b", wn_clean, re.IGNORECASE):
                wn_phrase = wn_clean[0].lower() + wn_clean[1:] if len(wn_clean) > 1 else wn_clean
            else:
                wn_phrase = f"skip it when {wn_clean}"
            use_part = f"Use this when workload scale demands {topic}" if len(topic) < 48 else "Use this when production scale demands it"
            if when_not.lower() not in narr_last.lower():
                narr_last = f"{use_part}, vs. {wn_phrase}. {narr_last}".strip()
            else:
                narr_last = f"{use_part}, vs. when it becomes overkill. {narr_last}".strip()
            blast["narration"] = narr_last

    valid_roles = {"hook", "sign_in", "my_take", "failure_mode", "boundary", "body", "close"}
    for sc in scenes:
        if sc.get("beat_role") not in valid_roles:
            sc["beat_role"] = "body"
    return scenes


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
    eff_lang = "hi" if str(getattr(req, "language", "en") or "en").strip().lower().startswith("hi") else "en"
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

    grounded_notes = (req.source_notes or "").strip()
    if not grounded_notes and (req.source_url or "").strip():
        try:
            grounded_notes = ingest_source_url(req.source_url).get("summary_text", "")
        except Exception:
            grounded_notes = ""

    source_block = f"\n\nGrounded Source Material (use exact facts, components, and numbers from this):\n{grounded_notes[:3000]}\n" if grounded_notes else ""
    creator_angle_block = ""
    if has_creator_angle:
        creator_angle_block = f"""

CREATOR ANGLE & OPINION INJECTION (MANDATORY):
- Creator Rule of Thumb (my_take): "{creator_angle['my_take']}"
- Concrete Edge Case / Outage (real_failure_mode): "{creator_angle['real_failure_mode']}"
- Boundary Condition / Trade-off (when_not_to_use): "{creator_angle['when_not_to_use']}"
- Personal Sign-in for Beat 2 (sign_in_line): "{creator_angle['sign_in_line'] or '(omitted — do not add generic sign-in)'}"

STRICT BEAT RULES & TAGGING:
- Tag EVERY scene with "beat_role": one of "hook" | "sign_in" | "my_take" | "failure_mode" | "boundary" | "body" | "close".
- Beat 1 (0-10s, beat_role="hook"): Open IMMEDIATELY with the concrete real_failure_mode or my_take. STRICTLY BAN greetings ("Hello guys", "Hey guys", "Welcome back", "In this video").
- Beat 2 (10-20s): {f'Set beat_role="sign_in", insert "{creator_angle["sign_in_line"]}", then state the core video promise.' if creator_angle["sign_in_line"] else 'Skip personal greeting and sharpen the thesis/my_take + video promise immediately.'}
- Body Beats: Weave real_failure_mode (beat_role="failure_mode") and when_not_to_use (beat_role="boundary") into AT LEAST 2 distinct beats with concrete production judgment rather than textbook definitions.
- Final Beat (beat_role="close"): Explicitly contrast when to use the approach vs. when_not_to_use it, closing cleanly with the Subscribe CTA.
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
    elif use_blueprint:
        blueprint_instructions = f"""
Follow the Obsidian Glassdeck Tech Blueprint visual style across ALL {est_scenes} slides (scaled to {mins} minute(s) — NEVER cap at 8 slides):
- Slide 1: "WHAT IS <TOPIC>?" | archetype "comparison_split" | 2 nodes comparing Legacy/Slow path vs <Topic>/Fast path.
- Slide 2: "CORE ARCHITECTURE" | archetype "stacked_anatomy" | 4 key_points (3-5 words each) + 1 concrete "callout" example (e.g. a real SQL query, CLI command, or key lookup).
- Slides 3 to {max(3, est_scenes - 1)}: Deep progressive architectural chapters tailored to {mins} minute(s) ({est_scenes} total slides) covering Real-World Use Cases ("roadmap"), Execution Flow ("concept_pill_flow"), Ecosystem ("cluster_hub"), Scalability/Sharding ("partition_grid"), Replication/Durability ("offset_timeline"), Write/Read Paths, Bottlenecks, Benchmarks, Failure Modes, and Trade-Offs — every slide MUST have a unique UPPERCASE scene_title.
- Slide {est_scenes} (FINAL SLIDE): "DISTRIBUTED CRAFT" | archetype "outro_summary" | narration ends with "Subscribe to Distributed Craft for more backend deep dives."
"""

    lang_instructions = (
        "SCRIPT LANGUAGE REQUIREMENT — HINDI (हिंदी):\n"
        "- Write every scene's 'narration', plus 'youtube_title', 'youtube_description', and 'instagram_caption', in natural, engaging conversational Hindi (Devanagari script, e.g. बक्सर का युद्ध 1764, मीर कासिम, हेक्टर मुनरो).\n"
        "- Keep 'visual_prompt' in detailed English (so AI video / Wan 2.2 / diagram renderers understand exact visual style cleanly).\n"
        "- Keep 'scene_title' and diagram 'key_points'/'nodes' concise (2-5 words; Devanagari or clean English labels work)."
        if eff_lang == "hi"
        else "SCRIPT LANGUAGE REQUIREMENT — ENGLISH:\n- Write every scene's 'narration', 'visual_prompt', 'youtube_title', 'youtube_description', and 'instagram_caption' in clear, crisp English."
    )

    prompt = f"""Create a production-grade {'animated character reel' if is_animated_reel else ('paper-drawn sketch explainer' if is_paper_sketch else 'visual explainer')} script for "{req.topic}" (context: "{req.context}", focus angle: "{req.gap_angle}").{source_block}{creator_angle_block}
Target length: {mins} minute(s) = EXACTLY {est_scenes} scenes (beats).
{lang_instructions}
{blueprint_instructions}
{"Each scene MUST specify duration_sec: 5.0 and a rich 5s motion prompt locked to character_bible." if is_animated_reel else "Each scene narration MUST be 18-28 spoken words at natural +0% pace with concrete depth. Pick a fitting archetype from: intro_hero | cluster_hub | roadmap | concept_pill_flow | stacked_anatomy | partition_grid | offset_timeline | comparison_split | outro_summary. Every scene_title MUST be unique and UPPERCASE, keeping card/node labels strictly 3-5 words."}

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
      "scene_title": "OPENING HOOK",
      "beat_role": "hook",
      "duration_sec": {5.0 if is_animated_reel else 10.0},
      "key_points": ["Character", "Shot 1"],
      "narration": "Crisp narration or beat caption.",
      "visual_prompt": "Detailed visual motion/diagram prompt."
    }}
  ]
}}"""
    from core.db import emit_step_log
    set_task_progress(pct=18, done=1, total=4, unit="steps", stage=f"Building {est_scenes}-scene prompt", remaining_label="3 steps left")
    emit_step_log(f"Prepared {est_scenes}-scene prompt structure for '{req.topic}' (mode: {active_story_mode}, template: {active_tpl_id}) — searching/generating content...")
    plan = None
    set_task_progress(pct=35, done=2, total=4, unit="steps", stage="Generating script & scene prompts", remaining_label="2 steps left")
    raw = call_llm(prompt, json_mode=True, token=x_user_token)
    if raw:
        try:
            plan = json.loads(raw)
            emit_step_log(f"Parsed {len(plan.get('scenes') or [])} structured scenes from LLM JSON")
        except Exception:
            plan = None

    if plan and isinstance(plan.get("scenes"), list) and (not is_animated_reel) and (not is_kids_mode):
        existing_scenes = list(plan["scenes"])
        if 0 < len(existing_scenes) < est_scenes - 2:
            filler_plan = (
                _paper_sketch_fallback(req.topic, req.context, mins, language=eff_lang, target_scenes=est_scenes)
                if is_paper_sketch
                else _obsidian_blueprint_fallback(req.topic, req.context, mins, target_scenes=est_scenes)
            )
            seen_t = {str(s.get("scene_title") or "").strip().upper() for s in existing_scenes}
            has_outro = str(existing_scenes[-1].get("archetype") or "").strip().lower() == "outro_summary" or "DISTRIBUTED CRAFT" in str(existing_scenes[-1].get("scene_title") or "").upper()
            outro_sc = existing_scenes.pop() if has_outro and len(existing_scenes) > 1 else None
            need = max(0, est_scenes - len(existing_scenes) - (1 if outro_sc else 0))
            candidates = [
                s for s in (filler_plan.get("scenes") or [])[2:-1]
                if str(s.get("scene_title") or "").strip().upper() not in seen_t
            ]
            while len(candidates) < need:
                for s in (filler_plan.get("scenes") or [])[2:-1]:
                    candidates.append(dict(s))
                    if len(candidates) >= need:
                        break
            for extra in candidates[:need]:
                existing_scenes.append(dict(extra))
            if outro_sc:
                existing_scenes.append(outro_sc)
            plan["scenes"] = existing_scenes
            emit_step_log(f"Expanded storyboard to {len(existing_scenes)} scenes to match {mins}m target length")

    if not plan or "scenes" not in plan:
        if grounded_notes and len(grounded_notes) >= 25:
            pasted_plan = _story_notes_to_plan(req.topic, req.context, grounded_notes, mins, active_story_mode, eff_lang)
            if pasted_plan:
                emit_step_log(f"Built {len(pasted_plan['scenes'])}-scene storyboard directly from your pasted story")
                plan = pasted_plan
        if not plan or "scenes" not in plan:
            if is_animated_reel:
                emit_step_log("Using verified Animated Character Reel storyboard + Character & Art-Style Bible")
                plan = _animated_reel_fallback(req.topic, req.context, mins, char_bible_override=req.character_bible)
            elif is_kids_mode:
                emit_step_log("Using verified 6-Slide Kids Learning Studio storyboard")
                plan = _kids_learning_fallback(req.topic, req.context, mins)
            elif is_paper_sketch:
                emit_step_log(f"Using verified Paper-Drawn Sketch storyboard ({est_scenes} slides · {eff_lang.upper()})")
                plan = _paper_sketch_fallback(req.topic, req.context, mins, language=eff_lang, target_scenes=est_scenes)
            elif use_blueprint:
                emit_step_log(f"Using verified Obsidian Glassdeck Blueprint storyboard fallback ({est_scenes} slides)")
                plan = _obsidian_blueprint_fallback(req.topic, req.context, mins, target_scenes=est_scenes)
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

    # Guarantee final scene ends with Distributed Craft Subscribe CTA & enforce Creator Angle beat rules
    if plan["scenes"]:
        _apply_creator_angle_and_beat_roles(
            plan["scenes"],
            req.topic,
            creator_angle,
            is_kids_mode=is_kids_mode,
            is_animated_reel=is_animated_reel,
        )
        last_sc = plan["scenes"][-1]
        narr = str(last_sc.get("narration") or "").strip()
        if is_animated_reel:
            for sc in plan["scenes"]:
                sc.setdefault("duration_sec", 5.0)
        else:
            if "subscribe to distributed craft" not in narr.lower():
                narr_clean = re.sub(r"\s*(?:stay tuned[^.!]*|subscribe[^.!]*)[.!🚀]*$", "", narr, flags=re.IGNORECASE).rstrip(" .!🚀")
                cta_tail = (
                    "Subscribe to Distributed Craft for more fun kids study videos."
                    if is_kids_mode
                    else "Subscribe to Distributed Craft for more backend deep dives."
                )
                last_sc["narration"] = (narr_clean + ". " + cta_tail).lstrip(". ")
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
        "ऐसे ही और वीडियो के लिए Distributed Craft को Subscribe करें।"
        if eff_lang == "hi"
        else (
            "Great Job! Subscribe to Distributed Craft for More Lessons!"
            if is_kids_mode
            else "Subscribe to Distributed Craft for more backend deep dives."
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
    """Return 3 deterministic, topic-grounded Creator Angle options (>= 8 words per core field)."""
    clean_topic = (topic or "").strip() or "this architecture"
    ctx = (context or "").strip()
    note_hint = re.sub(r"\s+", " ", (notes or "").strip())[:80].rstrip(".,;:")
    note_clause = f" especially when dealing with {note_hint}" if note_hint else ""
    domain_clause = f" in {ctx} workloads" if ctx and ctx.lower() not in clean_topic.lower() else ""

    return [
        {
            "label": "Production Outage",
            "my_take": f"Never deploy {clean_topic}{domain_clause} with default settings before load-testing failover behavior under peak traffic spikes.",
            "real_failure_mode": f"During a peak traffic surge on {clean_topic}, silent retry storms tripled tail latency and froze downstream writes for 9 minutes{note_clause}.",
            "when_not_to_use": f"Skip {clean_topic} when a single small dataset or simple synchronous service keeps p99 latency under 20 ms without extra moving parts.",
            "sign_in_line": f"After troubleshooting how {clean_topic} actually behaves under production stress, here is the rule we follow.",
        },
        {
            "label": "Cost & Boundary Rule",
            "my_take": f"Treat {clean_topic} as an operational commitment you only add after exhausting simpler caching, indexing, and batching wins.",
            "real_failure_mode": f"Teams adopting {clean_topic} too early hit subtle state drift and cold-start timeouts that doubled cloud spend during routine deploys.",
            "when_not_to_use": f"Avoid {clean_topic} for low-throughput internal tools or prototypes where operational simplicity outweighs distributed scale benefits.",
            "sign_in_line": f"Before adding {clean_topic} to your stack, look closely at where simple setups break and where they win.",
        },
        {
            "label": "Contrarian Reality Check",
            "my_take": f"Most tutorials gloss over how {clean_topic} shifts failure recovery onto your on-call team instead of eliminating complexity.",
            "real_failure_mode": f"A subtle misconfiguration inside {clean_topic} bypassed staging checks and dropped 14% of critical background events until queues overflowed.",
            "when_not_to_use": f"Do not reach for {clean_topic} unless you have observability alerting, replay safety, and clear team ownership already in place.",
            "sign_in_line": f"Here is what benchmarks never show about running {clean_topic} day to day in real production systems.",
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
