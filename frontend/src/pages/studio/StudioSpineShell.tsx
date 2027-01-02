import React, { useEffect, useState } from "react";
import { Box, CheckCircle2, Circle, AlertCircle, RotateCcw, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { apiPost, getToken } from "../../api/client";
import { useStudio } from "../../context/StudioContext";

export const StudioSpineShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const {
    currentView,
    studioNavOrigin,
    plan,
    setPlan,
    contextTopic,
    voiceSegments,
    clipItems,
    scenesGenerated,
    selectedEngine,
    selectedAspect,
    selectedVoice,
    issues,
    studioStepErrors,
    clearStudioStepError,
    savedProjects,
    loadSavedProjects,
    loadSavedProjectBySlug,
    showView,
    jobs,
    setSelectedJobId,
    loadJobs,
    openCreateModal,
    showToast,
  } = useStudio();

  const [handoffBusy, setHandoffBusy] = useState(false);
  const [spineHidden, setSpineHidden] = useState(false);

  useEffect(() => {
    setSpineHidden(currentView === "dub");
  }, [currentView]);

  const inFlow = studioNavOrigin !== "tools" && ["1", "podcast", "3", "5", "6", "dub", "7", "8"].includes(currentView);
  const scCount = plan?.scenes?.length || 0;
  const voCount = voiceSegments.length;
  const clipCount = clipItems.length;
  const errObj = inFlow ? studioStepErrors[currentView] : undefined;

  const autoCompleteFromStudio = async () => {
    const activeJobs = jobs.filter((j) => j.status === "running" || j.status === "queued").length;
    if (activeJobs > 0) {
      showToast("An automated pipeline run is already active.", "warning");
      return;
    }
    if (!plan?.slug) {
      openCreateModal("automate");
      return;
    }
    setHandoffBusy(true);
    try {
      const res = await apiPost<any>("/api/jobs/automate", {
        topic: plan.topic || plan.slug,
        angle: plan.context || "Obsidian architecture breakdown",
        target_minutes: plan.target_minutes || 2,
        platform: selectedAspect === "9:16" ? "reel" : "youtube",
        renderEngine: selectedEngine,
        visual_mode: selectedEngine,
        voice: selectedVoice,
        preseeded_slug: plan.slug,
        preserve_existing_audio: Boolean(voiceSegments.length),
      });
      setSelectedJobId(res.job.id);
      await loadJobs();
      showView("jobs");
      showToast(`Started Autopilot Run #${res.job.id} from "${plan.topic}".`, "success");
    } catch (e: any) {
      showToast(e?.message || "Failed to send to Autopilot", "error");
    } finally {
      setHandoffBusy(false);
    }
  };

  if (!inFlow) {
    return (
      <div id="studioShellFrame" className="w-full max-w-[1440px] mx-auto">
        <section id="mainSection" className="w-full space-y-5">
          {children}
        </section>
      </div>
    );
  }

  const spineItems = [
    {
      id: "1",
      num: "01",
      label: "Research & Content Gaps",
      sub: `${contextTopic || "Topic discovery"} · Manual scan`,
      done: Boolean(plan),
    },
    {
      id: "podcast",
      num: "🎙",
      label: "Podcast-First (Record → Scenes)",
      sub: "Optional · Record full audio first, auto-split scenes",
      done: Boolean((plan as any)?.podcast_mode),
      beta: true,
    },
    {
      id: "3",
      num: "02",
      label: "Script & Scene Prompts",
      sub: scCount ? `${scCount} scenes editable · Rewrite any beat` : "Edit narration & visual cues",
      done: Boolean(scCount),
    },
    {
      id: "5",
      num: "03",
      label: "Record Voice / Voiceover",
      sub: voCount ? `${voCount} tracks · Record or play any scene` : "Record your own voice (EN/HI) or AI TTS",
      done: Boolean(voCount),
    },
    {
      id: "6",
      num: "04",
      label: "Visual Engine & Clips",
      sub: clipCount ? `${clipCount} clips (${selectedEngine}) · Or manual` : `${selectedEngine} · ${selectedAspect} · Compare`,
      done: Boolean(scenesGenerated || clipCount),
    },
    {
      id: "dub",
      num: "β",
      label: "Live Video Dubbing (Beta)",
      sub: "Optional · Record voice while video plays (skip if AI)",
      done: Boolean((plan as any)?.dub_session?.dubbed_video_url),
      beta: true,
    },
    {
      id: "7",
      num: "05",
      label: "Critic Audit & Prompt Fixer",
      sub: issues.length ? `${issues.length} issue(s) · Custom prompt fixes` : "Inspect frames & apply rebuild/BGM",
      done: false,
    },
    {
      id: "8",
      num: "06",
      label: "Packaging & Export Pack",
      sub: "Title/Tags simulator, chapters & ZIP",
      done: false,
    },
  ];

  const filteredSaved = savedProjects.filter((it) => !/^Persistence Check persist_script_/i.test(it.topic || it.slug || ""));

  return (
    <div
      id="studioShellFrame"
      className={`w-full ${
        spineHidden ? "max-w-[1680px]" : "max-w-[1440px]"
      } mx-auto rounded-2xl border border-slate-200 bg-white dark:border-white/[0.08] dark:bg-[#0a0c11] overflow-hidden shadow-sm dark:shadow-2xl grid grid-cols-1 lg:grid-cols-12 gap-0`}
    >
      {/* Top Bar */}
      <div
        id="studioEditorTopBar"
        className="lg:col-span-12 flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-slate-200 bg-slate-50/70 dark:border-white/[0.08] dark:bg-[#0c0e14]"
      >
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <Box className="w-4 h-4 text-blue-600 dark:text-teal-400 shrink-0" />
          <span className="font-mono text-xs font-bold tracking-wider text-blue-700 dark:text-amber-300 uppercase">Studio Pro</span>
          <span className="px-2.5 py-0.5 rounded-full border border-blue-200 bg-blue-50 text-blue-700 dark:border-amber-400/40 dark:bg-amber-500/15 dark:text-amber-200 text-xs font-bold uppercase">
            Manual Step-by-Step
          </span>
          <span className="text-slate-500 dark:text-zinc-400">•</span>
          <div className="inline-flex items-center gap-1.5">
            <label htmlFor="loadSavedProjectSelect" className="text-[11px] font-semibold text-blue-700 dark:text-teal-300 whitespace-nowrap">
              Load Saved Project
            </label>
            <select
              id="loadSavedProjectSelect"
              value={plan?.slug || ""}
              onChange={(e) => {
                const val = e.target.value;
                if (!val) {
                  setPlan(null);
                  localStorage.removeItem(`craft_active_slug_${getToken()}`);
                  return;
                }
                void loadSavedProjectBySlug(val, currentView);
              }}
              className="px-2.5 py-1.5 rounded-lg bg-white border border-slate-300 text-xs text-slate-900 dark:bg-[#07080c] dark:border-white/10 dark:text-white max-w-[240px] focus:outline-none focus:border-blue-600 dark:focus:border-teal-400"
            >
              <option value="">Choose a saved project...</option>
              {filteredSaved.map((it) => (
                <option key={it.slug} value={it.slug}>
                  {it.topic} ({it.scene_count}sc)
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => void loadSavedProjects()}
              className="px-2 py-1.5 rounded-lg bg-white hover:bg-slate-100 border border-slate-300 text-[11px] text-slate-700 dark:bg-white/5 dark:hover:bg-white/10 dark:border-white/10 dark:text-zinc-300"
              title="Refresh saved projects"
            >
              ↻
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {spineHidden && currentView === "dub" && (
            <button
              type="button"
              onClick={() => showView("6", "create")}
              className="px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 border border-slate-300 text-slate-700 dark:bg-white/5 dark:hover:bg-white/10 dark:border-white/10 dark:text-zinc-200 font-semibold text-xs transition"
            >
              ← Back to Render
            </button>
          )}
          <button
            id="btnToggleStudioSpine"
            type="button"
            onClick={() => setSpineHidden((v) => !v)}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 border border-slate-300 text-slate-700 dark:bg-white/5 dark:hover:bg-white/10 dark:border-white/10 dark:text-zinc-200 font-semibold text-xs transition"
            title={spineHidden ? "Show Studio Pro process steps" : "Hide process steps for a bigger workspace"}
          >
            {spineHidden ? (
              <>
                <PanelLeftOpen className="w-3.5 h-3.5" /> Show Process Steps
              </>
            ) : (
              <>
                <PanelLeftClose className="w-3.5 h-3.5" /> Hide Steps
              </>
            )}
          </button>
          {plan && !spineHidden && (
            <span className="text-xs mono text-slate-500 dark:text-zinc-400">
              {scCount} scenes · {selectedEngine} · {selectedAspect}
            </span>
          )}
          <button
            id="btnAutoRunRest"
            type="button"
            disabled={handoffBusy}
            onClick={() => void autoCompleteFromStudio()}
            className="px-3.5 py-1.5 rounded-lg bg-blue-50 hover:bg-blue-100 border border-blue-200 text-blue-700 dark:bg-teal-500/15 dark:hover:bg-teal-500/25 dark:border-teal-400/40 dark:text-teal-200 font-semibold text-xs transition"
            title="Hand off to Autopilot Pipeline"
          >
            {handoffBusy ? "Starting..." : "⚡ Send to Autopilot →"}
          </button>
        </div>
      </div>

      {/* Left Vertical Spine (collapsible / auto-hidden during Live Video Dubbing) */}
      {!spineHidden && (
        <aside
          id="studioInteractiveSpine"
          className="lg:col-span-4 p-4 border-b lg:border-b-0 lg:border-r border-slate-200 bg-slate-50/50 dark:border-white/[0.08] dark:bg-[#090b10]"
        >
        {spineItems.map((st, idx) => {
          const isAct = st.id === currentView;
          const stepErr = studioStepErrors[st.id];
          const cardCls = stepErr
            ? "border-rose-300 bg-rose-50 dark:border-rose-500/55 dark:bg-rose-500/[0.07]"
            : isAct
            ? "border-blue-600 bg-blue-50/90 shadow-xs dark:border-amber-400/60 dark:bg-amber-500/[0.06] dark:shadow-[0_0_20px_rgba(245,158,11,0.10)]"
            : st.done
            ? "border-slate-200 bg-white hover:border-emerald-400 dark:border-white/[0.09] dark:bg-[#0d1017] dark:hover:border-emerald-500/35"
            : "border-slate-200 bg-white/80 hover:border-slate-300 dark:border-white/[0.07] dark:bg-[#0b0d13]/85 opacity-90 hover:opacity-100 dark:hover:border-white/20";

          return (
            <div key={st.id} className={`relative ${idx < spineItems.length - 1 ? "pb-2.5" : ""}`}>
              {idx < spineItems.length - 1 && (
                <div
                  className={`absolute left-[18px] top-7 bottom-0 w-px ${
                    st.done ? "bg-emerald-400/60 dark:bg-emerald-500/30" : isAct ? "bg-blue-400 dark:bg-amber-400/40" : "bg-slate-200 dark:bg-white/[0.06]"
                  }`}
                />
              )}
              <div
                role="button"
                tabIndex={0}
                onClick={() => showView(st.id, "create")}
                className={`cursor-pointer relative w-full text-left rounded-xl border px-3.5 py-2.5 transition ${cardCls}`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    {stepErr ? (
                      <AlertCircle className="w-4 h-4 text-rose-600 dark:text-rose-400 shrink-0" />
                    ) : isAct ? (
                      <span className="w-3 h-3 rounded-full bg-blue-600 dark:bg-amber-400 animate-pulse shrink-0" />
                    ) : st.done ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0" />
                    ) : (
                      <Circle className="w-4 h-4 text-slate-300 dark:text-zinc-600 shrink-0" />
                    )}
                    <span className="font-mono text-xs text-slate-500 dark:text-zinc-500 tabular-nums">{st.num}</span>
                    <span className={`font-semibold text-sm truncate ${isAct ? "text-blue-900 dark:text-white" : "text-slate-800 dark:text-zinc-200"}`}>
                      {st.label}
                    </span>
                  </div>
                    <span
                      className={`px-2 py-0.5 rounded text-xs font-semibold shrink-0 ${
                        stepErr
                          ? "bg-rose-100 text-rose-700 border border-rose-300 dark:bg-rose-500/20 dark:text-rose-300 dark:border-rose-500/40"
                          : isAct
                          ? "bg-blue-600 text-white border border-blue-700 dark:bg-amber-500/20 dark:text-amber-300 dark:border-amber-400/40"
                          : st.done
                          ? "bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/25"
                          : (st as any).beta
                          ? "bg-violet-50 text-violet-700 border border-violet-200 dark:bg-violet-500/15 dark:text-violet-300 dark:border-violet-400/35"
                          : "bg-slate-100 text-slate-600 dark:bg-white/[0.04] dark:text-zinc-500"
                      }`}
                    >
                      {stepErr ? "Failed" : isAct ? "Editing" : st.done ? "Ready" : (st as any).beta ? "BETA" : "Pending"}
                    </span>
                </div>
                <div className={`mt-1 pl-6 text-xs truncate ${stepErr ? "text-rose-600 dark:text-rose-300" : "text-slate-500 dark:text-zinc-400"}`}>
                  {stepErr ? stepErr.message : st.sub}
                </div>
                {stepErr?.retryFn && (
                  <div className="mt-2 pl-5">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        clearStudioStepError(st.id);
                        showView(st.id, "create");
                        stepErr.retryFn?.();
                      }}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-rose-500/25 hover:bg-rose-500/40 border border-rose-400/50 text-white font-semibold text-[10px]"
                    >
                      <RotateCcw className="w-3 h-3" /> Retry
                    </button>
                  </div>
                )}
              </div>
            </div>
          );
        })}
        </aside>
      )}

      {/* Main Stage Column */}
      <section
        id="mainSection"
        className={`${spineHidden ? "lg:col-span-12" : "lg:col-span-8"} p-4 bg-white dark:bg-[#08090d] min-w-0 w-full space-y-4`}
      >
        {errObj && (
          <div
            id="studioStepRetryBanner"
            className="rounded-xl border border-rose-300 bg-rose-50 dark:border-rose-500/45 dark:bg-rose-950/35 px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
          >
            <div className="space-y-0.5 min-w-0">
              <div className="font-bold text-rose-700 dark:text-rose-300 flex items-center gap-1.5">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>Step Failed: {errObj.actionName}</span>
              </div>
              <div className="text-rose-900 dark:text-rose-100/90 font-mono text-[11px] break-words">{errObj.message}</div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {errObj.retryFn && (
                <button
                  type="button"
                  onClick={() => {
                    clearStudioStepError(currentView);
                    errObj.retryFn?.();
                  }}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-bold text-[11px]"
                >
                  <RotateCcw className="w-3 h-3" /> Retry {errObj.actionName}
                </button>
              )}
              <button
                type="button"
                onClick={() => clearStudioStepError(currentView)}
                className="px-2.5 py-1.5 rounded-lg bg-white hover:bg-slate-100 border border-slate-300 text-slate-700 dark:bg-white/5 dark:hover:bg-white/10 dark:border-white/10 dark:text-zinc-300 text-[11px]"
              >
                Dismiss
              </button>
            </div>
          </div>
        )}
        {children}
      </section>
    </div>
  );
};
