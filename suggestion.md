# Cherry-Pick Suggestions: `youtube-automation-agent` → `CraftStudio`

This document compares **`youtube-automation-agent`** against **`CraftStudio`** to highlight its main selling points, UI/UX strengths, missing capabilities in `CraftStudio`, and a prioritized list of features, agents, and skills to cherry-pick before removing `youtube-automation-agent`.

---

## 1. Main Selling Point of `youtube-automation-agent`

`youtube-automation-agent` is built as an **end-to-end, fail-closed YouTube channel operating system** rather than just a video renderer:

1. **Human-in-the-Loop Safety & Verification Gates**: Nothing publishes or mutates a live channel silently. Every video goes through explicit **Script Review** (before media spend), **Evidence/Provenance Review** (linking factual claims to verified sources), **Media Rights Confirmation**, and **Production Readiness Checks**.
2. **Closed-Loop Channel Growth**: It connects **Pre-Production** (Outlier Radar + URL/GitHub Repo Ingest + Recipes) → **Production** (Scene Repair + `-14 LUFS` Audio Mastering + Shorts Repurposing + 10-Language Dubbing) → **Distribution** (YouTube OAuth Scheduling + Multi-Platform Export Packs) → **Post-Publish Learning** (Scene-Aware Retention Curves, Controlled Title/Thumbnail A/B Experiments, Audience Comment Mining, and ROI Tracking).
3. **Agentic & Multi-Channel Ready**: Exposes an **MCP server** (11 tools) + **Agent Skill** (`SKILL.md`) and isolates multiple channels into separate workspaces (`db`, OAuth tokens, learnings, and budgets).

---

## 2. UI & UX Comparison

### What Is Better in `youtube-automation-agent`'s UI
1. **Dedicated Review Studio Modal (6 Tabs)**:
   * Selecting a video opens a focused review workspace (`Details`, `Scenes`, `Evidence`, `Shorts`, `Packaging`, `Distribution`) with an inline video player, quality check count (`11/11 checks passed`), editable title/description/tags, publish date/privacy controls, and approval checkboxes.
2. **10-View Operational Sidebar + `Ctrl+K` Command Palette**:
   * Clean separation between **Workspace** (`Overview`, `Pipeline`, `Calendar & ideas`, `AI operator`), **Insights** (`Outlier radar`, `Analytics`, `Engagement`), and **Manage** (`Channels`, `Readiness`, `Channel setup`), plus instant keyboard search (`Ctrl+K` / `⌘+K`) across videos and commands.
3. **YouTube Feed Simulator (Packaging Preview)**:
   * Previews how the thumbnail and title will look in **Desktop vs. Mobile** and **Light vs. Dark** YouTube feeds, including the **60-character mobile title truncation check**.
4. **Actionable Overview Cards**:
   * Top KPI strip (`Awaiting review`, `Scheduled`, `Published`, `Opportunities`), visual thumbnail review queue with status badges (`Needs review`, `Needs attention`), active `Generation jobs`, and `Upcoming releases` timeline.
5. **Per-Scene Repair UI**:
   * Lets you lock working scenes, regenerate narration-only without re-rendering video, swap a single scene's asset, and rebuild the final MP4.
6. **Self-Hosted Fonts & Zero-CDN Reliability**:
   * Bundles Inter `.woff2` locally (`dashboard/fonts/`) instead of relying on external CDNs (`cdn.tailwindcss.com` / Google Fonts).

### What Is Better in `CraftStudio`'s UI (Keep These)
1. **8-Module Step-by-Step Pipeline Clarity**:
   * `CraftStudio`'s numbered `08-Module Pipeline` (`Trends → Gaps → Script → Visuals → Voiceover → Render → QA → Package`) is much easier to follow when actively producing a single technical video from scratch.
2. **Pre-Publish 5-Persona Retention Lab**:
   * `CraftStudio` has a dedicated **⚡ Retention Lab** button in the top bar that scores and auto-fixes scripts *before* rendering—`youtube-automation-agent` only analyzes retention *after* publishing.
3. **Plug-and-Play Video Showcase & Token-Scoped Activity History**:
   * `CraftStudio`'s Dashboard immediately surfaces `Recent Searches`, `Clicked Content Gaps`, `Recent Topics & Scripts` (with 1-click `Load`), and `Plug-and-Play Built Videos`.

### What Is Missing in `CraftStudio`'s UI
* **No Review Studio / Pre-Publish Checklist Modal**: No single place to inspect final 16:9 + 9:16 renders alongside editable YouTube metadata, chapters, and factual/rights checkboxes.
* **No Scene-by-Scene Repair / Lock / Narration-Only Regen View**: Currently you re-run whole modules rather than patching one scene.
* **No YouTube Feed / Thumbnail CTR Previewer**: No desktop/mobile title-truncation or dark/light feed preview.
* **No Content Calendar / Idea Backlog View**: No 30-day release schedule or saved idea queue.
* **No Multi-Channel Workspace Switcher**: `CraftStudio` uses a user token (`dc_nitanshu`), but doesn't isolate separate YouTube channels with their own OAuth credentials, history, and style settings.
* **No Outlier Radar / Competitor Multiplier View**: `Module 1` scans general trends (`yt-dlp`), but doesn't compute channel medians or flag `>= 2.5x` outlier videos.
* **No Post-Publish Analytics / Comment Engagement / Readiness Views**.

---

## 3. Missing Features in `CraftStudio` (Prioritized to Cherry-Pick)

### P0 — High-Impact, Low/Medium Effort (Port First)
1. **Broadcast Audio Mastering & BGM Auto-Ducking** (`utils/audio-mastering-service.js`)
   * **Why**: `CraftStudio` already has `module5_voiceover.py` + `module6_render.py` (`pydub`/`ffmpeg`). Adding FFmpeg `sidechaincompress` background music ducking and `-14 LUFS` `loudnorm` (`I=-14:TP=-1.5:LRA=11`) will immediately make `CraftStudio` renders sound broadcast-grade.
2. **Spoken-Only Pronunciation Lexicon** (`utils/audio-mastering-service.js`)
   * **Why**: Crucial for System Design / tech videos (`kubectl`, `Nginx`, `etcd`, `gRPC`, `SQLite`). Maps `term = spoken pronunciation` for TTS while keeping on-screen captions/HUD text spelled accurately.
3. **URL / GitHub Repo Ingest** (`utils/source-ingest-service.js`)
   * **Why**: `CraftStudio` currently takes a topic string or local `inputs/*.md`. Adding URL/GitHub repo scraping into `Module 3` lets you turn any repo, release note, or engineering blog directly into a `CraftStudio` script & `scene.json`.
4. **One-Click Export Pack + Auto-Chapters** (`utils/export-pack-service.js`)
   * **Why**: Bundles `video_16x9.mp4`, `reels_9x16.mp4`, thumbnail, `.srt` captions, `chapters.txt` (auto-computed from scene timestamps, `>= 3` chapters, `>= 10s` each), `youtube.txt`, and social copy for X/LinkedIn/Instagram/TikTok into a downloadable ZIP.
5. **YouTube Feed Simulator** (`utils/feed-simulator-service.js`)
   * **Why**: Lightweight frontend + metadata check that previews your title + thumbnail on desktop/mobile (light & dark) and flags >60-char mobile truncation before export.

### P1 — Medium/High-Impact Workflow Upgrades
6. **Per-Scene Repair & Narration-Only Regeneration** (`utils/scene-repair-service.js`)
   * **Why**: Avoids re-rendering all Three.js / Remotion / Veo scenes when only one scene's narration or visual needs a fix.
7. **MCP Server + `SKILL.md` for `CraftStudio`** (`mcp/server.js`, `skills/youtube-automation-agent/SKILL.md`)
   * **Why**: Exposing `CraftStudio`'s pipeline (Trends, Gaps, Script, Retention Sim, Render, Export Pack) as an MCP server + skill lets Antigravity / Claude / Cursor drive `CraftStudio` end-to-end.
8. **Outlier Radar (`>= 2.5x` Competitor Median)** (`utils/opportunity-radar-service.js`)
   * **Why**: Upgrades `Module 1` (`module1_trends.py`) from basic `yt-dlp` search to scoring competitor outliers against their own channel median (`Demand`, `Channel Fit`, `Freshness`, `Competition Gap`).
9. **Discoverability Preflight (GEO / AIO / AEO / SEO)** (`utils/discoverability-service.js`)
   * **Why**: Audits `Module 8` titles, descriptions, tags, and script structure for search & AI-overview discoverability.
10. **Resumable Pipeline Checkpoints** (`utils/generation-recovery-service.js`)
    * **Why**: Persists stage completion in PostgreSQL so interrupted renders or TTS runs resume from the last completed stage.

### P2 — Full Channel Automation (Add When Ready to Auto-Publish)
11. **YouTube OAuth Publishing & Scheduled Queue** (`agents/publishing-scheduling-agent.js`, `utils/youtube-metadata-validator.js`).
12. **Post-Publish Scene-Aware Retention & Learning Loop** (`utils/scene-retention-engine.js`, `utils/channel-learning-engine.js`).
13. **Controlled Title/Thumbnail A/B Growth Experiments** (`utils/growth-experiment-service.js`).
14. **Audience Engagement Studio (Comment Sync & Idea Mining)** (`utils/audience-engagement-service.js`).
15. **10-Language Localization & Dubbing** (`utils/localization-dubbing-service.js`).
16. **Multi-Channel Workspaces & Production Readiness Probe** (`utils/channel-workspace-manager.js`, `utils/production-readiness-service.js`).

---

## 4. Agents & Skills Inventory to Cherry-Pick

* **Skill to adapt**: `youtube-automation-agent/skills/youtube-automation-agent/SKILL.md` — adapt its safety invariants (never bypass human approval/rights gates, never present simulated media/analytics as real) and workflow recipes into `CraftStudio/.agents/skills/`.
* **MCP pattern to adapt**: `youtube-automation-agent/mcp/server.js` — port its tool definitions (`ingest_source_url`, `list_opportunities`, `build_export_pack`, `get_pipeline_status`, `get_run_receipt`) to call `CraftStudio`'s FastAPI backend or Python modules.
* **Agent prompts/logic worth referencing before deletion**:
  * `agents/seo-optimizer-agent.js` & `agents/thumbnail-designer-agent.js` (packaging variants + feed preview logic).
  * `agents/content-strategy-agent.js` (structured pillar/cadence planning).
  * `agents/publishing-scheduling-agent.js` (fail-closed YouTube upload & reconciliation logic).
