#!/usr/bin/env node
/**
 * Builds a deterministic, ByteByteGo-style 2D vector HyperFrames HTML composition
 * strictly from a normalized CraftStudio scene JSON payload (ZERO hardcoded domain text).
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

function clip(str, maxLen = 40) {
  const s = String(str ?? "").replace(/\s+/g, " ").trim();
  return s.length > maxLen ? s.slice(0, maxLen - 1).trimEnd() + "…" : s;
}

function itemsFor(sc, count = 4) {
  const out = [];
  const rawKps = Array.isArray(sc.keyPoints) ? sc.keyPoints : [];
  for (const kp of rawKps) {
    const clean = clip(kp, 38);
    if (clean && !out.includes(clean)) out.push(clean);
  }
  const nodes = Array.isArray(sc.nodes) ? sc.nodes : [];
  for (const nd of nodes) {
    const clean = clip(nd?.label, 30);
    if (clean && !out.includes(clean)) out.push(clean);
  }
  if (out.length === 0) out.push(clip(sc.title || "Core Concept", 32));
  const padded = [];
  for (let i = 0; i < count; i += 1) {
    if (i < out.length) padded.push(out[i]);
    else padded.push(`Stage ${i + 1}`);
  }
  return padded;
}

/* ── Reusable ByteByteGo-Style Isometric & Flat Vector SVGs ── */

function bgWaveSvg(W, H) {
  return `<svg class="bg-wave" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" fill="none">
    <path d="M0,${Math.round(H * 0.72)} C${Math.round(W * 0.22)},${Math.round(H * 0.56)} ${Math.round(W * 0.38)},${Math.round(H * 0.94)} ${Math.round(W * 0.65)},${Math.round(H * 0.80)} C${Math.round(W * 0.82)},${Math.round(H * 0.71)} ${Math.round(W * 0.92)},${Math.round(H * 0.88)} ${W},${Math.round(H * 0.78)} L${W},${H} L0,${H} Z" fill="#292929" fill-opacity="0.72"/>
    <path d="M${Math.round(W * 0.62)},0 C${Math.round(W * 0.76)},${Math.round(H * 0.14)} ${Math.round(W * 0.84)},${Math.round(H * 0.04)} ${W},${Math.round(H * 0.22)} L${W},0 Z" fill="#272727" fill-opacity="0.62"/>
  </svg>`;
}

function serverStackSvg(w = 96, h = 112, stroke = "#93b5d1") {
  return `<svg width="${w}" height="${h}" viewBox="0 0 96 112" fill="none">
    <polygon points="48,6 88,24 48,42 8,24" fill="#2b2f33" stroke="${stroke}" stroke-width="3" stroke-linejoin="round"/>
    <path d="M8,24 L8,42 L48,60 L88,42 L88,24" fill="#262a2e" stroke="${stroke}" stroke-width="3" stroke-linejoin="round"/>
    <line x1="48" y1="42" x2="48" y2="60" stroke="${stroke}" stroke-width="2.5"/>
    <path d="M8,46 L8,64 L48,82 L88,64 L88,46" fill="#262a2e" stroke="${stroke}" stroke-width="3" stroke-linejoin="round"/>
    <line x1="48" y1="64" x2="48" y2="82" stroke="${stroke}" stroke-width="2.5"/>
    <path d="M8,68 L8,86 L48,104 L88,86 L88,68" fill="#262a2e" stroke="${stroke}" stroke-width="3" stroke-linejoin="round"/>
    <line x1="48" y1="86" x2="48" y2="104" stroke="${stroke}" stroke-width="2.5"/>
  </svg>`;
}

function brokerSvg(w = 108, h = 128, stroke = "#e6c24c") {
  return `<svg width="${w}" height="${h}" viewBox="0 0 112 132" fill="none">
    <path d="M22,22 L56,8 L90,22 L90,104 L56,122 L22,104 Z" fill="#2a2923" stroke="${stroke}" stroke-width="3.5" stroke-linejoin="round"/>
    <line x1="56" y1="8" x2="56" y2="122" stroke="${stroke}" stroke-width="2.5" stroke-opacity="0.7"/>
    <ellipse cx="56" cy="56" rx="14" ry="18" fill="#212121" stroke="${stroke}" stroke-width="3"/>
    <circle cx="56" cy="56" r="5" fill="${stroke}"/>
    <line x1="34" y1="90" x2="46" y2="96" stroke="${stroke}" stroke-width="3" stroke-linecap="round"/>
    <line x1="66" y1="96" x2="78" y2="90" stroke="${stroke}" stroke-width="3" stroke-linecap="round"/>
  </svg>`;
}

function networkHubSvg(size = 132, color = "#16a085") {
  return `<svg width="${size}" height="${size}" viewBox="0 0 132 132" fill="none">
    <line x1="66" y1="66" x2="28" y2="30" stroke="${color}" stroke-width="5" stroke-linecap="round"/>
    <line x1="66" y1="66" x2="104" y2="30" stroke="${color}" stroke-width="5" stroke-linecap="round"/>
    <line x1="66" y1="66" x2="104" y2="102" stroke="${color}" stroke-width="5" stroke-linecap="round"/>
    <line x1="66" y1="66" x2="28" y2="102" stroke="${color}" stroke-width="5" stroke-linecap="round"/>
    <circle cx="28" cy="30" r="11" fill="#212121" stroke="#93b5d1" stroke-width="4.5"/>
    <circle cx="104" cy="30" r="11" fill="#212121" stroke="#e6c24c" stroke-width="4.5"/>
    <circle cx="104" cy="102" r="11" fill="#212121" stroke="#6da35c" stroke-width="4.5"/>
    <circle cx="28" cy="102" r="11" fill="#212121" stroke="#93b5d1" stroke-width="4.5"/>
    <circle cx="66" cy="66" r="24" fill="#262a2e" stroke="${color}" stroke-width="6"/>
    <circle cx="66" cy="66" r="8" fill="${color}"/>
  </svg>`;
}

function envelopeSvg(w = 52, h = 38, stroke = "#d1d5db") {
  return `<svg width="${w}" height="${h}" viewBox="0 0 52 38" fill="none">
    <rect x="2" y="2" width="48" height="34" rx="5" fill="#25282c" stroke="${stroke}" stroke-width="3"/>
    <polyline points="4,5 26,22 48,5" fill="none" stroke="${stroke}" stroke-width="3" stroke-linejoin="round"/>
  </svg>`;
}

function databaseSvg(w = 88, h = 104, stroke = "#93b5d1") {
  return `<svg width="${w}" height="${h}" viewBox="0 0 88 104" fill="none">
    <ellipse cx="44" cy="20" rx="34" ry="12" fill="#2a2e33" stroke="${stroke}" stroke-width="3"/>
    <path d="M10,20 L10,82 C10,89 25,94 44,94 C63,94 78,89 78,82 L78,20" fill="#262a2e" stroke="${stroke}" stroke-width="3"/>
    <path d="M10,42 C10,49 25,54 44,54 C63,54 78,49 78,42" fill="none" stroke="${stroke}" stroke-width="2.5"/>
    <path d="M10,62 C10,69 25,74 44,74 C63,74 78,69 78,62" fill="none" stroke="${stroke}" stroke-width="2.5"/>
  </svg>`;
}

function cpuChipSvg(size = 86) {
  const pins = [22, 34, 46, 58, 70]
    .map(
      (p) => `
      <line x1="${p}" y1="6" x2="${p}" y2="18" stroke="#cbd5e1" stroke-width="3" stroke-linecap="round"/>
      <line x1="${p}" y1="74" x2="${p}" y2="86" stroke="#cbd5e1" stroke-width="3" stroke-linecap="round"/>
      <line x1="6" y1="${p}" x2="18" y2="${p}" stroke="#cbd5e1" stroke-width="3" stroke-linecap="round"/>
      <line x1="74" y1="${p}" x2="86" y2="${p}" stroke="#cbd5e1" stroke-width="3" stroke-linecap="round"/>`
    )
    .join("");
  return `<svg width="${size}" height="${size}" viewBox="0 0 92 92" fill="none">
    ${pins}
    <rect x="18" y="18" width="56" height="56" rx="8" fill="#2a2e33" stroke="#cbd5e1" stroke-width="3"/>
    <rect x="30" y="30" width="32" height="32" rx="4" fill="#212121" stroke="#93b5d1" stroke-width="2.5"/>
  </svg>`;
}

function consumerIconSvg(size = 64, stroke = "#e6c24c") {
  return `<svg width="${size}" height="${size}" viewBox="0 0 64 64" fill="none">
    <circle cx="32" cy="20" r="11" fill="#2b2922" stroke="${stroke}" stroke-width="3"/>
    <path d="M12,56 C12,41 20,34 32,34 C44,34 52,41 52,56" fill="#2b2922" stroke="${stroke}" stroke-width="3" stroke-linecap="round"/>
  </svg>`;
}

function miniChartWindowSvg(w = 176, h = 106, stroke = "#93b5d1") {
  return `<svg width="${w}" height="${h}" viewBox="0 0 176 106" fill="none">
    <rect x="3" y="3" width="170" height="100" rx="8" fill="#27292d" stroke="${stroke}" stroke-width="2.5"/>
    <line x1="3" y1="24" x2="173" y2="24" stroke="${stroke}" stroke-width="2"/>
    <circle cx="16" cy="13.5" r="3" fill="${stroke}"/>
    <circle cx="28" cy="13.5" r="3" fill="${stroke}"/>
    <circle cx="40" cy="13.5" r="3" fill="${stroke}"/>
    <polyline points="14,72 42,52 68,60 96,34 128,44 156,22" fill="none" stroke="${stroke}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="42" cy="52" r="3.5" fill="#16a085"/>
    <circle cx="96" cy="34" r="3.5" fill="#16a085"/>
    <circle cx="156" cy="22" r="3.5" fill="#16a085"/>
  </svg>`;
}

function docIconSvg(w = 46, h = 54, stroke = "#e6c24c", tag = "LOG") {
  return `<svg width="${w}" height="${h}" viewBox="0 0 46 54" fill="none">
    <path d="M6,4 L30,4 L40,14 L40,50 L6,50 Z" fill="#26292e" stroke="${stroke}" stroke-width="2.5" stroke-linejoin="round"/>
    <polyline points="30,4 30,14 40,14" fill="none" stroke="${stroke}" stroke-width="2.5"/>
    <text x="23" y="37" text-anchor="middle" fill="${stroke}" font-size="10" font-weight="800" font-family="sans-serif">${esc(tag)}</text>
  </svg>`;
}

/* ── 9 Data-Driven ByteByteGo Scene Archetypes ── */

function renderSceneMarkup(sc, sIdx, spec, W, H, isVertical) {
  const arch = sc.archetype || "concept_pill_flow";
  const title = clip(sc.title || spec.title || "Concept", 48);
  const kps = itemsFor(sc, 6);
  const nodes = Array.isArray(sc.nodes) && sc.nodes.length ? sc.nodes : [
    { label: kps[0], sublabel: "STEP 01" },
    { label: kps[1], sublabel: "STEP 02" },
    { label: kps[2], sublabel: "STEP 03" },
  ];
  const stageTop = isVertical ? 260 : 0;
  const stageH = isVertical ? 1280 : H;
  const cx = Math.round(W / 2);
  const cy = Math.round(stageTop + stageH / 2);
  const pfx = `s${sIdx}`;

  // Reusable clean scene title band inside the canvas (subtle ByteByteGo pill, never a persistent chrome header)
  const heading = (txt, y, bg = "#16a085") =>
    `<div id="${pfx}_hdr" class="abs anim-el" style="left:0;right:0;top:${y}px;display:flex;justify-content:center;">
      <div class="scene-pill-title" style="background:${bg};max-width:${Math.round(W * 0.84)}px;">${esc(clip(txt, 50))}</div>
    </div>`;

  if (arch === "intro_hero") {
    const pills = kps.slice(0, 3);
    const pillTop = isVertical ? cy + 165 : 742;
    return `
      <div class="abs anim-el" id="${pfx}_hub" style="left:${cx - 110}px;top:${isVertical ? cy - 280 : 185}px;width:220px;display:flex;justify-content:center;">
        ${networkHubSvg(isVertical ? 180 : 196, "#16a085")}
      </div>
      <div class="abs anim-el" id="${pfx}_main" style="left:${Math.round(W * 0.08)}px;right:${Math.round(W * 0.08)}px;top:${isVertical ? cy - 45 : 425}px;text-align:center;">
        <div style="font-size:${isVertical ? 66 : 82}px;font-weight:800;letter-spacing:-0.02em;color:#f3f4f6;line-height:1.12;">${esc(clip(spec.title || title, 42))}</div>
        <div style="font-size:${isVertical ? 30 : 34}px;font-weight:600;color:#93b5d1;margin-top:22px;">${esc(clip(title !== spec.title ? title : (sc.subtitle || "Architecture Breakdown"), 46))}</div>
      </div>
      <div class="abs" style="left:${Math.round(W * 0.08)}px;right:${Math.round(W * 0.08)}px;top:${pillTop}px;display:flex;justify-content:center;flex-wrap:wrap;gap:20px;">
        ${pills.map((p, i) => `<div id="${pfx}_p${i}" class="anim-el pill" style="background:${["#16a085", "#6da35c", "#333333"][i % 3]};border:2px solid ${["#16a085", "#6da35c", "#e6c24c"][i % 3]};padding:16px 32px;font-size:${isVertical ? 24 : 26}px;">${esc(clip(p, 28))}</div>`).join("")}
      </div>`;
  }

  if (arch === "cluster_hub") {
    const spokeNodes = kps.slice(0, 4);
    if (isVertical) {
      return `
        ${heading(title, stageTop + 70, "#16a085")}
        <div id="${pfx}_center" class="abs anim-el" style="left:${cx - 120}px;top:${cy - 120}px;width:240px;height:240px;border-radius:36px;background:#2b2f33;border:4px solid #16a085;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;">
          ${networkHubSvg(118, "#16a085")}
          <div style="font-size:24px;font-weight:800;color:#f3f4f6;text-align:center;padding:0 12px;">${esc(clip(nodes[0]?.label || title, 20))}</div>
        </div>
        <div class="abs" style="left:90px;right:90px;top:${stageTop + 210}px;display:grid;grid-template-columns:1fr 1fr;gap:26px;">
          ${spokeNodes.slice(0, 2).map((lbl, i) => `
            <div id="${pfx}_n${i}" class="anim-el vec-card" style="padding:26px 20px;border-color:${i === 0 ? "#93b5d1" : "#e6c24c"};">
              ${i === 0 ? serverStackSvg(72, 84, "#93b5d1") : brokerSvg(72, 84, "#e6c24c")}
              <div class="node-label" style="font-size:24px;">${esc(clip(lbl, 22))}</div>
            </div>`).join("")}
        </div>
        <div class="abs" style="left:90px;right:90px;top:${cy + 205}px;display:grid;grid-template-columns:1fr 1fr;gap:26px;">
          ${spokeNodes.slice(2, 4).map((lbl, i) => `
            <div id="${pfx}_n${i + 2}" class="anim-el vec-card" style="padding:26px 20px;border-color:${i === 0 ? "#6da35c" : "#93b5d1"};">
              ${i === 0 ? databaseSvg(66, 78, "#6da35c") : consumerIconSvg(68, "#93b5d1")}
              <div class="node-label" style="font-size:24px;">${esc(clip(lbl, 22))}</div>
            </div>`).join("")}
        </div>`;
    }
    const leftPositions = [210, 210];
    const rightPositions = [1390, 1390];
    const yPositions = [295, 650];
    const centerLeft = cx - 155;
    const centerTop = 415;
    return `
      ${heading(title, 78, "#16a085")}
      <svg class="abs" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="inset:0;pointer-events:none;">
        <line x1="530" y1="395" x2="${centerLeft}" y2="${centerTop + 110}" stroke="#93b5d1" stroke-width="4" stroke-dasharray="10 8"/>
        <line x1="530" y1="750" x2="${centerLeft}" y2="${centerTop + 170}" stroke="#6da35c" stroke-width="4" stroke-dasharray="10 8"/>
        <line x1="${centerLeft + 310}" y1="${centerTop + 110}" x2="1390" y2="395" stroke="#e6c24c" stroke-width="4" stroke-dasharray="10 8"/>
        <line x1="${centerLeft + 310}" y1="${centerTop + 170}" x2="1390" y2="750" stroke="#93b5d1" stroke-width="4" stroke-dasharray="10 8"/>
      </svg>
      <div id="${pfx}_center" class="abs anim-el vec-card" style="left:${centerLeft}px;top:${centerTop}px;width:310px;height:285px;border-width:4px;border-color:#16a085;background:#2a2e30;">
        ${networkHubSvg(138, "#16a085")}
        <div class="node-label" style="font-size:28px;color:#fff;">${esc(clip(nodes[1]?.label || title, 20))}</div>
      </div>
      ${spokeNodes.map((lbl, i) => {
        const isRight = i >= 2;
        const x = isRight ? rightPositions[i - 2] : leftPositions[i];
        const y = yPositions[i % 2];
        const cols = ["#93b5d1", "#6da35c", "#e6c24c", "#93b5d1"];
        const icons = [serverStackSvg(78, 92, "#93b5d1"), databaseSvg(72, 86, "#6da35c"), brokerSvg(76, 90, "#e6c24c"), consumerIconSvg(70, "#93b5d1")];
        return `
          <div id="${pfx}_n${i}" class="abs anim-el vec-card" style="left:${x}px;top:${y}px;width:320px;height:205px;border-color:${cols[i]};">
            ${icons[i]}
            <div class="node-label" style="font-size:23px;">${esc(clip(lbl, 24))}</div>
          </div>`;
      }).join("")}`;
  }

  if (arch === "roadmap") {
    const cards = kps.slice(0, isVertical ? 4 : 6);
    const cols = isVertical ? 1 : 3;
    const cardW = isVertical ? 840 : 495;
    const cardH = isVertical ? 205 : 290;
    const gapX = 52;
    const gapY = isVertical ? 34 : 52;
    const totalW = cols * cardW + (cols - 1) * gapX;
    const startX = Math.round((W - totalW) / 2);
    const startY = isVertical ? stageTop + 195 : 245;
    const colors = ["#16a085", "#6da35c", "#e6c24c", "#93b5d1", "#e06d6d", "#16a085"];
    const icons = [serverStackSvg(62, 74, "#93b5d1"), brokerSvg(62, 74, "#e6c24c"), databaseSvg(60, 72, "#6da35c"), cpuChipSvg(64), miniChartWindowSvg(114, 70, "#93b5d1"), docIconSvg(48, 58, "#e6c24c", "DOC")];
    return `
      ${heading(title, isVertical ? stageTop + 60 : 88, "#16a085")}
      ${cards.map((lbl, i) => {
        const col = i % cols;
        const row = Math.floor(i / cols);
        const x = startX + col * (cardW + gapX);
        const y = startY + row * (cardH + gapY);
        const c = colors[i % colors.length];
        return `
          <div id="${pfx}_c${i}" class="abs anim-el rm-card" style="left:${x}px;top:${y}px;width:${cardW}px;height:${cardH}px;">
            <div class="rm-header">
              <div class="rm-num" style="background:${c};">${i + 1}</div>
              <div class="rm-pill" style="background:${c};color:${c === "#e6c24c" ? "#1f2937" : "#ffffff"};">${esc(clip(lbl, 26))}</div>
            </div>
            <div class="rm-body" style="height:${cardH - 72}px;border-color:${c}66;display:flex;align-items:center;justify-content:center;gap:24px;padding:0 24px;">
              ${icons[i % icons.length]}
              ${isVertical ? `<div style="font-size:26px;font-weight:600;color:#e5e7eb;flex:1;">${esc(clip(sc.subtitle || lbl, 36))}</div>` : ""}
            </div>
          </div>`;
      }).join("")}`;
  }

  if (arch === "stacked_anatomy") {
    const layers = kps.slice(0, 4);
    const boxW = isVertical ? 840 : 940;
    const boxH = isVertical ? 148 : 132;
    const gap = isVertical ? 28 : 26;
    const startY = isVertical ? stageTop + 260 : 285;
    const leftX = Math.round((W - boxW) / 2);
    const colors = ["#93b5d1", "#e6c24c", "#16a085", "#6da35c"];
    const tags = ["HEADER", "KEY", "PAYLOAD", "META"];
    return `
      ${heading(title, isVertical ? stageTop + 70 : 92, "#16a085")}
      <div id="${pfx}_env" class="abs anim-el" style="left:${cx - 46}px;top:${isVertical ? stageTop + 170 : 185}px;">${envelopeSvg(92, 66, "#e6c24c")}</div>
      ${layers.map((lbl, i) => `
        <div id="${pfx}_l${i}" class="abs anim-el" style="left:${leftX}px;top:${startY + i * (boxH + gap)}px;width:${boxW}px;height:${boxH}px;border-radius:20px;background:#2b2e33;border:3.5px solid ${colors[i % 4]};display:flex;align-items:center;padding:0 36px;gap:28px;">
          <div style="min-width:142px;padding:12px 18px;border-radius:999px;background:${colors[i % 4]};color:#1f2937;font-size:21px;font-weight:800;text-align:center;">${tags[i % 4]}</div>
          <div style="font-size:${isVertical ? 30 : 32}px;font-weight:700;color:#f3f4f6;">${esc(clip(lbl, 34))}</div>
        </div>`).join("")}`;
  }

  if (arch === "partition_grid") {
    const laneCount = 3;
    const laneW = isVertical ? 840 : 1180;
    const laneH = isVertical ? 175 : 158;
    const laneX = Math.round((W - laneW) / 2);
    const startY = isVertical ? stageTop + 260 : 285;
    const gapY = isVertical ? 54 : 52;
    const laneColors = ["#16a085", "#e6c24c", "#6da35c"];
    const laneLabels = kps.slice(0, laneCount);
    return `
      ${heading(title, isVertical ? stageTop + 70 : 92, "#16a085")}
      ${laneLabels.map((lbl, i) => {
        const y = startY + i * (laneH + gapY);
        const col = laneColors[i % 3];
        const cellCount = isVertical ? 4 : 6;
        return `
          <div id="${pfx}_ln${i}" class="abs anim-el" style="left:${laneX}px;top:${y}px;width:${laneW}px;height:${laneH}px;border-radius:20px;background:#2b2e33;border:3px solid ${col};display:flex;align-items:center;padding:0 28px;gap:20px;">
            <div style="width:${isVertical ? 235 : 300}px;font-size:${isVertical ? 24 : 26}px;font-weight:800;color:${col};line-height:1.25;">${esc(clip(lbl, 24))}</div>
            <div style="flex:1;display:flex;gap:14px;align-items:center;">
              ${Array.from({ length: cellCount }).map((_, cIdx) => `
                <div style="flex:1;height:${laneH - 54}px;border-radius:12px;background:#212121;border:2.5px solid ${col}88;display:flex;align-items:center;justify-content:center;font-size:24px;font-weight:800;color:#e5e7eb;">${cIdx}</div>`).join("")}
            </div>
          </div>`;
      }).join("")}`;
  }

  if (arch === "offset_timeline") {
    const steps = kps.slice(0, isVertical ? 4 : 5);
    const barW = isVertical ? 840 : 1460;
    const barX = Math.round((W - barW) / 2);
    const barY = isVertical ? cy - 20 : 480;
    const count = steps.length;
    if (isVertical) {
      return `
        ${heading(title, stageTop + 70, "#16a085")}
        <div class="abs" style="left:${cx - 4}px;top:${stageTop + 260}px;width:8px;height:780px;background:#3a3e44;border-radius:4px;"></div>
        ${steps.map((lbl, i) => {
          const y = stageTop + 275 + i * 205;
          const col = i === Math.floor(count / 2) ? "#e6c24c" : "#16a085";
          return `
            <div id="${pfx}_t${i}" class="abs anim-el" style="left:110px;right:110px;top:${y}px;display:flex;align-items:center;gap:28px;background:#2b2e33;border:3px solid ${col};border-radius:18px;padding:24px 28px;">
              <div style="width:62px;height:62px;border-radius:50%;background:${col};color:#1f2937;font-size:26px;font-weight:800;display:flex;align-items:center;justify-content:center;flex-shrink:0;">${i}</div>
              <div style="font-size:28px;font-weight:700;color:#f3f4f6;">${esc(clip(lbl, 34))}</div>
            </div>`;
        }).join("")}`;
    }
    const cellW = Math.floor((barW - (count - 1) * 26) / count);
    return `
      ${heading(title, 96, "#16a085")}
      <div class="abs" style="left:${barX}px;top:${barY + 84}px;width:${barW}px;height:8px;background:#3a3e44;border-radius:4px;"></div>
      ${steps.map((lbl, i) => {
        const x = barX + i * (cellW + 26);
        const isActive = i === Math.min(count - 1, 2);
        const col = isActive ? "#e6c24c" : (i < 2 ? "#6da35c" : "#93b5d1");
        return `
          <div id="${pfx}_t${i}" class="abs anim-el" style="left:${x}px;top:${barY - 50}px;width:${cellW}px;display:flex;flex-direction:column;align-items:center;gap:22px;">
            <div style="width:${cellW}px;height:150px;border-radius:20px;background:${isActive ? "#312e21" : "#2b2e33"};border:4px solid ${col};display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;padding:12px;">
              <div style="font-size:22px;font-weight:800;color:${col};">#${i}</div>
              <div style="font-size:22px;font-weight:700;color:#f3f4f6;text-align:center;line-height:1.25;">${esc(clip(lbl, 22))}</div>
            </div>
            ${isActive ? `<div style="padding:10px 22px;border-radius:999px;background:#e6c24c;color:#1f2937;font-size:20px;font-weight:800;">CURSOR</div>` : `<div style="height:42px;"></div>`}
          </div>`;
      }).join("")}
      <div id="${pfx}_note" class="abs anim-el" style="left:0;right:0;top:760px;display:flex;justify-content:center;">
        <div style="background:#333333;border:2px solid #93b5d166;border-radius:16px;padding:20px 38px;font-size:26px;font-weight:600;color:#e5e7eb;max-width:1300px;text-align:center;">
          ${esc(clip(sc.takeaway || title, 72))}
        </div>
      </div>`;
  }

  if (arch === "comparison_split") {
    const leftTitle = kps[0] || "Before";
    const rightTitle = kps[1] || "After";
    const leftSub = kps[2] || (nodes[0]?.label || "Single Path");
    const rightSub = kps[3] || (nodes[2]?.label || "Scaled Path");
    if (isVertical) {
      return `
        ${heading(title, stageTop + 70, "#16a085")}
        <div id="${pfx}_left" class="abs anim-el vec-card" style="left:110px;right:110px;top:${stageTop + 260}px;height:380px;border-color:#e06d6d;background:#2d2525;gap:20px;">
          <div class="pill" style="background:#e06d6d;padding:10px 28px;font-size:24px;">${esc(clip(leftTitle, 24))}</div>
          ${serverStackSvg(104, 120, "#e06d6d")}
          <div style="font-size:28px;font-weight:700;color:#f3f4f6;text-align:center;padding:0 24px;">${esc(clip(leftSub, 34))}</div>
        </div>
        <div id="${pfx}_right" class="abs anim-el vec-card" style="left:110px;right:110px;top:${stageTop + 700}px;height:380px;border-color:#6da35c;background:#242e25;gap:20px;">
          <div class="pill" style="background:#6da35c;padding:10px 28px;font-size:24px;">${esc(clip(rightTitle, 24))}</div>
          ${brokerSvg(104, 120, "#6da35c")}
          <div style="font-size:28px;font-weight:700;color:#f3f4f6;text-align:center;padding:0 24px;">${esc(clip(rightSub, 34))}</div>
        </div>`;
    }
    return `
      ${heading(title, 96, "#16a085")}
      <div id="${pfx}_left" class="abs anim-el vec-card" style="left:180px;top:250px;width:690px;height:620px;border-width:4px;border-color:#e06d6d;background:#2c2525;gap:34px;padding:42px;">
        <div class="pill" style="background:#e06d6d;padding:14px 36px;font-size:28px;">${esc(clip(leftTitle, 26))}</div>
        ${serverStackSvg(160, 185, "#e06d6d")}
        <div style="font-size:32px;font-weight:700;color:#f3f4f6;text-align:center;line-height:1.35;">${esc(clip(leftSub, 40))}</div>
      </div>
      <div id="${pfx}_vs" class="abs anim-el" style="left:${cx - 48}px;top:510px;width:96px;height:96px;border-radius:50%;background:#333333;border:4px solid #e6c24c;display:flex;align-items:center;justify-content:center;font-size:30px;font-weight:800;color:#e6c24c;">VS</div>
      <div id="${pfx}_right" class="abs anim-el vec-card" style="left:1050px;top:250px;width:690px;height:620px;border-width:4px;border-color:#6da35c;background:#242e25;gap:34px;padding:42px;">
        <div class="pill" style="background:#6da35c;padding:14px 36px;font-size:28px;">${esc(clip(rightTitle, 26))}</div>
        ${brokerSvg(160, 185, "#6da35c")}
        <div style="font-size:32px;font-weight:700;color:#f3f4f6;text-align:center;line-height:1.35;">${esc(clip(rightSub, 40))}</div>
      </div>`;
  }

  if (arch === "outro_summary") {
    const cards = kps.slice(0, 4);
    const cols = isVertical ? 1 : 2;
    const cardW = isVertical ? 840 : 680;
    const cardH = isVertical ? 175 : 230;
    const gapX = 56;
    const gapY = isVertical ? 32 : 46;
    const startX = Math.round((W - (cols * cardW + (cols - 1) * gapX)) / 2);
    const startY = isVertical ? stageTop + 260 : 285;
    const colors = ["#16a085", "#e6c24c", "#6da35c", "#93b5d1"];
    return `
      ${heading(title || "Key Takeaways", isVertical ? stageTop + 70 : 96, "#6da35c")}
      ${cards.map((lbl, i) => {
        const col = i % cols;
        const row = Math.floor(i / cols);
        const x = startX + col * (cardW + gapX);
        const y = startY + row * (cardH + gapY);
        const c = colors[i % 4];
        return `
          <div id="${pfx}_o${i}" class="abs anim-el" style="left:${x}px;top:${y}px;width:${cardW}px;height:${cardH}px;border-radius:24px;background:#2b2e33;border:4px solid ${c};display:flex;align-items:center;padding:0 38px;gap:28px;">
            <div style="width:68px;height:68px;border-radius:50%;background:${c};color:#1f2937;font-size:34px;font-weight:900;display:flex;align-items:center;justify-content:center;flex-shrink:0;">✓</div>
            <div style="font-size:${isVertical ? 30 : 32}px;font-weight:700;color:#f3f4f6;line-height:1.25;">${esc(clip(lbl, 34))}</div>
          </div>`;
      }).join("")}`;
  }

  // Default: "concept_pill_flow" (clean horizontal/vertical 3-stage ByteByteGo vector diagram)
  const flowNodes = nodes.slice(0, 3);
  const colors = ["#93b5d1", "#e6c24c", "#6da35c"];
  const icons = [serverStackSvg(104, 120, "#93b5d1"), brokerSvg(104, 120, "#e6c24c"), consumerIconSvg(88, "#6da35c")];
  if (isVertical) {
    const cardW = 760;
    const cardH = 225;
    const x = Math.round((W - cardW) / 2);
    const startY = stageTop + 235;
    const gapY = 95;
    return `
      ${heading(title, stageTop + 70, "#16a085")}
      ${flowNodes.map((nd, i) => {
        const y = startY + i * (cardH + gapY);
        const col = colors[i % 3];
        return `
          <div id="${pfx}_f${i}" class="abs anim-el vec-card" style="left:${x}px;top:${y}px;width:${cardW}px;height:${cardH}px;flex-direction:row;gap:28px;padding:0 38px;border-color:${col};">
            ${icons[i % 3]}
            <div style="flex:1;">
              <div style="font-size:20px;font-weight:800;color:${col};letter-spacing:0.06em;">${esc(nd.sublabel || `STAGE 0${i + 1}`)}</div>
              <div style="font-size:32px;font-weight:700;color:#f3f4f6;margin-top:8px;">${esc(clip(nd.label, 28))}</div>
            </div>
          </div>
          ${i < flowNodes.length - 1 ? `<div class="abs anim-el" style="left:${cx - 24}px;top:${y + cardH + 22}px;font-size:48px;color:#16a085;font-weight:800;">↓</div>` : ""}`;
      }).join("")}`;
  }

  const cardW = 420;
  const cardH = 345;
  const gap = 140;
  const totalW = flowNodes.length * cardW + Math.max(0, flowNodes.length - 1) * gap;
  const startX = Math.round((W - totalW) / 2);
  const cardY = 345;
  return `
    ${heading(title, 96, "#16a085")}
    <svg class="abs" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="inset:0;pointer-events:none;">
      ${flowNodes.slice(0, -1).map((_, i) => {
        const x1 = startX + i * (cardW + gap) + cardW + 8;
        const x2 = x1 + gap - 16;
        const ym = cardY + Math.round(cardH / 2);
        return `
          <line x1="${x1}" y1="${ym}" x2="${x2}" y2="${ym}" stroke="#16a085" stroke-width="6" stroke-linecap="round"/>
          <polygon points="${x2},${ym} ${x2 - 22},${ym - 14} ${x2 - 22},${ym + 14}" fill="#16a085"/>`;
      }).join("")}
    </svg>
    ${flowNodes.map((nd, i) => {
      const x = startX + i * (cardW + gap);
      const col = colors[i % 3];
      return `
        <div id="${pfx}_f${i}" class="abs anim-el vec-card" style="left:${x}px;top:${cardY}px;width:${cardW}px;height:${cardH}px;border-width:4px;border-color:${col};gap:18px;padding:30px;">
          ${icons[i % 3]}
          <div style="font-size:20px;font-weight:800;color:${col};letter-spacing:0.06em;">${esc(nd.sublabel || `STAGE 0${i + 1}`)}</div>
          <div class="node-label" style="font-size:28px;color:#f3f4f6;">${esc(clip(nd.label, 24))}</div>
        </div>`;
    }).join("")}
    ${sc.takeaway ? `<div id="${pfx}_tk" class="abs anim-el" style="left:0;right:0;top:765px;display:flex;justify-content:center;"><div style="background:#333333;border:2px solid #16a08577;border-radius:16px;padding:18px 36px;font-size:25px;font-weight:600;color:#e5e7eb;max-width:1360px;text-align:center;">${esc(clip(sc.takeaway, 72))}</div></div>` : ""}`;
}

function buildHtml(spec, hasAudio, hasLogo) {
  const W = Number(spec.width) || 1920;
  const H = Number(spec.height) || 1080;
  const isVertical = H > W;
  const fps = Number(spec.fps) || 30;
  const totalDur = Math.max(1.5, Number(spec.durationSec) || 6.0);
  const scenes = Array.isArray(spec.scenes) && spec.scenes.length ? spec.scenes : [];
  const captions = Array.isArray(spec.captions) ? spec.captions : [];
  const showHud = Boolean(spec.showHud);
  const showCaptions = Boolean(spec.showCaptions);

  let sceneMarkup = "";
  let sceneAnimJs = "";

  scenes.forEach((sc, sIdx) => {
    const start = Number(sc.startSec || 0);
    const dur = Math.max(1.0, Number(sc.durationSec || totalDur));
    const innerId = `scene_${sIdx}_inner`;
    const endFadeAt = Math.max(start + 0.4, start + dur - 0.30);

    sceneMarkup += `
      <div id="scene_${sIdx}" class="clip scene-layer" data-start="${start.toFixed(3)}" data-duration="${dur.toFixed(3)}" data-track-index="1">
        <div id="${innerId}" class="scene-inner">
          ${renderSceneMarkup(sc, sIdx, spec, W, H, isVertical)}
        </div>
      </div>`;

    sceneAnimJs += `
      tl.fromTo("#${innerId}", { opacity: 0 }, { opacity: 1, duration: 0.28, ease: "power2.out" }, ${start.toFixed(3)});
      tl.fromTo("#${innerId} .anim-el", { opacity: 0, y: 20, scale: 0.96 }, { opacity: 1, y: 0, scale: 1, duration: 0.46, stagger: 0.14, ease: "power3.out" }, ${(start + 0.08).toFixed(3)});
      tl.to("#${innerId}", { opacity: 0, duration: 0.24, ease: "power2.in" }, ${endFadeAt.toFixed(3)});
    `;
  });

  let captionMarkup = "";
  let captionAnimJs = "";
  if (showCaptions && captions.length) {
    captions.forEach((cap, cIdx) => {
      const cStart = Number(cap.start || 0);
      const cEnd = Number(cap.end || cStart + 2.5);
      const cDur = Math.max(0.5, cEnd - cStart);
      captionMarkup += `
        <div id="cap_${cIdx}" class="clip cap-item" data-start="${cStart.toFixed(3)}" data-duration="${cDur.toFixed(3)}" data-track-index="3">
          <div id="cap_${cIdx}_inner" class="cap-box">${esc(clip(cap.text, 120))}</div>
        </div>`;
      captionAnimJs += `
        tl.fromTo("#cap_${cIdx}_inner", { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: 0.18, ease: "power2.out" }, ${cStart.toFixed(3)});
        tl.to("#cap_${cIdx}_inner", { opacity: 0, duration: 0.16, ease: "power2.in" }, ${Math.max(cStart + 0.2, cEnd - 0.18).toFixed(3)});
      `;
    });
  }

  const audioMarkup = hasAudio
    ? `<audio id="voiceover" src="assets/audio.wav" data-start="0" data-duration="${totalDur.toFixed(3)}" data-track-index="2"></audio>`
    : "";

  const hudMarkup = showHud
    ? `<header id="hud_top" class="clip hud-header" data-start="0" data-duration="${totalDur.toFixed(3)}" data-track-index="0">
         <div class="hud-badge">${esc(spec.badge || "EXPLAINER")}</div>
       </header>`
    : "";

  const logoMarkup = hasLogo
    ? `<img src="assets/craftstudio_logo.png" alt="CraftStudio" style="position:absolute;right:26px;bottom:22px;width:38px;height:38px;border-radius:50%;opacity:0.72;z-index:35;object-fit:cover;" />`
    : "";

  return `<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=${W}, height=${H}" />
    <script src="assets/gsap.min.js"></script>
    <style>
      :root {
        --bg: #212121;
        --card: #333333;
        --teal: #16a085;
        --sage: #6da35c;
        --gold: #e6c24c;
        --blue: #93b5d1;
        --coral: #e06d6d;
        --ink: #f3f4f6;
        --muted: #9ca3af;
        --font-ui: "Noto Sans", "Liberation Sans", "DejaVu Sans", sans-serif;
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
        background: var(--bg);
        overflow: hidden;
      }
      .bg-wave {
        position: absolute;
        inset: 0;
        pointer-events: none;
        z-index: 0;
      }
      .scene-layer, .scene-inner {
        position: absolute;
        inset: 0;
        z-index: 10;
      }
      .abs { position: absolute; }
      .pill {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        border-radius: 999px;
        font-weight: 700;
        color: #ffffff;
        white-space: nowrap;
      }
      .scene-pill-title {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        padding: ${isVertical ? "14px 36px" : "15px 42px"};
        border-radius: 999px;
        color: #ffffff;
        font-size: ${isVertical ? 34 : 38}px;
        font-weight: 800;
        letter-spacing: -0.01em;
        white-space: nowrap;
      }
      .vec-card {
        border-radius: 26px;
        background: #2b2e33;
        border: 3.5px solid #93b5d1;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        padding: 18px;
      }
      .node-label {
        font-size: 26px;
        font-weight: 700;
        color: #e5e7eb;
        text-align: center;
        margin-top: 8px;
        line-height: 1.25;
      }
      .rm-card { display: flex; flex-direction: column; }
      .rm-header { display: flex; align-items: center; gap: 12px; margin-bottom: 14px; }
      .rm-num {
        width: 52px; height: 52px; border-radius: 50%;
        background: var(--teal); color: #ffffff;
        font-size: 25px; font-weight: 800;
        display: flex; align-items: center; justify-content: center; flex-shrink: 0;
      }
      .rm-pill {
        flex: 1; height: 52px; border-radius: 999px;
        color: #ffffff; font-size: 22px; font-weight: 700;
        display: flex; align-items: center; padding: 0 22px; white-space: nowrap; overflow: hidden;
      }
      .rm-body {
        width: 100%; border-radius: 20px; background: #2b2e33; border: 3px solid #16a08566;
      }
      .hud-header {
        position: absolute; left: 0; right: 0; top: ${isVertical ? 140 : 48}px;
        display: flex; justify-content: center; z-index: 25;
      }
      .hud-badge {
        padding: 10px 26px; border-radius: 999px;
        background: #2b2e33; border: 2px solid #16a085;
        color: #e5e7eb; font-size: 22px; font-weight: 800; letter-spacing: 0.06em;
      }
      .caption-host {
        position: absolute; left: 0; right: 0; bottom: ${isVertical ? 220 : 48}px;
        display: flex; justify-content: center; pointer-events: none; z-index: 40;
      }
      .cap-item { display: flex; justify-content: center; width: 100%; }
      .cap-box {
        max-width: ${Math.round(W * 0.80)}px; padding: 14px 28px; border-radius: 14px;
        background: rgba(20, 20, 22, 0.90); border: 1.5px solid rgba(255, 255, 255, 0.16);
        color: #f3f4f6; font-size: ${isVertical ? 28 : 24}px; font-weight: 700;
        line-height: 1.32; text-align: center;
      }
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="${totalDur.toFixed(3)}" data-width="${W}" data-height="${H}" data-fps="${fps}">
      ${bgWaveSvg(W, H)}
      ${hudMarkup}
      <div id="scenes_host" data-track-kind="graphics">
        ${sceneMarkup}
      </div>
      ${showCaptions ? `<div id="captions_host" class="caption-host" data-track-kind="captions">${captionMarkup}</div>` : ""}
      ${logoMarkup}
      ${audioMarkup}
    </div>
    <script>
      window.__timelines = window.__timelines || {};
      const tl = gsap.timeline({ paused: true });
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

  let hasLogo = false;
  const fallbackLogo = path.resolve(__dirname, "..", "..", "static", "craftstudio_logo.png");
  const logoSrc = spec.logoPath && fs.existsSync(spec.logoPath) ? spec.logoPath : (fs.existsSync(fallbackLogo) ? fallbackLogo : "");
  if (logoSrc) {
    fs.copyFileSync(logoSrc, path.join(assetsDir, "craftstudio_logo.png"));
    hasLogo = true;
  }

  const W = Number(spec.width) || 1920;
  const H = Number(spec.height) || 1080;
  const fps = Number(spec.fps) || 30;
  const totalDur = Math.max(1.5, Number(spec.durationSec) || 6.0);

  fs.writeFileSync(
    path.join(projectDir, "hyperframes.json"),
    JSON.stringify({ width: W, height: H, fps, duration: totalDur }, null, 2),
  );
  fs.writeFileSync(path.join(projectDir, "index.html"), buildHtml(spec, hasAudio, hasLogo));
}

main();
