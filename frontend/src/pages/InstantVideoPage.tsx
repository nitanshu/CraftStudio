import React, { useEffect, useRef, useState } from "react";
import { apiGet, apiPost, apiUpload } from "../api/client";
import { SmartAdvisorBox } from "../components/common/SmartAdvisorBox";
import { StylePickerModal } from "../components/common/StylePickerModal";
import { VideoReviewStrip } from "../components/common/VideoReviewStrip";
import { useStudio } from "../context/StudioContext";
import type { SimpleVideoResult, SimpleVideoRun } from "../types/studio";

const VOICES_BY_LANG: Record<string, Array<[string, string]>> = {
  en: [
    ["af_heart", "Heart (Warm Female)"],
    ["am_michael", "Michael (Clear Male)"],
    ["am_fenrir", "Fenrir (Deep Male)"],
    ["bf_emma", "Emma (British Female)"],
    ["bm_george", "George (British Male)"],
    ["af_bella", "Bella (Crisp Female)"],
    ["af_nova", "Nova (Energetic Female)"],
  ],
  hi: [
    ["hf_alpha", "Alpha (Hindi Female)"],
    ["hf_beta", "Beta (Hindi Female)"],
    ["hm_omega", "Omega (Hindi Male)"],
    ["hm_psi", "Psi (Hindi Male)"],
  ],
};

export const InstantVideoPage: React.FC = () => {
  const {
    simpleHandoff,
    setSimpleHandoff,
    showToast,
    log,
    moveRenderedVideoToCritic,
    discardVideoProject,
    refreshTick,
  } = useStudio();

  const [activeTab, setActiveTab] = useState<"create" | "source" | "tools" | "library">("create");
  const [topic, setTopic] = useState("");
  const [angle, setAngle] = useState("");
  const [content, setContent] = useState("");
  const [engine, setEngine] = useState("explainroo");
  const [styleId3d, setStyleId3d] = useState("system-arch-iso");
  const [styles3d, setStyles3d] = useState<any[]>([]);
  const [stations3d, setStations3d] = useState<any[]>([]);
  const [station3dFilter, setStation3dFilter] = useState("all");
  const [theme, setTheme] = useState("studio");
  const [aspectRatio, setAspectRatio] = useState("16:9");
  const [language, setLanguage] = useState("en");
  const [voice, setVoice] = useState("af_heart");
  const [targetSeconds, setTargetSeconds] = useState(60);
  const [fmt, setFmt] = useState("narrated-explainer");
  const [quality, setQuality] = useState("fast");
  const [pace, setPace] = useState("1.0");
  const [outFmt, setOutFmt] = useState("mp4");
  const [music, setMusic] = useState(true);
  const [captions, setCaptions] = useState(true);
  const [watermark, setWatermark] = useState(false);
  const [exportPlayer, setExportPlayer] = useState(false);

  const [scriptMd, setScriptMd] = useState("");
  const [scenesJs, setScenesJs] = useState("");
  const [useEdited, setUseEdited] = useState(false);
  const [metaPreview, setMetaPreview] = useState<{
    youtube_description?: string;
    scene_prompts?: Array<{ id: number | string; duration_sec?: number; prompt: string }>;
  } | null>(null);

  const [angleSuggestions, setAngleSuggestions] = useState<Array<{ angle: string; hook?: string }>>([]);
  const [suggestBusy, setSuggestBusy] = useState(false);
  const [draftBusy, setDraftBusy] = useState(false);
  const [stylePickerOpen, setStylePickerOpen] = useState(false);

  const [statusMsg, setStatusMsg] = useState("");
  const [liveRun, setLiveRun] = useState<SimpleVideoRun | null>(null);
  const [renderResult, setRenderResult] = useState<SimpleVideoResult | null>(null);
  const [activeRunId, setActiveRunId] = useState<string>(() => localStorage.getItem("craft_active_simple_run") || "");
  const [lastFailedRunId, setLastFailedRunId] = useState<string>(
    () => localStorage.getItem("craft_last_failed_simple_run") || ""
  );

  const [voicePreviewUrl, setVoicePreviewUrl] = useState("");
  const [historyItems, setHistoryItems] = useState<any[]>([]);
  const [sampleItems, setSampleItems] = useState<any[]>([]);

  // Pro Tools state
  const [iconQuery, setIconQuery] = useState("");
  const [icons, setIcons] = useState<string[]>([]);
  const [captureUrl, setCaptureUrl] = useState("");
  const [captureMobile, setCaptureMobile] = useState(false);
  const [captureOut, setCaptureOut] = useState("");
  const [cutMd, setCutMd] = useState("");
  const [cutVideoPath, setCutVideoPath] = useState("");
  const [cutOutUrl, setCutOutUrl] = useState("");
  const cutFileRef = useRef<HTMLInputElement>(null);

  const pollTimerRef = useRef<number | null>(null);

  const loadHistory = async () => {
    try {
      const data = await apiGet<{ items?: any[]; samples?: any[] }>("/api/simple-video/history");
      setHistoryItems((data.items || []).slice(0, 3));
      setSampleItems((data.samples || []).filter((s) => s.rendered && s.video_url).slice(0, 3));
    } catch {}
  };

  const stopPolling = () => {
    if (pollTimerRef.current) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  };

  const pollSimpleRun = (runId: string) => {
    stopPolling();
    setActiveRunId(runId);
    localStorage.setItem("craft_active_simple_run", runId);

    const tick = async () => {
      try {
        const run = await apiGet<SimpleVideoRun>(`/api/simple-video/run/${encodeURIComponent(runId)}`);
        setLiveRun(run);
        if (run.status === "running") {
          setStatusMsg(`⏳ ${run.stage || "Instant Video is running..."}`);
          return;
        }
        stopPolling();
        setActiveRunId("");
        localStorage.removeItem("craft_active_simple_run");

        if (run.status === "cancelled") {
          setLastFailedRunId(runId);
          localStorage.setItem("craft_last_failed_simple_run", runId);
          setStatusMsg(`⏹ Stopped at Step ${run.failed_step || 1}. Click Retry to continue from this step.`);
        } else if (run.status === "done" && run.result) {
          setLastFailedRunId("");
          localStorage.removeItem("craft_last_failed_simple_run");
          if (run.result.script_md) setScriptMd(run.result.script_md);
          if (run.result.scenes_js) setScenesJs(run.result.scenes_js);
          setRenderResult(run.result);
          setStatusMsg(
            `✅ Rendered ${run.result.aspectRatio || "16:9"} Instant Video (${run.result.duration || 0}s) saved to simple_videos/${run.result.slug}/.`
          );
          log(`Generated Instant Video for "${run.result.topic}"`);
          void loadHistory();
        } else {
          setLastFailedRunId(runId);
          localStorage.setItem("craft_last_failed_simple_run", runId);
          setStatusMsg(`⚠️ Generation failed: ${run.error || run.stage || "Unknown error"}`);
        }
      } catch {}
    };
    void tick();
    pollTimerRef.current = window.setInterval(() => void tick(), 900);
  };

  useEffect(() => {
    void loadHistory();
    const pending = localStorage.getItem("craft_active_simple_run");
    const failed = localStorage.getItem("craft_last_failed_simple_run");
    if (pending) {
      pollSimpleRun(pending);
    } else if (failed) {
      apiGet<SimpleVideoRun>(`/api/simple-video/run/${encodeURIComponent(failed)}`)
        .then((run) => {
          if (run && (run.status === "error" || run.status === "cancelled")) setLiveRun(run);
        })
        .catch(() => {});
    }
    return () => stopPolling();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshTick]);

  useEffect(() => {
    apiGet<{ styles?: any[]; stations?: any[] }>("/api/explainer3d/styles?limit=200")
      .then((res) => {
        setStyles3d(res.styles || []);
        setStations3d(res.stations || []);
      })
      .catch(() => {});
  }, []);

  // Receive handoffs from Dashboard / Templates / Video Analyzer
  useEffect(() => {
    if (!simpleHandoff) return;
    if (simpleHandoff.topic !== undefined) setTopic(simpleHandoff.topic);
    if (simpleHandoff.angle !== undefined) setAngle(simpleHandoff.angle);
    if (simpleHandoff.content !== undefined) setContent(simpleHandoff.content);
    if (simpleHandoff.engine) setEngine(simpleHandoff.engine);
    if (simpleHandoff.style_id) setStyleId3d(simpleHandoff.style_id);
    if (simpleHandoff.theme) setTheme(simpleHandoff.theme);
    if (simpleHandoff.aspectRatio) setAspectRatio(simpleHandoff.aspectRatio);
    if (simpleHandoff.voice) setVoice(simpleHandoff.voice);
    if (simpleHandoff.script_md) setScriptMd(simpleHandoff.script_md);
    if (simpleHandoff.scenes_js) setScenesJs(simpleHandoff.scenes_js);
    if (simpleHandoff.useEdited) {
      setUseEdited(true);
      setActiveTab("source");
    }
    if (simpleHandoff.runIdToPoll) {
      setActiveTab("create");
      pollSimpleRun(simpleHandoff.runIdToPoll);
    }
    setSimpleHandoff(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [simpleHandoff]);

  const voiceOptions = VOICES_BY_LANG[language] || VOICES_BY_LANG.en;

  const handleLanguageChange = (lang: string) => {
    setLanguage(lang);
    const list = VOICES_BY_LANG[lang] || VOICES_BY_LANG.en;
    if (!list.some(([id]) => id === voice)) setVoice(list[0][0]);
  };

  const suggestAngles = async () => {
    if (!topic.trim()) {
      showToast("Enter a Video Topic first.", "warning");
      return;
    }
    setSuggestBusy(true);
    try {
      const res = await apiPost<{ suggestions: Array<{ angle: string; hook?: string }> }>(
        "/api/simple-video/suggest-angle",
        { topic: topic.trim(), content }
      );
      setAngleSuggestions(res.suggestions || []);
    } catch (e: any) {
      showToast(e?.message || "Failed to suggest angles", "error");
    } finally {
      setSuggestBusy(false);
    }
  };

  const draftScriptFiles = async () => {
    if (!topic.trim()) {
      showToast("Enter a Video Topic / Title first.", "warning");
      return;
    }
    setDraftBusy(true);
    setStatusMsg(`⏳ Drafting script.md & scenes.js for "${topic.trim()}"...`);
    try {
      const data = await apiPost<any>("/api/simple-video/preview-script", {
        topic: topic.trim(),
        content,
        angle,
        language,
        target_seconds: targetSeconds,
      });
      setScriptMd(data.script_md || "");
      setScenesJs(data.scenes_js || "");
      setUseEdited(true);
      setMetaPreview({
        youtube_description: data.youtube_description,
        scene_prompts: data.scene_prompts || [],
      });
      setActiveTab("source");
      setStatusMsg(`✅ Drafted script.md & scenes.js for "${data.topic}" (${data.slug}).`);
    } catch (e: any) {
      setStatusMsg(`⚠️ Failed to draft files: ${e?.message || "Error"}`);
    } finally {
      setDraftBusy(false);
    }
  };

  const generateNow = async () => {
    if (!topic.trim()) {
      showToast("Enter a Video Topic / Title first.", "warning");
      return;
    }
    setLastFailedRunId("");
    localStorage.removeItem("craft_last_failed_simple_run");
    setRenderResult(null);
    setStatusMsg(`⏳ Launching local ${engine} pipeline for "${topic.trim()}"...`);
    try {
      const startRes = await apiPost<{ run_id: string }>("/api/simple-video/start", {
        topic: topic.trim(),
        content,
        angle,
        engine,
        style_id: engine === "explainer3d" ? styleId3d : "",
        fmt,
        theme,
        aspectRatio,
        language,
        pace: parseFloat(pace) || 1.0,
        voice,
        target_seconds: targetSeconds,
        quality,
        music,
        captions,
        output_format: outFmt.replace("_alpha", ""),
        transparent: outFmt.endsWith("_alpha"),
        export_player: exportPlayer,
        watermark,
        custom_script_md: useEdited ? scriptMd : "",
        custom_scenes_js: useEdited ? scenesJs : "",
      });
      pollSimpleRun(startRes.run_id);
    } catch (e: any) {
      setStatusMsg(`⚠️ Failed to start: ${e?.message || "Error"}`);
    }
  };

  const cancelRun = async () => {
    const rid = activeRunId;
    stopPolling();
    setActiveRunId("");
    localStorage.removeItem("craft_active_simple_run");
    if (rid) {
      setLastFailedRunId(rid);
      localStorage.setItem("craft_last_failed_simple_run", rid);
      try {
        await apiPost(`/api/simple-video/run/${encodeURIComponent(rid)}/cancel`, {});
        const r = await apiGet<SimpleVideoRun>(`/api/simple-video/run/${encodeURIComponent(rid)}`);
        setLiveRun(r);
      } catch {}
    }
    setStatusMsg("⏹ Simple Video generation cancelled by user.");
    showToast("Simple Video generation cancelled.", "info");
  };

  const retryRun = async () => {
    const rid = lastFailedRunId;
    if (!rid) {
      showToast("No failed or stopped run found to retry.", "warning");
      return;
    }
    try {
      const res = await apiPost<any>(`/api/simple-video/run/${encodeURIComponent(rid)}/retry`, {
        voice,
        language,
        quality,
        custom_script_md: useEdited ? scriptMd : undefined,
        custom_scenes_js: useEdited ? scenesJs : undefined,
      });
      setLastFailedRunId("");
      localStorage.removeItem("craft_last_failed_simple_run");
      log(`Retrying Simple Video run #${rid} from Step ${res.resume_step}`);
      pollSimpleRun(rid);
    } catch (e: any) {
      setStatusMsg(`⚠️ Retry failed: ${e?.message || "Error"}`);
    }
  };

  const previewVoice = async () => {
    const txt =
      language === "hi"
        ? topic.trim()
          ? `नमस्ते! आज हम ${topic.trim()} के बारे में समझेंगे।`
          : "नमस्ते! क्राफ्ट स्टूडियो में आपका स्वागत है।"
        : topic.trim()
        ? `Welcome! Today we are exploring ${topic.trim()}.`
        : "Hello! This is a voice preview in Instant Video.";
    try {
      const data = await apiPost<{ audio_url: string }>("/api/simple-video/say", {
        text: txt,
        voice,
        language,
        speed: parseFloat(pace) || 1.0,
      });
      if (data.audio_url) setVoicePreviewUrl(`${data.audio_url}?t=${Date.now()}`);
    } catch (e: any) {
      showToast(e?.message || "Preview failed", "error");
    }
  };

  const isRunning = Boolean(activeRunId) || liveRun?.status === "running";
  const canRetry = liveRun?.status === "error" || liveRun?.status === "cancelled";

  return (
    <div id="view-simple" className="view space-y-5 text-xs pb-8">
      <div className="glass-card p-5 space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-white/10 pb-3">
          <div>
            <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-teal-500/10 text-teal-300 border border-teal-500/25 text-[10px] font-bold uppercase tracking-wider mb-1">
              Instant Video • Kokoro 82M + Whisper + Rough.js + MathJax + 1,854 Icons
            </div>
            <h2 className="text-lg font-extrabold text-white">Instant Video</h2>
            <p className="text-[11px] text-zinc-400 mt-0.5">
              Fast self-contained 2D &amp; diagram video studio (<span className="mono text-zinc-300">simple_videos/</span>) — offline voices, Whisper timing, synth music ($0 API cost).
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5 bg-[#09090b] p-1 rounded-xl border border-white/10 shrink-0">
            {(
              [
                ["create", "Create Video"],
                ["source", "Script & Scenes"],
                ["tools", "Pro Tools"],
                ["library", "Samples & Videos"],
              ] as const
            ).map(([tId, label]) => (
              <button
                key={tId}
                id={`simpleTab-${tId}`}
                type="button"
                onClick={() => setActiveTab(tId)}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                  activeTab === tId ? "bg-teal-400 text-zinc-950" : "text-zinc-300 hover:text-white"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {activeTab === "create" && (
          <div id="simpleTabPanel-create" className="space-y-4">
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
              <div>
                <label className="block font-semibold text-zinc-300 mb-1">Video Topic / Title</label>
                <input
                  id="simpleTopicInput"
                  type="text"
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  placeholder="e.g. How Consistent Hashing Works"
                  className="w-full px-3 py-2.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100 focus:outline-none focus:border-teal-400"
                />
              </div>
              <div>
                <div className="flex items-center justify-between gap-2 mb-1">
                  <label className="block font-semibold text-zinc-300">Hook Angle / Focus (Optional)</label>
                  <button
                    id="btnSuggestSimpleAngles"
                    type="button"
                    disabled={suggestBusy}
                    onClick={() => void suggestAngles()}
                    className="px-2.5 py-0.5 rounded-md bg-teal-500/15 hover:bg-teal-500/25 border border-teal-400/35 text-teal-200 font-semibold text-[10.5px]"
                  >
                    {suggestBusy ? "Thinking..." : "Suggest Hook & Focus"}
                  </button>
                </div>
                <input
                  id="simpleAngleInput"
                  type="text"
                  value={angle}
                  onChange={(e) => setAngle(e.target.value)}
                  placeholder="e.g. Visual first-principles breakdown for engineers"
                  className="w-full px-3 py-2.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100 focus:outline-none focus:border-teal-400"
                />
              </div>
            </div>

            {angleSuggestions.length > 0 && (
              <div id="simpleAngleSuggestions" className="flex flex-wrap gap-2">
                {angleSuggestions.map((s, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => setAngle(s.angle || s.hook || "")}
                    className="px-2.5 py-1 rounded-lg bg-teal-500/10 hover:bg-teal-500/20 border border-teal-400/30 text-teal-200 text-[11px]"
                  >
                    {s.angle || s.hook}
                  </button>
                ))}
              </div>
            )}

            <div>
              <label className="block font-semibold text-zinc-300 mb-1">
                Raw Content, Facts &amp; Key Points (Optional)
              </label>
              <textarea
                id="simpleContentInput"
                rows={4}
                value={content}
                onChange={(e) => setContent(e.target.value)}
                placeholder="Paste rough notes, architecture facts, bullet points, or a full explanation..."
                className="w-full px-3 py-2.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100 focus:outline-none focus:border-teal-400"
              />
            </div>

            <SmartAdvisorBox
              prompt={topic}
              angle={angle}
              aspectRatio={aspectRatio}
              compact
              onSelectRecommendation={(rec) => {
                const eng =
                  rec.engine === "explainroo" || rec.engine === "explainer3d" || rec.engine === "hyperframes"
                    ? rec.engine
                    : "comfyui_wan22";
                setEngine(eng);
                if (rec.style_id) setStyleId3d(rec.style_id);
                if (rec.technical_attributes?.theme) setTheme(rec.technical_attributes.theme);
                if (rec.aspect_ratio) setAspectRatio(rec.aspect_ratio);
                if (!angle.trim() && rec.fit_summary) setAngle(rec.fit_summary);
              }}
            />

            {engine === "explainer3d" && (
              <div id="simpleStyle3dWrap" className="glass-card-inner p-3.5 space-y-2.5 border border-blue-500/30">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-xs font-bold text-teal-300">
                    Three.js 3D Channel Style ({styles3d.length || 133} Presets • Readcheck QA)
                  </div>
                  <div className="flex flex-wrap gap-1">
                    <button
                      type="button"
                      onClick={() => setStation3dFilter("all")}
                      className={`px-2 py-0.5 rounded text-[11px] font-semibold border ${
                        station3dFilter === "all"
                          ? "subtab-active"
                          : "bg-white/5 border-white/10 text-zinc-400"
                      }`}
                    >
                      All ({styles3d.length || 133})
                    </button>
                    {stations3d.map((st) => (
                      <button
                        key={st.id}
                        type="button"
                        onClick={() => setStation3dFilter(st.id)}
                        className={`px-2 py-0.5 rounded text-[11px] font-semibold border ${
                          station3dFilter === st.id
                            ? "subtab-active"
                            : "bg-white/5 border-white/10 text-zinc-400"
                        }`}
                      >
                        {st.title.split(" ")[0]} ({st.count})
                      </button>
                    ))}
                  </div>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-center">
                  <div className="md:col-span-7">
                    <select
                      id="simpleStyle3dSelect"
                      value={styleId3d}
                      onChange={(e) => setStyleId3d(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs text-zinc-100"
                    >
                      {(station3dFilter === "all"
                        ? styles3d
                        : styles3d.filter((s) => s.station === station3dFilter)
                      ).map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.title}
                          {s.benchmark_handle ? ` — ${s.benchmark_handle} (${s.benchmark_subs || ""})` : ""}
                        </option>
                      ))}
                    </select>
                  </div>
                  {(() => {
                    const cur = styles3d.find((s) => s.id === styleId3d) || styles3d[0];
                    if (!cur) return null;
                    return (
                      <div className="md:col-span-5 flex items-center gap-2.5 text-[11px]">
                        {cur.card_url && (
                          <img
                            src={cur.card_url}
                            alt={cur.title}
                            className="w-20 h-11 rounded object-cover border border-white/10 shrink-0"
                          />
                        )}
                        <div className="min-w-0">
                          <div className="font-semibold text-white truncate">{cur.title}</div>
                          <div className="text-zinc-400 truncate">{cur.tagline}</div>
                        </div>
                      </div>
                    );
                  })()}
                </div>
              </div>
            )}

            <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
              <div>
                <div className="flex items-center justify-between gap-1 mb-1">
                  <label className="block font-semibold text-zinc-300">Render Engine</label>
                  <button
                    type="button"
                    onClick={() => setStylePickerOpen(true)}
                    className="text-[10px] font-bold text-blue-500 hover:text-blue-400 underline"
                  >
                    Visual Gallery
                  </button>
                </div>
                <select
                  id="simpleEngineSelect"
                  value={engine}
                  onChange={(e) => setEngine(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-teal-200 font-semibold"
                >
                  <option value="explainroo">Instant Video 2D Sketch ($0)</option>
                  <option value="explainer3d">Three.js 3D Studio ($0 • 133 Styles)</option>
                  <option value="comfyui_wan22">Wan 2.2 AI Video (ComfyUI $0)</option>
                  <option value="hyperframes">HyperFrames 2D Vector ($0)</option>
                  <option value="revideo">Revideo Scene2D ($0)</option>
                  <option value="inhouse_animated">2.5D CPU Animator ($0)</option>
                </select>
              </div>
              <div>
                <label className="block font-semibold text-zinc-300 mb-1">Visual Look</label>
                <select
                  id="simpleThemeSelect"
                  value={theme}
                  onChange={(e) => setTheme(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100"
                >
                  <option value="studio">Studio (Dark Slate)</option>
                  <option value="paper">Paper (Warm Sketch)</option>
                  <option value="clean">Clean (Crisp White)</option>
                  <option value="chalk">Chalkboard</option>
                  <option value="blueprint">Blueprint</option>
                  <option value="midnight">Midnight</option>
                  <option value="editorial">Editorial</option>
                </select>
              </div>
              <div>
                <label className="block font-semibold text-zinc-300 mb-1">Aspect Ratio</label>
                <select
                  id="simpleAspectSelect"
                  value={aspectRatio}
                  onChange={(e) => setAspectRatio(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100"
                >
                  <option value="16:9">YouTube 16:9 (1080p)</option>
                  <option value="9:16">Shorts / Reel 9:16</option>
                </select>
              </div>
              <div>
                <label className="block font-semibold text-amber-200 mb-1">Script Language</label>
                <select
                  id="simpleLangSelect"
                  value={language}
                  onChange={(e) => handleLanguageChange(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-amber-200 font-semibold"
                >
                  <option value="en">English</option>
                  <option value="hi">Hindi (हिंदी)</option>
                </select>
              </div>
              <div>
                <label className="block font-semibold text-zinc-300 mb-1">Voice</label>
                <div className="flex items-center gap-1">
                  <select
                    id="simpleVoiceSelect"
                    value={voice}
                    onChange={(e) => setVoice(e.target.value)}
                    className="w-full px-2.5 py-2 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100"
                  >
                    {voiceOptions.map(([id, label]) => (
                      <option key={id} value={id}>
                        {label}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={() => void previewVoice()}
                    title="Test Voice"
                    className="px-2 py-2 rounded-lg bg-white/10 hover:bg-teal-500/25 border border-white/10 text-teal-300 shrink-0"
                  >
                    🔊
                  </button>
                </div>
              </div>
              <div>
                <label className="block font-semibold text-zinc-300 mb-1">Target Length</label>
                <select
                  id="simpleDurationSelect"
                  value={targetSeconds}
                  onChange={(e) => setTargetSeconds(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100"
                >
                  <option value={45}>~45 sec (Crisp)</option>
                  <option value={60}>~60 sec (Standard)</option>
                  <option value={90}>~90 sec (Detailed)</option>
                  <option value={120}>~120 sec (Deep Dive)</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 md:grid-cols-5 gap-3 pt-1">
              <div>
                <label className="block text-[11px] font-semibold text-zinc-400 mb-1">Video Format</label>
                <select
                  value={fmt}
                  onChange={(e) => setFmt(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-200"
                >
                  <option value="narrated-explainer">Narrated Explainer</option>
                  <option value="product-launch">Product Launch</option>
                  <option value="product-ad">Product Ad</option>
                  <option value="vertical-short">Vertical Short</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-zinc-400 mb-1">Render Quality</label>
                <select
                  value={quality}
                  onChange={(e) => setQuality(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-200"
                >
                  <option value="fast">Fast (1-Sample Crisp)</option>
                  <option value="final">Final (6× Motion Blur)</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-zinc-400 mb-1">Narration Pace</label>
                <select
                  value={pace}
                  onChange={(e) => setPace(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-200"
                >
                  <option value="0.9">0.90× (Clear / Study)</option>
                  <option value="1.0">1.00× (Normal)</option>
                  <option value="1.15">1.15× (Energetic)</option>
                  <option value="1.25">1.25× (Fast Hook)</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-zinc-400 mb-1">Export File Format</label>
                <select
                  value={outFmt}
                  onChange={(e) => setOutFmt(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-200"
                >
                  <option value="mp4">MP4 (Standard)</option>
                  <option value="mov_alpha">MOV (Transparent Alpha)</option>
                  <option value="webm_alpha">WebM (Transparent Alpha)</option>
                  <option value="gif">GIF (15fps Preview)</option>
                </select>
              </div>
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 pt-4 text-[11px] text-zinc-300">
                <label className="inline-flex items-center gap-1 cursor-pointer">
                  <input type="checkbox" checked={music} onChange={(e) => setMusic(e.target.checked)} className="accent-teal-400" />
                  <span>Music</span>
                </label>
                <label className="inline-flex items-center gap-1 cursor-pointer">
                  <input type="checkbox" checked={captions} onChange={(e) => setCaptions(e.target.checked)} className="accent-teal-400" />
                  <span>Captions</span>
                </label>
                <label className="inline-flex items-center gap-1 cursor-pointer">
                  <input type="checkbox" checked={watermark} onChange={(e) => setWatermark(e.target.checked)} className="accent-teal-400" />
                  <span>Brand</span>
                </label>
                <label className="inline-flex items-center gap-1 cursor-pointer">
                  <input type="checkbox" checked={exportPlayer} onChange={(e) => setExportPlayer(e.target.checked)} className="accent-teal-400" />
                  <span>Web Player</span>
                </label>
              </div>
            </div>

            {voicePreviewUrl && <audio controls autoPlay src={voicePreviewUrl} className="w-full h-9 mt-1" />}

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  id="simpleRenderBtn"
                  type="button"
                  disabled={isRunning}
                  onClick={() => void generateNow()}
                  className="px-5 py-2.5 rounded-lg bg-teal-400 hover:bg-teal-300 text-zinc-950 font-extrabold text-xs shadow-lg shadow-teal-500/20"
                >
                  {isRunning ? `Rendering ${liveRun?.progress_pct || 0}%...` : "⚡ Generate Instant Video Now"}
                </button>
                {canRetry && (
                  <button
                    id="simpleRetryBtn"
                    type="button"
                    onClick={() => void retryRun()}
                    className="px-4 py-2.5 rounded-lg bg-amber-400 hover:bg-amber-300 text-zinc-950 font-extrabold text-xs"
                  >
                    ↻ Retry From Failed Step
                  </button>
                )}
                {isRunning && (
                  <button
                    id="simpleCancelBtn"
                    type="button"
                    onClick={() => void cancelRun()}
                    className="px-4 py-2.5 rounded-lg bg-rose-500/20 hover:bg-rose-500/35 border border-rose-400/50 text-rose-200 font-extrabold text-xs"
                  >
                    ⏹ Cancel
                  </button>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-3 text-[11px]">
                <button type="button" onClick={() => setActiveTab("source")} className="text-teal-300 hover:underline font-medium">
                  Inspect / Edit Source Files →
                </button>
                <button type="button" onClick={() => setActiveTab("tools")} className="text-sky-300 hover:underline font-medium">
                  Pro Tools →
                </button>
                <button type="button" onClick={() => setActiveTab("library")} className="text-amber-300 hover:underline font-medium">
                  Samples &amp; Recent Videos →
                </button>
              </div>
            </div>

            {statusMsg && (
              <div
                id="simpleStatusBox"
                className="p-3 rounded-lg bg-[#09090b] border border-teal-500/30 text-teal-200 mono text-[11px]"
              >
                {statusMsg}
              </div>
            )}

            {liveRun && (
              <div id="simpleLivePanel" className="glass-card-inner p-3.5 space-y-2.5 border">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-teal-300 text-xs">{liveRun.stage || "Running..."}</span>
                  <div className="flex items-center gap-2">
                    <span className="mono text-[11px] text-zinc-300 font-bold">{liveRun.progress_pct || 0}%</span>
                    {canRetry && (
                      <button
                        id="simpleLiveRetryBtn"
                        type="button"
                        onClick={() => void retryRun()}
                        className="px-3 py-1 rounded-md bg-amber-400 hover:bg-amber-300 text-zinc-950 font-extrabold text-[11px]"
                      >
                        ↻ Retry Failed Step
                      </button>
                    )}
                    {isRunning && (
                      <button
                        id="simpleLiveCancelBtn"
                        type="button"
                        onClick={() => void cancelRun()}
                        className="px-2.5 py-1 rounded-md bg-rose-500/20 hover:bg-rose-500/35 border border-rose-400/50 text-rose-200 font-bold text-[11px]"
                      >
                        ⏹ Cancel Generation
                      </button>
                    )}
                  </div>
                </div>
                {!!liveRun.steps?.length && (
                  <div id="simpleLiveSteps" className="flex flex-wrap items-center gap-1.5">
                    {liveRun.steps.map((st, idx) => (
                      <span
                        key={idx}
                        className={`px-2 py-0.5 rounded-md border text-[10px] ${
                          st.status === "done"
                            ? "bg-emerald-500/15 border-emerald-400/35 text-emerald-300"
                            : st.status === "running"
                            ? "bg-teal-500/20 border-teal-400/50 text-teal-200 font-bold"
                            : st.status === "failed"
                            ? "bg-rose-500/20 border-rose-400/50 text-rose-200 font-bold"
                            : "bg-white/[0.03] border-white/10 text-zinc-500"
                        }`}
                      >
                        {st.label}
                      </span>
                    ))}
                  </div>
                )}
                <div className="w-full h-1.5 rounded-full bg-white/10 overflow-hidden">
                  <div
                    className={`h-full transition-all duration-300 ${
                      liveRun.status === "error" ? "bg-rose-500" : liveRun.status === "cancelled" ? "bg-amber-400" : "bg-teal-400"
                    }`}
                    style={{ width: `${liveRun.progress_pct || 0}%` }}
                  />
                </div>
                <pre className="mono text-[11px] text-zinc-300 bg-[#09090b] border border-white/10 rounded-lg p-2.5 max-h-44 overflow-y-auto whitespace-pre-wrap">
                  {(liveRun.logs || []).map((l) => `[${l.ts}] ${l.msg}`).join("\n")}
                </pre>
              </div>
            )}

            {renderResult && (
              <div id="simpleResultBox" className="glass-card-inner p-4 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
                  <div>
                    <div className="text-sm font-extrabold text-emerald-300">
                      ✅ Instant Video Ready — {renderResult.topic || renderResult.slug}
                    </div>
                    <div className="text-[11px] text-zinc-400 mt-0.5">
                      Engine: {renderResult.engine || "explainroo"} · Aspect: {renderResult.aspectRatio || "16:9"} · Voice:{" "}
                      {renderResult.voice || "af_heart"} · Duration: {renderResult.duration || 0}s
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => moveRenderedVideoToCritic(renderResult.video_url, renderResult.slug, "create")}
                      className="px-3 py-1.5 rounded-lg bg-amber-400 hover:bg-amber-300 text-zinc-950 font-extrabold text-[11px]"
                    >
                      Critic Audit &amp; Fix →
                    </button>
                    <a
                      href={renderResult.video_url}
                      download
                      className="px-3.5 py-1.5 rounded-lg bg-teal-400 text-zinc-950 font-extrabold text-[11px] hover:bg-teal-300"
                    >
                      ⬇ Download MP4
                    </a>
                    <button
                      type="button"
                      onClick={() =>
                        void discardVideoProject(renderResult.slug, renderResult.video_url, renderResult.topic || renderResult.slug)
                      }
                      className="px-3 py-1.5 rounded-lg bg-rose-500/15 hover:bg-rose-500/30 border border-rose-500/35 text-rose-300 font-bold text-[11px]"
                    >
                      Discard
                    </button>
                  </div>
                </div>
                <video
                  src={renderResult.video_url}
                  controls
                  className="w-full max-h-[460px] rounded-xl bg-black border border-white/10"
                />
                <VideoReviewStrip review={renderResult.video_review} />
              </div>
            )}
          </div>
        )}

        {activeTab === "source" && (
          <div id="simpleTabPanel-source" className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="text-sm font-bold text-white">Inspect &amp; Edit Source Files (script.md &amp; scenes.js)</div>
                <p className="text-[11px] text-zinc-400">
                  Draft or fine-tune narration cues and Rough.js / Lucide canvas scenes directly.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  id="simpleDraftBtn"
                  type="button"
                  disabled={draftBusy}
                  onClick={() => void draftScriptFiles()}
                  className="px-3.5 py-2 rounded-lg bg-white/10 hover:bg-white/15 border border-white/15 text-white font-bold text-xs"
                >
                  {draftBusy ? "Drafting..." : "Draft script.md & scenes.js"}
                </button>
                <label className="inline-flex items-center gap-2 text-[11px] text-zinc-300 cursor-pointer">
                  <input
                    id="simpleUseEditedFiles"
                    type="checkbox"
                    checked={useEdited}
                    onChange={(e) => setUseEdited(e.target.checked)}
                    className="rounded bg-[#09090b] border-white/20 text-teal-400"
                  />
                  <span>Use edited files when rendering</span>
                </label>
                <button
                  type="button"
                  onClick={() => {
                    setActiveTab("create");
                    void generateNow();
                  }}
                  className="px-3.5 py-2 rounded-lg bg-teal-400 hover:bg-teal-300 text-zinc-950 font-extrabold text-xs"
                >
                  ⚡ Generate Instant Video Now
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
              <div>
                <div className="text-[10px] font-bold uppercase tracking-wider text-zinc-400 mb-1">
                  script.md (Voiceover + [#cue] markers)
                </div>
                <textarea
                  id="simpleScriptMd"
                  rows={16}
                  value={scriptMd}
                  onChange={(e) => setScriptMd(e.target.value)}
                  className="w-full p-2.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-200 mono text-[11px] focus:outline-none focus:border-teal-400"
                />
              </div>
              <div>
                <div className="text-[10px] font-bold uppercase tracking-wider text-zinc-400 mb-1">
                  scenes.js (Canvas Cue Handlers)
                </div>
                <textarea
                  id="simpleScenesJs"
                  rows={16}
                  value={scenesJs}
                  onChange={(e) => setScenesJs(e.target.value)}
                  className="w-full p-2.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-200 mono text-[11px] focus:outline-none focus:border-teal-400"
                />
              </div>
            </div>

            {metaPreview && (
              <div id="simpleMetaPreviewBox" className="glass-card-inner p-3 space-y-2 border border-teal-500/25">
                <div className="text-[10px] font-bold uppercase tracking-wider text-teal-300">
                  Description &amp; Scene Prompts (Topic • Hook/Focus • Length)
                </div>
                <pre className="whitespace-pre-wrap text-[11px] text-zinc-300 bg-[#09090b] p-2 rounded border border-white/10">
                  {metaPreview.youtube_description || ""}
                </pre>
              </div>
            )}
          </div>
        )}

        {activeTab === "tools" && (
          <div id="simpleTabPanel-tools" className="grid grid-cols-1 lg:grid-cols-3 gap-3">
            <div className="p-3 rounded-lg bg-[#09090b] border border-white/10 space-y-2">
              <div className="text-[11px] font-bold text-white">Lucide Icon Library (1,854 Icons)</div>
              <div className="flex gap-1.5">
                <input
                  type="text"
                  value={iconQuery}
                  onChange={(e) => setIconQuery(e.target.value)}
                  placeholder="e.g. rocket, database, server..."
                  className="flex-1 px-2.5 py-1.5 rounded bg-black/50 border border-white/10 text-zinc-100 text-[11px]"
                />
                <button
                  type="button"
                  onClick={async () => {
                    const data = await apiGet<{ icons?: string[] }>(
                      `/api/simple-video/icons?q=${encodeURIComponent(iconQuery)}&limit=48`
                    );
                    setIcons(data.icons || []);
                  }}
                  className="px-2.5 py-1.5 rounded bg-teal-500/20 border border-teal-400/35 text-teal-200 font-bold text-[11px]"
                >
                  Search
                </button>
              </div>
              <div className="flex flex-wrap gap-1.5 max-h-48 overflow-y-auto text-[10px]">
                {icons.map((ic) => (
                  <button
                    key={ic}
                    type="button"
                    onClick={() => {
                      navigator.clipboard?.writeText(ic);
                      showToast(`Copied icon: ${ic}`, "success");
                    }}
                    className="px-2 py-1 rounded bg-white/5 hover:bg-teal-500/20 border border-white/10 text-zinc-200 mono"
                  >
                    {ic}
                  </button>
                ))}
              </div>
            </div>

            <div className="p-3 rounded-lg bg-[#09090b] border border-white/10 space-y-2">
              <div className="text-[11px] font-bold text-white">Site Capture</div>
              <input
                type="url"
                value={captureUrl}
                onChange={(e) => setCaptureUrl(e.target.value)}
                placeholder="https://example.com"
                className="w-full px-2.5 py-1.5 rounded bg-black/50 border border-white/10 text-zinc-100 text-[11px]"
              />
              <div className="flex items-center justify-between gap-2">
                <label className="inline-flex items-center gap-1 text-[10px] text-zinc-300">
                  <input
                    type="checkbox"
                    checked={captureMobile}
                    onChange={(e) => setCaptureMobile(e.target.checked)}
                    className="accent-teal-400"
                  />
                  <span>Mobile viewport</span>
                </label>
                <button
                  type="button"
                  onClick={async () => {
                    const data = await apiPost("/api/simple-video/capture", {
                      url: captureUrl,
                      slug: topic || "site_capture",
                      mobile: captureMobile,
                    });
                    setCaptureOut(JSON.stringify(data.capture || data, null, 2).slice(0, 1200));
                    showToast("Captured website screenshots & palette!", "success");
                  }}
                  className="px-3 py-1.5 rounded bg-violet-500/25 border border-violet-400/40 text-violet-200 font-bold text-[11px]"
                >
                  Capture Site
                </button>
              </div>
              {captureOut && <pre className="mono text-[10px] text-zinc-400 max-h-36 overflow-y-auto">{captureOut}</pre>}
            </div>

            <div className="p-3 rounded-lg bg-[#09090b] border border-white/10 space-y-2">
              <div className="text-[11px] font-bold text-white">Jump-Cut Trimmer</div>
              <input ref={cutFileRef} type="file" accept="video/mp4,video/quicktime,video/webm" className="w-full text-[10px]" />
              <div className="flex gap-1.5">
                <button
                  type="button"
                  onClick={async () => {
                    const f = cutFileRef.current?.files?.[0];
                    if (!f) return showToast("Select an MP4 first", "warning");
                    const fd = new FormData();
                    fd.append("file", f);
                    fd.append("language", language);
                    const data = await apiUpload<any>("/api/simple-video/cut/prepare", fd);
                    setCutVideoPath(data.video_path || "");
                    setCutMd(data.cut_md || "");
                  }}
                  className="flex-1 px-2.5 py-1.5 rounded bg-white/10 hover:bg-white/15 text-zinc-100 font-bold text-[11px]"
                >
                  1. Extract Words
                </button>
                <button
                  type="button"
                  onClick={async () => {
                    if (!cutVideoPath) return showToast("Extract Words first", "warning");
                    const data = await apiPost<any>("/api/simple-video/cut/apply", {
                      video_path: cutVideoPath,
                      cut_md_text: cutMd,
                      slug: "cut_video",
                    });
                    setCutOutUrl(data.video_url || "");
                  }}
                  className="flex-1 px-2.5 py-1.5 rounded bg-emerald-500/25 border border-emerald-400/40 text-emerald-200 font-bold text-[11px]"
                >
                  2. Apply Jump-Cut
                </button>
              </div>
              {cutMd && (
                <textarea
                  rows={5}
                  value={cutMd}
                  onChange={(e) => setCutMd(e.target.value)}
                  className="w-full p-2 rounded bg-black/50 border border-white/10 text-zinc-200 mono text-[10px]"
                />
              )}
              {cutOutUrl && (
                <a href={cutOutUrl} target="_blank" rel="noreferrer" className="text-emerald-300 underline text-[11px] block">
                  Open / Download Trimmed MP4 ↗
                </a>
              )}
            </div>
          </div>
        )}

        {activeTab === "library" && (
          <div id="simpleTabPanel-library" className="space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-white">Recent Instant Videos (Last 3)</h3>
              <button
                type="button"
                onClick={() => void loadHistory()}
                className="px-2.5 py-1 rounded bg-white/5 hover:bg-white/10 text-[11px] text-zinc-300"
              >
                ↻ Refresh
              </button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {historyItems.length ? (
                historyItems.map((it) => (
                  <div key={it.slug} className="glass-card-inner p-3 space-y-2 border border-white/10">
                    <div className="font-bold text-zinc-100 truncate">{it.topic || it.slug}</div>
                    {it.cover_url ? (
                      <img src={it.cover_url} alt="Cover" className="w-full h-28 object-cover rounded-lg bg-black" />
                    ) : (
                      <video src={it.video_url} preload="metadata" className="w-full h-28 object-cover rounded-lg bg-black" />
                    )}
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => {
                          setTopic(it.topic || "");
                          setAngle(it.angle || "");
                          setContent(it.content || "");
                          setAspectRatio(it.aspectRatio || "16:9");
                          setVoice(it.voice || "af_heart");
                          setActiveTab("create");
                        }}
                        className="px-2.5 py-1 rounded bg-teal-400 text-zinc-950 font-bold text-[10px]"
                      >
                        Use →
                      </button>
                      <a href={it.video_url} download className="px-2 py-1 rounded bg-white/10 text-zinc-200 text-[10px]">
                        ⬇ MP4
                      </a>
                      <button
                        type="button"
                        onClick={() => void discardVideoProject(it.slug, it.video_url, it.topic || it.slug)}
                        className="px-2 py-1 rounded bg-rose-500/15 text-rose-300 text-[10px] ml-auto"
                      >
                        Discard
                      </button>
                    </div>
                  </div>
                ))
              ) : (
                <div className="col-span-full text-zinc-400">No rendered Instant Videos yet.</div>
              )}
            </div>

            {sampleItems.length > 0 && (
              <div className="pt-3 border-t border-white/10 space-y-2">
                <div className="text-[10px] font-bold uppercase tracking-wider text-teal-300">
                  Instant Video Samples (Load &amp; Render in 1 Click)
                </div>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  {sampleItems.map((sp) => (
                    <div key={sp.id} className="glass-card-inner p-3 space-y-2 border border-white/10">
                      <div className="font-bold text-zinc-100 truncate">{sp.topic || sp.id}</div>
                      <video src={sp.video_url} controls preload="metadata" className="w-full h-24 object-cover rounded-lg bg-black" />
                      <button
                        type="button"
                        onClick={() => {
                          setTopic(sp.topic || "");
                          setContent(sp.content || "");
                          setTheme(sp.theme || "paper");
                          setActiveTab("create");
                        }}
                        className="px-2.5 py-1 rounded bg-teal-400 text-zinc-950 font-bold text-[10px]"
                      >
                        Use Sample →
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        <StylePickerModal
          open={stylePickerOpen}
          onClose={() => setStylePickerOpen(false)}
          onPickTemplate={(tpl) => {
            const detEng = tpl.detected_engine || tpl.engine || "hyperframes";
            setEngine(detEng);
            if (tpl.theme || tpl.technical_attributes?.theme) setTheme(tpl.theme || tpl.technical_attributes?.theme || "studio");
            if (tpl.aspect_ratio) setAspectRatio(tpl.aspect_ratio);
            if (tpl.technical_attributes?.style_id) setStyleId3d(tpl.technical_attributes.style_id);
            if (!topic.trim() && (tpl.default_topic || tpl.name)) setTopic(tpl.default_topic || tpl.name);
          }}
          onPickExplainer3d={(sid) => {
            setEngine("explainer3d");
            setStyleId3d(sid);
          }}
        />
      </div>
    </div>
  );
};
