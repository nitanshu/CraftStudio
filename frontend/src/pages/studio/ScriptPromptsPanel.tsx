import React, { useMemo, useState } from "react";
import { apiPost, getToken, saveCreatorAngle } from "../../api/client";
import { HookSuggestionsBar } from "../../components/common/HookSuggestionsBar";
import { SmartAdvisorBox } from "../../components/common/SmartAdvisorBox";
import { StylePickerModal } from "../../components/common/StylePickerModal";
import { useStudio } from "../../context/StudioContext";

export const ScriptPromptsPanel: React.FC = () => {
  const {
    contextTopic,
    topicDraft,
    setTopicDraft,
    angleDraft,
    setAngleDraft,
    targetMinutes,
    setTargetMinutes,
    selectedStoryMode,
    setSelectedStoryMode,
    selectedLanguage,
    setSelectedLanguage,
    selectedEngine,
    setSelectedEngine,
    selectedAspect,
    selectedVoice,
    setSelectedVoice,
    sourceNotes,
    setSourceNotes,
    creatorAngle,
    setYppGateResult,
    plan,
    setPlan,
    setScenesGenerated,
    setClipItems,
    setEngineRenders,
    setVoiceSegments,
    setAudioMode,
    selectedTemplate,
    activeSeriesProject,
    savedProjects,
    loadSavedProjects,
    loadSavedProjectBySlug,
    runWithBusyLock,
    busyTask,
    stopActiveStudioTask,
    showView,
    showToast,
    log,
  } = useStudio();

  const [lastSynthesizedSig, setLastSynthesizedSig] = useState("");
  const [saveStateLabel, setSaveStateLabel] = useState("");
  const [stylePickerOpen, setStylePickerOpen] = useState(false);

  const currentSig = useMemo(
    () =>
      JSON.stringify([
        topicDraft.trim(),
        angleDraft.trim(),
        targetMinutes,
        selectedStoryMode,
        selectedLanguage,
        selectedEngine,
        sourceNotes.trim(),
        selectedTemplate?.id || "",
        creatorAngle.my_take,
        creatorAngle.real_failure_mode,
        creatorAngle.when_not_to_use,
        creatorAngle.sign_in_line || "",
      ]),
    [
      topicDraft,
      angleDraft,
      targetMinutes,
      selectedStoryMode,
      selectedLanguage,
      selectedEngine,
      sourceNotes,
      selectedTemplate?.id,
      creatorAngle,
    ]
  );

  const canSynthesize = !lastSynthesizedSig || currentSig !== lastSynthesizedSig;

  const handleLanguageChange = (lang: string) => {
    setSelectedLanguage(lang);
    if (lang === "hi" && !selectedVoice.startsWith("hi-")) {
      setSelectedVoice("hi-IN-SwaraNeural");
    } else if (lang !== "hi" && selectedVoice.startsWith("hi-")) {
      setSelectedVoice("en-US-AndrewNeural");
    }
  };

  const synthesizeScript = async () => {
    const topic = topicDraft.trim() || contextTopic || "System Design";
    const storyMode = selectedStoryMode === "auto" ? null : selectedStoryMode;
    const voice =
      selectedVoice ||
      activeSeriesProject?.defaults?.voice ||
      (selectedLanguage === "hi" ? "hi-IN-SwaraNeural" : "en-US-AndrewNeural");

    await runWithBusyLock(
      "Synthesizing Script...",
      `Synthesizing ${targetMinutes}m (${selectedLanguage.toUpperCase()}) script & prompts for "${topic}"...`,
      async ({ taskId, signal }) => {
        const preSlug =
          plan?.slug ||
          topic
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, "_")
            .replace(/^_+|_+$/g, "") ||
          "project";
        const hasAngleInput = Boolean(
          creatorAngle.my_take.trim() ||
            creatorAngle.real_failure_mode.trim() ||
            creatorAngle.when_not_to_use.trim() ||
            (creatorAngle.sign_in_line || "").trim()
        );
        if (hasAngleInput) {
          await saveCreatorAngle(preSlug, creatorAngle, topic, { taskId, signal }).catch(() => null);
        }
        const resPlan = await apiPost<any>(
          "/api/module3/script",
          {
            context: contextTopic,
            topic,
            gap_angle: angleDraft.trim(),
            target_minutes: targetMinutes,
            source_url: "",
            source_notes: sourceNotes.trim(),
            template_id: selectedTemplate?.id || null,
            story_mode: storyMode,
            language: selectedLanguage,
            channel_project_id: activeSeriesProject?.id || null,
            engine: selectedEngine,
            aspect_ratio: selectedAspect,
            camera_fov: activeSeriesProject?.defaults?.camera_fov || "",
            voice,
            voice_style: angleDraft.trim() || activeSeriesProject?.defaults?.default_hook || "",
            creator_angle: hasAngleInput ? creatorAngle : undefined,
          },
          { taskId, signal }
        );
        if (resPlan.audio_mode) setAudioMode(resPlan.audio_mode);
        setPlan(resPlan);
        setYppGateResult(null);
        setScenesGenerated(false);
        setClipItems([]);
        setEngineRenders([]);
        setVoiceSegments(resPlan.voiceover_segments || []);
        localStorage.setItem(`craft_active_slug_${getToken()}`, resPlan.slug);
        setLastSynthesizedSig(currentSig);
        setSaveStateLabel("Saved to DB & disk");
        await loadSavedProjects();
        log(`Script & Prompts created ${resPlan.scenes?.length || 0} scenes.`);
      },
      { stepViewId: "3", actionName: "Script Synthesis", retryFn: () => void synthesizeScript() }
    );
  };

  const updateSceneNarration = async (idx: number, val: string) => {
    if (!plan?.scenes?.[idx]) return;
    const updated = plan.scenes.map((sc, i) => (i === idx ? { ...sc, narration: val } : sc));
    setPlan({ ...plan, scenes: updated });
    setSaveStateLabel("Saving edit...");
    try {
      await apiPost(`/api/projects/${encodeURIComponent(plan.slug)}/script`, {
        topic: plan.topic || "",
        context: plan.context || "",
        scenes: updated,
      });
      setSaveStateLabel("Edit saved");
    } catch {
      setSaveStateLabel("Local edit only");
    }
  };

  const copyFullScript = () => {
    const scenes = plan?.scenes || [];
    if (!scenes.length) {
      showToast("No active script yet.", "warning");
      return;
    }
    const txt =
      `${plan?.topic || "Script"}\n${"=".repeat(36)}\n\n` +
      scenes.map((s, i) => `Scene ${i + 1} (${s.scene_title || s.clip}):\n${s.narration}`).join("\n\n");
    navigator.clipboard?.writeText(txt);
    showToast("Copied full script!", "success");
  };

  const scenes = plan?.scenes || [];
  const filteredSaved = savedProjects.filter((it) => !/^Persistence Check persist_script_/i.test(it.topic || it.slug || ""));

  return (
    <div id="view-3" className="view glass-card p-5 space-y-4">
      <div id="savedScriptsShelf" className="glass-card-inner px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="text-[11px] font-semibold text-teal-300 shrink-0">Load Saved Project</span>
        <select
          value={plan?.slug || ""}
          onChange={(e) => {
            if (e.target.value) void loadSavedProjectBySlug(e.target.value, "3");
          }}
          className="flex-1 min-w-[200px] px-2.5 py-1.5 rounded-lg bg-[#05070b] border border-white/10 text-xs text-zinc-100"
        >
          <option value="">Choose a saved project / topic...</option>
          {filteredSaved.map((it) => (
            <option key={it.slug} value={it.slug}>
              {it.topic} ({it.scene_count}sc)
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={() => void loadSavedProjects()}
          className="px-2.5 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-[11px] text-zinc-300"
        >
          ↻
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5">
        <input
          id="topicInput"
          type="text"
          value={topicDraft}
          onChange={(e) => setTopicDraft(e.target.value)}
          placeholder="Topic (e.g. Battle of Buxar 1764, Redis Cluster, 1+2=3)"
          className="sm:col-span-2 px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
        />
        <input
          id="angleInput"
          type="text"
          value={angleDraft}
          onChange={(e) => setAngleDraft(e.target.value)}
          placeholder="Focus angle / art style (optional)"
          className="px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
        />
        <select
          id="lenSelect"
          value={targetMinutes}
          onChange={(e) => setTargetMinutes(Number(e.target.value))}
          className="px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
        >
          <option value={1}>~1 min (5–6 scenes / Short)</option>
          <option value={2}>~2 min (6–8 scenes)</option>
          <option value={3}>~3 min (18 × 10s scenes)</option>
          <option value={5}>~5 min (30 × 10s scenes)</option>
        </select>
      </div>

      <HookSuggestionsBar
        topic={topicDraft || contextTopic}
        content={sourceNotes}
        testIdPrefix="script"
        onSelectHook={(hookAngle, kp) => {
          setAngleDraft(hookAngle);
          if (kp && !sourceNotes.trim()) setSourceNotes(kp);
        }}
      />

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
        <div>
          <label className="block text-[10px] uppercase font-bold text-zinc-400 mb-1">Format</label>
          <select
            id="storyModeSelect"
            value={selectedStoryMode}
            onChange={(e) => setSelectedStoryMode(e.target.value)}
            className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs text-teal-200"
          >
            <option value="auto">Auto-Detect Format</option>
            <option value="tech">Technical Explainer (8-Slide Obsidian)</option>
            <option value="paper_sketch">Whiteboard / Paper-Drawn Sketch</option>
            <option value="kids_learning">Kids Study Slides (Math / ABC / English)</option>
            <option value="animated_reel">2D / 3D Animated Story</option>
          </select>
        </div>
        <div>
          <label className="block text-[10px] uppercase font-bold text-zinc-400 mb-1">Script Language</label>
          <select
            id="scriptLangSelect"
            value={selectedLanguage}
            onChange={(e) => handleLanguageChange(e.target.value)}
            className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs text-amber-200 font-semibold"
          >
            <option value="en">English</option>
            <option value="hi">Hindi (हिंदी)</option>
          </select>
        </div>
        <div>
          <div className="flex items-center justify-between gap-2 mb-1">
            <label className="block text-[10px] uppercase font-bold text-zinc-400">Render Engine</label>
            <button
              type="button"
              onClick={() => setStylePickerOpen(true)}
              className="text-[10.5px] font-bold text-blue-500 hover:underline"
            >
              Browse Visual Styles
            </button>
          </div>
          <select
            id="scriptEngineSelect"
            value={selectedEngine}
            onChange={(e) => setSelectedEngine(e.target.value)}
            className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs text-zinc-100"
          >
            <option value="hyperframes">HyperFrames — 2D Diagrams &amp; Paper Sketch ($0 Free)</option>
            <option value="explainroo">Explainroo — Kokoro 82M + Rough.js Sketch Studio ($0 Free)</option>
            <option value="revideo">Revideo — TypeScript Scene2D ($0 Free)</option>
            <option value="inhouse_animated">Fast 2.5D / 3D Isometric Animator ($0 Free CPU)</option>
            <option value="pixabay">Pixabay — Stock Video Clips</option>
            <option value="stock_bay">Stock Bay — Pexels HD Clips</option>
            <option value="gemini_veo">Gemini / Vertex AI Veo</option>
            <option value="fal_ai">fal.ai — Veo 3 / Kling / Hailuo I2V</option>
            <option value="manual">Manual — Upload Your Own MP4s</option>
          </select>
        </div>
      </div>

      {selectedTemplate && (
        <div
          className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-slate-900/70 px-3 py-2 flex flex-wrap items-center gap-2 text-[11px]"
          data-testid="activeTemplateTechBar"
        >
          <span className="rounded bg-blue-600 px-2 py-0.5 text-[10px] font-bold text-white">
            {selectedTemplate.created_by_label || `Created by ${selectedTemplate.technology_label || selectedTemplate.engine}`}
          </span>
          <span className="font-bold text-slate-900 dark:text-white truncate max-w-xs">
            {selectedTemplate.name}
          </span>
          <span className="text-slate-600 dark:text-slate-300">
            • {selectedTemplate.technical_attributes?.resolution || selectedTemplate.aspect_ratio} ·{" "}
            {selectedTemplate.technical_attributes?.fps || 30}fps · {selectedTemplate.voice || selectedVoice} ·{" "}
            {selectedTemplate.dimension || "2D/3D"}
          </span>
        </div>
      )}

      <SmartAdvisorBox prompt={topicDraft} angle={angleDraft} aspectRatio={selectedAspect} compact />

      <StylePickerModal open={stylePickerOpen} onClose={() => setStylePickerOpen(false)} />

      <div className="glass-card-inner p-3 space-y-1.5">
        <div className="flex items-center justify-between gap-2">
          <label htmlFor="storyNotesInput" className="text-[11px] font-bold text-zinc-200">
            Paste Your Story / Script{" "}
            <span className="text-zinc-500 font-normal">(Optional — leave empty to auto-generate from Topic)</span>
          </label>
          <button
            type="button"
            onClick={() => setSourceNotes("")}
            className="text-[10px] text-zinc-400 hover:text-zinc-200"
          >
            Clear
          </button>
        </div>
        <textarea
          id="storyNotesInput"
          rows={3}
          value={sourceNotes}
          onChange={(e) => setSourceNotes(e.target.value)}
          placeholder="Optional: Paste your own story, bullet points, or script in English or Hindi..."
          className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs text-zinc-100 focus:outline-none focus:border-teal-400"
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <button
            id="btnRunScript"
            type="button"
            disabled={busyTask.active || !canSynthesize}
            onClick={() => void synthesizeScript()}
            className="px-4 py-2 rounded-lg bg-teal-400 text-zinc-950 font-semibold text-xs hover:bg-teal-300"
          >
            Synthesize Script + Run Retention Check
          </button>
          {busyTask.active && (
            <button
              id="btnStopScript"
              type="button"
              onClick={() => void stopActiveStudioTask()}
              className="px-3.5 py-2 rounded-lg bg-rose-500/20 hover:bg-rose-500/35 border border-rose-400/50 text-rose-200 font-bold text-xs"
            >
              ⏹ Stop
            </button>
          )}
          {scenes.length > 0 && (
            <>
              <button
                type="button"
                onClick={copyFullScript}
                className="px-3.5 py-2 rounded-lg bg-white/10 hover:bg-white/15 text-zinc-100 font-semibold text-xs"
              >
                Copy Full Script
              </button>
              <button
                id="btnToVoiceover"
                type="button"
                disabled={busyTask.active}
                onClick={() => showView("5", "create")}
                className="px-4 py-2 rounded-lg bg-emerald-400 text-zinc-950 font-bold text-xs hover:bg-emerald-300"
              >
                Next: Continue to Voiceover Sync →
              </button>
            </>
          )}
        </div>
        <div className="flex items-center gap-2">
          {saveStateLabel && <span className="text-[11px] mono text-emerald-400">{saveStateLabel}</span>}
          {plan?.retention && (
            <div className="text-xs text-zinc-400">
              Retention: <strong className="text-amber-300">{plan.retention.overall_retention_score}/100</strong> • 3s Hold:{" "}
              <strong className="text-teal-300">{plan.retention.predicted_3s_hold_pct}%</strong>
            </div>
          )}
        </div>
      </div>

      <div id="scriptEditor" className="space-y-3">
        {scenes.map((s, i) => (
          <div key={s.clip || i} className="glass-card-inner p-3 space-y-1.5 text-xs">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <span className="font-bold text-teal-300">
                  Scene {i + 1}: {s.scene_title || s.clip} (~10s)
                </span>
                {s.beat_role && (
                  <span className="px-1.5 py-0.5 rounded border border-teal-400/30 bg-teal-500/10 text-[10px] font-mono uppercase text-teal-300">
                    {s.beat_role}
                  </span>
                )}
              </div>
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard?.writeText(s.visual_prompt || "");
                  showToast(`Copied 10s prompt for Scene ${i + 1}`, "success");
                }}
                className="px-2 py-1 rounded bg-white/5 hover:bg-white/10 text-teal-300 text-[11px]"
              >
                Copy 10s Prompt
              </button>
            </div>
            <textarea
              defaultValue={s.narration}
              onBlur={(e) => void updateSceneNarration(i, e.target.value)}
              rows={2}
              className="w-full p-2 rounded bg-[#09090b] border border-white/10 text-zinc-100"
            />
          </div>
        ))}
      </div>

      {scenes.length > 0 && (
        <details id="scriptPromptsDrawer" className="glass-card-inner p-3 text-xs space-y-2">
          <summary className="cursor-pointer font-semibold text-teal-300">
            View / Copy Generated 10s Visual Prompts ({scenes.length})
          </summary>
          {plan?.youtube_description && (
            <pre className="whitespace-pre-wrap text-zinc-300 text-[11px] bg-[#09090b] p-2 rounded border border-white/5">
              {plan.youtube_description}
            </pre>
          )}
          <div className="space-y-2 pt-2">
            {scenes.map((s, i) => (
              <div key={i} className="glass-card-inner p-3 space-y-1">
                <div className="font-bold text-teal-300">
                  Scene {i + 1} ({s.clip}) — {s.scene_title || ""}
                </div>
                <pre className="whitespace-pre-wrap text-zinc-300 text-xs bg-[#09090b] p-2 rounded border border-white/5">
                  {s.visual_prompt}
                </pre>
              </div>
            ))}
          </div>
        </details>
      )}
    </div>
  );
};
