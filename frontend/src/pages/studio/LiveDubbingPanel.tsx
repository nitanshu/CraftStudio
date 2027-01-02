import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Film,
  Hand,
  Headphones,
  Maximize2,
  Mic,
  PanelRightClose,
  PanelRightOpen,
  Pause,
  Play,
  RotateCcw,
  Sparkles,
  Square,
  Trash2,
  Video,
  VideoOff,
} from "lucide-react";
import { apiDelete, apiGet, apiPost, apiUpload } from "../../api/client";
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

interface DubTimelineItem {
  scene_index: number;
  clip: string;
  title: string;
  narration: string;
  start: number;
  end: number;
  duration: number;
}

interface DubHold {
  at_sec: number;
  duration_sec: number;
}

interface DubTake {
  id: string;
  filename: string;
  audio_url: string;
  start_sec: number;
  end_sec: number;
  audio_duration: number;
  holds: DubHold[];
  has_facecam?: boolean;
  facecam_url?: string;
  created_at?: string;
}

interface DubState {
  slug: string;
  topic: string;
  render_engine: string;
  aspect_ratio: string;
  video_url: string;
  video_is_mute_base: boolean;
  existing_rendered_url: string;
  video_duration: number;
  dubbed_video_url: string;
  timeline: DubTimelineItem[];
  takes: DubTake[];
  has_facecam_takes?: boolean;
  teleprompter_translations?: Record<string, string[]>;
}

function fmtSec(sec: number): string {
  const s = Math.max(0, Number.isFinite(sec) ? sec : 0);
  const mm = Math.floor(s / 60);
  const ss = Math.floor(s % 60);
  return `${mm}:${String(ss).padStart(2, "0")}`;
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
  return ".webm";
}

function blurActiveButton() {
  const el = document.activeElement as HTMLElement | null;
  if (el && el.tagName === "BUTTON") {
    el.blur();
  }
}

export const LiveDubbingPanel: React.FC = () => {
  const {
    plan,
    selectedEngine,
    selectedAspect,
    savedProjects,
    loadSavedProjectBySlug,
    moveRenderedVideoToCritic,
    showView,
    showToast,
    log,
  } = useStudio();

  const [dubState, setDubState] = useState<DubState | null>(null);
  const [loadingState, setLoadingState] = useState(false);
  const [preparingVideo, setPreparingVideo] = useState(false);
  const [muxing, setMuxing] = useState(false);
  const [uploadingTake, setUploadingTake] = useState(false);

  const [polishAudio, setPolishAudio] = useState(true);
  const [useBgm, setUseBgm] = useState(false);
  const [recordFace, setRecordFace] = useState(false);
  const [includeFacecam, setIncludeFacecam] = useState(true);
  const [facecamShape, setFacecamShape] = useState<FacecamShape>("circle");
  const [facecamPosition, setFacecamPosition] = useState<FacecamPosition>("bottom_left");
  const [facecamPreviewSize, setFacecamPreviewSize] = useState<"large" | "xl">("large");
  const [bgMode, setBgMode] = useState<FacecamBgMode>("none");
  const [customBgUrl, setCustomBgUrl] = useState<string | null>(null);
  const [enlargeOpen, setEnlargeOpen] = useState(false);
  const [showScript, setShowScript] = useState(true);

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
  const [fontSizePx, setFontSizePx] = useState(18);
  const [promptLang, setPromptLang] = useState<"orig" | "hi" | "hinglish">("orig");
  const [translations, setTranslations] = useState<Record<string, string[]>>({});
  const [translatingLang, setTranslatingLang] = useState<string | null>(null);

  // Playback / recording UI state
  const [currentTime, setCurrentTime] = useState(0);
  const [videoDuration, setVideoDuration] = useState(0);
  const [countdown, setCountdown] = useState<number | null>(null);
  const [recStatus, setRecStatus] = useState<"idle" | "recording" | "paused">("idle");
  const [isHolding, setIsHolding] = useState(false);
  const [liveHoldSec, setLiveHoldSec] = useState(0);
  const [micLevel, setMicLevel] = useState(0);
  const [micError, setMicError] = useState("");
  const [lastTakeNotice, setLastTakeNotice] = useState("");

  // Refs to avoid stale closures inside MediaRecorder / keyboard handlers
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const rafRef = useRef<number | null>(null);
  const holdTimerRef = useRef<number | null>(null);
  const countdownTimerRef = useRef<number | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  const recStatusRef = useRef<"idle" | "recording" | "paused">("idle");
  const takeStartRef = useRef<number>(0);
  const takeEndRef = useRef<number>(0);
  const activeHoldsRef = useRef<DubHold[]>([]);
  const holdMetaRef = useRef<{ active: boolean; atSec: number; startedMs: number }>({
    active: false,
    atSec: 0,
    startedMs: 0,
  });
  const afterStopModeRef = useRef<"pause" | "idle" | "discard">("idle");

  useEffect(() => {
    recStatusRef.current = recStatus;
  }, [recStatus]);

  const fetchDubState = useCallback(async (slug: string) => {
    if (!slug) {
      setDubState(null);
      return;
    }
    setLoadingState(true);
    try {
      const data = await apiGet<DubState>(`/api/dubbing/${encodeURIComponent(slug)}/state`);
      setDubState(data);
      setVideoDuration(data.video_duration || 0);
      setTranslations(data.teleprompter_translations || {});
    } catch {
      setDubState(null);
      setTranslations({});
    } finally {
      setLoadingState(false);
    }
  }, []);

  useEffect(() => {
    setPromptLang("orig");
    if (plan?.slug) {
      void fetchDubState(plan.slug);
    } else {
      setDubState(null);
      setTranslations({});
    }
  }, [plan?.slug, fetchDubState]);

  const switchPromptLang = async (lang: "orig" | "hi" | "hinglish", force = false) => {
    if (lang === "orig") {
      setPromptLang("orig");
      return;
    }
    if (!plan?.slug) return;
    if (!force && translations[lang]?.length) {
      setPromptLang(lang);
      return;
    }
    setTranslatingLang(lang);
    try {
      const res = await apiPost<{ ok: boolean; lines: string[]; provider?: string }>(
        "/api/module5/translate-teleprompter",
        { slug: plan.slug, target_language: lang, force }
      );
      const lines = res.lines || [];
      setTranslations((prev) => ({ ...prev, [lang]: lines }));
      setPromptLang(lang);
      showToast(
        lang === "hi" ? "Teleprompter translated to Hindi!" : "Teleprompter translated to Hinglish!",
        "success"
      );
    } catch (e: any) {
      showToast(e?.message || "Translation failed", "error");
    } finally {
      setTranslatingLang(null);
    }
  };

  const getScenePromptText = (sceneIdx: number, fallback: string) => {
    if (promptLang === "orig") return fallback;
    return translations[promptLang]?.[sceneIdx] || fallback;
  };

  const cleanupMedia = useCallback((releaseStream = true) => {
    if (rafRef.current !== null) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (holdTimerRef.current !== null) {
      window.clearInterval(holdTimerRef.current);
      holdTimerRef.current = null;
    }
    if (releaseStream) {
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach((t) => t.stop());
        mediaStreamRef.current = null;
      }
      if (audioCtxRef.current) {
        audioCtxRef.current.close().catch(() => {});
        audioCtxRef.current = null;
      }
      analyserRef.current = null;
    }
    mediaRecorderRef.current = null;
    holdMetaRef.current = { active: false, atSec: 0, startedMs: 0 };
    setIsHolding(false);
    setLiveHoldSec(0);
    setMicLevel(0);
  }, []);

  useEffect(() => {
    return () => {
      if (countdownTimerRef.current !== null) window.clearInterval(countdownTimerRef.current);
      afterStopModeRef.current = "discard";
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
        try {
          mediaRecorderRef.current.stop();
        } catch {}
      }
      cleanupMedia(true);
    };
  }, [cleanupMedia]);

  const startMeterLoop = useCallback((stream: MediaStream) => {
    try {
      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      if (!AudioCtx) return;
      if (!audioCtxRef.current || audioCtxRef.current.state === "closed") {
        const ctx = new AudioCtx();
        audioCtxRef.current = ctx;
        const src = ctx.createMediaStreamSource(stream);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 256;
        src.connect(analyser);
        analyserRef.current = analyser;
      } else if (audioCtxRef.current.state === "suspended") {
        void audioCtxRef.current.resume().catch(() => {});
      }
      const analyser = analyserRef.current;
      if (!analyser) return;
      const data = new Uint8Array(analyser.frequencyBinCount);
      const tick = () => {
        analyser.getByteFrequencyData(data);
        let sum = 0;
        for (let i = 0; i < data.length; i++) sum += data[i];
        setMicLevel(Math.min(100, Math.round((sum / Math.max(1, data.length) / 140) * 100)));
        rafRef.current = window.requestAnimationFrame(tick);
      };
      if (rafRef.current !== null) window.cancelAnimationFrame(rafRef.current);
      rafRef.current = window.requestAnimationFrame(tick);
    } catch {
      // Level meter is optional
    }
  }, []);

  const closeActiveHoldIfAny = useCallback(() => {
    if (!holdMetaRef.current.active) return;
    const elapsedSec = Math.max(0, (performance.now() - holdMetaRef.current.startedMs) / 1000);
    if (elapsedSec >= 0.15) {
      activeHoldsRef.current = [
        ...activeHoldsRef.current,
        { at_sec: Number(holdMetaRef.current.atSec.toFixed(3)), duration_sec: Number(elapsedSec.toFixed(3)) },
      ];
    }
    holdMetaRef.current = { active: false, atSec: 0, startedMs: 0 };
    if (holdTimerRef.current !== null) {
      window.clearInterval(holdTimerRef.current);
      holdTimerRef.current = null;
    }
    setIsHolding(false);
    setLiveHoldSec(0);
  }, []);

  const uploadRecordedTake = useCallback(
    async (slug: string, blob: Blob, mime: string, startSec: number, endSec: number, holds: DubHold[]) => {
      setUploadingTake(true);
      try {
        const fd = new FormData();
        fd.append("file", blob, `dub_take_${Date.now()}${extForMime(mime)}`);
        fd.append("start_sec", String(Math.max(0, startSec)));
        fd.append("end_sec", String(Math.max(startSec + 0.05, endSec)));
        fd.append("holds_json", JSON.stringify(holds));
        const res = await apiUpload<{ ok: boolean; take: DubTake; takes: DubTake[] }>(
          `/api/dubbing/${encodeURIComponent(slug)}/take`,
          fd
        );
        setDubState((prev) => (prev ? { ...prev, takes: res.takes || [] } : prev));
        const holdNote = holds.length > 0 ? ` + ${holds.length} screen hold(s)` : "";
        setLastTakeNotice(`Saved take: ${fmtSec(startSec)} → ${fmtSec(endSec)}${holdNote}`);
        log(`Saved live dub take (${fmtSec(startSec)}→${fmtSec(endSec)}${holdNote}).`);
      } catch (e: any) {
        const msg = e?.message || "Failed to save voice take.";
        setMicError(msg);
        showToast(msg, "error");
      } finally {
        setUploadingTake(false);
      }
    },
    [log, showToast]
  );

  const beginCaptureNow = useCallback(async () => {
    if (!plan?.slug || !dubState?.video_url || !videoRef.current) return;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setMicError("Microphone recording is unavailable in this browser context.");
      return;
    }
    blurActiveButton();
    setMicError("");
    chunksRef.current = [];
    activeHoldsRef.current = [];
    const videoEl = videoRef.current;
    const startAt = Number(videoEl.currentTime || 0);
    takeStartRef.current = startAt;
    takeEndRef.current = startAt;
    const targetSlug = plan.slug;

    try {
      // Keep warm audio-only mic stream across Pause → Resume so resuming is instant with zero word clipping
      let micStream = mediaStreamRef.current;
      const hasLiveAudio = Boolean(micStream && micStream.getAudioTracks().some((t) => t.readyState === "live"));
      if (!hasLiveAudio || !micStream) {
        if (micStream) {
          micStream.getTracks().forEach((t) => t.stop());
        }
        micStream = await navigator.mediaDevices.getUserMedia({
          audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });
        mediaStreamRef.current = micStream;
      }

      startMeterLoop(micStream);

      const camTracks =
        recordFace && facecam.processedStream
          ? facecam.processedStream.getVideoTracks().filter((t) => t.readyState === "live")
          : [];
      if (recordFace && camTracks.length === 0) {
        showToast("Camera preview isn't ready yet — recording audio only.", "warning");
      }
      const hasCamTrack = camTracks.length > 0;
      const recorderStream = hasCamTrack
        ? new MediaStream([...camTracks, ...micStream.getAudioTracks()])
        : micStream;

      const mime = hasCamTrack ? pickVideoMime() : pickAudioMime();
      const recorder = mime ? new MediaRecorder(recorderStream, { mimeType: mime }) : new MediaRecorder(recorderStream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data);
      };

      recorder.onstop = () => {
        const stopMode = afterStopModeRef.current;
        const usedMime = recorder.mimeType || mime || (hasCamTrack ? "video/webm" : "audio/webm");
        const blob = new Blob(chunksRef.current, { type: usedMime });
        chunksRef.current = [];
        const savedStart = takeStartRef.current;
        const savedEnd = Math.max(savedStart + 0.1, takeEndRef.current);
        const savedHolds = [...activeHoldsRef.current];
        cleanupMedia(stopMode !== "pause");
        setRecStatus(stopMode === "pause" ? "paused" : "idle");

        if (stopMode === "discard") return;
        if (blob.size < 64) {
          setMicError("Take was too short. Try recording again.");
          return;
        }
        void uploadRecordedTake(targetSlug, blob, usedMime, savedStart, savedEnd, savedHolds);
      };

      // Mute video during capture so audio doesn't bleed into mic
      videoEl.muted = true;
      recorder.start(250);
      setRecStatus("recording");
      void videoEl.play().catch(() => {});
    } catch (err: any) {
      cleanupMedia(true);
      setRecStatus("idle");
      const msg =
        err?.name === "NotAllowedError"
          ? "Microphone permission was denied. Allow microphone access in your browser."
          : err?.name === "NotFoundError"
          ? "No microphone detected on this device."
          : `Could not start microphone: ${err?.message || "Unknown error"}`;
      setMicError(msg);
      showToast(msg, "warning");
    }
  }, [cleanupMedia, dubState?.video_url, facecam.processedStream, plan?.slug, recordFace, showToast, startMeterLoop, uploadRecordedTake]);

  const startWithCountdown = useCallback(() => {
    blurActiveButton();
    if (recStatusRef.current === "recording" || countdown !== null) return;
    if (!dubState?.video_url) {
      showToast("Generate a mute video first in Step 1.", "warning");
      return;
    }
    if (recStatusRef.current === "paused") {
      void beginCaptureNow();
      return;
    }
    let left = 3;
    setCountdown(left);
    if (countdownTimerRef.current !== null) window.clearInterval(countdownTimerRef.current);
    countdownTimerRef.current = window.setInterval(() => {
      left -= 1;
      if (left <= 0) {
        if (countdownTimerRef.current !== null) {
          window.clearInterval(countdownTimerRef.current);
          countdownTimerRef.current = null;
        }
        setCountdown(null);
        void beginCaptureNow();
      } else {
        setCountdown(left);
      }
    }, 800);
  }, [beginCaptureNow, countdown, dubState?.video_url, showToast]);

  const pauseRecording = useCallback(() => {
    blurActiveButton();
    if (recStatusRef.current !== "recording") return;
    closeActiveHoldIfAny();
    const videoEl = videoRef.current;
    if (videoEl) {
      videoEl.pause();
      takeEndRef.current = Number(videoEl.currentTime || takeStartRef.current);
    }
    afterStopModeRef.current = "pause";
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    } else {
      cleanupMedia(false);
      setRecStatus("paused");
    }
  }, [cleanupMedia, closeActiveHoldIfAny]);

  const stopRecording = useCallback(() => {
    blurActiveButton();
    if (countdownTimerRef.current !== null) {
      window.clearInterval(countdownTimerRef.current);
      countdownTimerRef.current = null;
      setCountdown(null);
      return;
    }
    if (recStatusRef.current === "idle") return;
    closeActiveHoldIfAny();
    const videoEl = videoRef.current;
    if (videoEl) {
      videoEl.pause();
      videoEl.muted = false;
      takeEndRef.current = Number(videoEl.currentTime || takeStartRef.current);
    }
    if (recStatusRef.current === "recording" && mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      afterStopModeRef.current = "idle";
      mediaRecorderRef.current.stop();
    } else {
      cleanupMedia(true);
      setRecStatus("idle");
    }
  }, [cleanupMedia, closeActiveHoldIfAny]);

  const toggleHoldScreen = useCallback(() => {
    blurActiveButton();
    if (recStatusRef.current !== "recording" || !videoRef.current) return;
    const videoEl = videoRef.current;
    if (!holdMetaRef.current.active) {
      videoEl.pause();
      holdMetaRef.current = {
        active: true,
        atSec: Number(videoEl.currentTime || 0),
        startedMs: performance.now(),
      };
      setIsHolding(true);
      setLiveHoldSec(0);
      if (holdTimerRef.current !== null) window.clearInterval(holdTimerRef.current);
      holdTimerRef.current = window.setInterval(() => {
        setLiveHoldSec((performance.now() - holdMetaRef.current.startedMs) / 1000);
      }, 100);
    } else {
      closeActiveHoldIfAny();
      void videoEl.play().catch(() => {});
    }
  }, [closeActiveHoldIfAny]);

  const jumpToTime = useCallback(
    (sec: number) => {
      blurActiveButton();
      if (!videoRef.current) return;
      if (recStatusRef.current === "recording") {
        pauseRecording();
      }
      const target = Math.max(0, Math.min(videoDuration || 9999, sec));
      videoRef.current.currentTime = target;
      setCurrentTime(target);
    },
    [pauseRecording, videoDuration]
  );

  // Keyboard shortcuts: Space = Pause/Resume (or preview play/pause), H = Hold Screen While I Talk
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = ((e.target as HTMLElement)?.tagName || "").toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select") return;
      if (e.code === "Space") {
        if (recStatusRef.current === "recording") {
          e.preventDefault();
          e.stopPropagation();
          pauseRecording();
        } else if (recStatusRef.current === "paused") {
          e.preventDefault();
          e.stopPropagation();
          void beginCaptureNow();
        }
      } else if (e.key.toLowerCase() === "h" && recStatusRef.current === "recording") {
        e.preventDefault();
        e.stopPropagation();
        toggleHoldScreen();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [beginCaptureNow, pauseRecording, toggleHoldScreen]);

  const handlePrepareMuteVideo = async () => {
    if (!plan?.slug) return;
    setPreparingVideo(true);
    setMicError("");
    try {
      const res = await apiPost<DubState>(`/api/dubbing/${encodeURIComponent(plan.slug)}/prepare-video`, {
        aspectRatio: selectedAspect,
        renderEngine: selectedEngine === "manual" ? "inhouse_animated" : selectedEngine,
      });
      setDubState(res);
      setVideoDuration(res.video_duration || 0);
      setCurrentTime(0);
      showToast(`Mute video ready (${fmtSec(res.video_duration)}). Press Record when ready!`, "success");
      log(`Prepared mute dubbing video for ${plan.slug} (${res.video_duration}s).`);
    } catch (e: any) {
      showToast(e?.message || "Failed to generate mute video", "error");
    } finally {
      setPreparingVideo(false);
    }
  };

  const handleDeleteTake = async (takeId: string) => {
    if (!plan?.slug) return;
    try {
      const res = await apiDelete<{ ok: boolean; takes: DubTake[] }>(
        `/api/dubbing/${encodeURIComponent(plan.slug)}/take/${encodeURIComponent(takeId)}`
      );
      setDubState((prev) => (prev ? { ...prev, takes: res.takes || [] } : prev));
      showToast(takeId === "all" ? "Cleared all dubbing takes." : "Deleted take.", "info");
    } catch (e: any) {
      showToast(e?.message || "Delete failed", "error");
    }
  };

  const handleMuxFinal = async () => {
    if (!plan?.slug) return;
    setMuxing(true);
    try {
      const res = await apiPost<{ ok: boolean; dubbed_video_url: string; duration: number; holds_applied: number; takes_used: number; facecam_applied?: boolean }>(
        `/api/dubbing/${encodeURIComponent(plan.slug)}/mux`,
        {
          polish_audio: polishAudio,
          use_bgm: useBgm,
          bgm_volume: 0.1,
          include_facecam: includeFacecam,
          facecam_shape: facecamShape,
          facecam_position: facecamPosition,
        }
      );
      setDubState((prev) => (prev ? { ...prev, dubbed_video_url: res.dubbed_video_url } : prev));
      showToast(
        `Dubbed video ready (${fmtSec(res.duration)} • ${res.takes_used} take(s)${res.holds_applied ? ` • ${res.holds_applied} hold(s)` : ""})!`,
        "success"
      );
      log(`Exported live-dubbed MP4 -> ${res.dubbed_video_url}`);
    } catch (e: any) {
      showToast(e?.message || "Failed to combine voice and video", "error");
    } finally {
      setMuxing(false);
    }
  };

  const timeline = dubState?.timeline || [];
  const takes = dubState?.takes || [];
  const activeSceneIdx = useMemo(() => {
    if (!timeline.length) return 0;
    const hit = timeline.findIndex((it) => currentTime >= it.start && currentTime < it.end);
    return hit >= 0 ? hit : currentTime >= timeline[timeline.length - 1].end ? timeline.length - 1 : 0;
  }, [timeline, currentTime]);

  const activeScene = timeline[activeSceneIdx];
  const nextScene = timeline[activeSceneIdx + 1];
  const effDur = Math.max(1, videoDuration || dubState?.video_duration || 1);

  return (
    <div id="view-dub" className="view rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#0d1118] p-3.5 sm:p-4 space-y-3 text-xs">
      {/* Compact Single-Row Header Toolbar (keeps the huge video right at the top) */}
      <div className="rounded-xl border border-violet-200 bg-violet-50/70 dark:border-violet-400/30 dark:bg-violet-500/[0.08] px-3 py-2 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <span className="px-2 py-0.5 rounded-full bg-violet-600 text-white text-[10px] font-bold uppercase tracking-wider shrink-0">
            Beta · Live Dub
          </span>
          <select
            value={plan?.slug || ""}
            onChange={(e) => {
              if (e.target.value) void loadSavedProjectBySlug(e.target.value, "dub");
            }}
            className="px-2.5 py-1 rounded-lg bg-white dark:bg-[#05070b] border border-slate-300 dark:border-white/10 text-xs text-slate-900 dark:text-zinc-100 max-w-[260px]"
          >
            <option value="">Choose a project...</option>
            {savedProjects.map((it) => (
              <option key={it.slug} value={it.slug}>
                {it.topic} ({it.scene_count}sc)
              </option>
            ))}
          </select>
          <span className="hidden md:inline-flex items-center gap-1 text-[11px] text-violet-800 dark:text-violet-200">
            <Headphones className="w-3.5 h-3.5" /> Speak freely in Hindi / English
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            id="btnDubToggleFacecam"
            type="button"
            disabled={recStatus !== "idle"}
            onClick={() => setRecordFace((v) => !v)}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border font-semibold text-[11px] transition disabled:opacity-50 ${
              recordFace
                ? "bg-sky-600 border-sky-600 text-white"
                : "bg-white hover:bg-slate-100 border-slate-300 text-slate-700 dark:bg-white/10 dark:border-white/15 dark:text-zinc-200"
            }`}
            title="Optional: also record your webcam face in a bottom-left bubble"
          >
            {recordFace ? <Video className="w-3.5 h-3.5" /> : <VideoOff className="w-3.5 h-3.5" />}
            {recordFace ? "Facecam ON (Bottom-Left)" : "Facecam Off"}
          </button>
          {plan?.slug && (
            <button
              id="btnDubPrepareVideo"
              type="button"
              disabled={preparingVideo || recStatus !== "idle"}
              onClick={() => void handlePrepareMuteVideo()}
              className="px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-700 text-white font-bold text-[11px] disabled:opacity-50"
            >
              {preparingVideo
                ? "Building Mute Video..."
                : dubState?.video_url
                ? "↻ Rebuild Mute Video"
                : "Generate Mute Video (No AI Voice)"}
            </button>
          )}
          {dubState?.video_url && (
            <button
              id="btnToggleDubScript"
              type="button"
              onClick={() => setShowScript((v) => !v)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white hover:bg-slate-100 border border-slate-300 text-slate-800 dark:bg-white/10 dark:hover:bg-white/15 dark:border-white/15 dark:text-zinc-100 font-semibold text-[11px]"
              title={showScript ? "Hide script panel for a full-width cinema screen" : "Show optional script cues on the right"}
            >
              {showScript ? (
                <>
                  <PanelRightClose className="w-3.5 h-3.5" /> Hide Script (Full Screen)
                </>
              ) : (
                <>
                  <PanelRightOpen className="w-3.5 h-3.5" /> Show Script Cues
                </>
              )}
            </button>
          )}
        </div>
      </div>

      {recordFace && (
        <div className="rounded-xl border border-sky-200 dark:border-sky-400/35 bg-sky-50/60 dark:bg-sky-500/[0.06] px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-3">
          <FacecamControlsBar
            compact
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
          <div className="inline-flex items-center gap-1 text-[10.5px]">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 dark:text-zinc-400">
              Preview:
            </span>
            {(["large", "xl"] as const).map((sz) => (
              <button
                key={sz}
                type="button"
                onClick={() => setFacecamPreviewSize(sz)}
                className={`px-2 py-0.5 rounded-md border font-semibold ${
                  facecamPreviewSize === sz
                    ? "bg-sky-600 border-sky-600 text-white"
                    : "bg-white dark:bg-black/30 border-slate-300 dark:border-white/15 text-slate-700 dark:text-zinc-300"
                }`}
              >
                {sz === "large" ? "Large" : "XL"}
              </button>
            ))}
          </div>
          {facecam.cameraError && (
            <div className="w-full rounded-lg border border-amber-300 bg-amber-50 dark:border-amber-400/40 dark:bg-amber-950/30 px-3 py-1.5 text-[11px] text-amber-800 dark:text-amber-200">
              {facecam.cameraError}
            </div>
          )}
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

      {!plan?.slug ? (
        <div className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#090b10] p-12 text-center text-slate-600 dark:text-zinc-400 space-y-2">
          <Film className="w-9 h-9 text-violet-500 mx-auto" />
          <div className="font-bold text-slate-900 dark:text-white text-sm">Select or create a project first</div>
          <p>Pick a project above or create a script in Studio Pro, then watch it full-width while recording your voice.</p>
        </div>
      ) : !dubState?.video_url ? (
        <div className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#090b10] p-10 text-center space-y-3">
          {recordFace && (
            <div className="flex justify-center pb-2">
              <div
                className={`w-60 h-60 overflow-hidden border-4 border-sky-400 shadow-xl bg-black ${
                  facecamShape === "circle" ? "rounded-full" : "rounded-3xl"
                }`}
              >
                {facecam.processedStream ? (
                  <FacecamStreamVideo stream={facecam.processedStream} className="w-full h-full object-cover scale-x-[-1]" />
                ) : (
                  <div className="w-full h-full flex items-center justify-center p-4 text-[11px] text-zinc-300">
                    {facecam.cameraError || "Starting camera preview..."}
                  </div>
                )}
              </div>
            </div>
          )}
          <Film className="w-9 h-9 text-violet-500 mx-auto" />
          <div className="font-bold text-slate-900 dark:text-white text-sm">
            {loadingState ? "Checking project video..." : `Step 1 · Generate a Mute Video (${selectedEngine} · ${selectedAspect})`}
          </div>
          <p className="text-slate-600 dark:text-zinc-400 max-w-lg mx-auto">
            This renders your slides and charts with <strong>no AI voice</strong> so you can watch them on a big screen and explain naturally in Hindi or English.
          </p>
          <button
            type="button"
            disabled={preparingVideo}
            onClick={() => void handlePrepareMuteVideo()}
            className="px-5 py-2.5 rounded-xl bg-violet-600 hover:bg-violet-700 text-white font-bold text-xs disabled:opacity-50"
          >
            {preparingVideo ? "Building Mute Video..." : "Generate Mute Video (No AI Voice)"}
          </button>
        </div>
      ) : (
        <div className="space-y-3">
          {/* CINEMA-SIZED VIDEO PLAYER + OPTIONAL COLLAPSIBLE SCRIPT CUES */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-3 items-stretch">
            <div
              className={`${
                showScript ? "xl:col-span-9" : "xl:col-span-12"
              } rounded-xl border border-slate-300 dark:border-white/15 bg-black overflow-hidden relative flex flex-col justify-center`}
            >
              <video
                ref={videoRef}
                key={dubState.video_url}
                src={dubState.video_url}
                preload="metadata"
                controls={recStatus === "idle"}
                onLoadedMetadata={(e) => {
                  const d = e.currentTarget.duration;
                  if (Number.isFinite(d) && d > 0) setVideoDuration(d);
                }}
                onTimeUpdate={(e) => {
                  const t = e.currentTarget.currentTime || 0;
                  setCurrentTime(t);
                  if (recStatusRef.current === "recording" && !holdMetaRef.current.active) {
                    takeEndRef.current = t;
                  }
                }}
                onEnded={() => {
                  if (recStatusRef.current === "recording") {
                    stopRecording();
                  }
                }}
                className="w-full min-h-[420px] h-[58vh] max-h-[72vh] object-contain bg-black"
              />

              {/* Live Countdown Overlay */}
              {countdown !== null && (
                <div className="absolute inset-0 bg-black/70 flex flex-col items-center justify-center z-20">
                  <div className="text-8xl font-black text-white tabular-nums animate-pulse">{countdown}</div>
                  <div className="text-sm font-semibold text-violet-200 mt-2">Get ready to speak...</div>
                </div>
              )}

              {/* Live Facecam Bubble Preview (visible immediately when Facecam is ON, default bottom-left) */}
              {recordFace && (
                <div
                  className={`absolute bottom-14 z-10 overflow-hidden border-[3px] border-sky-400 shadow-2xl bg-black group ${
                    facecamPosition === "bottom_right" ? "right-4" : "left-4"
                  } ${
                    facecamPreviewSize === "xl" ? "w-64 h-64 sm:w-72 sm:h-72" : "w-48 h-48 sm:w-56 sm:h-56"
                  } ${facecamShape === "circle" ? "rounded-full" : "rounded-2xl"}`}
                >
                  {facecam.processedStream ? (
                    <FacecamStreamVideo
                      stream={facecam.processedStream}
                      className="w-full h-full object-cover scale-x-[-1]"
                    />
                  ) : (
                    <div className="w-full h-full flex items-center justify-center p-3 text-center text-[10.5px] text-zinc-300">
                      {facecam.cameraError || "Starting camera..."}
                    </div>
                  )}
                  <button
                    type="button"
                    onClick={() => setEnlargeOpen(true)}
                    className="absolute top-2 right-2 p-1.5 rounded-full bg-black/70 hover:bg-black text-white opacity-90 sm:opacity-0 sm:group-hover:opacity-100 transition shadow"
                    title="Enlarge Facecam Studio Mirror"
                  >
                    <Maximize2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              )}

              {/* Live Recording / Hold Status Pill */}
              {(recStatus !== "idle" || isHolding) && (
                <div className="absolute top-3 left-3 z-10 flex items-center gap-2">
                  {isHolding ? (
                    <span className="px-3.5 py-1.5 rounded-full bg-amber-400 text-zinc-950 font-extrabold text-xs inline-flex items-center gap-1.5 shadow-lg">
                      <Hand className="w-4 h-4" /> SCREEN HELD +{liveHoldSec.toFixed(1)}s — Keep talking!
                    </span>
                  ) : recStatus === "recording" ? (
                    <span className="px-3.5 py-1.5 rounded-full bg-rose-600 text-white font-extrabold text-xs inline-flex items-center gap-1.5 shadow-lg">
                      <span className="w-2.5 h-2.5 rounded-full bg-white animate-pulse" /> RECORDING · {fmtSec(currentTime)}
                    </span>
                  ) : (
                    <span className="px-3.5 py-1.5 rounded-full bg-slate-800/90 text-white font-bold text-xs inline-flex items-center gap-1.5 shadow-lg">
                      <Pause className="w-4 h-4" /> PAUSED · {fmtSec(currentTime)}
                    </span>
                  )}
                </div>
              )}
            </div>

            {/* Optional Narrow Script Cues Sidebar (25% width, easily hidden for 100% video) */}
            {showScript && (
              <div className="xl:col-span-3 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#090b10] p-3 flex flex-col justify-between gap-2 max-h-[72vh]">
                <div className="space-y-2 flex-1 min-h-0 flex flex-col">
                  <div className="flex items-center justify-between gap-1 border-b border-slate-200 dark:border-white/10 pb-2 shrink-0">
                    <div className="min-w-0">
                      <div className="text-[10px] font-bold uppercase tracking-wider text-violet-700 dark:text-violet-300">
                        Scene {activeScene ? activeScene.scene_index + 1 : 1} / {Math.max(1, timeline.length)}
                      </div>
                      <div className="font-bold text-slate-900 dark:text-white text-[11px] truncate">
                        {activeScene?.title || "Script Cue"}
                      </div>
                    </div>
                    <div className="flex items-center gap-1 shrink-0">
                      <button
                        type="button"
                        onClick={() => setFontSizePx((s) => Math.max(13, s - 2))}
                        className="px-1.5 py-0.5 rounded bg-white dark:bg-white/10 border border-slate-300 dark:border-white/10 text-[10px] font-bold"
                      >
                        A-
                      </button>
                      <button
                        type="button"
                        onClick={() => setFontSizePx((s) => Math.min(26, s + 2))}
                        className="px-1.5 py-0.5 rounded bg-white dark:bg-white/10 border border-slate-300 dark:border-white/10 text-[10px] font-bold"
                      >
                        A+
                      </button>
                    </div>
                  </div>

                  {/* Teleprompter Translator Pills (EN Original | Hindi | Hinglish) */}
                  <div className="flex flex-wrap items-center gap-1 shrink-0">
                    {(
                      [
                        ["orig", "Original"],
                        ["hi", "हिंदी"],
                        ["hinglish", "Hinglish"],
                      ] as const
                    ).map(([code, lbl]) => (
                      <button
                        key={code}
                        id={`btnDubPromptLang_${code}`}
                        type="button"
                        disabled={translatingLang !== null}
                        onClick={() => void switchPromptLang(code)}
                        className={`px-2 py-0.5 rounded-md text-[10.5px] font-semibold border transition ${
                          promptLang === code
                            ? "bg-violet-600 border-violet-600 text-white"
                            : "bg-white dark:bg-black/30 border-slate-300 dark:border-white/10 text-slate-700 dark:text-zinc-300 hover:border-violet-400"
                        }`}
                      >
                        {translatingLang === code ? "Translating..." : lbl}
                      </button>
                    ))}
                    {promptLang !== "orig" && (
                      <button
                        type="button"
                        disabled={translatingLang !== null}
                        onClick={() => void switchPromptLang(promptLang, true)}
                        className="px-1.5 py-0.5 rounded-md text-[10.5px] bg-white dark:bg-black/30 border border-slate-300 dark:border-white/10 text-slate-600 dark:text-zinc-300 hover:border-violet-400"
                        title="Re-translate teleprompter"
                      >
                        ↻
                      </button>
                    )}
                  </div>

                  <div
                    style={{ fontSize: `${fontSizePx}px` }}
                    className="rounded-lg bg-white dark:bg-[#05070b] border border-slate-200 dark:border-white/10 p-3 text-slate-900 dark:text-zinc-100 leading-relaxed flex-1 overflow-y-auto font-medium"
                  >
                    {activeScene
                      ? getScenePromptText(activeScene.scene_index, activeScene.narration || "Speak naturally about what you see on screen.")
                      : "Speak naturally about what you see on screen."}
                  </div>
                </div>

                {nextScene && (
                  <div className="rounded-lg bg-white/70 dark:bg-white/[0.04] border border-slate-200 dark:border-white/[0.08] px-2.5 py-2 text-[10.5px] text-slate-600 dark:text-zinc-400 shrink-0">
                    <span className="font-bold text-slate-800 dark:text-zinc-200">
                      Next (S{nextScene.scene_index + 1} @ {fmtSec(nextScene.start)}):
                    </span>{" "}
                    <span className="line-clamp-2">{getScenePromptText(nextScene.scene_index, nextScene.narration)}</span>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Slim 1-Line Cue Strip when full-width video mode hides the sidebar */}
          {!showScript && activeScene && (
            <div className="rounded-lg bg-slate-50 dark:bg-[#090b10] border border-slate-200 dark:border-white/10 px-3 py-1.5 flex items-center justify-between gap-2 text-[11px]">
              <div className="flex items-center gap-2 min-w-0 truncate">
                <span className="font-mono font-bold text-violet-700 dark:text-violet-300 shrink-0">
                  Scene {activeScene.scene_index + 1}/{timeline.length} · {activeScene.title}
                </span>
                <span className="text-slate-400">—</span>
                <span className="text-slate-700 dark:text-zinc-300 truncate">
                  {getScenePromptText(activeScene.scene_index, activeScene.narration)}
                </span>
              </div>
              <div className="flex items-center gap-1 shrink-0">
                {(
                  [
                    ["orig", "EN/Orig"],
                    ["hi", "हिंदी"],
                    ["hinglish", "Hinglish"],
                  ] as const
                ).map(([code, lbl]) => (
                  <button
                    key={code}
                    type="button"
                    disabled={translatingLang !== null}
                    onClick={() => void switchPromptLang(code)}
                    className={`px-1.5 py-0.5 rounded text-[10px] font-semibold border ${
                      promptLang === code
                        ? "bg-violet-600 border-violet-600 text-white"
                        : "bg-white dark:bg-black/30 border-slate-300 dark:border-white/10 text-slate-600 dark:text-zinc-300"
                    }`}
                  >
                    {translatingLang === code ? "..." : lbl}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Compact Controls + Mic Level Bar */}
          <div className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#090b10] p-3 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                {recStatus === "idle" && (
                  <button
                    id="btnDubRecord"
                    type="button"
                    disabled={countdown !== null || uploadingTake}
                    onClick={startWithCountdown}
                    className="inline-flex items-center gap-2 px-5 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-bold text-xs shadow-sm disabled:opacity-50"
                  >
                    <Mic className="w-4 h-4" />
                    {uploadingTake ? "Saving Take..." : "Record From Here (3-2-1)"}
                  </button>
                )}

                {recStatus === "recording" && (
                  <>
                    <button
                      id="btnDubPause"
                      type="button"
                      onClick={pauseRecording}
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-900 dark:bg-white dark:hover:bg-zinc-200 text-white dark:text-zinc-950 font-bold text-xs"
                    >
                      <Pause className="w-4 h-4" /> Pause (Space)
                    </button>
                    <button
                      id="btnDubHoldFrame"
                      type="button"
                      onClick={toggleHoldScreen}
                      className={`inline-flex items-center gap-1.5 px-4 py-2 rounded-xl font-bold text-xs border transition ${
                        isHolding
                          ? "bg-amber-400 border-amber-500 text-zinc-950"
                          : "bg-amber-50 hover:bg-amber-100 border-amber-300 text-amber-900 dark:bg-amber-500/20 dark:border-amber-400/50 dark:text-amber-200"
                      }`}
                    >
                      <Hand className="w-4 h-4" />
                      {isHolding ? "Continue Video (H)" : "Hold Screen While I Talk (H)"}
                    </button>
                    <button
                      id="btnDubStop"
                      type="button"
                      onClick={stopRecording}
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs"
                    >
                      <Square className="w-3.5 h-3.5 fill-current" /> Stop &amp; Save
                    </button>
                  </>
                )}

                {recStatus === "paused" && (
                  <>
                    <button
                      id="btnDubResume"
                      type="button"
                      onClick={() => void beginCaptureNow()}
                      className="inline-flex items-center gap-1.5 px-5 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-bold text-xs"
                    >
                      <Play className="w-4 h-4 fill-current" /> Resume (Space)
                    </button>
                    <button
                      type="button"
                      onClick={stopRecording}
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs"
                    >
                      <Square className="w-3.5 h-3.5 fill-current" /> Done Recording
                    </button>
                  </>
                )}

                <button
                  type="button"
                  onClick={() => jumpToTime(currentTime - 5)}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white hover:bg-slate-100 border border-slate-300 text-slate-800 dark:bg-white/10 dark:hover:bg-white/15 dark:border-white/10 dark:text-zinc-200 font-semibold text-xs"
                >
                  <RotateCcw className="w-3.5 h-3.5" /> Back 5s
                </button>
              </div>

              <div className="flex items-center gap-3 font-mono text-[11px] text-slate-600 dark:text-zinc-400">
                {recStatus === "recording" && (
                  <div className="flex items-center gap-1.5">
                    <span>Mic</span>
                    <div className="w-24 h-2 rounded-full bg-slate-200 dark:bg-black/60 overflow-hidden">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-emerald-500 via-amber-400 to-rose-500 transition-all duration-75"
                        style={{ width: `${Math.max(4, micLevel)}%` }}
                      />
                    </div>
                  </div>
                )}
                <span>
                  {fmtSec(currentTime)} / {fmtSec(effDur)}
                </span>
              </div>
            </div>

            {/* Visual Timeline Bar */}
            <div
              className="relative h-3.5 rounded-full bg-slate-200 dark:bg-black/60 border border-slate-300 dark:border-white/10 overflow-hidden cursor-pointer"
              onClick={(e) => {
                const rect = e.currentTarget.getBoundingClientRect();
                const pct = Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width)));
                jumpToTime(pct * effDur);
              }}
            >
              {takes.map((t) => {
                const leftPct = (t.start_sec / effDur) * 100;
                const widthPct = Math.max(0.8, ((t.end_sec - t.start_sec) / effDur) * 100);
                return (
                  <div
                    key={t.id}
                    className="absolute top-0 bottom-0 bg-emerald-500/80"
                    style={{ left: `${leftPct}%`, width: `${Math.min(100 - leftPct, widthPct)}%` }}
                    title={`Take: ${fmtSec(t.start_sec)} → ${fmtSec(t.end_sec)}`}
                  />
                );
              })}
              {takes.flatMap((t) =>
                (t.holds || []).map((h, hi) => (
                  <div
                    key={`${t.id}_h_${hi}`}
                    className="absolute top-0 bottom-0 w-1 bg-amber-400"
                    style={{ left: `${Math.min(99.5, (h.at_sec / effDur) * 100)}%` }}
                    title={`Screen held +${h.duration_sec}s @ ${fmtSec(h.at_sec)}`}
                  />
                ))
              )}
              <div
                className="absolute top-0 bottom-0 w-0.5 bg-rose-600 dark:bg-white shadow"
                style={{ left: `${Math.min(99.5, (currentTime / effDur) * 100)}%` }}
              />
            </div>

            {/* Scene Chapter Pills */}
            <div className="flex flex-wrap gap-1.5">
              {timeline.map((sc) => {
                const isAct = sc.scene_index === activeSceneIdx;
                return (
                  <button
                    key={sc.scene_index}
                    type="button"
                    onClick={() => jumpToTime(sc.start)}
                    className={`px-2 py-0.5 rounded-md border text-[10.5px] font-mono transition ${
                      isAct
                        ? "bg-violet-600 border-violet-600 text-white font-bold"
                        : "bg-white dark:bg-black/30 border-slate-300 dark:border-white/10 text-slate-700 dark:text-zinc-300 hover:border-violet-400"
                    }`}
                  >
                    S{sc.scene_index + 1} · {fmtSec(sc.start)}
                  </button>
                );
              })}
            </div>

            {micError && (
              <div className="rounded-lg border border-amber-300 bg-amber-50 dark:border-amber-400/40 dark:bg-amber-950/30 px-3 py-1.5 text-[11px] text-amber-800 dark:text-amber-200">
                {micError}
              </div>
            )}
            {lastTakeNotice && (
              <div className="text-[11px] font-semibold text-emerald-700 dark:text-emerald-300">{lastTakeNotice}</div>
            )}

            {/* Saved Takes */}
            {takes.length > 0 && (
              <div className="pt-2 border-t border-slate-200 dark:border-white/10 space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-bold text-slate-700 dark:text-zinc-300">
                    Recorded Takes ({takes.length}) — later takes overwrite overlapping times
                  </span>
                  <button
                    type="button"
                    onClick={() => void handleDeleteTake("all")}
                    className="text-[11px] text-rose-600 dark:text-rose-300 hover:underline font-semibold"
                  >
                    Clear All
                  </button>
                </div>
                <div className="space-y-1 max-h-36 overflow-y-auto">
                  {takes.map((t, idx) => (
                    <div
                      key={t.id}
                      className="rounded-lg bg-white dark:bg-black/30 border border-slate-200 dark:border-white/10 px-3 py-1 flex flex-wrap items-center justify-between gap-2"
                    >
                      <div className="text-[11px] text-slate-700 dark:text-zinc-300 font-mono">
                        <strong>Take {idx + 1}:</strong> {fmtSec(t.start_sec)} → {fmtSec(t.end_sec)} ({t.audio_duration}s)
                        {t.holds?.length > 0 && (
                          <span className="ml-2 text-amber-700 dark:text-amber-300">· {t.holds.length} hold(s)</span>
                        )}
                        {t.has_facecam && (
                          <span className="ml-2 text-sky-700 dark:text-sky-300">· 📹 Facecam</span>
                        )}
                      </div>
                      <div className="flex items-center gap-2">
                        <audio controls src={t.audio_url} className="h-7" />
                        <button
                          type="button"
                          onClick={() => void handleDeleteTake(t.id)}
                          className="p-1 rounded bg-rose-50 dark:bg-rose-500/15 text-rose-600 dark:text-rose-300 hover:bg-rose-100"
                          title="Delete take"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Step 3: Combine & Export */}
          <div className="rounded-xl border border-emerald-200 dark:border-emerald-400/35 bg-emerald-50/60 dark:bg-emerald-500/[0.06] p-3.5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-4 text-[11px] text-slate-700 dark:text-zinc-300">
                <span className="font-bold text-slate-900 dark:text-white inline-flex items-center gap-1.5 text-xs">
                  <Sparkles className="w-4 h-4 text-emerald-600 dark:text-emerald-300" />
                  Combine My Voice + Video
                </span>
                <label className="inline-flex items-center gap-1.5 cursor-pointer">
                  <input type="checkbox" checked={polishAudio} onChange={(e) => setPolishAudio(e.target.checked)} />
                  <span>Polish voice (-16 LUFS)</span>
                </label>
                <label className="inline-flex items-center gap-1.5 cursor-pointer">
                  <input type="checkbox" checked={useBgm} onChange={(e) => setUseBgm(e.target.checked)} />
                  <span>Soft background music</span>
                </label>
                {takes.some((t) => Boolean(t.has_facecam)) && (
                  <>
                    <label className="inline-flex items-center gap-1.5 cursor-pointer text-sky-700 dark:text-sky-300 font-semibold">
                      <input type="checkbox" checked={includeFacecam} onChange={(e) => setIncludeFacecam(e.target.checked)} />
                      <span>Facecam overlay</span>
                    </label>
                    <select
                      value={facecamPosition}
                      onChange={(e) => setFacecamPosition(e.target.value === "bottom_right" ? "bottom_right" : "bottom_left")}
                      className="px-2 py-0.5 rounded bg-white dark:bg-[#05070b] border border-slate-300 dark:border-white/15 text-[11px]"
                    >
                      <option value="bottom_left">Bottom-Left</option>
                      <option value="bottom_right">Bottom-Right</option>
                    </select>
                    <select
                      value={facecamShape}
                      onChange={(e) => setFacecamShape(e.target.value === "rounded" ? "rounded" : "circle")}
                      className="px-2 py-0.5 rounded bg-white dark:bg-[#05070b] border border-slate-300 dark:border-white/15 text-[11px]"
                    >
                      <option value="circle">Circle</option>
                      <option value="rounded">Rounded</option>
                    </select>
                  </>
                )}
              </div>
              <button
                id="btnDubExport"
                type="button"
                disabled={muxing || !takes.length || recStatus !== "idle"}
                onClick={() => void handleMuxFinal()}
                className="px-5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-extrabold text-xs disabled:opacity-50"
              >
                {muxing ? "Combining Voice & Video..." : "Combine My Voice + Video"}
              </button>
            </div>

            {dubState.dubbed_video_url && (
              <div className="pt-3 border-t border-emerald-200 dark:border-emerald-400/20 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-emerald-800 dark:text-emerald-300">Your Dubbed Video Is Ready</span>
                  <a
                    href={dubState.dubbed_video_url}
                    download
                    className="px-3 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-[11px]"
                  >
                    ⬇ Download Dubbed MP4
                  </a>
                </div>
                <video
                  key={dubState.dubbed_video_url}
                  controls
                  src={dubState.dubbed_video_url}
                  className="w-full max-w-4xl max-h-[520px] rounded-xl bg-black border border-slate-200 dark:border-white/10"
                />
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => moveRenderedVideoToCritic(dubState.dubbed_video_url, plan.slug, "create")}
                    className="px-3.5 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white font-bold text-[11px]"
                  >
                    Move to Critic Audit →
                  </button>
                  <button
                    type="button"
                    onClick={() => showView("8", "create")}
                    className="px-3.5 py-1.5 rounded-lg bg-white hover:bg-slate-100 border border-slate-300 text-slate-800 dark:bg-white/10 dark:hover:bg-white/15 dark:border-white/10 dark:text-zinc-100 font-semibold text-[11px]"
                  >
                    Packaging &amp; Export →
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
