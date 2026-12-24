#!/usr/bin/env node
/**
 * Builds a deterministic, telemetry-free HyperFrames HTML composition project
 * strictly from a normalized CraftStudio scene JSON payload.
 *
 * Usage:
 *   node builder.mjs --input <scene.json> --project-dir <outDir>
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function parseArgs(argv) {
  const args = {};
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === "--input") args.input = argv[++i];
    else if (argv[i] === "--project-dir") args.projectDir = argv[++i];
  }
  if (!args.input || !args.projectDir) {
    throw new Error("Usage: node builder.mjs --input <scene.json> --project-dir <dir>");
  }
  return args;
}

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function computeNodeCoords(nodes, isVertical, width, height) {
  const count = Math.max(1, nodes.length);
  if (isVertical) {
    // Vertical stack centered inside 80% title-safe middle stage (y: 410..1280)
    const cx = width / 2;
    const topY = 500;
    const bottomY = 1170;
    const step = count > 1 ? (bottomY - topY) / (count - 1) : 0;
    return nodes.map((_, i) => ({ x: cx, y: Math.round(topY + i * step) }));
  }
  // Horizontal flow centered inside 1920x1080 safe stage (y: 540)
  const leftX = count <= 2 ? 560 : 380;
  const rightX = count <= 2 ? 1360 : 1540;
  const step = count > 1 ? (rightX - leftX) / (count - 1) : 0;
  return nodes.map((_, i) => ({ x: Math.round(leftX + i * step), y: 545 }));
}

function buildHtml(spec, hasAudio) {
  const W = Number(spec.width) || 1920;
  const H = Number(spec.height) || 1080;
  const isVertical = H > W;
  const fps = Number(spec.fps) || 30;
  const totalDur = Math.max(1.5, Number(spec.durationSec) || 6.0);
  const scenes = Array.isArray(spec.scenes) && spec.scenes.length ? spec.scenes : [];
  const captions = Array.isArray(spec.captions) ? spec.captions : [];

  // Safe-zone typography & card sizes calibrated for 16:9 and 9:16 with zero overlap
  const hudPadX = isVertical ? 90 : 140;
  const hudTop = isVertical ? 145 : 64;
  const nodeW = isVertical ? 560 : (scenes[0]?.nodes?.length >= 4 ? 320 : 390);
  const nodeH = isVertical ? 164 : 184;
  const bottomZoneBottom = isVertical ? 260 : 56;

  let sceneMarkup = "";
  let sceneAnimJs = "";

  scenes.forEach((sc, sIdx) => {
    const start = Number(sc.startSec || 0);
    const dur = Math.max(1.0, Number(sc.durationSec || totalDur));
    const nodes = Array.isArray(sc.nodes) ? sc.nodes : [];
    const edges = Array.isArray(sc.edges) ? sc.edges : [];
    const coords = computeNodeCoords(nodes, isVertical, W, H);

    const svgLines = edges
      .map((edge, eIdx) => {
        const a = coords[edge[0]];
        const b = coords[edge[1]];
        if (!a || !b) return "";
        const dx = isVertical ? 0 : nodeW * 0.5;
        const dy = isVertical ? nodeH * 0.5 : 0;
        const x1 = a.x + dx;
        const y1 = a.y + dy;
        const x2 = b.x - dx;
        const y2 = b.y - dy;
        const col = nodes[edge[1]]?.accent || "#66fcf1";
        return `
          <line id="edge_${sIdx}_${eIdx}" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"
                stroke="${esc(col)}" stroke-width="${isVertical ? 5 : 4}" stroke-dasharray="12 8" stroke-opacity="0.82" />
          <circle id="pkt_${sIdx}_${eIdx}" cx="${x1}" cy="${y1}" r="${isVertical ? 11 : 9}" fill="#ffffff" stroke="${esc(col)}" stroke-width="4" />`;
      })
      .join("\n");

    const cardsHtml = nodes
      .map((nd, nIdx) => {
        const c = coords[nIdx];
        const left = Math.round(c.x - nodeW / 2);
        const top = Math.round(c.y - nodeH / 2);
        const accent = nd.accent || "#66fcf1";
        return `
          <div id="node_${sIdx}_${nIdx}" class="node-card"
               style="left:${left}px;top:${top}px;width:${nodeW}px;height:${nodeH}px;border-color:${esc(accent)};box-shadow:0 0 32px ${esc(accent)}26;">
            <div class="node-sub" style="color:${esc(accent)}">${esc(nd.sublabel || `STAGE 0${nIdx + 1}`)}</div>
            <div class="node-lbl">${esc(nd.label || `Stage ${nIdx + 1}`)}</div>
          </div>`;
      })
      .join("\n");

    sceneMarkup += `
      <div id="scene_${sIdx}" class="clip scene-layer" data-start="${start.toFixed(3)}" data-duration="${dur.toFixed(3)}" data-track-index="1">
        <div id="scene_${sIdx}_inner" class="scene-inner">
          <div class="scene-sub-pill" style="top:${isVertical ? 320 : 210}px">${esc(sc.title || spec.title)}</div>
          <svg class="stage-svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">
            ${svgLines}
          </svg>
          ${cardsHtml}
          ${sc.takeaway ? `<div id="takeaway_${sIdx}" class="takeaway-pill" style="bottom:${captions.length ? (isVertical ? 415 : 170) : (isVertical ? 280 : 88)}px">${esc(sc.takeaway)}</div>` : ""}
        </div>
      </div>`;

    // Deterministic GSAP timeline segments (animate children, never .clip display/visibility)
    const fadeInDur = Math.min(0.45, dur * 0.18);
    sceneAnimJs += `
      tl.fromTo("#scene_${sIdx}_inner", { opacity: 0 }, { opacity: 1, duration: ${fadeInDur.toFixed(3)}, ease: "power2.out" }, ${start.toFixed(3)});
    `;
    nodes.forEach((_, nIdx) => {
      const nodeAt = start + Math.min(dur * 0.35, nIdx * 0.25);
      sceneAnimJs += `
        tl.fromTo("#node_${sIdx}_${nIdx}", { opacity: 0, y: 26, scale: 0.94 }, { opacity: 1, y: 0, scale: 1, duration: 0.42, ease: "power3.out" }, ${nodeAt.toFixed(3)});
      `;
    });
    edges.forEach((edge, eIdx) => {
      const a = coords[edge[0]];
      const b = coords[edge[1]];
      if (!a || !b) return;
      const dx = isVertical ? 0 : nodeW * 0.5;
      const dy = isVertical ? nodeH * 0.5 : 0;
      const x1 = a.x + dx;
      const y1 = a.y + dy;
      const x2 = b.x - dx;
      const y2 = b.y - dy;
      const travelStart = start + 0.35 + eIdx * 0.2;
      const travelDur = Math.max(0.6, dur - 0.55 - eIdx * 0.2);
      sceneAnimJs += `
        tl.fromTo("#pkt_${sIdx}_${eIdx}", { attr: { cx: ${x1}, cy: ${y1} } }, { attr: { cx: ${x2}, cy: ${y2} }, duration: ${travelDur.toFixed(3)}, ease: "power1.inOut" }, ${travelStart.toFixed(3)});
      `;
    });
  });

  const captionMarkup = captions
    .map((cap, cIdx) => {
      const st = Number(cap.start || 0);
      const en = Math.max(st + 0.4, Number(cap.end || totalDur));
      const dur = Math.min(totalDur - st, en - st);
      if (dur <= 0) return "";
      return `
        <div id="cap_${cIdx}" class="clip cap-item" data-start="${st.toFixed(3)}" data-duration="${dur.toFixed(3)}" data-track-index="2">
          <div id="cap_${cIdx}_inner" class="cap-box">${esc(cap.text)}</div>
        </div>`;
    })
    .join("\n");

  const captionAnimJs = captions
    .map((cap, cIdx) => {
      const st = Number(cap.start || 0);
      return `tl.fromTo("#cap_${cIdx}_inner", { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: 0.22, ease: "power2.out" }, ${st.toFixed(3)});`;
    })
    .join("\n");

  const audioMarkup = hasAudio
    ? `<audio id="voiceover" class="clip" data-start="0" data-duration="${totalDur.toFixed(3)}" data-track-index="3" src="assets/audio.wav" preload="auto"></audio>`
    : "";

  return `<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=${W}, height=${H}" />
    <script src="assets/gsap.min.js"></script>
    <style>
      :root {
        --bg: #07080c;
        --panel: rgba(15, 21, 31, 0.92);
        --cyan: #66fcf1;
        --ink: #f8fafc;
        --muted: #94a3b8;
        --font-ui: "DejaVu Sans", system-ui, -apple-system, sans-serif;
        --font-mono: "DejaVu Sans Mono", monospace;
      }
      * { margin: 0; padding: 0; box-sizing: border-box; }
      html, body {
        width: ${W}px;
        height: ${H}px;
        overflow: hidden;
        background: var(--bg);
        font-family: var(--font-ui);
        color: var(--ink);
      }
      #root {
        position: relative;
        width: ${W}px;
        height: ${H}px;
        background: radial-gradient(circle at 50% 42%, #0f172a 0%, #07080c 72%);
        overflow: hidden;
      }
      .grid-floor {
        position: absolute;
        inset: 0;
        background-image:
          linear-gradient(to right, rgba(102, 252, 241, 0.06) 1px, transparent 1px),
          linear-gradient(to bottom, rgba(102, 252, 241, 0.06) 1px, transparent 1px);
        background-size: 64px 64px;
        pointer-events: none;
      }
      .hud-header {
        position: absolute;
        top: ${hudTop}px;
        left: ${hudPadX}px;
        right: ${hudPadX}px;
        display: flex;
        flex-direction: column;
        align-items: center;
        text-align: center;
        gap: 12px;
        z-index: 30;
      }
      .hud-badge {
        display: inline-block;
        padding: 8px 22px;
        border-radius: 999px;
        border: 2px solid rgba(102, 252, 241, 0.55);
        background: rgba(14, 34, 42, 0.9);
        color: var(--cyan);
        font-family: var(--font-mono);
        font-size: ${isVertical ? 24 : 20}px;
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
      }
      .hud-title {
        font-size: ${isVertical ? 54 : 52}px;
        font-weight: 800;
        line-height: 1.12;
        letter-spacing: -0.02em;
        color: var(--ink);
        max-width: ${W - hudPadX * 2}px;
      }
      .scene-layer, .scene-inner {
        position: absolute;
        inset: 0;
      }
      .scene-sub-pill {
        position: absolute;
        left: 50%;
        transform: translateX(-50%);
        padding: 8px 24px;
        border-radius: 12px;
        background: rgba(255, 255, 255, 0.05);
        border: 1px solid rgba(255, 255, 255, 0.14);
        font-size: ${isVertical ? 28 : 24}px;
        font-weight: 700;
        color: #cbd5e1;
        white-space: nowrap;
        max-width: ${Math.round(W * 0.8)}px;
        overflow: hidden;
        text-overflow: ellipsis;
        z-index: 20;
      }
      .stage-svg {
        position: absolute;
        inset: 0;
        z-index: 10;
      }
      .node-card {
        position: absolute;
        z-index: 15;
        background: var(--panel);
        border: 3px solid var(--cyan);
        border-radius: 22px;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        padding: 18px 22px;
        text-align: center;
        gap: 10px;
      }
      .node-sub {
        font-family: var(--font-mono);
        font-size: ${isVertical ? 22 : 18}px;
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
      }
      .node-lbl {
        font-size: ${isVertical ? 34 : 30}px;
        font-weight: 800;
        line-height: 1.18;
        color: var(--ink);
        word-break: break-word;
      }
      .takeaway-pill {
        position: absolute;
        left: 50%;
        transform: translateX(-50%);
        max-width: ${Math.round(W * 0.78)}px;
        padding: 14px 28px;
        border-radius: 16px;
        background: rgba(16, 185, 129, 0.14);
        border: 2px solid rgba(16, 185, 129, 0.55);
        color: #d1fae5;
        font-size: ${isVertical ? 28 : 24}px;
        font-weight: 700;
        text-align: center;
        z-index: 25;
      }
      .caption-host {
        position: absolute;
        left: 0;
        right: 0;
        bottom: ${bottomZoneBottom}px;
        display: flex;
        justify-content: center;
        pointer-events: none;
        z-index: 40;
      }
      .cap-item {
        display: flex;
        justify-content: center;
        width: 100%;
      }
      .cap-box {
        max-width: ${Math.round(W * 0.78)}px;
        padding: 14px 28px;
        border-radius: 14px;
        background: rgba(7, 8, 12, 0.88);
        border: 1px solid rgba(255, 255, 255, 0.18);
        color: #ffffff;
        font-size: ${isVertical ? 30 : 25}px;
        font-weight: 700;
        line-height: 1.3;
        text-align: center;
      }
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="${totalDur.toFixed(3)}" data-width="${W}" data-height="${H}" data-fps="${fps}">
      <div class="grid-floor"></div>

      <header id="hud_top" class="clip hud-header" data-start="0" data-duration="${totalDur.toFixed(3)}" data-track-index="0">
        <div id="hud_badge" class="hud-badge">${esc(spec.badge)}</div>
        <h1 id="hud_title" class="hud-title">${esc(spec.title)}</h1>
      </header>

      <div id="scenes_host" data-track-kind="graphics">
        ${sceneMarkup}
      </div>

      <div id="captions_host" class="caption-host" data-track-kind="captions">
        ${captionMarkup}
      </div>

      ${audioMarkup}
    </div>
    <script>
      window.__timelines = window.__timelines || {};
      const tl = gsap.timeline({ paused: true });
      tl.fromTo("#hud_top", { opacity: 0, y: -12 }, { opacity: 1, y: 0, duration: 0.35, ease: "power3.out" }, 0);
      ${sceneAnimJs}
      ${captionAnimJs}
      window.__timelines["main"] = tl;
      tl.seek(0);
    </script>
  </body>
</html>
`;
}

function main() {
  const { input, projectDir } = parseArgs(process.argv.slice(2));
  const spec = JSON.parse(fs.readFileSync(input, "utf-8"));

  fs.mkdirSync(projectDir, { recursive: true });
  const assetsDir = path.join(projectDir, "assets");
  fs.mkdirSync(assetsDir, { recursive: true });

  const gsapSrc = path.join(__dirname, "node_modules", "gsap", "dist", "gsap.min.js");
  if (!fs.existsSync(gsapSrc)) {
    throw new Error(`Bundled GSAP missing at ${gsapSrc}`);
  }
  fs.copyFileSync(gsapSrc, path.join(assetsDir, "gsap.min.js"));

  let hasAudio = false;
  if (spec.audioPath && fs.existsSync(spec.audioPath)) {
    fs.copyFileSync(spec.audioPath, path.join(assetsDir, "audio.wav"));
    hasAudio = true;
  }

  const W = Number(spec.width) || 1920;
  const H = Number(spec.height) || 1080;
  const fps = Number(spec.fps) || 30;
  const totalDur = Math.max(1.5, Number(spec.durationSec) || 6.0);

  fs.writeFileSync(
    path.join(projectDir, "hyperframes.json"),
    JSON.stringify({ width: W, height: H, fps, duration: totalDur }, null, 2),
  );
  fs.writeFileSync(path.join(projectDir, "index.html"), buildHtml(spec, hasAudio));
}

main();
