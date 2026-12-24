# Remotion 3D System Design Style & Contract

## 1. Locked Visual Theme
- **Background:** `#07080c` (Deep Dark Obsidian)
- **Primary Accent:** `#66fcf1` (Glowing Cyan — active nodes, routing beams, HUD border)
- **Healthy / Promoted State:** `#10b981` (Emerald — promoted primary, shield ring, replication)
- **Failure / Alert State:** `#f43f5e` (Crimson Red — `FailoverX`, timeout shake)
- **Warning / Secondary:** `#f59e0b` (Amber)
- **Typography:** Crisp sans-serif (`Inter, system-ui, sans-serif`) for titles/captions, `monospace` for slot ranges & metrics. All text is rendered as 2D HTML/CSS overlays (`HudBanner`, `CaptionBar`, `@react-three/drei <Html>`) — never baked into 3D textures where it can blur or clip.

## 2. Safe Margins & Single-Header Rule
- **`FullVideo16x9` (`1920x1080`, `30fps`):**
  - `HudBanner` top: `32px`, max-width `72%`
  - `CaptionBar` bottom: `44px`, max-width `78%`
- **`ReelShort9x16` (`1080x1920`, `30fps`):**
  - `HudBanner` top: `96px`, max-width `88%` (clears Shorts/Reels top status UI)
  - `CaptionBar` bottom: `210px`, max-width `88%` (clears Shorts/Reels bottom description/buttons)
- **Single-Header Anti-Overlap Rule:** `hudStages` intervals `[startSec, endSec)` MUST NOT overlap. `HudBanner` renders at most **one** active header at any frame.

## 3. `scene.json` Contract & Reusable Components
Agents should generate `scene.json` (validated by `SceneConfigSchema` in `engines/remotion/src/schema.ts`) instead of writing raw shaders from scratch.
- **Reusable Components (`engines/remotion/src/components/`):**
  1. `PerspectiveGrid` — dark subtle 3D floor grid
  2. `GlassServerNode` — frosted glass cube (`MeshPhysicalMaterial`) + rim + `<Html>` label
  3. `DatabaseCylinder` — 3D database cylinder with glowing platter rings
  4. `PacketBeam` — deterministic `CatmullRomCurve3` tube + traveling packets
  5. `FailoverX` — red 3D failure X + spring pop
  6. `ShieldRing` — emerald guardrail/quorum torus ring
  7. `HudBanner` — single active top header & badge
  8. `CaptionBar` — word-level highlighted subtitle bar from `timestamps.json`

## 4. Hardware Guardrails (AMD Ryzen 5 / 16 GB RAM / 6 GB VRAM)
- Keep Chromium concurrency conservative (`--concurrency=2`) and use `--gl=angle`.
- Render `FullVideo16x9` and `ReelShort9x16` **sequentially** (`npm run render:all`).
- Avoid heavy ray-tracing, Cycles, or high-sample shadow maps; keep `EffectComposer multisampling={0}`.
- All animations MUST be deterministic (`useCurrentFrame()`, `spring()`, `interpolate()`). Never use `requestAnimationFrame` or `Math.random()`.

## 5. Zero-Hallucination Technical Rule
- **Never** invent node IDs, hash slot ranges, port numbers, or latency/throughput metrics that are not explicitly present in the input notes (`inputs/*.md`) or fact-check spec.
