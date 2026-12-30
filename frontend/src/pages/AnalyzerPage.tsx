import React, { useEffect, useRef, useState } from "react";
import { apiGet, apiPost, apiUpload, getToken, isCancelError } from "../api/client";
import { useStudio } from "../context/StudioContext";

export const AnalyzerPage: React.FC = () => {
  const {
    analysisData,
    setAnalysisData,
    analyzerHandoff,
    setAnalyzerHandoff,
    applyProjectSnapshot,
    setSelectedJobId,
    loadJobs,
    loadTemplates,
    setSimpleHandoff,
    showView,
    showToast,
    log,
  } = useStudio();

  const [urlInput, setUrlInput] = useState("");
  const [focusInput, setFocusInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [history, setHistory] = useState<any[]>([]);

  // Recreate blueprint editable states
  const [recEngine, setRecEngine] = useState("hyperframes");
  const [recAspect, setRecAspect] = useState("16:9");
  const [recTranscriptMode, setRecTranscriptMode] = useState("same_transcript");
  const [recAudioMode, setRecAudioMode] = useState("clone_tts");
  const [recTopic, setRecTopic] = useState("");
  const [recAngle, setRecAngle] = useState("");
  const [recScript, setRecScript] = useState("");
  const [initBusy, setInitBusy] = useState(false);

  const fileRef = useRef<HTMLInputElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const taskIdRef = useRef<string>("");

  const selectAnalysis = (item: any) => {
    setAnalysisData(item);
    if (item?.slug) {
      try {
        localStorage.setItem(`craft_last_analyzer_${getToken()}`, item.slug);
      } catch {}
    }
  };

  const loadHistory = async (autoRestore = false) => {
    try {
      const data = await apiGet<{ items?: any[] }>("/api/analyzer/history");
      const list = (data.items || []).slice(0, 3);
      setHistory(list);
      if (autoRestore && !analysisData && list.length > 0) {
        const lastSlug = localStorage.getItem(`craft_last_analyzer_${getToken()}`);
        const picked = (lastSlug && list.find((it) => it.slug === lastSlug)) || list[0];
        if (picked) setAnalysisData(picked);
      }
    } catch {}
  };

  useEffect(() => {
    void loadHistory(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!analyzerHandoff) return;
    const { url, file, autoStart } = analyzerHandoff;
    setAnalyzerHandoff(null);
    if (url) {
      setUrlInput(url);
      if (autoStart) void analyzeUrl(url);
    } else if (file && autoStart) {
      void uploadMp4(file);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [analyzerHandoff]);

  useEffect(() => {
    if (!analysisData) return;
    const rec = analysisData.analysis?.recreate_in_craftstudio || {};
    const tel = analysisData.telemetry || {};
    setRecEngine(rec.recommended_engine || "hyperframes");
    setRecAspect(rec.recommended_aspect_ratio || tel.aspect_ratio || "16:9");
    setRecAudioMode(rec.recommended_audio_mode === "music_only" ? "music_only" : "clone_tts");
    setRecTopic(rec.suggested_topic || analysisData.meta?.title || "Recreated Video");
    setRecAngle([rec.suggested_angle, rec.recreation_prompt].filter(Boolean).join(" — "));
    setRecScript(rec.full_transcript_script || analysisData.transcript || "");
    setRecTranscriptMode("same_transcript");
  }, [analysisData]);

  const cancelAnalyze = async () => {
    abortRef.current?.abort();
    if (taskIdRef.current) {
      try {
        await apiPost("/api/tasks/cancel", { task_id: taskIdRef.current }, { taskId: taskIdRef.current });
      } catch {}
    }
    setBusy(false);
    setStatusMsg("⏹ Video analysis stopped by user.");
  };

  const analyzeUrl = async (overrideUrl?: string) => {
    const targetUrl = (overrideUrl ?? urlInput).trim();
    if (!targetUrl) return showToast("Paste a YouTube or Instagram video link first.", "warning");
    const ctrl = new AbortController();
    const tid = `analyzer_${Date.now()}`;
    abortRef.current = ctrl;
    taskIdRef.current = tid;
    setBusy(true);
    setStatusMsg("Downloading reference clip, extracting keyframes, transcribing audio & analyzing visual stack...");
    try {
      const data = await apiPost<any>(
        "/api/analyzer/url",
        { url: targetUrl, focus_question: focusInput.trim() },
        { signal: ctrl.signal, taskId: tid }
      );
      selectAnalysis(data);
      setStatusMsg("");
      void loadHistory(false);
      log(`Video Analyzer completed: ${data.meta?.title || data.slug}`);
    } catch (e: any) {
      if (!isCancelError(e)) setStatusMsg(`⚠️ ${e?.message || "Error"}`);
    } finally {
      abortRef.current = null;
      taskIdRef.current = "";
      setBusy(false);
    }
  };

  const uploadMp4 = async (file?: File | null) => {
    if (!file) return;
    const ctrl = new AbortController();
    const tid = `analyzer_${Date.now()}`;
    abortRef.current = ctrl;
    taskIdRef.current = tid;
    setBusy(true);
    setStatusMsg(`Uploading ${file.name} and inspecting frames, pacing & 3D animation cues...`);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("focus_question", focusInput.trim());
      const data = await apiUpload<any>("/api/analyzer/upload", fd, { signal: ctrl.signal, taskId: tid });
      selectAnalysis(data);
      setStatusMsg("");
      void loadHistory(false);
    } catch (e: any) {
      if (!isCancelError(e)) setStatusMsg(`⚠️ ${e?.message || "Error"}`);
    } finally {
      abortRef.current = null;
      taskIdRef.current = "";
      setBusy(false);
    }
  };

  const initiateSimilar = async (action: "start_automation" | "load_studio") => {
    if (!analysisData) return;
    const rec = analysisData.analysis?.recreate_in_craftstudio || {};
    const voice =
      recEngine === "explainroo"
        ? "af_heart"
        : rec.recommended_voice?.startsWith("en-")
        ? rec.recommended_voice
        : "en-US-AndrewNeural";
    setInitBusy(true);
    try {
      const presetScenes = recTranscriptMode === "adapted_script" ? rec.adapted_scenes || [] : rec.scenes || [];
      const res = await apiPost<any>("/api/analyzer/initiate", {
        analysis_slug: analysisData.slug || "",
        topic: recTopic.trim() || "Similar Video",
        angle: recAngle.trim(),
        engine: recEngine,
        aspect_ratio: recAspect,
        voice,
        audio_mode: recAudioMode,
        transcript_mode: recTranscriptMode,
        story_mode: rec.story_mode || null,
        character_bible: rec.character_art_bible || null,
        script_text: recScript,
        scenes: presetScenes,
        action,
      });

      if (res.mode === "explainroo" && res.run_id) {
        setSimpleHandoff({
          topic: recTopic,
          angle: recAngle,
          content: recScript,
          aspectRatio: recAspect,
          voice,
          runIdToPoll: res.run_id,
        });
        showView("simple");
        return;
      }
      if (res.mode === "explainroo_load") {
        setSimpleHandoff({
          topic: res.topic || recTopic,
          angle: res.angle || recAngle,
          content: res.content || recScript,
          aspectRatio: res.aspect_ratio || recAspect,
          voice: res.voice || "af_heart",
          script_md: res.script_md || "",
          scenes_js: res.scenes_js || "",
          useEdited: true,
        });
        showView("simple");
        return;
      }
      if (res.mode === "studio_snapshot" && res.snapshot) {
        applyProjectSnapshot(res.snapshot, "6");
        return;
      }
      if (res.mode === "automation_job" && res.job) {
        setSelectedJobId(res.job.id);
        await loadJobs();
        showView("jobs");
      }
    } catch (e: any) {
      showToast(e?.message || "Failed to initiate", "error");
    } finally {
      setInitBusy(false);
    }
  };

  const saveStyleAsTemplate = async () => {
    if (!analysisData) return;
    const meta = analysisData.meta || {};
    const tel = analysisData.telemetry || {};
    const an = analysisData.analysis || {};
    const vs = an.videography_style || {};
    const rec = an.recreate_in_craftstudio || {};
    const res = await apiPost<any>("/api/templates/save", {
      name: `Analyzer: ${(rec.suggested_topic || meta.title || analysisData.slug).slice(0, 44)}`,
      slug: analysisData.slug || "",
      engine: recEngine,
      voice: rec.recommended_voice || "en-US-AndrewNeural",
      aspect_ratio: recAspect || tel.aspect_ratio || "16:9",
      dimension: an.tech_stack_estimate?.uses_threejs_or_3d ? "3D Motion Graphics" : "2D Flat Vector",
      camera_angle: vs.camera_motion || "Cut-to-Beat Explainer",
      background: vs.lighting_and_palette || "Reference Palette",
      visual_prompt_style: rec.recreation_prompt || vs.lighting_and_palette || "",
      youtube_url: meta.url?.startsWith("http") ? meta.url : "",
    });
    showToast(`Saved Analyzer template "${res.template.name}"!`, "success");
    await loadTemplates();
  };

  const rec = analysisData?.analysis?.recreate_in_craftstudio || {};
  const tel = analysisData?.telemetry || {};
  const an = analysisData?.analysis || {};

  return (
    <div id="view-analyzer" className="view space-y-5 text-xs pb-8">
      <div className="glass-card p-5 space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div>
            <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-teal-500/10 text-teal-300 border border-teal-500/25 text-[10px] font-bold uppercase tracking-wider mb-1.5">
              Reference Reverse-Engineering
            </div>
            <h3 className="text-xl font-extrabold text-white tracking-tight">
              Video Analyzer (YouTube, Instagram Reels &amp; MP4)
            </h3>
            <p className="text-zinc-400 mt-0.5">
              Extract keyframes, speech transcript, pacing/cuts, visual components, and inferred animation stack.
            </p>
          </div>
          <div className="shrink-0">
            <input
              ref={fileRef}
              type="file"
              accept="video/mp4,video/quicktime,video/webm,video/*"
              className="hidden"
              onChange={(e) => void uploadMp4(e.target.files?.[0])}
            />
            <button
              type="button"
              disabled={busy}
              onClick={() => fileRef.current?.click()}
              className="px-4 py-2.5 rounded-lg bg-white/10 hover:bg-white/15 border border-white/15 text-zinc-100 font-bold text-xs"
            >
              ⬆ Upload MP4 Directly
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 items-end">
          <div className="lg:col-span-6">
            <label className="block text-[11px] font-semibold text-zinc-300 mb-1">YouTube or Instagram Reel URL</label>
            <input
              id="analyzerUrlInput"
              type="url"
              value={urlInput}
              onChange={(e) => setUrlInput(e.target.value)}
              placeholder="https://www.youtube.com/watch?v=... or https://www.instagram.com/reel/..."
              className="w-full px-3 py-2.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100 focus:outline-none focus:border-teal-400"
            />
          </div>
          <div className="lg:col-span-4">
            <label className="block text-[11px] font-semibold text-zinc-300 mb-1">Optional Focus Question</label>
            <input
              type="text"
              value={focusInput}
              onChange={(e) => setFocusInput(e.target.value)}
              placeholder="e.g. Check vector transitions, camera motion & hook"
              className="w-full px-3 py-2.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100 focus:outline-none focus:border-teal-400"
            />
          </div>
          <div className="lg:col-span-2 flex items-center gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => void analyzeUrl()}
              className="flex-1 px-4 py-2.5 rounded-lg bg-teal-400 hover:bg-teal-300 text-zinc-950 font-extrabold text-xs"
            >
              {busy ? "Analyzing..." : "Analyze Link"}
            </button>
            {busy && (
              <button
                id="analyzerCancelBtn"
                type="button"
                onClick={() => void cancelAnalyze()}
                className="px-3 py-2.5 rounded-lg bg-rose-500/20 border border-rose-400/50 text-rose-200 font-extrabold text-xs shrink-0"
              >
                ⏹ Stop
              </button>
            )}
          </div>
        </div>

        {statusMsg && (
          <div className="p-3 rounded-lg bg-[#09090b] border border-teal-500/30 text-teal-200 mono text-[11px]">
            {statusMsg}
          </div>
        )}

        {history.length > 0 && (
          <div id="analyzerRecentHistory" className="pt-2.5 border-t border-slate-200 dark:border-white/10 space-y-2">
            <div className="flex items-center justify-between">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-600 dark:text-zinc-400">
                Last {history.length} Working Analyses (Auto-Saved)
              </div>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
              {history.map((it, idx) => {
                const isCur = Boolean(analysisData?.slug && it.slug === analysisData.slug);
                const tInfo = it.telemetry || {};
                return (
                  <button
                    key={it.slug || idx}
                    type="button"
                    onClick={() => selectAnalysis(it)}
                    className={`text-left px-3 py-2 rounded-xl border transition space-y-0.5 ${
                      isCur
                        ? "border-blue-600 bg-blue-50 text-slate-900 dark:border-teal-400/60 dark:bg-teal-500/10 dark:text-white"
                        : "border-slate-200 bg-slate-50 hover:border-blue-400 text-slate-800 dark:border-white/10 dark:bg-[#09090b] dark:hover:border-teal-400/50 dark:text-zinc-200"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1.5">
                      <span className="font-bold text-[11px] truncate">
                        {(it.meta && it.meta.title) || it.slug || "Analysis"}
                      </span>
                      {isCur && (
                        <span className="px-1.5 py-0.5 rounded bg-blue-600 text-white dark:bg-teal-400 dark:text-zinc-950 text-[9px] font-extrabold uppercase shrink-0">
                          Active
                        </span>
                      )}
                    </div>
                    <div className="text-[10px] text-slate-600 dark:text-zinc-400 truncate">
                      {tInfo.aspect_ratio || "—"} • {tInfo.duration || 0}s
                      {it.analyzed_at ? ` • ${String(it.analyzed_at).slice(0, 16).replace("T", " ")}` : ""}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {analysisData && (
        <div className="glass-card p-5 space-y-4">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 border-b border-white/10 pb-3">
            <div className="min-w-0">
              <div className="text-lg font-extrabold text-white truncate">
                {analysisData.meta?.title || analysisData.slug || "Analyzed Video"}
              </div>
              <div className="text-[11px] text-zinc-400">
                {tel.width || 0}×{tel.height || 0} • {tel.aspect_ratio || "—"} • {tel.duration || 0}s •{" "}
                {tel.speaking_wpm || 0} WPM
              </div>
            </div>
            <button
              type="button"
              disabled={initBusy}
              onClick={() => void initiateSimilar("start_automation")}
              className="px-4 py-2 rounded-lg bg-teal-400 hover:bg-teal-300 text-zinc-950 font-extrabold"
            >
              Create Similar Video Now
            </button>
          </div>

          {!!(analysisData.keyframes || []).length && (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {analysisData.keyframes.map((src: string, i: number) => (
                <div key={i} className="rounded-xl overflow-hidden bg-[#09090b] border border-white/10">
                  <img src={src} alt={`Keyframe ${i + 1}`} className="w-full h-36 object-contain bg-black" />
                </div>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="p-4 rounded-xl bg-slate-50 dark:bg-[#09090b] border border-slate-200 dark:border-white/10 space-y-2">
              <div className="text-sm font-extrabold text-blue-700 dark:text-teal-300">Content &amp; Videography</div>
              <p className="text-slate-800 dark:text-zinc-200 leading-relaxed">{an.content_summary || "—"}</p>
              <p className="text-amber-700 dark:text-amber-200 leading-relaxed">{an.hook_analysis || "—"}</p>
            </div>
            <div className="p-4 rounded-xl bg-slate-50 dark:bg-[#09090b] border border-slate-200 dark:border-white/10 space-y-2">
              <div className="text-sm font-extrabold text-sky-700 dark:text-sky-300">Inferred Animation Stack</div>
              <p className="text-slate-800 dark:text-zinc-200 leading-relaxed">
                {an.tech_stack_estimate?.threejs_animation_breakdown || "—"}
              </p>
            </div>
          </div>

          {/* Recreate Card */}
          <div
            id="analyzerRecreateCard"
            className="p-5 rounded-xl bg-slate-50 border border-blue-200 dark:bg-gradient-to-br dark:from-teal-950/35 dark:to-[#09090b] dark:border-teal-500/40 space-y-4"
          >
            <h4 className="text-base font-extrabold text-slate-900 dark:text-white">
              Recommended Blueprint — Recreate With Matching Script, Diagrams &amp; Audio
            </h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
              <div>
                <label className="block text-[10px] uppercase font-bold text-slate-700 dark:text-zinc-400 mb-1">1. Engine</label>
                <select
                  value={recEngine}
                  onChange={(e) => setRecEngine(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-slate-900 dark:text-zinc-100"
                >
                  <option value="remotion">remotion — Data Charts, Donuts &amp; Range Bars</option>
                  <option value="explainroo">explainroo — Instant Video 2D Canvas</option>
                  <option value="hyperframes">hyperframes — HTML + GSAP</option>
                  <option value="revideo">revideo — TS Scene2D</option>
                  <option value="fal_ai">fal_ai — Veo 3 / Kling</option>
                  <option value="inhouse_animated">inhouse_animated — Fast 2.5D CPU</option>
                </select>
              </div>
              <div>
                <label className="block text-[10px] uppercase font-bold text-slate-700 dark:text-zinc-400 mb-1">2. Aspect</label>
                <select
                  value={recAspect}
                  onChange={(e) => setRecAspect(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-slate-900 dark:text-zinc-100"
                >
                  <option value="16:9">16:9 YouTube Landscape</option>
                  <option value="9:16">9:16 Reels / Shorts</option>
                </select>
              </div>
              <div>
                <label className="block text-[10px] uppercase font-bold text-slate-700 dark:text-zinc-400 mb-1">3. Script Mode</label>
                <select
                  value={recTranscriptMode}
                  onChange={(e) => {
                    const m = e.target.value;
                    setRecTranscriptMode(m);
                    setRecScript(
                      m === "adapted_script"
                        ? rec.adapted_script || rec.full_transcript_script || ""
                        : rec.full_transcript_script || analysisData.transcript || ""
                    );
                  }}
                  className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-slate-900 dark:text-zinc-100"
                >
                  <option value="same_transcript">Same Cleaned Transcript ({(rec.scenes || []).length} scenes)</option>
                  <option value="adapted_script">Adapted Script ({(rec.adapted_scenes || []).length} scenes)</option>
                </select>
              </div>
              <div>
                <label className="block text-[10px] uppercase font-bold text-slate-700 dark:text-zinc-400 mb-1">4. Audio</label>
                <select
                  value={recAudioMode}
                  onChange={(e) => setRecAudioMode(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-slate-900 dark:text-zinc-100"
                >
                  <option value="clone_tts">Neural AI Voice</option>
                  <option value="music_only">Music Only BGM</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 text-xs">
              <input
                type="text"
                value={recTopic}
                onChange={(e) => setRecTopic(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-slate-900 dark:text-zinc-100"
              />
              <input
                type="text"
                value={recAngle}
                onChange={(e) => setRecAngle(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-slate-900 dark:text-zinc-100"
              />
            </div>

            <textarea
              rows={4}
              value={recScript}
              onChange={(e) => setRecScript(e.target.value)}
              className="w-full p-2.5 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-slate-900 dark:text-zinc-200 text-xs"
            />

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button
                type="button"
                disabled={initBusy}
                onClick={() => void initiateSimilar("start_automation")}
                className="px-5 py-2.5 rounded-lg bg-teal-400 hover:bg-teal-300 text-zinc-950 font-extrabold text-xs"
              >
                Initiate Similar Video Creation Now
              </button>
              <button
                type="button"
                disabled={initBusy}
                onClick={() => void initiateSimilar("load_studio")}
                className="px-4 py-2.5 rounded-lg bg-white text-slate-900 hover:bg-slate-100 border border-slate-300 dark:bg-white/10 dark:hover:bg-white/15 dark:border-white/15 dark:text-zinc-100 font-bold text-xs"
              >
                Load Script, Diagrams &amp; Audio Into Studio Pro
              </button>
              <button
                type="button"
                onClick={() => void saveStyleAsTemplate()}
                className="px-4 py-2.5 rounded-lg bg-violet-100 text-violet-900 hover:bg-violet-200 border border-violet-300 dark:bg-violet-500/20 dark:hover:bg-violet-500/30 dark:border-violet-400/40 dark:text-violet-200 font-bold text-xs"
              >
                Save Style as Template
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
