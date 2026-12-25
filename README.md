# CraftStudio

**CraftStudio** is a self-hosted, free-first **AI Video Production Studio** built with **FastAPI**, **PostgreSQL**, **Tailwind CSS**, **Three.js / Remotion (3D WebGL)**, **Edge-TTS**, and **FFmpeg**. It manages the full workflow from trend discovery and retention scoring to rendering 16:9 YouTube explainers, 9:16 Reels/Shorts, QA critic/fixer verification, and packaging/thumbnails.

---

## Core Features

### 1. Token-Based Workspace & PostgreSQL State Tracking
- Lightweight **token access** (`POST /api/auth/token`, `X-User-Token` header) backed by **PostgreSQL** (`users`, `user_api_keys`, `project_states`, `activities` in `core/db.py`).
- **Project Lifecycle Tracking:** Every action automatically updates project state (`next_to_work_on` → `working_on` → `qa_fixed` → `live`) or lets you promote projects via `POST /api/projects/state`.
- **Priority Dashboard:** Surfaces **Live on YouTube**, **Working On**, and **QA Fixed** videos at the top (`GET /api/dashboard`), followed by **What to Work On Next**, user action history, and QA achievement stats.
- **Multi-Provider API Keys (`modules/settings.py`):** Per-token key storage for Google AI Studio (`gemini`), Pixabay, Stock media, fal.ai, and Vertex AI project IDs.

### 2. Modular Video Pipeline (`modules/`)
1. **Trend & Video Radar (`module1_trends.py`)** — Scans trending topics (Google News RSS) and trending YouTube videos (`yt-dlp`) for a target niche/context.
2. **Content Gap & Demand Agent (`module2_gaps.py`)** — Identifies high-demand uncovered topics and queues selected gaps as `next_to_work_on`.
3. **Dynamic Script & Prompt Synthesizer (`module3_script.py`)** — Generates 1–10 minute scripts split into ~10-second beats with scene prompts.
4. **Retention Simulator (`module_retention.py`)** — Scores script hooks and retention drops (`0–100`) before rendering.
5. **Scene Visuals Generator (`module4_visuals.py` + `engines/three_webgl/`)** — Supports free local dark-obsidian **Three.js WebGL (`three_webgl`)** rendering via headless Chrome + FFmpeg, 2.5D Pillow fallback (`inhouse_animated`), manual `.mp4` clip uploads, or optional paid APIs (`gemini_veo`, `fal_ai`).
6. **Voiceover & Sync Studio (`module5_voiceover.py`)** — Generates neural narration per scene via `edge-tts` with customizable pronunciation lexicon (`data/lexicon.json`) and clip-duration sync checks.
7. **1-Click Render (`module6_render.py`)** — Applies `xfade` transitions, audio loudness/pacing alignment, BGM mixing, and exports **16:9 YouTube** and **9:16 Reels/Shorts** MP4s.
8. **Critic & Fixer QA Loop (`module7_qa.py`)** — Checks audio silence/gaps (`silencedetect`), duration/sync, and technical content, then runs automated fixes and comparison outputs (`qa_fixed`).
9. **Packaging, Thumbnail Lab & Memory (`module8_package.py`, `module_packaging_ai.py`, `module_thumbnail.py`)** — Generates YouTube SEO titles/descriptions/tags, Instagram captions, multi-option thumbnails, ZIP bundle exports, and marks approved releases as `live`.
10. **Rapid Media Tools (`module_tools.py`)** — Standalone **Auto-Captioner** (`whisper` + `pysubs2` animated `.ass` subtitles in Obsidian/Hormozi/Podcast styles), **Ratio Converter** (`9:16`, `16:9`, `1:1` with blurred backdrop/obsidian pad/crop fill), and **AI Voice Studio** (free `edge-tts` voices with pronunciation lexicon + Gemini TTS).

### 3. Local Remotion + Three.js 3D Engine (`engines/remotion/` & `pipeline/`)
- **Deterministic 3D Compositions (`engines/remotion/`):** Dual-aspect Remotion compositions (`FullVideo16x9` at `1920x1080` @ 30fps and `ReelShort9x16` at `1080x1920` @ 30fps) driven by Zod-validated `scene.json` (`engines/remotion/src/schema.ts`).
- **Reusable Dark-Obsidian 3D Kit (`engines/remotion/src/components/`):** `PerspectiveGrid`, `GlassServerNode`, `DatabaseCylinder`, `PacketBeam`, `FailoverX`, `ShieldRing`, `HudBanner`, and `CaptionBar`.
- **Standalone Local CLI Adapters (`pipeline/`):**
  - `pipeline/scene_generator.py` — Converts `inputs/*.md` notes into `scene.json` via Gemini (`gemini-2.5-flash`) or local Ollama (`qwen2.5:7b`).
  - `pipeline/kokoro_tts.py` — Offline Kokoro v1.0 `.wav` voiceover adapter.
  - `pipeline/whisperx_align.py` — Offline `faster-whisper` word-level `timestamps.json` generator.

---

## Project Structure

```text
CraftStudio/
├── app.py                        # FastAPI entrypoint, static mounts & router registration
├── start.sh                      # Launches uvicorn on 127.0.0.1:8090
├── engines/                      # Parallel video engine adapters (three_webgl, remotion, hyperframes, revideo, explainroo)
├── .env.example                  # Sample config for pipeline/ (LLM_BACKEND, Kokoro, WhisperX)
├── .agents/skills/
│   └── remotion_3d_style.md      # Internal visual contract & 3D render guardrails for AI agents
├── core/
│   ├── config.py                 # Workspace paths, media helpers & ffprobe duration
│   ├── db.py                     # PostgreSQL schema & user/key/project_state/activity queries
│   ├── director_fx.py            # Visual effects & director helpers
│   ├── llm.py                    # Free-first LLM cascade (Ollama -> Gemini API)
│   ├── media_accel.py            # Media/FFmpeg acceleration utilities
│   └── schemas.py                # Pydantic request models
├── modules/
│   ├── auth_activities.py        # Token auth, /api/dashboard & /api/projects/state
│   ├── settings.py               # GET/POST /api/settings (PostgreSQL per-token API keys)
│   ├── module1_trends.py         # Trend & Video Radar
│   ├── module2_gaps.py           # Content Gap & Demand Agent
│   ├── module3_script.py         # Script & Prompt Synthesizer
│   ├── module4_visuals.py        # Visual Generator & Clip Upload
│   ├── module5_voiceover.py      # Voiceover & Sync Studio
│   ├── module6_render.py         # 16:9 / 9:16 Render & BGM Mix
│   ├── module7_qa.py             # Critic & Fixer QA Loop
│   ├── module8_package.py        # Packaging, Export & History
│   ├── module_retention.py       # Retention Simulator
│   ├── module_packaging_ai.py    # AI Title/SEO Suggestions
│   ├── module_thumbnail.py       # Thumbnail Generator
│   └── module_tools.py           # Auto-Captioner, Ratio Converter & AI Voice Studio
├── pipeline/                     # Standalone CLI adapters (scene_generator, kokoro_tts, whisperx_align)
├── inputs/                       # Technical notes (e.g. redis_cluster_notes.md) for scene_generator.py
├── static/                       # Web dashboard UI (index.html) & local assets
├── tests/
│   ├── helpers.py                            # Shared TestClient, mock feeds & synthetic media
│   ├── test_auth_settings_and_llm.py         # Auth, Settings, OAuth & LLM Cache tests
│   ├── test_module1_trends.py                # Module 1: Trends & Video Radar tests
│   ├── test_module2_gaps.py                  # Module 2: Content Gaps & Demand tests
│   ├── test_module3_script_and_prompts.py    # Module 3: Script, Prompts, URL Ingest & Retention
│   ├── test_module4_visuals.py               # Module 4: Visuals, Pixabay/Stock headers & Upload
│   ├── test_module5_voiceover.py             # Module 5: Voiceover & Pronunciation Lexicon
│   ├── test_module6_render_and_engines.py    # Module 6: Render Studio & Engine Switch tests
│   ├── test_module7_qa_and_packaging.py      # Module 7/8/9/10: Critic, SEO & Thumbnails
│   ├── test_jobs_tools_and_analyzer.py       # Jobs, Media Tools & Video Analyzer tests
│   └── test_simple_video_explainroo.py       # Standalone Simple YouTube Video (Explainroo) tests
├── data/                         # Runtime lexicon/BGM cache (gitignored)
└── projects/                     # Per-project generated clips, audio & renders (gitignored)
```

---

## Prerequisites

- **Python 3.12** virtualenv (default in `start.sh`: `../AI-Content-Studio/.venv`) with FastAPI, Uvicorn, `psycopg2`, `pydantic`, `pillow`, `pydub`, `edge-tts`, `yt-dlp`, `playwright`, `google-genai`, and `pytest`.
- **PostgreSQL** running locally:
  - Uses `DATABASE_URL` if set, otherwise defaults to `dbname=craftstudio user=nitanshu`.
  - Tables (`users`, `user_api_keys`, `project_states`, `activities`) are created automatically on startup via `init_db()`.
- **System Tools:** `ffmpeg` and `ffprobe` on `PATH`, plus **Google Chrome** for Three.js WebGL rendering.
- **Node.js & npm** (for `engines/remotion/`, `engines/hyperframes/`, and `engines/revideo/` rendering).
- **Optional Local AI / TTS:**
  - **Ollama** (`http://127.0.0.1:11434`, e.g. `qwen2.5:7b`) for free local LLM calls.
  - For `pipeline/` local audio/alignment: `kokoro`, `soundfile`, and `faster-whisper`.

---

## Getting Started

### 1. Configure Environment (Optional for `pipeline/`)
```bash
cd /home/nitanshu/workspace/YoutubeChannels/CraftStudio
cp .env.example .env
# Edit .env to set LLM_BACKEND=ollama or your GEMINI_API_KEY
```

### 2. Start the Web Studio (`http://127.0.0.1:8090`)
```bash
cd /home/nitanshu/workspace/YoutubeChannels/CraftStudio
./start.sh
```
Or launch Uvicorn directly:
```bash
/home/nitanshu/workspace/YoutubeChannels/AI-Content-Studio/.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8090
```

Endpoints once running:
- **Dashboard UI:** `http://127.0.0.1:8090/`
- **Health Check:** `http://127.0.0.1:8090/api/health`
- **Swagger API Docs:** `http://127.0.0.1:8090/docs`

### 3. Run the Remotion 3D Engine (`engines/remotion/`)
```bash
cd /home/nitanshu/workspace/YoutubeChannels/CraftStudio/engines/remotion
npm install
npm run typecheck      # Verify TypeScript types
npm run studio         # Open Remotion Studio preview
npm run render:all     # Render output/full_video_16x9.mp4 & output/reel_short_9x16.mp4 sequentially
```
*(Or render individually with `npm run render:16x9` / `npm run render:9x16`.)*

### 4. Run Standalone CLI Scene Generator (`pipeline/`)
```bash
cd /home/nitanshu/workspace/YoutubeChannels/CraftStudio
/home/nitanshu/workspace/YoutubeChannels/AI-Content-Studio/.venv/bin/python pipeline/scene_generator.py inputs/redis_cluster_notes.md engines/remotion/src/sample/scene.json
```

---

## Verification & Tests

Run the modular `unittest` suite (also compatible with `pytest`):

```bash
cd /home/nitanshu/workspace/YoutubeChannels/CraftStudio
/home/nitanshu/workspace/YoutubeChannels/AI-Content-Studio/.venv/bin/python -m unittest discover -s tests -p "test_*.py" -v
```
