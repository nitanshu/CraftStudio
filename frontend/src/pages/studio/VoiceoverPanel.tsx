import React, { useEffect, useState } from "react";
import { apiGet, apiPost } from "../../api/client";
import { useStudio } from "../../context/StudioContext";

export const VoiceoverPanel: React.FC = () => {
  const {
    plan,
    selectedVoice,
    setSelectedVoice,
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

  const [lexiconText, setLexiconText] = useState("");
  const [lexSaving, setLexSaving] = useState(false);

  useEffect(() => {
    apiGet<{ lexicon_text?: string }>("/api/module5/lexicon")
      .then((res) => setLexiconText(res.lexicon_text || ""))
      .catch(() => {});
  }, []);

  const generateVoiceover = async () => {
    if (!plan) {
      showToast("Generate a script in Script & Prompts first.", "warning");
      return;
    }
    await runWithBusyLock(
      "Generating Voiceover...",
      `Synthesizing Edge-TTS (${selectedVoice}) across ${plan.scenes.length} scenes...`,
      async ({ taskId, signal }) => {
        const res = await apiPost<any>(
          "/api/module5/voiceover",
          {
            slug: plan.slug,
            voice: selectedVoice,
            scenes: plan.scenes,
            lexicon_text: lexiconText,
          },
          { taskId, signal }
        );
        setVoiceSegments(res.segments || []);
        log(`Generated ${(res.segments || []).length} voiceover tracks (${selectedVoice}).`);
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

  return (
    <div id="view-5" className="view glass-card p-5 space-y-4">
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

      <div className="glass-card-inner p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
        <div>
          <span className="text-zinc-400">Active Script:</span>
          <strong className="text-teal-300 ml-1">
            {plan ? `${plan.topic} (${plan.scenes?.length || 0} scenes)` : "Synthesize a script first"}
          </strong>
        </div>
        {voiceSegments.length > 0 && (
          <button
            id="btnToRenderer"
            type="button"
            onClick={() => showView("6", "create")}
            className="px-4 py-1.5 rounded-lg bg-emerald-400 text-zinc-950 font-bold text-xs hover:bg-emerald-300"
          >
            Next: Continue to Render Studio →
          </button>
        )}
      </div>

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

      <div id="voiceList" className="space-y-2 text-xs">
        {voiceSegments.map((s) => (
          <div key={s.clip} className="glass-card-inner p-2.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <strong>{s.clip}</strong> • Audio: {s.audio_duration}s / Clip: {s.clip_duration}s{" "}
              {s.fits_window ? (
                <span className="text-emerald-400">✓ Synced</span>
              ) : (
                <span className="text-amber-400">⚠ Auto-fit speed</span>
              )}
            </div>
            <audio controls src={`${s.audio_url}`} className="h-8" />
          </div>
        ))}
      </div>
    </div>
  );
};
