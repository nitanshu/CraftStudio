import React, { useEffect, useRef, useState } from "react";
import { apiGet, apiPost, apiUpload } from "../../api/client";
import { StylePickerModal } from "../../components/common/StylePickerModal";
import { VideoReviewStrip } from "../../components/common/VideoReviewStrip";
import { useStudio } from "../../context/StudioContext";

export const RenderStudioPanel: React.FC = () => {
  const {
    plan,
    setPlan,
    selectedEngine,
    setSelectedEngine,
    selectedAspect,
    setSelectedAspect,
    selectedVoice,
    selectedLanguage,
    selectedStoryMode,
    audioMode,
    setAudioMode,
    voiceSegments,
    setVoiceSegments,
    clipItems,
    setClipItems,
    engineRenders,
    setEngineRenders,
    scenesGenerated,
    setScenesGenerated,
    scenesAspect,
    setScenesAspect,
    scenesEngine,
    setScenesEngine,
    savedProjects,
    loadSavedProjectBySlug,
    requestRenderConfirm,
    runWithBusyLock,
    busyTask,
    stopActiveStudioTask,
    moveRenderedVideoToCritic,
    discardVideoProject,
    showView,
    showToast,
    log,
  } = useStudio();

  const [masterAudio, setMasterAudio] = useState(true);
  const [useBgm, setUseBgm] = useState(true);
  const [bgmBadge, setBgmBadge] = useState("No BGM");
  const [hasFacecam, setHasFacecam] = useState(false);
  const [includeFacecam, setIncludeFacecam] = useState(true);
  const [facecamShape, setFacecamShape] = useState<"circle" | "rounded">("circle");
  const [facecamPosition, setFacecamPosition] = useState<"bottom_left" | "bottom_right">("bottom_left");
  const [falModel, setFalModel] = useState("veo3/fast");
  const [refImageUrl, setRefImageUrl] = useState("");
  const [exLook, setExLook] = useState("studio");
  const [exVoice, setExVoice] = useState("af_heart");
  const [exQuality, setExQuality] = useState("fast");
  const [exPace, setExPace] = useState("1.0");
  const [stylePickerOpen, setStylePickerOpen] = useState(false);
  const [statusText, setStatusText] = useState(
    "Select a topic above, generate scenes in Step 1, then stitch into 16:9 OR 9:16 in Step 2."
  );
  const [renderOutput, setRenderOutput] = useState<{ url: string; label: string; badge: string; review?: any } | null>(null);
  const [sceneErrors, setSceneErrors] = useState<Record<number, string>>({});

  const refImgInputRef = useRef<HTMLInputElement>(null);
  const bgmInputRef = useRef<HTMLInputElement>(null);
  const facecamInputRef = useRef<HTMLInputElement>(null);
  const clipsInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const slug = plan?.slug || "";
    apiGet<{ has_bgm?: boolean; bgm_name?: string }>(`/api/module6/bgm?slug=${encodeURIComponent(slug)}`)
      .then((res) => setBgmBadge(res.has_bgm ? `BGM Ready: ${res.bgm_name}` : "No BGM"))
      .catch(() => {});
    if (slug) {
      apiGet<{ has_facecam?: boolean }>(`/api/module6/facecam?slug=${encodeURIComponent(slug)}`)
        .then((res) => setHasFacecam(Boolean(res.has_facecam)))
        .catch(() => setHasFacecam(false));
    } else {
      setHasFacecam(false);
    }
  }, [plan?.slug]);

  useEffect(() => {
    if (selectedEngine === "explainroo") {
      if (selectedStoryMode === "paper_sketch" && !plan?.explainroo_look) setExLook("paper");
      if (selectedLanguage === "hi" && !exVoice.startsWith("h")) setExVoice("hf_alpha");
    }
  }, [selectedEngine, selectedStoryMode, selectedLanguage, plan?.explainroo_look, exVoice]);

  const scenes = plan?.scenes || [];
  const playableClips = clipItems.filter((c) => Boolean(c.synced_preview_url || c.url));
  const cMap = new Map(playableClips.map((c) => [c.filename, c]));
  const vMap = new Map(voiceSegments.map((v) => [v.clip, v]));
  const readyCount = scenes.filter((s) => cMap.has(s.clip)).length;
  const remainingCount = Math.max(0, scenes.length - readyCount);

  const generateAllClips = async (skipExisting = false) => {
    if (!plan) return showToast("Generate or select a script first.", "warning");
    await runWithBusyLock(
      skipExisting ? "Generating Remaining..." : `Generating ${scenes.length} Scenes...`,
      `Generating scenes (${selectedAspect}) via ${selectedEngine}...`,
      async ({ taskId, signal }) => {
        const data = await apiPost<any>(
          "/api/module4/generate",
          {
            slug: plan.slug,
            mode: selectedEngine,
            renderEngine: selectedEngine,
            aspectRatio: selectedAspect,
            skip_existing: skipExisting,
            fal_model: falModel,
            image_url: refImageUrl.trim() || null,
          },
          { taskId, signal }
        );
        const returnedClips = Array.isArray(data.clips) ? data.clips : [];
        const playable = returnedClips.filter((c: any) => Boolean(c?.synced_preview_url || c?.url));
        const reusedCount = playable.filter((c: any) => Boolean(c?.reused)).length;
        const renderedCount = playable.length - reusedCount;
        const allPlayable = scenes.length > 0 && playable.length >= scenes.length;
        setSceneErrors({});
        setScenesGenerated(allPlayable);
        setScenesAspect(selectedAspect);
        setScenesEngine(data.clips_engine || selectedEngine);
        setClipItems(playable);
        if (allPlayable) {
          setStatusText(`✅ Step 1 Complete (${selectedEngine} • ${selectedAspect}) — Now click Step 2 to stitch!`);
        } else {
          setStatusText(`ℹ️ Prepared ${returnedClips.length} storyboard beats (${selectedEngine} • ${selectedAspect}).`);
        }
        const msg = skipExisting
          ? `Generated ${renderedCount} remaining scene(s)${reusedCount > 0 ? ` (${reusedCount} existing kept)` : ""}!`
          : `Generated ${playable.length || returnedClips.length} scene(s) via ${selectedEngine}!`;
        showToast(msg, "success");
        log(msg);
      },
      { stepViewId: "6", actionName: "Generate Scenes", retryFn: () => void generateAllClips(skipExisting) }
    );
  };

  const generateSingleScene = async (sceneIdx: number) => {
    if (!plan) return;
    await runWithBusyLock(
      `Generating Scene ${sceneIdx + 1}...`,
      `Generating Scene ${sceneIdx + 1} (${selectedAspect}) via ${selectedEngine}...`,
      async ({ taskId, signal }) => {
        try {
          const data = await apiPost<any>(
            "/api/module4/generate_scene",
            {
              slug: plan.slug,
              scene_index: sceneIdx,
              mode: selectedEngine,
              renderEngine: selectedEngine,
              aspectRatio: selectedAspect,
              voice: selectedVoice,
              ensure_voiceover: true,
              fal_model: falModel,
              image_url: refImageUrl.trim() || null,
            },
            { taskId, signal }
          );
          setSceneErrors((prev) => {
            const copy = { ...prev };
            delete copy[sceneIdx];
            return copy;
          });
          if (data.clip) {
            setClipItems((prev) => {
              const idx = prev.findIndex((c) => c.filename === data.clip.filename);
              if (idx >= 0) return prev.map((c, j) => (j === idx ? data.clip : c));
              return [...prev, data.clip];
            });
          }
          if (data.voice_segment) {
            setVoiceSegments((prev) => {
              const idx = prev.findIndex((v) => v.clip === data.voice_segment.clip);
              if (idx >= 0) return prev.map((v, j) => (j === idx ? data.voice_segment : v));
              return [...prev, data.voice_segment];
            });
          }
          setScenesGenerated(Boolean(data.all_scenes_generated));
          setScenesAspect(selectedAspect);
          setScenesEngine(data.clip?.engine || selectedEngine);
          setStatusText(`✅ Scene ${sceneIdx + 1} ready.`);
        } catch (err: any) {
          setSceneErrors((prev) => ({ ...prev, [sceneIdx]: err?.message || "Failed" }));
          throw err;
        }
      },
      { stepViewId: "6", actionName: `Scene ${sceneIdx + 1}`, retryFn: () => void generateSingleScene(sceneIdx) }
    );
  };

  const compare3Engines = async () => {
    if (!plan) return;
    await runWithBusyLock(
      "Comparing 3 Engines...",
      `Rendering Scene 1 across hyperframes, revideo & inhouse_animated (${selectedAspect})...`,
      async ({ taskId, signal }) => {
        const data = await apiPost<any>(
          "/api/module6/preview_engines",
          {
            slug: plan.slug,
            scene_index: 0,
            aspectRatio: selectedAspect,
            engines: ["remotion", "hyperframes", "revideo", "inhouse_animated"],
          },
          { taskId, signal }
        );
        const newOk = (data.previews || []).filter((p: any) => p.ok);
        setEngineRenders((prev) => [
          ...prev.filter((x) => !(x.kind === "preview" && x.aspectRatio === selectedAspect)),
          ...newOk,
        ]);
        setStatusText(`✅ Scene 1 comparison ready across ${newOk.length}/3 engines.`);
      },
      { stepViewId: "6", actionName: "3-Engine Comparison", retryFn: () => void compare3Engines() }
    );
  };

  const stitchFinalVideo = async () => {
    if (!plan) return;
    const renderEngine = selectedEngine === "manual" ? "inhouse_animated" : selectedEngine;
    await runWithBusyLock(
      `Stitching ${selectedAspect}...`,
      `Step 2: Stitching scenes into ${selectedAspect} output (${renderEngine})...`,
      async ({ taskId, signal }) => {
        const erPayload =
          renderEngine === "explainroo"
            ? {
                explainroo_look: exLook,
                explainroo_voice: exVoice,
                explainroo_quality: exQuality,
                explainroo_pace: parseFloat(exPace) || 1.0,
              }
            : {};
        const res = await apiPost<any>(
          "/api/module6/render",
          {
            slug: plan.slug,
            renderEngine,
            aspectRatio: selectedAspect,
            audio_mode: audioMode,
            master_audio: masterAudio,
            use_bgm: useBgm,
            magic_shorts: false,
            include_facecam: hasFacecam && includeFacecam,
            facecam_shape: facecamShape,
            facecam_position: facecamPosition,
            ...erPayload,
          },
          { taskId, signal }
        );
        const vUrl = res.video_16x9 || res.video_9x16 || "";
        const vLabel = res.video_9x16 && !res.video_16x9 ? "9:16 Reels / Shorts Video" : "16:9 YouTube Video";
        const badge = `Engine: ${res.renderEngine || renderEngine} • Format: ${res.aspectRatio || selectedAspect}${
          res.audio_mastered ? " • -14 LUFS" : ""
        }`;
        setRenderOutput({ url: vUrl, label: vLabel, badge, review: res.video_review });
        if (res.engine_renders) setEngineRenders(res.engine_renders);
        setStatusText(`✅ Step 2 Complete: Exported ${selectedAspect} via ${res.renderEngine || renderEngine} (${res.duration}s)`);
        log(`Render Studio completed ${selectedAspect} (${res.duration}s).`);
      },
      { stepViewId: "6", actionName: `Stitch & Export ${selectedAspect}`, retryFn: () => void stitchFinalVideo() }
    );
  };

  const handleUploadClips = async (files?: FileList | null) => {
    if (!plan || !files?.length) return;
    const fd = new FormData();
    fd.append("slug", plan.slug);
    Array.from(files).forEach((f) => fd.append("files", f));
    await runWithBusyLock("Uploading...", `Uploading ${files.length} custom clip(s)...`, async ({ taskId, signal }) => {
      const res = await apiUpload<any>("/api/module4/upload", fd, { taskId, signal });
      setScenesGenerated(true);
      setScenesEngine("manual");
      setScenesAspect(selectedAspect);
      setClipItems(res.clips || []);
      setStatusText(`✅ Uploaded ${(res.clips || []).length} manual clips — Step 2 unlocked!`);
    });
  };

  const handleUploadBgm = async (file?: File | null) => {
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    await runWithBusyLock("Uploading BGM...", `Uploading ${file.name}...`, async ({ taskId, signal }) => {
      const res = await apiUpload<any>(`/api/module6/bgm?slug=${encodeURIComponent(plan?.slug || "")}`, fd, {
        taskId,
        signal,
      });
      setUseBgm(true);
      setBgmBadge(`BGM Ready: ${res.bgm_name}`);
    });
  };

  const handleUploadFacecam = async (file?: File | null) => {
    if (!file || !plan?.slug) return;
    const fd = new FormData();
    fd.append("file", file);
    await runWithBusyLock("Uploading Facecam...", `Processing facecam bubble (${file.name})...`, async ({ taskId, signal }) => {
      await apiUpload<any>(`/api/module6/facecam?slug=${encodeURIComponent(plan.slug)}`, fd, { taskId, signal });
      setHasFacecam(true);
      setIncludeFacecam(true);
      showToast("Bottom-left facecam attached! It will overlay on top when you export.", "success");
    });
    if (facecamInputRef.current) facecamInputRef.current.value = "";
  };

  const handleRemoveFacecam = async () => {
    if (!plan?.slug) return;
    try {
      const resp = await fetch(`/api/module6/facecam?slug=${encodeURIComponent(plan.slug)}`, { method: "DELETE" });
      if (resp.ok) {
        setHasFacecam(false);
        showToast("Removed attached facecam.", "info");
      }
    } catch {}
  };

  const handleUploadRefImg = async (file?: File | null) => {
    if (!plan || !file) return;
    const fd = new FormData();
    fd.append("slug", plan.slug);
    fd.append("file", file);
    await runWithBusyLock("Uploading...", `Uploading character keyframe (${file.name})...`, async ({ taskId, signal }) => {
      const res = await apiUpload<any>("/api/module4/upload_reference_image", fd, { taskId, signal });
      setPlan({ ...plan, reference_image_url: res.reference_image_url });
      showToast("Character keyframe uploaded for I2V consistency!", "success");
    });
  };

  return (
    <div id="view-6" className="view rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#0d1118] p-5 space-y-4">
      <div className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#090b10] px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="text-[11px] font-bold text-blue-700 dark:text-teal-300 shrink-0">Ready Topic / Project</span>
        <select
          value={plan?.slug || ""}
          onChange={(e) => {
            if (e.target.value) void loadSavedProjectBySlug(e.target.value, "6");
          }}
          className="flex-1 min-w-[200px] px-2.5 py-1.5 rounded-lg bg-white dark:bg-[#05070b] border border-slate-300 dark:border-white/10 text-xs text-slate-900 dark:text-zinc-100"
        >
          <option value="">Choose a saved project / topic...</option>
          {savedProjects.map((it) => (
            <option key={it.slug} value={it.slug}>
              {it.topic} ({it.scene_count}sc)
            </option>
          ))}
        </select>
      </div>

      {/* Scene Queue */}
      {plan && scenes.length > 0 && (
        <div className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#090b10] p-3.5 space-y-2.5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
            <div className="min-w-0 flex-1">
              <div className="text-[10px] uppercase font-bold text-blue-700 dark:text-sky-300">Ready To Render Under Topic</div>
              <div className="text-sm font-extrabold text-slate-900 dark:text-white truncate">
                {plan.topic || plan.slug} ({plan.context || "Explainer"})
              </div>
            </div>
            <span className="text-[11px] mono px-2.5 py-0.5 rounded-full bg-white dark:bg-white/5 border border-slate-200 dark:border-white/10 text-slate-700 dark:text-zinc-300">
              {scenes.length} scenes • {voiceSegments.length} voiceover tracks • {clipItems.length} clips
            </span>
          </div>
          <details open className="space-y-2">
            <summary className="cursor-pointer text-[11px] font-bold text-blue-700 dark:text-teal-300">
              Review Scenes, Script Narration &amp; Synced Voiceover Audio
            </summary>
            <div className="space-y-2 max-h-[280px] overflow-y-auto pt-1">
              {scenes.map((sc, i) => {
                const vo = vMap.get(sc.clip);
                const cl = cMap.get(sc.clip);
                const scErr = sceneErrors[i];
                return (
                  <div
                    key={sc.clip || i}
                    className={`p-3 rounded-xl bg-white dark:bg-[#09090b] border space-y-1.5 shadow-2xs ${
                      scErr
                        ? "border-rose-300 dark:border-rose-500/45"
                        : cl
                        ? "border-emerald-300 dark:border-emerald-500/25"
                        : "border-slate-200 dark:border-white/10"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="font-bold text-slate-900 dark:text-white">
                        Scene {i + 1}: {sc.scene_title || sc.clip}{" "}
                        <span className="mono text-[10px] text-slate-500 dark:text-zinc-400">({sc.clip})</span>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
                        {vo && (
                          <span className="px-2 py-0.5 rounded bg-emerald-50 dark:bg-emerald-500/15 border border-emerald-200 dark:border-emerald-500/35 text-emerald-700 dark:text-emerald-300 font-semibold">
                            {vo.audio_duration}s VO
                          </span>
                        )}
                        {cl && (
                          <span className="px-2 py-0.5 rounded bg-blue-50 dark:bg-sky-500/15 border border-blue-200 dark:border-sky-500/35 text-blue-700 dark:text-sky-300 font-semibold">
                            Clip Ready ({cl.duration}s)
                          </span>
                        )}
                        {selectedEngine !== "manual" && (
                          <button
                            type="button"
                            disabled={busyTask.active}
                            onClick={() => void generateSingleScene(i)}
                            className="px-2.5 py-1 rounded-md bg-blue-50 hover:bg-blue-100 text-blue-700 border border-blue-200 dark:bg-sky-400/20 dark:hover:bg-sky-400/30 dark:text-sky-200 dark:border-sky-400/45 font-bold text-[10.5px]"
                          >
                            {cl ? `↻ Re-Generate Scene ${i + 1}` : `Generate Scene ${i + 1}`}
                          </button>
                        )}
                      </div>
                    </div>
                    <div className="text-slate-700 dark:text-zinc-200 text-[11px] leading-snug">
                      <strong className="text-blue-700 dark:text-teal-300">Script:</strong> {sc.narration}
                    </div>
                    {scErr && <div className="text-rose-600 dark:text-rose-300 font-mono text-[10.5px]">{scErr}</div>}
                    {cl && (
                      <div className="rounded-lg overflow-hidden bg-black max-w-md border border-slate-200 dark:border-white/10">
                        <video
                          key={cl.synced_preview_url || cl.url}
                          controls
                          preload="metadata"
                          src={cl.synced_preview_url || cl.url}
                          className="w-full max-h-44"
                        />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </details>
        </div>
      )}

      {/* Render Config & Actions */}
      <div className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#090b10] p-4 space-y-3.5 text-xs">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <div className="text-sm font-bold text-slate-900 dark:text-teal-300">Render Studio — 2-Step Single-Mode Export</div>
            <p className="text-xs text-slate-600 dark:text-zinc-400">
              Step 1 generates the scenes, then Step 2 stitches them into ONE chosen format (16:9 OR 9:16).
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-[11px] px-2.5 py-1 rounded-full bg-white dark:bg-white/5 border border-slate-200 dark:border-white/10 text-slate-700 dark:text-zinc-300">
              {voiceSegments.length ? `Audio: Synced (${voiceSegments.length})` : "Audio: Pending"}
            </span>
            <span className="text-[11px] px-2.5 py-1 rounded-full bg-amber-50 dark:bg-amber-500/15 border border-amber-200 dark:border-amber-500/35 text-amber-800 dark:text-amber-300 font-semibold">
              {selectedEngine === "explainroo"
                ? "Explainroo Ready"
                : scenesGenerated
                ? `All ${scenes.length}/${scenes.length} Ready (${scenesEngine} • ${scenesAspect})`
                : `Scenes: ${readyCount}/${scenes.length}`}
            </span>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-12 gap-2.5 items-center">
          <div className="md:col-span-4">
            <div className="flex items-center justify-between gap-2 mb-1">
              <label className="block text-[10px] uppercase font-bold text-slate-600 dark:text-zinc-400">1. Scene &amp; Render Engine</label>
              <button
                type="button"
                onClick={() => setStylePickerOpen(true)}
                className="text-[10.5px] font-bold text-blue-600 dark:text-blue-400 hover:underline"
              >
                Visual Style Picker
              </button>
            </div>
            <select
              id="renderEngineSelect"
              value={selectedEngine}
              onChange={(e) => setSelectedEngine(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-xs text-slate-900 dark:text-zinc-100"
            >
              <option value="remotion">remotion — Remotion Data Charts, Bar &amp; Range Bars ($0 Free)</option>
              <option value="hyperframes">hyperframes — HyperFrames HTML/CSS + GSAP ($0 Free)</option>
              <option value="explainroo">explainroo — Explainroo Studio ($0)</option>
              <option value="revideo">revideo — Revideo TypeScript Scene2D ($0 Free)</option>
              <option value="pixabay">pixabay — Pixabay Stock Clips</option>
              <option value="stock_bay">stock_bay — Stock Bay / Pexels Clips</option>
              <option value="gemini_veo">gemini_veo — Gemini / Vertex AI Veo</option>
              <option value="fal_ai">fal_ai — fal.ai (Veo 3 / Kling / Hailuo I2V)</option>
              <option value="inhouse_animated">inhouse_animated — Fast 2.5D CPU Animator ($0 Free)</option>
              <option value="manual">manual — Manual Video Clips (Upload Your Own MP4s)</option>
            </select>
          </div>
          <div className="md:col-span-3">
            <label className="block text-[10px] uppercase font-bold text-slate-600 dark:text-zinc-400 mb-1">2. Single Output Format</label>
            <select
              id="renderAspectSelect"
              value={selectedAspect}
              onChange={(e) => setSelectedAspect(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-xs text-blue-700 dark:text-teal-200 font-semibold"
            >
              <option value="16:9">16:9 YouTube Only</option>
              <option value="9:16">9:16 Reels / Shorts Only</option>
            </select>
          </div>
          <div className="md:col-span-3">
            <label className="block text-[10px] uppercase font-bold text-slate-600 dark:text-zinc-400 mb-1">3. Audio Track Mode</label>
            <select
              id="audioModeSelect"
              value={audioMode}
              onChange={(e) => setAudioMode(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-xs text-slate-900 dark:text-zinc-100"
            >
              <option value="narration">Narration TTS + BGM Mix</option>
              <option value="music_only">Music Only (No Forced Edge-TTS)</option>
              <option value="native_audio">Native Clip Audio (+ Optional BGM)</option>
            </select>
          </div>
          <div className="md:col-span-2 flex flex-wrap items-center gap-2.5 md:pt-4">
            <label className="flex items-center gap-1.5 text-slate-800 dark:text-zinc-200 cursor-pointer">
              <input
                type="checkbox"
                checked={masterAudio}
                onChange={(e) => setMasterAudio(e.target.checked)}
                className="accent-blue-600 dark:accent-teal-400"
              />
              <span>-14 LUFS</span>
            </label>
            <label className="flex items-center gap-1.5 text-slate-800 dark:text-zinc-200 cursor-pointer">
              <input
                type="checkbox"
                checked={useBgm}
                onChange={(e) => setUseBgm(e.target.checked)}
                className="accent-blue-600 dark:accent-teal-400"
              />
              <span>BGM</span>
            </label>
            <span className="text-[10px] text-slate-500 dark:text-zinc-400 truncate">{bgmBadge}</span>
          </div>
        </div>

        {/* I2V Reference & fal.ai Model Controls */}
        {selectedEngine === "fal_ai" && (
          <div id="i2vControlsBar" className="grid grid-cols-1 md:grid-cols-12 gap-2.5 items-center pt-2 border-t border-white/10">
            <div className="md:col-span-4">
              <label className="block text-[10px] uppercase font-bold text-fuchsia-300 mb-1">fal.ai Video Model</label>
              <select
                id="falModelSelect"
                value={falModel}
                onChange={(e) => setFalModel(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-fuchsia-400/30 text-xs text-zinc-100"
              >
                <option value="veo3/fast">veo3/fast — Google Veo 3 Fast</option>
                <option value="kling-video">kling-video — Kling v2 Master</option>
                <option value="hailuo">hailuo — MiniMax Hailuo-02</option>
              </select>
            </div>
            <div className="md:col-span-5">
              <label className="block text-[10px] uppercase font-bold text-sky-300 mb-1">
                Character Reference Still (I2V URL)
              </label>
              <input
                type="url"
                value={refImageUrl}
                onChange={(e) => setRefImageUrl(e.target.value)}
                placeholder="Optional https://... image URL"
                className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs text-zinc-100"
              />
            </div>
            <div className="md:col-span-3 md:pt-4">
              <input
                ref={refImgInputRef}
                id="refImageFile"
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="hidden"
                onChange={(e) => void handleUploadRefImg(e.target.files?.[0])}
              />
              <button
                type="button"
                onClick={() => refImgInputRef.current?.click()}
                className="px-3 py-2 rounded-lg bg-sky-500/20 hover:bg-sky-500/30 border border-sky-400/40 text-sky-200 font-semibold text-xs"
              >
                Upload Character Keyframe
              </button>
            </div>
          </div>
        )}

        {/* Explainroo Studio Options */}
        {selectedEngine === "explainroo" && (
          <div
            id="explainrooControlsBar"
            className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-2.5 items-center pt-2 border-t border-white/10"
          >
            <div>
              <label className="block text-[10px] uppercase font-bold text-teal-300 mb-1">Visual Look</label>
              <select
                id="renderExplainrooLook"
                value={exLook}
                onChange={(e) => setExLook(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-teal-400/30 text-xs text-zinc-100"
              >
                <option value="studio">Studio Dark</option>
                <option value="paper">Paper (Ink Sketch)</option>
                <option value="clean">Clean Light</option>
                <option value="chalk">Chalkboard</option>
                <option value="blueprint">Blueprint</option>
                <option value="midnight">Midnight</option>
                <option value="editorial">Editorial</option>
              </select>
            </div>
            <div>
              <label className="block text-[10px] uppercase font-bold text-teal-300 mb-1">Kokoro Voice</label>
              <select
                id="renderExplainrooVoice"
                value={exVoice}
                onChange={(e) => setExVoice(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-teal-400/30 text-xs text-zinc-100"
              >
                <option value="af_heart">af_heart (English Female)</option>
                <option value="am_michael">am_michael (English Male)</option>
                <option value="hf_alpha">hf_alpha (Hindi Female)</option>
                <option value="hm_omega">hm_omega (Hindi Male)</option>
              </select>
            </div>
            <div>
              <label className="block text-[10px] uppercase font-bold text-teal-300 mb-1">Render Quality</label>
              <select
                id="renderExplainrooQuality"
                value={exQuality}
                onChange={(e) => setExQuality(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-teal-400/30 text-xs text-zinc-100"
              >
                <option value="fast">Fast (1-Sample Crisp)</option>
                <option value="final">Final (6× Motion Blur)</option>
              </select>
            </div>
            <div>
              <label className="block text-[10px] uppercase font-bold text-teal-300 mb-1">Narration Pace</label>
              <select
                id="renderExplainrooPace"
                value={exPace}
                onChange={(e) => setExPace(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-teal-400/30 text-xs text-zinc-100"
              >
                <option value="0.9">0.90×</option>
                <option value="1.0">1.00×</option>
                <option value="1.15">1.15×</option>
                <option value="1.25">1.25×</option>
              </select>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-200 dark:border-white/10">
          <div className="flex flex-wrap items-center gap-2">
            <button
              id="btnGenerateClips"
              type="button"
              disabled={!plan || !scenes.length || busyTask.active}
              onClick={() => {
                if (selectedEngine === "manual") clipsInputRef.current?.click();
                else requestRenderConfirm("clips", () => void generateAllClips(false));
              }}
              className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 dark:bg-sky-400 dark:hover:bg-sky-300 text-white dark:text-zinc-950 font-extrabold text-xs"
            >
              {selectedEngine === "manual"
                ? "1. Upload Manual Clips"
                : scenesGenerated
                ? "1. ↻ Re-Generate All Scenes"
                : "1. Generate All Scenes"}
            </button>
            {selectedEngine !== "manual" && readyCount > 0 && remainingCount > 0 && (
              <button
                type="button"
                disabled={busyTask.active}
                onClick={() => void generateAllClips(true)}
                className="px-3.5 py-2 rounded-lg bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 text-emerald-700 dark:bg-emerald-500/20 dark:border-emerald-400/50 dark:text-emerald-200 font-bold text-xs"
              >
                Generate Remaining ({remainingCount})
              </button>
            )}
            <button
              id="btnRenderFinal"
              type="button"
              disabled={busyTask.active || (selectedEngine === "explainroo" ? !plan : !scenesGenerated)}
              onClick={() => requestRenderConfirm("stitch", () => void stitchFinalVideo())}
              className="px-5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 dark:bg-teal-400 dark:hover:bg-teal-300 text-white dark:text-zinc-950 font-extrabold text-xs"
            >
              {selectedEngine === "explainroo"
                ? `2. Render Explainroo ${selectedAspect} Video`
                : `2. Stitch & Export ${selectedAspect} Video`}
            </button>
            <button
              type="button"
              disabled={!plan || selectedEngine === "manual" || busyTask.active}
              onClick={() => requestRenderConfirm("compare", () => void compare3Engines())}
              className="px-3.5 py-2 rounded-lg bg-violet-50 hover:bg-violet-100 border border-violet-200 text-violet-700 dark:bg-violet-500/20 dark:border-violet-400/50 dark:text-violet-200 font-bold text-xs"
            >
              Compare 3 Engines
            </button>
            {busyTask.active && (
              <button
                id="btnStopStudioRender"
                type="button"
                onClick={() => void stopActiveStudioTask()}
                className="px-3.5 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-bold text-xs"
              >
                ⏹ Stop
              </button>
            )}
            <input
              ref={bgmInputRef}
              type="file"
              accept="audio/*"
              className="hidden"
              onChange={(e) => void handleUploadBgm(e.target.files?.[0])}
            />
            <button
              type="button"
              onClick={() => bgmInputRef.current?.click()}
              className="px-3 py-2 rounded-lg bg-white hover:bg-slate-100 border border-slate-300 text-slate-800 dark:bg-white/10 dark:hover:bg-white/15 dark:border-white/10 dark:text-zinc-100 font-semibold text-xs"
            >
              Upload BGM
            </button>
            <input
              ref={facecamInputRef}
              type="file"
              accept="video/mp4,video/webm,video/quicktime,.mp4,.webm,.mov,.m4v"
              className="hidden"
              onChange={(e) => void handleUploadFacecam(e.target.files?.[0])}
            />
            {plan?.slug && (
              <button
                id="btnAttachFacecam"
                type="button"
                onClick={() => facecamInputRef.current?.click()}
                className="px-3 py-2 rounded-lg bg-sky-50 hover:bg-sky-100 border border-sky-200 text-sky-800 dark:bg-sky-500/15 dark:hover:bg-sky-500/25 dark:border-sky-400/40 dark:text-sky-200 font-semibold text-xs"
                title="Optional: overlay a webcam talking-head bubble in the bottom-left corner"
              >
                {hasFacecam ? "📹 Replace Facecam" : "📹 Attach Facecam (Optional)"}
              </button>
            )}
            {hasFacecam && (
              <div className="inline-flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-sky-50 dark:bg-sky-500/10 border border-sky-200 dark:border-sky-400/30 text-[11px]">
                <label className="inline-flex items-center gap-1 text-sky-800 dark:text-sky-200 font-semibold cursor-pointer">
                  <input type="checkbox" checked={includeFacecam} onChange={(e) => setIncludeFacecam(e.target.checked)} />
                  <span>Facecam PiP</span>
                </label>
                <select
                  value={facecamPosition}
                  onChange={(e) => setFacecamPosition(e.target.value === "bottom_right" ? "bottom_right" : "bottom_left")}
                  className="px-1.5 py-0.5 rounded bg-white dark:bg-[#05070b] border border-sky-200 dark:border-white/15 text-[10.5px]"
                >
                  <option value="bottom_left">Bottom-Left</option>
                  <option value="bottom_right">Bottom-Right</option>
                </select>
                <select
                  value={facecamShape}
                  onChange={(e) => setFacecamShape(e.target.value === "rounded" ? "rounded" : "circle")}
                  className="px-1.5 py-0.5 rounded bg-white dark:bg-[#05070b] border border-sky-200 dark:border-white/15 text-[10.5px]"
                >
                  <option value="circle">Circle</option>
                  <option value="rounded">Rounded</option>
                </select>
                <button
                  type="button"
                  onClick={() => void handleRemoveFacecam()}
                  className="text-rose-600 dark:text-rose-300 font-bold hover:underline"
                >
                  Remove
                </button>
              </div>
            )}
          </div>
        </div>
        <div className="text-xs font-medium text-blue-700 dark:text-teal-300">{statusText}</div>
        <StylePickerModal open={stylePickerOpen} onClose={() => setStylePickerOpen(false)} />
      </div>

      {/* Manual Upload Panel */}
      <div
        className={`rounded-xl p-3.5 text-xs flex flex-wrap items-center justify-between gap-2 border ${
          selectedEngine === "manual"
            ? "border-blue-400 bg-blue-50/70 dark:border-teal-400/55 dark:bg-teal-500/[0.06]"
            : "border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#090b10]"
        }`}
      >
        <div>
          <div className="font-semibold text-slate-900 dark:text-zinc-200">Manual Video Clips Upload</div>
          <div className="text-[11px] text-slate-600 dark:text-zinc-400">
            Upload your own scene clips (1.mp4 .. N.mp4) and stitch with synced voiceover &amp; -14 LUFS mastering.
          </div>
        </div>
        <input
          ref={clipsInputRef}
          type="file"
          multiple
          accept="video/mp4"
          className="hidden"
          onChange={(e) => void handleUploadClips(e.target.files)}
        />
        <button
          type="button"
          onClick={() => clipsInputRef.current?.click()}
          className="px-3.5 py-1.5 rounded-lg bg-blue-50 hover:bg-blue-100 border border-blue-200 text-blue-700 dark:bg-teal-400/20 dark:hover:bg-teal-400/30 dark:border-teal-400/40 dark:text-teal-200 text-xs font-semibold"
        >
          ⬆ Upload Custom Clips &amp; Unlock Step 2
        </button>
      </div>

      {/* Rendered Output Card */}
      {renderOutput && renderOutput.url && (
        <div className="rounded-xl p-4 space-y-2.5 max-w-2xl bg-white dark:bg-[#090b10] border border-blue-200 dark:border-teal-500/30 shadow-xs">
          <div className="text-xs font-semibold text-emerald-700 dark:text-emerald-300">{renderOutput.badge}</div>
          <div className="flex items-center justify-between gap-2">
            <div className="text-xs font-bold text-blue-700 dark:text-teal-300">{renderOutput.label}</div>
            <a
              href={renderOutput.url}
              download
              className="px-3 py-1 rounded bg-emerald-600 hover:bg-emerald-700 dark:bg-emerald-400 text-white dark:text-zinc-950 font-bold text-[11px]"
            >
              ⬇ Download MP4
            </a>
          </div>
          <div className="rounded-lg overflow-hidden bg-black border border-slate-200 dark:border-white/10">
            <video controls className="w-full max-h-[420px]" src={renderOutput.url} />
          </div>
          <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-slate-200 dark:border-white/[0.08]">
            <button
              id="btnMoveToCriticUnderVideo"
              type="button"
              onClick={() => moveRenderedVideoToCritic(renderOutput.url, plan?.slug || "", "create")}
              className="px-3.5 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 dark:bg-amber-400 dark:hover:bg-amber-300 text-white dark:text-zinc-950 font-extrabold text-xs"
            >
              Move to Critic Audit &amp; Fix It →
            </button>
            <button
              type="button"
              onClick={() => showView("8", "create")}
              className="px-3 py-2 rounded-lg bg-white hover:bg-slate-100 border border-slate-300 text-slate-800 dark:bg-white/10 dark:hover:bg-white/15 dark:border-white/10 dark:text-zinc-100 font-semibold text-xs"
            >
              Packaging &amp; Export Pack →
            </button>
          </div>
          <VideoReviewStrip review={renderOutput.review} />
        </div>
      )}

      {/* 3-Engine Comparison */}
      {engineRenders.length > 0 && (
        <div className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#090b10] p-4 space-y-3">
          <div className="text-xs font-extrabold uppercase tracking-wider text-violet-700 dark:text-violet-300">Engine Look Comparison</div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {engineRenders.map((it, i) => (
              <div key={i} className="p-3 rounded-xl bg-white dark:bg-[#09090b] border border-slate-200 dark:border-white/10 space-y-2 shadow-2xs">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <strong className="text-violet-700 dark:text-violet-200">{it.engine}</strong>
                  <span className="mono text-[10px] text-slate-500 dark:text-zinc-400">{it.aspectRatio}</span>
                </div>
                <div className="rounded-lg overflow-hidden bg-black">
                  <video controls preload="metadata" src={it.url} className="w-full max-h-48" />
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={it.url}
                    download
                    className="flex-1 text-center py-1 rounded bg-slate-100 hover:bg-slate-200 dark:bg-white/10 dark:hover:bg-white/15 text-slate-800 dark:text-zinc-200 text-[11px] font-semibold"
                  >
                    ⬇ Download MP4
                  </a>
                  <button
                    type="button"
                    onClick={() => void discardVideoProject(plan?.slug || "", it.url, it.engine)}
                    className="px-2.5 py-1 rounded bg-rose-50 dark:bg-rose-500/15 text-rose-700 dark:text-rose-300 text-[11px] font-semibold"
                  >
                    Discard
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
