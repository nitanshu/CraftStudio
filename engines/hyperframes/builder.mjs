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
  // Preserve full phrases containing currency/units/percentages so figures never clip mid-phrase.
  const hasMetricOrCurrency = /[₹$€£%]|\bLPA\b|\bYoY\b/i.test(cleaned);
  const limit = hasMetricOrCurrency ? Math.max(maxWords, 9) : maxWords;
  const tokens = cleaned.split(" ");
  const kept = [];
  let count = 0;
  for (const tok of tokens) {
    const isConn = ["->", "→", "&", "/", "•", "-"].includes(tok);
    if (!isConn) {
      if (count >= limit) break;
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
    const norm = clean.toLowerCase().replace(/[^\p{L}\p{M}\p{N}]+/gu, "");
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
    const norm = label.toLowerCase().replace(/[^\p{L}\p{M}\p{N}]+/gu, "");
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
  // Replace generic 2-letter monogram pills ("PE", "HI", etc.) with crisp topic-matched SVG icons.
  return box(useCaseIconSvg(label, color));
}

/* ── Kids Study Studio SVGs & Storybook Background ── */

function paperBgSvg(W, H) {
  const step = 48;
  const hLines = [];
  for (let y = 96; y < H; y += step) {
    hLines.push(`<line x1="0" y1="${y}" x2="${W}" y2="${y}" stroke="#94a3b8" stroke-opacity="0.16" stroke-width="1"/>`);
  }
  const vLines = [];
  for (let x = 96; x < W; x += step * 2) {
    vLines.push(`<line x1="${x}" y1="0" x2="${x}" y2="${H}" stroke="#94a3b8" stroke-opacity="0.10" stroke-width="1"/>`);
  }
  return `<svg class="bg-wave" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" fill="none">
    <defs>
      <radialGradient id="paperVignette" cx="50%" cy="48%" r="68%">
        <stop offset="0%" stop-color="#fffdf8" stop-opacity="0.72"/>
        <stop offset="72%" stop-color="#f5efe0" stop-opacity="0.88"/>
        <stop offset="100%" stop-color="#e8dec6" stop-opacity="0.96"/>
      </radialGradient>
    </defs>
    <rect width="${W}" height="${H}" fill="#f5efe0"/>
    <rect width="${W}" height="${H}" fill="url(#paperVignette)"/>
    ${hLines.join("")}${vLines.join("")}
    <rect x="28" y="24" width="${W - 56}" height="${H - 48}" rx="14" stroke="#334155" stroke-opacity="0.22" stroke-width="2.5" stroke-dasharray="12 6"/>
  </svg>`;
}

function kidsBgSvg(W, H) {
  return `<svg class="bg-wave" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" fill="none">
    <defs>
      <radialGradient id="kidsSunGlow" cx="50%" cy="38%" r="65%">
        <stop offset="0%" stop-color="#fef9c3" stop-opacity="0.72"/>
        <stop offset="55%" stop-color="#fffdf7" stop-opacity="0.92"/>
        <stop offset="100%" stop-color="#f0f9ff" stop-opacity="1"/>
      </radialGradient>
    </defs>
    <rect width="${W}" height="${H}" fill="#fffdf7"/>
    <rect width="${W}" height="${H}" fill="url(#kidsSunGlow)"/>
    <circle cx="140" cy="140" r="95" fill="#fde68a" fill-opacity="0.28"/>
    <circle cx="${W - 140}" cy="150" r="110" fill="#bae6fd" fill-opacity="0.30"/>
    <circle cx="180" cy="${H - 130}" r="120" fill="#bbf7d0" fill-opacity="0.28"/>
    <circle cx="${W - 190}" cy="${H - 140}" r="90" fill="#fbcfe8" fill-opacity="0.25"/>
  </svg>`;
}

function kidsObjectSvg(kind = "apple", size = 56, color = "#ef4444") {
  const k = String(kind || "apple").toLowerCase();
  if (k === "star") {
    return `<svg width="${size}" height="${size}" viewBox="0 0 64 64" fill="none">
      <polygon points="32,6 39.5,22.5 58,24.8 44.2,37.4 47.8,55.5 32,46.4 16.2,55.5 19.8,37.4 6,24.8 24.5,22.5" fill="#fbbf24" stroke="#d97706" stroke-width="3" stroke-linejoin="round"/>
      <circle cx="27" cy="29" r="2.2" fill="#78350f"/><circle cx="37" cy="29" r="2.2" fill="#78350f"/>
      <path d="M27,36 Q32,40 37,36" stroke="#78350f" stroke-width="2.4" stroke-linecap="round"/>
    </svg>`;
  }
  if (k === "ball") {
    return `<svg width="${size}" height="${size}" viewBox="0 0 64 64" fill="none">
      <circle cx="32" cy="32" r="24" fill="#38bdf8" stroke="#0369a1" stroke-width="3"/>
      <path d="M12,24 Q32,36 52,24" stroke="#fef08a" stroke-width="4" stroke-linecap="round"/>
      <path d="M14,42 Q32,30 50,42" stroke="#ffffff" stroke-width="3.5" stroke-linecap="round"/>
    </svg>`;
  }
  if (k === "cat") {
    return `<svg width="${size}" height="${size}" viewBox="0 0 64 64" fill="none">
      <polygon points="14,24 18,8 29,18" fill="#fb923c" stroke="#9a3412" stroke-width="2.5" stroke-linejoin="round"/>
      <polygon points="50,24 46,8 35,18" fill="#fb923c" stroke="#9a3412" stroke-width="2.5" stroke-linejoin="round"/>
      <circle cx="32" cy="35" r="20" fill="#fdba74" stroke="#9a3412" stroke-width="2.8"/>
      <circle cx="25" cy="32" r="2.6" fill="#431407"/><circle cx="39" cy="32" r="2.6" fill="#431407"/>
      <polygon points="32,37 29,40 35,40" fill="#ec4899"/>
      <path d="M26,43 Q32,47 38,43" stroke="#431407" stroke-width="2.3" stroke-linecap="round"/>
    </svg>`;
  }
  if (k === "heart") {
    return `<svg width="${size}" height="${size}" viewBox="0 0 64 64" fill="none">
      <path d="M32,54 C14,41 8,30 8,21 C8,13 14.5,8 22,8 C27,8 30.5,11 32,14.5 C33.5,11 37,8 42,8 C49.5,8 56,13 56,21 C56,30 50,41 32,54 Z" fill="#f472b6" stroke="#be185d" stroke-width="3"/>
    </svg>`;
  }
  if (k === "sun") {
    return `<svg width="${size}" height="${size}" viewBox="0 0 64 64" fill="none">
      <circle cx="32" cy="32" r="15" fill="#fde047" stroke="#ca8a04" stroke-width="3"/>
      <path d="M32,6 V13 M32,51 V58 M6,32 H13 M51,32 H58 M14,14 L19,19 M45,45 L50,50 M50,14 L45,19 M19,45 L14,50" stroke="#f59e0b" stroke-width="3.5" stroke-linecap="round"/>
    </svg>`;
  }
  if (k === "book") {
    return `<svg width="${size}" height="${size}" viewBox="0 0 64 64" fill="none">
      <path d="M10,16 C18,13 26,14 32,19 C38,14 46,13 54,16 V49 C46,46 38,47 32,52 C26,47 18,46 10,49 Z" fill="#bfdbfe" stroke="#1d4ed8" stroke-width="3" stroke-linejoin="round"/>
      <line x1="32" y1="19" x2="32" y2="52" stroke="#1d4ed8" stroke-width="2.6"/>
    </svg>`;
  }
  // Default: friendly shiny apple
  return `<svg width="${size}" height="${size}" viewBox="0 0 64 64" fill="none">
    <path d="M32,16 C32,10 38,7 43,9 C42,14 37,17 32,16 Z" fill="#22c55e" stroke="#15803d" stroke-width="2.2"/>
    <path d="M32,16 V11" stroke="#78350f" stroke-width="3" stroke-linecap="round"/>
    <path d="M32,19 C22,16 12,23 12,35 C12,48 21,57 29,57 C31,57 32,55.5 32,55.5 C32,55.5 33,57 35,57 C43,57 52,48 52,35 C52,23 42,16 32,19 Z" fill="${color === "#ef4444" ? "#ef4444" : "#f97316"}" stroke="#991b1b" stroke-width="2.8"/>
    <ellipse cx="22" cy="29" rx="3.5" ry="6" transform="rotate(-20 22 29)" fill="#ffffff" fill-opacity="0.45"/>
  </svg>`;
}

/* ── Data-Driven Obsidian Frosted-Glass Slide Layouts ── */

function cleanSceneTitle(raw, fallback, idx) {
  let s = String(raw ?? "")
    .replace(/^(?:opening\s*hook|hook|body\s*beat|case\s*study|scene|slide|step|part|boundary\s*condition|real\s*failure\s*mode|sign[- ]?in|my\s*take)(?:\s+#?\d+)?\s*[:\-–]\s*/i, "")
    .trim();
  const banned = new Set([
    "opening hook", "opening_hook", "hook", "opening", "intro", "introduction",
    "overview", "body beat", "body", "sign in", "my take", "boundary condition",
    "real failure mode", "failure mode", "close", "outro", "end screen",
  ]);
  if (!s || banned.has(s.toLowerCase())) {
    s = String(fallback || `SECTION ${idx + 1}`).trim();
  }
  const capped = capWords(s, 6);
  const dangling = new Set(["for", "and", "or", "of", "to", "with", "in", "on", "at", "by", "from", "the", "a", "an", "into", "vs"]);
  const parts = capped.split(/\s+/).filter(Boolean);
  while (parts.length > 1 && dangling.has(parts[parts.length - 1].toLowerCase().replace(/[,;:\-–.]+$/, ""))) {
    parts.pop();
  }
  return parts.join(" ").toUpperCase() || `SECTION ${idx + 1}`;
}

function renderSceneMarkup(sc, sIdx, spec, W, H, isVertical) {
  const isKids = spec.style === "kids_learning_2d";
  const isPaper = spec.style === "paper_sketch_2d";
  const inkAcc = (c, fallback = "#66fcf1") => {
    const raw = String(c || fallback).toLowerCase();
    if (!isPaper) return c || fallback;
    if (raw === "#10b981" || raw === "#16a34a") return "#047857";
    if (raw === "#f59e0b" || raw === "#d97706") return "#b45309";
    if (raw === "#ef4444" || raw === "#be123c") return "#be123c";
    return "#1d4ed8";
  };
  const arch = sc.archetype || "concept_pill_flow";
  const title = cleanSceneTitle(sc.title, spec.title || "OVERVIEW", sIdx);
  const kps = explicitItemsFor(sc, 6);
  const nodes = explicitNodesFor(sc, 6).map((nd) => ({ ...nd, accent: inkAcc(nd.accent) }));
  const reveals = Array.isArray(sc.revealTimes) ? sc.revealTimes : [];
  const revealAttr = (i) => (reveals[i] !== undefined ? `data-reveal-at="${Number(reveals[i]).toFixed(3)}"` : "");
  const stageTop = isVertical ? 220 : 0;
  const stageH = isVertical ? 1320 : H;
  const cx = Math.round(W / 2);
  const cy = Math.round(stageTop + stageH / 2);
  const pfx = `s${sIdx}`;

  const heading = (txt, y, accent = "#66fcf1") =>
    isKids
      ? `<div id="${pfx}_hdr" class="abs anim-el" style="left:0;right:0;top:${y}px;display:flex;justify-content:center;">
           <div class="kids-pill-title" style="border-color:${accent};max-width:${Math.round(W * 0.88)}px;">${esc(txt)}</div>
         </div>`
      : `<div id="${pfx}_hdr" class="abs anim-el" style="left:0;right:0;top:${y}px;display:flex;justify-content:center;">
           <div class="scene-pill-title" style="border-color:${accent};max-width:${Math.round(W * 0.86)}px;">${esc(txt)}</div>
         </div>`;

  // KIDS ARCHETYPE A: VISUAL MATH ADDITION (e.g. 1 + 2 = 3)
  if (arch === "kids_math_add") {
    const m = sc.math || {};
    const a = Math.max(1, Math.min(8, Number(m.a) || 1));
    const b = Math.max(1, Math.min(8, Number(m.b) || 2));
    const res = Number(m.result) || (a + b);
    const itemKind = m.item || "apple";
    const renderItems = (count, sz) =>
      `<div style="display:flex;flex-wrap:wrap;justify-content:center;align-items:center;gap:14px;max-width:340px;">
        ${Array.from({ length: count }).map(() => kidsObjectSvg(itemKind, sz, "#ef4444")).join("")}
      </div>`;
    if (isVertical) {
      return `
        ${heading(title, stageTop + 55, "#0284c7")}
        <div id="${pfx}_eq" ${revealAttr(0)} class="abs anim-el kids-card" style="left:110px;right:110px;top:${stageTop + 175}px;height:130px;border-color:#f59e0b;flex-direction:row;gap:24px;">
          <span style="font-size:62px;font-weight:900;color:#0284c7;">${a}</span>
          <span style="font-size:56px;font-weight:900;color:#f59e0b;">+</span>
          <span style="font-size:62px;font-weight:900;color:#ec4899;">${b}</span>
          <span style="font-size:56px;font-weight:900;color:#64748b;">=</span>
          <span style="font-size:68px;font-weight:900;color:#16a34a;">${res}</span>
        </div>
        <div id="${pfx}_g1" ${revealAttr(0)} class="abs anim-el kids-card" style="left:110px;right:110px;top:${stageTop + 340}px;height:240px;border-color:#0284c7;gap:14px;">
          ${renderItems(a, 62)}
          <div style="font-size:32px;font-weight:900;color:#0284c7;">${a}</div>
        </div>
        <div id="${pfx}_g2" ${revealAttr(1)} class="abs anim-el kids-card" style="left:110px;right:110px;top:${stageTop + 615}px;height:240px;border-color:#ec4899;gap:14px;">
          ${renderItems(b, 62)}
          <div style="font-size:32px;font-weight:900;color:#ec4899;">+ ${b}</div>
        </div>
        <div id="${pfx}_res" ${revealAttr(2)} class="abs anim-el kids-card" style="left:110px;right:110px;top:${stageTop + 890}px;height:270px;border-color:#16a34a;background:#f0fdf4;gap:14px;">
          ${renderItems(res, 56)}
          <div style="font-size:38px;font-weight:900;color:#15803d;">= ${res} Total!</div>
        </div>`;
    }
    return `
      ${heading(title, 72, "#0284c7")}
      <div id="${pfx}_g1" ${revealAttr(0)} class="abs anim-el kids-card" style="left:120px;top:245px;width:420px;height:420px;border-color:#0284c7;gap:24px;">
        <div style="font-size:24px;font-weight:800;color:#0284c7;text-transform:uppercase;">First Group</div>
        ${renderItems(a, a > 4 ? 58 : 78)}
        <div style="font-size:64px;font-weight:900;color:#0284c7;">${a}</div>
      </div>
      <div id="${pfx}_plus" ${revealAttr(1)} class="abs anim-el" style="left:555px;top:405px;width:90px;height:90px;border-radius:50%;background:#fef3c7;border:4px solid #f59e0b;display:flex;align-items:center;justify-content:center;font-size:56px;font-weight:900;color:#d97706;">+</div>
      <div id="${pfx}_g2" ${revealAttr(1)} class="abs anim-el kids-card" style="left:660px;top:245px;width:420px;height:420px;border-color:#ec4899;gap:24px;">
        <div style="font-size:24px;font-weight:800;color:#db2777;text-transform:uppercase;">Add More</div>
        ${renderItems(b, b > 4 ? 58 : 78)}
        <div style="font-size:64px;font-weight:900;color:#db2777;">${b}</div>
      </div>
      <div id="${pfx}_eqsym" ${revealAttr(2)} class="abs anim-el" style="left:1095px;top:405px;width:90px;height:90px;border-radius:50%;background:#dcfce7;border:4px solid #16a34a;display:flex;align-items:center;justify-content:center;font-size:56px;font-weight:900;color:#15803d;">=</div>
      <div id="${pfx}_res" ${revealAttr(2)} class="abs anim-el kids-card" style="left:1200px;top:220px;width:590px;height:470px;border-width:5px;border-color:#16a34a;background:#f0fdf4;gap:22px;">
        <div style="font-size:26px;font-weight:900;color:#15803d;text-transform:uppercase;">All Together!</div>
        ${renderItems(res, res > 6 ? 54 : 68)}
        <div style="font-size:74px;font-weight:900;color:#15803d;">${res}</div>
      </div>
      <div id="${pfx}_eqbar" ${revealAttr(2)} class="abs anim-el" style="left:0;right:0;top:760px;display:flex;justify-content:center;">
        <div style="padding:20px 64px;border-radius:999px;background:#ffffff;border:4px solid #f59e0b;box-shadow:0 12px 30px rgba(245,158,11,0.18);font-size:56px;font-weight:900;color:#0f172a;letter-spacing:0.06em;">
          ${a}  +  ${b}  =  <span style="color:#16a34a;">${res}</span>
        </div>
      </div>`;
  }

  // KIDS ARCHETYPE B: ALPHABET / PHONICS / POLITE WORD FLASHCARDS
  if (arch === "kids_alphabet_cards") {
    const cards = Array.isArray(sc.cards) && sc.cards.length
      ? sc.cards.slice(0, 4)
      : kps.slice(0, 4).map((kp, i) => ({ badge: String(i + 1), word: kp, sub: "", icon: "star", color: ["#ef4444", "#0284c7", "#f59e0b", "#16a34a"][i % 4] }));
    const count = cards.length;
    if (isVertical) {
      return `
        ${heading(title, stageTop + 55, "#ef4444")}
        ${cards.map((cd, i) => {
          const col = cd.color || "#0284c7";
          return `
            <div id="${pfx}_ac${i}" ${revealAttr(i)} class="abs anim-el kids-card" style="left:110px;right:110px;top:${stageTop + 190 + i * 235}px;height:205px;border-color:${col};flex-direction:row;justify-content:flex-start;padding:0 36px;gap:28px;">
              <div style="width:120px;height:120px;border-radius:26px;background:${col}1a;border:3px solid ${col};display:flex;align-items:center;justify-content:center;font-size:54px;font-weight:900;color:${col};flex-shrink:0;">${esc(cd.badge || "")}</div>
              <div style="flex:1;">
                <div style="font-size:44px;font-weight:900;color:#0f172a;">${esc(cd.word || "")}</div>
                ${cd.sub ? `<div style="font-size:22px;font-weight:800;color:${col};margin-top:4px;">${esc(cd.sub)}</div>` : ""}
              </div>
              ${kidsObjectSvg(cd.icon || "star", 86, col)}
            </div>`;
        }).join("")}`;
    }
    const cols = count <= 2 ? 2 : (count === 3 ? 3 : 2);
    const rows = Math.ceil(count / cols);
    const cardW = cols === 2 ? 710 : 500;
    const cardH = rows === 1 ? 520 : 285;
    const gapX = 56;
    const gapY = 44;
    const startX = Math.round((W - (cols * cardW + (cols - 1) * gapX)) / 2);
    const startY = rows === 1 ? 280 : 235;
    return `
      ${heading(title, 76, "#ef4444")}
      ${cards.map((cd, i) => {
        const col = cd.color || "#0284c7";
        const c = i % cols;
        const r = Math.floor(i / cols);
        const x = startX + c * (cardW + gapX);
        const y = startY + r * (cardH + gapY);
        return `
          <div id="${pfx}_ac${i}" ${revealAttr(i)} class="abs anim-el kids-card" style="left:${x}px;top:${y}px;width:${cardW}px;height:${cardH}px;border-width:4px;border-color:${col};flex-direction:${rows === 1 ? "column" : "row"};justify-content:${rows === 1 ? "center" : "flex-start"};padding:${rows === 1 ? "32px" : "0 38px"};gap:${rows === 1 ? "24px" : "28px"};">
            <div style="width:${rows === 1 ? 150 : 124}px;height:${rows === 1 ? 150 : 124}px;border-radius:30px;background:${col}1a;border:3.5px solid ${col};display:flex;align-items:center;justify-content:center;font-size:${rows === 1 ? 66 : 54}px;font-weight:900;color:${col};flex-shrink:0;">${esc(cd.badge || "")}</div>
            <div style="text-align:${rows === 1 ? "center" : "left"};flex:${rows === 1 ? "0" : "1"};">
              <div style="font-size:${rows === 1 ? 52 : 42}px;font-weight:900;color:#0f172a;">${esc(cd.word || "")}</div>
              ${cd.sub ? `<div style="font-size:22px;font-weight:800;color:${col};margin-top:6px;">${esc(cd.sub)}</div>` : ""}
            </div>
            ${kidsObjectSvg(cd.icon || "star", rows === 1 ? 112 : 94, col)}
          </div>`;
      }).join("")}`;
  }

  // KIDS ARCHETYPE C: COUNTING DOTS / OBJECTS GRID (1, 2, 3...)
  if (arch === "kids_counting_grid") {
    const tiles = Array.isArray(sc.cards) && sc.cards.length
      ? sc.cards.slice(0, 6)
      : kps.slice(0, 4).map((kp, i) => ({ num: i + 1, label: kp, icon: "star", color: ["#ef4444", "#0284c7", "#16a34a", "#f59e0b"][i % 4] }));
    const count = tiles.length;
    if (isVertical) {
      return `
        ${heading(title, stageTop + 55, "#16a34a")}
        ${tiles.map((tl, i) => {
          const n = Math.max(1, Math.min(8, Number(tl.num) || (i + 1)));
          const col = tl.color || "#0284c7";
          return `
            <div id="${pfx}_ct${i}" ${revealAttr(i)} class="abs anim-el kids-card" style="left:110px;right:110px;top:${stageTop + 195 + i * 265}px;height:230px;border-color:${col};flex-direction:row;padding:0 36px;gap:28px;">
              <div style="font-size:88px;font-weight:900;color:${col};min-width:90px;text-align:center;">${n}</div>
              <div style="flex:1;display:flex;flex-wrap:wrap;gap:12px;align-items:center;">
                ${Array.from({ length: n }).map(() => kidsObjectSvg(tl.icon || "apple", 60, col)).join("")}
              </div>
              <div style="font-size:32px;font-weight:800;color:#0f172a;">${esc(tl.label || "")}</div>
            </div>`;
        }).join("")}`;
    }
    const cardW = Math.min(460, Math.floor((1580 - Math.max(0, count - 1) * 48) / count));
    const gap = 48;
    const startX = Math.round((W - (count * cardW + (count - 1) * gap)) / 2);
    return `
      ${heading(title, 78, "#16a34a")}
      ${tiles.map((tl, i) => {
        const n = Math.max(1, Math.min(8, Number(tl.num) || (i + 1)));
        const col = tl.color || "#0284c7";
        const x = startX + i * (cardW + gap);
        return `
          <div id="${pfx}_ct${i}" ${revealAttr(i)} class="abs anim-el kids-card" style="left:${x}px;top:250px;width:${cardW}px;height:560px;border-width:4px;border-color:${col};gap:26px;padding:30px;">
            <div style="width:128px;height:128px;border-radius:50%;background:${col}1a;border:4px solid ${col};display:flex;align-items:center;justify-content:center;font-size:74px;font-weight:900;color:${col};">${n}</div>
            <div style="display:flex;flex-wrap:wrap;justify-content:center;gap:14px;min-height:140px;align-items:center;">
              ${Array.from({ length: n }).map(() => kidsObjectSvg(tl.icon || "apple", n > 3 ? 62 : 76, col)).join("")}
            </div>
            <div style="font-size:40px;font-weight:900;color:#0f172a;">${esc(tl.label || "")}</div>
          </div>`;
      }).join("")}`;
  }

  // KIDS ARCHETYPE D: ENGLISH SPEAKING DIALOGUE & REPEAT PRACTICE
  if (arch === "kids_english_speak") {
    const bubbles = Array.isArray(sc.cards) && sc.cards.length
      ? sc.cards.slice(0, 3)
      : kps.slice(0, 3).map((kp, i) => ({ role: i === 0 ? "ASK" : "REPLY", text: kp, color: i === 0 ? "#0284c7" : "#16a34a" }));
    return `
      ${heading(title, isVertical ? stageTop + 60 : 78, "#0284c7")}
      ${bubbles.map((bb, i) => {
        const col = bb.color || "#0284c7";
        const isRight = i === 1;
        const boxW = isVertical ? 840 : 1060;
        const boxX = isVertical ? Math.round((W - boxW) / 2) : (isRight ? 660 : 200);
        const boxY = (isVertical ? stageTop + 210 : 240) + i * (isVertical ? 260 : 210);
        if (String(bb.role || "").toUpperCase() === "PRACTICE") {
          return `
            <div id="${pfx}_sp${i}" ${revealAttr(i)} class="abs anim-el" style="left:0;right:0;top:${boxY + 18}px;display:flex;justify-content:center;">
              <div style="padding:22px 54px;border-radius:999px;background:#fef3c7;border:4px solid #f59e0b;box-shadow:0 10px 26px rgba(245,158,11,0.2);font-size:${isVertical ? 34 : 38}px;font-weight:900;color:#92400e;">
                🎤 ${esc(bb.text || "Say it out loud!")}
              </div>
            </div>`;
        }
        return `
          <div id="${pfx}_sp${i}" ${revealAttr(i)} class="abs anim-el kids-card" style="left:${boxX}px;top:${boxY}px;width:${boxW}px;height:165px;border-width:4px;border-color:${col};flex-direction:row;justify-content:flex-start;padding:0 42px;gap:28px;">
            <div style="padding:10px 22px;border-radius:16px;background:${col};color:#ffffff;font-size:22px;font-weight:900;letter-spacing:0.06em;">${esc(bb.role || "SAY")}</div>
            <div style="font-size:${isVertical ? 36 : 42}px;font-weight:900;color:#0f172a;">"${esc(bb.text || "")}"</div>
          </div>`;
      }).join("")}`;
  }

  // 1. INTRO HERO
  if (arch === "intro_hero") {
    const pills = kps.slice(0, 3);
    const pillTop = isVertical ? cy + 160 : 730;
    if (isKids) {
      return `
        <div class="abs anim-el" id="${pfx}_hub" style="left:${cx - 95}px;top:${isVertical ? cy - 300 : 175}px;width:190px;display:flex;justify-content:center;gap:14px;">
          ${kidsObjectSvg("star", 120, "#fbbf24")}
        </div>
        <div class="abs anim-el" id="${pfx}_main" style="left:${Math.round(W * 0.08)}px;right:${Math.round(W * 0.08)}px;top:${isVertical ? cy - 45 : 370}px;text-align:center;">
          <div style="font-size:${isVertical ? 66 : 82}px;font-weight:900;letter-spacing:-0.01em;color:#0f172a;line-height:1.12;">${esc(title)}</div>
          ${sc.subtitle ? `<div style="font-size:${isVertical ? 30 : 34}px;font-weight:800;color:#0284c7;margin-top:20px;">${esc(sc.subtitle)}</div>` : ""}
        </div>
        ${pills.length ? `<div class="abs" style="left:${Math.round(W * 0.08)}px;right:${Math.round(W * 0.08)}px;top:${pillTop - 30}px;display:flex;justify-content:center;flex-wrap:wrap;gap:22px;">
          ${pills.map((p, i) => `<div id="${pfx}_p${i}" ${revealAttr(i)} class="anim-el pill" style="background:#ffffff;border:3.5px solid ${["#ef4444", "#0284c7", "#16a34a"][i % 3]};color:#0f172a;padding:16px 36px;font-size:${isVertical ? 26 : 28}px;box-shadow:0 10px 24px rgba(15,23,42,0.08);">${esc(p)}</div>`).join("")}
        </div>` : ""}`;
    }
    return `
      <div class="abs anim-el" id="${pfx}_hub" style="left:${cx - 110}px;top:${isVertical ? cy - 280 : 185}px;width:220px;display:flex;justify-content:center;">
        ${networkHubSvg(isVertical ? 176 : 190, "#66fcf1")}
      </div>
      <div class="abs anim-el" id="${pfx}_main" style="left:${Math.round(W * 0.08)}px;right:${Math.round(W * 0.08)}px;top:${isVertical ? cy - 40 : 420}px;text-align:center;">
        <div style="font-size:${isVertical ? 64 : 78}px;font-weight:800;letter-spacing:-0.02em;color:var(--ink);line-height:1.12;">${esc(title)}</div>
        ${sc.subtitle ? `<div style="font-size:${isVertical ? 28 : 32}px;font-weight:600;color:#66fcf1;margin-top:20px;">${esc(sc.subtitle)}</div>` : ""}
      </div>
      ${pills.length ? `<div class="abs" style="left:${Math.round(W * 0.08)}px;right:${Math.round(W * 0.08)}px;top:${pillTop}px;display:flex;justify-content:center;flex-wrap:wrap;gap:20px;">
        ${pills.map((p, i) => `<div id="${pfx}_p${i}" ${revealAttr(i)} class="anim-el pill" style="background:rgba(15,22,34,0.85);border:2px solid ${i % 2 === 0 ? "#66fcf1" : "#10b981"};padding:15px 32px;font-size:${isVertical ? 24 : 26}px;">${esc(p)}</div>`).join("")}
      </div>` : ""}`;
  }

  // 2. COMPARISON / PARALLEL PILLARS SPLIT
  if (arch === "comparison_split") {
    const leftNode = nodes[0] || { label: kps[0] || title, sublabel: "" };
    const rightNode = nodes[1] || { label: kps[1] || "", sublabel: "" };
    if (!rightNode.label) {
      return `
        ${heading(title, 90, "#66fcf1")}
        <div id="${pfx}_single" class="abs anim-el glass-card" style="left:${cx - 340}px;top:310px;width:680px;height:460px;border-color:#66fcf1;gap:24px;">
          ${useCaseIconSvg(leftNode.label, "#66fcf1")}
          <div style="font-size:36px;font-weight:800;color:var(--ink);text-align:center;">${esc(leftNode.label)}</div>
        </div>`;
    }
    const splitText = `${title} ${leftNode.label} ${rightNode.label}`.toLowerCase();
    const isExplicitVs = sc.comparisonMode === "opposing" || /\b(vs|versus|before|after|legacy|slow|fast|swe|glassdoor|levels|disk|ram)\b/i.test(splitText);
    const badgeSymbol = isExplicitVs ? "VS" : "+";
    const leftBorder = isExplicitVs ? "#f59e0b" : "#38bdf8";
    const leftBg = isExplicitVs ? "rgba(26,20,16,0.78)" : "rgba(12,22,36,0.82)";
    if (isVertical) {
      return `
        ${heading(title, stageTop + 65, "#66fcf1")}
        <div id="${pfx}_left" ${revealAttr(0)} class="abs anim-el glass-card" style="left:110px;right:110px;top:${stageTop + 230}px;height:380px;border-color:${leftBorder};gap:18px;">
          ${leftNode.sublabel ? `<div class="pill" style="background:rgba(56,189,248,0.16);border:2px solid ${leftBorder};color:#e0f2fe;padding:8px 24px;font-size:22px;">${esc(leftNode.sublabel)}</div>` : ""}
          ${useCaseIconSvg(leftNode.label, leftBorder)}
          <div style="font-size:30px;font-weight:800;color:var(--ink);text-align:center;padding:0 24px;">${esc(leftNode.label)}</div>
        </div>
        <div id="${pfx}_right" ${revealAttr(1)} class="abs anim-el glass-card" style="left:110px;right:110px;top:${stageTop + 680}px;height:380px;border-color:#10b981;gap:18px;">
          ${rightNode.sublabel ? `<div class="pill" style="background:rgba(16,185,129,0.18);border:2px solid #10b981;color:#6ee7b7;padding:8px 24px;font-size:22px;">${esc(rightNode.sublabel)}</div>` : ""}
          ${useCaseIconSvg(rightNode.label, "#10b981")}
          <div style="font-size:30px;font-weight:800;color:var(--ink);text-align:center;padding:0 24px;">${esc(rightNode.label)}</div>
        </div>`;
    }
    return `
      ${heading(title, 88, "#66fcf1")}
      <div id="${pfx}_left" ${revealAttr(0)} class="abs anim-el glass-card" style="left:165px;top:250px;width:710px;height:610px;border-width:3px;border-color:${leftBorder};background:${leftBg};gap:28px;padding:40px;">
        ${leftNode.sublabel ? `<div class="pill" style="background:rgba(56,189,248,0.16);border:2px solid ${leftBorder};color:#e0f2fe;padding:12px 30px;font-size:24px;">${esc(leftNode.sublabel)}</div>` : ""}
        ${useCaseIconSvg(leftNode.label, leftBorder)}
        <div style="font-size:34px;font-weight:800;color:var(--ink);text-align:center;line-height:1.3;">${esc(leftNode.label)}</div>
      </div>
      <div id="${pfx}_vs" ${revealAttr(1)} class="abs anim-el" style="left:${cx - 46}px;top:508px;width:92px;height:92px;border-radius:50%;background:#0d141d;border:3px solid ${isExplicitVs ? "#66fcf1" : "#10b981"};display:flex;align-items:center;justify-content:center;font-size:${isExplicitVs ? 28 : 42}px;font-weight:900;color:${isExplicitVs ? "#66fcf1" : "#34d399"};box-shadow:0 0 24px rgba(102,252,241,0.22);">${badgeSymbol}</div>
      <div id="${pfx}_right" ${revealAttr(1)} class="abs anim-el glass-card" style="left:1045px;top:250px;width:710px;height:610px;border-width:3px;border-color:#10b981;background:rgba(12,26,24,0.82);gap:28px;padding:40px;box-shadow:0 0 36px rgba(16,185,129,0.16);">
        ${rightNode.sublabel ? `<div class="pill" style="background:rgba(16,185,129,0.18);border:2px solid #10b981;color:#6ee7b7;padding:12px 30px;font-size:24px;">${esc(rightNode.sublabel)}</div>` : ""}
        ${useCaseIconSvg(rightNode.label, "#10b981")}
        <div style="font-size:34px;font-weight:800;color:var(--ink);text-align:center;line-height:1.3;">${esc(rightNode.label)}</div>
      </div>`;
  }

  // 3. TOPIC-DRIVEN ARCHITECTURE ANATOMY SLOTS
  if (arch === "stacked_anatomy") {
    const slots = kps.slice(0, 6);
    if (!slots.length) return heading(title, 90, "#66fcf1");
    const ctxText = `${spec.title || ""} ${spec.topic || ""} ${sc.title || ""} ${slots.join(" ")}`.toLowerCase();
    const isCacheTopic = /\b(redis|memcache|in-ram|eviction|ttl)\b/.test(ctxText);
    const isFdeOrCareer = /\b(fde|forward deployed|client|security|salary|lpa|governance|production ai|system design)\b/.test(ctxText);
    const hubLabel = sc.hubLabel || (isCacheTopic ? "Key Lookup" : (isFdeOrCareer ? "Client Environment" : "System Design"));
    const slotTag = (lbl, i) => {
      if (sc.slotBadge) return sc.slotBadge;
      if (isCacheTopic) return "IN-RAM";
      const low = String(lbl || "").toLowerCase();
      if (low.includes("security") || low.includes("governance") || low.includes("compliance")) return "SECURITY";
      if (low.includes("ai") || low.includes("llm") || low.includes("genai")) return "PRODUCTION AI";
      if (low.includes("cloud") || low.includes("api") || low.includes("deploy")) return "PRODUCTION";
      return `PILLAR 0${i + 1}`;
    };
    if (isVertical) {
      const boxW = 840;
      const boxH = 140;
      const leftX = Math.round((W - boxW) / 2);
      return `
        ${heading(title, stageTop + 65, "#66fcf1")}
        <div id="${pfx}_kbox" class="abs anim-el glass-card" style="left:${cx - 190}px;top:${stageTop + 190}px;width:380px;height:110px;border-color:#66fcf1;flex-direction:row;gap:16px;">
          ${useCaseIconSvg(hubLabel, "#66fcf1")}
          <div style="font-size:28px;font-weight:800;color:#66fcf1;">${esc(hubLabel)}</div>
        </div>
        ${slots.map((lbl, i) => `
          <div id="${pfx}_l${i}" ${revealAttr(i)} class="abs anim-el glass-card" style="left:${leftX}px;top:${stageTop + 345 + i * 165}px;width:${boxW}px;height:${boxH}px;border-color:${i % 2 === 0 ? "#66fcf1" : "#10b981"};flex-direction:row;justify-content:flex-start;padding:0 36px;gap:24px;">
            <div style="width:44px;height:44px;border-radius:12px;background:rgba(102,252,241,0.14);border:2px solid #66fcf1;color:#66fcf1;font-size:22px;font-weight:900;display:flex;align-items:center;justify-content:center;">${i + 1}</div>
            <div style="font-size:32px;font-weight:800;color:var(--ink);">${esc(lbl)}</div>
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
      <div id="${pfx}_kbox" ${revealAttr(0)} class="abs anim-el glass-card" style="left:${keyX}px;top:${keyY}px;width:${keyW}px;height:${keyH}px;border-width:3px;border-color:#66fcf1;gap:14px;padding:18px;text-align:center;">
        ${useCaseIconSvg(hubLabel, "#66fcf1")}
        <div style="font-size:28px;font-weight:800;color:#66fcf1;line-height:1.2;">${esc(hubLabel)}</div>
      </div>
      ${slots.map((lbl, i) => {
        const y = startY + i * (slotH + gap);
        const col = i % 2 === 0 ? "#66fcf1" : "#10b981";
        return `
          <div id="${pfx}_l${i}" ${revealAttr(i)} class="abs anim-el glass-card" style="left:${slotX}px;top:${y}px;width:${slotW}px;height:${slotH}px;border-width:3px;border-color:${col};flex-direction:row;justify-content:space-between;padding:0 38px;">
            <div style="display:flex;align-items:center;gap:22px;max-width:540px;">
              <div style="width:46px;height:46px;border-radius:12px;background:rgba(102,252,241,0.12);border:2px solid ${col};color:${col};font-size:22px;font-weight:900;display:flex;align-items:center;justify-content:center;flex-shrink:0;">${i + 1}</div>
              <div style="font-size:32px;font-weight:800;color:var(--ink);line-height:1.2;">${esc(lbl)}</div>
            </div>
            <div style="font-size:17px;font-weight:700;color:${col};letter-spacing:0.06em;text-transform:uppercase;flex-shrink:0;">${esc(slotTag(lbl, i))}</div>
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
            <div style="font-size:${isVertical ? 32 : 34}px;font-weight:800;color:var(--ink);line-height:1.2;">${esc(lbl)}</div>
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
          <div style="font-size:28px;font-weight:800;color:var(--ink);">${esc(centerNode.label)}</div>
        </div>
        <div class="abs" style="left:100px;right:100px;top:${stageTop + 400}px;display:grid;grid-template-columns:1fr 1fr;gap:24px;">
          ${spokes.map((nd, i) => `
            <div id="${pfx}_n${i}" ${revealAttr(i + 1)} class="anim-el glass-card" style="padding:24px;border-color:${i % 2 === 0 ? "#66fcf1" : "#10b981"};gap:12px;">
              ${techBadgeSvg(nd.label, i % 2 === 0 ? "#66fcf1" : "#10b981")}
              <div style="font-size:26px;font-weight:800;color:var(--ink);">${esc(nd.label)}</div>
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
            <div style="font-size:28px;font-weight:800;color:var(--ink);">${esc(nd.label)}</div>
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
          <div style="font-size:28px;font-weight:800;color:var(--ink);">${esc(primary.label)}</div>
        </div>
        ${shards.map((sh, i) => `
          <div id="${pfx}_sh${i}" ${revealAttr(i + 1)} class="abs anim-el glass-card" style="left:110px;right:110px;top:${stageTop + 420 + i * 210}px;height:170px;border-color:#10b981;flex-direction:row;padding:0 32px;gap:24px;">
            ${serverStackSvg(72, 84, "#10b981")}
            <div>
              <div style="font-size:28px;font-weight:800;color:var(--ink);">${esc(sh.label)}</div>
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
          <div style="font-size:28px;font-weight:800;color:var(--ink);">${esc(primary.label)}</div>
          ${primary.sublabel ? `<div style="font-size:18px;font-weight:700;color:#66fcf1;margin-top:4px;">${esc(primary.sublabel)}</div>` : ""}
        </div>
      </div>
      ${shards.map((sh, i) => {
        const x = startX + i * (shardW + gap);
        const col = i % 2 === 0 ? "#10b981" : "#66fcf1";
        return `
          <div id="${pfx}_sh${i}" ${revealAttr(i + 1)} class="abs anim-el glass-card" style="left:${x}px;top:${shardY}px;width:${shardW}px;height:${shardH}px;border-width:3px;border-color:${col};gap:16px;padding:24px;">
            ${serverStackSvg(88, 100, col)}
            <div style="font-size:28px;font-weight:800;color:var(--ink);text-align:center;">${esc(sh.label)}</div>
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
          <div style="font-size:28px;font-weight:800;color:var(--ink);">${esc(primary.label)}</div>
        </div>
        ${repList.map((rp, i) => `
          <div id="${pfx}_rep${i}" ${revealAttr(i + 1)} class="abs anim-el glass-card" style="left:110px;right:110px;top:${stageTop + 440 + i * 200}px;height:165px;border-color:#10b981;flex-direction:row;gap:20px;">
            ${serverStackSvg(70, 80, "#10b981")}
            <div style="font-size:28px;font-weight:800;color:var(--ink);">${esc(rp.label)}</div>
          </div>`).join("")}
        ${diskNode ? `
          <div id="${pfx}_disk" ${revealAttr(repList.length + 1)} class="abs anim-el glass-card" style="left:110px;right:110px;top:${stageTop + 440 + repList.length * 200}px;height:165px;border-color:#38bdf8;flex-direction:row;gap:20px;">
            ${diskDriveSvg(70, 78, "#38bdf8")}
            <div style="font-size:28px;font-weight:800;color:var(--ink);">${esc(diskNode.label)}</div>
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
        <div style="font-size:32px;font-weight:800;color:var(--ink);">${esc(primary.label)}</div>
      </div>
      ${repList.map((rp, i) => {
        const y = repStartY + i * (repH + repGap);
        return `
          <div id="${pfx}_rep${i}" ${revealAttr(i + 1)} class="abs anim-el glass-card" style="left:${repX}px;top:${y}px;width:${repW}px;height:${repH}px;border-width:3px;border-color:#10b981;flex-direction:row;gap:24px;padding:0 34px;">
            ${serverStackSvg(72, 82, "#10b981")}
            <div>
              <div style="font-size:28px;font-weight:800;color:var(--ink);">${esc(rp.label)}</div>
              ${rp.sublabel ? `<div style="font-size:18px;font-weight:700;color:#10b981;margin-top:4px;">${esc(rp.sublabel)}</div>` : ""}
            </div>
          </div>`;
      }).join("")}
      ${diskNode ? `
        <div id="${pfx}_disk" ${revealAttr(repList.length + 1)} class="abs anim-el glass-card" style="left:${diskX}px;top:${diskY}px;width:${diskW}px;height:${diskH}px;border-width:3px;border-color:#38bdf8;flex-direction:row;gap:22px;padding:0 34px;">
          ${diskDriveSvg(76, 84, "#38bdf8")}
          <div>
            <div style="font-size:28px;font-weight:800;color:var(--ink);">${esc(diskNode.label)}</div>
            ${diskNode.sublabel ? `<div style="font-size:18px;font-weight:700;color:#38bdf8;margin-top:4px;">${esc(diskNode.sublabel)}</div>` : ""}
          </div>
        </div>` : ""}`;
  }

  // 8. SINGLE CLEAN END SCREEN (Channel Logo + Subscribe CTA)
  if (arch === "outro_summary") {
    const ctaText = String(spec.outroCta || "Subscribe to Distributed Craft for more backend deep dives.").trim();
    if (isKids) {
      return `
        <div id="${pfx}_endcard" class="abs anim-el" style="left:0;right:0;top:${isVertical ? stageTop + 280 : 235}px;display:flex;flex-direction:column;align-items:center;gap:30px;padding:0 80px;">
          <div style="width:${isVertical ? 168 : 188}px;height:${isVertical ? 168 : 188}px;border-radius:50%;padding:6px;background:linear-gradient(135deg,#0284c7 0%,#16a34a 100%);box-shadow:0 12px 36px rgba(2,132,199,0.28);">
            <img src="assets/distributed_craft_logo.png" alt="Distributed Craft" style="width:100%;height:100%;border-radius:50%;object-fit:cover;background:#ffffff;" onerror="this.style.display='none'" />
          </div>
          <div style="font-size:${isVertical ? 54 : 64}px;font-weight:900;letter-spacing:0.04em;color:#0f172a;text-align:center;">${esc(title)}</div>
          <div id="${pfx}_cta_pill" style="padding:${isVertical ? "20px 34px" : "22px 46px"};border-radius:999px;background:#fef3c7;border:4px solid #f59e0b;box-shadow:0 10px 28px rgba(245,158,11,0.22);font-size:${isVertical ? 26 : 30}px;font-weight:900;color:#92400e;text-align:center;">
            ${esc(ctaText)}
          </div>
        </div>`;
    }
    if (isPaper) {
      return `
        <div id="${pfx}_endcard" class="abs anim-el" style="left:0;right:0;top:${isVertical ? stageTop + 290 : 255}px;display:flex;flex-direction:column;align-items:center;gap:34px;padding:0 80px;">
          <div style="width:${isVertical ? 168 : 188}px;height:${isVertical ? 168 : 188}px;border-radius:50%;padding:6px;background:linear-gradient(135deg,#1e293b 0%,#b45309 100%);box-shadow:5px 5px 0 rgba(30,41,59,0.28);">
            <img src="assets/distributed_craft_logo.png" alt="Distributed Craft" style="width:100%;height:100%;border-radius:50%;object-fit:cover;background:#fffdf8;" onerror="this.style.display='none'" />
          </div>
          <div style="font-size:${isVertical ? 56 : 64}px;font-weight:900;letter-spacing:0.06em;color:var(--ink);text-align:center;">${esc(title)}</div>
          <div id="${pfx}_cta_pill" style="padding:${isVertical ? "20px 34px" : "22px 46px"};border-radius:14px;background:#fffdf8;border:3px solid #1e293b;box-shadow:5px 5px 0 rgba(30,41,59,0.78);font-size:${isVertical ? 26 : 30}px;font-weight:800;color:#1e293b;text-align:center;">
            ${esc(ctaText)}
          </div>
        </div>`;
    }
    return `
      <div id="${pfx}_endcard" class="abs anim-el" style="left:0;right:0;top:${isVertical ? stageTop + 290 : 255}px;display:flex;flex-direction:column;align-items:center;gap:34px;padding:0 80px;">
        <div style="width:${isVertical ? 168 : 188}px;height:${isVertical ? 168 : 188}px;border-radius:50%;padding:6px;background:linear-gradient(135deg,#66fcf1 0%,#10b981 100%);box-shadow:0 0 56px rgba(102,252,241,0.32);">
          <img src="assets/distributed_craft_logo.png" alt="Distributed Craft" style="width:100%;height:100%;border-radius:50%;object-fit:cover;background:#07080c;" onerror="this.style.display='none'" />
        </div>
        <div style="font-size:${isVertical ? 56 : 64}px;font-weight:900;letter-spacing:0.06em;color:var(--ink);text-align:center;">${esc(title)}</div>
        <div id="${pfx}_cta_pill" style="padding:${isVertical ? "20px 34px" : "22px 46px"};border-radius:999px;background:rgba(15,24,36,0.94);border:2.5px solid #66fcf1;box-shadow:0 0 24px rgba(102,252,241,0.22);font-size:${isVertical ? 26 : 30}px;font-weight:700;color:#66fcf1;text-align:center;">
          ${esc(ctaText)}
        </div>
      </div>`;
  }

  // 9. HORIZONTAL / VERTICAL FLOW PIPELINE (e.g. Request -> Event Loop -> Instant Response)
  const flowNodes = nodes;
  if (!flowNodes.length) return heading(title, 90, inkAcc("#66fcf1"));
  const accents = isPaper ? ["#1d4ed8", "#047857", "#b45309"] : ["#66fcf1", "#10b981", "#38bdf8"];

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
              <div style="font-size:32px;font-weight:800;color:var(--ink);margin-top:4px;">${esc(nd.label)}</div>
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
          <div style="font-size:30px;font-weight:800;color:var(--ink);text-align:center;line-height:1.25;">${esc(nd.label)}</div>
        </div>`;
    }).join("")}
    ${sc.takeaway ? `<div id="${pfx}_tk" class="abs anim-el" style="left:0;right:0;top:770px;display:flex;justify-content:center;"><div class="glass-card" style="border-radius:16px;padding:18px 36px;font-size:24px;font-weight:600;color:var(--ink);max-width:1280px;text-align:center;height:auto;">${esc(sc.takeaway)}</div></div>` : ""}`;
}

function buildHtml(spec, hasAudio, hasLogo) {
  const W = Number(spec.width) || 1920;
  const H = Number(spec.height) || 1080;
  const isVertical = H > W;
  const isKids = spec.style === "kids_learning_2d";
  const isPaper = spec.style === "paper_sketch_2d";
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

    const beatRoleClass = sc.beat_role ? ` beat-role-${esc(sc.beat_role)}` : "";
    const beatRoleAttr = sc.beat_role ? ` data-beat-role="${esc(sc.beat_role)}"` : "";

    sceneMarkup += `
      <div id="scene_${sIdx}" class="clip scene-layer${beatRoleClass}"${beatRoleAttr} data-start="${start.toFixed(3)}" data-duration="${dur.toFixed(3)}" data-track-index="1">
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
        --bg: ${isKids ? "#fffdf7" : (isPaper ? "#f5efe0" : "#07080c")};
        --cyan: ${isKids ? "#0284c7" : (isPaper ? "#1d4ed8" : "#66fcf1")};
        --emerald: ${isKids ? "#16a34a" : (isPaper ? "#047857" : "#10b981")};
        --ink: ${isKids || isPaper ? "#1e293b" : "#f8fafc"};
        --muted: ${isKids || isPaper ? "#475569" : "#94a3b8"};
        --font-ui: "Inter", "Noto Sans", "Noto Sans Devanagari", "Liberation Sans", "DejaVu Sans", sans-serif;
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
        border-radius: ${isPaper ? "14px" : "999px"};
        background: ${isPaper ? "#fffdf8" : "rgba(13, 20, 31, 0.88)"};
        border: ${isPaper ? "3px solid #1e293b" : "2.5px solid #66fcf1"};
        box-shadow: ${isPaper ? "4px 4px 0 rgba(30, 41, 59, 0.78)" : "0 0 28px rgba(102, 252, 241, 0.16)"};
        color: var(--ink);
        font-size: ${isVertical ? 32 : 36}px;
        font-weight: 800;
        letter-spacing: 0.05em;
        text-align: center;
        line-height: 1.25;
        white-space: normal;
      }
      .kids-pill-title {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        padding: ${isVertical ? "14px 36px" : "15px 46px"};
        border-radius: 999px;
        background: #ffffff;
        border: 4px solid #0284c7;
        box-shadow: 0 10px 26px rgba(2, 132, 199, 0.14);
        color: #0f172a;
        font-size: ${isVertical ? 32 : 36}px;
        font-weight: 900;
        letter-spacing: 0.04em;
        white-space: nowrap;
      }
      .kids-card {
        border-radius: 30px;
        background: #ffffff;
        border: 4px solid #0284c7;
        box-shadow: 0 14px 34px rgba(15, 23, 42, 0.10);
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        padding: 24px;
      }
      .glass-card {
        border-radius: ${isPaper ? "16px" : "24px"};
        background: ${isPaper ? "rgba(255, 253, 248, 0.96)" : "rgba(14, 20, 31, 0.80)"};
        backdrop-filter: blur(14px);
        border: ${isPaper ? "2.5px solid #1e293b" : "2.5px solid rgba(102, 252, 241, 0.55)"};
        box-shadow: ${isPaper ? "5px 5px 0 rgba(30, 41, 59, 0.20)" : "0 14px 36px rgba(0, 0, 0, 0.48)"};
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        padding: 20px;
      }
      .beat-role-failure_mode .glass-card {
        border-color: rgba(244, 63, 94, 0.72);
      }
      .beat-role-boundary .glass-card {
        border-color: rgba(245, 158, 11, 0.72);
      }
      .beat-role-my_take .glass-card {
        border-color: rgba(56, 189, 248, 0.78);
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
      ${isKids ? kidsBgSvg(W, H) : (isPaper ? paperBgSvg(W, H) : bgGridSvg(W, H))}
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
