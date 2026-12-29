import React, { useEffect, useMemo, useState } from "react";
import { apiGet } from "../api/client";
import { useStudio } from "../context/StudioContext";
import { fmtLibraryDate } from "../utils/format";

const MODULE_LABELS: Record<string, string> = {
  module1_trends: "Trends Research",
  module2_gaps: "Content Gaps",
  module3_script: "Script Synthesis",
  module4_visuals: "Visual Engine",
  module5_voice: "Voiceover Sync",
  module6_render: "Video Render",
  module7_qa: "Critic & Fixer QA",
  module8_pack: "Packaging & Publish",
  module9_seo: "Title & SEO",
  module10_thumbs: "Thumbnail Studio",
  module_analyzer: "Video Analyzer",
  "tools.auto_captioner": "Auto-Captioner",
  "tools.ratio_converter": "Ratio Converter",
  "tools.ai_voice": "AI Voice (TTS)",
  module_jobs: "Autopilot Pipeline",
  instant_video: "Quick Video",
};

const _formatActivityDetail = (a: any): string => {
  const pl = a.payload || {};
  const parts: string[] = [];
  if (Array.isArray(pl.scenes) && pl.scenes.length) parts.push(`${pl.scenes.length} scenes`);
  if (pl.score !== undefined && pl.score !== null) parts.push(`Score ${pl.score}/100`);
  if (pl.verdict) parts.push(`YPP: ${pl.verdict} (${pl.readiness_score ?? 0}/100)`);
  if (pl.target_ar) parts.push(`${pl.target_ar} (${pl.fit_mode || "blur_bg"})`);
  if (pl.style) parts.push(`Style: ${pl.style}`);
  if (pl.voice) parts.push(pl.voice);
  if (pl.duration) parts.push(`${pl.duration}s`);
  if (pl.word_count || pl.words) parts.push(`${pl.word_count || pl.words} words`);
  if (Array.isArray(pl.issues) && pl.issues.length) parts.push(`${pl.issues.length} issue(s)`);
  if (!parts.length && pl.job_id) parts.push(`Job #${pl.job_id}`);
  return parts.join(" • ") || "—";
};

export const ActivitiesPage: React.FC = () => {
  const { loadSavedProjectBySlug, setContextTopic, setAnalysisData, showView, refreshTick } = useStudio();
  const [activities, setActivities] = useState<any[]>([]);
  const [metaText, setMetaText] = useState("Loading...");
  const [moduleFilter, setModuleFilter] = useState<string>("all");
  const [searchTerm, setSearchTerm] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    setBusy(true);
    try {
      const data = await apiGet<any>("/api/activities?limit=100");
      setActivities(data.activities || []);
      setMetaText(`Workspace: ${data.user?.token || "default"} • ${data.count || 0} logged activities`);
    } catch {
      setMetaText("Failed to load activity log.");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    void load();
  }, [refreshTick]);

  const availableModules = useMemo(() => {
    const uniq = Array.from(new Set(activities.map((a) => String(a.module || "")).filter(Boolean)));
    return uniq.sort();
  }, [activities]);

  const filtered = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    return activities.filter((a) => {
      if (moduleFilter !== "all" && a.module !== moduleFilter) return false;
      if (!q) return true;
      const hay = `${a.module || ""} ${a.action || ""} ${a.topic_or_context || ""} ${a.slug || ""}`.toLowerCase();
      return hay.includes(q);
    });
  }, [activities, moduleFilter, searchTerm]);

  const openActivityTarget = (a: any) => {
    const mod = String(a.module || "");
    if (mod === "module_analyzer") {
      if (a.payload && Object.keys(a.payload).length) setAnalysisData(a.payload);
      showView("analyzer", "create");
      return;
    }
    if (mod.startsWith("tools.")) {
      showView("tools", "tools");
      return;
    }
    if (mod === "module7_qa" && a.slug) {
      void loadSavedProjectBySlug(a.slug, "7");
      return;
    }
    if (mod === "module_jobs") {
      showView("jobs");
      return;
    }
    if (a.slug && !["auto_captioner", "ratio_converter", "ai_voice"].includes(a.slug)) {
      void loadSavedProjectBySlug(a.slug, "3");
      return;
    }
    if (mod === "module1_trends" || mod === "module2_gaps") {
      setContextTopic(a.topic_or_context || "System Design");
      showView("1", "tools");
    }
  };

  return (
    <div id="view-activities" className="view space-y-4 text-xs pb-8">
      <div className="rounded-2xl border border-slate-200 bg-white dark:border-white/10 dark:bg-[#0d1118] p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 dark:border-white/10 pb-3">
          <div>
            <h3 className="text-base font-extrabold text-slate-900 dark:text-white tracking-tight">My Activities</h3>
            <p className="text-[11px] text-slate-600 dark:text-zinc-400 mt-0.5">{metaText}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input
              id="activitiesSearchInput"
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Filter topic, action, module..."
              className="px-3 py-1.5 rounded-lg bg-slate-50 border border-slate-300 text-slate-900 dark:bg-[#09090b] dark:border-white/10 dark:text-zinc-100 text-xs focus:outline-none focus:border-blue-500 dark:focus:border-teal-400"
            />
            <select
              id="activitiesModuleSelect"
              value={moduleFilter}
              onChange={(e) => setModuleFilter(e.target.value)}
              className="px-3 py-1.5 rounded-lg bg-white border border-slate-300 text-slate-900 dark:bg-[#09090b] dark:border-white/10 dark:text-zinc-100 text-xs font-medium"
            >
              <option value="all">All Modules ({activities.length})</option>
              {availableModules.map((m) => (
                <option key={m} value={m}>
                  {MODULE_LABELS[m] || m}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={busy}
              onClick={() => void load()}
              className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white dark:bg-teal-400 dark:hover:bg-teal-300 dark:text-zinc-950 font-bold text-xs transition"
            >
              {busy ? "Refreshing..." : "↻ Refresh"}
            </button>
          </div>
        </div>

        <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10">
          <table id="activitiesTable" className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50 dark:bg-[#090b10] border-b border-slate-200 dark:border-white/10 text-[10.5px] uppercase tracking-wider font-bold text-slate-600 dark:text-zinc-400">
                <th className="py-2.5 px-3 w-12">#</th>
                <th className="py-2.5 px-3 whitespace-nowrap">Time</th>
                <th className="py-2.5 px-3">Module</th>
                <th className="py-2.5 px-3">Action</th>
                <th className="py-2.5 px-3">Topic / Target</th>
                <th className="py-2.5 px-3">Details</th>
                <th className="py-2.5 px-3 text-right">Open</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-white/[0.07]">
              {filtered.length ? (
                filtered.map((a, idx) => {
                  const mod = String(a.module || "");
                  const canOpen = Boolean(
                    mod === "module_analyzer" ||
                      mod.startsWith("tools.") ||
                      mod === "module_jobs" ||
                      mod === "module1_trends" ||
                      mod === "module2_gaps" ||
                      (a.slug && !["auto_captioner", "ratio_converter", "ai_voice"].includes(a.slug))
                  );
                  return (
                    <tr
                      key={a.id}
                      className="hover:bg-slate-50/80 dark:hover:bg-white/[0.03] transition-colors"
                    >
                      <td className="py-2.5 px-3 mono text-slate-500 dark:text-zinc-400">{idx + 1}</td>
                      <td className="py-2.5 px-3 whitespace-nowrap text-slate-600 dark:text-zinc-400">
                        {fmtLibraryDate(a.created_at) || "—"}
                      </td>
                      <td className="py-2.5 px-3 whitespace-nowrap">
                        <span className="inline-block px-2 py-0.5 rounded-md bg-blue-50 border border-blue-200 text-blue-700 dark:bg-teal-500/15 dark:border-teal-400/35 dark:text-teal-300 font-semibold text-[10.5px]">
                          {MODULE_LABELS[mod] || mod}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 font-medium text-slate-800 dark:text-zinc-200 mono text-[11px]">
                        {a.action || "—"}
                      </td>
                      <td className="py-2.5 px-3 font-semibold text-slate-900 dark:text-white max-w-[240px] truncate" title={a.topic_or_context || a.slug || ""}>
                        {a.topic_or_context || a.slug || "—"}
                      </td>
                      <td className="py-2.5 px-3 text-slate-600 dark:text-zinc-300 max-w-[260px] truncate">
                        {_formatActivityDetail(a)}
                      </td>
                      <td className="py-2.5 px-3 text-right whitespace-nowrap">
                        {canOpen ? (
                          <button
                            type="button"
                            onClick={() => openActivityTarget(a)}
                            className="px-2.5 py-1 rounded-md bg-blue-600 hover:bg-blue-700 text-white dark:bg-sky-500/20 dark:hover:bg-sky-500/30 dark:border dark:border-sky-400/40 dark:text-sky-200 font-bold text-[10.5px] transition"
                          >
                            Open →
                          </button>
                        ) : (
                          <span className="text-slate-400 dark:text-zinc-500">—</span>
                        )}
                      </td>
                    </tr>
                  );
                })
              ) : (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-slate-500 dark:text-zinc-400">
                    No matching activities logged yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
