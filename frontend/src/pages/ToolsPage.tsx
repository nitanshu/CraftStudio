import React, { useEffect, useRef, useState } from "react";
import { apiPost, apiUpload } from "../api/client";
import { useStudio } from "../context/StudioContext";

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
    showView,
  } = useStudio();

  // Auto-Captioner -> /projects/auto_captioner/
  const capFileRef = useRef<HTMLInputElement>(null);
  const [capStyle, setCapStyle] = useState("Obsidian");
  const [capLang, setCapLang] = useState("English");
  const [capBusy, setCapBusy] = useState(false);
  const [capRes, setCapRes] = useState<any>(null);

  // Ratio Converter -> /projects/ratio_converter/
  const arFileRef = useRef<HTMLInputElement>(null);
  const [arTarget, setArTarget] = useState("9:16");
  const [arFit, setArFit] = useState("blur_bg");
  const [arBusy, setArBusy] = useState(false);
  const [arRes, setArRes] = useState<any>(null);

  useEffect(() => {
    if (!ratioConverterHandoff) return;
    if (["9:16", "16:9", "1:1"].includes(ratioConverterHandoff.targetAr)) {
      setArTarget(ratioConverterHandoff.targetAr);
    }
    setArRes(null);
  }, [ratioConverterHandoff]);

  // AI Voice (TTS) -> /projects/ai_voice/
  const [ttsText, setTtsText] = useState("");
  const [ttsVoice, setTtsVoice] = useState("en-US-AndrewNeural");
  const [ttsRate, setTtsRate] = useState("-4%");
  const [ttsPitch, setTtsPitch] = useState("-2Hz");
  const [ttsLexicon, setTtsLexicon] = useState(true);
  const [ttsBusy, setTtsBusy] = useState(false);
  const [ttsRes, setTtsRes] = useState<any>(null);

  const runCaption = async () => {
    const f = capFileRef.current?.files?.[0];
    if (!f) return showToast("Choose an MP4 video first.", "warning");
    setCapBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", f);
      fd.append("style", capStyle);
      fd.append("language", capLang);
      const res = await apiUpload<any>("/api/tools/caption", fd);
      setCapRes(res);
      log(res.message);
    } catch (e: any) {
      showToast(e?.message || "Captioning failed", "error");
    } finally {
      setCapBusy(false);
    }
  };

  const runRatio = async () => {
    const f = arFileRef.current?.files?.[0];
    if (!f && !(ratioConverterHandoff?.sourceUrl || ratioConverterHandoff?.sourceSlug)) {
      return showToast("Choose an MP4 video first.", "warning");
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
    } catch (e: any) {
      showToast(e?.message || "Ratio conversion failed", "error");
    } finally {
      setArBusy(false);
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
    if (!ttsText.trim()) return showToast("Enter script text first.", "warning");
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
    } catch (e: any) {
      showToast(e?.message || "TTS generation failed", "error");
    } finally {
      setTtsBusy(false);
    }
  };

  return (
    <div id="view-tools" className="view space-y-4">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
        {/* 1. Auto-Captioner */}
        <div className="glass-card p-4 flex flex-col space-y-3">
          <div>
            <div className="text-xs font-bold text-sky-300 uppercase tracking-wider">1. Auto-Captioner</div>
            <div className="text-[11px] text-zinc-400">
              Burn word-highlighted subtitles (outputs to <span className="mono">/projects/auto_captioner/</span>)
            </div>
          </div>
          <div>
            <label className="block text-[11px] text-zinc-400 mb-1">Source MP4</label>
            <input ref={capFileRef} type="file" accept="video/mp4" className="w-full text-[11px] text-zinc-300" />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block text-[11px] text-zinc-400 mb-1">Caption Style</label>
              <select
                value={capStyle}
                onChange={(e) => setCapStyle(e.target.value)}
                className="w-full px-2.5 py-2 rounded-lg bg-[#09090b] border border-white/10"
              >
                <option value="Obsidian">Obsidian Cyan</option>
                <option value="Hormozi">Hormozi Bold</option>
                <option value="Podcast">Podcast Clean</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-zinc-400 mb-1">Language</label>
              <select
                value={capLang}
                onChange={(e) => setCapLang(e.target.value)}
                className="w-full px-2.5 py-2 rounded-lg bg-[#09090b] border border-white/10"
              >
                <option value="English">English</option>
                <option value="auto">Auto-Detect</option>
                <option value="Hindi">Hindi</option>
              </select>
            </div>
          </div>
          <button
            type="button"
            disabled={capBusy}
            onClick={() => void runCaption()}
            className="w-full py-2 rounded-lg bg-sky-400 text-zinc-950 font-semibold hover:bg-sky-300"
          >
            {capBusy ? "Burning Captions..." : "Burn Auto-Captions"}
          </button>
          {capRes && (
            <div className="space-y-2">
              <div className="text-emerald-300 font-semibold">
                ✓ {capRes.message} ({capRes.duration}s)
              </div>
              <video controls className="w-full max-h-44 rounded-lg bg-black" src={capRes.video_url} />
              <a
                href={capRes.video_url}
                download
                className="block text-center py-1.5 rounded bg-emerald-400 text-zinc-950 font-semibold"
              >
                Download Captioned MP4
              </a>
            </div>
          )}
        </div>

        {/* 2. Ratio Converter */}
        <div
          id="ratioConverterCard"
          className={`glass-card p-4 flex flex-col space-y-3 ${
            ratioConverterHandoff ? "ring-2 ring-blue-500 border-blue-500" : ""
          }`}
        >
          <div className="flex items-start justify-between gap-2">
            <div>
              <div className="text-xs font-bold text-fuchsia-300 uppercase tracking-wider">2. Ratio Converter</div>
              <div className="text-[11px] text-zinc-400">
                Reframe MP4 cleanly (outputs to <span className="mono">/projects/ratio_converter/</span>)
              </div>
            </div>
            {ratioConverterHandoff && (
              <button
                type="button"
                onClick={() => setRatioConverterHandoff(null)}
                className="text-[10px] px-2 py-0.5 rounded border border-white/10 text-zinc-400 hover:text-white"
              >
                Clear Source
              </button>
            )}
          </div>
          {ratioConverterHandoff && (
            <div
              data-testid="ratioConverterHandoffBanner"
              className="rounded-lg border border-blue-200 dark:border-blue-500/35 bg-blue-50 dark:bg-blue-950/30 p-2.5 space-y-1.5"
            >
              <div className="flex items-center justify-between gap-2 text-[11px]">
                <span className="font-bold text-blue-900 dark:text-blue-200 truncate">
                  Source: {ratioConverterHandoff.title}
                </span>
                <span className="mono font-bold text-blue-700 dark:text-blue-300 shrink-0">
                  {ratioConverterHandoff.currentAr} → {arTarget}
                </span>
              </div>
              <div className="text-[10px] text-slate-600 dark:text-slate-300">
                Convert existing MP4 cleanly via FFmpeg, or generate a native {arTarget} version from this template.
              </div>
            </div>
          )}
          <div>
            <label className="block text-[11px] text-zinc-400 mb-1">
              {ratioConverterHandoff ? "Optional Custom MP4 Override" : "Source MP4"}
            </label>
            <input ref={arFileRef} type="file" accept="video/mp4" className="w-full text-[11px] text-zinc-300" />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block text-[11px] text-zinc-400 mb-1">Target Ratio</label>
              <select
                id="ratioConverterTargetSelect"
                value={arTarget}
                onChange={(e) => setArTarget(e.target.value)}
                className="w-full px-2.5 py-2 rounded-lg bg-[#09090b] border border-white/10"
              >
                <option value="9:16">9:16 (Reels/Shorts)</option>
                <option value="16:9">16:9 (YouTube)</option>
                <option value="1:1">1:1 (Square)</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-zinc-400 mb-1">Framing Mode</label>
              <select
                value={arFit}
                onChange={(e) => setArFit(e.target.value)}
                className="w-full px-2.5 py-2 rounded-lg bg-[#09090b] border border-white/10"
              >
                <option value="blur_bg">Blurred Backdrop</option>
                <option value="pad_obsidian">Obsidian Letterbox</option>
                <option value="crop_fill">Center Crop Fill</option>
              </select>
            </div>
          </div>
          <button
            id="btnConvertRatio"
            type="button"
            disabled={arBusy}
            onClick={() => void runRatio()}
            className="w-full py-2 rounded-lg bg-fuchsia-400 text-zinc-950 font-semibold hover:bg-fuchsia-300"
          >
            {arBusy ? "Converting..." : `Convert to ${arTarget}`}
          </button>
          {ratioConverterHandoff && (
            <button
              id="btnRegenerateTargetRatio"
              type="button"
              onClick={regenerateInTargetRatio}
              className="w-full py-2 rounded-lg border border-slate-300 dark:border-white/15 bg-white dark:bg-slate-800 text-slate-800 dark:text-white font-semibold hover:bg-slate-100 dark:hover:bg-slate-700"
            >
              Generate Fresh Native {arTarget} Video →
            </button>
          )}
          {arRes && (
            <div className="space-y-2">
              <div className="text-emerald-300 font-semibold">✓ {arRes.message}</div>
              <video controls className="w-full max-h-44 rounded-lg bg-black" src={arRes.video_url} />
              <a
                href={arRes.video_url}
                download
                className="block text-center py-1.5 rounded bg-emerald-400 text-zinc-950 font-semibold"
              >
                Download Converted MP4
              </a>
            </div>
          )}
        </div>

        {/* 3. AI Voice Studio */}
        <div className="glass-card p-4 flex flex-col space-y-3">
          <div>
            <div className="text-xs font-bold text-amber-300 uppercase tracking-wider">3. AI Voice (TTS)</div>
            <div className="text-[11px] text-zinc-400">
              Edge-TTS or Gemini voices (outputs to <span className="mono">/projects/ai_voice/</span>)
            </div>
          </div>
          <textarea
            rows={3}
            value={ttsText}
            onChange={(e) => setTtsText(e.target.value)}
            placeholder="Paste narration script to voice..."
            className="w-full p-2.5 rounded-lg bg-[#09090b] border border-white/10 text-xs text-zinc-100"
          />
          <div>
            <label className="block text-[11px] text-zinc-400 mb-1">Voice Profile</label>
            <select
              value={ttsVoice}
              onChange={(e) => setTtsVoice(e.target.value)}
              className="w-full px-2.5 py-2 rounded-lg bg-[#09090b] border border-white/10"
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
              className="px-2 py-1.5 rounded-lg bg-[#09090b] border border-white/10"
            >
              <option value="-10%">-10% Slower</option>
              <option value="-4%">-4% Natural</option>
              <option value="+0%">+0% Standard</option>
              <option value="+8%">+8% Brisk</option>
            </select>
            <select
              value={ttsPitch}
              onChange={(e) => setTtsPitch(e.target.value)}
              className="px-2 py-1.5 rounded-lg bg-[#09090b] border border-white/10"
            >
              <option value="-2Hz">-2Hz Warm</option>
              <option value="+0Hz">0Hz Neutral</option>
              <option value="+2Hz">+2Hz Bright</option>
            </select>
          </div>
          <label className="flex items-center gap-2 text-[11px] text-zinc-300">
            <input
              type="checkbox"
              checked={ttsLexicon}
              onChange={(e) => setTtsLexicon(e.target.checked)}
              className="accent-amber-400"
            />
            Apply CraftStudio pronunciation lexicon
          </label>
          <button
            type="button"
            disabled={ttsBusy}
            onClick={() => void runTts()}
            className="w-full py-2 rounded-lg bg-amber-400 text-zinc-950 font-semibold hover:bg-amber-300"
          >
            {ttsBusy ? "Synthesizing..." : "Generate AI Voiceover"}
          </button>
          {ttsRes && (
            <div className="space-y-2">
              <div className="text-emerald-300 font-semibold">✓ {ttsRes.message}</div>
              <audio controls className="w-full" src={ttsRes.audio_url} />
              <a
                href={ttsRes.audio_url}
                download
                className="block text-center py-1.5 rounded bg-emerald-400 text-zinc-950 font-semibold"
              >
                Download Voiceover
              </a>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
