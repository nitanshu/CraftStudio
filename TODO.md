# CraftStudio To-Do List

> **Local Hardware Baseline:** `NVIDIA GeForce RTX 3050` — **8 GB VRAM** (`8192 MiB`), `15 GiB` RAM, Ubuntu Linux  
> **Local AI Video Stack Ready:** `/mnt/models/comfyui/` (`Wan2.2-TI2V-5B-Q8_0.gguf`, `umt5_xxl_fp8_e4m3fn_scaled.safetensors`, `wan2.2_vae.safetensors`)

---

## 1. Animated 2D/3D Reels & Image-to-Video (Non-Tech / Kids & Entertainment)

Goal: Support short, casual animated Reels (e.g., kids stories, cute 2D/3D characters like *a baby riding a horse*, entertainment clips) — separate from tech diagram explainers.

- [x] **First Validation Step — Test with Video Analyzer:** Paste a non-tech animated Reel / Short URL into **Video Analyzer** to inspect what style, transcript, and shot breakdown CraftStudio currently extracts. *(Verified on 20s cartoon sample from `h6QsjJIU7zU`: detected `2d_cartoon`, `is_animated_reel: true`, `comfyui_wan22`, full Character & Art-Style Bible, and 4×5s shots.)*
- [x] **Upgrade `modules/module_analyzer.py` for Animated Character Reels:**
  - Detect 2D cartoon / 3D Pixar / anime character animation via Gemini Vision (`gemini-3.5-flash-lite`) instead of defaulting to ByteByteGo tech diagrams.
  - Extract a **Character & Art-Style Bible** (character look, outfit, colors, lighting, camera moves, shot pacing) plus shot-by-shot 5-second motion prompts.
  - Auto-route animated Reels to local `comfyui_wan22` (RTX 3050 8 GB VRAM) or cloud `fal_ai` (`Kling` / `Veo 3`) when `FAL_API_KEY` is configured.
- [x] **Add Image-to-Video (I2V) + `9:16` Vertical Preset to `engines/comfyui_wan22/adapter.py`:**
  - Add a `9:16` vertical preset (`480×832`, upscaled on export) tuned for the **RTX 3050 8 GB VRAM** with CPU text-encoder offloading (`clip_device="cpu"`).
  - Add an Image-to-Video (I2V) ComfyUI workflow graph so a single character keyframe stays consistent across every shot in the Reel.
- [x] **Upgrade Cloud Animation Options in `modules/module4_visuals.py` (`_render_fal_ai_clip`):**
  - Replace hardcoded `"aspect_ratio": "16:9"` with dynamic `"9:16"` / `"16:9"` support.
  - Add model selector (`veo3/fast`, `kling-video`, `hailuo`) and optional `image_url` for Image-to-Video character consistency (single optional `FAL_API_KEY`).
- [x] **Add `"animated_reel"` Story Mode in `modules/module3_script.py`:**
  - Generate a locked **Character & Art-Style Bible** + 4–6 short 5-second motion shot prompts instead of ByteByteGo diagram archetypes.
- [x] **Add Music-Only / Native-Audio Render Mode in `modules/module6_render.py`:**
  - Allow stitching animated Reel clips with background music and/or native clip audio without forcing Edge-TTS narration on every shot.

---

## 2. CraftStudio 5-Tab UI Consolidation ("One Place = One Job")

Mockups saved in conversation artifacts (`craftstudio_home_redesign_mockup_1798285251733.jpg` & `craftstudio_create_hub_mockup_1798285247499.jpg`).

- [x] **Home:** Minimalist layout — slim 1-line Channel Pulse (only when connected), single **Active Showcase** player card with direct actions (`Critic QA`, `SEO & Thumbnails`, `Download MP4`, `Mark Live`), and a 3-row **Recent Work** list.
- [x] **Create:** Consolidate `Quick Explainer`, `Studio Pipeline`, `Video Analyzer`, `+ New Video` modal, and `Templates` into one screen with a 3-way input switch (`Topic / Notes`, `From YouTube / Reel URL`, `Find Ideas First`), Visual Style selector cards, Format/Duration toggles, and `Auto Generate` vs `Step-by-Step Editor`.
- [x] **Polish & Publish:** Combine `Critic & Fixer QA`, `Title / SEO / 3× Thumbnails`, and `Quick Tools` (Auto-Caption, Ratio Convert, TTS) in 3 clean sub-tabs.
- [x] **Library:** Combine `Active Runs`, `All Projects / Videos`, `Saved Scripts`, and `Saved Ideas / Gaps` into one filterable list.
- [x] **Settings & Hardware Copy:** Update the old `6 GB VRAM` label in `static/index.html` to **`8 GB VRAM (RTX 3050)`**.
