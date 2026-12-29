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
    explainer3dStyleId,
    setExplainer3dStyleId,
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
  const [styles3d, setStyles3d] = useState<any[]>([]);
  const [station3dFilter, setStation3dFilter] = useState("all");
  const [bgmBadge, setBgmBadge] = useState("No BGM");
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
  const clipsInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const slug = plan?.slug || "";
    apiGet<{ has_bgm?: boolean; bgm_name?: string }>(`/api/module6/bgm?slug=${encodeURIComponent(slug)}`)
      .then((res) => setBgmBadge(res.has_bgm ? `BGM Ready: ${res.bgm_name}` : "No BGM"))
      .catch(() => {});
  }, [plan?.slug]);

  useEffect(() => {
    apiGet<{ styles?: any[] }>("/api/explainer3d/styles?limit=200")
      .then((res) => setStyles3d(res.styles || []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (selectedEngine === "explainroo") {
      if (selectedStoryMode === "paper_sketch" && !plan?.explainroo_look) setExLook("paper");
      if (selectedLanguage === "hi" && !exVoice.startsWith("h")) setExVoice("hf_alpha");
    }
  }, [selectedEngine, selectedStoryMode, selectedLanguage, plan?.explainroo_look, exVoice]);

  const scenes = plan?.scenes || [];
  const cMap = new Map(clipItems.map((c) => [c.filename, c]));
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
            style_id: selectedEngine === "explainer3d" ? explainer3dStyleId : null,
          },
          { taskId, signal }
        );
        setSceneErrors({});
        setScenesGenerated(true);
        setScenesAspect(selectedAspect);
        setScenesEngine(data.clips_engine || selectedEngine);
        setClipItems(data.clips || []);
        setStatusText(`✅ Step 1 Complete (${selectedEngine} • ${selectedAspect}) — Now click Step 2 to stitch!`);
        log(`Generated ${(data.clips || []).length} clips.`);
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
              style_id: selectedEngine === "explainer3d" ? explainer3dStyleId : null,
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
            engines: ["hyperframes", "revideo", "inhouse_animated"],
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
            : renderEngine === "explainer3d"
            ? { explainer3d_style: explainer3dStyleId }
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
    <div id="view-6" className="view glass-card p-5 space-y-4">
      <div className="glass-card-inner px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="text-[11px] font-semibold text-teal-300 shrink-0">Ready Topic / Project</span>
        <select
          value={plan?.slug || ""}
          onChange={(e) => {
            if (e.target.value) void loadSavedProjectBySlug(e.target.value, "6");
          }}
          className="flex-1 min-w-[200px] px-2.5 py-1.5 rounded-lg bg-[#05070b] border border-white/10 text-xs text-zinc-100"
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
        <div className="glass-card-inner p-3.5 space-y-2.5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
            <div className="min-w-0 flex-1">
              <div className="text-[10px] uppercase font-bold text-sky-300">Ready To Render Under Topic</div>
              <div className="text-sm font-extrabold text-white truncate">
                {plan.topic || plan.slug} ({plan.context || "Explainer"})
              </div>
            </div>
            <span className="text-[11px] mono px-2.5 py-0.5 rounded-full bg-white/5 border border-white/10 text-zinc-300">
              {scenes.length} scenes • {voiceSegments.length} voiceover tracks • {clipItems.length} clips
            </span>
          </div>
          <details open className="space-y-2">
            <summary className="cursor-pointer text-[11px] font-semibold text-teal-300">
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
                    className={`p-2.5 rounded-lg bg-[#09090b] border space-y-1.5 ${
                      scErr ? "border-rose-500/45" : cl ? "border-emerald-500/25" : "border-white/10"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="font-bold text-white">
                        Scene {i + 1}: {sc.scene_title || sc.clip}{" "}
                        <span className="mono text-[10px] text-zinc-400">({sc.clip})</span>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
                        {vo && (
                          <span className="px-2 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/35 text-emerald-300">
                            {vo.audio_duration}s VO
                          </span>
                        )}
                        {cl && (
                          <span className="px-2 py-0.5 rounded bg-sky-500/15 border border-sky-500/35 text-sky-300">
                            Clip Ready ({cl.duration}s)
                          </span>
                        )}
                        {selectedEngine !== "manual" && (
                          <button
                            type="button"
                            disabled={busyTask.active}
                            onClick={() => void generateSingleScene(i)}
                            className="px-2.5 py-1 rounded-md bg-sky-400/20 hover:bg-sky-400/30 text-sky-200 border border-sky-400/45 font-bold text-[10.5px]"
                          >
                            {cl ? `↻ Re-Generate Scene ${i + 1}` : `Generate Scene ${i + 1}`}
                          </button>
                        )}
                      </div>
                    </div>
                    <div className="text-zinc-200 text-[11px] leading-snug">
                      <strong className="text-teal-300">Script:</strong> {sc.narration}
                    </div>
                    {scErr && <div className="text-rose-300 font-mono text-[10.5px]">{scErr}</div>}
                    {cl && (
                      <video
                        controls
                        preload="metadata"
                        src={cl.synced_preview_url || cl.url}
                        className="w-full max-w-md max-h-44 rounded bg-black"
                      />
                    )}
                  </div>
                );
              })}
            </div>
          </details>
        </div>
      )}

      {/* Render Config & Actions */}
      <div className="glass-card-inner p-4 space-y-3.5 text-xs">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <div className="text-sm font-bold text-teal-300">Render Studio — 2-Step Single-Mode Export</div>
            <p className="text-xs text-zinc-400">
              Step 1 generates the scenes, then Step 2 stitches them into ONE chosen format (16:9 OR 9:16).
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-[11px] px-2.5 py-1 rounded-full bg-white/5 border border-white/10 text-zinc-300">
              {voiceSegments.length ? `Audio: Synced (${voiceSegments.length})` : "Audio: Pending"}
            </span>
            <span className="text-[11px] px-2.5 py-1 rounded-full bg-amber-500/15 border border-amber-500/35 text-amber-300">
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
              <label className="block text-[10px] uppercase font-bold text-zinc-400">1. Scene &amp; Render Engine</label>
              <button
                type="button"
                onClick={() => setStylePickerOpen(true)}
                className="text-[10.5px] font-bold text-blue-500 hover:underline"
              >
                Visual Style Picker
              </button>
            </div>
            <select
              id="renderEngineSelect"
              value={selectedEngine}
              onChange={(e) => setSelectedEngine(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs text-zinc-100"
            >
              <option value="hyperframes">hyperframes — HyperFrames HTML/CSS + GSAP ($0 Free)</option>
              <option value="explainer3d">explainer3d — Three.js 3D Studio (133 Styles · $0 WebGL)</option>
              <option value="explainroo">explainroo — Explainroo Studio ($0)</option>
              <option value="revideo">revideo — Revideo TypeScript Scene2D ($0 Free)</option>
              <option value="comfyui_wan22">comfyui_wan22 — Wan 2.2 AI Video (Local ComfyUI $0)</option>
              <option value="pixabay">pixabay — Pixabay Stock Clips</option>
              <option value="stock_bay">stock_bay — Stock Bay / Pexels Clips</option>
              <option value="gemini_veo">gemini_veo — Gemini / Vertex AI Veo</option>
              <option value="fal_ai">fal_ai — fal.ai (Veo 3 / Kling / Hailuo I2V)</option>
              <option value="inhouse_animated">inhouse_animated — Fast 2.5D CPU Animator ($0 Free)</option>
              <option value="manual">manual — Manual Video Clips (Upload Your Own MP4s)</option>
            </select>
          </div>
          <div className="md:col-span-3">
            <label className="block text-[10px] uppercase font-bold text-zinc-400 mb-1">2. Single Output Format</label>
            <select
              id="renderAspectSelect"
              value={selectedAspect}
              onChange={(e) => setSelectedAspect(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs text-teal-200 font-semibold"
            >
              <option value="16:9">16:9 YouTube Only</option>
              <option value="9:16">9:16 Reels / Shorts Only</option>
            </select>
          </div>
          <div className="md:col-span-3">
            <label className="block text-[10px] uppercase font-bold text-zinc-400 mb-1">3. Audio Track Mode</label>
            <select
              id="audioModeSelect"
              value={audioMode}
              onChange={(e) => setAudioMode(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs text-zinc-100"
            >
              <option value="narration">Narration TTS + BGM Mix</option>
              <option value="music_only">Music Only (No Forced Edge-TTS)</option>
              <option value="native_audio">Native Clip Audio (+ Optional BGM)</option>
            </select>
          </div>
          <div className="md:col-span-2 flex flex-wrap items-center gap-2.5 md:pt-4">
            <label className="flex items-center gap-1.5 text-zinc-200 cursor-pointer">
              <input
                type="checkbox"
                checked={masterAudio}
                onChange={(e) => setMasterAudio(e.target.checked)}
                className="accent-teal-400"
              />
              <span>-14 LUFS</span>
            </label>
            <label className="flex items-center gap-1.5 text-zinc-200 cursor-pointer">
              <input
                type="checkbox"
                checked={useBgm}
                onChange={(e) => setUseBgm(e.target.checked)}
                className="accent-teal-400"
              />
              <span>BGM</span>
            </label>
            <span className="text-[10px] text-zinc-400 truncate">{bgmBadge}</span>
          </div>
        </div>

        {/* I2V Reference & fal.ai Model Controls */}
        {["comfyui_wan22", "fal_ai"].includes(selectedEngine) && (
          <div id="i2vControlsBar" className="grid grid-cols-1 md:grid-cols-12 gap-2.5 items-center pt-2 border-t border-white/10">
            {selectedEngine === "fal_ai" && (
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
            )}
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

        {/* Explainer3D Three.js 133 Styles Bar */}
        {selectedEngine === "explainer3d" && (
          <div
            id="explainer3dControlsBar"
            className="grid grid-cols-1 md:grid-cols-12 gap-3 items-center pt-2 border-t border-white/10"
          >
            <div className="md:col-span-4">
              <label className="block text-[10px] uppercase font-bold text-teal-300 mb-1">Station Category</label>
              <select
                value={station3dFilter}
                onChange={(e) => setStation3dFilter(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs text-zinc-100"
              >
                <option value="all">All 133 Channel Styles</option>
                <option value="01-product-launch">01 · Product &amp; App Showcases</option>
                <option value="02-viral-shorts">02 · Viral Shorts &amp; Countdowns</option>
                <option value="03-ai-tech">03 · AI Workflows &amp; Tech Reviews</option>
                <option value="04-documentary">04 · Investigations &amp; True Crime</option>
                <option value="05-finance-maps">05 · Business, Money &amp; Maps</option>
                <option value="06-science-3d">06 · Science &amp; 3D Cutaways</option>
                <option value="07-courses-books">07 · Mindset &amp; Books</option>
                <option value="08-creative-brand">08 · Cinematic Essays</option>
              </select>
            </div>
            <div className="md:col-span-5">
              <label className="block text-[10px] uppercase font-bold text-teal-300 mb-1">
                Three.js Channel Style ({styles3d.length || 133} Presets)
              </label>
              <select
                id="renderExplainer3dStyle"
                value={explainer3dStyleId}
                onChange={(e) => setExplainer3dStyleId(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-teal-400/30 text-xs text-zinc-100"
              >
                {(station3dFilter === "all"
                  ? styles3d
                  : styles3d.filter((s) => s.station === station3dFilter)
                ).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.title}
                    {s.benchmark_handle ? ` — ${s.benchmark_handle}` : ""}
                  </option>
                ))}
              </select>
            </div>
            {(() => {
              const cur = styles3d.find((s) => s.id === explainer3dStyleId) || styles3d[0];
              if (!cur) return null;
              return (
                <div className="md:col-span-3 flex items-center gap-2">
                  {cur.card_url && (
                    <img src={cur.card_url} alt={cur.title} className="w-16 h-10 rounded object-cover border border-white/10 shrink-0" />
                  )}
                  <div className="min-w-0 text-[10.5px]">
                    <div className="font-bold text-white truncate">{cur.title}</div>
                    <div className="text-zinc-400 truncate">{cur.benchmark_handle || cur.station_title}</div>
                  </div>
                </div>
              );
            })()}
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

        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-white/10">
          <div className="flex flex-wrap items-center gap-2">
            <button
              id="btnGenerateClips"
              type="button"
              disabled={!plan || !scenes.length || busyTask.active}
              onClick={() => {
                if (selectedEngine === "manual") clipsInputRef.current?.click();
                else requestRenderConfirm("clips", () => void generateAllClips(false));
              }}
              className="px-4 py-2 rounded-lg bg-sky-400 text-zinc-950 font-extrabold text-xs hover:bg-sky-300"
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
                className="px-3.5 py-2 rounded-lg bg-emerald-500/20 border border-emerald-400/50 text-emerald-200 font-bold text-xs"
              >
                Generate Remaining ({remainingCount})
              </button>
            )}
            <button
              id="btnRenderFinal"
              type="button"
              disabled={busyTask.active || (selectedEngine === "explainroo" ? !plan : !scenesGenerated)}
              onClick={() => requestRenderConfirm("stitch", () => void stitchFinalVideo())}
              className="px-5 py-2 rounded-lg bg-teal-400 text-zinc-950 font-extrabold text-xs hover:bg-teal-300"
            >
              {selectedEngine === "explainroo"
                ? `2. Render Explainroo ${selectedAspect} Video`
                : `2. Stitch & Export ${selectedAspect} Video`}
            </button>
            <button
              type="button"
              disabled={!plan || selectedEngine === "manual" || busyTask.active}
              onClick={() => requestRenderConfirm("compare", () => void compare3Engines())}
              className="px-3.5 py-2 rounded-lg bg-violet-500/20 border border-violet-400/50 text-violet-200 font-bold text-xs"
            >
              Compare 3 Engines
            </button>
            {busyTask.active && (
              <button
                id="btnStopStudioRender"
                type="button"
                onClick={() => void stopActiveStudioTask()}
                className="px-3.5 py-2 rounded-lg bg-rose-500/20 hover:bg-rose-500/35 border border-rose-400/50 text-rose-200 font-bold text-xs"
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
              className="px-3 py-2 rounded-lg bg-white/10 hover:bg-white/15 text-zinc-100 font-semibold text-xs"
            >
              Upload BGM
            </button>
          </div>
        </div>
        <div className="text-xs text-teal-300">{statusText}</div>
        <StylePickerModal open={stylePickerOpen} onClose={() => setStylePickerOpen(false)} />
      </div>

      {/* Manual Upload Panel */}
      <div
        className={`glass-card-inner p-3 text-xs flex flex-wrap items-center justify-between gap-2 border ${
          selectedEngine === "manual" ? "border-teal-400/55 bg-teal-500/[0.06]" : "border-white/10"
        }`}
      >
        <div>
          <div className="font-semibold text-zinc-200">Manual Video Clips Upload</div>
          <div className="text-[11px] text-zinc-400">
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
          className="px-3.5 py-1.5 rounded-lg bg-teal-400/20 hover:bg-teal-400/30 border border-teal-400/40 text-teal-200 text-xs font-semibold"
        >
          ⬆ Upload Custom Clips &amp; Unlock Step 2
        </button>
      </div>

      {/* Rendered Output Card */}
      {renderOutput && renderOutput.url && (
        <div className="glass-card-inner p-3 space-y-2.5 max-w-2xl border border-teal-500/30">
          <div className="text-xs text-emerald-300">{renderOutput.badge}</div>
          <div className="flex items-center justify-between gap-2">
            <div className="text-xs font-bold text-teal-300">{renderOutput.label}</div>
            <a
              href={renderOutput.url}
              download
              className="px-3 py-1 rounded bg-emerald-400 text-zinc-950 font-bold text-[11px]"
            >
              ⬇ Download MP4
            </a>
          </div>
          <video controls className="w-full max-h-[420px] rounded bg-black" src={renderOutput.url} />
          <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-white/[0.08]">
            <button
              id="btnMoveToCriticUnderVideo"
              type="button"
              onClick={() => moveRenderedVideoToCritic(renderOutput.url, plan?.slug || "", "create")}
              className="px-3.5 py-2 rounded-lg bg-amber-400 hover:bg-amber-300 text-zinc-950 font-extrabold text-xs"
            >
              Move to Critic Audit &amp; Fix It →
            </button>
            <button
              type="button"
              onClick={() => showView("8", "create")}
              className="px-3 py-2 rounded-lg bg-white/10 hover:bg-white/15 border border-white/10 text-zinc-100 font-semibold text-xs"
            >
              Packaging &amp; Export Pack →
            </button>
          </div>
          <VideoReviewStrip review={renderOutput.review} />
        </div>
      )}

      {/* 3-Engine Comparison */}
      {engineRenders.length > 0 && (
        <div className="glass-card-inner p-4 space-y-3">
          <div className="text-xs font-extrabold uppercase tracking-wider text-violet-300">Engine Look Comparison</div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {engineRenders.map((it, i) => (
              <div key={i} className="p-3 rounded-xl bg-[#09090b] border border-white/10 space-y-2">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <strong className="text-violet-200">{it.engine}</strong>
                  <span className="mono text-[10px] text-zinc-400">{it.aspectRatio}</span>
                </div>
                <video controls preload="metadata" src={it.url} className="w-full max-h-48 rounded bg-black" />
                <div className="flex items-center gap-2">
                  <a
                    href={it.url}
                    download
                    className="flex-1 text-center py-1 rounded bg-white/10 hover:bg-white/15 text-zinc-200 text-[11px] font-semibold"
                  >
                    ⬇ Download MP4
                  </a>
                  <button
                    type="button"
                    onClick={() => void discardVideoProject(plan?.slug || "", it.url, it.engine)}
                    className="px-2.5 py-1 rounded bg-rose-500/15 text-rose-300 text-[11px]"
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
