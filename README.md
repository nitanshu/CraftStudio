# CraftStudio

**CraftStudio** is a modular, free-first 8-step AI video production studio built with **FastAPI**, **Tailwind CSS**, **Three.js (WebGL)**, **Edge-TTS**, and **FFmpeg**, modeled after the `DistributedCraft` visual standard (`redis_cluster_final.mp4`).

---

## What It Does (8-Module Pipeline)

1. **Module 1 — Trend & Video Radar (`modules/module1_trends.py`)**
   - Scans trending topics via Google News RSS and trending YouTube videos via `yt-dlp` for any given context (e.g., `System Design`, `LLM`).
2. **Module 2 — Content Gap & Demand Agent (`modules/module2_gaps.py`)**
   - Analyzes trends against your channel history (`data/history.json`) to surface high-demand missing angles.
3. **Module 3 — Dynamic Script & Prompt Synthesizer (`modules/module3_script.py`)**
   - Generates a dynamic-length script (`1–10` minutes) broken into **~10-second scenes** (`22–26` spoken words per scene) with copy-paste-ready timecoded **10s Gemini Video Prompts** (`0-3s`, `3-7s`, `7-10s`).
4. **Module 4 — Scene Visuals Generator (`modules/module4_visuals.py` + `threejs_renderer.py`)**
   - **`threejs_3d` (Default, \$0 Free):** Renders `1280x720` `24fps` dark-obsidian 3D WebGL scenes (glass server cubes, curved data beams, camera orbit) locally via headless Chrome + FFmpeg.
   - **`gemini_veo` (Paid API):** Uses a billing-enabled Gemini AI Studio key or Vertex AI GCP Project ID.
   - **`fal_ai` (Paid API):** Uses a `fal.ai` API key (Veo 3 / Kling).
   - **`inhouse_animated` (\$0 Free):** Fast 2.5D Pillow isometric fallback.
   - **Manual Upload:** Upload custom `.mp4` clips (`1.mp4` .. `N.mp4`) generated externally (e.g., from Gemini web).
5. **Module 5 — Voiceover & Sync Studio (`modules/module5_voiceover.py`)**
   - Generates free neural voiceovers per scene using `edge-tts` and checks whether each narration fits its clip window.
6. **Module 6 — 1-Click Render (`modules/module6_render.py`)**
   - Crossfades all clips (`xfade`), syncs and overlays narration (`pydub` + `atempo` fit), applies the circular `DistributedCraft` watermark, and exports both **16:9 YouTube** (`*_youtube_16x9.mp4`) and **9:16 Reels/Shorts** (`*_reels_9x16.mp4`).
7. **Module 7 — Critic & Fixer QA Loop (`modules/module7_qa.py`)**
   - Runs FFmpeg `silencedetect` (`>2.5s` gaps), duration checks, and LLM technical accuracy review, then auto-patches and re-renders.
8. **Module 8 — Packaging & Channel Memory (`modules/module8_package.py`)**
   - Outputs YouTube title, description, tags, Instagram caption, and saves approved topics to `data/history.json`.

---

## Project Structure

```text
CraftStudio/
├── app.py                     # FastAPI entrypoint, static mounts, router wiring
├── start.sh                   # Launches uvicorn on 127.0.0.1:8090
├── threejs_renderer.py        # Headless Chrome + Three.js WebGL 3D video renderer
├── core/
│   ├── config.py              # Paths, settings/history helpers, ffprobe_duration
│   ├── llm.py                 # Free-first LLM cascade (Ollama qwen2.5:7b -> Gemini API)
│   └── schemas.py             # Pydantic request models
├── modules/
│   ├── settings.py            # GET/POST /api/settings (API keys & Vertex project)
│   ├── module1_trends.py      # Step 1
│   ├── module2_gaps.py        # Step 2
│   ├── module3_script.py      # Step 3
│   ├── module4_visuals.py     # Step 4
│   ├── module5_voiceover.py   # Step 5
│   ├── module6_render.py      # Step 6
│   ├── module7_qa.py          # Step 7
│   └── module8_package.py     # Step 8 & /api/history
├── static/
│   ├── index.html             # 8-module dark-obsidian dashboard UI
│   └── vendor/three.min.js    # Local offline Three.js bundle
├── data/                      # Runtime settings.json & history.json
└── projects/                  # Per-project clips, audio, plan.json, and renders
```

---

## Prerequisites

- **Python 3.12 virtualenv** at `../AI-Content-Studio/.venv` containing:
  - `fastapi`, `uvicorn`, `pydantic`, `pillow`, `pydub`, `edge-tts`, `yt-dlp`, `playwright`, `google-genai`
- **System tools:**
  - `ffmpeg` and `ffprobe` on `PATH`
  - **Google Chrome** (used by Playwright with SwiftShader WebGL for `threejs_3d` rendering)
- **Optional AI backends:**
  - **Local Ollama (`http://127.0.0.1:11434`)** with `qwen2.5:7b` for \$0 script/gap/QA LLM calls
  - **Optional Paid Keys** (configurable in UI via **⚙ API Keys & Providers**, stored in `data/settings.json`):
    - `gemini_api_key` / `vertex_project_id` (requires billing-enabled AI Studio or Vertex AI for Veo)
    - `fal_api_key` (for `fal.ai` video generation)

---

## How to Start the Server

```bash
cd /home/nitanshu/workspace/YoutubeChannels/CraftStudio
./start.sh
```

Or run `uvicorn` directly:

```bash
/home/nitanshu/workspace/YoutubeChannels/AI-Content-Studio/.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8090
```

Once running:
- **Dashboard UI:** `http://127.0.0.1:8090/`
- **Health Check:** `http://127.0.0.1:8090/api/health`
- **API Docs (Swagger):** `http://127.0.0.1:8090/docs`
