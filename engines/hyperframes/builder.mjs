#!/usr/bin/env node
/**
 * Builds a deterministic, obsidian frosted-glass 2D vector HyperFrames HTML composition
 * strictly from a validated CraftStudio scene JSON payload.
 * ZERO placeholder strings, ZERO unrelated UI widgets, and ZERO silent slot padding.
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

function capWords(str, maxWords = 5) {
  const cleaned = String(str ?? "")
    .replace(/[….]{2,}/g, "")
    .replace(/\s+/g, " ")
    .trim();
  if (!cleaned) return "";
  const tokens = cleaned.split(" ");
  const kept = [];
  let count = 0;
  for (const tok of tokens) {
    const isConn = ["->", "→", "&", "/", "•", "-"].includes(tok);
    if (!isConn) {
      if (count >= maxWords) break;
      count += 1;
    }
    kept.push(tok);
  }
  return kept.join(" ").replace(/[,;:\-]+$/, "");
}

const BANNED_RE = /(?:^|\b)(?:stage\s*\d+|cursor|payload|header|meta)(?:\b|$)|\[\s*\d+\s*\]/i;

function isValidLabel(str) {
  const s = String(str ?? "").trim();
  if (!s) return false;
  if (s.toUpperCase() === "KEY") return false;
  return !BANNED_RE.test(s);
}

/**
 * Extract ONLY explicit, deduplicated, non-placeholder items from scene payload.
 * Never pads empty slots.
 */
function explicitItemsFor(sc, maxCount = 6) {
  const out = [];
  const seen = new Set();
  const push = (raw) => {
    const clean = capWords(raw, 5);
    if (!clean || !isValidLabel(clean)) return;
    const norm = clean.toLowerCase().replace(/[^a-z0-9]+/g, "");
    if (!norm || seen.has(norm)) return;
    seen.add(norm);
    out.push(clean);
  };
  for (const kp of Array.isArray(sc.keyPoints) ? sc.keyPoints : []) push(kp);
  for (const nd of Array.isArray(sc.nodes) ? sc.nodes : []) push(nd?.label);
  return out.slice(0, maxCount);
}

function explicitNodesFor(sc, maxCount = 6) {
  const out = [];
  const seen = new Set();
  for (const nd of Array.isArray(sc.nodes) ? sc.nodes : []) {
    if (!nd || typeof nd !== "object") continue;
    const label = capWords(nd.label, 5);
    if (!label || !isValidLabel(label)) continue;
    const norm = label.toLowerCase().replace(/[^a-z0-9]+/g, "");
    if (!norm || seen.has(norm)) continue;
    seen.add(norm);
    const sublabel = isValidLabel(nd.sublabel) ? capWords(nd.sublabel, 5) : "";
    out.push({
      label,
      sublabel,
      accent: nd.accent || "#66fcf1",
    });
    if (out.length >= maxCount) break;
  }
  if (!out.length) {
    for (const kp of explicitItemsFor(sc, maxCount)) {
      out.push({ label: kp, sublabel: "", accent: "#66fcf1" });
    }
  }
  return out;
}

/* ── Obsidian & Cyan/Emerald Technical Vector SVGs ── */

function bgGridSvg(W, H) {
  const step = 64;
  const vLines = [];
  const hLines = [];
  for (let x = step; x < W; x += step) {
    vLines.push(`<line x1="${x}" y1="0" x2="${x}" y2="${H}" stroke="#66fcf1" stroke-opacity="0.045" stroke-width="1"/>`);
  }
  for (let y = step; y < H; y += step) {
    hLines.push(`<line x1="0" y1="${y}" x2="${W}" y2="${y}" stroke="#66fcf1" stroke-opacity="0.045" stroke-width="1"/>`);
  }
  return `<svg class="bg-wave" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" fill="none">
    <defs>
      <radialGradient id="obsidianGlow" cx="50%" cy="46%" r="58%">
        <stop offset="0%" stop-color="#0f252b" stop-opacity="0.52"/>
        <stop offset="60%" stop-color="#090d14" stop-opacity="0.22"/>
        <stop offset="100%" stop-color="#07080c" stop-opacity="0"/>
      </radialGradient>
    </defs>
    <rect width="${W}" height="${H}" fill="#07080c"/>
    <rect width="${W}" height="${H}" fill="url(#obsidianGlow)"/>
    ${vLines.join("")}${hLines.join("")}
  </svg>`;
}

function serverStackSvg(w = 92, h = 104, stroke = "#66fcf1") {
  return `<svg width="${w}" height="${h}" viewBox="0 0 96 112" fill="none">
    <polygon points="48,6 88,24 48,42 8,24" fill="rgba(16,24,38,0.9)" stroke="${stroke}" stroke-width="3" stroke-linejoin="round"/>
    <path d="M8,24 L8,42 L48,60 L88,42 L88,24" fill="rgba(12,18,28,0.9)" stroke="${stroke}" stroke-width="3" stroke-linejoin="round"/>
    <line x1="48" y1="42" x2="48" y2="60" stroke="${stroke}" stroke-width="2.5"/>
    <path d="M8,46 L8,64 L48,82 L88,64 L88,46" fill="rgba(12,18,28,0.9)" stroke="${stroke}" stroke-width="3" stroke-linejoin="round"/>
    <line x1="48" y1="64" x2="48" y2="82" stroke="${stroke}" stroke-width="2.5"/>
    <path d="M8,68 L8,86 L48,104 L88,86 L88,68" fill="rgba(12,18,28,0.9)" stroke="${stroke}" stroke-width="3" stroke-linejoin="round"/>
    <line x1="48" y1="86" x2="48" y2="104" stroke="${stroke}" stroke-width="2.5"/>
    <circle cx="24" cy="40" r="2.6" fill="#10b981"/>
    <circle cx="24" cy="62" r="2.6" fill="#10b981"/>
    <circle cx="24" cy="84" r="2.6" fill="${stroke}"/>
  </svg>`;
}

function diskDriveSvg(w = 88, h = 96, stroke = "#f59e0b") {
  return `<svg width="${w}" height="${h}" viewBox="0 0 88 96" fill="none">
    <ellipse cx="44" cy="20" rx="32" ry="11" fill="rgba(22,26,35,0.92)" stroke="${stroke}" stroke-width="3"/>
    <path d="M12,20 L12,74 C12,81 26,86 44,86 C62,86 76,81 76,74 L76,20" fill="rgba(15,19,27,0.92)" stroke="${stroke}" stroke-width="3"/>
    <path d="M12,39 C12,46 26,51 44,51 C62,51 76,46 76,39" fill="none" stroke="${stroke}" stroke-width="2.4" stroke-opacity="0.8"/>
    <path d="M12,57 C12,64 26,69 44,69 C62,69 76,64 76,57" fill="none" stroke="${stroke}" stroke-width="2.4" stroke-opacity="0.8"/>
  </svg>`;
}

function ramChipSvg(size = 88, stroke = "#66fcf1") {
  const pins = [22, 34, 46, 58, 70]
    .map(
      (p) => `
      <line x1="${p}" y1="6" x2="${p}" y2="18" stroke="${stroke}" stroke-width="3" stroke-linecap="round"/>
      <line x1="${p}" y1="74" x2="${p}" y2="86" stroke="${stroke}" stroke-width="3" stroke-linecap="round"/>
      <line x1="6" y1="${p}" x2="18" y2="${p}" stroke="${stroke}" stroke-width="3" stroke-linecap="round"/>
      <line x1="74" y1="${p}" x2="86" y2="${p}" stroke="${stroke}" stroke-width="3" stroke-linecap="round"/>`,
    )
    .join("");
  return `<svg width="${size}" height="${size}" viewBox="0 0 92 92" fill="none">
    ${pins}
    <rect x="18" y="18" width="56" height="56" rx="10" fill="rgba(13,24,36,0.95)" stroke="${stroke}" stroke-width="3"/>
    <rect x="30" y="30" width="32" height="32" rx="6" fill="#07080c" stroke="#10b981" stroke-width="2.5"/>
    <circle cx="46" cy="46" r="5" fill="#66fcf1"/>
  </svg>`;
}

function networkHubSvg(size = 112, color = "#66fcf1") {
  return `<svg width="${size}" height="${size}" viewBox="0 0 132 132" fill="none">
    <line x1="66" y1="66" x2="28" y2="30" stroke="${color}" stroke-width="4.5" stroke-linecap="round"/>
    <line x1="66" y1="66" x2="104" y2="30" stroke="#10b981" stroke-width="4.5" stroke-linecap="round"/>
    <line x1="66" y1="66" x2="104" y2="102" stroke="${color}" stroke-width="4.5" stroke-linecap="round"/>
    <line x1="66" y1="66" x2="28" y2="102" stroke="#10b981" stroke-width="4.5" stroke-linecap="round"/>
    <circle cx="28" cy="30" r="10" fill="#0b121c" stroke="${color}" stroke-width="4"/>
    <circle cx="104" cy="30" r="10" fill="#0b121c" stroke="#10b981" stroke-width="4"/>
    <circle cx="104" cy="102" r="10" fill="#0b121c" stroke="${color}" stroke-width="4"/>
    <circle cx="28" cy="102" r="10" fill="#0b121c" stroke="#10b981" stroke-width="4"/>
    <circle cx="66" cy="66" r="24" fill="#0d1722" stroke="${color}" stroke-width="5"/>
    <circle cx="66" cy="66" r="8" fill="#10b981"/>
  </svg>`;
}

function useCaseIconSvg(label, stroke = "#66fcf1") {
  const low = String(label || "").toLowerCase();
  if (low.includes("cach") || low.includes("fast") || low.includes("speed")) {
    return `<svg width="64" height="64" viewBox="0 0 64 64" fill="none">
      <circle cx="32" cy="32" r="26" fill="rgba(16,185,129,0.12)" stroke="${stroke}" stroke-width="2.8"/>
      <polygon points="35,14 21,34 32,34 29,50 43,30 32,30" fill="${stroke}"/>
    </svg>`;
  }
  if (low.includes("sess") || low.includes("auth") || low.includes("token")) {
    return `<svg width="64" height="64" viewBox="0 0 64 64" fill="none">
      <rect x="16" y="28" width="32" height="24" rx="6" fill="rgba(102,252,241,0.1)" stroke="${stroke}" stroke-width="2.8"/>
      <path d="M23,28 V21 C23,15 41,15 41,21 V28" stroke="#10b981" stroke-width="2.8" stroke-linecap="round"/>
      <circle cx="32" cy="40" r="3.5" fill="${stroke}"/>
    </svg>`;
  }
  if (low.includes("leader") || low.includes("rank") || low.includes("score") || low.includes("metric")) {
    return `<svg width="64" height="64" viewBox="0 0 64 64" fill="none">
      <rect x="12" y="34" width="11" height="18" rx="3" fill="rgba(102,252,241,0.16)" stroke="${stroke}" stroke-width="2.5"/>
      <rect x="26.5" y="18" width="11" height="34" rx="3" fill="rgba(16,185,129,0.22)" stroke="#10b981" stroke-width="2.5"/>
      <rect x="41" y="26" width="11" height="26" rx="3" fill="rgba(102,252,241,0.16)" stroke="${stroke}" stroke-width="2.5"/>
    </svg>`;
  }
  if (low.includes("pub") || low.includes("stream") || low.includes("messag") || low.includes("event")) {
    return `<svg width="64" height="64" viewBox="0 0 64 64" fill="none">
      <circle cx="32" cy="32" r="6" fill="#10b981"/>
      <path d="M21,21 C15,27 15,37 21,43" stroke="${stroke}" stroke-width="3" stroke-linecap="round"/>
      <path d="M43,21 C49,27 49,37 43,43" stroke="${stroke}" stroke-width="3" stroke-linecap="round"/>
      <path d="M14,14 C5,23 5,41 14,50" stroke="#10b981" stroke-width="2.5" stroke-opacity="0.7" stroke-linecap="round"/>
      <path d="M50,14 C59,23 59,41 50,50" stroke="#10b981" stroke-width="2.5" stroke-opacity="0.7" stroke-linecap="round"/>
    </svg>`;
  }
  if (low.includes("loop") || low.includes("async")) {
    return `<svg width="64" height="64" viewBox="0 0 64 64" fill="none">
      <circle cx="32" cy="32" r="20" stroke="${stroke}" stroke-width="3" stroke-dasharray="90 28"/>
      <polygon points="48,18 54,28 42,27" fill="#10b981"/>
      <circle cx="32" cy="32" r="6" fill="#10b981"/>
    </svg>`;
  }
  return serverStackSvg(62, 70, stroke);
}

function techBadgeSvg(label, color = "#66fcf1") {
  const low = String(label || "").toLowerCase();
  const box = (inner) => `<div style="width:66px;height:66px;border-radius:18px;background:rgba(7,8,12,0.88);border:2.5px solid ${color};display:flex;align-items:center;justify-content:center;flex-shrink:0;">${inner}</div>`;
  if (low.includes("python")) {
    return box(`<svg width="36" height="36" viewBox="0 0 36 36" fill="none">
      <path d="M18 5c-5.5 0-5 2.4-5 2.4v3h5.2v1.2H10.5S6 11.1 6 16.8s3.8 5.4 3.8 5.4H12v-2.7s-.2-3.8 3.7-3.8h5.8s3.4.1 3.4-3.3V8.2S25.4 5 18 5Z" stroke="${color}" stroke-width="2.2" stroke-linejoin="round"/>
      <path d="M18 31c5.5 0 5-2.4 5-2.4v-3h-5.2v-1.2h7.7s4.5.5 4.5-5.2-3.8-5.4-3.8-5.4H24v2.7s.2 3.8-3.7 3.8h-5.8s-3.4-.1-3.4 3.3v4.2S10.6 31 18 31Z" stroke="#10b981" stroke-width="2.2" stroke-linejoin="round"/>
      <circle cx="15" cy="8.5" r="1.3" fill="${color}"/>
      <circle cx="21" cy="27.5" r="1.3" fill="#10b981"/>
    </svg>`);
  }
  if (low.includes("java")) {
    return box(`<svg width="36" height="36" viewBox="0 0 36 36" fill="none">
      <path d="M10 17h13v6.5a6.5 6.5 0 0 1-13 0V17Z" stroke="${color}" stroke-width="2.3" stroke-linejoin="round"/>
      <path d="M23 18.5h2.4a2.6 2.6 0 0 1 0 5.2H23" stroke="${color}" stroke-width="2.2" stroke-linecap="round"/>
      <path d="M9 30.5h16" stroke="#10b981" stroke-width="2.3" stroke-linecap="round"/>
      <path d="M14 13c0-2 2-2.2 2-4.2M19 13c0-2 2-2.2 2-4.2" stroke="${color}" stroke-width="2" stroke-linecap="round"/>
    </svg>`);
  }
  if (low.includes("node")) {
    return box(`<svg width="36" height="36" viewBox="0 0 36 36" fill="none">
      <polygon points="18,4 30,11 30,25 18,32 6,25 6,11" stroke="${color}" stroke-width="2.3" stroke-linejoin="round" fill="rgba(16,185,129,0.08)"/>
      <text x="18" y="22.5" text-anchor="middle" fill="${color}" font-size="11.5" font-weight="900" font-family="sans-serif">JS</text>
    </svg>`);
  }
  if (low === "go" || low.includes("golang")) {
    return box(`<svg width="36" height="36" viewBox="0 0 36 36" fill="none">
      <rect x="4" y="10" width="28" height="16" rx="8" stroke="${color}" stroke-width="2.2" fill="rgba(102,252,241,0.08)"/>
      <text x="18" y="22" text-anchor="middle" fill="${color}" font-size="12" font-weight="900" font-family="sans-serif">GO</text>
    </svg>`);
  }
  if (low.includes("ruby")) {
    return box(`<svg width="36" height="36" viewBox="0 0 36 36" fill="none">
      <polygon points="11,7 25,7 31,15 18,30 5,15" stroke="${color}" stroke-width="2.3" stroke-linejoin="round" fill="rgba(102,252,241,0.08)"/>
      <polyline points="5,15 31,15" stroke="${color}" stroke-width="1.9"/>
      <polyline points="11,7 14,15 18,30 22,15 25,7" stroke="#10b981" stroke-width="1.8" stroke-linejoin="round"/>
    </svg>`);
  }
  const mono = low.includes("redis") ? "RD" : label.slice(0, 2).toUpperCase();
  return box(`<span style="font-size:22px;font-weight:900;color:${color};letter-spacing:0.04em;">${esc(mono)}</span>`);
}

/* ── Data-Driven Obsidian Frosted-Glass Slide Layouts ── */

function renderSceneMarkup(sc, sIdx, spec, W, H, isVertical) {
  const arch = sc.archetype || "concept_pill_flow";
  const title = capWords(sc.title || spec.title || "OVERVIEW", 6).toUpperCase();
  const kps = explicitItemsFor(sc, 6);
  const nodes = explicitNodesFor(sc, 6);
  const reveals = Array.isArray(sc.revealTimes) ? sc.revealTimes : [];
  const revealAttr = (i) => (reveals[i] !== undefined ? `data-reveal-at="${Number(reveals[i]).toFixed(3)}"` : "");
  const stageTop = isVertical ? 220 : 0;
  const stageH = isVertical ? 1320 : H;
  const cx = Math.round(W / 2);
  const cy = Math.round(stageTop + stageH / 2);
  const pfx = `s${sIdx}`;

  const heading = (txt, y, accent = "#66fcf1") =>
    `<div id="${pfx}_hdr" class="abs anim-el" style="left:0;right:0;top:${y}px;display:flex;justify-content:center;">
      <div class="scene-pill-title" style="border-color:${accent};max-width:${Math.round(W * 0.86)}px;">${esc(txt)}</div>
    </div>`;

  // 1. INTRO HERO
  if (arch === "intro_hero") {
    const pills = kps.slice(0, 3);
    const pillTop = isVertical ? cy + 160 : 730;
    return `
      <div class="abs anim-el" id="${pfx}_hub" style="left:${cx - 110}px;top:${isVertical ? cy - 280 : 185}px;width:220px;display:flex;justify-content:center;">
        ${networkHubSvg(isVertical ? 176 : 190, "#66fcf1")}
      </div>
      <div class="abs anim-el" id="${pfx}_main" style="left:${Math.round(W * 0.08)}px;right:${Math.round(W * 0.08)}px;top:${isVertical ? cy - 40 : 420}px;text-align:center;">
        <div style="font-size:${isVertical ? 64 : 78}px;font-weight:800;letter-spacing:-0.02em;color:#f8fafc;line-height:1.12;">${esc(title)}</div>
        ${sc.subtitle ? `<div style="font-size:${isVertical ? 28 : 32}px;font-weight:600;color:#66fcf1;margin-top:20px;">${esc(sc.subtitle)}</div>` : ""}
      </div>
      ${pills.length ? `<div class="abs" style="left:${Math.round(W * 0.08)}px;right:${Math.round(W * 0.08)}px;top:${pillTop}px;display:flex;justify-content:center;flex-wrap:wrap;gap:20px;">
        ${pills.map((p, i) => `<div id="${pfx}_p${i}" ${revealAttr(i)} class="anim-el pill" style="background:rgba(15,22,34,0.85);border:2px solid ${i % 2 === 0 ? "#66fcf1" : "#10b981"};padding:15px 32px;font-size:${isVertical ? 24 : 26}px;">${esc(p)}</div>`).join("")}
      </div>` : ""}`;
  }

  // 2. COMPARISON SPLIT (e.g. App -> Disk DB Slow vs App -> Redis in RAM Fast)
  if (arch === "comparison_split") {
    const leftNode = nodes[0] || { label: kps[0] || title, sublabel: "" };
    const rightNode = nodes[1] || { label: kps[1] || "", sublabel: "" };
    if (!rightNode.label) {
      return `
        ${heading(title, 90, "#66fcf1")}
        <div id="${pfx}_single" class="abs anim-el glass-card" style="left:${cx - 340}px;top:310px;width:680px;height:460px;border-color:#66fcf1;gap:24px;">
          ${ramChipSvg(130, "#66fcf1")}
          <div style="font-size:36px;font-weight:800;color:#f8fafc;text-align:center;">${esc(leftNode.label)}</div>
        </div>`;
    }
    if (isVertical) {
      return `
        ${heading(title, stageTop + 65, "#66fcf1")}
        <div id="${pfx}_left" ${revealAttr(0)} class="abs anim-el glass-card" style="left:110px;right:110px;top:${stageTop + 230}px;height:380px;border-color:#f59e0b;gap:18px;">
          ${leftNode.sublabel ? `<div class="pill" style="background:rgba(245,158,11,0.16);border:2px solid #f59e0b;color:#fcd34d;padding:8px 24px;font-size:22px;">${esc(leftNode.sublabel)}</div>` : ""}
          ${diskDriveSvg(96, 108, "#f59e0b")}
          <div style="font-size:30px;font-weight:800;color:#f8fafc;text-align:center;padding:0 24px;">${esc(leftNode.label)}</div>
        </div>
        <div id="${pfx}_right" ${revealAttr(1)} class="abs anim-el glass-card" style="left:110px;right:110px;top:${stageTop + 680}px;height:380px;border-color:#10b981;gap:18px;">
          ${rightNode.sublabel ? `<div class="pill" style="background:rgba(16,185,129,0.18);border:2px solid #10b981;color:#6ee7b7;padding:8px 24px;font-size:22px;">${esc(rightNode.sublabel)}</div>` : ""}
          ${ramChipSvg(108, "#66fcf1")}
          <div style="font-size:30px;font-weight:800;color:#f8fafc;text-align:center;padding:0 24px;">${esc(rightNode.label)}</div>
        </div>`;
    }
    return `
      ${heading(title, 88, "#66fcf1")}
      <div id="${pfx}_left" ${revealAttr(0)} class="abs anim-el glass-card" style="left:165px;top:250px;width:710px;height:610px;border-width:3px;border-color:#f59e0b;background:rgba(26,20,16,0.78);gap:28px;padding:40px;">
        ${leftNode.sublabel ? `<div class="pill" style="background:rgba(245,158,11,0.16);border:2px solid #f59e0b;color:#fcd34d;padding:12px 30px;font-size:24px;">${esc(leftNode.sublabel)}</div>` : ""}
        ${diskDriveSvg(148, 164, "#f59e0b")}
        <div style="font-size:34px;font-weight:800;color:#f8fafc;text-align:center;line-height:1.3;">${esc(leftNode.label)}</div>
      </div>
      <div id="${pfx}_vs" ${revealAttr(1)} class="abs anim-el" style="left:${cx - 46}px;top:508px;width:92px;height:92px;border-radius:50%;background:#0d141d;border:3px solid #66fcf1;display:flex;align-items:center;justify-content:center;font-size:28px;font-weight:900;color:#66fcf1;box-shadow:0 0 24px rgba(102,252,241,0.22);">VS</div>
      <div id="${pfx}_right" ${revealAttr(1)} class="abs anim-el glass-card" style="left:1045px;top:250px;width:710px;height:610px;border-width:3px;border-color:#10b981;background:rgba(12,26,24,0.82);gap:28px;padding:40px;box-shadow:0 0 36px rgba(16,185,129,0.16);">
        ${rightNode.sublabel ? `<div class="pill" style="background:rgba(16,185,129,0.18);border:2px solid #10b981;color:#6ee7b7;padding:12px 30px;font-size:24px;">${esc(rightNode.sublabel)}</div>` : ""}
        ${ramChipSvg(156, "#66fcf1")}
        <div style="font-size:34px;font-weight:800;color:#f8fafc;text-align:center;line-height:1.3;">${esc(rightNode.label)}</div>
      </div>`;
  }

  // 3. KEY-TO-VALUE STRUCTURE SLOTS (replaces legacy stacked_anatomy — zero HEADER/KEY/PAYLOAD/META placeholders)
  if (arch === "stacked_anatomy") {
    const slots = kps.slice(0, 6);
    if (!slots.length) return heading(title, 90, "#66fcf1");
    if (isVertical) {
      const boxW = 840;
      const boxH = 140;
      const leftX = Math.round((W - boxW) / 2);
      return `
        ${heading(title, stageTop + 65, "#66fcf1")}
        <div id="${pfx}_kbox" class="abs anim-el glass-card" style="left:${cx - 190}px;top:${stageTop + 190}px;width:380px;height:110px;border-color:#66fcf1;flex-direction:row;gap:16px;">
          ${ramChipSvg(60, "#66fcf1")}
          <div style="font-size:28px;font-weight:800;color:#66fcf1;">Key Lookup</div>
        </div>
        ${slots.map((lbl, i) => `
          <div id="${pfx}_l${i}" ${revealAttr(i)} class="abs anim-el glass-card" style="left:${leftX}px;top:${stageTop + 345 + i * 165}px;width:${boxW}px;height:${boxH}px;border-color:${i % 2 === 0 ? "#66fcf1" : "#10b981"};flex-direction:row;justify-content:flex-start;padding:0 36px;gap:24px;">
            <div style="width:44px;height:44px;border-radius:12px;background:rgba(102,252,241,0.14);border:2px solid #66fcf1;color:#66fcf1;font-size:22px;font-weight:900;display:flex;align-items:center;justify-content:center;">${i + 1}</div>
            <div style="font-size:32px;font-weight:800;color:#f8fafc;">${esc(lbl)}</div>
          </div>`).join("")}`;
    }
    const keyX = 200;
    const keyY = sc.callout ? 405 : 445;
    const keyW = 340;
    const keyH = 190;
    const slotW = 760;
    const slotH = slots.length <= 4 ? (sc.callout ? 118 : 132) : 110;
    const gap = slots.length <= 4 ? 24 : 20;
    const totalH = slots.length * slotH + (slots.length - 1) * gap;
    const startY = Math.round((sc.callout ? 495 : 540) - totalH / 2 + 20);
    const slotX = 860;
    const calloutY = startY + totalH + 38;
    const calloutReveal = reveals.length ? `data-reveal-at="${Number(reveals[reveals.length - 1]).toFixed(3)}"` : "";
    return `
      ${heading(title, 84, "#66fcf1")}
      <svg class="abs" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="inset:0;pointer-events:none;">
        ${slots.map((_, i) => {
          const sy = startY + i * (slotH + gap) + Math.round(slotH / 2);
          const stroke = i % 2 === 0 ? "#66fcf1" : "#10b981";
          return `<path class="flow-line" ${revealAttr(i)} d="M ${keyX + keyW} ${keyY + Math.round(keyH / 2)} C ${keyX + keyW + 140} ${keyY + Math.round(keyH / 2)}, ${slotX - 140} ${sy}, ${slotX} ${sy}" stroke="${stroke}" stroke-width="3.5" fill="none" stroke-dasharray="10 7"/>`;
        }).join("")}
      </svg>
      <div id="${pfx}_kbox" ${revealAttr(0)} class="abs anim-el glass-card" style="left:${keyX}px;top:${keyY}px;width:${keyW}px;height:${keyH}px;border-width:3px;border-color:#66fcf1;gap:14px;">
        ${ramChipSvg(76, "#66fcf1")}
        <div style="font-size:30px;font-weight:800;color:#66fcf1;">Key Lookup</div>
      </div>
      ${slots.map((lbl, i) => {
        const y = startY + i * (slotH + gap);
        const col = i % 2 === 0 ? "#66fcf1" : "#10b981";
        return `
          <div id="${pfx}_l${i}" ${revealAttr(i)} class="abs anim-el glass-card" style="left:${slotX}px;top:${y}px;width:${slotW}px;height:${slotH}px;border-width:3px;border-color:${col};flex-direction:row;justify-content:space-between;padding:0 38px;">
            <div style="display:flex;align-items:center;gap:22px;">
              <div style="width:46px;height:46px;border-radius:12px;background:rgba(102,252,241,0.12);border:2px solid ${col};color:${col};font-size:22px;font-weight:900;display:flex;align-items:center;justify-content:center;">${i + 1}</div>
              <div style="font-size:34px;font-weight:800;color:#f8fafc;">${esc(lbl)}</div>
            </div>
            <div style="font-size:18px;font-weight:700;color:${col};letter-spacing:0.06em;text-transform:uppercase;">IN-RAM</div>
          </div>`;
      }).join("")}
      ${sc.callout ? `
        <div id="${pfx}_callout" ${calloutReveal} class="abs anim-el" style="left:0;right:0;top:${calloutY}px;display:flex;justify-content:center;">
          <div style="padding:14px 34px;border-radius:999px;background:rgba(14,22,34,0.92);border:2px solid #10b981;box-shadow:0 0 24px rgba(16,185,129,0.18);font-family:'JetBrains Mono','DejaVu Sans Mono',monospace;font-size:26px;font-weight:700;color:#66fcf1;letter-spacing:0.02em;">
            ${esc(sc.callout)}
          </div>
        </div>` : ""}`;
  }

  // 4. USE CASE CARDS GRID (e.g. Caching, Sessions, Leaderboards, Pub/Sub)
  if (arch === "roadmap") {
    const cards = kps;
    if (!cards.length) return heading(title, 90, "#10b981");
    const cols = isVertical ? 1 : (cards.length <= 4 ? 2 : 3);
    const rows = Math.ceil(cards.length / cols);
    const cardW = isVertical ? 840 : (cols === 2 ? 640 : 495);
    const cardH = isVertical ? 190 : (rows === 2 ? 270 : 320);
    const gapX = 56;
    const gapY = isVertical ? 28 : 44;
    const totalW = cols * cardW + (cols - 1) * gapX;
    const startX = Math.round((W - totalW) / 2);
    const totalH = rows * cardH + (rows - 1) * gapY;
    const startY = isVertical ? stageTop + 210 : Math.max(230, Math.round(560 - totalH / 2 + 25));
    const accents = ["#66fcf1", "#10b981", "#38bdf8", "#10b981"];
    return `
      ${heading(title, isVertical ? stageTop + 65 : 88, "#10b981")}
      ${cards.map((lbl, i) => {
        const col = i % cols;
        const row = Math.floor(i / cols);
        const x = startX + col * (cardW + gapX);
        const y = startY + row * (cardH + gapY);
        const c = accents[i % accents.length];
        return `
          <div id="${pfx}_c${i}" ${revealAttr(i)} class="abs anim-el glass-card" style="left:${x}px;top:${y}px;width:${cardW}px;height:${cardH}px;border-width:3px;border-color:${c};flex-direction:row;justify-content:flex-start;padding:0 40px;gap:28px;">
            <div style="width:92px;height:92px;border-radius:22px;background:rgba(7,8,12,0.85);border:2px solid ${c}88;display:flex;align-items:center;justify-content:center;flex-shrink:0;">
              ${useCaseIconSvg(lbl, c)}
            </div>
            <div style="font-size:${isVertical ? 32 : 34}px;font-weight:800;color:#f8fafc;line-height:1.2;">${esc(lbl)}</div>
          </div>`;
      }).join("")}`;
  }

  // 5. ECOSYSTEM HUB (e.g. Central Redis -> Python, Java, Node.js, Go, Ruby)
  if (arch === "cluster_hub") {
    const centerNode = nodes[0] || { label: "Redis" };
    const spokes = nodes.length > 1 ? nodes.slice(1) : kps.map((lbl) => ({ label: lbl, sublabel: "" }));
    const count = spokes.length;
    if (isVertical) {
      return `
        ${heading(title, stageTop + 65, "#66fcf1")}
        <div id="${pfx}_center" class="abs anim-el glass-card" style="left:${cx - 140}px;top:${stageTop + 190}px;width:280px;height:160px;border-color:#66fcf1;gap:10px;">
          ${networkHubSvg(76, "#66fcf1")}
          <div style="font-size:28px;font-weight:800;color:#f8fafc;">${esc(centerNode.label)}</div>
        </div>
        <div class="abs" style="left:100px;right:100px;top:${stageTop + 400}px;display:grid;grid-template-columns:1fr 1fr;gap:24px;">
          ${spokes.map((nd, i) => `
            <div id="${pfx}_n${i}" ${revealAttr(i + 1)} class="anim-el glass-card" style="padding:24px;border-color:${i % 2 === 0 ? "#66fcf1" : "#10b981"};gap:12px;">
              ${techBadgeSvg(nd.label, i % 2 === 0 ? "#66fcf1" : "#10b981")}
              <div style="font-size:26px;font-weight:800;color:#f8fafc;">${esc(nd.label)}</div>
            </div>`).join("")}
        </div>`;
    }

    const hubX = cx;
    const hubY = 555;
    const hubW = 290;
    const hubH = 230;
    const radiusX = 550;
    const radiusY = 270;
    const coords = spokes.map((_, i) => {
      const angle = (-Math.PI / 2) + (i * 2 * Math.PI) / Math.max(1, count);
      return {
        x: Math.round(hubX + radiusX * Math.cos(angle)),
        y: Math.round(hubY + radiusY * Math.sin(angle)),
      };
    });
    const nodeW = 270;
    const nodeH = 148;
    return `
      ${heading(title, 78, "#66fcf1")}
      <svg class="abs" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="inset:0;pointer-events:none;">
        <ellipse class="flow-line" ${revealAttr(0)} cx="${hubX}" cy="${hubY}" rx="${radiusX - 120}" ry="${radiusY - 30}" stroke="#66fcf1" stroke-opacity="0.14" stroke-width="2" stroke-dasharray="6 10" fill="none"/>
        ${coords.map((pt, i) => {
          const stroke = i % 2 === 0 ? "#66fcf1" : "#10b981";
          return `<line class="flow-line" ${revealAttr(i + 1)} x1="${hubX}" y1="${hubY}" x2="${pt.x}" y2="${pt.y}" stroke="${stroke}" stroke-width="3.5" stroke-dasharray="10 7"/>`;
        }).join("")}
      </svg>
      <div id="${pfx}_center" ${revealAttr(0)} class="abs anim-el glass-card" style="left:${hubX - hubW / 2}px;top:${hubY - hubH / 2}px;width:${hubW}px;height:${hubH}px;border-width:3.5px;border-color:#66fcf1;box-shadow:0 0 42px rgba(102,252,241,0.2);gap:12px;">
        ${networkHubSvg(106, "#66fcf1")}
        <div style="font-size:34px;font-weight:900;color:#ffffff;">${esc(centerNode.label)}</div>
      </div>
      ${spokes.map((nd, i) => {
        const pt = coords[i];
        const col = i % 2 === 0 ? "#66fcf1" : "#10b981";
        return `
          <div id="${pfx}_n${i}" ${revealAttr(i + 1)} class="abs anim-el glass-card" style="left:${pt.x - nodeW / 2}px;top:${pt.y - nodeH / 2}px;width:${nodeW}px;height:${nodeH}px;border-width:3px;border-color:${col};flex-direction:row;gap:18px;padding:0 24px;">
            ${techBadgeSvg(nd.label, col)}
            <div style="font-size:28px;font-weight:800;color:#f8fafc;">${esc(nd.label)}</div>
          </div>`;
      }).join("")}`;
  }

  // 6. SCALABILITY SHARD TREE (1 primary node branching into N shard/node boxes — zero [0..5] arrays)
  if (arch === "partition_grid") {
    const primary = nodes[0] || { label: "Cluster Router", sublabel: "" };
    const shards = nodes.length > 1 ? nodes.slice(1) : kps.map((lbl) => ({ label: lbl, sublabel: "" }));
    const count = Math.max(1, shards.length);
    if (isVertical) {
      return `
        ${heading(title, stageTop + 65, "#10b981")}
        <div id="${pfx}_root" ${revealAttr(0)} class="abs anim-el glass-card" style="left:${cx - 240}px;top:${stageTop + 195}px;width:480px;height:150px;border-color:#66fcf1;flex-direction:row;gap:18px;">
          ${networkHubSvg(78, "#66fcf1")}
          <div style="font-size:28px;font-weight:800;color:#f8fafc;">${esc(primary.label)}</div>
        </div>
        ${shards.map((sh, i) => `
          <div id="${pfx}_sh${i}" ${revealAttr(i + 1)} class="abs anim-el glass-card" style="left:110px;right:110px;top:${stageTop + 420 + i * 210}px;height:170px;border-color:#10b981;flex-direction:row;padding:0 32px;gap:24px;">
            ${serverStackSvg(72, 84, "#10b981")}
            <div>
              <div style="font-size:28px;font-weight:800;color:#f8fafc;">${esc(sh.label)}</div>
              ${sh.sublabel ? `<div style="font-size:22px;font-weight:700;color:#66fcf1;margin-top:6px;">${esc(sh.sublabel)}</div>` : ""}
            </div>
          </div>`).join("")}`;
    }

    const rootW = 460;
    const rootH = 168;
    const rootX = Math.round(cx - rootW / 2);
    const rootY = 235;
    const shardW = Math.min(480, Math.floor((1560 - (count - 1) * 56) / count));
    const shardH = 310;
    const gap = 56;
    const totalW = count * shardW + (count - 1) * gap;
    const startX = Math.round((W - totalW) / 2);
    const shardY = 560;
    return `
      ${heading(title, 84, "#10b981")}
      <svg class="abs" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="inset:0;pointer-events:none;">
        ${shards.map((_, i) => {
          const sx = startX + i * (shardW + gap) + Math.round(shardW / 2);
          const col = i % 2 === 0 ? "#66fcf1" : "#10b981";
          return `<path class="flow-line" ${revealAttr(i + 1)} d="M ${cx} ${rootY + rootH} C ${cx} ${rootY + rootH + 85}, ${sx} ${shardY - 85}, ${sx} ${shardY}" stroke="${col}" stroke-width="3.5" fill="none" stroke-dasharray="10 7"/>`;
        }).join("")}
      </svg>
      <div id="${pfx}_root" ${revealAttr(0)} class="abs anim-el glass-card" style="left:${rootX}px;top:${rootY}px;width:${rootW}px;height:${rootH}px;border-width:3px;border-color:#66fcf1;flex-direction:row;gap:22px;padding:0 30px;">
        ${networkHubSvg(84, "#66fcf1")}
        <div>
          <div style="font-size:28px;font-weight:800;color:#f8fafc;">${esc(primary.label)}</div>
          ${primary.sublabel ? `<div style="font-size:18px;font-weight:700;color:#66fcf1;margin-top:4px;">${esc(primary.sublabel)}</div>` : ""}
        </div>
      </div>
      ${shards.map((sh, i) => {
        const x = startX + i * (shardW + gap);
        const col = i % 2 === 0 ? "#10b981" : "#66fcf1";
        return `
          <div id="${pfx}_sh${i}" ${revealAttr(i + 1)} class="abs anim-el glass-card" style="left:${x}px;top:${shardY}px;width:${shardW}px;height:${shardH}px;border-width:3px;border-color:${col};gap:16px;padding:24px;">
            ${serverStackSvg(88, 100, col)}
            <div style="font-size:28px;font-weight:800;color:#f8fafc;text-align:center;">${esc(sh.label)}</div>
            ${sh.sublabel ? `<div class="pill" style="background:rgba(102,252,241,0.12);border:1.5px solid ${col};color:${col};padding:8px 18px;font-size:19px;">${esc(sh.sublabel)}</div>` : ""}
          </div>`;
      }).join("")}`;
  }

  // 7. RELIABILITY TOPOLOGY (Primary Node -> Replica Nodes + Disk Snapshot below — zero CURSOR)
  if (arch === "offset_timeline") {
    const primary = nodes[0] || { label: "Primary Node", sublabel: "" };
    const rest = nodes.slice(1);
    const replicas = rest.filter((n) => !/disk|snapshot|aof|rdb|persist/i.test(n.label));
    const diskNode = rest.find((n) => /disk|snapshot|aof|rdb|persist/i.test(n.label)) || (replicas.length < rest.length ? rest[rest.length - 1] : null);
    const repList = replicas.length ? replicas : (rest.length ? [rest[0]] : []);

    if (isVertical) {
      return `
        ${heading(title, stageTop + 65, "#10b981")}
        <div id="${pfx}_pri" ${revealAttr(0)} class="abs anim-el glass-card" style="left:${cx - 250}px;top:${stageTop + 195}px;width:500px;height:185px;border-color:#66fcf1;flex-direction:row;gap:20px;">
          ${serverStackSvg(76, 88, "#66fcf1")}
          <div style="font-size:28px;font-weight:800;color:#f8fafc;">${esc(primary.label)}</div>
        </div>
        ${repList.map((rp, i) => `
          <div id="${pfx}_rep${i}" ${revealAttr(i + 1)} class="abs anim-el glass-card" style="left:110px;right:110px;top:${stageTop + 440 + i * 200}px;height:165px;border-color:#10b981;flex-direction:row;gap:20px;">
            ${serverStackSvg(70, 80, "#10b981")}
            <div style="font-size:28px;font-weight:800;color:#f8fafc;">${esc(rp.label)}</div>
          </div>`).join("")}
        ${diskNode ? `
          <div id="${pfx}_disk" ${revealAttr(repList.length + 1)} class="abs anim-el glass-card" style="left:110px;right:110px;top:${stageTop + 440 + repList.length * 200}px;height:165px;border-color:#38bdf8;flex-direction:row;gap:20px;">
            ${diskDriveSvg(70, 78, "#38bdf8")}
            <div style="font-size:28px;font-weight:800;color:#f8fafc;">${esc(diskNode.label)}</div>
          </div>` : ""}`;
    }

    const priX = 210;
    const priY = 260;
    const priW = 460;
    const priH = 260;
    const repX = 1040;
    const repW = 540;
    const repH = repList.length > 1 ? 155 : 220;
    const repGap = 36;
    const repStartY = repList.length > 1 ? 225 : 280;
    const diskW = 520;
    const diskH = 160;
    const diskX = Math.round(priX + priW / 2 - diskW / 2);
    const diskY = 675;

    return `
      ${heading(title, 84, "#10b981")}
      <svg class="abs" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="inset:0;pointer-events:none;">
        ${repList.map((_, i) => {
          const ry = repStartY + i * (repH + repGap) + Math.round(repH / 2);
          return `<path class="flow-line" ${revealAttr(i + 1)} d="M ${priX + priW} ${priY + Math.round(priH / 2)} C ${priX + priW + 150} ${priY + Math.round(priH / 2)}, ${repX - 150} ${ry}, ${repX} ${ry}" stroke="#10b981" stroke-width="4" fill="none" stroke-dasharray="10 7"/>`;
        }).join("")}
        ${diskNode ? `<line class="flow-line" ${revealAttr(repList.length + 1)} x1="${priX + Math.round(priW / 2)}" y1="${priY + priH}" x2="${priX + Math.round(priW / 2)}" y2="${diskY}" stroke="#66fcf1" stroke-width="4" stroke-dasharray="10 7"/>` : ""}
      </svg>
      <div id="${pfx}_pri" ${revealAttr(0)} class="abs anim-el glass-card" style="left:${priX}px;top:${priY}px;width:${priW}px;height:${priH}px;border-width:3.5px;border-color:#66fcf1;gap:16px;">
        ${serverStackSvg(104, 116, "#66fcf1")}
        <div style="font-size:32px;font-weight:800;color:#f8fafc;">${esc(primary.label)}</div>
      </div>
      ${repList.map((rp, i) => {
        const y = repStartY + i * (repH + repGap);
        return `
          <div id="${pfx}_rep${i}" ${revealAttr(i + 1)} class="abs anim-el glass-card" style="left:${repX}px;top:${y}px;width:${repW}px;height:${repH}px;border-width:3px;border-color:#10b981;flex-direction:row;gap:24px;padding:0 34px;">
            ${serverStackSvg(72, 82, "#10b981")}
            <div>
              <div style="font-size:28px;font-weight:800;color:#f8fafc;">${esc(rp.label)}</div>
              ${rp.sublabel ? `<div style="font-size:18px;font-weight:700;color:#10b981;margin-top:4px;">${esc(rp.sublabel)}</div>` : ""}
            </div>
          </div>`;
      }).join("")}
      ${diskNode ? `
        <div id="${pfx}_disk" ${revealAttr(repList.length + 1)} class="abs anim-el glass-card" style="left:${diskX}px;top:${diskY}px;width:${diskW}px;height:${diskH}px;border-width:3px;border-color:#38bdf8;flex-direction:row;gap:22px;padding:0 34px;">
          ${diskDriveSvg(76, 84, "#38bdf8")}
          <div>
            <div style="font-size:28px;font-weight:800;color:#f8fafc;">${esc(diskNode.label)}</div>
            ${diskNode.sublabel ? `<div style="font-size:18px;font-weight:700;color:#38bdf8;margin-top:4px;">${esc(diskNode.sublabel)}</div>` : ""}
          </div>
        </div>` : ""}`;
  }

  // 8. SINGLE CLEAN END SCREEN (Channel Logo + Subscribe CTA)
  if (arch === "outro_summary") {
    const ctaText = String(spec.outroCta || "Subscribe to Distributed Craft for more backend deep dives.").trim();
    return `
      <div id="${pfx}_endcard" class="abs anim-el" style="left:0;right:0;top:${isVertical ? stageTop + 290 : 255}px;display:flex;flex-direction:column;align-items:center;gap:34px;padding:0 80px;">
        <div style="width:${isVertical ? 168 : 188}px;height:${isVertical ? 168 : 188}px;border-radius:50%;padding:6px;background:linear-gradient(135deg,#66fcf1 0%,#10b981 100%);box-shadow:0 0 56px rgba(102,252,241,0.32);">
          <img src="assets/distributed_craft_logo.png" alt="Distributed Craft" style="width:100%;height:100%;border-radius:50%;object-fit:cover;background:#07080c;" onerror="this.style.display='none'" />
        </div>
        <div style="font-size:${isVertical ? 56 : 64}px;font-weight:900;letter-spacing:0.06em;color:#f8fafc;text-align:center;">${esc(title)}</div>
        <div id="${pfx}_cta_pill" style="padding:${isVertical ? "20px 34px" : "22px 46px"};border-radius:999px;background:rgba(15,24,36,0.94);border:2.5px solid #66fcf1;box-shadow:0 0 24px rgba(102,252,241,0.22);font-size:${isVertical ? 26 : 30}px;font-weight:700;color:#66fcf1;text-align:center;">
          ${esc(ctaText)}
        </div>
      </div>`;
  }

  // 9. HORIZONTAL / VERTICAL FLOW PIPELINE (e.g. Request -> Event Loop -> Instant Response)
  const flowNodes = nodes;
  if (!flowNodes.length) return heading(title, 90, "#66fcf1");
  const accents = ["#66fcf1", "#10b981", "#38bdf8"];

  if (isVertical) {
    const cardW = 780;
    const cardH = 210;
    const x = Math.round((W - cardW) / 2);
    const startY = stageTop + 225;
    const gapY = 90;
    return `
      ${heading(title, stageTop + 65, "#66fcf1")}
      ${flowNodes.map((nd, i) => {
        const y = startY + i * (cardH + gapY);
        const col = accents[i % accents.length];
        return `
          <div id="${pfx}_f${i}" ${revealAttr(i)} class="abs anim-el glass-card" style="left:${x}px;top:${y}px;width:${cardW}px;height:${cardH}px;flex-direction:row;gap:26px;padding:0 38px;border-color:${col};">
            ${useCaseIconSvg(nd.label, col)}
            <div style="flex:1;">
              ${nd.sublabel ? `<div style="font-size:18px;font-weight:800;color:${col};letter-spacing:0.06em;">${esc(nd.sublabel)}</div>` : ""}
              <div style="font-size:32px;font-weight:800;color:#f8fafc;margin-top:4px;">${esc(nd.label)}</div>
            </div>
          </div>
          ${i < flowNodes.length - 1 ? `<div class="abs anim-el" style="left:${cx - 18}px;top:${y + cardH + 18}px;font-size:42px;color:#10b981;font-weight:900;">↓</div>` : ""}`;
      }).join("")}`;
  }

  const cardW = Math.min(430, Math.floor((1580 - Math.max(0, flowNodes.length - 1) * 130) / flowNodes.length));
  const cardH = 340;
  const gap = 130;
  const totalW = flowNodes.length * cardW + Math.max(0, flowNodes.length - 1) * gap;
  const startX = Math.round((W - totalW) / 2);
  const cardY = 355;
  return `
    ${heading(title, 90, "#66fcf1")}
    <svg class="abs" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="inset:0;pointer-events:none;">
      ${flowNodes.slice(0, -1).map((_, i) => {
        const x1 = startX + i * (cardW + gap) + cardW + 8;
        const x2 = x1 + gap - 18;
        const ym = cardY + Math.round(cardH / 2);
        return `<g class="flow-line" ${revealAttr(i + 1)}>
          <line x1="${x1}" y1="${ym}" x2="${x2 - 10}" y2="${ym}" stroke="#10b981" stroke-width="5" stroke-linecap="round"/>
          <polygon points="${x2},${ym} ${x2 - 20},${ym - 13} ${x2 - 20},${ym + 13}" fill="#10b981"/>
        </g>`;
      }).join("")}
    </svg>
    ${flowNodes.map((nd, i) => {
      const x = startX + i * (cardW + gap);
      const col = accents[i % accents.length];
      return `
        <div id="${pfx}_f${i}" ${revealAttr(i)} class="abs anim-el glass-card" style="left:${x}px;top:${cardY}px;width:${cardW}px;height:${cardH}px;border-width:3px;border-color:${col};gap:18px;padding:28px;">
          ${useCaseIconSvg(nd.label, col)}
          ${nd.sublabel ? `<div style="font-size:18px;font-weight:800;color:${col};letter-spacing:0.06em;">${esc(nd.sublabel)}</div>` : ""}
          <div style="font-size:30px;font-weight:800;color:#f8fafc;text-align:center;line-height:1.25;">${esc(nd.label)}</div>
        </div>`;
    }).join("")}
    ${sc.takeaway ? `<div id="${pfx}_tk" class="abs anim-el" style="left:0;right:0;top:770px;display:flex;justify-content:center;"><div class="glass-card" style="border-radius:16px;padding:18px 36px;font-size:24px;font-weight:600;color:#e2e8f0;max-width:1280px;text-align:center;height:auto;">${esc(sc.takeaway)}</div></div>` : ""}`;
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
  const lastIsOutro = scenes.length > 0 && scenes[scenes.length - 1]?.archetype === "outro_summary";
  const showWatermark = spec.showWatermark !== false && hasLogo && !(scenes.length === 1 && lastIsOutro);
  const watermarkDur = totalDur;

  let sceneMarkup = "";
  let sceneAnimJs = "";

  scenes.forEach((sc, sIdx) => {
    const start = Number(sc.startSec || 0);
    const dur = Math.max(1.0, Number(sc.durationSec || totalDur));
    const spStart = Number(sc.speechStartSec || start + 0.15);
    const spEnd = Number(sc.speechEndSec || start + dur - 0.5);
    const isLast = sIdx === scenes.length - 1;
    const innerId = `scene_${sIdx}_inner`;
    const endFadeAt = isLast ? Math.max(spEnd + 0.6, totalDur - 0.85) : Math.max(start + 0.4, start + dur - 0.25);
    const fadeDur = isLast ? 0.8 : 0.22;

    sceneMarkup += `
      <div id="scene_${sIdx}" class="clip scene-layer" data-start="${start.toFixed(3)}" data-duration="${dur.toFixed(3)}" data-track-index="1">
        <div id="${innerId}" class="scene-inner">
          ${renderSceneMarkup(sc, sIdx, spec, W, H, isVertical)}
        </div>
      </div>`;

    const outroPulseJs = isLast && sc.archetype === "outro_summary"
      ? `tl.to("#s${sIdx}_cta_pill", { boxShadow: "0 0 42px rgba(102,252,241,0.58), 0 0 18px rgba(16,185,129,0.45)", scale: 1.03, duration: 0.72, yoyo: true, repeat: 2, ease: "sine.inOut" }, ${(start + 0.55).toFixed(3)});`
      : "";

    sceneAnimJs += `
      tl.fromTo("#${innerId}", { opacity: 0 }, { opacity: 1, duration: 0.25, ease: "power2.out" }, ${start.toFixed(3)});
      scheduleSceneEls("#${innerId}", ${start.toFixed(3)}, ${spStart.toFixed(3)}, ${spEnd.toFixed(3)});
      ${outroPulseJs}
      tl.to("#${innerId}", { opacity: 0, duration: ${fadeDur.toFixed(2)}, ease: "power2.in" }, ${endFadeAt.toFixed(3)});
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
          <div id="cap_${cIdx}_inner" class="cap-box">${esc(cap.text)}</div>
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
         <div class="hud-badge">${esc(spec.badge || "SYSTEM DESIGN")}</div>
       </header>`
    : "";

  const logoMarkup = showWatermark
    ? `<div id="dc_corner_logo" class="clip logo-badge-wrap" data-start="0" data-duration="${watermarkDur.toFixed(3)}" data-track-index="4">
         <img src="assets/distributed_craft_logo.png" alt="Distributed Craft" class="logo-badge" />
       </div>`
    : "";

  const fadeOutStart = Math.max(0.5, totalDur - 0.8);
  const logoFadeJs = showWatermark
    ? `tl.to("#dc_corner_logo", { opacity: 0, duration: 0.8, ease: "power2.in" }, ${fadeOutStart.toFixed(3)});`
    : "";
  const endBlackoutJs = `tl.fromTo("#end_blackout", { opacity: 0 }, { opacity: 1, duration: 0.8, ease: "power2.inOut" }, ${fadeOutStart.toFixed(3)});`;

  return `<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=${W}, height=${H}" />
    <script src="assets/gsap.min.js"></script>
    <style>
      :root {
        --bg: #07080c;
        --cyan: #66fcf1;
        --emerald: #10b981;
        --ink: #f8fafc;
        --muted: #94a3b8;
        --font-ui: "Inter", "Noto Sans", "Liberation Sans", "DejaVu Sans", sans-serif;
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
      .anim-el, .flow-line { opacity: 0; }
      .logo-badge-wrap {
        position: absolute;
        right: 28px;
        bottom: 24px;
        z-index: 80;
        pointer-events: none;
      }
      .logo-badge {
        width: 44px;
        height: 44px;
        border-radius: 50%;
        object-fit: cover;
        border: 1.5px solid rgba(102, 252, 241, 0.45);
        box-shadow: 0 4px 16px rgba(0, 0, 0, 0.45);
        opacity: 0.86;
        display: block;
      }
      .abs { position: absolute; }
      .pill {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        border-radius: 999px;
        font-weight: 700;
        color: #f8fafc;
        white-space: nowrap;
      }
      .scene-pill-title {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        padding: ${isVertical ? "14px 36px" : "15px 44px"};
        border-radius: 999px;
        background: rgba(13, 20, 31, 0.88);
        border: 2.5px solid #66fcf1;
        box-shadow: 0 0 28px rgba(102, 252, 241, 0.16);
        color: #f8fafc;
        font-size: ${isVertical ? 32 : 36}px;
        font-weight: 800;
        letter-spacing: 0.05em;
        white-space: nowrap;
      }
      .glass-card {
        border-radius: 24px;
        background: rgba(14, 20, 31, 0.80);
        backdrop-filter: blur(14px);
        border: 2.5px solid rgba(102, 252, 241, 0.55);
        box-shadow: 0 14px 36px rgba(0, 0, 0, 0.48);
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        padding: 20px;
      }
      .hud-header {
        position: absolute; left: 0; right: 0; top: ${isVertical ? 120 : 42}px;
        display: flex; justify-content: center; z-index: 25;
      }
      .hud-badge {
        padding: 10px 26px; border-radius: 999px;
        background: rgba(14, 20, 31, 0.88); border: 2px solid #10b981;
        color: #66fcf1; font-size: 21px; font-weight: 800; letter-spacing: 0.08em;
      }
      .caption-host {
        position: absolute; left: 0; right: 0; bottom: ${isVertical ? 200 : 48}px;
        display: flex; justify-content: center; pointer-events: none; z-index: 40;
      }
      .cap-item { display: flex; justify-content: center; width: 100%; }
      .cap-box {
        max-width: ${Math.round(W * 0.80)}px; padding: 14px 28px; border-radius: 14px;
        background: rgba(7, 8, 12, 0.90); border: 1.5px solid rgba(102, 252, 241, 0.25);
        color: #f8fafc; font-size: ${isVertical ? 28 : 24}px; font-weight: 700;
        line-height: 1.32; text-align: center;
      }
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="${totalDur.toFixed(3)}" data-width="${W}" data-height="${H}" data-fps="${fps}">
      ${bgGridSvg(W, H)}
      ${hudMarkup}
      <div id="scenes_host" data-track-kind="graphics">
        ${sceneMarkup}
      </div>
      ${showCaptions ? `<div id="captions_host" class="caption-host" data-track-kind="captions">${captionMarkup}</div>` : ""}
      ${logoMarkup}
      <div id="end_blackout" style="position:absolute;inset:0;background:#000000;opacity:0;pointer-events:none;z-index:95;"></div>
      ${audioMarkup}
    </div>
    <script>
      window.__timelines = window.__timelines || {};
      const tl = gsap.timeline({ paused: true });

      function scheduleSceneEls(sel, start, spStart, spEnd) {
        const els = Array.from(document.querySelectorAll(sel + " .anim-el"));
        const lines = Array.from(document.querySelectorAll(sel + " .flow-line"));
        const span = Math.max(0.8, Math.min(3.4, (spEnd - spStart) * 0.45));
        let unpinnedIdx = 0;
        const unpinnedCount = els.filter((el) => !el.dataset.revealAt && !el.id.endsWith("_hdr")).length;
        els.forEach((el) => {
          let at = start + 0.04;
          if (el.id.endsWith("_hdr")) {
            at = start + 0.02;
          } else if (el.dataset.revealAt) {
            at = Math.max(start + 0.04, Number(el.dataset.revealAt));
          } else {
            const frac = unpinnedCount > 1 ? unpinnedIdx / unpinnedCount : 0;
            at = spStart + 0.06 + frac * span;
            unpinnedIdx += 1;
          }
          tl.fromTo(el, { opacity: 0, y: 16, scale: 0.97 }, { opacity: 1, y: 0, scale: 1, duration: 0.36, ease: "power3.out" }, at);
        });
        lines.forEach((ln, idx) => {
          const lineAt = ln.dataset.revealAt
            ? Math.max(start + 0.04, Number(ln.dataset.revealAt) - 0.04)
            : (spStart + 0.10 + idx * 0.20);
          tl.fromTo(ln, { opacity: 0 }, { opacity: 0.92, duration: 0.32, ease: "power2.out" }, lineAt);
          tl.to(ln, { strokeDashoffset: -36, duration: Math.max(1.0, spEnd - lineAt), ease: "none" }, lineAt);
        });
      }

      ${sceneAnimJs}
      ${captionAnimJs}
      ${logoFadeJs}
      ${endBlackoutJs}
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
  const fallbackLogo = path.resolve(__dirname, "..", "..", "static", "distributed_craft_logo.png");
  const logoSrc = spec.logoPath && fs.existsSync(spec.logoPath) ? spec.logoPath : (fs.existsSync(fallbackLogo) ? fallbackLogo : "");
  if (logoSrc) {
    fs.copyFileSync(logoSrc, path.join(assetsDir, "distributed_craft_logo.png"));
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
