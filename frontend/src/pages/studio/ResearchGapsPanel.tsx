import React, { useEffect, useState } from "react";
import { apiGet, apiPost } from "../../api/client";
import { useStudio } from "../../context/StudioContext";

export const ResearchGapsPanel: React.FC = () => {
  const {
    contextTopic,
    setContextTopic,
    dashboard,
    loadDashboard,
    runWithBusyLock,
    busyTask,
    stopActiveStudioTask,
    setTopicDraft,
    setAngleDraft,
    activeSeriesProject,
    researchTrends: trends,
    setResearchTrends: setTrends,
    researchVideos: videos,
    setResearchVideos: setVideos,
    researchGaps: gaps,
    setResearchGaps: setGaps,
    showView,
    log,
  } = useStudio();

  const [usedGapTitles, setUsedGapTitles] = useState<Set<string>>(new Set());
  const [scanningGaps, setScanningGaps] = useState(false);

  const recentSearches = (dashboard?.recent_searches || []).slice(0, 3);
  const recentGaps = dashboard?.recent_gaps || [];

  useEffect(() => {
    if (trends.length || videos.length || gaps.length || !recentSearches.length) return;
    const latest = recentSearches[0];
    if (!latest?.id) return;
    void apiGet<any>(`/api/activities/${latest.id}`)
      .then((a) => {
        if (a?.payload) {
          if (a.payload.context || a.topic_or_context) setContextTopic(a.payload.context || a.topic_or_context);
          setTrends(a.payload.trends || []);
          setVideos(a.payload.videos || []);
        }
      })
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [recentSearches.length]);

  const scanTrendsAndGaps = async () => {
    const ctx = contextTopic.trim() || "System Design";
    setContextTopic(ctx);
    await runWithBusyLock(
      "Scanning Trends & Gaps...",
      `Scanning trending topics, YouTube videos & content gaps for "${ctx}"...`,
      async ({ taskId, signal }) => {
        log(`Scanning trends, videos & content gaps for "${ctx}"...`);
        const tData = await apiPost<any>("/api/module1/trends", { context: ctx }, { taskId, signal });
        setTrends(tData.trends || []);
        setVideos(tData.videos || []);
        setScanningGaps(true);
        try {
          const gData = await apiPost<any>(
            "/api/module2/gaps",
            { context: ctx, trends: tData.trends || [], videos: tData.videos || [] },
            { taskId, signal }
          );
          setGaps(gData.gaps || []);
        } finally {
          setScanningGaps(false);
        }
        await loadDashboard();
        log(`Done: ${(tData.trends || []).length} trends, ${(tData.videos || []).length} videos.`);
      },
      { stepViewId: "1", actionName: "Trends & Gaps Scan", retryFn: () => void scanTrendsAndGaps() }
    );
  };

  const restoreSearch = async (id: number) => {
    try {
      const a = await apiGet<any>(`/api/activities/${id}`);
      if (a.payload) {
        const ctx = a.payload.context || a.topic_or_context || "";
        setContextTopic(ctx);
        setTrends(a.payload.trends || []);
        setVideos(a.payload.videos || []);
        setScanningGaps(true);
        const gData = await apiPost<any>("/api/module2/gaps", {
          context: ctx,
          trends: a.payload.trends || [],
          videos: a.payload.videos || [],
        });
        setGaps(gData.gaps || []);
        setScanningGaps(false);
      }
    } catch {}
  };

  const pickGap = async (title: string, angle = "") => {
    setTopicDraft(title);
    setAngleDraft(angle || activeSeriesProject?.defaults?.default_hook || "");
    setUsedGapTitles((prev) => new Set(prev).add(title.toLowerCase()));
    try {
      await apiPost("/api/module2/select", { context: contextTopic, title, angle });
    } catch {}
    showView("3", "create");
  };

  return (
    <div id="view-1" className="view glass-card p-5 space-y-4">
      <div className="flex flex-col sm:flex-row gap-2">
        <input
          id="ctxInput"
          type="text"
          value={contextTopic}
          onChange={(e) => setContextTopic(e.target.value)}
          placeholder="Enter context (e.g. System Design, Redis, Kafka, LLM)"
          className="flex-1 px-3.5 py-2.5 rounded-lg bg-[#09090b] border border-white/10 text-sm focus:outline-none focus:border-teal-400"
        />
        <button
          id="btnScanAll"
          type="button"
          disabled={busyTask.active}
          onClick={() => void scanTrendsAndGaps()}
          className="px-5 py-2.5 rounded-lg bg-teal-400 text-zinc-950 font-semibold text-sm hover:bg-teal-300"
        >
          Scan Trends &amp; Gaps
        </button>
        {busyTask.active && (
          <button
            id="btnStopScanAll"
            type="button"
            onClick={() => void stopActiveStudioTask()}
            className="px-4 py-2.5 rounded-lg bg-rose-500/20 hover:bg-rose-500/35 border border-rose-400/50 text-rose-200 font-bold text-sm"
          >
            ⏹ Stop
          </button>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div id="trendsRecentBar" className="flex items-center gap-1.5 text-[11px] whitespace-nowrap overflow-hidden">
          {recentSearches.length > 0 && (
            <>
              <span className="text-zinc-500 mr-1 shrink-0">Recent searches:</span>
              {recentSearches.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => void restoreSearch(s.id)}
                  className={`px-2.5 py-1 rounded-full border shrink-0 max-w-[170px] truncate ${
                    s.used
                      ? "bg-emerald-500/15 border-emerald-400/50 text-emerald-300 font-semibold"
                      : "bg-white/5 border-white/10 text-zinc-300 hover:border-teal-400 hover:text-teal-300"
                  }`}
                >
                  {s.used ? "✓ " : ""}
                  {s.context}
                </button>
              ))}
            </>
          )}
        </div>

        <div id="gapsRecentBar" className="flex items-center gap-1.5 text-[11px] shrink-0">
          {recentGaps.length > 0 && (
            <>
              <span className="text-zinc-500 shrink-0">Used topics:</span>
              <select
                id="usedGapsSelect"
                defaultValue=""
                onChange={(e) => {
                  const idx = parseInt(e.target.value, 10);
                  const item = recentGaps[idx];
                  if (item) void pickGap(item.title, item.angle || "");
                }}
                className="max-w-[230px] px-2.5 py-1 rounded-lg bg-[#09090b] border border-white/10 text-emerald-300 text-[11px] focus:outline-none focus:border-emerald-400"
              >
                <option value="">Select used gap topic ({recentGaps.length})...</option>
                {recentGaps.map((g, idx) => (
                  <option key={idx} value={idx}>
                    {g.title}
                  </option>
                ))}
              </select>
            </>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
        <div className="glass-card-inner p-3.5 space-y-2">
          <div className="font-bold text-teal-300 uppercase tracking-wider text-[11px]">1. Trending Topics</div>
          <ul id="trendsList" className="space-y-1.5 text-zinc-300 max-h-[420px] overflow-y-auto">
            {trends.length ? (
              trends.map((t, i) => (
                <li key={i} className="p-2 rounded bg-[#111114] border border-white/5">
                  {t.topic}
                </li>
              ))
            ) : (
              <li className="text-zinc-500">Run scan above to inspect rising topics.</li>
            )}
          </ul>
        </div>

        <div className="glass-card-inner p-3.5 space-y-2">
          <div className="font-bold text-sky-300 uppercase tracking-wider text-[11px]">2. Trending YouTube Videos</div>
          <ul id="videosList" className="space-y-1.5 text-zinc-300 max-h-[420px] overflow-y-auto">
            {videos.length ? (
              videos.map((v, i) => (
                <li key={i} className="p-2 rounded bg-[#111114] border border-white/5">
                  <strong>{v.title}</strong>
                  <div className="text-zinc-400 text-[11px]">{v.channel}</div>
                </li>
              ))
            ) : (
              <li className="text-zinc-500">Top matching videos will appear here.</li>
            )}
          </ul>
        </div>

        <div className="glass-card-inner p-3.5 space-y-2">
          <div className="font-bold text-emerald-300 uppercase tracking-wider text-[11px]">3. Missing Content &amp; Demand</div>
          <div id="gapsList" className="space-y-2.5 text-xs max-h-[420px] overflow-y-auto">
            {scanningGaps ? (
              <div className="text-emerald-300 animate-pulse">Finding missing content &amp; demand gaps...</div>
            ) : gaps.length ? (
              gaps.map((g, i) => {
                const isUsed = usedGapTitles.has((g.title || "").toLowerCase());
                return (
                  <div
                    key={i}
                    className={`p-3 rounded-lg border space-y-1.5 ${
                      isUsed ? "bg-emerald-950/35 border-emerald-400/60" : "bg-[#111114] border-white/10"
                    }`}
                  >
                    <div className="flex justify-between items-center gap-1">
                      <span className="font-bold text-teal-300">Demand: {g.demand_score}/100</span>
                      <span
                        className={`text-[10px] px-2 py-0.5 rounded ${
                          isUsed ? "bg-emerald-400/20 text-emerald-300 font-bold" : "bg-white/5 text-zinc-300"
                        }`}
                      >
                        {isUsed ? "✓ USED TOPIC" : g.recommended_length}
                      </span>
                    </div>
                    <div className="font-semibold text-white">{g.title}</div>
                    <div className="text-zinc-400 text-[11px]">{g.angle}</div>
                    <button
                      type="button"
                      onClick={() => void pickGap(g.title, g.angle || "")}
                      className={`px-3 py-1 rounded font-semibold ${
                        isUsed ? "bg-emerald-400 text-zinc-950" : "bg-teal-400 text-zinc-950 hover:bg-teal-300"
                      }`}
                    >
                      {isUsed ? "✓ Open in Script →" : "Use This Topic →"}
                    </button>
                  </div>
                );
              })
            ) : (
              <div className="text-zinc-500">Click Scan Trends &amp; Gaps above.</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
