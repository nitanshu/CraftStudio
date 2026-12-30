"""Module Templates: Curated & Custom Reusable Video Style Templates with 24s Playable Demos."""
import json
import os
import subprocess
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from core.config import DATA_DIR, PROJECTS_DIR, STATIC_DIR, ffprobe_duration, slugify
from core.db import log_activity

router = APIRouter(tags=["templates"])

TEMPLATES_FILE = os.path.join(DATA_DIR, "templates.json")
DEFAULT_TEMPLATE_FILE = os.path.join(DATA_DIR, "default_template.json")
DISCARDED_SLUGS_FILE = os.path.join(DATA_DIR, "discarded_slugs.json")
DEFAULT_GO_TO_TEMPLATE_ID = "obsidian_technical_blueprint"
TEMPLATE_DEMOS_DIR = os.path.join(STATIC_DIR, "templates")
os.makedirs(TEMPLATE_DEMOS_DIR, exist_ok=True)


def _demo_duration(demo_url: str, default_s: float = 24.0) -> float:
    if not demo_url.startswith("/static/"):
        return default_s
    rel = demo_url[len("/static/"):]
    fpath = os.path.join(STATIC_DIR, rel)
    if os.path.exists(fpath):
        try:
            return round(ffprobe_duration(fpath), 1)
        except Exception:
            pass
    return default_s


BUILTIN_TEMPLATES: list[dict] = [
    {
        "id": "obsidian_technical_blueprint",
        "name": "Distributed Craft: Obsidian Glassdeck Tech Blueprint (Go-To Main)",
        "category": "Studio Preset",
        "source_label": "Go-To Main Technical Explainer • Verified Redis Masterclass Style",
        "youtube_url": "",
        "engine": "hyperframes",
        "voice": "en-US-AndrewNeural",
        "aspect_ratio": "16:9",
        "dimension": "2D Frosted Obsidian Glass",
        "camera_angle": "Static Wide Stage + Synchronized Card Reveals",
        "diagrams": "Obsidian Glassdeck visual system: Split VS, Key-Lookup + callout, 2×2 Use Cases, Flow Pipeline, Ecosystem Hub, Sharding Grid, Replication Timeline, Pulsing CTA Outro (slides scale by video length)",
        "background": "#07080c Obsidian Grid + #66fcf1 Cyan & #10b981 Emerald",
        "audio_profile": "en-US-AndrewNeural • -24 dB BGM + transition whooshes & card-reveal pops + 3s fade-to-black tail",
        "visual_prompt_style": (
            "Distributed Craft Obsidian Glassdeck technical explainer (#07080c) with uppercase section headers, "
            "frosted-glass cyan (#66fcf1) and emerald (#10b981) diagrams, 3-5 word labels, concrete code/query callout, "
            "word-synced reveals, consistent bottom-right circular logo, -24 dB BGM + SFX, and 3s end-screen fade-to-black."
        ),
        "description": (
            "Your verified go-to technical explainer template: frosted Obsidian Glassdeck visual style whose slide count scales automatically with video length (~6 slides/min, e.g. ~30 slides for 5 min)."
        ),
        "demo_url": "/static/templates/obsidian_glass_blueprint_demo.mp4",
        "source_slug": "what_is_redis",
        "default_topic": "What is Redis",
        "story_mode": "tech",
        "is_builtin": True,
    },
    {
        "id": "instant_video_sketch_studio",
        "name": "Instant Video: Hand-Drawn 2D & Math Sketch Studio ($0)",
        "category": "Instant Video",
        "source_label": "Instant Video Studio • Rough.js + MathJax + Kokoro 82M",
        "youtube_url": "",
        "engine": "explainroo",
        "voice": "af_heart",
        "aspect_ratio": "16:9",
        "dimension": "2D Hand-Drawn Diagrams & MathJax",
        "camera_angle": "2D Sketch Canvas + Progressive Draw Reveals",
        "diagrams": "Rough.js hand-drawn boxes, arrows, MathJax equations, 1,854 crisp tech icons",
        "background": "#0f172a Studio Dark Slate / Paper Sketch",
        "audio_profile": "af_heart (Kokoro 82M) • Whisper word-synced visual cues + ambient synth",
        "visual_prompt_style": (
            "Self-contained Instant Video 2D sketch explainer with Rough.js diagrams, MathJax formulas, "
            "Whisper word-timed reveals, and $0 offline Kokoro voiceover."
        ),
        "description": (
            "Zero-cost self-contained Instant Video template: hand-drawn Rough.js architecture sketches, "
            "MathJax formulas, offline Kokoro voiceover, and Whisper-synced cues."
        ),
        "demo_url": "/static/templates/blueprint_editorial_demo.mp4",
        "source_slug": "",
        "default_topic": "How Consistent Hashing Works",
        "story_mode": "tech",
        "is_builtin": True,
    },
    {
        "id": "yt_latest_kafka_masterclass",
        "name": "Distributed Craft: Obsidian 2D Vector (Latest YouTube Upload)",
        "category": "Published YouTube",
        "source_label": "Latest YouTube Video • Apache Kafka Explained in 5 Minutes",
        "youtube_url": "https://www.youtube.com/watch?v=y9FUBooIUPM",
        "engine": "hyperframes",
        "voice": "en-US-AndrewNeural",
        "aspect_ratio": "16:9",
        "dimension": "2D Flat Vector",
        "camera_angle": "Static Wide Stage + Smooth Crossfades",
        "diagrams": "Rounded cluster/broker boxes, dashed packet pulses, state & retention lanes",
        "background": "#07080c Obsidian Grid + #66fcf1 Cyan & #10b981 Emerald",
        "audio_profile": "en-US-AndrewNeural • -26 dB ambient BGM + UI SFX (2s end fade)",
        "visual_prompt_style": (
            "Dark obsidian (#07080c) grid canvas with #66fcf1 cyan & #10b981 emerald accents, crisp ByteByteGo-style "
            "2D rounded containers, animated packet pulses, and Distributed Craft bottom-right circular logo."
        ),
        "description": "Exact template of your latest YouTube release — crisp 2D vector diagrams, zero captions clutter, ambient BGM bed, and Distributed Craft branding.",
        "demo_url": "/static/templates/yt_latest_kafka_demo.mp4",
        "source_slug": "kafka_101_full",
        "default_topic": "Apache Kafka Explained (Kafka 101 Full)",
        "story_mode": "tech",
        "is_builtin": True,
    },
    {
        "id": "analyzer_redis_100s",
        "name": "Video Analyzer Blueprint: Fast 100s Tech Breakdown",
        "category": "Video Analyzer",
        "source_label": "Analyzed Yesterday • Redis in 100 Seconds (Watch Reference)",
        "youtube_url": "https://www.youtube.com/watch?v=G1rOthIU-uo",
        "engine": "hyperframes",
        "voice": "en-US-AndrewNeural",
        "aspect_ratio": "16:9",
        "dimension": "2D High-Tempo Vector",
        "camera_angle": "Snappy Cut-to-Beat Framing",
        "diagrams": "Flat vector icons, dashed data-flow connectors, comparison splits",
        "background": "#07080c Dark Slate Canvas + Neon Cyan Highlights",
        "audio_profile": "en-US-AndrewNeural • High-retention tight beat pacing",
        "visual_prompt_style": (
            "High-tempo 100-second technical explainer with crisp flat 2D vector icons, dashed flow arrows, "
            "labeled subsystem boxes, and concise high-retention narration."
        ),
        "description": "The exact Video Analyzer template you tested yesterday — punchy 100s explainer pacing, clean vector flow arrows, and clear multi-beat visuals.",
        "demo_url": "/static/templates/analyzer_redis_100s_demo.mp4",
        "source_slug": "redis_in_100_seconds_223356",
        "default_topic": "Redis in 100 Seconds",
        "story_mode": "tech",
        "is_builtin": True,
    },
    {
        "id": "yt_redis_cluster_isometric_25d",
        "name": "Distributed Craft: 2.5D Isometric Cluster Cubes (YouTube)",
        "category": "Published YouTube",
        "source_label": "Published YouTube • Redis Cluster Explained in 60 Seconds",
        "youtube_url": "https://www.youtube.com/watch?v=ckaIw0NRGcQ",
        "engine": "inhouse_animated",
        "voice": "en-US-ChristopherNeural",
        "aspect_ratio": "16:9",
        "dimension": "2.5D / 3D Isometric",
        "camera_angle": "Elevated Isometric Orbit Perspective",
        "diagrams": "3D isometric server cubes, sharding rings, quorum & failover links",
        "background": "#06080d Deep Space Isometric Grid + Cyan Glow",
        "audio_profile": "en-US-ChristopherNeural • Crisp -14 LUFS narration",
        "visual_prompt_style": (
            "3D isometric glass server blocks on deep #06080d space grid with glowing cyan/emerald packet flow, "
            "elevated isometric camera perspective, and fault-tolerant failover visuals."
        ),
        "description": "3D isometric server architecture style used in your published Redis Cluster breakdown — ideal for sharding, failover, and distributed consensus topics.",
        "demo_url": "/static/templates/yt_isometric_25d_demo.mp4",
        "source_slug": "",
        "default_topic": "Redis Cluster Explained in 60 Seconds",
        "story_mode": "tech",
        "is_builtin": True,
    },
    {
        "id": "yt_vertical_shorts_9x16",
        "name": "Vertical Shorts / Reels Kinetic Vector (9:16)",
        "category": "Studio Preset",
        "source_label": "HyperFrames 9:16 • What is Redis Vertical Short",
        "youtube_url": "",
        "engine": "hyperframes",
        "voice": "en-US-ChristopherNeural",
        "aspect_ratio": "9:16",
        "dimension": "2D Vertical Stacked",
        "camera_angle": "Center-Lock Portrait Flow",
        "diagrams": "Stacked mobile flow cards, vertical packet connectors, kinetic titles",
        "background": "#07080c Obsidian Portrait Canvas",
        "audio_profile": "en-US-ChristopherNeural • Snappy YouTube Shorts / Reels pace",
        "visual_prompt_style": (
            "Mobile-first 9:16 vertical stacked architecture cards on #07080c obsidian canvas with bold kinetic "
            "headers and smooth top-to-bottom animated data flow."
        ),
        "description": "Purpose-built 1080×1920 vertical template for YouTube Shorts and Instagram Reels with clean portrait-stacked vector diagrams.",
        "demo_url": "/static/templates/vertical_9x16_demo.mp4",
        "source_slug": "what_is_redis",
        "default_topic": "What is Redis",
        "story_mode": "tech",
        "is_builtin": True,
    },
    {
        "id": "blueprint_editorial_cards",
        "name": "System Blueprint Editorial (Clean Multi-Beat 2D)",
        "category": "Studio Preset",
        "source_label": "CraftStudio Blueprint • HyperFrames Unified Engine",
        "youtube_url": "",
        "engine": "hyperframes",
        "voice": "en-US-BrianNeural",
        "aspect_ratio": "16:9",
        "dimension": "2D Architectural Blueprint",
        "camera_angle": "Steady Editorial Framing + Card Reveals",
        "diagrams": "Gateway, async queues, replica failover & multi-node callout cards",
        "background": "#090d16 Deep Blueprint Navy + Cyan / Gold Pills",
        "audio_profile": "en-US-BrianNeural • -26 dB ambient synth pad + UI ticks",
        "visual_prompt_style": (
            "Deep blueprint navy (#090d16) editorial architecture walkthrough with progressive card reveals, "
            "gold/cyan highlight badges, and calm studio narration."
        ),
        "description": "Structured editorial explainer template for deep architectural walkthroughs like gateways, caching layers, and multi-region failover.",
        "demo_url": "/static/templates/blueprint_editorial_demo.mp4",
        "source_slug": "database_security_best_practices",
        "default_topic": "Database Security Best Practices",
        "story_mode": "tech",
        "is_builtin": True,
    },
    {
        "id": "isometric_3d_failover_pro",
        "name": "3D Isometric Mesh & Security Vault (2.5D/3D Studio)",
        "category": "Studio Preset",
        "source_label": "CraftStudio 3D Mesh • Multi-Layout Isometric Engine",
        "youtube_url": "",
        "engine": "inhouse_animated",
        "voice": "en-US-GuyNeural",
        "aspect_ratio": "16:9",
        "dimension": "3D Isometric Perspective",
        "camera_angle": "Dynamic Perspective Grid + Packet Trace",
        "diagrams": "Consistent hash rings, leader election nodes, zero-trust vault meshes",
        "background": "#06080d Perspective 3D Grid + Cyan/Emerald Nodes",
        "audio_profile": "en-US-GuyNeural • Broadcast -15 LUFS crisp studio mix",
        "visual_prompt_style": (
            "3D isometric node meshes over perspective grid showing zero-hop routing, quorum promotion, and "
            "encrypted mutual-TLS channels with animated packet bursts."
        ),
        "description": "High-contrast 3D isometric diagram engine showcasing sharding, quorum failover, and zero-trust security meshes in 1080p/720p.",
        "demo_url": "/static/templates/isometric_mesh_demo.mp4",
        "source_slug": "",
        "default_topic": "Zero-Trust Quorum & Failover",
        "story_mode": "tech",
        "is_builtin": True,
    },
    {
        "id": "paper_drawn_sketch",
        "name": "Whiteboard / Paper-Drawn Ink Sketch Explainer",
        "category": "Studio Preset",
        "source_label": "History, Geography & Concept Breakdown • Warm Parchment Ink Sketch",
        "youtube_url": "",
        "engine": "hyperframes",
        "voice": "en-US-AndrewNeural",
        "aspect_ratio": "16:9",
        "story_mode": "paper_sketch",
        "dimension": "2D Paper-Drawn Ink Sketch",
        "camera_angle": "Overhead Sketchbook Canvas + Smooth Pan & Reveal",
        "diagrams": "Hand-inked parchment cards, timeline markers, split forces, causal flow arrows, clean inked captions",
        "background": "#f7f3e8 Warm Cream Sketch Paper + #1e293b Charcoal Ink & Sepia/Indigo Accents",
        "audio_profile": "en-US-AndrewNeural / Hindi Neural • -24 dB subtle acoustic bed + crisp pen/whoosh cues",
        "visual_prompt_style": (
            "Warm paper-drawn charcoal & fountain-pen ink sketch on textured cream paper (#f7f3e8), "
            "clear historical/conceptual diagrams, concise ink labels, and smooth storybook reveal transitions."
        ),
        "description": (
            "Built for history breakdowns (e.g. Battle of Buxar 1764), biographies, and storytelling explainers "
            "with a clean paper-drawn ink & parchment aesthetic in English or Hindi."
        ),
        "demo_url": "/static/templates/blueprint_editorial_demo.mp4",
        "source_slug": "",
        "default_topic": "Battle of Buxar 1764",
        "blueprint_slides": 6,
        "is_builtin": True,
    },
    {
        "id": "kids_learning_math_abc",
        "name": "Kids Study Studio: Visual Math (1+2=3), ABCD & English",
        "category": "Kids & Learning",
        "source_label": "Kids Learning Preset • Interactive Storybook Vector Diagrams",
        "youtube_url": "",
        "engine": "hyperframes",
        "voice": "en-US-AriaNeural",
        "aspect_ratio": "16:9",
        "dimension": "2D Warm Storybook Vector",
        "camera_angle": "Steady Wide Classroom Board + Bouncy Reveals",
        "diagrams": "Visual Math equations (1+2=3 apples/stars), ABCD phonics cards, 123 counting grids, Listen & Repeat English speaking bubbles",
        "background": "#fffdf7 Warm Storybook Cream + #0284c7 Sky & #16a34a Emerald",
        "audio_profile": "en-US-AriaNeural • Friendly clear pace + -24 dB gentle BGM & bouncy SFX",
        "visual_prompt_style": (
            "Playful Kids Learning Studio: interactive visual math equations (1 + 2 = 3), ABC phonics flashcards, "
            "counting dots, and Listen & Repeat English speaking practice on a warm bright storybook board."
        ),
        "description": (
            "Built for children's study videos: crisp large letters (ABCD), animated addition (1 + 2 = 3 with apples & stars), "
            "1-2-3 counting boards, and English speaking practice dialogues rendered cleanly via HyperFrames."
        ),
        "demo_url": "/static/templates/kids_learning_demo.mp4",
        "source_slug": "how_1_2_adds_to_3_for_kids",
        "default_topic": "How 1 + 2 Adds to 3 for Kids",
        "story_mode": "kids_learning",
        "blueprint_slides": 6,
        "is_builtin": True,
    },
    {
        "id": "animated_character_reel",
        "name": "Animated Character Reel (2D / 3D Story via fal.ai)",
        "category": "Animated Reels",
        "source_label": "Non-Tech Character Storytelling • fal.ai Cloud I2V",
        "youtube_url": "",
        "engine": "fal_ai",
        "voice": "en-US-AriaNeural",
        "aspect_ratio": "9:16",
        "story_mode": "animated_reel",
        "dimension": "3D Pixar / 2D Cartoon Character Motion",
        "camera_angle": "Dynamic Follow Cam + Tracking Close-Ups",
        "diagrams": "Locked Character & Art-Style Bible + 5s shot-by-shot motion prompts + I2V consistency",
        "background": "Cinematic Storybook / 3D Fantasy Lighting",
        "audio_profile": "Music-Only BGM or Native Clip Audio (no forced tech TTS)",
        "visual_prompt_style": (
            "Warm 3D Pixar-style / storybook 2D animated character reel with locked character appearance, "
            "expressive facial animation, smooth camera tracking, and 5-second motion beats."
        ),
        "description": (
            "Built for casual animated 9:16 Reels, kids stories, and character shorts — locks a Character & Art-Style Bible, "
            "renders 5s motion shots via fal.ai (Veo 3 / Kling / Hailuo), and mixes music-only audio."
        ),
        "demo_url": "/static/templates/vertical_9x16_demo.mp4",
        "source_slug": "a_tiny_baby_riding_a_brown_pony_across_a_sunny_meadow_3d_pixar_animated_reel",
        "default_topic": "A tiny baby riding a brown pony across a sunny meadow (3D Pixar animated reel)",
        "audio_mode": "music_only",
        "blueprint_slides": 5,
        "is_builtin": True,
    },
    {
        "id": "ai_multi_character_drama",
        "name": "AI Multi-Character Dialogue & Action Drama (fal.ai)",
        "category": "Animated Reels",
        "source_label": "Human Dialogue, Crowd & Physical Action • fal.ai Character Bible",
        "youtube_url": "",
        "engine": "fal_ai",
        "voice": "en-US-GuyNeural",
        "aspect_ratio": "16:9",
        "story_mode": "animated_reel",
        "audio_mode": "native_audio",
        "dimension": "Cinematic Multi-Character AI Video",
        "camera_angle": "Over-the-Shoulder Dialogue + Handheld Action Pan",
        "diagrams": "Locked multi-character cast sheet + beat-by-beat facial expressions, gestures & action choreography",
        "background": "Warm Dramatic Interior / Street Dusk Contrast",
        "audio_profile": "Dialogue + Dramatic Foley SFX + Tension Bed (-16 LUFS)",
        "visual_prompt_style": (
            "Consistent multi-character 16:9 cinematic drama scenes with over-the-shoulder speaker framing, "
            "expressive emotions, physical blocking, and 5-second motion beats."
        ),
        "description": (
            "Use this whenever characters talk, argue, debate politics, or fight physically. Locks consistent character "
            "appearances across every 5s shot instead of falling back to dry text slides."
        ),
        "demo_url": "/static/templates/vertical_9x16_demo.mp4",
        "default_topic": "Three friends debating local politics in a heated street-side standoff",
        "blueprint_slides": 6,
        "is_builtin": True,
    },
    {
        "id": "fal_cinematic_action_story",
        "name": "fal.ai Cloud Cinema: Veo 3 / Kling Action Storytelling",
        "category": "Animated Reels",
        "source_label": "Cloud Pro Video • High-Realism Human Motion & Crowds",
        "youtube_url": "",
        "engine": "fal_ai",
        "voice": "en-US-ChristopherNeural",
        "aspect_ratio": "16:9",
        "story_mode": "animated_reel",
        "audio_mode": "native_audio",
        "dimension": "Photorealistic / Stylized 3D Cinema",
        "camera_angle": "Dynamic Tracking Dolly + Close-Up Reactions",
        "diagrams": "Cloud keyframe storyboard -> Veo 3 / Kling v2 physics, punches, crowds & facial acting",
        "background": "Shallow Depth-of-Field Cinema Lighting",
        "audio_profile": "Native Veo/Kling Audio + Character Dialogue Mix (-14 LUFS)",
        "visual_prompt_style": (
            "High-realism Veo 3 / Kling v2 action cinema prompts with multi-person choreography, dramatic tension, "
            "and smooth camera tracking."
        ),
        "description": (
            "Cloud-rendered character drama & fast physical action powered by fal.ai (Google Veo 3 / Kling v2 / Hailuo) "
            "with native ambient audio and multi-person realism."
        ),
        "demo_url": "/static/templates/vertical_9x16_demo.mp4",
        "default_topic": "Crowded town hall political clash turning into a dramatic confrontation",
        "blueprint_slides": 6,
        "is_builtin": True,
    },
    {
        "id": "explainroo_paper_math",
        "name": "Explainroo Paper Sketch: Visual Math & Story Cards",
        "category": "Kids & Learning",
        "source_label": "Explainroo (Rough.js) • Warm Cream Paper + MathJax",
        "youtube_url": "",
        "engine": "explainroo",
        "theme": "paper",
        "voice": "af_heart",
        "aspect_ratio": "16:9",
        "story_mode": "kids_learning",
        "audio_mode": "narration",
        "dimension": "2D Hand-Drawn Sketch on Paper",
        "camera_angle": "Overhead Sketchbook Canvas + Progressive Draw-In",
        "diagrams": "Rough.js sketchy arrows, counting apples/blocks, MathJax equations & word-synced strokes",
        "background": "#FDF6EC Warm Notebook Paper + Ink Blue & Coral Accents",
        "audio_profile": "Kokoro 82M Friendly Voice + Soft Xylophone BGM (-16 LUFS)",
        "visual_prompt_style": (
            "Warm paper-texture Rough.js whiteboard sketch with friendly large handwritten headings, counting props, "
            "and step-by-step equation reveal."
        ),
        "description": (
            "Fast $0 Explainroo hand-drawn paper sketchbook style — pairs Rough.js wobbly diagrams with crisp MathJax "
            "equations and offline Kokoro voice sync."
        ),
        "demo_url": "/static/templates/kids_learning_demo.mp4",
        "default_topic": "How 1 + 2 = 3 Visual Addition on Paper",
        "blueprint_slides": 5,
        "is_builtin": True,
    },
    {
        "id": "explainroo_blueprint_flow",
        "name": "Explainroo Blueprint Grid: Fast 60s Tech Sketch",
        "category": "Instant Video",
        "source_label": "Explainroo (Rough.js + Blueprint) • 1,854 Tech Icons",
        "youtube_url": "",
        "engine": "explainroo",
        "theme": "blueprint",
        "voice": "am_michael",
        "aspect_ratio": "16:9",
        "story_mode": "tech",
        "audio_mode": "narration",
        "dimension": "2D Technical Sketch Blueprint",
        "camera_angle": "Static Wide Stage + Word-Synced Strokes",
        "diagrams": "Hand-drawn Rough.js server boxes, Lucide/SimpleIcons nodes & animated arrows",
        "background": "#0A192F Engineering Blueprint Grid + Electric Cyan Ink",
        "audio_profile": "Kokoro 82M Narration + Word-Level Whisper Alignment (-15 LUFS)",
        "visual_prompt_style": (
            "Engineering blueprint canvas with Rough.js sketchy rectangles, glowing cyan connector lines, and crisp labels."
        ),
        "description": (
            "Zero-cost 60s instant technical video rendered via Explainroo on an engineering blueprint grid with bilingual "
            "English & Hindi support."
        ),
        "demo_url": "/static/templates/blueprint_editorial_demo.mp4",
        "default_topic": "How Load Balancers Route Millions of Requests in 60s",
        "blueprint_slides": 6,
        "is_builtin": True,
    },
    {
        "id": "explainroo_chalkboard_lecture",
        "name": "Explainroo Chalkboard Classroom: Science & Equations",
        "category": "Instant Video",
        "source_label": "Explainroo (Chalk Theme) • Dark Slate + Pastel Chalk",
        "youtube_url": "",
        "engine": "explainroo",
        "theme": "chalk",
        "voice": "bf_emma",
        "aspect_ratio": "16:9",
        "story_mode": "tech",
        "audio_mode": "narration",
        "dimension": "2D Pastel Chalkboard Sketch",
        "camera_angle": "Static Classroom Board + Step Reveal",
        "diagrams": "Hand-drawn chalk sketches, annotated arrows, MathJax physics formulas & highlight circles",
        "background": "#12211A Classroom Slate Chalkboard + Pastel Yellow / Mint Chalk",
        "audio_profile": "Kokoro Classroom Voice + Subtle Room Ambience (-16 LUFS)",
        "visual_prompt_style": (
            "Dark slate classroom chalkboard with pastel yellow and mint hand-drawn chalk diagrams and crisp formulas."
        ),
        "description": (
            "Classic Khan-style digital chalkboard explainer powered by Explainroo + MathJax + Kokoro voices at $0 cost."
        ),
        "demo_url": "/static/templates/obsidian_glass_blueprint_demo.mp4",
        "default_topic": "Why Gravity Curves Spacetime in 60 Seconds",
        "blueprint_slides": 6,
        "is_builtin": True,
    },
    {
        "id": "revideo_motion_cards",
        "name": "Revideo Motion Cards: Kinetic SaaS & Data Slides",
        "category": "Studio Preset",
        "source_label": "Revideo TS (Scene2D) • Crisp Springs & Data Bars",
        "youtube_url": "",
        "engine": "revideo",
        "voice": "en-US-AndrewNeural",
        "aspect_ratio": "16:9",
        "story_mode": "tech",
        "audio_mode": "narration",
        "dimension": "2D Programmatic Spring Motion (TS)",
        "camera_angle": "Smooth Scene2D Camera Pan & Spring Zoom",
        "diagrams": "Spring-animated KPI metric cards, sleek glass badges & choreographed transitions",
        "background": "#0B1020 Deep Indigo Glass + Electric Blue & Violet Accents",
        "audio_profile": "en-US-AndrewNeural + Crisp UI Pop SFX (-14 LUFS)",
        "visual_prompt_style": (
            "Programmatic Revideo TypeScript Scene2D cards with bouncy spring physics, metric counters, and kinetic headlines."
        ),
        "description": (
            "Built with Revideo's TypeScript Scene2D canvas for ultra-clean SaaS explainers, metric stories, and kinetic typography."
        ),
        "demo_url": "/static/templates/analyzer_redis_100s_demo.mp4",
        "default_topic": "How Vector Databases Search 100M Embeddings in Milliseconds",
        "blueprint_slides": 7,
        "is_builtin": True,
    },
    {
        "id": "revideo_split_showdown",
        "name": "Revideo Split VS Showdown: Tool vs Tool Benchmarks",
        "category": "Studio Preset",
        "source_label": "Revideo TS (Scene2D) • Left-vs-Right Benchmark Stage",
        "youtube_url": "",
        "engine": "revideo",
        "voice": "en-US-ChristopherNeural",
        "aspect_ratio": "16:9",
        "story_mode": "tech",
        "audio_mode": "narration",
        "dimension": "2D Programmatic Split Canvas (TS)",
        "camera_angle": "Split-Screen Dual Focus + Animated Winner Badge",
        "diagrams": "Side-by-side feature matrix, animated bar race & latency comparison callouts",
        "background": "#080C14 Charcoal Studio Split + Emerald vs Amber Accents",
        "audio_profile": "en-US-ChristopherNeural + Subtle Whoosh Transitions (-15 LUFS)",
        "visual_prompt_style": (
            "Split-screen comparison cards rendered in Revideo TS showing clear side-by-side winners, benchmarks, and checkmarks."
        ),
        "description": (
            "Purpose-built Revideo split-screen template for A-vs-B tech showdowns (Postgres vs MongoDB, REST vs gRPC, Kafka vs RabbitMQ)."
        ),
        "demo_url": "/static/templates/blueprint_editorial_demo.mp4",
        "default_topic": "Kafka vs RabbitMQ: Architecture & Throughput Breakdown",
        "blueprint_slides": 7,
        "is_builtin": True,
    },
    {
        "id": "remotion_data_story_studio",
        "name": "Distributed Craft: Remotion Data & Chart Studio ($0)",
        "category": "Studio Preset",
        "source_label": "Remotion React/TS • Animated Bar Charts, Donut Grids & Percentile Range Bars",
        "youtube_url": "",
        "engine": "remotion",
        "voice": "en-US-AndrewNeural",
        "aspect_ratio": "16:9",
        "story_mode": "tech",
        "audio_mode": "narration",
        "dimension": "2D Data Charts & React Motion Graphics (TS)",
        "camera_angle": "Frame-Synced React Sub-Beats + Spring Transitions",
        "diagrams": "Animated counters, vertical bar charts, donut survey grids, shared-axis horizontal percentile range bars, side-by-side comparison tables & decision filters",
        "background": "#0B0F19 Obsidian Dev Grid + #38BDF8 Cyan & #34D399 Emerald",
        "audio_profile": "en-US-AndrewNeural • Frame-synced data reveals (-16 LUFS) + bottom-right Distributed Craft logo",
        "visual_prompt_style": (
            "Data-driven Remotion React/TypeScript explainer (#0B0F19) featuring vertical bar charts, "
            "animated SVG donut progress rings, shared-axis horizontal salary/metric range bars, interactive workflow bridges, and exact source citations."
        ),
        "description": (
            "Built for salary breakdowns, market surge explainers, benchmarks, surveys, and data journalism — renders interactive bar charts, donut grids, horizontal percentile range bars, and decision matrices via Remotion."
        ),
        "demo_url": "/static/templates/remotion_data_charts_demo.mp4",
        "default_topic": "Why FDE Jobs Exploded 1,807% in India (And What They Actually Pay)",
        "blueprint_slides": 8,
        "is_builtin": True,
    },
    {
        "id": "revideo_code_timeline",
        "name": "Revideo Code & Request Timeline: Developer Walkthrough",
        "category": "Studio Preset",
        "source_label": "Revideo TS (Scene2D) • Syntax Highlights & Sequence Track",
        "youtube_url": "",
        "engine": "revideo",
        "voice": "en-US-AndrewNeural",
        "aspect_ratio": "16:9",
        "story_mode": "tech",
        "audio_mode": "narration",
        "dimension": "2D Code & Sequence Timeline (TS)",
        "camera_angle": "Smooth Horizontal Timeline Glide + Line Spotlight",
        "diagrams": "Animated code token spotlights, request sequence tracks & callout bubbles",
        "background": "#0D1117 GitHub Dark Editor + Cyan / Purple Tokens",
        "audio_profile": "en-US-AndrewNeural + Subtle Keystroke / UI SFX (-15 LUFS)",
        "visual_prompt_style": (
            "Clean code-editor panels paired with animated sequence timelines rendered frame-accurately in Revideo TypeScript."
        ),
        "description": (
            "Developer-focused Revideo template ideal for algorithm walkthroughs, OAuth flows, and API sequence tutorials."
        ),
        "demo_url": "/static/templates/yt_isometric_25d_demo.mp4",
        "default_topic": "OAuth 2.0 & JWT Refresh Flow Step-by-Step",
        "blueprint_slides": 7,
        "is_builtin": True,
    },
]


def _load_custom_templates() -> list[dict]:
    if not os.path.exists(TEMPLATES_FILE):
        return []
    try:
        with open(TEMPLATES_FILE) as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_custom_templates(items: list[dict]) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(TEMPLATES_FILE, "w") as f:
        json.dump(items, f, indent=2)


def get_default_template_id() -> str:
    if os.path.exists(DEFAULT_TEMPLATE_FILE):
        try:
            with open(DEFAULT_TEMPLATE_FILE) as f:
                tid = str(json.load(f).get("default_template_id") or "").strip()
            if tid:
                return tid
        except Exception:
            pass
    return DEFAULT_GO_TO_TEMPLATE_ID


def set_default_template_id(tid: str) -> str:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(DEFAULT_TEMPLATE_FILE, "w") as f:
        json.dump({"default_template_id": tid}, f, indent=2)
    return tid


def get_template_by_id(tid: str) -> Optional[dict]:
    for tpl in list(BUILTIN_TEMPLATES) + _load_custom_templates():
        if tpl.get("id") == tid:
            return dict(tpl)
    return None


def _find_project_demo_source(slug: str) -> Optional[str]:
    pdir = os.path.join(PROJECTS_DIR, slug)
    for cand in (
        f"{slug}_fixed.mp4",
        f"{slug}_youtube_16x9.mp4",
        f"{slug}_reels_9x16.mp4",
        "source.mp4",
        "uploaded.mp4",
    ):
        fp = os.path.join(pdir, cand)
        if os.path.exists(fp):
            return fp
    if os.path.isdir(pdir):
        for fn in sorted(os.listdir(pdir)):
            if fn.endswith(".mp4") and not fn.startswith("_"):
                return os.path.join(pdir, fn)
    return None


class SaveTemplateReq(BaseModel):
    name: str
    slug: str = ""
    default_topic: str = ""
    engine: str = "hyperframes"
    voice: str = "en-US-AndrewNeural"
    aspect_ratio: str = "16:9"
    story_mode: str = ""
    audio_mode: str = ""
    dimension: str = "2D Flat Vector"
    camera_angle: str = "Static Wide Stage"
    diagrams: str = "Structured flow diagrams & callout cards"
    background: str = "#07080c Obsidian Grid"
    audio_profile: str = "-15 LUFS Voiceover + Ambient BGM"
    visual_prompt_style: str = ""
    description: str = ""
    youtube_url: str = ""


_TECH_LABELS = {
    "hyperframes": "HyperFrames 2D",
    "remotion": "Remotion Data Studio",
    "explainroo": "Instant Video",
    "inhouse_animated": "2.5D Isometric",
    "revideo": "Revideo TS",
    "fal_ai": "fal.ai AI",
    "gemini_veo": "Gemini Veo",
    "pixabay": "Pixabay Stock",
    "stock_bay": "Stock Bay",
}


def detect_template_tech(tpl: dict) -> dict:
    """Detect engine/technology, story_mode, audio_mode & topic from template metadata and source plan.json."""
    item = dict(tpl)
    src_slug = str(item.get("source_slug") or item.get("slug") or "").strip()
    plan_data = {}
    if src_slug:
        plan_path = os.path.join(PROJECTS_DIR, src_slug, "plan.json")
        if os.path.exists(plan_path):
            try:
                with open(plan_path) as f:
                    plan_data = json.load(f) or {}
            except Exception:
                plan_data = {}
        elif not os.path.isdir(os.path.join(PROJECTS_DIR, src_slug)):
            src_slug = ""

    raw_eng = str(item.get("engine") or plan_data.get("renderEngine") or "").strip().lower()
    blob = " ".join(
        str(x or "")
        for x in (
            raw_eng,
            item.get("name"),
            item.get("category"),
            item.get("source_label"),
            item.get("dimension"),
            item.get("diagrams"),
            item.get("visual_prompt_style"),
            item.get("description"),
        )
    ).lower()

    if raw_eng in ("remotion", "remotion_ts", "remotion_2d", "remotion_data") or "remotion" in blob or "donut grid" in blob or "range bar" in blob:
        detected_eng = "remotion"
    elif raw_eng in ("explainroo", "instant_video") or any(k in blob for k in ("explainroo", "instant video", "rough.js", "kokoro 82m", "hand-drawn", "chalkboard")):
        detected_eng = "explainroo"
    elif raw_eng in ("fal_ai", "fal") or any(k in blob for k in ("fal.ai", "fal_ai", "veo3", "kling", "hailuo")):
        detected_eng = "fal_ai"
    elif raw_eng == "revideo" or "revideo" in blob:
        detected_eng = "revideo"
    elif raw_eng in ("inhouse_animated", "2.5d", "isometric") or any(k in blob for k in ("inhouse_animated", "2.5d", "isometric", "3d mesh")):
        detected_eng = "inhouse_animated"
    elif raw_eng in ("hyperframes", "hyperframe") or any(k in blob for k in ("hyperframe", "obsidian", "8-slide", "2d vector", "2d flat", "blueprint")):
        detected_eng = "hyperframes"
    elif raw_eng in _TECH_LABELS:
        detected_eng = raw_eng
    else:
        detected_eng = "hyperframes"

    story_mode = str(item.get("story_mode") or plan_data.get("story_mode") or "").strip().lower()
    if not story_mode:
        if any(k in blob for k in ("kids", "1+2=3", "abcd", "storybook")):
            story_mode = "kids_learning"
        elif detected_eng in ("fal_ai",) or "animated_reel" in blob or "animated reel" in blob:
            story_mode = "animated_reel"
        else:
            story_mode = "tech"

    audio_mode = str(item.get("audio_mode") or plan_data.get("audio_mode") or "").strip().lower()
    if not audio_mode:
        audio_mode = "music_only" if story_mode == "animated_reel" else "narration"

    default_topic = str(item.get("default_topic") or plan_data.get("topic") or "").strip()
    if not default_topic:
        src_lbl = str(item.get("source_label") or "")
        if "•" in src_lbl:
            default_topic = src_lbl.split("•", 1)[1].strip()
        else:
            default_topic = str(item.get("name") or "").replace("Distributed Craft:", "").strip()

    tech_label = _TECH_LABELS.get(detected_eng, detected_eng)
    aspect_ratio = str(item.get("aspect_ratio") or plan_data.get("aspectRatio") or "16:9").strip() or "16:9"
    resolution = "1080x1920" if aspect_ratio == "9:16" else "1920x1080"
    voice_val = str(item.get("voice") or plan_data.get("voice") or "en-US-AndrewNeural").strip()
    dim_val = str(item.get("dimension") or "2D Frosted Obsidian Glass").strip()
    cam_val = str(item.get("camera_angle") or "Static Wide Stage").strip()
    bg_val = str(item.get("background") or "#07080c Obsidian Grid").strip()
    diag_val = str(item.get("diagrams") or "Structured vector diagrams").strip()
    audio_prof = str(item.get("audio_profile") or f"{voice_val} • -15 LUFS").strip()

    item["engine"] = detected_eng
    item["detected_engine"] = detected_eng
    item["technology_label"] = tech_label
    item["created_by_label"] = f"Created by {tech_label}"
    item["story_mode"] = story_mode
    item["audio_mode"] = audio_mode
    item["source_slug"] = src_slug
    item["default_topic"] = default_topic

    if not item.get("thumbnail_url"):
        d_url = str(item.get("demo_url") or "")
        if d_url.startswith("/static/templates/") and d_url.endswith(".mp4"):
            stem = os.path.splitext(os.path.basename(d_url))[0]
            poster_path = os.path.join(TEMPLATE_DEMOS_DIR, "posters", f"{stem}.jpg")
            if os.path.isfile(poster_path):
                item["thumbnail_url"] = f"/static/templates/posters/{stem}.jpg"
    item["technical_attributes"] = {
        "engine": detected_eng,
        "engine_label": tech_label,
        "created_by_label": item["created_by_label"],
        "aspect_ratio": aspect_ratio,
        "fps": 30,
        "resolution": resolution,
        "voice": voice_val,
        "dimension": dim_val,
        "camera_angle": cam_val,
        "background": bg_val,
        "diagrams": diag_val,
        "audio_profile": audio_prof,
        "story_mode": story_mode,
        "audio_mode": audio_mode,
        "theme": str(item.get("theme") or plan_data.get("explainroo_look") or ""),
        "bgm_db": -24 if story_mode == "tech" else -16,
        "sfx_enabled": True,
        "outro_cta": "Subscribe to Distributed Craft for more deep dives",
        "blueprint_slides": item.get("blueprint_slides"),
    }
    return item


def _load_discarded_map() -> dict[str, list[str]]:
    if not os.path.exists(DISCARDED_SLUGS_FILE):
        return {}
    try:
        with open(DISCARDED_SLUGS_FILE) as f:
            data = json.load(f)
        if isinstance(data, list):
            return {"default": [str(s).strip() for s in data if str(s).strip()]}
        if isinstance(data, dict):
            return {
                str(k): [str(s).strip() for s in (v or []) if str(s).strip()]
                for k, v in data.items()
            }
        return {}
    except Exception:
        return {}


def _load_discarded_slugs(token: Optional[str] = None) -> set[str]:
    tok = (token or "default").strip() or "default"
    return set(_load_discarded_map().get(tok, []))


def mark_slug_discarded(slug: str, token: Optional[str] = None) -> None:
    clean = (slug or "").strip()
    if not clean:
        return
    tok = (token or "default").strip() or "default"
    dmap = _load_discarded_map()
    cur = set(dmap.get(tok, []))
    cur.add(clean)
    dmap[tok] = sorted(cur)
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(DISCARDED_SLUGS_FILE, "w") as f:
        json.dump(dmap, f, indent=2)


def _match_youtube_video_specs(v: dict) -> dict:
    vid = str(v.get("id") or "").strip()
    title = str(v.get("title") or "").strip()
    low = title.lower()
    src_slug = ""
    tpl_id = f"yt_live_{vid}"
    eng = "hyperframes"
    voice = "en-US-AndrewNeural"
    demo_url = "/static/templates/obsidian_glass_blueprint_demo.mp4"
    dim = "2D Frosted Obsidian Glass"
    cam = "Static Wide Stage + Synchronized Card Reveals"
    bg = "#07080c Obsidian Grid + #66fcf1 Cyan & #10b981 Emerald"
    diagrams = "Vector flow diagrams, state lanes & clean callouts"

    if vid == "y9FUBooIUPM" or "kafka" in low:
        tpl_id = "yt_latest_kafka_masterclass"
        src_slug = "kafka_101_full"
        demo_url = "/static/templates/yt_latest_kafka_demo.mp4"
        dim = "2D Flat Vector"
        cam = "Static Wide Stage + Smooth Crossfades"
        diagrams = "Rounded cluster/broker boxes, dashed packet pulses, state & retention lanes"
    elif vid == "ckaIw0NRGcQ" or "redis cluster" in low:
        tpl_id = "yt_redis_cluster_isometric_25d"
        eng = "inhouse_animated"
        voice = "en-US-ChristopherNeural"
        demo_url = "/static/templates/yt_isometric_25d_demo.mp4"
        dim = "2.5D / 3D Isometric"
        cam = "Elevated Isometric Orbit Perspective"
        bg = "#06080d Deep Space Isometric Grid + Cyan Glow"
        diagrams = "3D isometric server cubes, sharding rings, quorum & failover links"
    elif vid == "v1WJfkIDV_o" or "database security" in low:
        src_slug = "database_security_best_practices"
        voice = "en-US-ChristopherNeural"
        demo_url = "/static/templates/blueprint_editorial_demo.mp4"
        dim = "2D Architectural Blueprint"
        cam = "Steady Editorial Framing + Card Reveals"
        bg = "#090d16 Deep Blueprint Navy + Cyan / Gold Pills"
    elif vid == "n9E7YMHhWSU" or "redis in 90" in low or "what is redis" in low:
        src_slug = "what_is_redis"
        demo_url = "/static/templates/obsidian_glass_blueprint_demo.mp4"
    elif vid == "v-VFfAYTZxc" or "type a url" in low or "dns" in low:
        src_slug = "how_dns_finds_a_website"
        demo_url = "/static/templates/obsidian_glass_blueprint_demo.mp4"
        dim = "2D Request Flow"
    elif vid == "-lZkefQ0oaM" or "chokes at scale" in low or "1 server" in low:
        eng = "inhouse_animated"
        demo_url = "/static/templates/isometric_mesh_demo.mp4"
        dim = "2.5D Isometric Perspective"
        cam = "Dynamic Perspective Grid + Packet Trace"
    elif vid == "KVOhC9KbOFg" or "clustered" in low or "non-clustered" in low:
        eng = "hyperframes"
        voice = "en-US-AndrewNeural"
        demo_url = "/static/templates/obsidian_glass_blueprint_demo.mp4"
        dim = "2D Frosted Obsidian Glass"
        cam = "Static Wide Stage + Synchronized Card Reveals"
        diagrams = "B+Tree leaf pages vs heap lookup pointers, clustered key order & disk I/O comparison"

    if src_slug and os.path.exists(os.path.join(PROJECTS_DIR, src_slug, "plan.json")):
        try:
            with open(os.path.join(PROJECTS_DIR, src_slug, "plan.json")) as f:
                pl = json.load(f) or {}
            voice = pl.get("voice") or voice
            eng = pl.get("renderEngine") or eng
        except Exception:
            pass

    aspect = str(v.get("aspect_ratio") or "16:9").strip() or "16:9"
    if aspect not in ("16:9", "9:16", "1:1"):
        aspect = "16:9"
    if aspect == "9:16" and demo_url == "/static/templates/obsidian_glass_blueprint_demo.mp4":
        demo_url = "/static/templates/vertical_9x16_demo.mp4"

    pub_date = str(v.get("published_at") or "").strip()
    views = v.get("views")
    meta_parts = ["Live on YouTube"]
    if pub_date:
        meta_parts.append(pub_date)
    if views is not None:
        meta_parts.append(f"{views} views")

    return {
        "id": tpl_id,
        "name": title,
        "category": "Published YouTube",
        "is_youtube_live": True,
        "source_label": " • ".join(meta_parts),
        "youtube_url": v.get("url") or (f"https://www.youtube.com/watch?v={vid}" if vid else ""),
        "thumbnail_url": v.get("thumbnail") or "",
        "published_at": pub_date,
        "views": views,
        "duration_seconds": v.get("duration_seconds"),
        "engine": eng,
        "voice": voice,
        "aspect_ratio": aspect,
        "dimension": dim,
        "camera_angle": cam,
        "diagrams": diagrams,
        "background": bg,
        "audio_profile": f"{voice} • -15 LUFS Voiceover + Ambient BGM",
        "visual_prompt_style": (
            f"Published YouTube video style from '{title}': dark obsidian (#07080c) canvas, "
            f"{dim}, {diagrams}, {voice} voiceover."
        ),
        "description": f"Live video published on your YouTube channel ({pub_date or 'Recent'}). Select to load its voiceover, engine, and visual style.",
        "demo_url": demo_url,
        "source_slug": src_slug,
        "default_topic": title,
        "story_mode": "tech",
        "is_builtin": True,
    }


def _get_live_youtube_templates(token: Optional[str], discarded: set[str]) -> list[dict]:
    try:
        from packaging_and_publish.social_oauth import get_formatted_social_status

        st = get_formatted_social_status(token or "default")
        yt = st.get("youtube") or {}
        if not yt.get("connected"):
            return []
        recent = yt.get("recent_videos") or []
        out = []
        for v in recent[:25]:
            item = _match_youtube_video_specs(v)
            if item["id"] in discarded or (item.get("source_slug") and item["source_slug"] in discarded):
                continue
            out.append(item)
        return out
    except Exception:
        return []


def _is_template_discarded(raw_tpl: dict, discarded: set[str]) -> bool:
    tid = str(raw_tpl.get("id") or "").strip()
    slug = str(raw_tpl.get("source_slug") or raw_tpl.get("slug") or "").strip()
    if tid and tid in discarded:
        return True
    if slug and slug in discarded:
        return True
    return False


@router.get("/api/templates")
def list_templates(x_user_token: Optional[str] = Header(default="default")):
    """List connected YouTube Live templates, curated presets, and custom templates (excluding discarded items)."""
    default_id = get_default_template_id()
    discarded = _load_discarded_slugs(x_user_token)
    yt_live = _get_live_youtube_templates(x_user_token, discarded)
    has_live_yt = len(yt_live) > 0
    out = []

    for tpl in yt_live:
        item = detect_template_tech(tpl)
        item["demo_duration"] = _demo_duration(item.get("demo_url", ""))
        item["is_default"] = item.get("id") == default_id
        out.append(item)

    for tpl in BUILTIN_TEMPLATES:
        if _is_template_discarded(tpl, discarded):
            continue
        if has_live_yt and tpl.get("category") == "Published YouTube":
            continue
        item = detect_template_tech(tpl)
        item["demo_duration"] = _demo_duration(item.get("demo_url", ""))
        item["is_default"] = item.get("id") == default_id
        out.append(item)

    custom = _load_custom_templates()
    kept_custom = 0
    for tpl in custom:
        if _is_template_discarded(tpl, discarded):
            continue
        raw_src = str(tpl.get("source_slug") or tpl.get("slug") or "").strip()
        if raw_src and not os.path.isdir(os.path.join(PROJECTS_DIR, raw_src)):
            continue
        item = detect_template_tech(tpl)
        item["is_builtin"] = False
        item["demo_duration"] = _demo_duration(item.get("demo_url", ""))
        item["is_default"] = item.get("id") == default_id
        out.append(item)
        kept_custom += 1

    return {
        "templates": out,
        "default_template_id": default_id,
        "builtin_count": len(BUILTIN_TEMPLATES),
        "youtube_live_count": len(yt_live),
        "custom_count": kept_custom,
    }


@router.post("/api/templates/set-default/{template_id}")
def api_set_default_template(template_id: str, x_user_token: Optional[str] = Header(default="default")):
    """Set the chosen template as the go-to main default for new video generations."""
    tpl = get_template_by_id(template_id)
    if not tpl:
        raise HTTPException(404, f"Template '{template_id}' not found.")
    saved = set_default_template_id(template_id)
    log_activity(x_user_token, "module_templates", "set_default_template", topic_or_context=tpl.get("name", saved), slug=saved, payload=tpl)
    return {"ok": True, "default_template_id": saved, "template": tpl}


@router.post("/api/templates/save")
def save_custom_template(req: SaveTemplateReq, x_user_token: Optional[str] = Header(default="default")):
    """Save a project or Video Analyzer style as a reusable template with a 25s demo MP4 clip."""
    name = (req.name or "").strip()
    if not name:
        raise HTTPException(400, "Template name is required")
    tid = f"custom_{slugify(name)}_{datetime.now().strftime('%H%M%S')}"
    demo_url = "/static/templates/yt_latest_kafka_demo.mp4"

    if req.slug:
        src = _find_project_demo_source(req.slug)
        if src and os.path.exists(src):
            out_demo = os.path.join(TEMPLATE_DEMOS_DIR, f"{tid}_demo.mp4")
            try:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-ss", "0", "-t", "24.0", "-i", src,
                        "-c:v", "libx264", "-crf", "21", "-preset", "fast",
                        "-c:a", "aac", "-b:a", "128k", out_demo,
                    ],
                    check=True, capture_output=True, timeout=60,
                )
                demo_url = f"/static/templates/{tid}_demo.mp4"
            except Exception:
                pass

    entry = detect_template_tech({
        "id": tid,
        "name": name,
        "category": "Studio Preset",
        "source_label": f"Saved from {req.slug}" if req.slug else "Custom Studio Preset",
        "source_slug": req.slug or "",
        "default_topic": req.default_topic or "",
        "youtube_url": req.youtube_url or "",
        "engine": req.engine or "hyperframes",
        "voice": req.voice or "en-US-AndrewNeural",
        "aspect_ratio": req.aspect_ratio or "16:9",
        "story_mode": req.story_mode or "",
        "audio_mode": req.audio_mode or "",
        "dimension": req.dimension or "2D Flat Vector",
        "camera_angle": req.camera_angle or "Static Wide Stage",
        "diagrams": req.diagrams or "Structured flow diagrams",
        "background": req.background or "#07080c Obsidian Grid",
        "audio_profile": req.audio_profile or f"{req.voice} • -15 LUFS",
        "visual_prompt_style": req.visual_prompt_style or f"{req.dimension} diagrams on {req.background} ({req.camera_angle})",
        "description": req.description or f"Saved reusable template ({req.engine}, {req.aspect_ratio}).",
        "demo_url": demo_url,
        "is_builtin": False,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    })
    custom = _load_custom_templates()
    custom.insert(0, entry)
    _save_custom_templates(custom)
    log_activity(x_user_token, "module_templates", "save_template", topic_or_context=name, slug=req.slug or tid, payload=entry)
    entry["demo_duration"] = _demo_duration(demo_url)
    return {"ok": True, "template": entry}


@router.delete("/api/templates/{template_id}")
def delete_custom_template(template_id: str, x_user_token: Optional[str] = Header(default="default")):
    """Delete a custom saved template OR discard a built-in / YouTube template from the workspace list."""
    clean_id = (template_id or "").strip()
    custom = _load_custom_templates()
    remaining = [t for t in custom if t.get("id") != clean_id]
    removed_custom = len(remaining) < len(custom)
    if removed_custom:
        for t in custom:
            if t.get("id") == clean_id:
                d_url = str(t.get("demo_url") or "")
                if d_url.startswith("/static/templates/"):
                    fp = os.path.join(TEMPLATE_DEMOS_DIR, os.path.basename(d_url))
                    if os.path.isfile(fp) and os.path.basename(fp).startswith(clean_id):
                        try:
                            os.remove(fp)
                        except OSError:
                            pass
        _save_custom_templates(remaining)
    else:
        live_ids = {t["id"] for t in _get_live_youtube_templates(x_user_token, set())}
        builtin_match = get_template_by_id(clean_id)
        if not builtin_match and clean_id not in live_ids:
            raise HTTPException(404, f"Template '{clean_id}' not found.")
        mark_slug_discarded(clean_id, token=x_user_token)

    if get_default_template_id() == clean_id:
        set_default_template_id(DEFAULT_GO_TO_TEMPLATE_ID)
    return {"ok": True, "deleted": clean_id}


def delete_templates_for_slug(slug: str) -> list[str]:
    """Remove any custom saved templates (and their demo MP4 files) linked to a discarded project slug."""
    clean = (slug or "").strip()
    if not clean:
        return []
    custom = _load_custom_templates()
    kept: list[dict] = []
    removed_ids: list[str] = []
    for tpl in custom:
        src_slug = str(tpl.get("source_slug") or tpl.get("slug") or "").strip()
        demo_url = str(tpl.get("demo_url") or "")
        src_lbl = str(tpl.get("source_label") or "")
        matches = (
            src_slug == clean
            or f"/{clean}/" in demo_url
            or src_lbl.endswith(f"Saved from {clean}")
        )
        if matches:
            tid = str(tpl.get("id") or "")
            if tid:
                removed_ids.append(tid)
            if demo_url.startswith("/static/templates/"):
                fpath = os.path.join(TEMPLATE_DEMOS_DIR, os.path.basename(demo_url))
                if os.path.isfile(fpath) and tid and os.path.basename(fpath).startswith(tid):
                    try:
                        os.remove(fpath)
                    except OSError:
                        pass
        else:
            kept.append(tpl)
    if removed_ids:
        _save_custom_templates(kept)
        if get_default_template_id() in removed_ids:
            set_default_template_id(DEFAULT_GO_TO_TEMPLATE_ID)
    return removed_ids


@router.post("/api/templates/recommend")
def recommend_templates(req: dict, x_user_token: Optional[str] = Header(default="default")):
    """Recommend best engine & template presets for a user prompt/topic."""
    from templates_library.advisor import RecommendTemplateReq, recommend_templates_for_prompt

    parsed = RecommendTemplateReq(**req)
    if not parsed.prompt.strip():
        raise HTTPException(400, "prompt is required")
    all_tpls = list_templates(x_user_token=x_user_token).get("templates", [])
    res = recommend_templates_for_prompt(
        prompt=parsed.prompt.strip(),
        angle=parsed.angle.strip(),
        aspect_ratio=parsed.aspect_ratio or "16:9",
        all_templates=all_tpls,
    )
    return {"ok": True, **res}
