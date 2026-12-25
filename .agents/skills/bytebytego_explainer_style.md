# ByteByteGo 2D Vector Explainer Style & Voiceover Contract

Golden-reference visual, pacing, and audio specification extracted from the 4-engine Kafka 101 benchmark (`output/kafka_101_benchmark/`). Use this whenever generating **2D ByteByteGo-style technical explainers** (HyperFrames, Remotion 2D, Revideo, or Explainroo) from a topic or URL.

---

## 1. Locked Visual Theme (`#212121` Dark Charcoal)
- **Canvas Background:** `#212121` matte charcoal with a subtle `#292929` organic curved wave in the bottom-right corner.
- **Card / Container Surfaces:** `#333333` (showcase cards), `#2b2b2b` (roadmap/diagram cards with `2px solid #3f3f46` border).
- **Primary Accents:**
  - Teal `#16a085` — central hub circles, section title pills, step badges, primary header bars
  - Sage Green `#6da35c` — secondary anatomy/attribute bars (`Key`, `Value`, healthy replicas)
  - Warm Gold `#e6c24c` — core engine/broker/storage nodes, `TOPIC` / highlight badges
  - Slate Wireframe Blue `#93b5d1` — isometric 2D server stacks, client/chart windows, connector strokes
  - Neutral Gray `#7f8c8d` — container labels (`RECORD`, metadata headers)
- **Text:** `#f3f4f6` primary ink, `#9ca3af` muted annotations, `#ffffff` inside filled pills.
- **Typography:** `"Noto Sans", "Liberation Sans", "DejaVu Sans", sans-serif` (clean geometric sans, bold `700–800` for labels and pills).
- **Persistent Minimal HUD (always on):**
  - Top-left (`top: 38px, left: 56px`): Topic title (`32px`, `600`)
  - Top-right (`top: 38px, right: 56px`): Minimal geometric icon + `"System Design"` (`28px`, `600`)
- **Bottom Captions:** Single centered translucent pill (`rgba(18, 18, 18, 0.86)`, `24px`, `bottom: 34px`, `max-width: 1460px`).

---

## 2. Voiceover & Sync Contract (Zero-Lag Audio)
- **Voices:**
  - Edge-TTS: `en-US-AndrewNeural` (rate `+0%` to `+10%`, natural ~150–160 WPM)
  - Explainroo Kokoro: `am_michael` (tuned `pace` so speech fits cleanly inside scene windows)
- **Per-Beat Synthesis & Timing:**
  - Synthesize narration **per beat/scene** (`beat_0.mp3`, `beat_1.mp3`, ...), probe exact durations with `ffprobe`, then assemble `master_voiceover.wav` (`44100 Hz`, stereo, `pcm_s16le`) using `adelay` + `loudnorm=I=-16:TP=-1.5:LRA=11` (or `-14 LUFS` with ducked BGM).
  - Leave **0.4s–1.0s breathing room** after each beat (`0.25s` fade-out transition) so animations settle before the next scene enters.
  - Drive **every engine's timeline from `timing.json`** (`startSec`, `speechStartSec`, `speechEndSec`, `endSec`, `durationSec`) so audio and visuals stay frame-locked with zero drift.

---

## 3. Scene Archetype Library (Building Blocks for 2–3 Minute Videos)
A 2–3 minute video (~360–460 words, `14–20` beats of `8–14s` each) is composed from **archetype templates**, never generic 3-box placeholders:

1. **`intro_adoption`**: Centered product/topic emblem + wordmark over a `#333333` showcase card revealing 3–4 real adopters/ecosystems.
2. **`cluster_hub`**: Central `#16a085` circle surrounded by radiating dashed arrows to top producers/clients, left data sources (chart cards), right processors/workers, and bottom consumers/apps.
3. **`roadmap`**: 2×3 (6-step) numbered teal pill grid connected by dashed arrows, each card containing a miniature diagram preview of upcoming sections.
4. **`concept_pill_flow`**: Centered `"What is <X>?"` teal pill slides up to reveal a 3-column animated dashed-arrow flow (`Source -> Core Engine -> Target Group`) with traveling envelopes/packets.
5. **`origin_spotlight`**: Iconic badge/logo pop + slide reveal + concise origin/use-case subtitle.
6. **`progressive_architecture`**: Step-by-step build (start centered -> shift left -> draw dashed arrow + packet -> reveal core node + gold status badge -> branch to downstream nodes) timed to narration clauses.
7. **`stacked_anatomy`**: `"What is <structure>?"` pill -> stacked colored horizontal pills (`Gray` header -> `Teal` primary -> `Sage` sub-components) with right-side muted annotations.
8. **`partition_sharding` / `comparison_split` / `failover_replication`** (recommended extensions for 2–3 min deep dives like Postgres MVCC, WAL, B-Tree indexes, replication).

---

## 4. Reference Files (Generic & Data-Driven)
- Visual & voiceover JSON template: `templates/bytebytego_style_template.json`
- Generic Remotion compositions (driven by `scene.json` / `plan.json` under `projects/<slug>/`): `engines/remotion/src/compositions/SystemDesignScene.tsx`
- Generic Revideo scene (driven by per-project JSON): `engines/revideo/src/scene.tsx` & `engines/revideo/render.mjs`
- Explainroo look preset & adapter: `engines/explainroo/adapter.py`
- HyperFrames adapter: `engines/hyperframes/adapter.py`
