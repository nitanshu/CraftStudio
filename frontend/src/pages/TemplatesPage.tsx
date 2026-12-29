import React, { useEffect, useMemo, useState } from "react";
import { apiDelete, apiGet, apiPost } from "../api/client";
import { useStudio } from "../context/StudioContext";
import type { TemplateItem } from "../types/studio";
import { detectTemplateEngine, extractTemplateTopic, extractYouTubeId } from "../utils/format";

const ENGINE_LABELS: Record<string, string> = {
  hyperframes: "HyperFrames",
  explainer3d: "Three.js 3D",
  explainroo: "Instant Video",
  inhouse_animated: "2.5D Isometric",
  revideo: "Revideo TS",
  comfyui_wan22: "Wan 2.2 AI",
  fal_ai: "fal.ai AI",
};

export const TemplatesPage: React.FC = () => {
  const {
    templates,
    selectedTemplate,
    setSelectedTemplate,
    loadTemplates,
    loadDashboard,
    applyTemplate,
    plan,
    qaSlug,
    showConfirmModal,
    showToast,
    setSimpleHandoff,
    setRatioConverterHandoff,
    setSelectedAspect,
    setSelectedEngine,
    setExplainer3dStyleId,
    showView,
  } = useStudio();

  const [categoryFilter, setCategoryFilter] = useState("All");
  const [engineFilter, setEngineFilter] = useState("all");
  const [detailId, setDetailId] = useState<string | null>(null);
  const [openActionId, setOpenActionId] = useState<string | null>(null);
  const [syncingYt, setSyncingYt] = useState(false);
  const [detailPlayDemoMp4, setDetailPlayDemoMp4] = useState(false);
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [styles3d, setStyles3d] = useState<any[]>([]);
  const [stations3d, setStations3d] = useState<any[]>([]);
  const [station3d, setStation3d] = useState("all");
  const [search3d, setSearch3d] = useState("");
  const [detail3dId, setDetail3dId] = useState<string | null>(null);
  const [demo3dUrl, setDemo3dUrl] = useState<string>("");
  const [demo3dBusy, setDemo3dBusy] = useState(false);

  useEffect(() => {
    apiGet<{ styles?: any[]; stations?: any[] }>("/api/explainer3d/styles?limit=200")
      .then((res) => {
        setStyles3d(res.styles || []);
        setStations3d(res.stations || []);
      })
      .catch(() => {});
  }, []);

  const categories = useMemo(() => {
    const base = [
      "All",
      "Published YouTube",
      "Video Analyzer",
      "Studio Preset",
      "Three.js 3D (133)",
      "Instant Video",
      "Kids & Learning",
      "Animated Reels",
    ];
    const present = new Set(templates.map((t) => t.category).filter(Boolean));
    return base.filter(
      (c) =>
        c === "All" ||
        ["Published YouTube", "Video Analyzer", "Studio Preset", "Three.js 3D (133)"].includes(c) ||
        present.has(c)
    );
  }, [templates]);

  const filtered3d = useMemo(() => {
    const q = search3d.trim().toLowerCase();
    return styles3d.filter((s) => {
      if (station3d !== "all" && s.station !== station3d) return false;
      if (!q) return true;
      return `${s.id} ${s.title} ${s.tagline} ${s.benchmark_channel} ${s.benchmark_handle}`.toLowerCase().includes(q);
    });
  }, [styles3d, station3d, search3d]);

  const detail3d = useMemo(
    () => (categoryFilter === "Three.js 3D (133)" ? styles3d.find((s) => s.id === detail3dId) || null : null),
    [categoryFilter, styles3d, detail3dId]
  );

  const preview3dDemo = async (styleId: string) => {
    setDemo3dBusy(true);
    setDemo3dUrl("");
    try {
      const res = await apiPost<any>("/api/explainer3d/render-demo", { style_id: styleId, aspectRatio: "16:9" });
      if (res?.demo_url) setDemo3dUrl(res.demo_url);
      showToast(`3D demo ready for ${styleId}!`, "success");
    } catch (e: any) {
      showToast(e?.message || "Demo render failed", "error");
    } finally {
      setDemo3dBusy(false);
    }
  };

  const use3dInInstant = (st: any) => {
    setSimpleHandoff({
      topic: st.demo_title || st.title,
      angle: st.tagline || st.title,
      engine: "explainer3d",
      style_id: st.id,
      aspectRatio: "16:9",
    });
    showView("simple");
    showToast(`Loaded 3D style "${st.title}" in Instant Video!`, "success");
  };

  const use3dInStudioPro = (st: any) => {
    setSelectedEngine("explainer3d");
    setExplainer3dStyleId(st.id);
    showView("6", "create");
    showToast(`Selected Three.js style "${st.title}" in Studio Pro!`, "success");
  };

  const filtered = useMemo(
    () =>
      templates.filter((t) => {
        if (categoryFilter !== "All" && t.category !== categoryFilter) return false;
        const detEng = detectTemplateEngine(t);
        if (engineFilter === "ai_chars") {
          return ["comfyui_wan22", "fal_ai", "gemini_veo"].includes(detEng);
        }
        if (engineFilter !== "all" && detEng !== engineFilter) return false;
        return true;
      }),
    [templates, categoryFilter, engineFilter]
  );

  const detailTpl = useMemo(() => templates.find((t) => t.id === detailId) || null, [templates, detailId]);

  const setDefaultTemplate = async (templateId: string) => {
    try {
      const res = await apiPost<any>(`/api/templates/set-default/${encodeURIComponent(templateId)}`, {});
      if (res?.template) {
        setSelectedTemplate(res.template);
        showToast(`Set "${res.template.name}" as your Go-To Main Default template!`, "success");
      }
      await loadTemplates();
    } catch (e: any) {
      showToast(e?.message || "Failed", "error");
    }
  };

  const discardTemplateItem = async (tpl: TemplateItem) => {
    setOpenActionId(null);
    const label = String(tpl.name || tpl.id).replace(/^Distributed Craft:\s*/i, "");
    const ok = await showConfirmModal({
      title: tpl.category === "Published YouTube" ? "Discard Published YouTube Template?" : "Discard Template?",
      message: `Remove "${label}" from your Templates library?`,
      confirmText: "Discard",
      tone: "error",
    });
    if (!ok) return;
    await apiDelete(`/api/templates/${encodeURIComponent(tpl.id)}`);
    if (detailId === tpl.id) setDetailId(null);
    if (selectedTemplate?.id === tpl.id) setSelectedTemplate(null);
    showToast(`Discarded "${label}" from Templates.`, "success");
    await Promise.all([loadTemplates(), loadDashboard()]);
  };

  const syncYoutubeTemplates = async () => {
    if (syncingYt) return;
    setSyncingYt(true);
    try {
      const res = await apiPost<any>("/api/social/refresh", {});
      await Promise.all([loadTemplates(), loadDashboard()]);
      if (!res?.youtube?.connected) {
        showToast("Connect your YouTube channel via OAuth in Settings first.", "warning");
      } else {
        const cnt = (res?.youtube?.recent_videos || []).length;
        showToast(`Synced ${cnt} YouTube upload(s) from your connected OAuth channel.`, "success");
      }
    } catch (e: any) {
      showToast(e?.message || "YouTube OAuth sync failed", "error");
    } finally {
      setSyncingYt(false);
    }
  };

  const convertTemplateRatio = (tpl: TemplateItem, mode: "converter" | "regenerate" = "converter") => {
    setOpenActionId(null);
    const currentAr = tpl.aspect_ratio || "16:9";
    const targetAr = currentAr === "9:16" ? "16:9" : "9:16";
    const detEng = detectTemplateEngine(tpl);
    const topicVal = extractTemplateTopic(tpl);
    const cleanName = String(tpl.name || "").replace(/^Distributed Craft:\s*/i, "");

    if (mode === "regenerate") {
      void applyTemplate(tpl.id, "studio").then(() => {
        setSelectedAspect(targetAr);
        showToast(`Configured "${cleanName}" to re-generate natively in ${targetAr}!`, "success");
      });
      return;
    }

    setRatioConverterHandoff({
      templateId: tpl.id,
      title: cleanName,
      sourceUrl: tpl.demo_url || "",
      sourceSlug: tpl.source_slug || "",
      youtubeUrl: tpl.youtube_url || "",
      thumbnailUrl: tpl.thumbnail_url || "",
      currentAr,
      targetAr,
      engine: detEng,
      voice: tpl.voice || "en-US-AndrewNeural",
      topic: topicVal,
    });
    showView("tools", "tools");
    showToast(`Opened Ratio Converter for "${cleanName}" (${currentAr} → ${targetAr}).`, "info");
  };

  const saveActiveAsTemplate = async () => {
    const slug = plan?.slug || qaSlug || "";
    const defName = plan?.topic ? `${plan.topic} Style` : slug ? `${slug} Style` : "Custom Distributed Craft Style";
    const modalRes = await showConfirmModal({
      title: "Save Reusable Template",
      message: `Save "${defName}" as a reusable template?`,
      confirmText: "Save Template",
      cancelText: "Cancel",
      showPrompt: true,
      promptLabel: "Template Name",
      promptValue: defName,
      returnPromptObject: true,
    });
    if (!modalRes || typeof modalRes !== "object" || !modalRes.confirmed) return;
    const res = await apiPost<any>("/api/templates/save", {
      name: String(modalRes.prompt || "").trim() || defName,
      slug,
      default_topic: plan?.topic || "",
      engine: plan?.renderEngine || "hyperframes",
      voice: plan?.voice || "en-US-AndrewNeural",
      aspect_ratio: plan?.aspectRatio || "16:9",
    });
    showToast(`Saved template "${res.template.name}"!`, "success");
    await loadTemplates();
  };

  const toggle10s = (id: string, v: HTMLVideoElement | null) => {
    if (!v) return;
    if (playingId === id && !v.paused) {
      v.pause();
      setPlayingId(null);
      return;
    }
    const dur = Number.isFinite(v.duration) && v.duration > 0 ? v.duration : 24;
    const startAt = dur > 14 ? 3 : 0;
    if (v.currentTime < startAt || v.currentTime >= Math.min(dur, startAt + 10) - 0.2) {
      try {
        v.currentTime = startAt;
      } catch {}
    }
    v.play().catch(() => {
      v.muted = true;
      v.play().catch(() => {});
    });
    setPlayingId(id);
  };

  return (
    <div id="view-templates" className="view space-y-4 text-xs pb-8">
      <div className="glass-card p-4 space-y-3">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-2.5">
          <div>
            <h3 className="text-lg font-extrabold text-white tracking-tight">Video Templates</h3>
            <p className="text-[11px] text-zinc-400">
              Compact one-page list — click any row to inspect full visual details &amp; voice preset, or click{" "}
              <strong className="text-zinc-200">Use</strong> directly.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <button
              id="btnSyncTemplatesYt"
              type="button"
              disabled={syncingYt}
              onClick={() => void syncYoutubeTemplates()}
              className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-bold text-[11px]"
            >
              {syncingYt ? "Syncing YT..." : "↻ Sync YouTube"}
            </button>
            <button
              type="button"
              onClick={() => void saveActiveAsTemplate()}
              className="px-3 py-1.5 rounded-lg bg-violet-500/20 hover:bg-violet-500/30 border border-violet-400/40 text-violet-200 font-bold text-[11px]"
            >
              + Save Active Project
            </button>
            <button
              type="button"
              onClick={() => void loadTemplates()}
              className="px-2.5 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-zinc-200 text-[11px]"
            >
              ↻ Refresh
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-white/[0.07]">
          <div id="templateCategoryTabs" className="flex flex-wrap gap-1.5">
            {categories.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => {
                  setCategoryFilter(c);
                  if (c === "Three.js 3D (133)") setEngineFilter("all");
                }}
                className={`px-3 py-1 rounded-lg border text-[11px] font-semibold transition ${
                  c === categoryFilter
                    ? "bg-teal-400/20 border-teal-400/50 text-teal-200"
                    : "bg-[#09090b] border-white/10 text-zinc-400 hover:text-white"
                }`}
              >
                {c}
              </button>
            ))}
          </div>

          {selectedTemplate && (
            <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-teal-500/12 border border-teal-400/35 text-teal-200 text-[11px]">
              <span className="text-zinc-400">Active:</span>
              <strong className="text-white max-w-[220px] truncate">
                {String(selectedTemplate.name).replace(/^Distributed Craft:\s*/i, "")}
              </strong>
              <span className="text-teal-300 mono">
                · {selectedTemplate.engine} · {selectedTemplate.aspect_ratio}
              </span>
            </div>
          )}
        </div>

        {categoryFilter !== "Three.js 3D (133)" && (
          <div id="templateEngineFilterBar" className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-white/[0.06]">
            <span className="text-[10px] font-bold uppercase tracking-wider text-zinc-400 mr-1">By Engine:</span>
            {[
              { id: "all", label: "All Engines" },
              { id: "hyperframes", label: "HyperFrames 2D" },
              { id: "explainroo", label: "Explainroo Sketch" },
              { id: "revideo", label: "Revideo TS" },
              { id: "inhouse_animated", label: "2.5D Isometric" },
              { id: "ai_chars", label: "AI Action / Characters" },
            ].map((engOpt) => (
              <button
                key={engOpt.id}
                type="button"
                onClick={() => setEngineFilter(engOpt.id)}
                className={`px-2.5 py-0.5 rounded-full border text-[10.5px] font-semibold transition ${
                  engineFilter === engOpt.id
                    ? "bg-sky-500/20 border-sky-400/50 text-sky-200"
                    : "bg-white/[0.03] border-white/10 text-zinc-400 hover:text-white"
                }`}
              >
                {engOpt.label}
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {categoryFilter === "Three.js 3D (133)" ? (
          <>
            <div id="templatesGrid" className={`${detail3d ? "lg:col-span-7" : "lg:col-span-12"} glass-card p-3 space-y-3`}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    onClick={() => setStation3d("all")}
                    className={`px-2.5 py-1 rounded-lg border text-[11px] font-semibold ${
                      station3d === "all" ? "subtab-active" : "bg-[#09090b] border-white/10 text-zinc-400"
                    }`}
                  >
                    All ({styles3d.length})
                  </button>
                  {stations3d.map((st) => (
                    <button
                      key={st.id}
                      type="button"
                      onClick={() => setStation3d(st.id)}
                      className={`px-2.5 py-1 rounded-lg border text-[11px] font-semibold ${
                        station3d === st.id ? "subtab-active" : "bg-[#09090b] border-white/10 text-zinc-400"
                      }`}
                    >
                      {st.title.split(" ")[0]} ({st.count})
                    </button>
                  ))}
                </div>
                <input
                  id="searchExplainer3dStyles"
                  type="text"
                  value={search3d}
                  onChange={(e) => setSearch3d(e.target.value)}
                  placeholder="Search 133 styles or @channel..."
                  className="px-3 py-1.5 rounded-lg bg-[#09090b] border border-white/10 text-xs w-56"
                />
              </div>

              <div className="overflow-x-auto max-h-[600px] overflow-y-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-white/10 bg-white/[0.03] text-[10px] uppercase tracking-wider text-zinc-400">
                      <th className="py-2 px-3 w-24">Preview</th>
                      <th className="py-2 px-3">Three.js Style</th>
                      <th className="py-2 px-3">Channel Benchmark</th>
                      <th className="py-2 px-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.06]">
                    {filtered3d.map((s) => {
                      const isDet = detail3dId === s.id;
                      return (
                        <tr
                          key={s.id}
                          onClick={() => {
                            setDetail3dId(isDet ? null : s.id);
                            setDemo3dUrl("");
                          }}
                          className={`cursor-pointer transition ${isDet ? "bg-teal-500/10" : "hover:bg-white/[0.03]"}`}
                        >
                          <td className="py-2 px-3">
                            {s.card_url ? (
                              <img
                                src={s.card_url}
                                alt={s.title}
                                loading="lazy"
                                className="w-20 h-11 rounded object-cover border border-white/15"
                              />
                            ) : (
                              <div className="w-20 h-11 rounded bg-white/5 border border-white/10" />
                            )}
                          </td>
                          <td className="py-2 px-3 min-w-[200px]">
                            <div className="font-bold text-white text-xs">{s.title}</div>
                            <div className="text-[10px] text-zinc-400 mt-0.5 truncate max-w-md">{s.tagline}</div>
                          </td>
                          <td className="py-2 px-3 whitespace-nowrap text-[11px]">
                            {s.benchmark_handle ? (
                              <span className="px-2 py-0.5 rounded bg-sky-500/15 border border-sky-400/30 text-sky-300 font-semibold">
                                {s.benchmark_handle} {s.benchmark_subs ? `(${s.benchmark_subs})` : ""}
                              </span>
                            ) : (
                              <span className="text-zinc-500">{s.station_title}</span>
                            )}
                          </td>
                          <td className="py-2 px-3 text-right whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                            <div className="inline-flex items-center gap-1">
                              <button
                                type="button"
                                onClick={() => {
                                  setDetail3dId(isDet ? null : s.id);
                                  setDemo3dUrl("");
                                }}
                                className="px-2 py-1 rounded bg-white/5 hover:bg-white/10 border border-white/10 text-zinc-200 text-[10px] font-semibold"
                              >
                                {isDet ? "Hide" : "Inspect"}
                              </button>
                              <button
                                type="button"
                                onClick={() => use3dInInstant(s)}
                                className="px-2.5 py-1 rounded bg-teal-400 hover:bg-teal-300 text-zinc-950 text-[10px] font-extrabold"
                              >
                                Instant Video
                              </button>
                              <button
                                type="button"
                                onClick={() => use3dInStudioPro(s)}
                                className="px-2 py-1 rounded bg-sky-400 hover:bg-sky-300 text-zinc-950 text-[10px] font-bold"
                              >
                                Studio Pro
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            {detail3d && (
              <div id="templateDetailPanel" className="lg:col-span-5 lg:sticky lg:top-4 glass-card p-4 space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h4 className="text-sm font-extrabold text-white leading-snug">{detail3d.title}</h4>
                    <div className="text-[11px] text-zinc-400 mt-0.5">
                      {detail3d.station_title} {detail3d.benchmark_handle ? `• ${detail3d.benchmark_handle}` : ""}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setDetail3dId(null)}
                    className="px-2 py-1 rounded bg-white/5 hover:bg-white/10 text-zinc-300 text-xs"
                  >
                    ✕
                  </button>
                </div>
                {demo3dUrl ? (
                  <video controls autoPlay className="w-full max-h-56 rounded-xl bg-black border border-white/10" src={demo3dUrl} />
                ) : detail3d.card_url ? (
                  <img src={detail3d.card_url} alt={detail3d.title} className="w-full max-h-56 rounded-xl object-cover border border-white/10" />
                ) : null}
                <p className="text-[11px] text-zinc-300 leading-relaxed">{detail3d.tagline}</p>
                <div className="flex items-center gap-1.5">
                  <span className="text-[10px] uppercase text-zinc-400 mr-1">Palette:</span>
                  {(detail3d.palette || []).map((c: string, i: number) => (
                    <span key={i} className="w-4 h-4 rounded-full border border-white/20" style={{ backgroundColor: c }} title={c} />
                  ))}
                  <span className="ml-auto text-[10px] mono text-teal-300">BGM: {detail3d.bgm}</span>
                </div>
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => use3dInInstant(detail3d)}
                    className="flex-1 px-3 py-2 rounded-lg bg-teal-400 hover:bg-teal-300 text-zinc-950 font-extrabold text-xs"
                  >
                    Use in Instant Video
                  </button>
                  <button
                    type="button"
                    onClick={() => use3dInStudioPro(detail3d)}
                    className="px-3 py-2 rounded-lg bg-sky-400 hover:bg-sky-300 text-zinc-950 font-bold text-xs"
                  >
                    Use in Studio Pro
                  </button>
                  <button
                    type="button"
                    disabled={demo3dBusy}
                    onClick={() => void preview3dDemo(detail3d.id)}
                    className="px-3 py-2 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-zinc-200 font-semibold text-[11px]"
                  >
                    {demo3dBusy ? "Rendering 3D..." : "▶ Preview 3D Demo MP4"}
                  </button>
                </div>
              </div>
            )}
          </>
        ) : (
        <>
        <div id="templatesGrid" className={`${detailTpl ? "lg:col-span-7" : "lg:col-span-12"} glass-card overflow-visible`}>
          {!filtered.length ? (
            <div className="p-6 text-center text-zinc-400">No templates in this category yet.</div>
          ) : (
            <div className="overflow-x-auto pb-28">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-white/10 bg-white/[0.03] text-[10px] uppercase tracking-wider text-zinc-400">
                    <th className="py-2 px-3 w-32">Preview</th>
                    <th className="py-2 px-3">Template</th>
                    <th className="py-2 px-3 whitespace-nowrap">Engine · Format</th>
                    <th className="py-2 px-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.06]">
                  {filtered.map((t) => {
                    const isSel = selectedTemplate?.id === t.id;
                    const isDet = detailId === t.id;
                    const isMenuOpen = openActionId === t.id;
                    const cleanName = String(t.name || "").replace(/^Distributed Craft:\s*/i, "");
                    const detEng = detectTemplateEngine(t);
                    const engTxt = ENGINE_LABELS[detEng] || detEng;
                    const targetAr = t.aspect_ratio === "9:16" ? "16:9" : "9:16";
                    return (
                      <tr
                        key={t.id}
                        onClick={() => {
                          setDetailId(isDet ? null : t.id);
                          setDetailPlayDemoMp4(false);
                          setOpenActionId(null);
                        }}
                        className={`cursor-pointer transition ${
                          isDet ? "bg-teal-500/10" : isSel ? "bg-white/[0.04]" : "hover:bg-white/[0.03]"
                        }`}
                      >
                        <td className="py-2 px-3" onClick={(e) => e.stopPropagation()}>
                          <div className="relative w-28 h-16 rounded-lg overflow-hidden bg-slate-900 border border-slate-200 dark:border-white/15 shrink-0">
                            {t.thumbnail_url && playingId !== t.id ? (
                              <img
                                src={t.thumbnail_url}
                                alt={cleanName}
                                onClick={() => {
                                  setDetailId(t.id);
                                  setDetailPlayDemoMp4(false);
                                }}
                                className="w-full h-full object-cover cursor-pointer"
                              />
                            ) : (
                              <video
                                id={`tpl-row-vid-${t.id}`}
                                playsInline
                                preload="metadata"
                                poster={t.thumbnail_url || undefined}
                                onTimeUpdate={(e) => {
                                  const v = e.currentTarget;
                                  const startAt = (v.duration || 24) > 14 ? 3 : 0;
                                  if (v.currentTime >= Math.min(v.duration || 24, startAt + 10)) v.currentTime = startAt;
                                }}
                                onClick={(e) => toggle10s(t.id, e.currentTarget)}
                                className="w-full h-full object-cover cursor-pointer"
                                src={t.demo_url}
                              />
                            )}
                            <button
                              type="button"
                              onClick={() => {
                                if (t.thumbnail_url && playingId !== t.id) {
                                  setDetailId(t.id);
                                  setDetailPlayDemoMp4(false);
                                } else {
                                  toggle10s(t.id, document.getElementById(`tpl-row-vid-${t.id}`) as HTMLVideoElement);
                                }
                              }}
                              className="absolute bottom-0.5 right-0.5 px-1 rounded bg-black/80 text-[9px] font-bold text-teal-300"
                            >
                              {playingId === t.id ? "⏸" : "▶"}
                            </button>
                          </div>
                        </td>
                        <td className="py-2 px-3 min-w-[200px]">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span className="font-bold text-white text-xs">{cleanName}</span>
                            {t.is_default && (
                              <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 border border-emerald-400/35 text-emerald-300 text-[9px] font-extrabold">
                                ★ DEFAULT
                              </span>
                            )}
                            {t.category === "Published YouTube" && (
                              <span className="px-1.5 py-0.5 rounded bg-rose-500/15 border border-rose-400/35 text-rose-300 text-[9px] font-bold">
                                YouTube Live
                              </span>
                            )}
                            <span className="px-1.5 py-0.5 rounded bg-sky-500/15 border border-sky-400/35 text-sky-200 text-[9px] font-bold">
                              {t.created_by_label || `Created by ${engTxt}`}
                            </span>
                          </div>
                          <div className="text-[10px] text-zinc-400 mt-0.5">
                            {t.category || "Template"} • {t.dimension || "2D/3D"} • {t.voice || "Auto Voice"}
                          </div>
                        </td>
                        <td className="py-2 px-3 whitespace-nowrap text-[11px]">
                          <span className="text-teal-300 font-semibold">{engTxt}</span>
                          <span className="text-zinc-500 mx-1">·</span>
                          <span className="text-sky-300 mono">{t.aspect_ratio || "16:9"}</span>
                        </td>
                        <td className="py-2 px-3 text-right whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                          <div className="relative inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => {
                                setDetailId(isDet ? null : t.id);
                                setDetailPlayDemoMp4(false);
                                setOpenActionId(null);
                              }}
                              className="px-2.5 py-1 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-zinc-200 text-[10.5px] font-semibold"
                            >
                              {isDet ? "Hide" : "Details"}
                            </button>
                            <button
                              type="button"
                              data-testid="tplActionsDropdownBtn"
                              onClick={() => setOpenActionId(isMenuOpen ? null : t.id)}
                              className="px-2.5 py-1 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-[10.5px] font-bold"
                            >
                              Actions ▾
                            </button>

                            {isMenuOpen && (
                              <div
                                data-testid="tplActionsMenu"
                                className="absolute right-0 top-full mt-1 z-30 w-52 rounded-xl border border-slate-200 dark:border-white/15 bg-white dark:bg-[#13141a] shadow-2xl py-1 text-left"
                              >
                                <button
                                  type="button"
                                  onClick={() => {
                                    setOpenActionId(null);
                                    void applyTemplate(t.id, "studio");
                                  }}
                                  className="w-full px-3 py-1.5 text-[11px] font-semibold text-slate-800 dark:text-slate-100 hover:bg-slate-100 dark:hover:bg-white/10"
                                >
                                  Use in Studio Pro
                                </button>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setOpenActionId(null);
                                    void applyTemplate(t.id, "instant");
                                  }}
                                  className="w-full px-3 py-1.5 text-[11px] font-semibold text-slate-800 dark:text-slate-100 hover:bg-slate-100 dark:hover:bg-white/10"
                                >
                                  Use in Instant Video
                                </button>
                                <button
                                  type="button"
                                  onClick={() => convertTemplateRatio(t, "converter")}
                                  className="w-full px-3 py-1.5 text-[11px] font-bold text-blue-700 dark:text-sky-300 hover:bg-blue-50 dark:hover:bg-white/10"
                                >
                                  Convert Ratio → {targetAr}
                                </button>
                                <button
                                  type="button"
                                  onClick={() => convertTemplateRatio(t, "regenerate")}
                                  className="w-full px-3 py-1.5 text-[11px] font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-white/10"
                                >
                                  Re-Generate in {targetAr}
                                </button>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setOpenActionId(null);
                                    void applyTemplate(t.id, "automate");
                                  }}
                                  className="w-full px-3 py-1.5 text-[11px] font-semibold text-amber-700 dark:text-amber-300 hover:bg-amber-50 dark:hover:bg-white/10"
                                >
                                  Auto-Run Pipeline
                                </button>
                                {!t.is_default && (
                                  <button
                                    type="button"
                                    onClick={() => {
                                      setOpenActionId(null);
                                      void setDefaultTemplate(t.id);
                                    }}
                                    className="w-full px-3 py-1.5 text-[11px] font-semibold text-emerald-700 dark:text-emerald-300 hover:bg-emerald-50 dark:hover:bg-white/10"
                                  >
                                    ★ Set Default
                                  </button>
                                )}
                                <div className="my-1 border-t border-slate-200 dark:border-white/10" />
                                <button
                                  type="button"
                                  onClick={() => void discardTemplateItem(t)}
                                  className="w-full px-3 py-1.5 text-[11px] font-bold text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-500/15"
                                >
                                  Discard
                                </button>
                              </div>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {detailTpl && (
          <div id="templateDetailPanel" className="lg:col-span-5 lg:sticky lg:top-4 glass-card p-4 space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <h4 className="text-sm font-extrabold text-white leading-snug">{detailTpl.name}</h4>
                <div className="text-[11px] text-zinc-400 mt-0.5">{detailTpl.source_label || ""}</div>
              </div>
              <button
                type="button"
                onClick={() => setDetailId(null)}
                className="px-2 py-1 rounded bg-white/5 hover:bg-white/10 text-zinc-300 text-xs"
              >
                ✕
              </button>
            </div>
            {extractYouTubeId(detailTpl.youtube_url) && !detailPlayDemoMp4 ? (
              <div className="space-y-1.5">
                <iframe
                  className="w-full aspect-video max-h-56 rounded-xl bg-black border border-white/10"
                  src={`https://www.youtube.com/embed/${extractYouTubeId(detailTpl.youtube_url)}?rel=0`}
                  title={detailTpl.name}
                  allowFullScreen
                />
                <div className="flex items-center justify-between text-[10.5px]">
                  <a
                    href={detailTpl.youtube_url}
                    target="_blank"
                    rel="noreferrer"
                    className="font-semibold text-blue-600 dark:text-sky-300 hover:underline"
                  >
                    Watch on YouTube ↗
                  </a>
                  <button
                    type="button"
                    onClick={() => setDetailPlayDemoMp4(true)}
                    className="text-zinc-400 hover:text-white underline"
                  >
                    Preview Local Style Demo MP4
                  </button>
                </div>
              </div>
            ) : (
              <div className="space-y-1">
                <video
                  controls
                  preload="metadata"
                  poster={detailTpl.thumbnail_url || undefined}
                  className="w-full max-h-52 rounded-xl bg-black border border-white/10"
                  src={detailTpl.demo_url}
                />
                {extractYouTubeId(detailTpl.youtube_url) && (
                  <button
                    type="button"
                    onClick={() => setDetailPlayDemoMp4(false)}
                    className="text-[10.5px] font-semibold text-blue-600 dark:text-sky-300 hover:underline"
                  >
                    ← Back to YouTube Video Embed
                  </button>
                )}
              </div>
            )}
            <p className="text-[11px] text-zinc-300 leading-relaxed">{detailTpl.description || ""}</p>
            <div className="grid grid-cols-2 gap-2 text-[11px]" data-testid="templateTechnicalSpecsGrid">
              <div className="glass-card-inner p-2">
                <span className="text-zinc-500 block text-[10px] uppercase">Engine</span>
                <strong className="text-teal-300 mono">
                  {detailTpl.created_by_label || detailTpl.engine}
                </strong>
              </div>
              <div className="glass-card-inner p-2">
                <span className="text-zinc-500 block text-[10px] uppercase">Voiceover</span>
                <strong className="text-sky-300 mono truncate block">{detailTpl.voice}</strong>
              </div>
              <div className="glass-card-inner p-2">
                <span className="text-zinc-500 block text-[10px] uppercase">Resolution / FPS</span>
                <strong className="text-zinc-200 mono">
                  {detailTpl.technical_attributes?.resolution || (detailTpl.aspect_ratio === "9:16" ? "1080x1920" : "1920x1080")} · {detailTpl.technical_attributes?.fps || 30}fps
                </strong>
              </div>
              <div className="glass-card-inner p-2">
                <span className="text-zinc-500 block text-[10px] uppercase">Story &amp; Audio</span>
                <strong className="text-zinc-200 truncate block">
                  {detailTpl.story_mode || "tech"} · {detailTpl.audio_mode || "narration"}
                </strong>
              </div>
              <div className="glass-card-inner p-2 col-span-2">
                <span className="text-zinc-500 block text-[10px] uppercase">Dimension &amp; Camera</span>
                <strong className="text-zinc-200">
                  {detailTpl.dimension || "2D Vector"} — {detailTpl.camera_angle || "Static Wide Stage"}
                </strong>
              </div>
              <div className="glass-card-inner p-2 col-span-2">
                <span className="text-zinc-500 block text-[10px] uppercase">Diagrams &amp; Visuals</span>
                <span className="text-zinc-300">{detailTpl.diagrams || "Structured flow diagrams"}</span>
              </div>
              <div className="glass-card-inner p-2 col-span-2">
                <span className="text-zinc-500 block text-[10px] uppercase">Background &amp; Audio Profile</span>
                <div className="text-zinc-300 truncate">{detailTpl.background}</div>
                <div className="text-[10px] text-emerald-300 mt-0.5">
                  {detailTpl.audio_profile || detailTpl.technical_attributes?.audio_profile} · BGM {detailTpl.technical_attributes?.bgm_db ?? -24}dB
                </div>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <button
                type="button"
                onClick={() => void applyTemplate(detailTpl.id, "studio")}
                className="flex-1 px-3 py-2 rounded-lg bg-teal-400 hover:bg-teal-300 text-zinc-950 font-extrabold text-xs"
              >
                Use in Studio Pro
              </button>
              <button
                type="button"
                onClick={() => void applyTemplate(detailTpl.id, "instant")}
                className="px-3 py-2 rounded-lg bg-sky-400 hover:bg-sky-300 text-zinc-950 font-bold text-xs"
              >
                Instant Video
              </button>
              <button
                type="button"
                onClick={() => convertTemplateRatio(detailTpl, "converter")}
                className="px-3 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs"
              >
                Convert → {detailTpl.aspect_ratio === "9:16" ? "16:9" : "9:16"}
              </button>
              <button
                type="button"
                onClick={() => void applyTemplate(detailTpl.id, "automate")}
                className="px-3 py-2 rounded-lg bg-amber-400 hover:bg-amber-300 text-zinc-950 font-bold text-xs"
              >
                Auto-Run
              </button>
              {!detailTpl.is_default && (
                <button
                  type="button"
                  onClick={() => void setDefaultTemplate(detailTpl.id)}
                  className="px-2.5 py-2 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-zinc-200 font-semibold text-[11px]"
                >
                  ★ Set Default
                </button>
              )}
              <button
                type="button"
                onClick={() => void discardTemplateItem(detailTpl)}
                className="px-2.5 py-2 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/35 text-rose-300 font-bold text-[11px]"
              >
                Discard
              </button>
            </div>
          </div>
        )}
        </>
        )}
      </div>
    </div>
  );
};
