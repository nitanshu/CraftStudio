import type { TemplateItem } from "../types/studio";

export function fmtShortDate(iso?: string): string {
  if (!iso) return "";
  const s = String(iso).trim();
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  if (/[zZ]$|[+-]\d{2}:?\d{2}$/.test(s)) {
    const d = new Date(s);
    if (!Number.isNaN(d.getTime())) {
      const hh = String(d.getHours()).padStart(2, "0");
      const mm = String(d.getMinutes()).padStart(2, "0");
      return `${months[d.getMonth()]} ${d.getDate()} · ${hh}:${mm}`;
    }
  }
  const m = s.match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}:\d{2})/);
  if (!m) return s.slice(0, 16);
  const mo = months[Math.max(0, Math.min(11, parseInt(m[2], 10) - 1))] || m[2];
  return `${mo} ${parseInt(m[3], 10)} · ${m[4]}`;
}

export function fmtLibraryDate(iso?: string): string {
  if (!iso) return "";
  const s = String(iso).trim();
  if (/[zZ]$|[+-]\d{2}:?\d{2}$/.test(s)) {
    const d = new Date(s);
    if (!Number.isNaN(d.getTime())) {
      const y = d.getFullYear();
      const m = String(d.getMonth() + 1).padStart(2, "0");
      const day = String(d.getDate()).padStart(2, "0");
      const hh = String(d.getHours()).padStart(2, "0");
      const mm = String(d.getMinutes()).padStart(2, "0");
      return `${y}-${m}-${day} ${hh}:${mm}`;
    }
  }
  return s.slice(0, 16).replace("T", " ");
}

export function fmtNum(v: unknown): string {
  return Number(v || 0).toLocaleString();
}

export function extractYouTubeId(url?: string): string {
  if (!url) return "";
  const m = String(url).match(/(?:youtu\.be\/|youtube\.com\/(?:watch\?.*v=|embed\/|shorts\/))([A-Za-z0-9_-]{11})/);
  return m ? m[1] : "";
}

export function parseMyDataDateMs(iso?: string): number {
  if (!iso) return 0;
  const s = String(iso).trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) {
    const [y, m, d] = s.split("-").map(Number);
    return new Date(y, m - 1, d, 12, 0, 0).getTime();
  }
  const norm = s.includes(" ") && !s.includes("T") ? s.replace(" ", "T") : s;
  const ms = Date.parse(norm);
  return Number.isNaN(ms) ? 0 : ms;
}

export function matchesMyDataTimeRange(iso: string | undefined, range: "today" | "24h" | "48h" | "7d"): boolean {
  const ms = parseMyDataDateMs(iso);
  if (!ms) return false;
  const now = new Date();
  if (range === "today") {
    const start = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 0, 0, 0, 0).getTime();
    return ms >= start;
  }
  const hours = range === "24h" ? 24 : range === "48h" ? 48 : 24 * 7;
  return ms >= now.getTime() - hours * 3600 * 1000;
}

export function detectTemplateEngine(tpl?: TemplateItem | null): string {
  if (!tpl) return "hyperframes";
  if (tpl.detected_engine) return String(tpl.detected_engine).trim().toLowerCase();
  const explicit = String(tpl.engine || "").trim().toLowerCase();
  if (
    [
      "hyperframes",
      "explainroo",
      "explainer3d",
      "revideo",
      "inhouse_animated",
      "comfyui_wan22",
      "fal_ai",
      "gemini_veo",
      "pixabay",
      "stock_bay",
    ].includes(explicit)
  ) {
    return explicit;
  }
  const blob = [
    explicit,
    tpl.technology_label,
    tpl.name,
    tpl.category,
    tpl.source_label,
    tpl.dimension,
    tpl.diagrams,
    tpl.visual_prompt_style,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  if (explicit === "explainroo" || /\b(explainroo|instant video|rough\.js|kokoro 82m|hand-drawn|chalkboard)\b/.test(blob)) {
    return "explainroo";
  }
  if (explicit === "comfyui_wan22" || /\b(comfyui_wan22|wan 2\.2|wan22|pixar)\b/.test(blob)) return "comfyui_wan22";
  if (explicit === "fal_ai" || /\b(fal_ai|fal\.ai|veo3|kling|hailuo)\b/.test(blob)) return "fal_ai";
  if (explicit === "revideo" || /\brevideo\b/.test(blob)) return "revideo";
  if (explicit === "inhouse_animated" || /\b(inhouse_animated|2\.5d|isometric)\b/.test(blob)) return "inhouse_animated";
  if (explicit === "hyperframes" || /\b(hyperframes?|obsidian|8-slide|2d flat|2d vector)\b/.test(blob)) return "hyperframes";
  return explicit || "hyperframes";
}

export function extractTemplateTopic(tpl?: TemplateItem | null): string {
  if (!tpl) return "";
  if (tpl.default_topic) return String(tpl.default_topic).trim();
  if (tpl.topic) return String(tpl.topic).trim();
  const sl = String(tpl.source_label || "");
  if (sl.includes("•")) return sl.split("•").slice(1).join("•").trim();
  return String(tpl.name || "").replace(/^Distributed Craft:\s*/i, "").trim();
}

export function fmtMmSs(totalSec: number): string {
  const s = Math.max(0, Math.floor(Number(totalSec) || 0));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(m).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
}
