import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Download, FileAudio, FileVideo, Trash2, Upload } from "lucide-react";
import { apiDelete, apiGet, apiPost, apiUpload } from "../api/client";
import { useStudio } from "../context/StudioContext";

interface ToolOutputItem {
  kind: "convert" | "caption" | "voice";
  label: string;
  folder: string;
  filename: string;
  url: string;
  size_mb: number;
  created_at: string;
  meta?: Record<string, any>;
}

export const ToolsPage: React.FC = () => {
  const {
    showToast,
    log,
    ratioConverterHandoff,
    setRatioConverterHandoff,
    setSelectedAspect,
    setSelectedEngine,
    setSelectedVoice,
    setTopicDraft,
    setSimpleHandoff,
    setSelectedJobId,
    loadJobs,
    showView,
    toolsCapRes: capRes,
    setToolsCapRes: setCapRes,
    toolsArRes: arRes,
    setToolsArRes: setArRes,
    toolsTtsRes: ttsRes,
    setToolsTtsRes: setTtsRes,
    toolsTtsText: ttsText,
    setToolsTtsText: setTtsText,
    toolsTtsVoice: ttsVoice,
    setToolsTtsVoice: setTtsVoice,
  } = useStudio();

  // Auto-Captioner
  const capFileRef = useRef<HTMLInputElement>(null);
  const [capFileName, setCapFileName] = useState("");
  const [capStyle, setCapStyle] = useState("Obsidian");
  const [capLang, setCapLang] = useState("English");
  const [capBusy, setCapBusy] = useState(false);

  // Ratio Converter
  const arFileRef = useRef<HTMLInputElement>(null);
  const [arFileName, setArFileName] = useState("");
  const [arTarget, setArTarget] = useState("9:16");
  const [arFit, setArFit] = useState("blur_bg");
  const [arBusy, setArBusy] = useState(false);
  const [rebuildBusy, setRebuildBusy] = useState(false);

  // AI Voice (TTS)
  const [ttsRate, setTtsRate] = useState("-4%");
  const [ttsPitch, setTtsPitch] = useState("-2Hz");
  const [ttsLexicon, setTtsLexicon] = useState(true);
  const [ttsBusy, setTtsBusy] = useState(false);

  // Saved tool outputs shown directly on this page
  const [outputs, setOutputs] = useState<ToolOutputItem[]>([]);
  const [recentByTool, setRecentByTool] = useState<{
    caption: ToolOutputItem[];
    convert: ToolOutputItem[];
    voice: ToolOutputItem[];
  }>({ caption: [], convert: [], voice: [] });
  const [outputFilter, setOutputFilter] = useState<"all" | "convert" | "caption" | "voice">("all");

  const applySavedCaptionItem = (it: ToolOutputItem) => {
    const m = it.meta || {};
    setCapRes({
      video_url: it.url,
      duration: m.duration ?? 0,
      style: m.style || "Obsidian",
      message: m.source_name ? `Last saved: ${m.source_name}` : `Last saved: ${it.filename}`,
    });
    if (m.style) setCapStyle(m.style);
    if (m.language) setCapLang(m.language);
  };

  const applySavedConvertItem = (it: ToolOutputItem) => {
    const m = it.meta || {};
    setArRes({
      video_url: it.url,
      duration: m.duration ?? 0,
      target_ar: m.target_ar || "9:16",
      fit_mode: m.fit_mode || "blur_bg",
      message: m.source_title ? `Last saved: ${m.source_title} (${m.target_ar || ""})` : `Last saved: ${it.filename}`,
    });
    if (m.target_ar && ["9:16", "16:9", "1:1"].includes(m.target_ar)) setArTarget(m.target_ar);
    if (m.fit_mode) setArFit(m.fit_mode);
  };

  const applySavedVoiceItem = (it: ToolOutputItem) => {
    const m = it.meta || {};
    setTtsRes({
      audio_url: it.url,
      duration: m.duration ?? 0,
      voice: m.voice || ttsVoice,
      message: `Last saved: ${m.voice || it.filename} (${m.duration ?? 0}s)`,
    });
    if (m.voice) setTtsVoice(m.voice);
    if (m.rate) setTtsRate(m.rate);
    if (m.pitch) setTtsPitch(m.pitch);
    if (m.text_preview && !ttsText.trim()) setTtsText(m.text_preview);
  };

  const loadOutputs = useCallback(async (autoRestore = false) => {
    try {
      const res = await apiGet<{
        items: ToolOutputItem[];
        recent_by_tool?: { caption?: ToolOutputItem[]; convert?: ToolOutputItem[]; voice?: ToolOutputItem[] };
      }>("/api/tools/outputs");
      setOutputs(res.items || []);
      const rbt = {
        caption: (res.recent_by_tool?.caption || []).slice(0, 3),
        convert: (res.recent_by_tool?.convert || []).slice(0, 3),
        voice: (res.recent_by_tool?.voice || []).slice(0, 3),
      };
      setRecentByTool(rbt);
      if (autoRestore) {
        if (!capRes && rbt.caption[0]) applySavedCaptionItem(rbt.caption[0]);
        if (!arRes && rbt.convert[0]) applySavedConvertItem(rbt.convert[0]);
        if (!ttsRes && rbt.voice[0]) applySavedVoiceItem(rbt.voice[0]);
      }
    } catch {}
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [capRes, arRes, ttsRes]);

  useEffect(() => {
    void loadOutputs(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!ratioConverterHandoff) return;
    if (["9:16", "16:9", "1:1"].includes(ratioConverterHandoff.targetAr)) {
      setArTarget(ratioConverterHandoff.targetAr);
    }
    setArRes(null);
  }, [ratioConverterHandoff]);

  const filteredOutputs = useMemo(
    () => outputs.filter((it) => outputFilter === "all" || it.kind === outputFilter),
    [outputs, outputFilter]
  );

  const runCaption = async () => {
    const f = capFileRef.current?.files?.[0];
    if (!f) return showToast("Click 'Choose File for Captions' to select a video first.", "warning");
    setCapBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", f);
      fd.append("style", capStyle);
      fd.append("language", capLang);
      const res = await apiUpload<any>("/api/tools/caption", fd);
      setCapRes(res);
      log(res.message);
      showToast(res.message || "Captions added to your video!", "success");
      await loadOutputs();
    } catch (e: any) {
      showToast(e?.message || "Captioning failed", "error");
    } finally {
      setCapBusy(false);
    }
  };

  const runRatio = async () => {
    const f = arFileRef.current?.files?.[0];
    if (!f && !(ratioConverterHandoff?.sourceUrl || ratioConverterHandoff?.sourceSlug)) {
      return showToast("Click 'Choose File to Convert' to select a video first.", "warning");
    }
    setArBusy(true);
    try {
      let res: any;
      if (f) {
        const fd = new FormData();
        fd.append("file", f);
        fd.append("target_ar", arTarget);
        fd.append("fit_mode", arFit);
        res = await apiUpload<any>("/api/tools/convert", fd);
      } else if (ratioConverterHandoff) {
        res = await apiPost<any>("/api/tools/convert-source", {
          source_url: ratioConverterHandoff.sourceUrl || "",
          source_slug: ratioConverterHandoff.sourceSlug || "",
          title: ratioConverterHandoff.title || "",
          target_ar: arTarget,
          fit_mode: arFit,
        });
      }
      setArRes(res);
      log(res.message);
      showToast(res.message, "success");
      await loadOutputs();
    } catch (e: any) {
      showToast(e?.message || "Ratio conversion failed", "error");
    } finally {
      setArBusy(false);
    }
  };

  const rebuildNativeShort = async () => {
    const f = arFileRef.current?.files?.[0];
    if (!f && !ratioConverterHandoff) {
      return showToast("Choose a video file or pick a YouTube template first to rebuild natively.", "warning");
    }
    setRebuildBusy(true);
    try {
      let res: any;
      if (f) {
        const fd = new FormData();
        fd.append("file", f);
        fd.append("target_ar", arTarget === "16:9" ? "16:9" : "9:16");
        fd.append("engine", ratioConverterHandoff?.engine || "hyperframes");
        fd.append("voice", ratioConverterHandoff?.voice || "en-US-AndrewNeural");
        res = await apiUpload<any>("/api/tools/rebuild-upload", fd);
      } else if (ratioConverterHandoff) {
        res = await apiPost<any>("/api/tools/rebuild-ratio", {
          source_slug: ratioConverterHandoff.sourceSlug || "",
          youtube_url: ratioConverterHandoff.youtubeUrl || "",
          title: ratioConverterHandoff.topic || ratioConverterHandoff.title || "",
          target_ar: arTarget === "16:9" ? "16:9" : "9:16",
          engine: ratioConverterHandoff.engine || "hyperframes",
          voice: ratioConverterHandoff.voice || "en-US-AndrewNeural",
          thumbnail_url: ratioConverterHandoff.thumbnailUrl || "",
        });
      }
      if (res?.job?.id) {
        setSelectedJobId(res.job.id);
        await loadJobs();
        showView("jobs");
      }
      log(res?.message || "Queued native rebuild");
      showToast(res?.message || "Queued native rebuild + matching thumbnail!", "success");
    } catch (e: any) {
      showToast(e?.message || "Native rebuild failed", "error");
    } finally {
      setRebuildBusy(false);
    }
  };

  const regenerateInTargetRatio = () => {
    if (!ratioConverterHandoff) return;
    const target = ["9:16", "16:9"].includes(arTarget) ? arTarget : "9:16";
    const eng = ratioConverterHandoff.engine || "hyperframes";
    if (eng === "explainroo") {
      setSimpleHandoff({
        topic: ratioConverterHandoff.topic || ratioConverterHandoff.title,
        engine: "explainroo",
        aspectRatio: target,
        voice: ratioConverterHandoff.voice,
      });
      showView("simple");
      showToast(`Loaded "${ratioConverterHandoff.title}" into Instant Video (${target}).`, "success");
      return;
    }
    setSelectedEngine(eng);
    setSelectedAspect(target);
    if (ratioConverterHandoff.voice) setSelectedVoice(ratioConverterHandoff.voice);
    if (ratioConverterHandoff.topic || ratioConverterHandoff.title) {
      setTopicDraft(ratioConverterHandoff.topic || ratioConverterHandoff.title);
    }
    showView("3", "create");
    showToast(`Configured Studio Pro to generate "${ratioConverterHandoff.title}" in ${target}.`, "success");
  };

  const runTts = async () => {
    if (!ttsText.trim()) return showToast("Enter script text first to generate voiceover.", "warning");
    setTtsBusy(true);
    try {
      const res = await apiPost<any>("/api/tools/tts", {
        text: ttsText.trim(),
        voice: ttsVoice,
        rate: ttsRate,
        pitch: ttsPitch,
        use_lexicon: ttsLexicon,
      });
      setTtsRes(res);
      log(res.message);
      showToast(res.message || "AI Voiceover ready!", "success");
      await loadOutputs();
    } catch (e: any) {
      showToast(e?.message || "TTS generation failed", "error");
    } finally {
      setTtsBusy(false);
    }
  };

  const deleteOutput = async (item: ToolOutputItem) => {
    try {
      await apiDelete(`/api/tools/outputs?kind=${encodeURIComponent(item.kind)}&filename=${encodeURIComponent(item.filename)}`);
      showToast(`Removed ${item.filename}.`, "info");
      await loadOutputs();
    } catch (e: any) {
      showToast(e?.message || "Delete failed", "error");
    }
  };

  return (
    <div id="view-tools" className="view space-y-5 text-xs pb-8">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* 1. Auto-Captioner */}
        <div className="rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#0d1118] p-4 shadow-xs flex flex-col justify-between space-y-3">
          <div className="space-y-3">
            <div>
              <div className="text-xs font-extrabold text-blue-700 dark:text-sky-300 uppercase tracking-wider">
                1. Auto-Captioner
              </div>
              <div className="text-[11px] text-slate-600 dark:text-zinc-400">
                Burn word-highlighted subtitles directly onto your video
              </div>
            </div>

            <div>
              <input
                ref={capFileRef}
                id="captionFileInput"
                type="file"
                accept="video/*"
                className="hidden"
                onChange={(e) => setCapFileName(e.target.files?.[0]?.name || "")}
              />
              <button
                type="button"
                id="btnChooseCaptionFile"
                onClick={() => capFileRef.current?.click()}
                className="w-full rounded-xl border-2 border-dashed border-blue-300 dark:border-sky-500/40 bg-blue-50/70 dark:bg-sky-950/20 hover:bg-blue-100/80 dark:hover:bg-sky-950/35 px-3 py-3 text-left transition flex items-center gap-2.5"
              >
                <span className="w-8 h-8 rounded-lg bg-blue-600 text-white flex items-center justify-center shrink-0">
                  <Upload className="w-4 h-4" />
                </span>
                <div className="min-w-0">
                  <div className="font-bold text-slate-900 dark:text-white text-xs">
                    Choose File for Captions
                  </div>
                  <div className="text-[11px] text-slate-600 dark:text-slate-300 truncate">
                    {capFileName || "Browse MP4 / MOV / WebM from your device"}
                  </div>
                </div>
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-[11px] font-semibold text-slate-700 dark:text-zinc-400 mb-1">Caption Style</label>
                <select
                  value={capStyle}
                  onChange={(e) => setCapStyle(e.target.value)}
                  className="w-full px-2.5 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-slate-900 dark:text-white"
                >
                  <option value="Obsidian">Obsidian Cyan</option>
                  <option value="Hormozi">Hormozi Bold</option>
                  <option value="Podcast">Podcast Clean</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-700 dark:text-zinc-400 mb-1">Language</label>
                <select
                  value={capLang}
                  onChange={(e) => setCapLang(e.target.value)}
                  className="w-full px-2.5 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-slate-900 dark:text-white"
                >
                  <option value="English">English</option>
                  <option value="auto">Auto-Detect</option>
                  <option value="Hindi">Hindi</option>
                </select>
              </div>
            </div>
          </div>

          <div className="space-y-2.5 pt-1">
            <button
              type="button"
              disabled={capBusy}
              onClick={() => void runCaption()}
              className="w-full py-2.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-bold transition"
            >
              {capBusy ? "Burning Captions..." : "Burn Auto-Captions"}
            </button>
            {recentByTool.caption.length > 0 && (
              <div className="space-y-1">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500 dark:text-zinc-400">
                  Last {recentByTool.caption.length} Saved Captions
                </div>
                <div className="flex flex-wrap gap-1">
                  {recentByTool.caption.map((it) => (
                    <button
                      key={it.filename}
                      type="button"
                      onClick={() => applySavedCaptionItem(it)}
                      className={`px-2 py-0.5 rounded border text-[10px] truncate max-w-[140px] ${
                        capRes?.video_url === it.url
                          ? "bg-blue-600 border-blue-700 text-white font-bold"
                          : "bg-slate-50 dark:bg-[#09090b] border-slate-200 dark:border-white/10 text-slate-700 dark:text-zinc-300"
                      }`}
                    >
                      {it.meta?.source_name || it.filename}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {capRes && (
              <div className="rounded-xl border border-emerald-300 dark:border-emerald-500/35 bg-emerald-50/60 dark:bg-[#090b10] p-2.5 space-y-2">
                <div className="text-emerald-700 dark:text-emerald-300 font-bold text-[11px]">
                  ✓ {capRes.message} ({capRes.duration}s)
                </div>
                <div className="rounded-lg overflow-hidden bg-black">
                  <video controls className="w-full max-h-44" src={capRes.video_url} />
                </div>
                <a
                  href={capRes.video_url}
                  download
                  className="block text-center py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold"
                >
                  ⬇ Download Captioned MP4
                </a>
              </div>
            )}
          </div>
        </div>

        {/* 2. Ratio Converter */}
        <div
          id="ratioConverterCard"
          className={`rounded-2xl border bg-white dark:bg-[#0d1118] p-4 shadow-xs flex flex-col justify-between space-y-3 ${
            ratioConverterHandoff ? "ring-2 ring-blue-500 border-blue-500" : "border-slate-200 dark:border-white/10"
          }`}
        >
          <div className="space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="text-xs font-extrabold text-violet-700 dark:text-fuchsia-300 uppercase tracking-wider">
                  2. Ratio Converter
                </div>
                <div className="text-[11px] text-slate-600 dark:text-zinc-400">
                  Reframe video cleanly for YouTube, Reels/Shorts, or Square
                </div>
              </div>
              {ratioConverterHandoff && (
                <button
                  type="button"
                  onClick={() => setRatioConverterHandoff(null)}
                  className="text-[10.5px] px-2 py-0.5 rounded border border-slate-300 dark:border-white/10 text-slate-700 dark:text-zinc-400 hover:bg-slate-100"
                >
                  Clear Source
                </button>
              )}
            </div>

            {ratioConverterHandoff && (
              <div
                data-testid="ratioConverterHandoffBanner"
                className="rounded-lg border border-blue-200 dark:border-blue-500/35 bg-blue-50 dark:bg-blue-950/30 p-2.5 space-y-1"
              >
                <div className="flex items-center justify-between gap-2 text-[11px]">
                  <span className="font-bold text-blue-900 dark:text-blue-200 truncate">
                    Selected: {ratioConverterHandoff.title}
                  </span>
                  <span className="mono font-bold text-blue-700 dark:text-blue-300 shrink-0">
                    {ratioConverterHandoff.currentAr} → {arTarget}
                  </span>
                </div>
                <div className="text-[10.5px] text-slate-700 dark:text-slate-300">
                  Ready to convert directly, or generate a native {arTarget} version.
                </div>
              </div>
            )}

            <div>
              <input
                ref={arFileRef}
                id="ratioFileInput"
                type="file"
                accept="video/*"
                className="hidden"
                onChange={(e) => setArFileName(e.target.files?.[0]?.name || "")}
              />
              <button
                type="button"
                id="btnChooseConvertFile"
                onClick={() => arFileRef.current?.click()}
                className="w-full rounded-xl border-2 border-dashed border-violet-300 dark:border-fuchsia-500/40 bg-violet-50/70 dark:bg-fuchsia-950/20 hover:bg-violet-100/80 dark:hover:bg-fuchsia-950/35 px-3 py-3 text-left transition flex items-center gap-2.5"
              >
                <span className="w-8 h-8 rounded-lg bg-violet-600 text-white flex items-center justify-center shrink-0">
                  <Upload className="w-4 h-4" />
                </span>
                <div className="min-w-0">
                  <div className="font-bold text-slate-900 dark:text-white text-xs">
                    {ratioConverterHandoff ? "Choose Different File (Optional)" : "Choose File to Convert"}
                  </div>
                  <div className="text-[11px] text-slate-600 dark:text-slate-300 truncate">
                    {arFileName ||
                      (ratioConverterHandoff ? `Using loaded template video` : "Browse MP4 / MOV / WebM from your device")}
                  </div>
                </div>
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-[11px] font-semibold text-slate-700 dark:text-zinc-400 mb-1">Target Ratio</label>
                <select
                  id="ratioConverterTargetSelect"
                  value={arTarget}
                  onChange={(e) => setArTarget(e.target.value)}
                  className="w-full px-2.5 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-slate-900 dark:text-white font-semibold"
                >
                  <option value="9:16">9:16 (Reels/Shorts)</option>
                  <option value="16:9">16:9 (YouTube)</option>
                  <option value="1:1">1:1 (Square)</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-700 dark:text-zinc-400 mb-1">Framing Mode</label>
                <select
                  value={arFit}
                  onChange={(e) => setArFit(e.target.value)}
                  className="w-full px-2.5 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-slate-900 dark:text-white"
                >
                  <option value="blur_bg">Blurred Backdrop</option>
                  <option value="pad_obsidian">Obsidian Letterbox</option>
                  <option value="crop_fill">Center Crop Fill</option>
                </select>
              </div>
            </div>
          </div>

          <div className="space-y-2 pt-1">
            <button
              id="btnRebuildNativeShort"
              type="button"
              disabled={rebuildBusy || arBusy}
              onClick={() => void rebuildNativeShort()}
              className="w-full py-2.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-extrabold transition shadow-xs"
            >
              {rebuildBusy
                ? "Analyzing & Rebuilding..."
                : arTarget === "16:9"
                ? "Rebuild Native 16:9 Video + Thumbnail →"
                : "Rebuild Native 9:16 Short + Thumbnail →"}
            </button>
            <div className="text-[10.5px] text-slate-600 dark:text-slate-300 leading-snug">
              Rebuilds the exact same topic, script &amp; thumbnail natively for {arTarget} (no blurred bars).
            </div>
            <button
              id="btnConvertRatio"
              type="button"
              disabled={arBusy || rebuildBusy}
              onClick={() => void runRatio()}
              className="w-full py-2 rounded-lg border border-slate-300 dark:border-white/15 bg-white dark:bg-slate-800 text-slate-800 dark:text-white font-semibold hover:bg-slate-100 dark:hover:bg-slate-700 transition"
            >
              {arBusy ? "Reframing..." : `Quick Crop / Blur Reframe (${arTarget})`}
            </button>
            {recentByTool.convert.length > 0 && (
              <div className="space-y-1">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500 dark:text-zinc-400">
                  Last {recentByTool.convert.length} Converted
                </div>
                <div className="flex flex-wrap gap-1">
                  {recentByTool.convert.map((it) => (
                    <button
                      key={it.filename}
                      type="button"
                      onClick={() => applySavedConvertItem(it)}
                      className={`px-2 py-0.5 rounded border text-[10px] truncate max-w-[140px] ${
                        arRes?.video_url === it.url
                          ? "bg-violet-600 border-violet-700 text-white font-bold"
                          : "bg-slate-50 dark:bg-[#09090b] border-slate-200 dark:border-white/10 text-slate-700 dark:text-zinc-300"
                      }`}
                    >
                      {it.meta?.source_title || it.filename}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {ratioConverterHandoff && (
              <button
                id="btnRegenerateTargetRatio"
                type="button"
                onClick={regenerateInTargetRatio}
                className="w-full py-1.5 rounded-lg border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-slate-900 text-slate-700 dark:text-slate-300 font-medium hover:bg-slate-100 dark:hover:bg-slate-800 text-[11px]"
              >
                Edit Script in Studio Pro ({arTarget}) →
              </button>
            )}
            {arRes && (
              <div className="rounded-xl border border-emerald-300 dark:border-emerald-500/35 bg-emerald-50/60 dark:bg-[#090b10] p-2.5 space-y-2">
                <div className="text-emerald-700 dark:text-emerald-300 font-bold text-[11px]">✓ {arRes.message}</div>
                <div className="rounded-lg overflow-hidden bg-black">
                  <video controls className="w-full max-h-44" src={arRes.video_url} />
                </div>
                <a
                  href={arRes.video_url}
                  download
                  className="block text-center py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold"
                >
                  ⬇ Download Converted MP4
                </a>
              </div>
            )}
          </div>
        </div>

        {/* 3. AI Voice Studio */}
        <div className="rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#0d1118] p-4 shadow-xs flex flex-col justify-between space-y-3">
          <div className="space-y-3">
            <div>
              <div className="text-xs font-extrabold text-amber-700 dark:text-amber-300 uppercase tracking-wider">
                3. AI Voice (TTS)
              </div>
              <div className="text-[11px] text-slate-600 dark:text-zinc-400">
                Generate studio voiceover audio using Edge-TTS or Gemini voices
              </div>
            </div>
            <textarea
              rows={3}
              value={ttsText}
              onChange={(e) => setTtsText(e.target.value)}
              placeholder="Paste narration script to generate voiceover..."
              className="w-full p-2.5 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-xs text-slate-900 dark:text-zinc-100"
            />
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 dark:text-zinc-400 mb-1">Voice Profile</label>
              <select
                value={ttsVoice}
                onChange={(e) => setTtsVoice(e.target.value)}
                className="w-full px-2.5 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-slate-900 dark:text-white"
              >
                <option value="en-US-AndrewNeural">Andrew (US Male • Tech Narrator, Free)</option>
                <option value="en-US-GuyNeural">Guy (US Male • Broadcast Clear, Free)</option>
                <option value="en-US-BrianNeural">Brian (US Male • Conversational, Free)</option>
                <option value="en-US-AriaNeural">Aria (US Female • Crisp Explainer, Free)</option>
                <option value="en-GB-RyanNeural">Ryan (UK Male • Documentary, Free)</option>
                <option value="en-IN-PrabhatNeural">Prabhat (IN Male • Tech Educator, Free)</option>
                <option value="gemini:Kore">Kore (Gemini AI • Balanced Studio)</option>
                <option value="gemini:Charon">Charon (Gemini AI • Deep Authoritative)</option>
                <option value="gemini:Puck">Puck (Gemini AI • Upbeat Explainer)</option>
                <option value="gemini:Aoede">Aoede (Gemini AI • Warm Female)</option>
              </select>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <select
                value={ttsRate}
                onChange={(e) => setTtsRate(e.target.value)}
                className="px-2 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-slate-900 dark:text-white"
              >
                <option value="-10%">-10% Slower</option>
                <option value="-4%">-4% Natural</option>
                <option value="+0%">+0% Standard</option>
                <option value="+8%">+8% Brisk</option>
              </select>
              <select
                value={ttsPitch}
                onChange={(e) => setTtsPitch(e.target.value)}
                className="px-2 py-2 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-slate-900 dark:text-white"
              >
                <option value="-2Hz">-2Hz Warm</option>
                <option value="+0Hz">0Hz Neutral</option>
                <option value="+2Hz">+2Hz Bright</option>
              </select>
            </div>
            <label className="flex items-center gap-2 text-[11px] text-slate-700 dark:text-zinc-300 cursor-pointer">
              <input
                type="checkbox"
                checked={ttsLexicon}
                onChange={(e) => setTtsLexicon(e.target.checked)}
                className="accent-amber-600"
              />
              Apply CraftStudio pronunciation lexicon
            </label>
          </div>

          <div className="space-y-2.5 pt-1">
            <button
              type="button"
              disabled={ttsBusy}
              onClick={() => void runTts()}
              className="w-full py-2.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white font-bold transition"
            >
              {ttsBusy ? "Synthesizing..." : "Generate AI Voiceover"}
            </button>
            {recentByTool.voice.length > 0 && (
              <div className="space-y-1">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500 dark:text-zinc-400">
                  Last {recentByTool.voice.length} Voiceovers
                </div>
                <div className="flex flex-wrap gap-1">
                  {recentByTool.voice.map((it) => (
                    <button
                      key={it.filename}
                      type="button"
                      onClick={() => {
                        if (it.meta?.text_preview) setTtsText(it.meta.text_preview);
                        applySavedVoiceItem(it);
                      }}
                      className={`px-2 py-0.5 rounded border text-[10px] truncate max-w-[140px] ${
                        ttsRes?.audio_url === it.url
                          ? "bg-amber-600 border-amber-700 text-white font-bold"
                          : "bg-slate-50 dark:bg-[#09090b] border-slate-200 dark:border-white/10 text-slate-700 dark:text-zinc-300"
                      }`}
                    >
                      {it.meta?.voice || it.filename}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {ttsRes && (
              <div className="rounded-xl border border-emerald-300 dark:border-emerald-500/35 bg-emerald-50/60 dark:bg-[#090b10] p-2.5 space-y-2">
                <div className="text-emerald-700 dark:text-emerald-300 font-bold text-[11px]">✓ {ttsRes.message}</div>
                <audio controls className="w-full" src={ttsRes.audio_url} />
                <a
                  href={ttsRes.audio_url}
                  download
                  className="block text-center py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold"
                >
                  ⬇ Download Voiceover
                </a>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Saved Outputs Gallery directly inside Media Tools */}
      <div
        id="toolsOutputsGallery"
        className="rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#0d1118] p-4 shadow-xs space-y-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 dark:border-white/10 pb-2.5">
          <div>
            <h3 className="text-sm font-extrabold text-slate-900 dark:text-white">
              Recent Media Outputs ({outputs.length})
            </h3>
            <p className="text-[11px] text-slate-600 dark:text-slate-300">
              All your captioned videos, converted aspect ratios, and AI voiceovers appear right here for instant playback &amp; download.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {(
              [
                ["all", "All"],
                ["convert", "Converted Videos"],
                ["caption", "Captioned Videos"],
                ["voice", "AI Voiceovers"],
              ] as const
            ).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                onClick={() => setOutputFilter(k)}
                className={`px-2.5 py-1 rounded-lg border text-[11px] font-semibold ${
                  outputFilter === k
                    ? "bg-blue-600 border-blue-700 text-white"
                    : "bg-slate-50 dark:bg-[#09090b] border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300"
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>

        {!filteredOutputs.length ? (
          <div className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
            No {outputFilter === "all" ? "media outputs" : outputFilter} generated yet — choose a file or script above to create one!
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {filteredOutputs.map((it) => (
              <div
                key={`${it.kind}-${it.filename}`}
                className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#09090b] p-3 space-y-2 flex flex-col justify-between"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    {it.kind === "voice" ? (
                      <FileAudio className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0" />
                    ) : (
                      <FileVideo className="w-4 h-4 text-blue-600 dark:text-sky-400 shrink-0" />
                    )}
                    <div className="min-w-0">
                      <div className="font-bold text-slate-900 dark:text-white truncate">{it.label}</div>
                      <div className="text-[10.5px] text-slate-500 dark:text-slate-400 truncate">
                        {it.filename} · {it.size_mb} MB
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => void deleteOutput(it)}
                    className="p-1 rounded text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-500/15"
                    title="Delete output"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>

                {it.kind === "voice" ? (
                  <audio controls preload="metadata" className="w-full" src={it.url} />
                ) : (
                  <div className="rounded-lg overflow-hidden bg-black">
                    <video controls preload="metadata" className="w-full max-h-44" src={it.url} />
                  </div>
                )}

                <a
                  href={it.url}
                  download={it.filename}
                  className="inline-flex items-center justify-center gap-1.5 w-full py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-bold text-[11px]"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Download</span>
                </a>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
