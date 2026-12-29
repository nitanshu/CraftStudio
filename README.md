# CraftStudio

**CraftStudio** is a self-hosted, free-first **AI Video Production Studio** built with **FastAPI**, **React + TypeScript (Vite + Tailwind CSS)**, **PostgreSQL**, **HyperFrames / Revideo / Explainroo**, **Edge-TTS**, and **FFmpeg**. It covers the full video creation lifecycle—from niche trend research, content gaps, and retention checks to 16:9 YouTube explainers, 9:16 Reels/Shorts, Critic & Prompt Fixer QA, and packaging/thumbnails.

---

## Core Features

### 1. Token-Scoped Workspaces & PostgreSQL Vault (`dashboard/`, `settings/`, `core/db.py`)
- **Workspace Token Auth:** Per-token workspaces (`POST /api/auth/token`, `X-User-Token` header) persisted in **PostgreSQL** (`users`, `user_api_keys`, `project_states`, `activities`, `automation_jobs`, `channel_projects`).
- **Home Dashboard & My Projects:** Shows Channel Pulse metrics, Instant Creation Hub, Video Analyzer launcher, active pipeline run status, and linked Series Projects (`dashboard/channel_projects.py`).
- **API Key & LLM Controls (`settings/routes.py`):** Per-token API keys for Google AI Studio (`gemini`), Pixabay, Stock media, fal.ai, Vertex AI, and YouTube/Instagram OAuth, plus Local-First mode (**Ollama** -> **Gemini** cascade) and 24h response caching (`core/llm.py`).
- **Full Project Discard & Storage Prune (`POST /api/projects/discard`, `POST /api/storage/prune`):** Cascades removal of project directories, simple-video folders, custom templates, runs, and database records.

### 2. Unified Create Video Workspace (`frontend/src/pages/`)
- **Quick Video (`instant_video/service.py`):** One-click short explainer studio powered by **Explainroo** (`Kokoro` / `Edge-TTS` + Rough.js Canvas + English/Hindi support), plus dispatch to **HyperFrames**, **Revideo**, or **Fast 2.5D CPU**, with live step tracking, cancellation, failed-step retry, and hook suggestions.
- **Studio Pro Editor (`frontend/src/pages/studio/`):** 8-stage collapsible spine guiding script synthesis, retention check, voiceover & pronunciation lexicon, visual engine scene rendering, final 16:9 / 9:16 mastering (`xfade`, `-14 LUFS`, BGM ducking), Critic QA & Prompt Fixer, SEO/thumbnails, and export packaging.
- **Video Analyzer (`video_analyzer/analyzer.py`):** Inspects YouTube URLs or uploaded `.mp4` files (speech WPM, pacing, frames, visual components) and turns breakdowns into reusable recreation plans or templates.

### 3. Automated Pipeline, Templates & Standalone Tools
- **Autopilot Pipeline (`pipeline/automation_runner.py`):** Hands-free background queue running Stages 01–08 with live logs, pause/stop/cancel controls, and retry-from-failed-step recovery.
- **Templates & AI Advisor (`templates_library/`):** One-page template table combining synced **YouTube Live** channel videos (via OAuth), Studio Presets, Kids Learning (`1+2=3`, `ABCD`), and Video Analyzer saves—complete with technical attributes, one-click `Convert Ratio` / `Re-Generate`, `Discard`, and prompt-based engine recommendations (`advisor.py`).
- **Media Tools (`tools/routes.py`):**
  - **Auto-Captioner (`tools/auto_captioner.py`):** Whisper + `pysubs2` animated `.ass` subtitles burned cleanly into uploaded MP4s.
  - **Ratio Converter (`tools/ratio_converter.py`):** Converts between `16:9`, `9:16`, and `1:1` (blurred backdrop, obsidian pad, crop fill, or native Shorts rebuild with matching vertical thumbnail).
  - **AI Voiceover (`tools/ai_voice.py`):** `edge-tts` / Gemini voices with pronunciation lexicon (`data/lexicon.json`).

### 4. Local Video Engines (`engines/` & `pipeline/`)
- **HyperFrames (`engines/hyperframes/`):** Deterministic HTML/CSS + GSAP timeline rendering via HyperFrames CLI + FFmpeg.
- **Revideo (`engines/revideo/`):** Programmatic TypeScript Scene2D headless rendering via `@revideo/renderer`.
- **Explainroo (`engines/explainroo/`):** Standalone Rough.js sketch & chalkboard engine with word-aligned timing.
- **Fast 2.5D CPU Animator (`visual_engines/scene_visuals.py`):** Zero-dependency Pillow + FFmpeg isometric diagrams.
- **Cloud AI Video (`fal_ai`, `gemini_veo`):** Optional API-key-backed multi-character/cinematic video clips.

---

## Project Structure

```text
CraftStudio/
├── app.py                              # FastAPI entrypoint, static mounts & router registration
├── start.sh                            # Builds frontend if missing & runs Uvicorn on 127.0.0.1:8090
├── pyproject.toml                      # Project metadata, pytest config & ruff excludes
├── core/                               # Shared DB, LLM router, FFmpeg/media utils, cleanup & cancellation
│   ├── cancel_registry.py              # Cooperative task cancellation & child-process cleanup
│   ├── cleanup.py                      # Automatic intermediate WAV/cache pruning
│   ├── config.py                       # Output directories, binaries & ffprobe helpers
│   ├── db.py                           # PostgreSQL schema & persistence queries
│   ├── director_fx.py                  # Visual & camera director helpers
│   ├── llm.py                          # Local-first Ollama -> Gemini Flash LLM + vision cascade
│   ├── media_accel.py                  # Hardware/software video encoder detection
│   ├── qa_fixer_fx.py                  # Automated QA visual/audio repair helpers
│   ├── schemas.py                      # Shared Pydantic API request schemas
│   └── video_reviewer.py               # Contact-sheet frame review & black-frame/layout checks
├── dashboard/                          # Workspace auth, My Data vault, dashboard KPIs & Series Projects
│   ├── auth_and_vault.py               # Auth, /api/dashboard, /api/projects/discard & My Data
│   └── channel_projects.py             # Series Project CRUD & default style inheritance
├── instant_video/                      # Quick Video API & background runner
│   └── service.py                      # /api/simple-video/* endpoints, live runs & history
├── research_and_gaps/                  # Topic radar & demand gap discovery
│   ├── trends_research.py              # Google News RSS & yt-dlp YouTube trend radar
│   └── content_gaps.py                 # Demand gap scoring & topic queue
├── scripts_and_prompts/                # Script synthesis & retention analysis
│   ├── script_generator.py             # Beat-by-beat multi-format script & scene prompt builder
│   └── retention_checker.py            # Retention score simulator & hook auto-fixer
├── visual_engines/                     # Scene visual generators & multi-aspect FFmpeg/engine renderers
│   ├── scene_visuals.py                # Per-scene rendering (HyperFrames, Revideo, 2.5D, stock, fal.ai)
│   └── video_renderer.py               # Timeline master render (16:9 / 9:16), BGM mix & compare previews
├── voiceover/                          # Neural TTS per-scene synthesis & pronunciation lexicon
│   └── tts_sync.py                     # Edge-TTS segments + clip duration alignment
├── critic_and_fixer/                   # Automated video audit & repair loop
│   ├── video_critic.py                 # FFmpeg silencedetect, duration, & frame QA checks
│   ├── prompt_fixer.py                 # Automated repair & regeneration loop
│   └── routes.py                       # /api/module7/* Critic & Prompt Fixer routes
├── packaging_and_publish/              # Release metadata, OAuth & ZIP export
│   ├── seo_and_title.py                # AI YouTube title, description & tag suggestions
│   ├── thumbnail_generator.py          # Multi-concept thumbnail generator
│   ├── export_packager.py              # Metadata export & final ZIP packaging
│   └── social_oauth.py                 # YouTube & Instagram OAuth connection & channel sync
├── templates_library/                  # Templates catalog, YouTube sync & AI Prompt Advisor
│   ├── templates.py                    # Built-in, custom & YouTube Live template management
│   └── advisor.py                      # Prompt intent classifier & template/engine recommender
├── tools/                              # Standalone creator media utilities & Outputs gallery
│   ├── auto_captioner.py               # Whisper word-level captions burned via FFmpeg
│   ├── ratio_converter.py              # Aspect ratio conversion & Shorts rebuild
│   ├── ai_voice.py                     # Standalone TTS voice generator
│   └── routes.py                       # /api/tools/* endpoints & output gallery listing
├── video_analyzer/                     # URL / MP4 reverse-engineering & recreation blueprints
│   └── analyzer.py                     # Frame extraction, WPM telemetry & blueprint synthesis
├── settings/                           # API keys, Ollama settings & engine diagnostics
│   └── routes.py                       # /api/settings endpoints
├── pipeline/                           # Autopilot background runner & standalone CLI utilities
│   ├── automation_runner.py            # 8-stage Autopilot queue with pause/cancel/retry
│   ├── kokoro_tts.py                   # Offline Kokoro v1.0 WAV narration helper
│   ├── scene_generator.py              # CLI Markdown -> scene JSON generator
│   └── whisperx_align.py               # Faster-Whisper word timestamp generator
├── engines/                            # Parallel video rendering engine adapters
│   ├── __init__.py                     # render_with_engine dispatcher
│   ├── scene_schema.py                 # Unified CraftStudio scene JSON schema & archetypes
│   ├── hyperframes/                    # HyperFrames CLI adapter & HTML/GSAP builder
│   ├── revideo/                        # Revideo headless @revideo/renderer adapter
│   └── explainroo/                     # Explainroo Sketch engine adapter & author
├── frontend/                           # React + TypeScript + Vite + Tailwind CSS UI (builds to static/dist)
│   ├── package.json
│   └── src/
│       ├── App.tsx                     # Root layout & view router
│       ├── api/                        # Fetch client with X-User-Token & X-Task-Id headers
│       ├── context/StudioContext.tsx   # Shared workspace state, drafts, modals & task locking
│       ├── components/
│       │   ├── common/                 # SmartAdvisorBox, HookSuggestionsBar, StylePickerModal, Charts, VideoReviewStrip
│       │   └── layout/                 # Sidebar, TopHeader & Modals
│       ├── pages/                      # DashboardPage, InstantVideoPage, PipelinePage, TemplatesPage,
│       │   │                           # AnalyzerPage, ToolsPage, ProjectsPage, MyDataPage, SettingsPage
│       │   └── studio/                 # StudioSpineShell & stage panels (Research, Script, Voiceover, Render, Critic, Publish)
│       ├── types/                      # TypeScript API & domain interfaces
│       └── utils/                      # Time formatting, engine detection & ratio helpers
├── tests/                              # Comprehensive unit, integration & Playwright Chrome E2E tests
│   ├── conftest.py                     # Pytest hooks & test isolation
│   ├── helpers.py                      # Shared FastAPI TestClient & synthetic media generators
│   ├── test_*.py                       # Domain & API test modules (18 suites)
│   └── e2e/test_studio_ui_e2e.py       # Headless Chrome Playwright UI, contrast & flow tests
├── data/                               # Lexicon, settings & runtime state (gitignored)
├── output/                             # Rendered videos (`projects/`, `instant_video/`, `automated/`)
├── static/                             # Compiled frontend (`static/dist/`) & template demo clips
└── templates/                          # Base JSON style definitions
```

---

## Prerequisites

- **Python 3.12** virtualenv (configured in `start.sh` at `../AI-Content-Studio/.venv`) with FastAPI, Uvicorn, `psycopg2`, `pydantic`, `pillow`, `pydub`, `edge-tts`, `yt-dlp`, `playwright`, `google-genai`, and `pytest`.
- **PostgreSQL** running locally:
  - Uses `DATABASE_URL` if set, otherwise defaults to `dbname=craftstudio user=nitanshu`.
  - Schema tables (`users`, `user_api_keys`, `project_states`, `activities`, `automation_jobs`, `channel_projects`) are created automatically on startup via `init_db()`.
- **System Tools:** `ffmpeg` and `ffprobe` on `PATH`, plus **Google Chrome** for headless browser rendering and Playwright E2E tests.
- **Node.js & npm:** Required for `frontend/` builds and `engines/hyperframes/`, `engines/revideo/`, and `engines/explainroo/`.
- **Optional Local AI:** **Ollama** (`http://127.0.0.1:11434`, e.g. `qwen2.5:7b`) for free local LLM synthesis.

---

## Getting Started

### 1. Build the Frontend (when modifying `frontend/src/`)
```bash
cd /home/nitanshu/workspace/YoutubeChannels/CraftStudio/frontend
npm install
npm run build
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
- **Studio UI:** `http://127.0.0.1:8090/`
- **Health Check:** `http://127.0.0.1:8090/api/health`
- **Swagger API Docs:** `http://127.0.0.1:8090/docs`

---

## Verification & Tests

Run the full backend + Playwright UI end-to-end test suite:

```bash
cd /home/nitanshu/workspace/YoutubeChannels/CraftStudio
/home/nitanshu/workspace/YoutubeChannels/AI-Content-Studio/.venv/bin/pytest -q --tb=short
```
