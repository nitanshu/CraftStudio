import React, { useEffect, useMemo, useRef, useState } from "react";
import { Box, Film, Play, Sparkles, Square } from "lucide-react";
import { apiGet, apiPost } from "../api/client";
import { SmartAdvisorBox } from "../components/common/SmartAdvisorBox";
import { VideoReviewStrip } from "../components/common/VideoReviewStrip";
import { useStudio } from "../context/StudioContext";
import type { SimpleVideoResult, SimpleVideoRun } from "../types/studio";

interface Style3DItem {
  id: string;
  title: string;
  tagline?: string;
  description?: string;
  station: string;
  station_title: string;
  benchmark_channel?: string;
  benchmark_handle?: string;
  benchmark_subs?: string;
  demo_title?: string;
  palette?: string[];
  bgm?: string;
  card_url?: string;
  match_score?: number;
  why?: string;
}

interface Station3DItem {
  id: string;
  title: string;
  count: number;
}

export const ThreeDVideosPage: React.FC = () => {
  const {
    explainer3dStyleId,
    setExplainer3dStyleId,
    setSelectedEngine,
    setSelectedAspect,
    setTopicDraft,
    setAngleDraft,
    moveRenderedVideoToCritic,
    showView,
    showToast,
    log,
  } = useStudio();

  const [styles3d, setStyles3d] = useState<Style3DItem[]>([]);
  const [stations3d, setStations3d] = useState<Station3DItem[]>([]);
  const [stationFilter, setStationFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState(explainer3dStyleId || "system-arch-iso");

  const [topic, setTopic] = useState("");
  const [angle, setAngle] = useState("");
  const [contentNotes, setContentNotes] = useState("");
  const [aspectRatio, setAspectRatio] = useState("16:9");
  const [language, setLanguage] = useState("en");
  const [targetSeconds, setTargetSeconds] = useState(60);

  const [demoBusy, setDemoBusy] = useState(false);
  const [demoUrl, setDemoUrl] = useState("");
  const [suggestStylesBusy, setSuggestStylesBusy] = useState(false);
  const [suggestedStyles, setSuggestedStyles] = useState<Style3DItem[]>([]);
  const [suggestHooksBusy, setSuggestHooksBusy] = useState(false);
  const [hookSuggestions, setHookSuggestions] = useState<
    Array<{ label?: string; hook_angle?: string; key_points?: string; angle?: string; hook?: string }>
  >([]);
  const [activeRunId, setActiveRunId] = useState("");
  const [liveRun, setLiveRun] = useState<SimpleVideoRun | null>(null);
  const [renderResult, setRenderResult] = useState<SimpleVideoResult | null>(null);
  const [statusMsg, setStatusMsg] = useState("");

  const pollRef = useRef<number | null>(null);

  useEffect(() => {
    apiGet<{ styles?: Style3DItem[]; stations?: Station3DItem[] }>("/api/explainer3d/styles?limit=200")
      .then((res) => {
        const list = res.styles || [];
        setStyles3d(list);
        setStations3d(res.stations || []);
        if (explainer3dStyleId && list.some((s) => s.id === explainer3dStyleId)) {
          setSelectedId(explainer3dStyleId);
        } else if (list.length && !list.some((s) => s.id === selectedId)) {
          setSelectedId(list[0].id);
        }
      })
      .catch(() => {});
    return () => {
      if (pollRef.current) window.clearTimeout(pollRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (explainer3dStyleId) setSelectedId(explainer3dStyleId);
  }, [explainer3dStyleId]);

  const stopPolling = () => {
    if (pollRef.current) {
      window.clearTimeout(pollRef.current);
      pollRef.current = null;
    }
  };

  const pollRun = (runId: string) => {
    stopPolling();
    setActiveRunId(runId);
    const tick = async () => {
      try {
        const run = await apiGet<SimpleVideoRun>(`/api/simple-video/run/${encodeURIComponent(runId)}`);
        setLiveRun(run);
        if (run.status === "done" && run.result) {
          setActiveRunId("");
          setRenderResult(run.result);
          setStatusMsg(`Rendered ${run.result.aspectRatio} Three.js 3D video (${run.result.duration || 0}s).`);
          showToast(`3D Video "${run.result.topic}" is ready!`, "success");
          return;
        }
        if (run.status === "error" || run.status === "cancelled") {
          setActiveRunId("");
          setStatusMsg(run.error || "3D render stopped.");
          if (run.status === "error") showToast(run.error || "3D render failed", "error");
          return;
        }
        pollRef.current = window.setTimeout(tick, 1400);
      } catch {
        pollRef.current = window.setTimeout(tick, 2200);
      }
    };
    void tick();
  };

  const selectedStyle = useMemo(
    () => styles3d.find((s) => s.id === selectedId) || styles3d[0] || null,
    [styles3d, selectedId]
  );

  const filteredStyles = useMemo(() => {
    const q = search.trim().toLowerCase();
    return styles3d.filter((s) => {
      if (stationFilter !== "all" && s.station !== stationFilter) return false;
      if (!q) return true;
      return `${s.id} ${s.title} ${s.tagline || ""} ${s.benchmark_handle || ""} ${s.station_title}`
        .toLowerCase()
        .includes(q);
    });
  }, [styles3d, stationFilter, search]);

  const chooseStyle = (st: Style3DItem) => {
    setSelectedId(st.id);
    setExplainer3dStyleId(st.id);
    setDemoUrl("");
    showToast(`Selected 3D look: ${st.title}`, "success");
  };

  const suggest3dStyles = async () => {
    const q = topic.trim();
    if (!q) {
      showToast("Enter a 3D Video Topic first so we can suggest matching 3D styles.", "warning");
      return;
    }
    setSuggestStylesBusy(true);
    try {
      const res = await apiPost<{ styles: Style3DItem[] }>("/api/explainer3d/recommend", {
        topic: q,
        angle: angle.trim(),
        limit: 4,
      });
      const list = res.styles || [];
      setSuggestedStyles(list);
      if (list.length) {
        setSelectedId(list[0].id);
        setExplainer3dStyleId(list[0].id);
        showToast(`Top match: "${list[0].title}" selected!`, "success");
      }
    } catch (e: any) {
      showToast(e?.message || "Failed to suggest 3D styles", "error");
    } finally {
      setSuggestStylesBusy(false);
    }
  };

  const suggestHooks = async () => {
    const q = topic.trim();
    if (!q) {
      showToast("Enter a 3D Video Topic first to get hook & focus suggestions.", "warning");
      return;
    }
    setSuggestHooksBusy(true);
    try {
      const res = await apiPost<{
        suggestions: Array<{ label?: string; hook_angle?: string; key_points?: string; angle?: string; hook?: string }>;
      }>("/api/simple-video/suggest-angle", { topic: q, content: contentNotes });
      setHookSuggestions(res.suggestions || []);
    } catch (e: any) {
      showToast(e?.message || "Failed to suggest hooks", "error");
    } finally {
      setSuggestHooksBusy(false);
    }
  };

  const previewDemo = async () => {
    const sid = selectedStyle?.id || selectedId;
    setDemoBusy(true);
    setDemoUrl("");
    try {
      const res = await apiPost<{ demo_url?: string }>("/api/explainer3d/render-demo", {
        style_id: sid,
        aspectRatio,
      });
      if (res?.demo_url) setDemoUrl(res.demo_url);
      showToast(`3D preview ready for ${selectedStyle?.title || sid}!`, "success");
    } catch (e: any) {
      showToast(e?.message || "3D preview failed", "error");
    } finally {
      setDemoBusy(false);
    }
  };

  const generate3dVideo = async () => {
    const q = topic.trim() || selectedStyle?.demo_title || "";
    if (!q) {
      showToast("Enter a Video Topic first (or pick a 3D style preset below).", "warning");
      return;
    }
    setRenderResult(null);
    setStatusMsg(`Rendering Three.js WebGL 3D video for "${q}"...`);
    try {
      const res = await apiPost<{ run_id: string }>("/api/simple-video/start", {
        topic: q,
        content: contentNotes.trim(),
        angle: angle.trim() || selectedStyle?.tagline || "",
        engine: "explainer3d",
        style_id: selectedStyle?.id || selectedId,
        aspectRatio,
        language,
        voice: language === "hi" ? "hf_alpha" : "am_michael",
        target_seconds: targetSeconds,
        quality: "fast",
        music: true,
        captions: true,
      });
      log(`Started Three.js 3D run #${res.run_id} (${selectedStyle?.id || selectedId})`);
      pollRun(res.run_id);
    } catch (e: any) {
      showToast(e?.message || "Failed to start 3D render", "error");
    }
  };

  const cancel3dRun = async () => {
    if (!activeRunId) return;
    stopPolling();
    const rid = activeRunId;
    setActiveRunId("");
    try {
      await apiPost(`/api/simple-video/run/${encodeURIComponent(rid)}/cancel`, {});
      const run = await apiGet<SimpleVideoRun>(`/api/simple-video/run/${encodeURIComponent(rid)}`);
      setLiveRun(run);
    } catch {}
    showToast("3D video render cancelled.", "info");
  };

  const openInStudioPro = () => {
    setSelectedEngine("explainer3d");
    setExplainer3dStyleId(selectedStyle?.id || selectedId);
    setSelectedAspect(aspectRatio);
    if (topic.trim()) setTopicDraft(topic.trim());
    if (angle.trim()) setAngleDraft(angle.trim());
    showView("3", "create");
    showToast(`Opened "${selectedStyle?.title || selectedId}" inside Studio Pro.`, "success");
  };

  return (
    <div id="view-3dvideos" className="view space-y-5 text-xs pb-8">
      {/* Header + Generator Card */}
      <div className="rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#0d1118] p-5 shadow-sm space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-slate-200 dark:border-white/10 pb-4">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-xl bg-blue-600 text-white flex items-center justify-center shrink-0">
              <Box className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-lg font-extrabold text-slate-900 dark:text-white tracking-tight">
                3D Videos — Three.js WebGL Studio
              </h2>
              <p className="text-xs text-slate-600 dark:text-slate-300">
                Dedicated 3D engine with <strong>{styles3d.length || 133} channel looks</strong> across 8 visual stations, procedural Foley SFX &amp; Readcheck QA at $0 render cost.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={openInStudioPro}
              className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-white/15 bg-white dark:bg-slate-800 text-slate-800 dark:text-white font-semibold hover:bg-slate-100 dark:hover:bg-slate-700"
            >
              Send to Studio Pro →
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          {/* Left Form */}
          <div className="lg:col-span-7 space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <div className="flex items-center justify-between gap-2 mb-1">
                  <label className="block font-bold text-slate-700 dark:text-slate-200">
                    3D Video Topic / Story
                  </label>
                  <button
                    id="btnSuggest3dStyles"
                    type="button"
                    disabled={suggestStylesBusy}
                    onClick={() => void suggest3dStyles()}
                    className="px-2.5 py-0.5 rounded-md bg-blue-50 hover:bg-blue-100 border border-blue-200 text-blue-700 dark:bg-sky-500/15 dark:border-sky-400/35 dark:text-sky-200 font-bold text-[10.5px]"
                  >
                    {suggestStylesBusy ? "Matching..." : "Suggest 3D Styles"}
                  </button>
                </div>
                <input
                  id="threeDTopicInput"
                  type="text"
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  placeholder={selectedStyle?.demo_title || "e.g. How DNS Resolver Works in 3D, Atomic Habits Book"}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-white/15 bg-white dark:bg-[#09090b] text-slate-900 dark:text-white"
                />
              </div>
              <div>
                <div className="flex items-center justify-between gap-2 mb-1">
                  <label className="block font-bold text-slate-700 dark:text-slate-200">
                    Hook Angle / Focus (Optional)
                  </label>
                  <button
                    id="btnSuggest3dHooks"
                    type="button"
                    disabled={suggestHooksBusy}
                    onClick={() => void suggestHooks()}
                    className="px-2.5 py-0.5 rounded-md bg-violet-50 hover:bg-violet-100 border border-violet-200 text-violet-700 dark:bg-violet-500/15 dark:border-violet-400/35 dark:text-violet-200 font-bold text-[10.5px]"
                  >
                    {suggestHooksBusy ? "Thinking..." : "Suggest Hook & Focus"}
                  </button>
                </div>
                <input
                  id="threeDAngleInput"
                  type="text"
                  value={angle}
                  onChange={(e) => setAngle(e.target.value)}
                  placeholder="e.g. Isometric servers & packet trails"
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-white/15 bg-white dark:bg-[#09090b] text-slate-900 dark:text-white"
                />
              </div>
            </div>

            {hookSuggestions.length > 0 && (
              <div id="threeDHookSuggestions" className="flex flex-wrap gap-1.5">
                {hookSuggestions.map((h, i) => {
                  const text = h.hook_angle || h.angle || h.hook || "";
                  return (
                    <button
                      key={i}
                      type="button"
                      onClick={() => {
                        setAngle(text);
                        if (h.key_points && !contentNotes.trim()) setContentNotes(h.key_points);
                      }}
                      className="px-2.5 py-1 rounded-lg bg-violet-50 hover:bg-violet-100 border border-violet-200 text-violet-800 dark:bg-violet-500/15 dark:border-violet-400/35 dark:text-violet-200 text-[11px] font-medium text-left"
                    >
                      {h.label ? <strong>{h.label}: </strong> : null}
                      {text}
                    </button>
                  );
                })}
              </div>
            )}

            {suggestedStyles.length > 0 && (
              <div
                id="threeDSuggestedStylesPanel"
                className="rounded-xl border border-blue-200 dark:border-blue-500/30 bg-blue-50/70 dark:bg-blue-950/20 p-3 space-y-2"
              >
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-extrabold text-blue-900 dark:text-blue-200">
                    Recommended 3D Styles for &ldquo;{topic.trim()}&rdquo;
                  </span>
                  <button
                    type="button"
                    onClick={() => setSuggestedStyles([])}
                    className="text-[10.5px] text-slate-500 hover:text-slate-800 dark:text-slate-400"
                  >
                    Clear
                  </button>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {suggestedStyles.map((st) => {
                    const isPicked = selectedId === st.id;
                    return (
                      <button
                        key={st.id}
                        type="button"
                        onClick={() => chooseStyle(st)}
                        className={`flex items-center gap-2.5 rounded-lg border p-2 text-left transition ${
                          isPicked
                            ? "border-blue-600 bg-white dark:bg-slate-900 ring-1 ring-blue-500"
                            : "border-slate-200 dark:border-white/10 bg-white/90 dark:bg-slate-900/70 hover:border-blue-400"
                        }`}
                      >
                        {st.card_url && (
                          <img src={st.card_url} alt={st.title} className="w-16 h-10 rounded object-cover shrink-0" />
                        )}
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center justify-between gap-1">
                            <span className="font-bold text-slate-900 dark:text-white truncate">{st.title}</span>
                            {st.match_score && (
                              <span className="text-[10px] font-bold text-emerald-700 dark:text-emerald-300 shrink-0">
                                {st.match_score}%
                              </span>
                            )}
                          </div>
                          <div className="text-[10px] text-slate-600 dark:text-slate-300 truncate">{st.why}</div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            <div>
              <label className="block font-bold text-slate-700 dark:text-slate-200 mb-1">
                Key Facts / Script Notes (Optional)
              </label>
              <textarea
                rows={2}
                value={contentNotes}
                onChange={(e) => setContentNotes(e.target.value)}
                placeholder="Paste facts, steps, or comparison points to build the 3D acts..."
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-white/15 bg-white dark:bg-[#09090b] text-slate-900 dark:text-white"
              />
            </div>

            <div className="grid grid-cols-3 gap-2.5">
              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-200 mb-1">Format</label>
                <select
                  value={aspectRatio}
                  onChange={(e) => setAspectRatio(e.target.value)}
                  className="w-full px-2.5 py-2 rounded-lg border border-slate-300 dark:border-white/15 bg-white dark:bg-[#09090b] text-slate-900 dark:text-white font-semibold"
                >
                  <option value="16:9">16:9 YouTube</option>
                  <option value="9:16">9:16 Shorts / Reels</option>
                </select>
              </div>
              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-200 mb-1">Language</label>
                <select
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                  className="w-full px-2.5 py-2 rounded-lg border border-slate-300 dark:border-white/15 bg-white dark:bg-[#09090b] text-slate-900 dark:text-white"
                >
                  <option value="en">English</option>
                  <option value="hi">Hindi</option>
                </select>
              </div>
              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-200 mb-1">Duration</label>
                <select
                  value={targetSeconds}
                  onChange={(e) => setTargetSeconds(Number(e.target.value))}
                  className="w-full px-2.5 py-2 rounded-lg border border-slate-300 dark:border-white/15 bg-white dark:bg-[#09090b] text-slate-900 dark:text-white"
                >
                  <option value={45}>~45s Short</option>
                  <option value={60}>~60s Standard</option>
                  <option value={90}>~90s Deep Dive</option>
                  <option value={120}>~2m Full Video</option>
                </select>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-1">
              <button
                id="btnGenerate3DVideo"
                type="button"
                disabled={Boolean(activeRunId)}
                onClick={() => void generate3dVideo()}
                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-bold shadow-sm transition"
              >
                <Sparkles className="w-4 h-4" />
                <span>{activeRunId ? "Rendering 3D Video..." : "Generate 3D Video Now"}</span>
              </button>
              <button
                type="button"
                disabled={demoBusy}
                onClick={() => void previewDemo()}
                className="inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-lg border border-slate-300 dark:border-white/15 bg-white dark:bg-slate-800 text-slate-800 dark:text-white font-semibold hover:bg-slate-100 dark:hover:bg-slate-700"
              >
                <Play className="w-3.5 h-3.5" />
                <span>{demoBusy ? "Rendering Demo..." : "Preview Style Demo"}</span>
              </button>
              {activeRunId && (
                <button
                  type="button"
                  onClick={() => void cancel3dRun()}
                  className="inline-flex items-center gap-1 px-3 py-2.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-bold"
                >
                  <Square className="w-3.5 h-3.5" /> Stop
                </button>
              )}
            </div>
            {statusMsg && <div className="text-xs font-medium text-blue-700 dark:text-teal-300">{statusMsg}</div>}

            <SmartAdvisorBox
              prompt={topic}
              angle={angle}
              aspectRatio={aspectRatio}
              compact
              onSelectRecommendation={(rec) => {
                if (rec.engine === "explainer3d" && rec.style_id) {
                  const found = styles3d.find((s) => s.id === rec.style_id);
                  if (found) chooseStyle(found);
                  else {
                    setSelectedId(rec.style_id);
                    setExplainer3dStyleId(rec.style_id);
                  }
                  return;
                }
                showToast(
                  `Applied ${rec.engine_label} recommendation (${rec.name}) — opening Studio Pro.`,
                  "success"
                );
                setSelectedEngine(rec.engine || "hyperframes");
                setSelectedAspect(rec.aspect_ratio || aspectRatio);
                if (topic.trim()) setTopicDraft(topic.trim());
                if (angle.trim()) setAngleDraft(angle.trim());
                showView("3", "create");
              }}
            />
          </div>

          {/* Right Active Style Card */}
          <div className="lg:col-span-5 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#09090b] p-3.5 space-y-2.5">
            {selectedStyle ? (
              <>
                <div className="flex items-center justify-between gap-2">
                  <span className="px-2 py-0.5 rounded bg-blue-600 text-white text-[10px] font-bold">
                    Selected 3D Style
                  </span>
                  {selectedStyle.benchmark_handle && (
                    <span className="text-[11px] font-bold text-blue-700 dark:text-sky-300">
                      {selectedStyle.benchmark_handle}{" "}
                      {selectedStyle.benchmark_subs ? `(${selectedStyle.benchmark_subs})` : ""}
                    </span>
                  )}
                </div>
                {demoUrl ? (
                  <video controls autoPlay className="w-full h-44 rounded-lg bg-black border border-slate-200 dark:border-white/10" src={demoUrl} />
                ) : selectedStyle.card_url ? (
                  <img
                    src={selectedStyle.card_url}
                    alt={selectedStyle.title}
                    className="w-full h-44 rounded-lg object-cover border border-slate-200 dark:border-white/10"
                  />
                ) : null}
                <div>
                  <div className="text-sm font-extrabold text-slate-900 dark:text-white">{selectedStyle.title}</div>
                  <div className="text-[11px] text-slate-600 dark:text-slate-300 mt-0.5">
                    {selectedStyle.tagline || selectedStyle.description}
                  </div>
                </div>
                <div className="flex items-center gap-1.5 pt-1">
                  {(selectedStyle.palette || []).map((c, idx) => (
                    <span
                      key={idx}
                      className="w-4 h-4 rounded-full border border-slate-300 dark:border-white/25"
                      style={{ backgroundColor: c }}
                      title={c}
                    />
                  ))}
                  <span className="ml-auto text-[10.5px] mono text-slate-600 dark:text-slate-400">
                    {selectedStyle.station_title} • BGM: {selectedStyle.bgm || "auto"}
                  </span>
                </div>
              </>
            ) : (
              <div className="py-12 text-center text-slate-500">Loading 133 Three.js 3D styles...</div>
            )}
          </div>
        </div>

        {/* Live Progress */}
        {liveRun && (
          <div className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#09090b] p-3.5 space-y-2">
            <div className="flex items-center justify-between text-xs font-bold text-slate-900 dark:text-white">
              <span>{liveRun.stage || "Three.js Pipeline"}</span>
              <span className="mono">{liveRun.progress_pct || 0}%</span>
            </div>
            <div className="w-full h-2 rounded-full bg-slate-200 dark:bg-white/10 overflow-hidden">
              <div
                className={`h-full transition-all duration-300 ${
                  liveRun.status === "error" ? "bg-rose-600" : "bg-blue-600"
                }`}
                style={{ width: `${liveRun.progress_pct || 0}%` }}
              />
            </div>
          </div>
        )}

        {/* Rendered 3D Result */}
        {renderResult && renderResult.video_url && (
          <div className="rounded-xl border border-emerald-300 dark:border-emerald-500/35 bg-white dark:bg-[#09090b] p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-extrabold text-emerald-700 dark:text-emerald-300">
                <Film className="w-4 h-4" />
                <span>3D Video Rendered: {renderResult.topic} ({renderResult.duration || 0}s)</span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => moveRenderedVideoToCritic(renderResult.video_url, renderResult.slug, "tools")}
                  className="px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white font-bold text-[11px]"
                >
                  Critic &amp; Prompt Fixer →
                </button>
                <a
                  href={renderResult.video_url}
                  download
                  className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-[11px]"
                >
                  ⬇ Download MP4
                </a>
              </div>
            </div>
            <video controls className="w-full max-w-2xl max-h-96 rounded-lg bg-black" src={renderResult.video_url} />
            <VideoReviewStrip review={renderResult.video_review} />
          </div>
        )}
      </div>

      {/* 133 Styles Catalog Grid */}
      <div className="rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#0d1118] p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-extrabold text-slate-900 dark:text-white">
              Browse All {styles3d.length || 133} Three.js Channel Styles
            </h3>
            <p className="text-[11px] text-slate-600 dark:text-slate-300">
              Click any card to select that 3D stage, camera palette, and procedural audio look.
            </p>
          </div>
          <input
            id="threeDSearchInput"
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search @Vox, @ByteByteGo, @fern-tv, hardware, cosmos..."
            className="w-full sm:w-72 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-white/15 bg-white dark:bg-[#09090b] text-xs text-slate-900 dark:text-white"
          />
        </div>

        <div className="flex flex-wrap gap-1.5">
          <button
            type="button"
            onClick={() => setStationFilter("all")}
            className={`px-2.5 py-1 rounded-lg border text-[11px] font-semibold ${
              stationFilter === "all"
                ? "bg-blue-600 border-blue-700 text-white"
                : "bg-slate-50 dark:bg-[#09090b] border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300"
            }`}
          >
            All ({styles3d.length})
          </button>
          {stations3d.map((st) => (
            <button
              key={st.id}
              type="button"
              onClick={() => setStationFilter(st.id)}
              className={`px-2.5 py-1 rounded-lg border text-[11px] font-semibold ${
                stationFilter === st.id
                  ? "bg-blue-600 border-blue-700 text-white"
                  : "bg-slate-50 dark:bg-[#09090b] border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300"
              }`}
            >
              {st.title} ({st.count})
            </button>
          ))}
        </div>

        <div id="threeDStylesGrid" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3 max-h-[620px] overflow-y-auto pr-1">
          {filteredStyles.map((s) => {
            const active = selectedId === s.id;
            return (
              <div
                key={s.id}
                onClick={() => chooseStyle(s)}
                className={`cursor-pointer rounded-xl border p-2.5 transition flex flex-col justify-between ${
                  active
                    ? "border-blue-600 bg-blue-50/70 dark:bg-blue-950/30 ring-1 ring-blue-500"
                    : "border-slate-200 dark:border-white/10 bg-white dark:bg-[#09090b] hover:border-blue-400"
                }`}
              >
                <div>
                  {s.card_url && (
                    <img
                      src={s.card_url}
                      alt={s.title}
                      loading="lazy"
                      className="w-full h-28 rounded-lg object-cover border border-slate-200 dark:border-white/10 mb-2"
                    />
                  )}
                  <div className="flex items-center justify-between gap-1">
                    <span className="text-[10px] font-bold text-blue-700 dark:text-sky-300 truncate">
                      {s.station_title}
                    </span>
                    {s.benchmark_handle && (
                      <span className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-white/10 text-[9.5px] font-bold text-slate-700 dark:text-slate-200 shrink-0">
                        {s.benchmark_handle}
                      </span>
                    )}
                  </div>
                  <div className="mt-1 font-extrabold text-slate-900 dark:text-white text-xs">{s.title}</div>
                  <p className="mt-0.5 text-[10.5px] text-slate-600 dark:text-slate-300 line-clamp-2">
                    {s.tagline || s.description}
                  </p>
                </div>
                <div className="mt-2 pt-2 border-t border-slate-100 dark:border-white/10 flex items-center justify-between">
                  <div className="flex items-center gap-1">
                    {(s.palette || []).slice(0, 4).map((c, idx) => (
                      <span key={idx} className="w-2.5 h-2.5 rounded-full border border-slate-300 dark:border-white/20" style={{ backgroundColor: c }} />
                    ))}
                  </div>
                  <span className="text-[10.5px] font-bold text-blue-600 dark:text-teal-300">
                    {active ? "✓ Selected" : "Select Style →"}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
