import React, { useEffect, useMemo, useState } from "react";
import { apiGet } from "../api/client";
import { MyDataMetricsChart } from "../components/common/Charts";
import { VideoSettingsPills } from "../components/common/VideoSettingsPills";
import { useStudio } from "../context/StudioContext";
import type { MyDataResponse } from "../types/studio";
import { fmtLibraryDate, matchesMyDataTimeRange } from "../utils/format";

export const MyDataPage: React.FC = () => {
  const {
    refreshTick,
    loadSavedProjectBySlug,
    discardVideoProject,
    setSelectedChannelProjectId,
    setSelectedJobId,
    setAnalysisData,
    setContextTopic,
    setTopicDraft,
    setAngleDraft,
    showView,
  } = useStudio();

  const [data, setData] = useState<MyDataResponse | null>(null);
  const [timeFilter, setTimeFilter] = useState<"today" | "24h" | "48h" | "7d">("24h");
  const [query, setQuery] = useState("");
  const [expandAll, setExpandAll] = useState<boolean>(true);
  const [previewVideo, setPreviewVideo] = useState<{ url: string; title: string } | null>(null);

  useEffect(() => {
    (window as any)._myDataTimeFilter = timeFilter;
  }, [timeFilter]);

  useEffect(() => {
    apiGet<MyDataResponse>("/api/my-data")
      .then((res) => setData(res))
      .catch(() => {});
  }, [refreshTick]);

  const q = query.trim().toLowerCase();
  const hasMatch = (...parts: Array<string | undefined | null>) =>
    !q || parts.some((v) => String(v || "").toLowerCase().includes(q));

  const filtered = useMemo(() => {
    if (!data) return { searches: [], gaps: [], myProjects: [], analyzer: [], jobs: [] };

    const searches = (data.searches || []).filter(
      (s) => matchesMyDataTimeRange(s.created_at, timeFilter) && hasMatch(s.context, ...(s.top_trends || []))
    );
    const gaps = (data.selected_gaps || []).filter(
      (g) => matchesMyDataTimeRange(g.created_at, timeFilter) && hasMatch(g.title, g.context, g.angle)
    );
    const myProjects = (data.my_projects || [])
      .map((p) => {
        const allVids = p.video_items || [];
        const timeVids = allVids.filter((v) =>
          matchesMyDataTimeRange(v.updated_at || v.created_at || p.updated_at || p.created_at, timeFilter)
        );
        const projInTime =
          timeVids.length > 0 || (allVids.length === 0 && matchesMyDataTimeRange(p.updated_at || p.created_at, timeFilter));
        if (!projInTime) return null;
        const projMatch = hasMatch(p.name, p.niche, p.description);
        const visibleVids = projMatch
          ? timeVids
          : timeVids.filter((v) => hasMatch(v.title, v.slug, v.engine, v.settings?.template_name));
        if (!projMatch && !visibleVids.length) return null;
        return { ...p, video_items: visibleVids };
      })
      .filter(Boolean) as typeof data.my_projects;

    const analyzer = (data.analyzer_runs || []).filter(
      (a) =>
        matchesMyDataTimeRange(a.analyzed_at, timeFilter) &&
        hasMatch(a.title, a.recommended_engine, a.aspect_ratio)
    );
    const jobs = (data.pipeline_jobs || []).filter(
      (j) =>
        matchesMyDataTimeRange(j.updated_at || j.created_at, timeFilter) &&
        hasMatch(j.topic, j.status, j.visual_mode, j.platform)
    );

    return { searches, gaps, myProjects, analyzer, jobs };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, timeFilter, query]);

  return (
    <div id="view-mydata" className="view space-y-4 text-xs pb-8">
      <div className="glass-card p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div>
            <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-teal-500/10 text-teal-300 border border-teal-500/25 text-[10px] font-bold uppercase tracking-wider mb-1">
              Personal Studio Vault
            </div>
            <h3 className="text-xl font-extrabold text-white tracking-tight">My Data</h3>
            <p className="text-zinc-400 mt-0.5">
              Collapsible archive of your searches, clicked gaps, projects, analyzer runs, and automated pipeline runs.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <div
              id="myDataTimeFilterBar"
              className="inline-flex items-center rounded-lg bg-[#09090b] border border-white/10 p-0.5 gap-0.5"
              role="group"
              aria-label="Time Range Filter"
            >
              {(
                [
                  ["today", "Today"],
                  ["24h", "Last 24 Hours"],
                  ["48h", "Last 48 Hours"],
                  ["7d", "Last Week"],
                ] as const
              ).map(([rng, label]) => (
                <button
                  key={rng}
                  type="button"
                  data-range={rng}
                  aria-pressed={timeFilter === rng}
                  onClick={() => setTimeFilter(rng)}
                  className={`mydata-time-btn px-2.5 py-1 rounded-md text-[11px] font-semibold transition ${
                    timeFilter === rng
                      ? "bg-teal-400/20 text-teal-200 border border-teal-400/40"
                      : "text-zinc-400 hover:text-white"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter searches, projects, runs..."
              className="w-56 px-3 py-1.5 rounded-lg bg-[#09090b] border border-white/10 text-xs text-zinc-100"
            />
            <button
              type="button"
              onClick={() => setExpandAll(true)}
              className="px-3 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-zinc-200 font-semibold"
            >
              Expand All
            </button>
            <button
              type="button"
              onClick={() => setExpandAll(false)}
              className="px-3 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-zinc-200 font-semibold"
            >
              Collapse All
            </button>
          </div>
        </div>

        <div className="glass-card-inner p-3.5 space-y-2 border border-white/[0.07]">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-bold text-white">Studio Metrics Overview</span>
            <span className="text-[10.5px] text-zinc-400">Live workspace counts across selected time range</span>
          </div>
          <MyDataMetricsChart
            counts={{
              searches: filtered.searches.length,
              selected_gaps: filtered.gaps.length,
              my_projects: filtered.myProjects.length,
              analyzer_runs: filtered.analyzer.length,
              pipeline_jobs: filtered.jobs.length,
            }}
          />
        </div>

        {previewVideo && (
          <div className="glass-card-inner p-3.5 space-y-2 border border-teal-500/35">
            <div className="flex items-center justify-between gap-2">
              <span className="font-bold text-teal-300 truncate">{previewVideo.title}</span>
              <button
                type="button"
                onClick={() => setPreviewVideo(null)}
                className="px-2 py-1 rounded bg-white/10 text-zinc-200 text-[11px]"
              >
                ✕ Close
              </button>
            </div>
            <video controls autoPlay src={previewVideo.url} className="w-full max-h-[380px] rounded-lg bg-black" />
          </div>
        )}
      </div>

      {/* Searches & Clicked Gaps */}
      <details className="mydata-sec glass-card overflow-hidden" open={expandAll}>
        <summary className="cursor-pointer select-none px-5 py-3.5 flex items-center justify-between gap-2 hover:bg-white/[0.02]">
          <div className="flex items-center gap-2.5">
            <span className="mydata-chev inline-block text-teal-400 font-bold">▸</span>
            <span className="text-sm font-bold text-white">My Searches &amp; Clicked Gaps</span>
          </div>
          <span className="mono text-[11px] px-2.5 py-0.5 rounded-full bg-white/5 border border-white/10 text-teal-300">
            {filtered.searches.length + filtered.gaps.length}
          </span>
        </summary>
        <div id="mydataSearchesWrap" className="px-5 pb-5 pt-2 border-t border-white/[0.06] space-y-3">
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {filtered.searches.map((s) => (
              <div key={s.id} className="glass-card-inner p-3 space-y-1.5">
                <div className="font-bold text-white truncate">{s.context}</div>
                <div className="text-[11px] text-zinc-400">
                  {s.trends_count} trends • {s.videos_count} videos • {fmtLibraryDate(s.created_at)}
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setContextTopic(s.context);
                    showView("1", "tools");
                  }}
                  className="px-2.5 py-1 rounded bg-white/10 text-teal-300 font-semibold text-[11px]"
                >
                  Open Search →
                </button>
              </div>
            ))}
          </div>
          {filtered.gaps.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
              {filtered.gaps.map((g, idx) => (
                <div key={idx} className="glass-card-inner p-2.5 flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="font-semibold text-zinc-100 truncate">{g.title}</div>
                    <div className="text-[10px] text-zinc-400 truncate">
                      {g.context} • {g.angle}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setTopicDraft(g.title);
                      setAngleDraft(g.angle || "");
                      showView("3", "create");
                    }}
                    className="px-2.5 py-1 rounded bg-teal-400 text-zinc-950 font-bold text-[10px] shrink-0"
                  >
                    Open Script
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </details>

      {/* My Projects */}
      <details className="mydata-sec glass-card overflow-hidden" open={expandAll}>
        <summary className="cursor-pointer select-none px-5 py-3.5 flex items-center justify-between gap-2 hover:bg-white/[0.02]">
          <div className="flex items-center gap-2.5">
            <span className="mydata-chev inline-block text-sky-400 font-bold">▸</span>
            <span className="text-sm font-bold text-white">My Projects</span>
          </div>
          <span className="mono text-[11px] px-2.5 py-0.5 rounded-full bg-white/5 border border-white/10 text-sky-300">
            {filtered.myProjects.length}
          </span>
        </summary>
        <div id="mydataProjectsWrap" className="px-5 pb-5 pt-2 border-t border-white/[0.06] space-y-3">
          {filtered.myProjects.map((p) => (
            <div key={p.id} className="glass-card-inner p-4 space-y-3">
              <div className="flex items-center justify-between gap-2 border-b border-white/[0.07] pb-2">
                <div className="flex items-center gap-2">
                  <span className="font-extrabold text-sm text-white">{p.name}</span>
                  <span className="text-[10px] px-2 py-0.5 rounded bg-teal-500/15 text-teal-300">{p.niche}</span>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedChannelProjectId(p.id);
                    showView("projects");
                  }}
                  className="px-2.5 py-1 rounded-lg bg-sky-500/20 border border-sky-400/40 text-sky-200 font-semibold text-[11px]"
                >
                  Manage Project →
                </button>
              </div>
              <div className="space-y-2">
                {(p.video_items || []).map((v, idx) => (
                  <div key={v.slug} className="p-3 rounded-lg bg-[#090b10] border border-white/[0.07] space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold text-white">
                        #{idx + 1} {v.title || v.slug}
                      </span>
                      <div className="flex items-center gap-1.5">
                        {v.video_url && (
                          <button
                            type="button"
                            onClick={() => setPreviewVideo({ url: v.video_url!, title: v.title || v.slug })}
                            className="px-2 py-0.5 rounded bg-white/10 text-emerald-300 font-semibold text-[10.5px]"
                          >
                            ▶ Video
                          </button>
                        )}
                        {v.can_resume && (
                          <button
                            type="button"
                            onClick={() => void loadSavedProjectBySlug(v.slug, "3")}
                            className="px-2 py-0.5 rounded bg-sky-500/20 border border-sky-400/40 text-sky-200 font-semibold text-[10.5px]"
                          >
                            Open
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => void discardVideoProject(v.slug, v.video_url || "", v.title || v.slug)}
                          className="px-2 py-0.5 rounded bg-rose-500/15 text-rose-300 font-semibold text-[10.5px]"
                        >
                          Discard
                        </button>
                      </div>
                    </div>
                    <VideoSettingsPills video={v} />
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </details>

      {/* Video Analyzer Runs */}
      <details className="mydata-sec glass-card overflow-hidden" open={expandAll}>
        <summary className="cursor-pointer select-none px-5 py-3.5 flex items-center justify-between gap-2 hover:bg-white/[0.02]">
          <div className="flex items-center gap-2.5">
            <span className="mydata-chev inline-block text-violet-400 font-bold">▸</span>
            <span className="text-sm font-bold text-white">Video Analyzer Runs</span>
          </div>
          <span className="mono text-[11px] px-2.5 py-0.5 rounded-full bg-white/5 border border-white/10 text-violet-300">
            {filtered.analyzer.length}
          </span>
        </summary>
        <div id="mydataAnalyzerWrap" className="px-5 pb-5 pt-2 border-t border-white/[0.06] grid grid-cols-1 md:grid-cols-2 gap-2.5">
          {filtered.analyzer.map((an, idx) => (
            <div key={idx} className="glass-card-inner p-3 flex items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="font-bold text-white truncate">{an.title}</div>
                <div className="text-[10px] text-zinc-400">
                  {an.aspect_ratio} • {an.duration || 0}s • {an.recommended_engine} • {fmtLibraryDate(an.analyzed_at)}
                </div>
              </div>
              <button
                type="button"
                onClick={() => {
                  setAnalysisData(an.payload);
                  showView("analyzer", "create");
                }}
                className="px-2.5 py-1 rounded bg-violet-500/20 border border-violet-400/40 text-violet-200 font-semibold text-[11px] shrink-0"
              >
                Open →
              </button>
            </div>
          ))}
        </div>
      </details>

      {/* Automated Pipeline Runs */}
      <details className="mydata-sec glass-card overflow-hidden" open={expandAll}>
        <summary className="cursor-pointer select-none px-5 py-3.5 flex items-center justify-between gap-2 hover:bg-white/[0.02]">
          <div className="flex items-center gap-2.5">
            <span className="mydata-chev inline-block text-amber-400 font-bold">▸</span>
            <span className="text-sm font-bold text-white">Automated Pipeline Runs</span>
          </div>
          <span className="mono text-[11px] px-2.5 py-0.5 rounded-full bg-white/5 border border-white/10 text-amber-300">
            {filtered.jobs.length}
          </span>
        </summary>
        <div id="mydataJobsWrap" className="px-5 pb-5 pt-2 border-t border-white/[0.06] grid grid-cols-1 md:grid-cols-2 gap-2.5">
          {filtered.jobs.map((j) => (
            <div key={j.id} className="glass-card-inner p-3 flex items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="font-bold text-white truncate">
                  #{j.id} {j.topic}
                </div>
                <div className="text-[10px] mono text-zinc-400 truncate">
                  {String(j.status).toUpperCase()} • {j.visual_mode || "hyperframes"} • {fmtLibraryDate(j.updated_at || j.created_at)}
                </div>
              </div>
              <button
                type="button"
                onClick={() => {
                  setSelectedJobId(j.id);
                  showView("jobs");
                }}
                className="px-2.5 py-1 rounded bg-amber-500/20 border border-amber-400/40 text-amber-200 font-semibold text-[11px] shrink-0"
              >
                View Run
              </button>
            </div>
          ))}
        </div>
      </details>
    </div>
  );
};
