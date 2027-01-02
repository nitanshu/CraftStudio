import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  Mic,
  Pause,
  Play,
  Sparkles,
  Square,
  Trash2,
  Upload,
  Video,
  VideoOff,
} from "lucide-react";
import { apiPost, apiUpload } from "../../api/client";
import {
  FacecamControlsBar,
  FacecamEnlargeModal,
  FacecamStreamVideo,
} from "../../components/common/FacecamStudioControls";
import { useStudio } from "../../context/StudioContext";
import {
  type FacecamBgMode,
  type FacecamPosition,
  type FacecamShape,
  useFacecamProcessor,
} from "../../hooks/useFacecamProcessor";
import type { ScriptPlan, VoiceSegment } from "../../types/studio";

type SpokenLang = "auto" | "hi" | "en";
type VisualLang = "en" | "match";
type WhisperModel = "base" | "small";

interface PodcastResult {
  ok: boolean;
  slug: string;
  plan: ScriptPlan;
  segments: VoiceSegment[];
  transcript: string;
  silence_trimmed: boolean;
  raw_duration: number;
  clean_duration: number;
  whisper_model: string;
  grouping_provider: string;
  spoken_language: string;
  visual_language: string;
}

function fmtTime(sec: number): string {
  const s = Math.max(0, Number.isFinite(sec) ? sec : 0);
  const mm = Math.floor(s / 60);
  const ss = Math.floor(s % 60);
  return `${String(mm).padStart(2, "0")}:${String(ss).padStart(2, "0")}`;
}

function pickAudioMime(): string {
  if (typeof MediaRecorder === "undefined" || typeof MediaRecorder.isTypeSupported !== "function") return "";
  for (const c of ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"]) {
    if (MediaRecorder.isTypeSupported(c)) return c;
  }
  return "";
}

function pickVideoMime(): string {
  if (typeof MediaRecorder === "undefined" || typeof MediaRecorder.isTypeSupported !== "function") return "";
  for (const c of ["video/webm;codecs=vp8,opus", "video/webm;codecs=vp9,opus", "video/webm", "video/mp4"]) {
    if (MediaRecorder.isTypeSupported(c)) return c;
  }
  return "";
}

function extForMime(mime: string): string {
  const low = (mime || "").toLowerCase();
  if (low.includes("mp4") || low.includes("m4a")) return low.startsWith("video/") ? ".mp4" : ".m4a";
  if (low.includes("ogg")) return ".ogg";
  if (low.includes("wav")) return ".wav";
  if (low.includes("mpeg") || low.includes("mp3")) return ".mp3";
  return ".webm";
}

export const PodcastFirstPanel: React.FC = () => {
  const {
    plan,
    setPlan,
    topicDraft,
    setTopicDraft,
    selectedEngine,
    setSelectedEngine,
    selectedAspect,
    setSelectedAspect,
    setVoiceSegments,
    setScenesGenerated,
    setClipItems,
    setEngineRenders,
    loadSavedProjects,
    showView,
    showToast,
    log,
  } = useStudio();

  const [topic, setTopic] = useState(plan?.topic || topicDraft || "");
  const [spokenLang, setSpokenLang] = useState<SpokenLang>("auto");
  const [visualLang, setVisualLang] = useState<VisualLang>("en");
  const [whisperModel, setWhisperModel] = useState<WhisperModel>("base");
  const [trimSilences, setTrimSilences] = useState(true);
  const [renderEngine, setRenderEngine] = useState(
    ["remotion", "hyperframes", "revideo"].includes(selectedEngine) ? selectedEngine : "remotion"
  );
  const [aspectRatio, setAspectRatio] = useState(selectedAspect === "9:16" ? "9:16" : "16:9");

  // Reference scratchpad (with optional EN -> HI/Hinglish translator for existing project)
  const [notesLang, setNotesLang] = useState<"orig" | "hi" | "hinglish">("orig");
  const [translations, setTranslations] = useState<Record<string, string[]>>({});
  const [translatingNotes, setTranslatingNotes] = useState<string | null>(null);
  const [scratchpad, setScratchpad] = useState("");

  // Podcast audio/facecam recorder state
  const [recordFace, setRecordFace] = useState(false);
  const [bgMode, setBgMode] = useState<FacecamBgMode>("none");
  const [customBgUrl, setCustomBgUrl] = useState<string | null>(null);
  const [facecamShape, setFacecamShape] = useState<FacecamShape>("circle");
  const [facecamPosition, setFacecamPosition] = useState<FacecamPosition>("bottom_left");
  const [enlargeOpen, setEnlargeOpen] = useState(false);
  const [mediaIsVideo, setMediaIsVideo] = useState(false);
  const [recState, setRecState] = useState<"idle" | "recording" | "paused">("idle");
  const [elapsedSec, setElapsedSec] = useState(0);
  const [micLevel, setMicLevel] = useState(0);
  const [micError, setMicError] = useState("");
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [audioName, setAudioName] = useState("podcast_recording.webm");
  const [audioPreviewUrl, setAudioPreviewUrl] = useState("");
  const [previewDuration, setPreviewDuration] = useState(0);

  const facecam = useFacecamProcessor({ enabled: recordFace, bgMode, customBgUrl });

  const handleCustomBgSelect = useCallback((file: File) => {
    const url = URL.createObjectURL(file);
    setCustomBgUrl((prev) => {
      if (prev && prev.startsWith("blob:")) URL.revokeObjectURL(prev);
      return url;
    });
  }, []);

  useEffect(() => {
    return () => {
      if (customBgUrl && customBgUrl.startsWith("blob:")) URL.revokeObjectURL(customBgUrl);
    };
  }, [customBgUrl]);

  // Processing state
  const [processing, setProcessing] = useState(false);
  const [result, setResult] = useState<PodcastResult | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const timerRef = useRef<number | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const cancelRef = useRef(false);
  const uploadRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (plan?.topic && !topic.trim()) setTopic(plan.topic);
    if (plan?.teleprompter_translations) {
      setTranslations(plan.teleprompter_translations);
    }
    if (plan?.scenes?.length && !scratchpad.trim()) {
      setScratchpad(plan.scenes.map((s, i) => `${i + 1}. ${s.narration}`).join("\n\n"));
    }
  }, [plan?.slug]);

  const cleanupAudioPreview = useCallback((url: string) => {
    if (url && url.startsWith("blob:")) {
      URL.revokeObjectURL(url);
    }
  }, []);

  const cleanupRecorder = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (rafRef.current !== null) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((t) => t.stop());
      mediaStreamRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    mediaRecorderRef.current = null;
    setMicLevel(0);
    setRecState("idle");
  }, []);

  useEffect(() => {
    return () => {
      cancelRef.current = true;
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
        try {
          mediaRecorderRef.current.stop();
        } catch {}
      }
      cleanupRecorder();
    };
  }, [cleanupRecorder]);

  useEffect(() => {
    return () => cleanupAudioPreview(audioPreviewUrl);
  }, [audioPreviewUrl, cleanupAudioPreview]);

  const startTimer = () => {
    if (timerRef.current !== null) window.clearInterval(timerRef.current);
    timerRef.current = window.setInterval(() => {
      setElapsedSec((prev) => prev + 0.25);
    }, 250);
  };

  const pauseTimer = () => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };

  const startRecording = async () => {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setMicError("Microphone recording is unavailable in this browser context. Use 'Upload Audio' instead.");
      return;
    }
    setMicError("");
    cancelRef.current = false;
    chunksRef.current = [];
    setElapsedSec(0);
    try {
      const micStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      // Keep micStream in mediaStreamRef so finishing stops only the mic and keeps live facecam preview running
      mediaStreamRef.current = micStream;

      const camTracks = recordFace && facecam.processedStream ? facecam.processedStream.getVideoTracks().filter((t) => t.readyState === "live") : [];
      if (recordFace && camTracks.length === 0) {
        showToast("Camera preview isn't ready yet — recording audio only. Allow camera access to include facecam.", "warning");
      }
      const recordStream = camTracks.length > 0 ? new MediaStream([...camTracks, ...micStream.getAudioTracks()]) : micStream;

      try {
        const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
        if (AudioCtx) {
          const ctx = new AudioCtx();
          audioCtxRef.current = ctx;
          const src = ctx.createMediaStreamSource(micStream);
          const analyser = ctx.createAnalyser();
          analyser.fftSize = 256;
          src.connect(analyser);
          const data = new Uint8Array(analyser.frequencyBinCount);
          const tick = () => {
            analyser.getByteFrequencyData(data);
            let sum = 0;
            for (let i = 0; i < data.length; i++) sum += data[i];
            setMicLevel(Math.min(100, Math.round((sum / Math.max(1, data.length) / 140) * 100)));
            rafRef.current = window.requestAnimationFrame(tick);
          };
          rafRef.current = window.requestAnimationFrame(tick);
        }
      } catch {
        // Optional meter
      }

      const hasVideoTrack = camTracks.length > 0;
      const mime = hasVideoTrack ? pickVideoMime() : pickAudioMime();
      const recorder = mime ? new MediaRecorder(recordStream, { mimeType: mime }) : new MediaRecorder(recordStream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data);
      };

      recorder.onstop = () => {
        const discarded = cancelRef.current;
        const usedMime = recorder.mimeType || mime || (hasVideoTrack ? "video/webm" : "audio/webm");
        const blob = new Blob(chunksRef.current, { type: usedMime });
        chunksRef.current = [];
        cleanupRecorder();
        if (discarded) {
          showToast("Recording discarded.", "info");
          return;
        }
        if (blob.size < 64) {
          setMicError("Recording was too short. Please try again.");
          return;
        }
        const fname = `podcast_${Date.now()}${extForMime(usedMime)}`;
        setAudioBlob(blob);
        setAudioName(fname);
        setMediaIsVideo(hasVideoTrack);
        setPreviewDuration(0);
        setAudioPreviewUrl((prev) => {
          cleanupAudioPreview(prev);
          return URL.createObjectURL(blob);
        });
        showToast(
          hasVideoTrack
            ? "Voice + Facecam recording ready! Listen/watch below or click 'Break Into Scenes & Sync'."
            : "Podcast recording ready! Listen below or click 'Break Into Scenes & Sync'.",
          "success"
        );
      };

      recorder.start(250);
      setRecState("recording");
      startTimer();
    } catch (err: any) {
      cleanupRecorder();
      const msg =
        err?.name === "NotAllowedError"
          ? "Microphone access denied. Allow mic permission or upload an audio file."
          : err?.name === "NotFoundError"
          ? "No microphone detected. Connect a mic or upload an audio file."
          : `Could not start microphone: ${err?.message || "Unknown error"}`;
      setMicError(msg);
      showToast(msg, "warning");
    }
  };

  const pauseRecording = () => {
    const rec = mediaRecorderRef.current;
    if (rec && rec.state === "recording" && typeof rec.pause === "function") {
      rec.pause();
      pauseTimer();
      setRecState("paused");
    }
  };

  const resumeRecording = () => {
    const rec = mediaRecorderRef.current;
    if (rec && rec.state === "paused" && typeof rec.resume === "function") {
      rec.resume();
      startTimer();
      setRecState("recording");
    }
  };

  const finishRecording = () => {
    cancelRef.current = false;
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    } else {
      cleanupRecorder();
    }
  };

  const discardRecording = () => {
    cancelRef.current = true;
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    } else {
      cleanupRecorder();
    }
    setAudioBlob(null);
    setMediaIsVideo(false);
    setAudioPreviewUrl((prev) => {
      cleanupAudioPreview(prev);
      return "";
    });
    setPreviewDuration(0);
    setElapsedSec(0);
  };

  const handleUploadFile = (file?: File | null) => {
    if (!file) return;
    const isVid = file.type.startsWith("video/") || /\.(mp4|mov|mkv|m4v|webm)$/i.test(file.name);
    setAudioBlob(file);
    setAudioName(file.name);
    setMediaIsVideo(isVid && file.type.startsWith("video/"));
    setPreviewDuration(0);
    setAudioPreviewUrl((prev) => {
      cleanupAudioPreview(prev);
      return URL.createObjectURL(file);
    });
    setMicError("");
    showToast(`Loaded "${file.name}". Listen below or click 'Break Into Scenes & Sync'.`, "success");
    if (uploadRef.current) uploadRef.current.value = "";
  };

  const translateNotes = async (lang: "orig" | "hi" | "hinglish") => {
    if (lang === "orig") {
      setNotesLang("orig");
      if (plan?.scenes?.length) {
        setScratchpad(plan.scenes.map((s, i) => `${i + 1}. ${s.narration}`).join("\n\n"));
      }
      return;
    }
    if (!plan?.slug) {
      showToast("Load an existing project first to auto-translate its script.", "info");
      return;
    }
    if (translations[lang]?.length) {
      setNotesLang(lang);
      setScratchpad(translations[lang].map((line, i) => `${i + 1}. ${line}`).join("\n\n"));
      return;
    }
    setTranslatingNotes(lang);
    try {
      const res = await apiPost<{ ok: boolean; lines: string[] }>("/api/module5/translate-teleprompter", {
        slug: plan.slug,
        target_language: lang,
      });
      const lines = res.lines || [];
      setTranslations((prev) => ({ ...prev, [lang]: lines }));
      setNotesLang(lang);
      setScratchpad(lines.map((line, i) => `${i + 1}. ${line}`).join("\n\n"));
    } catch (e: any) {
      showToast(e?.message || "Translation failed", "error");
    } finally {
      setTranslatingNotes(null);
    }
  };

  const handleProcessPodcast = async () => {
    if (!audioBlob) {
      showToast("Record your voice or upload an audio file first.", "warning");
      return;
    }
    const cleanTopic = topic.trim() || plan?.topic || "My Podcast Video";
    setProcessing(true);
    setResult(null);
    try {
      const fd = new FormData();
      fd.append("file", audioBlob, audioName);
      fd.append("topic", cleanTopic);
      if (plan?.slug && plan.topic?.trim().toLowerCase() === cleanTopic.toLowerCase()) {
        fd.append("slug", plan.slug);
      }
      fd.append("spoken_language", spokenLang);
      fd.append("visual_language", visualLang);
      fd.append("whisper_model", whisperModel);
      fd.append("trim_silences", trimSilences ? "true" : "false");
      fd.append("render_engine", renderEngine);
      fd.append("aspect_ratio", aspectRatio);

      const res = await apiUpload<PodcastResult>("/api/podcast/transcribe-and-plan", fd);
      setResult(res);
      setPlan(res.plan);
      setTopicDraft(cleanTopic);
      setSelectedEngine(renderEngine);
      setSelectedAspect(aspectRatio);
      setVoiceSegments(res.segments || []);
      setScenesGenerated(false);
      setClipItems([]);
      setEngineRenders([]);
      await loadSavedProjects();
      showToast(
        `Created ${res.plan.scenes.length} synced scene(s) from your voice (${fmtTime(res.clean_duration)})!`,
        "success"
      );
      log(
        `Podcast-First created ${res.plan.scenes.length} scenes (${res.visual_language} slides, provider=${res.grouping_provider}).`
      );
    } catch (e: any) {
      showToast(e?.message || "Failed to process podcast audio", "error");
    } finally {
      setProcessing(false);
    }
  };

  const generatedScenes = result?.plan?.scenes || [];
  const fullPolishedUrl = result?.plan?.podcast_audio_url || plan?.podcast_audio_url || "";

  return (
    <div id="view-podcast" className="view rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#0d1118] p-5 space-y-5 text-xs">
      {/* Header */}
      <div className="rounded-xl border border-teal-200 bg-teal-50/70 dark:border-teal-400/35 dark:bg-teal-500/[0.08] p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="px-2 py-0.5 rounded-full bg-teal-600 text-white text-[10px] font-bold uppercase tracking-wider">
              Podcast-First · No Timer Stress
            </span>
            <h3 className="text-base font-extrabold text-slate-900 dark:text-white tracking-tight">
              Record Your Voice First → Auto-Build Synced Scenes
            </h3>
          </div>
          <p className="text-slate-700 dark:text-zinc-300 max-w-3xl leading-relaxed">
            Record like a podcast in <strong>Hindi, Hinglish, or English</strong> at your own natural pace. CraftStudio polishes your audio,
            optionally trims long pauses, transcribes with <strong>Whisper</strong>, splits it into visual scenes, and locks every slide to your exact voice timing.
          </p>
        </div>
      </div>

      {/* Step 1: Setup */}
      <div className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#090b10] p-4 space-y-3.5">
        <div className="font-bold text-slate-900 dark:text-white text-sm">Step 1 · Setup</div>
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
          <div className="md:col-span-6 space-y-1">
            <label htmlFor="podcastTopicInput" className="block text-[10.5px] font-bold uppercase text-slate-600 dark:text-zinc-400">
              Video Topic / Title
            </label>
            <input
              id="podcastTopicInput"
              type="text"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="e.g. How Redis Handles 100k Requests/Sec (or Mass Layoffs 2027)"
              className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#05070b] border border-slate-300 dark:border-white/10 text-xs text-slate-900 dark:text-zinc-100"
            />
          </div>
          <div className="md:col-span-3 space-y-1">
            <label className="block text-[10.5px] font-bold uppercase text-slate-600 dark:text-zinc-400">Render Engine</label>
            <select
              value={renderEngine}
              onChange={(e) => setRenderEngine(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#05070b] border border-slate-300 dark:border-white/10 text-xs"
            >
              <option value="remotion">Remotion (Data Charts &amp; Diagrams)</option>
              <option value="hyperframes">HyperFrames (2D Vector / GSAP)</option>
              <option value="revideo">Revideo (Scene2D)</option>
            </select>
          </div>
          <div className="md:col-span-3 space-y-1">
            <label className="block text-[10.5px] font-bold uppercase text-slate-600 dark:text-zinc-400">Format</label>
            <select
              value={aspectRatio}
              onChange={(e) => setAspectRatio(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#05070b] border border-slate-300 dark:border-white/10 text-xs"
            >
              <option value="16:9">16:9 YouTube</option>
              <option value="9:16">9:16 Reels / Shorts</option>
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-3 pt-1">
          {/* Spoken Language */}
          <div className="space-y-1.5">
            <div className="text-[10.5px] font-bold uppercase text-slate-600 dark:text-zinc-400">Your Spoken Language</div>
            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  ["auto", "Auto / Hinglish"],
                  ["hi", "Hindi (हिंदी)"],
                  ["en", "English"],
                ] as const
              ).map(([code, lbl]) => (
                <button
                  key={code}
                  type="button"
                  onClick={() => setSpokenLang(code)}
                  className={`px-2.5 py-1.5 rounded-lg border text-[11px] font-semibold transition ${
                    spokenLang === code
                      ? "bg-teal-600 border-teal-600 text-white"
                      : "bg-white dark:bg-black/30 border-slate-300 dark:border-white/10 text-slate-700 dark:text-zinc-300"
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>
          </div>

          {/* On-Screen Slide Language */}
          <div className="space-y-1.5">
            <div className="text-[10.5px] font-bold uppercase text-slate-600 dark:text-zinc-400">On-Screen Slide Text</div>
            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  ["en", "English Slides (Recommended)"],
                  ["match", "Match Spoken Language"],
                ] as const
              ).map(([code, lbl]) => (
                <button
                  key={code}
                  id={`btnPodcastVisualLang_${code}`}
                  type="button"
                  onClick={() => setVisualLang(code)}
                  className={`px-2.5 py-1.5 rounded-lg border text-[11px] font-semibold transition ${
                    visualLang === code
                      ? "bg-blue-600 border-blue-600 text-white"
                      : "bg-white dark:bg-black/30 border-slate-300 dark:border-white/10 text-slate-700 dark:text-zinc-300"
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>
          </div>

          {/* Whisper Model & Silence Trim */}
          <div className="space-y-1.5">
            <div className="text-[10.5px] font-bold uppercase text-slate-600 dark:text-zinc-400">Whisper Accuracy</div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={whisperModel}
                onChange={(e) => setWhisperModel(e.target.value as WhisperModel)}
                className="px-2.5 py-1.5 rounded-lg bg-white dark:bg-[#05070b] border border-slate-300 dark:border-white/10 text-[11px]"
              >
                <option value="base">Fast (base — quick CPU)</option>
                <option value="small">Better Hindi / Hinglish (small)</option>
              </select>
              <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-700 dark:text-zinc-200 cursor-pointer">
                <input
                  id="chkPodcastTrimSilences"
                  type="checkbox"
                  checked={trimSilences}
                  onChange={(e) => setTrimSilences(e.target.checked)}
                />
                <span>Auto-trim silences (&gt;1.5s)</span>
              </label>
            </div>
          </div>
        </div>
      </div>

      {/* Step 2: Record Like a Podcast or Upload Audio */}
      <div className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#090b10] p-4 space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="font-bold text-slate-900 dark:text-white text-sm">
            Step 2 · Record Your Voice Like a Podcast (or Upload Audio)
          </div>
          {recState !== "idle" && (
            <span
              className={`px-3 py-1 rounded-full font-mono font-bold text-xs inline-flex items-center gap-2 ${
                recState === "recording"
                  ? "bg-rose-600 text-white"
                  : "bg-amber-500 text-zinc-950"
              }`}
            >
              <span className={`w-2 h-2 rounded-full ${recState === "recording" ? "bg-white animate-pulse" : "bg-zinc-950"}`} />
              {recState === "recording" ? "RECORDING" : "PAUSED"} · {fmtTime(elapsedSec)}
            </span>
          )}
        </div>

        {/* Mic Meter */}
        {recState === "recording" && (
          <div className="h-2.5 rounded-full bg-slate-200 dark:bg-black/60 overflow-hidden">
            <div
              className="h-full rounded-full bg-gradient-to-r from-emerald-500 via-amber-400 to-rose-500 transition-all duration-75"
              style={{ width: `${Math.max(4, micLevel)}%` }}
            />
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2.5">
          {recState === "idle" && (
            <>
              <button
                id="btnPodcastToggleFace"
                type="button"
                disabled={processing}
                onClick={() => setRecordFace((v) => !v)}
                className={`inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-xl border font-semibold text-xs transition ${
                  recordFace
                    ? "bg-sky-600 border-sky-600 text-white"
                    : "bg-white hover:bg-slate-100 border-slate-300 text-slate-700 dark:bg-white/10 dark:border-white/15 dark:text-zinc-200"
                }`}
                title="Optional: also record your webcam face for a bottom-left bubble on the final video"
              >
                {recordFace ? <Video className="w-3.5 h-3.5" /> : <VideoOff className="w-3.5 h-3.5" />}
                {recordFace ? "Facecam ON (Bottom-Left)" : "Also Record My Face (Optional)"}
              </button>
              <button
                id="btnPodcastStartRec"
                type="button"
                disabled={processing}
                onClick={() => void startRecording()}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-bold text-xs shadow-sm disabled:opacity-50"
              >
                <Mic className="w-4 h-4" />
                {audioBlob ? "Record Again" : recordFace ? "Start Recording (Voice + Face)" : "Start Recording"}
              </button>
              <button
                id="btnPodcastUpload"
                type="button"
                disabled={processing}
                onClick={() => uploadRef.current?.click()}
                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-white hover:bg-slate-100 border border-slate-300 text-slate-800 dark:bg-white/10 dark:hover:bg-white/15 dark:border-white/15 dark:text-zinc-100 font-semibold text-xs disabled:opacity-50"
              >
                <Upload className="w-3.5 h-3.5" /> Upload Audio / Video
              </button>
              <input
                ref={uploadRef}
                type="file"
                accept="audio/*,video/mp4,video/webm,video/quicktime,.mp3,.wav,.m4a,.webm,.ogg,.aac,.flac,.mp4,.mov"
                className="hidden"
                onChange={(e) => handleUploadFile(e.target.files?.[0])}
              />
            </>
          )}

          {recState === "recording" && (
            <>
              <button
                type="button"
                onClick={pauseRecording}
                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-900 dark:bg-white dark:hover:bg-zinc-200 text-white dark:text-zinc-950 font-bold text-xs"
              >
                <Pause className="w-4 h-4" /> Pause
              </button>
              <button
                id="btnPodcastFinishRec"
                type="button"
                onClick={finishRecording}
                className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs"
              >
                <Square className="w-3.5 h-3.5 fill-current" /> Finish Recording
              </button>
              <button
                type="button"
                onClick={discardRecording}
                className="inline-flex items-center gap-1 px-3 py-2.5 rounded-xl bg-rose-50 dark:bg-rose-500/15 text-rose-700 dark:text-rose-300 font-semibold text-xs"
              >
                <Trash2 className="w-3.5 h-3.5" /> Discard
              </button>
            </>
          )}

          {recState === "paused" && (
            <>
              <button
                type="button"
                onClick={resumeRecording}
                className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-bold text-xs"
              >
                <Play className="w-4 h-4 fill-current" /> Resume Recording
              </button>
              <button
                type="button"
                onClick={finishRecording}
                className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs"
              >
                <Square className="w-3.5 h-3.5 fill-current" /> Finish Recording
              </button>
              <button
                type="button"
                onClick={discardRecording}
                className="inline-flex items-center gap-1 px-3 py-2.5 rounded-xl bg-rose-50 dark:bg-rose-500/15 text-rose-700 dark:text-rose-300 font-semibold text-xs"
              >
                <Trash2 className="w-3.5 h-3.5" /> Discard
              </button>
            </>
          )}
        </div>

        {recordFace && (
          <div className="rounded-xl border border-sky-200 dark:border-sky-400/35 bg-white dark:bg-[#05070b] p-4 flex flex-col md:flex-row items-center md:items-start gap-5">
            <div
              className={`w-60 h-60 sm:w-64 sm:h-64 overflow-hidden border-4 border-sky-400 shadow-xl bg-black shrink-0 relative ${
                facecamShape === "circle" ? "rounded-full" : "rounded-3xl"
              }`}
            >
              {facecam.processedStream ? (
                <FacecamStreamVideo
                  stream={facecam.processedStream}
                  className="w-full h-full object-cover scale-x-[-1]"
                />
              ) : (
                <div className="w-full h-full flex items-center justify-center p-4 text-center text-[11px] text-zinc-300">
                  {facecam.cameraError || "Starting camera preview..."}
                </div>
              )}
            </div>
            <div className="flex-1 min-w-0 space-y-3 w-full">
              <div>
                <div className="text-sm font-bold text-sky-700 dark:text-sky-300">
                  Live Facecam Studio Preview (Mirrored)
                </div>
                <div className="text-[11px] text-slate-600 dark:text-zinc-300 mt-0.5 leading-relaxed">
                  Check your framing, lighting, and background before recording. When rendered, this bubble overlays in the{" "}
                  <strong>{facecamPosition === "bottom_right" ? "bottom-right" : "bottom-left"} corner</strong> on top of your AI visuals.
                  Silence auto-trim is automatically disabled to keep your lips synced.
                </div>
              </div>
              {facecam.cameraError && (
                <div className="rounded-lg border border-amber-300 bg-amber-50 dark:border-amber-400/40 dark:bg-amber-950/30 px-3 py-2 text-[11px] text-amber-800 dark:text-amber-200">
                  {facecam.cameraError}
                </div>
              )}
              <FacecamControlsBar
                bgMode={bgMode}
                onBgModeChange={setBgMode}
                customBgUrl={customBgUrl}
                onCustomBgSelect={handleCustomBgSelect}
                shape={facecamShape}
                onShapeChange={setFacecamShape}
                position={facecamPosition}
                onPositionChange={setFacecamPosition}
                onEnlarge={() => setEnlargeOpen(true)}
                segStatus={facecam.segStatus}
              />
            </div>
          </div>
        )}

        <FacecamEnlargeModal
          open={enlargeOpen}
          onClose={() => setEnlargeOpen(false)}
          stream={facecam.processedStream}
          cameraError={facecam.cameraError}
          bgMode={bgMode}
          onBgModeChange={setBgMode}
          customBgUrl={customBgUrl}
          onCustomBgSelect={handleCustomBgSelect}
          shape={facecamShape}
          onShapeChange={setFacecamShape}
          position={facecamPosition}
          onPositionChange={setFacecamPosition}
          segStatus={facecam.segStatus}
        />

        {micError && (
          <div className="rounded-lg border border-amber-300 bg-amber-50 dark:border-amber-400/40 dark:bg-amber-950/30 px-3 py-2 text-[11px] text-amber-800 dark:text-amber-200">
            {micError}
          </div>
        )}

        {audioPreviewUrl && recState === "idle" && (
          <div className="rounded-xl bg-white dark:bg-[#05070b] border border-emerald-300 dark:border-emerald-400/45 p-4 space-y-2.5 shadow-2xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="space-y-0.5 min-w-0">
                <div className="text-xs font-bold text-emerald-800 dark:text-emerald-300">
                  🎧 Listen to Your Podcast Recording
                </div>
                <div className="text-[11px] font-mono text-slate-600 dark:text-zinc-400 truncate">
                  {audioName} • {fmtTime(previewDuration || elapsedSec)}
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <a
                  href={audioPreviewUrl}
                  download={audioName}
                  className="px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 dark:bg-white/10 dark:hover:bg-white/15 border border-slate-300 dark:border-white/15 text-slate-800 dark:text-zinc-100 font-semibold text-[11px]"
                >
                  ⬇ Download Audio
                </a>
                <button
                  type="button"
                  onClick={discardRecording}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 dark:bg-rose-500/15 dark:hover:bg-rose-500/25 border border-rose-200 dark:border-rose-400/35 text-rose-700 dark:text-rose-300 font-semibold text-[11px]"
                >
                  <Trash2 className="w-3.5 h-3.5" /> Discard
                </button>
              </div>
            </div>
            {mediaIsVideo ? (
              <video
                key={audioPreviewUrl}
                controls
                preload="auto"
                src={audioPreviewUrl}
                onLoadedMetadata={(e) => {
                  const d = e.currentTarget.duration;
                  if (Number.isFinite(d) && d > 0) setPreviewDuration(d);
                }}
                className="w-full max-w-lg max-h-80 rounded-xl bg-black border border-slate-200 dark:border-white/10"
              />
            ) : (
              <audio
                key={audioPreviewUrl}
                controls
                preload="auto"
                src={audioPreviewUrl}
                onLoadedMetadata={(e) => {
                  const d = e.currentTarget.duration;
                  if (Number.isFinite(d) && d > 0) setPreviewDuration(d);
                }}
                className="w-full h-10"
              />
            )}
          </div>
        )}

        {/* Optional Reference Notes / Script Scratchpad */}
        <details className="rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-[#05070b] p-3">
          <summary className="cursor-pointer font-semibold text-slate-700 dark:text-zinc-300 text-[11px]">
            Optional Reference Notes / Script (glance while recording — no auto-scroll, no pressure)
          </summary>
          <div className="space-y-2 pt-2.5">
            {plan?.slug && (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[10.5px] text-slate-500 dark:text-zinc-400">Translate project script:</span>
                {(
                  [
                    ["orig", "Original"],
                    ["hi", "हिंदी"],
                    ["hinglish", "Hinglish"],
                  ] as const
                ).map(([code, lbl]) => (
                  <button
                    key={code}
                    type="button"
                    disabled={translatingNotes !== null}
                    onClick={() => void translateNotes(code)}
                    className={`px-2 py-0.5 rounded border text-[10.5px] font-semibold ${
                      notesLang === code
                        ? "bg-teal-600 border-teal-600 text-white"
                        : "bg-slate-50 dark:bg-white/5 border-slate-300 dark:border-white/10 text-slate-700 dark:text-zinc-300"
                    }`}
                  >
                    {translatingNotes === code ? "..." : lbl}
                  </button>
                ))}
              </div>
            )}
            <textarea
              rows={5}
              value={scratchpad}
              onChange={(e) => setScratchpad(e.target.value)}
              placeholder="Write bullet points or paste rough talking notes here so you can glance at them comfortably while speaking..."
              className="w-full p-2.5 rounded-lg bg-slate-50 dark:bg-[#090b10] border border-slate-300 dark:border-white/10 text-slate-900 dark:text-zinc-100 leading-relaxed"
            />
          </div>
        </details>
      </div>

      {/* Step 3: Process & Build Scenes */}
      <div className="rounded-xl border border-emerald-200 dark:border-emerald-400/35 bg-emerald-50/60 dark:bg-emerald-500/[0.06] p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="font-bold text-slate-900 dark:text-white text-sm flex items-center gap-1.5">
              <Sparkles className="w-4 h-4 text-emerald-600 dark:text-emerald-300" />
              Step 3 · Break Into Scenes &amp; Sync My Voice
            </div>
            <div className="text-[11px] text-slate-600 dark:text-zinc-400 mt-0.5">
              Cleans audio, transcribes with Whisper ({whisperModel}), creates visual scenes ({visualLang === "en" ? "English text" : "Matches speech"}), and locks 100% timing.
            </div>
          </div>
          <button
            id="btnPodcastBuildScenes"
            type="button"
            disabled={processing || !audioBlob || recState !== "idle"}
            onClick={() => void handleProcessPodcast()}
            className="px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-extrabold text-xs disabled:opacity-50"
          >
            {processing ? "Transcribing & Building Scenes..." : "✨ Break Into Scenes & Sync My Voice"}
          </button>
        </div>

        {fullPolishedUrl && (
          <div className="rounded-xl bg-white dark:bg-[#05070b] border border-teal-300 dark:border-teal-400/45 p-3.5 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs font-bold text-teal-800 dark:text-teal-300">
                🎧 Listen to Full Polished Podcast (-16 LUFS)
              </div>
              <a
                href={fullPolishedUrl}
                download
                className="px-2.5 py-1 rounded-lg bg-teal-50 hover:bg-teal-100 dark:bg-teal-500/15 dark:hover:bg-teal-500/25 border border-teal-200 dark:border-teal-400/35 text-teal-700 dark:text-teal-200 font-semibold text-[11px]"
              >
                ⬇ Download MP3
              </a>
            </div>
            <audio key={fullPolishedUrl} controls preload="metadata" src={fullPolishedUrl} className="w-full h-10" />
          </div>
        )}

        {result && (
          <div className="space-y-3 pt-3 border-t border-emerald-200 dark:border-emerald-400/20">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2 text-[11px] font-semibold text-emerald-800 dark:text-emerald-300">
                <CheckCircle2 className="w-4 h-4" />
                <span>{generatedScenes.length} scene(s) built from your voice</span>
                <span className="font-mono text-slate-600 dark:text-zinc-400">
                  • {fmtTime(result.raw_duration)} → {fmtTime(result.clean_duration)}
                  {result.silence_trimmed ? " (silences trimmed)" : ""}
                </span>
                <span className="px-1.5 py-0.5 rounded bg-white/80 dark:bg-black/30 border border-emerald-300/40 text-[10px]">
                  {result.visual_language === "en" ? "English Slides" : "Matched Language"}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => showView("3", "create")}
                  className="px-3.5 py-1.5 rounded-lg bg-white hover:bg-slate-100 border border-slate-300 text-slate-800 dark:bg-white/10 dark:hover:bg-white/15 dark:border-white/15 dark:text-zinc-100 font-semibold text-[11px]"
                >
                  Review / Edit Scenes →
                </button>
                <button
                  id="btnPodcastGoRender"
                  type="button"
                  onClick={() => showView("6", "create")}
                  className="px-4 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-bold text-[11px]"
                >
                  🎬 Render Video Now →
                </button>
              </div>
            </div>

            <div className="space-y-2 max-h-[380px] overflow-y-auto">
              {generatedScenes.map((sc: any, idx: number) => {
                const seg = result.segments?.[idx];
                return (
                  <div
                    key={sc.clip || idx}
                    className="rounded-xl bg-white dark:bg-[#090b10] border border-slate-200 dark:border-white/10 p-3 flex flex-col md:flex-row md:items-center justify-between gap-2.5"
                  >
                    <div className="space-y-1 min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono font-bold text-teal-700 dark:text-teal-300">
                          S{idx + 1} · [{fmtTime(sc.source_start_sec || 0)}–{fmtTime(sc.source_end_sec || 0)}]
                        </span>
                        <strong className="text-slate-900 dark:text-white">{sc.scene_title}</strong>
                        <span className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-white/10 text-[10px] font-mono text-slate-600 dark:text-zinc-300">
                          {sc.archetype}
                        </span>
                      </div>
                      <div className="text-[11px] text-slate-600 dark:text-zinc-400">
                        <strong className="text-slate-800 dark:text-zinc-200">Points:</strong>{" "}
                        {(sc.key_points || []).join(" · ")}
                      </div>
                      <div className="text-[11px] text-slate-700 dark:text-zinc-300 leading-snug">
                        “{sc.narration}”
                      </div>
                    </div>
                    {seg?.audio_url && <audio controls src={seg.audio_url} className="h-8 shrink-0" />}
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
