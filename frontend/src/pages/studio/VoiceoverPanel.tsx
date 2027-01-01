import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Mic,
  Pencil,
  Square,
  Trash2,
  Upload,
  Wand2,
} from "lucide-react";
import { apiDelete, apiGet, apiPost, apiUpload } from "../../api/client";
import { useStudio } from "../../context/StudioContext";
import type { VoiceSegment } from "../../types/studio";

type VoiceTab = "record" | "tts";
type VoiceLang = "en" | "hi" | "mixed";

function getSegSceneIndex(seg: VoiceSegment, fallbackIdx: number): number {
  if (typeof seg.scene_index === "number" && Number.isFinite(seg.scene_index)) {
    return seg.scene_index;
  }
  const m = String(seg.clip || "").match(/^(\d+)\./);
  if (m) return Math.max(0, Number(m[1]) - 1);
  if (typeof seg.id === "number" && Number.isFinite(seg.id)) return Math.max(0, seg.id - 1);
  return fallbackIdx;
}

function formatTimer(sec: number): string {
  const s = Math.max(0, sec);
  const mm = Math.floor(s / 60);
  const ss = Math.floor(s % 60);
  const tenths = Math.floor((s - Math.floor(s)) * 10);
  return `${String(mm).padStart(2, "0")}:${String(ss).padStart(2, "0")}.${tenths}`;
}

function pickSupportedAudioMime(): string {
  if (typeof MediaRecorder === "undefined" || typeof MediaRecorder.isTypeSupported !== "function") {
    return "";
  }
  const candidates = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/ogg;codecs=opus",
    "audio/mp4",
  ];
  for (const c of candidates) {
    if (MediaRecorder.isTypeSupported(c)) return c;
  }
  return "";
}

function extForMime(mime: string): string {
  const low = (mime || "").toLowerCase();
  if (low.includes("mp4") || low.includes("m4a")) return ".m4a";
  if (low.includes("ogg")) return ".ogg";
  if (low.includes("wav")) return ".wav";
  if (low.includes("mpeg") || low.includes("mp3")) return ".mp3";
  return ".webm";
}

export const VoiceoverPanel: React.FC = () => {
  const {
    plan,
    setPlan,
    selectedVoice,
    setSelectedVoice,
    selectedLanguage,
    setSelectedLanguage,
    voiceSegments,
    setVoiceSegments,
    savedProjects,
    loadSavedProjectBySlug,
    runWithBusyLock,
    busyTask,
    stopActiveStudioTask,
    showView,
    showToast,
    log,
  } = useStudio();

  const [modeTab, setModeTab] = useState<VoiceTab>("record");
  const [voiceLang, setVoiceLang] = useState<VoiceLang>("en");
  const [activeSceneIdx, setActiveSceneIdx] = useState(0);
  const [fontSizePx, setFontSizePx] = useState(22);
  const [autoAdvance, setAutoAdvance] = useState(true);
  const [preserveRecorded, setPreserveRecorded] = useState(true);

  const [editingScript, setEditingScript] = useState(false);
  const [scriptDraft, setScriptDraft] = useState("");
  const [savingScript, setSavingScript] = useState(false);

  const [isRecording, setIsRecording] = useState(false);
  const [recSeconds, setRecSeconds] = useState(0);
  const [micLevel, setMicLevel] = useState(0);
  const [micError, setMicError] = useState("");
  const [uploadingIdx, setUploadingIdx] = useState<number | null>(null);
  const [mastering, setMastering] = useState(false);

  const [lexiconText, setLexiconText] = useState("");
  const [lexSaving, setLexSaving] = useState(false);

  const [promptLang, setPromptLang] = useState<"orig" | "hi" | "hinglish">("orig");
  const [translations, setTranslations] = useState<Record<string, string[]>>({});
  const [translatingLang, setTranslatingLang] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const timerRef = useRef<number | null>(null);
  const startedAtRef = useRef<number>(0);
  const chunksRef = useRef<Blob[]>([]);
  const cancelTakeRef = useRef<boolean>(false);
  const uploadInputRef = useRef<HTMLInputElement | null>(null);
  const boothRef = useRef<HTMLDivElement | null>(null);

  const scenes = plan?.scenes || [];

  // Map voiceSegments by 0-based scene index
  const segByIdx = useMemo(() => {
    const map = new Map<number, VoiceSegment>();
    voiceSegments.forEach((seg, pos) => {
      map.set(getSegSceneIndex(seg, pos), seg);
    });
    return map;
  }, [voiceSegments]);

  const recordedCount = useMemo(
    () =>
      scenes.filter((_, idx) => {
        const s = segByIdx.get(idx);
        return s && (s.source || "").toLowerCase() === "recorded";
      }).length,
    [scenes, segByIdx]
  );

  const readyCount = useMemo(
    () => scenes.filter((_, idx) => segByIdx.has(idx)).length,
    [scenes, segByIdx]
  );

  const totalAudioSec = useMemo(
    () =>
      Array.from(segByIdx.values()).reduce((sum, s) => sum + (Number(s.audio_duration) || 0), 0),
    [segByIdx]
  );

  useEffect(() => {
    apiGet<{ lexicon_text?: string }>("/api/module5/lexicon")
      .then((res) => setLexiconText(res.lexicon_text || ""))
      .catch(() => {});
  }, []);

  // Sync default language with plan / studio language
  useEffect(() => {
    const raw = String(plan?.language || selectedLanguage || "en").toLowerCase();
    if (raw === "mixed" || raw === "hinglish" || raw === "hi-en") setVoiceLang("mixed");
    else if (raw === "hi" || raw.startsWith("hi")) setVoiceLang("hi");
    else setVoiceLang("en");
  }, [plan?.slug, plan?.language, selectedLanguage]);

  // Load cached teleprompter translations from active plan
  useEffect(() => {
    setPromptLang("orig");
    setTranslations((plan?.teleprompter_translations as Record<string, string[]>) || {});
  }, [plan?.slug]);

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
      const res = await apiPost<{ ok: boolean; lines: string[] }>(
        "/api/module5/translate-teleprompter",
        { slug: plan.slug, target_language: lang, force }
      );
      const nextMap = { ...translations, [lang]: res.lines || [] };
      setTranslations(nextMap);
      setPlan({ ...plan, teleprompter_translations: nextMap });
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

  // Keep activeSceneIdx in range when switching projects
  useEffect(() => {
    if (scenes.length === 0) {
      setActiveSceneIdx(0);
    } else if (activeSceneIdx >= scenes.length) {
      setActiveSceneIdx(scenes.length - 1);
    }
  }, [scenes.length, activeSceneIdx]);

  // Sync inline script draft when changing scene
  useEffect(() => {
    const sc = scenes[activeSceneIdx];
    setScriptDraft(sc?.narration || "");
    setEditingScript(false);
    setMicError("");
  }, [plan?.slug, activeSceneIdx, scenes[activeSceneIdx]?.narration]);

  const cleanupRecorderResources = useCallback(() => {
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
    setIsRecording(false);
  }, []);

  useEffect(() => {
    return () => {
      cancelTakeRef.current = true;
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
        try {
          mediaRecorderRef.current.stop();
        } catch {}
      }
      cleanupRecorderResources();
    };
  }, [cleanupRecorderResources]);

  const uploadSceneAudioBlob = async (sceneIdx: number, blob: Blob, filename: string) => {
    if (!plan) return;
    setUploadingIdx(sceneIdx);
    setMicError("");
    try {
      const fd = new FormData();
      fd.append("file", blob, filename);
      fd.append("language", voiceLang);
      const editedText = editingScript && sceneIdx === activeSceneIdx ? scriptDraft.trim() : "";
      if (editedText) {
        fd.append("narration", editedText);
      }

      const res = await apiUpload<any>(
        `/api/module5/voiceover/record/${encodeURIComponent(plan.slug)}/${sceneIdx}`,
        fd
      );
      setVoiceSegments(res.segments || []);
      if (editedText) {
        const updatedScenes = plan.scenes.map((sc, i) => (i === sceneIdx ? { ...sc, narration: editedText } : sc));
        setPlan({ ...plan, scenes: updatedScenes, language: voiceLang, voiceover_segments: res.segments || [] });
        setEditingScript(false);
      } else {
        setPlan({ ...plan, language: voiceLang, voiceover_segments: res.segments || [] });
      }
      const durStr = res.segment?.audio_duration ?? 0;
      log(`Recorded Scene ${sceneIdx + 1} voice (${voiceLang.toUpperCase()}, ${durStr}s).`);
      if (res.master_audio_url) {
        showToast(`All ${scenes.length} scenes ready — master voiceover built automatically!`, "success");
      } else {
        showToast(`Saved your voice for Scene ${sceneIdx + 1} (${durStr}s).`, "success");
      }

      // Optionally advance to the next unrecorded scene
      if (autoAdvance && scenes.length > 1) {
        const updatedMap = new Map<number, VoiceSegment>();
        (res.segments || []).forEach((s: VoiceSegment, pos: number) => {
          updatedMap.set(getSegSceneIndex(s, pos), s);
        });
        let nextIdx = -1;
        for (let offset = 1; offset < scenes.length; offset++) {
          const cand = (sceneIdx + offset) % scenes.length;
          const existing = updatedMap.get(cand);
          if (!existing || (existing.source || "").toLowerCase() !== "recorded") {
            nextIdx = cand;
            break;
          }
        }
        if (nextIdx >= 0) {
          setActiveSceneIdx(nextIdx);
        }
      }
    } catch (e: any) {
      const msg = e?.message || "Failed to save recorded audio.";
      setMicError(msg);
      showToast(msg, "error");
    } finally {
      setUploadingIdx(null);
    }
  };

  const startRecording = async () => {
    if (!plan || !scenes[activeSceneIdx]) {
      showToast("Generate or load a script with scenes first.", "warning");
      return;
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setMicError(
        "Microphone recording is not available in this browser context. Use 'Upload Audio' below to attach a phone or external recording."
      );
      return;
    }

    setMicError("");
    cancelTakeRef.current = false;
    chunksRef.current = [];
    const targetSceneIdx = activeSceneIdx;

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      mediaStreamRef.current = stream;

      // Live input level meter via Web Audio API
      try {
        const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
        if (AudioCtx) {
          const ctx = new AudioCtx();
          audioCtxRef.current = ctx;
          const src = ctx.createMediaStreamSource(stream);
          const analyser = ctx.createAnalyser();
          analyser.fftSize = 256;
          src.connect(analyser);
          const data = new Uint8Array(analyser.frequencyBinCount);
          const tickLevel = () => {
            analyser.getByteFrequencyData(data);
            let sum = 0;
            for (let i = 0; i < data.length; i++) sum += data[i];
            const avg = sum / Math.max(1, data.length);
            setMicLevel(Math.min(100, Math.round((avg / 140) * 100)));
            rafRef.current = window.requestAnimationFrame(tickLevel);
          };
          rafRef.current = window.requestAnimationFrame(tickLevel);
        }
      } catch {
        // Level meter is optional; continue recording without it.
      }

      const mime = pickSupportedAudioMime();
      const recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data);
      };

      recorder.onstop = () => {
        const wasCancelled = cancelTakeRef.current;
        const usedMime = recorder.mimeType || mime || "audio/webm";
        const recordedBlob = new Blob(chunksRef.current, { type: usedMime });
        chunksRef.current = [];
        cleanupRecorderResources();
        if (wasCancelled) {
          showToast("Recording take discarded.", "info");
          return;
        }
        if (recordedBlob.size < 64) {
          setMicError("Recording was too short or empty. Please try again.");
          return;
        }
        const fname = `scene_${targetSceneIdx + 1}${extForMime(usedMime)}`;
        void uploadSceneAudioBlob(targetSceneIdx, recordedBlob, fname);
      };

      recorder.start(250);
      startedAtRef.current = Date.now();
      setRecSeconds(0);
      setIsRecording(true);
      timerRef.current = window.setInterval(() => {
        setRecSeconds((Date.now() - startedAtRef.current) / 1000);
      }, 100);
    } catch (err: any) {
      cleanupRecorderResources();
      const msg =
        err?.name === "NotAllowedError"
          ? "Microphone access was denied by the browser. Allow microphone access or use 'Upload Audio' to attach a recording."
          : err?.name === "NotFoundError"
          ? "No microphone detected on this device. Connect a mic or use 'Upload Audio' to attach a recording."
          : `Could not start microphone: ${err?.message || "Unknown error"}. You can also use 'Upload Audio'.`;
      setMicError(msg);
      showToast(msg, "warning");
    }
  };

  const stopAndSaveRecording = () => {
    cancelTakeRef.current = false;
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    } else {
      cleanupRecorderResources();
    }
  };

  const cancelRecording = () => {
    cancelTakeRef.current = true;
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    } else {
      cleanupRecorderResources();
    }
  };

  const handleFileUpload = (file?: File | null) => {
    if (!file || !plan) return;
    void uploadSceneAudioBlob(activeSceneIdx, file, file.name);
    if (uploadInputRef.current) uploadInputRef.current.value = "";
  };

  const handleDeleteTake = async (sceneIdx: number) => {
    if (!plan) return;
    try {
      const res = await apiDelete<any>(
        `/api/module5/voiceover/record/${encodeURIComponent(plan.slug)}/${sceneIdx}`
      );
      setVoiceSegments(res.segments || []);
      setPlan({ ...plan, voiceover_segments: res.segments || [] });
      showToast(`Removed audio for Scene ${sceneIdx + 1}.`, "info");
    } catch (e: any) {
      showToast(e?.message || "Failed to delete audio", "error");
    }
  };

  const saveInlineScript = async () => {
    if (!plan || !scenes[activeSceneIdx]) return;
    const trimmed = scriptDraft.trim();
    if (!trimmed) {
      showToast("Scene narration cannot be empty.", "warning");
      return;
    }
    setSavingScript(true);
    try {
      const updated = scenes.map((sc, i) => (i === activeSceneIdx ? { ...sc, narration: trimmed } : sc));
      await apiPost(`/api/projects/${encodeURIComponent(plan.slug)}/script`, {
        topic: plan.topic || "",
        context: plan.context || "",
        scenes: updated,
      });
      setPlan({ ...plan, scenes: updated });
      setEditingScript(false);
      showToast(`Updated Scene ${activeSceneIdx + 1} script.`, "success");
    } catch (e: any) {
      showToast(e?.message || "Failed to save script edit", "error");
    } finally {
      setSavingScript(false);
    }
  };

  const handleMasterVoiceover = async (fillMissing: boolean) => {
    if (!plan) return;
    setMastering(true);
    try {
      const res = await apiPost<any>("/api/module5/voiceover/master", {
        slug: plan.slug,
        fill_missing_with_tts: fillMissing,
        voice: selectedVoice,
        lexicon_text: lexiconText,
      });
      setVoiceSegments(res.segments || []);
      setPlan({ ...plan, voiceover_segments: res.segments || [] });
      const filledCount = (res.filled_with_tts || []).length;
      showToast(
        filledCount > 0
          ? `Filled ${filledCount} missing scene(s) with AI & mastered full track (${res.total_duration}s)!`
          : `Master voiceover ready (${res.total_duration}s)!`,
        "success"
      );
      log(`Mastered voiceover for ${plan.slug} (${res.total_duration}s).`);
    } catch (e: any) {
      showToast(e?.message || "Failed to master voiceover", "error");
    } finally {
      setMastering(false);
    }
  };

  const generateVoiceover = async () => {
    if (!plan) {
      showToast("Generate a script in Script & Prompts first.", "warning");
      return;
    }
    await runWithBusyLock(
      "Generating Voiceover...",
      preserveRecorded && recordedCount > 0
        ? `Keeping ${recordedCount} recorded scene(s) & synthesizing AI TTS for remaining scenes...`
        : `Synthesizing Edge-TTS (${selectedVoice}) across ${plan.scenes.length} scenes...`,
      async ({ taskId, signal }) => {
        const res = await apiPost<any>(
          "/api/module5/voiceover",
          {
            slug: plan.slug,
            voice: selectedVoice,
            scenes: plan.scenes,
            lexicon_text: lexiconText,
            preserve_recorded: preserveRecorded,
          },
          { taskId, signal }
        );
        setVoiceSegments(res.segments || []);
        setPlan({ ...plan, voiceover_segments: res.segments || [] });
        showToast(`Synced ${(res.segments || []).length} AI voiceover track(s)!`, "success");
        log(`Synced ${(res.segments || []).length} voiceover tracks.`);
      },
      { stepViewId: "5", actionName: "Voiceover Sync", retryFn: () => void generateVoiceover() }
    );
  };

  const saveLexicon = async () => {
    setLexSaving(true);
    try {
      await apiPost("/api/module5/lexicon", { lexicon_text: lexiconText });
      showToast("Pronunciation lexicon saved.", "success");
    } catch (e: any) {
      showToast(e?.message || "Failed to save lexicon", "error");
    } finally {
      setLexSaving(false);
    }
  };

  const handleLangChange = (next: VoiceLang) => {
    setVoiceLang(next);
    if (next === "hi") {
      setSelectedLanguage("hi");
      if (!selectedVoice.startsWith("hi-")) setSelectedVoice("hi-IN-MadhurNeural");
    } else if (next === "mixed") {
      setSelectedLanguage("hinglish");
      if (!selectedVoice.startsWith("en-IN-")) setSelectedVoice("en-IN-PrabhatNeural");
    } else if (next === "en") {
      setSelectedLanguage("en");
      if (selectedVoice.startsWith("hi-") || selectedVoice.startsWith("en-IN-")) {
        setSelectedVoice("en-US-AndrewNeural");
      }
    }
  };

  const activeScene = scenes[activeSceneIdx];
  const activeSeg = segByIdx.get(activeSceneIdx);
  const activeWords = (activeScene?.narration || "").trim().split(/\s+/).filter(Boolean).length;
  const estSec = Math.max(2, Math.round(activeWords / 2.3));
  const missingCount = Math.max(0, scenes.length - readyCount);

  return (
    <div id="view-5" className="view glass-card p-5 space-y-4">
      {/* Project Picker */}
      <div className="glass-card-inner px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="text-[11px] font-semibold text-teal-300 shrink-0">Load Voiceover Project</span>
        <select
          value={plan?.slug || ""}
          onChange={(e) => {
            if (e.target.value) void loadSavedProjectBySlug(e.target.value, "5");
          }}
          className="flex-1 min-w-[200px] px-2.5 py-1.5 rounded-lg bg-[#05070b] border border-white/10 text-xs text-zinc-100"
        >
          <option value="">Choose a saved project...</option>
          {savedProjects.map((it) => (
            <option key={it.slug} value={it.slug}>
              {it.topic} ({it.scene_count}sc)
            </option>
          ))}
        </select>
      </div>

      {/* Header Status + Primary Mode Switcher */}
      <div className="glass-card-inner p-3 flex flex-col lg:flex-row lg:items-center justify-between gap-3 text-xs">
        <div className="space-y-1">
          <div>
            <span className="text-zinc-400">Active Script:</span>
            <strong className="text-teal-300 ml-1">
              {plan ? `${plan.topic} (${scenes.length} scenes)` : "Synthesize or load a script first"}
            </strong>
          </div>
          {scenes.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 text-[11px] text-zinc-400">
              <span>
                <strong className="text-emerald-300">{recordedCount}</strong>/{scenes.length} your voice
              </span>
              <span>•</span>
              <span>
                <strong className="text-sky-300">{readyCount}</strong>/{scenes.length} total audio ready
              </span>
              {totalAudioSec > 0 && (
                <>
                  <span>•</span>
                  <span className="font-mono text-zinc-300">{formatTimer(totalAudioSec)} total</span>
                </>
              )}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg bg-black/40 border border-white/10 p-0.5">
            <button
              id="tabVoiceRecord"
              type="button"
              onClick={() => setModeTab("record")}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold transition ${
                modeTab === "record"
                  ? "bg-teal-400 text-zinc-950"
                  : "text-zinc-300 hover:text-white"
              }`}
            >
              <Mic className="w-3.5 h-3.5" /> Record My Voice
            </button>
            <button
              id="tabVoiceTts"
              type="button"
              onClick={() => setModeTab("tts")}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold transition ${
                modeTab === "tts"
                  ? "bg-sky-400 text-zinc-950"
                  : "text-zinc-300 hover:text-white"
              }`}
            >
              <Wand2 className="w-3.5 h-3.5" /> AI Voiceover (TTS)
            </button>
          </div>

          {voiceSegments.length > 0 && (
            <button
              id="btnToRenderer"
              type="button"
              onClick={() => showView("6", "create")}
              className="px-4 py-1.5 rounded-lg bg-emerald-400 text-zinc-950 font-bold text-xs hover:bg-emerald-300"
            >
              Next: Render Studio →
            </button>
          )}
        </div>
      </div>

      {/* PRIMARY TAB: Per-Scene Human Voice Recording Studio */}
      {modeTab === "record" && (
        <div className="space-y-4">
          {/* Language & Finalize Bar */}
          <div className="flex flex-wrap items-center justify-between gap-2.5 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider">Recording Language:</span>
              {(
                [
                  ["en", "English (EN)"],
                  ["hi", "Hindi (HI)"],
                  ["mixed", "Hinglish / Both"],
                ] as const
              ).map(([code, label]) => (
                <button
                  key={code}
                  type="button"
                  onClick={() => handleLangChange(code)}
                  className={`px-2.5 py-1 rounded-lg border text-[11px] font-semibold transition ${
                    voiceLang === code
                      ? "bg-teal-400/20 border-teal-400/60 text-teal-200"
                      : "bg-black/30 border-white/10 text-zinc-400 hover:text-white"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            {scenes.length > 0 && (
              <div className="flex flex-wrap items-center gap-2">
                {missingCount === 0 ? (
                  <button
                    id="btnMasterVoiceover"
                    type="button"
                    disabled={mastering || isRecording}
                    onClick={() => void handleMasterVoiceover(false)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-400/50 text-emerald-200 font-semibold text-[11px]"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    {mastering ? "Mastering..." : "Finalize & Master Audio"}
                  </button>
                ) : (
                  readyCount > 0 && (
                    <button
                      id="btnFillMissingAndMaster"
                      type="button"
                      disabled={mastering || isRecording}
                      onClick={() => void handleMasterVoiceover(true)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-sky-500/20 hover:bg-sky-500/30 border border-sky-400/45 text-sky-200 font-semibold text-[11px]"
                    >
                      <Wand2 className="w-3.5 h-3.5" />
                      {mastering ? "Building..." : `Fill ${missingCount} Missing w/ AI & Master`}
                    </button>
                  )
                )}
              </div>
            )}
          </div>

          {!plan || scenes.length === 0 ? (
            <div className="glass-card-inner p-8 text-center text-xs text-zinc-400 space-y-2">
              <Mic className="w-7 h-7 text-teal-400 mx-auto" />
              <div className="font-semibold text-white">No active script scenes yet</div>
              <p>Generate or paste a script in Step 02 (Script &amp; Scene Prompts), then come back here to record your voice scene by scene.</p>
            </div>
          ) : (
            <>
              {/* Scene Pills Navigation */}
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  disabled={isRecording || activeSceneIdx <= 0}
                  onClick={() => setActiveSceneIdx((i) => Math.max(0, i - 1))}
                  className="p-1.5 rounded-lg bg-white/[0.05] border border-white/10 text-zinc-300 hover:bg-white/10 disabled:opacity-40"
                  title="Previous scene"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <div className="flex flex-wrap items-center gap-1.5 flex-1">
                  {scenes.map((sc, idx) => {
                    const seg = segByIdx.get(idx);
                    const isRec = seg && (seg.source || "").toLowerCase() === "recorded";
                    const isTts = seg && !isRec;
                    const isActive = idx === activeSceneIdx;
                    const isLiveRec = isActive && isRecording;
                    return (
                      <button
                        key={sc.clip || idx}
                        type="button"
                        disabled={isRecording && !isActive}
                        onClick={() => setActiveSceneIdx(idx)}
                        className={`px-2.5 py-1 rounded-lg border text-[11px] font-mono font-bold transition ${
                          isLiveRec
                            ? "bg-rose-500/30 border-rose-400 text-rose-100 animate-pulse"
                            : isActive
                            ? "bg-teal-400 border-teal-300 text-zinc-950"
                            : isRec
                            ? "bg-emerald-500/15 border-emerald-400/45 text-emerald-300 hover:bg-emerald-500/25"
                            : isTts
                            ? "bg-sky-500/15 border-sky-400/40 text-sky-300 hover:bg-sky-500/25"
                            : "bg-black/30 border-white/10 text-zinc-400 hover:border-white/25"
                        }`}
                      >
                        S{idx + 1}
                        {isRec ? " ✓" : isTts ? " ·AI" : ""}
                      </button>
                    );
                  })}
                </div>
                <button
                  type="button"
                  disabled={isRecording || activeSceneIdx >= scenes.length - 1}
                  onClick={() => setActiveSceneIdx((i) => Math.min(scenes.length - 1, i + 1))}
                  className="p-1.5 rounded-lg bg-white/[0.05] border border-white/10 text-zinc-300 hover:bg-white/10 disabled:opacity-40"
                  title="Next scene"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>

              {/* Teleprompter + Live Recorder Booth */}
              <div
                ref={boothRef}
                id="voiceRecorderBooth"
                className={`rounded-2xl border p-5 space-y-4 transition ${
                  isRecording
                    ? "border-rose-400/70 bg-rose-950/20 shadow-[0_0_40px_rgba(244,63,94,0.16)]"
                    : "border-teal-400/30 bg-[#080b12]"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.08] pb-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-[11px] font-bold text-teal-300 uppercase">
                        Scene {activeSceneIdx + 1} / {scenes.length}
                      </span>
                      <span className="text-sm font-bold text-white">
                        {activeScene?.scene_title || activeScene?.title || activeScene?.clip}
                      </span>
                      {activeSeg && (
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                            (activeSeg.source || "").toLowerCase() === "recorded"
                              ? "bg-emerald-500/20 border-emerald-400/45 text-emerald-300"
                              : "bg-sky-500/20 border-sky-400/45 text-sky-300"
                          }`}
                        >
                          {(activeSeg.source || "").toLowerCase() === "recorded" ? "🎙 Your Voice" : "🤖 AI TTS"} •{" "}
                          {activeSeg.audio_duration}s
                        </span>
                      )}
                    </div>
                    <div className="text-[11px] text-zinc-400 mt-0.5">
                      {activeWords} words • ~{estSec}s read time
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5">
                    {(
                      [
                        ["orig", "Original"],
                        ["hi", "हिंदी"],
                        ["hinglish", "Hinglish"],
                      ] as const
                    ).map(([code, lbl]) => (
                      <button
                        key={code}
                        id={`btnVoicePromptLang_${code}`}
                        type="button"
                        disabled={translatingLang !== null}
                        onClick={() => void switchPromptLang(code)}
                        className={`px-2 py-1 rounded text-[11px] font-semibold border transition ${
                          promptLang === code
                            ? "bg-teal-400 border-teal-300 text-zinc-950"
                            : "bg-white/[0.06] border-white/10 text-zinc-300 hover:bg-white/10"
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
                        className="px-2 py-1 rounded bg-white/[0.06] hover:bg-white/10 border border-white/10 text-zinc-300 text-[11px]"
                        title="Re-translate teleprompter"
                      >
                        ↻
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => setFontSizePx((s) => Math.max(16, s - 2))}
                      className="px-2 py-1 rounded bg-white/[0.06] hover:bg-white/10 text-zinc-200 text-[11px] font-bold"
                      title="Smaller script text"
                    >
                      A-
                    </button>
                    <button
                      type="button"
                      onClick={() => setFontSizePx((s) => Math.min(34, s + 2))}
                      className="px-2 py-1 rounded bg-white/[0.06] hover:bg-white/10 text-zinc-200 text-[11px] font-bold"
                      title="Larger script text"
                    >
                      A+
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditingScript((v) => !v)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-white/[0.06] hover:bg-white/10 border border-white/10 text-zinc-200 text-[11px] font-semibold"
                    >
                      <Pencil className="w-3 h-3" /> {editingScript ? "Preview" : "Edit Script"}
                    </button>
                  </div>
                </div>

                {/* Script Teleprompter Text */}
                {editingScript ? (
                  <div className="space-y-2">
                    <textarea
                      id="sceneScriptTeleprompterEdit"
                      rows={4}
                      value={scriptDraft}
                      onChange={(e) => setScriptDraft(e.target.value)}
                      style={{ fontSize: `${Math.min(20, fontSizePx)}px` }}
                      className="w-full p-3.5 rounded-xl bg-black/50 border border-teal-400/40 text-zinc-100 leading-relaxed focus:outline-none focus:border-teal-300"
                    />
                    <div className="flex justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setScriptDraft(activeScene?.narration || "");
                          setEditingScript(false);
                        }}
                        className="px-3 py-1 rounded-lg bg-white/5 text-zinc-300 text-xs"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        disabled={savingScript}
                        onClick={() => void saveInlineScript()}
                        className="px-3.5 py-1 rounded-lg bg-teal-400 text-zinc-950 font-bold text-xs"
                      >
                        {savingScript ? "Saving..." : "Save Script"}
                      </button>
                    </div>
                  </div>
                ) : (
                  <div
                    id="teleprompterText"
                    style={{ fontSize: `${fontSizePx}px` }}
                    className="rounded-xl bg-black/45 border border-white/[0.07] px-5 py-4 text-white font-medium leading-relaxed select-text"
                  >
                    {(promptLang !== "orig" && translations[promptLang]?.[activeSceneIdx]) ||
                      activeScene?.narration ||
                      "No narration text for this scene yet."}
                  </div>
                )}

                {/* Live Meter + Recording Controls */}
                <div className="space-y-3">
                  {isRecording && (
                    <div className="space-y-1.5">
                      <div className="flex items-center justify-between text-xs font-mono">
                        <span className="inline-flex items-center gap-2 text-rose-300 font-bold">
                          <span className="w-2.5 h-2.5 rounded-full bg-rose-500 animate-pulse" />
                          RECORDING ({voiceLang.toUpperCase()})
                        </span>
                        <span className="text-white text-sm font-bold">{formatTimer(recSeconds)}</span>
                      </div>
                      <div className="w-full h-2.5 rounded-full bg-black/60 border border-white/10 overflow-hidden">
                        <div
                          className="h-full transition-all duration-75 rounded-full bg-gradient-to-r from-emerald-400 via-amber-400 to-rose-500"
                          style={{ width: `${Math.max(4, micLevel)}%` }}
                        />
                      </div>
                    </div>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex flex-wrap items-center gap-2">
                      {!isRecording ? (
                        <>
                          <button
                            id="btnStartSceneRec"
                            type="button"
                            disabled={uploadingIdx !== null}
                            onClick={() => void startRecording()}
                            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-rose-500 hover:bg-rose-400 text-white font-bold text-xs shadow-lg shadow-rose-900/30 disabled:opacity-50"
                          >
                            <Mic className="w-4 h-4" />
                            {uploadingIdx === activeSceneIdx
                              ? "Saving & Normalizing..."
                              : activeSeg && (activeSeg.source || "").toLowerCase() === "recorded"
                              ? `Re-record Scene ${activeSceneIdx + 1}`
                              : `Start Recording Scene ${activeSceneIdx + 1}`}
                          </button>
                          <button
                            id="btnUploadSceneAudio"
                            type="button"
                            disabled={uploadingIdx !== null}
                            onClick={() => uploadInputRef.current?.click()}
                            className="inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-xl bg-white/[0.06] hover:bg-white/10 border border-white/15 text-zinc-200 font-semibold text-xs disabled:opacity-50"
                          >
                            <Upload className="w-3.5 h-3.5" /> Upload Audio
                          </button>
                          <input
                            ref={uploadInputRef}
                            type="file"
                            accept="audio/*,.wav,.mp3,.m4a,.webm,.ogg,.aac,.flac"
                            className="hidden"
                            onChange={(e) => handleFileUpload(e.target.files?.[0])}
                          />
                        </>
                      ) : (
                        <>
                          <button
                            id="btnStopSceneRec"
                            type="button"
                            onClick={stopAndSaveRecording}
                            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-emerald-400 hover:bg-emerald-300 text-zinc-950 font-extrabold text-xs"
                          >
                            <Square className="w-3.5 h-3.5 fill-current" /> Stop &amp; Save Take
                          </button>
                          <button
                            id="btnCancelSceneRec"
                            type="button"
                            onClick={cancelRecording}
                            className="px-3.5 py-2.5 rounded-xl bg-white/10 hover:bg-white/15 text-zinc-200 font-semibold text-xs"
                          >
                            Cancel Take
                          </button>
                        </>
                      )}
                    </div>

                    <label className="inline-flex items-center gap-1.5 text-[11px] text-zinc-300 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={autoAdvance}
                        onChange={(e) => setAutoAdvance(e.target.checked)}
                      />
                      <span>Auto-advance to next unrecorded scene</span>
                    </label>
                  </div>

                  {micError && (
                    <div className="rounded-lg border border-amber-400/40 bg-amber-950/30 px-3 py-2 text-[11px] text-amber-200">
                      {micError}
                    </div>
                  )}

                  {/* Active Scene Take Playback */}
                  {activeSeg && !isRecording && (
                    <div className="rounded-xl bg-black/40 border border-white/10 px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2.5">
                      <div className="text-[11px] text-zinc-300">
                        <strong>Current Take</strong> • {activeSeg.audio_duration}s{" "}
                        {activeSeg.language ? `(${activeSeg.language.toUpperCase()})` : ""}
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <audio key={activeSeg.audio_url} controls src={activeSeg.audio_url} className="h-8" />
                        <button
                          type="button"
                          onClick={() => void handleDeleteTake(activeSceneIdx)}
                          className="p-1.5 rounded-lg bg-rose-500/15 hover:bg-rose-500/30 border border-rose-400/35 text-rose-300"
                          title="Delete this scene audio"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              {/* All Scenes Track Overview */}
              <div id="voiceList" className="space-y-2 text-xs">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400 px-1">
                  All Scene Voice Tracks ({readyCount}/{scenes.length} ready)
                </div>
                {scenes.map((sc, idx) => {
                  const seg = segByIdx.get(idx);
                  const isRec = seg && (seg.source || "").toLowerCase() === "recorded";
                  return (
                    <div
                      key={sc.clip || idx}
                      className={`glass-card-inner p-2.5 flex flex-col md:flex-row md:items-center justify-between gap-2 border ${
                        idx === activeSceneIdx ? "border-teal-400/50" : "border-white/[0.06]"
                      }`}
                    >
                      <div className="min-w-0 flex-1 space-y-0.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <strong className="text-white">
                            S{idx + 1} · {sc.scene_title || sc.clip}
                          </strong>
                          {isRec ? (
                            <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 border border-emerald-400/35 text-emerald-300 text-[10px] font-semibold">
                              🎙 Your Voice ({seg?.audio_duration}s)
                            </span>
                          ) : seg ? (
                            <span className="px-1.5 py-0.5 rounded bg-sky-500/15 border border-sky-400/35 text-sky-300 text-[10px] font-semibold">
                              🤖 AI TTS ({seg.audio_duration}s)
                            </span>
                          ) : (
                            <span className="px-1.5 py-0.5 rounded bg-white/[0.06] text-zinc-400 text-[10px]">
                              Not recorded
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-zinc-400 truncate">{sc.narration}</div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2 shrink-0">
                        {seg && <audio key={seg.audio_url} controls src={seg.audio_url} className="h-8" />}
                        <button
                          type="button"
                          disabled={isRecording}
                          onClick={() => {
                            setActiveSceneIdx(idx);
                            boothRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
                          }}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 border border-rose-400/40 text-rose-200 font-semibold text-[11px]"
                        >
                          <Mic className="w-3 h-3" /> {isRec ? "Re-record" : "Record"}
                        </button>
                        {seg && (
                          <button
                            type="button"
                            onClick={() => void handleDeleteTake(idx)}
                            className="p-1.5 rounded-lg bg-white/[0.05] hover:bg-rose-500/25 border border-white/10 text-zinc-300 hover:text-rose-200"
                            title="Delete audio"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </div>
      )}

      {/* SECONDARY TAB: AI Voiceover (Edge-TTS fallback) */}
      {modeTab === "tts" && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2 items-center">
            <select
              id="voiceSelect"
              value={selectedVoice}
              onChange={(e) => setSelectedVoice(e.target.value)}
              className="px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
            >
              <option value="en-US-AndrewNeural">en-US-AndrewNeural (English Tech Narrator, Recommended)</option>
              <option value="en-US-ChristopherNeural">en-US-ChristopherNeural (English Conversational)</option>
              <option value="en-US-GuyNeural">en-US-GuyNeural (English Free Edge-TTS)</option>
              <option value="en-US-AndrewMultilingualNeural">en-US-AndrewMultilingualNeural</option>
              <option value="en-US-AriaNeural">en-US-AriaNeural (English Kids / Story)</option>
              <option value="en-IN-PrabhatNeural">en-IN-PrabhatNeural (Indian English / Hinglish Male — Edge-TTS)</option>
              <option value="en-IN-NeerjaNeural">en-IN-NeerjaNeural (Indian English / Hinglish Female — Edge-TTS)</option>
              <option value="hi-IN-SwaraNeural">hi-IN-SwaraNeural (Hindi Female — Edge-TTS)</option>
              <option value="hi-IN-MadhurNeural">hi-IN-MadhurNeural (Hindi Male — Edge-TTS)</option>
            </select>
            <button
              id="btnRunVoice"
              type="button"
              disabled={busyTask.active}
              onClick={() => void generateVoiceover()}
              className="px-4 py-2 rounded-lg bg-teal-400 text-zinc-950 font-semibold text-xs hover:bg-teal-300"
            >
              Generate &amp; Check Voiceover Sync
            </button>
            {busyTask.active && (
              <button
                id="btnStopVoice"
                type="button"
                onClick={() => void stopActiveStudioTask()}
                className="px-3.5 py-2 rounded-lg bg-rose-500/20 hover:bg-rose-500/35 border border-rose-400/50 text-rose-200 font-bold text-xs"
              >
                ⏹ Stop
              </button>
            )}
          </div>

          <label className="inline-flex items-center gap-2 text-xs text-zinc-200 cursor-pointer">
            <input
              id="chkPreserveRecorded"
              type="checkbox"
              checked={preserveRecorded}
              onChange={(e) => setPreserveRecorded(e.target.checked)}
            />
            <span>
              Keep my recorded scenes (only generate AI TTS for unrecorded scenes)
              {recordedCount > 0 ? ` — protects ${recordedCount} recorded take(s)` : ""}
            </span>
          </label>

          <details className="glass-card-inner p-3 text-xs space-y-2">
            <summary className="cursor-pointer font-semibold text-zinc-300">
              Spoken-Only Pronunciation Lexicon (TTS-only, captions stay unchanged)
            </summary>
            <textarea
              id="lexiconInput"
              rows={4}
              value={lexiconText}
              onChange={(e) => setLexiconText(e.target.value)}
              placeholder={"kubectl = kube control\nNginx = engine x"}
              className="w-full p-2 rounded bg-[#09090b] border border-white/10 text-zinc-200 mono text-[11px]"
            />
            <div className="flex items-center justify-between">
              <span className="text-[11px] text-zinc-500">Format: term = spoken pronunciation (one per line)</span>
              <button
                type="button"
                disabled={lexSaving}
                onClick={() => void saveLexicon()}
                className="px-3 py-1 rounded bg-white/10 hover:bg-white/15 text-teal-300 text-[11px]"
              >
                {lexSaving ? "Saving..." : "Save Lexicon"}
              </button>
            </div>
          </details>

          <div className="space-y-2 text-xs">
            {voiceSegments.map((s, idx) => (
              <div key={s.clip || idx} className="glass-card-inner p-2.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <strong>{s.clip}</strong> • Audio: {s.audio_duration}s / Clip: {s.clip_duration}s{" "}
                  {(s.source || "").toLowerCase() === "recorded" ? (
                    <span className="text-emerald-300 ml-1">🎙 Your Voice</span>
                  ) : (
                    <span className="text-sky-300 ml-1">🤖 AI TTS</span>
                  )}{" "}
                  {s.fits_window ? (
                    <span className="text-emerald-400">✓ Synced</span>
                  ) : (
                    <span className="text-amber-400">⚠ Auto-fit speed</span>
                  )}
                </div>
                <audio key={s.audio_url} controls src={s.audio_url} className="h-8" />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
