import React, { useState } from "react";
import { Box, CheckCircle2, Circle, AlertCircle, RotateCcw } from "lucide-react";
import { apiPost } from "../../api/client";
import { useStudio } from "../../context/StudioContext";

export const StudioSpineShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const {
    currentView,
    studioNavOrigin,
    plan,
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
    loadSavedProjectBySlug,
    showView,
    jobs,
    setSelectedJobId,
    loadJobs,
    openCreateModal,
    showToast,
  } = useStudio();

  const [handoffBusy, setHandoffBusy] = useState(false);

  const inFlow = studioNavOrigin !== "tools" && ["1", "3", "5", "6", "7", "8"].includes(currentView);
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
        target_minutes: 2,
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
      id: "3",
      num: "02",
      label: "Script & Scene Prompts",
      sub: scCount ? `${scCount} scenes editable · Rewrite any beat` : "Edit narration & visual cues",
      done: Boolean(scCount),
    },
    {
      id: "5",
      num: "03",
      label: "Voiceover & Lexicon",
      sub: voCount ? `${voCount} tracks · Play & re-record any clip` : "Choose narrator & pronunciation",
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
      className="w-full max-w-[1440px] mx-auto rounded-2xl border border-white/[0.08] bg-[#0a0c11] overflow-hidden shadow-2xl grid grid-cols-1 lg:grid-cols-12 gap-0"
    >
      {/* Top Bar */}
      <div
        id="studioEditorTopBar"
        className="lg:col-span-12 flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-white/[0.08] bg-[#0c0e14]"
      >
        <div className="flex flex-wrap items-center gap-2.5 min-w-0">
          <Box className="w-4 h-4 text-teal-400 shrink-0" />
          <span className="font-mono text-[11px] font-bold tracking-wider text-amber-300 uppercase">Studio Pro</span>
          <span className="px-2 py-0.5 rounded-full border border-amber-400/40 bg-amber-500/15 text-amber-200 text-[10px] font-bold uppercase">
            Manual Step-by-Step
          </span>
          <span className="text-zinc-600">•</span>
          <select
            value={plan?.slug || ""}
            onChange={(e) => {
              if (e.target.value) void loadSavedProjectBySlug(e.target.value, currentView);
            }}
            className="px-2.5 py-1 rounded-md bg-[#07080c] border border-white/10 text-xs text-white max-w-[240px] focus:outline-none focus:border-teal-400"
          >
            <option value="">Select ready project...</option>
            {filteredSaved.map((it) => (
              <option key={it.slug} value={it.slug}>
                {it.topic} ({it.scene_count}sc)
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          {plan && (
            <span className="text-[11px] mono text-zinc-400">
              {scCount} scenes · {selectedEngine} · {selectedAspect}
            </span>
          )}
          <button
            id="btnAutoRunRest"
            type="button"
            disabled={handoffBusy}
            onClick={() => void autoCompleteFromStudio()}
            className="px-3 py-1 rounded-lg bg-teal-500/15 hover:bg-teal-500/25 border border-teal-400/40 text-teal-200 font-semibold text-[11px] transition"
            title="Hand off to Autopilot Pipeline"
          >
            {handoffBusy ? "Starting..." : "⚡ Send to Autopilot →"}
          </button>
        </div>
      </div>

      {/* Left Vertical Spine */}
      <aside
        id="studioInteractiveSpine"
        className="lg:col-span-4 p-4 border-b lg:border-b-0 lg:border-r border-white/[0.08] bg-[#090b10]"
      >
        {spineItems.map((st, idx) => {
          const isAct = st.id === currentView;
          const stepErr = studioStepErrors[st.id];
          const cardCls = stepErr
            ? "border-rose-500/55 bg-rose-500/[0.07]"
            : isAct
            ? "border-amber-400/60 bg-amber-500/[0.06] shadow-[0_0_20px_rgba(245,158,11,0.10)]"
            : st.done
            ? "border-white/[0.09] bg-[#0d1017] hover:border-emerald-500/35"
            : "border-white/[0.07] bg-[#0b0d13]/85 opacity-85 hover:opacity-100 hover:border-white/20";

          return (
            <div key={st.id} className={`relative ${idx < spineItems.length - 1 ? "pb-2" : ""}`}>
              {idx < spineItems.length - 1 && (
                <div
                  className={`absolute left-[18px] top-7 bottom-0 w-px ${
                    st.done ? "bg-emerald-500/30" : isAct ? "bg-amber-400/40" : "bg-white/[0.06]"
                  }`}
                />
              )}
              <div
                role="button"
                tabIndex={0}
                onClick={() => showView(st.id, "create")}
                className={`cursor-pointer relative w-full text-left rounded-xl border px-3 py-2.5 transition ${cardCls}`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    {stepErr ? (
                      <AlertCircle className="w-3.5 h-3.5 text-rose-400 shrink-0" />
                    ) : isAct ? (
                      <span className="w-3 h-3 rounded-full bg-amber-400 animate-pulse shrink-0" />
                    ) : st.done ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                    ) : (
                      <Circle className="w-3.5 h-3.5 text-zinc-600 shrink-0" />
                    )}
                    <span className="font-mono text-[10px] text-zinc-500 tabular-nums">{st.num}</span>
                    <span className={`font-semibold text-[12px] truncate ${isAct ? "text-white" : "text-zinc-200"}`}>
                      {st.label}
                    </span>
                  </div>
                  <span
                    className={`px-1.5 py-0.5 rounded text-[10px] font-semibold shrink-0 ${
                      stepErr
                        ? "bg-rose-500/20 text-rose-300 border border-rose-500/40"
                        : isAct
                        ? "bg-amber-500/20 text-amber-300 border border-amber-400/40"
                        : st.done
                        ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/25"
                        : "bg-white/[0.04] text-zinc-500"
                    }`}
                  >
                    {stepErr ? "Failed" : isAct ? "Editing" : st.done ? "Ready" : "Pending"}
                  </span>
                </div>
                <div className={`mt-1 pl-5 text-[10.5px] truncate ${stepErr ? "text-rose-300" : "text-zinc-400"}`}>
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

      {/* Main Stage Column */}
      <section id="mainSection" className="lg:col-span-8 p-4 bg-[#08090d] min-w-0 w-full space-y-4">
        {errObj && (
          <div
            id="studioStepRetryBanner"
            className="rounded-xl border border-rose-500/45 bg-rose-950/35 px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
          >
            <div className="space-y-0.5 min-w-0">
              <div className="font-bold text-rose-300 flex items-center gap-1.5">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>Step Failed: {errObj.actionName}</span>
              </div>
              <div className="text-rose-100/90 font-mono text-[11px] break-words">{errObj.message}</div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {errObj.retryFn && (
                <button
                  type="button"
                  onClick={() => {
                    clearStudioStepError(currentView);
                    errObj.retryFn?.();
                  }}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-500/25 hover:bg-rose-500/40 border border-rose-400/50 text-white font-bold text-[11px]"
                >
                  <RotateCcw className="w-3 h-3" /> Retry {errObj.actionName}
                </button>
              )}
              <button
                type="button"
                onClick={() => clearStudioStepError(currentView)}
                className="px-2.5 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-zinc-300 text-[11px]"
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
