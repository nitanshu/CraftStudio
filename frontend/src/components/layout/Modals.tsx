import React, { useEffect, useState } from "react";
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from "lucide-react";
import { apiPost } from "../../api/client";
import { HookSuggestionsBar } from "../common/HookSuggestionsBar";
import { useStudio } from "../../context/StudioContext";

export const Modals: React.FC = () => {
  const {
    appModal,
    resolveAppModal,
    quickLaunchOpen,
    quickLaunchMode,
    openCreateModal,
    closeCreateModal,
    createProjectModalOpen,
    closeCreateProjectModal,
    renderConfirm,
    closeRenderConfirm,
    plan,
    selectedEngine,
    selectedAspect,
    selectedLanguage,
    setSelectedLanguage,
    setSelectedVoice,
    selectedTemplate,
    activeSeriesProject,
    showView,
    setSimpleHandoff,
    setTopicDraft,
    setAngleDraft,
    setTargetMinutes,
    setSelectedJobId,
    loadJobs,
    loadChannelProjects,
    setSelectedChannelProjectId,
    applySeriesProjectDefaults,
    showToast,
    showAlertModal,
    log,
    agentLogOpen,
    setAgentLogOpen,
    agentLogs,
    clearAgentLogs,
    toasts,
    dismissToast,
    setContextTopic,
  } = useStudio();

  const [promptInput, setPromptInput] = useState("");
  const [qlName, setQlName] = useState("");
  const [qlAngle, setQlAngle] = useState("");
  const [qlEngine, setQlEngine] = useState("hyperframes");
  const [qlPlatform, setQlPlatform] = useState("both");
  const [qlLang, setQlLang] = useState("en");
  const [qlDuration, setQlDuration] = useState(2);
  const [qlBusy, setQlBusy] = useState(false);

  const [cpName, setCpName] = useState("");
  const [cpNiche, setCpNiche] = useState("");
  const [cpDesc, setCpDesc] = useState("");
  const [cpBusy, setCpBusy] = useState(false);

  useEffect(() => {
    if (appModal?.open) {
      setPromptInput(appModal.promptValue || "");
    }
  }, [appModal]);

  useEffect(() => {
    if (!quickLaunchOpen) return;
    setQlLang(selectedLanguage || "en");
    if (selectedTemplate) {
      if (["remotion", "hyperframes", "explainroo", "revideo", "inhouse_animated"].includes(selectedTemplate.engine)) {
        setQlEngine(selectedTemplate.engine);
      }
      setQlPlatform(selectedTemplate.aspect_ratio === "9:16" ? "reel" : "youtube");
      if (selectedTemplate.visual_prompt_style && !qlAngle) {
        setQlAngle(selectedTemplate.visual_prompt_style);
      }
    } else {
      setQlEngine("hyperframes");
      setQlPlatform(quickLaunchMode === "video" ? "both" : "youtube");
    }
  }, [quickLaunchOpen, quickLaunchMode, selectedTemplate]);

  const handleSubmitQuickLaunch = async () => {
    const name = qlName.trim();
    if (!name) {
      showToast("Enter a name or topic first.", "warning");
      return;
    }
    const angle = qlAngle.trim() || "Visual 3D architecture breakdown";

    if (quickLaunchMode === "project") {
      setQlBusy(true);
      try {
        const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") || "project";
        await apiPost("/api/projects/state", { slug, status: "working_on", title: name, video_url: "" });
        setContextTopic(name);
        closeCreateModal();
        showView("1", "create");
      } catch (e: any) {
        showToast(e?.message || "Failed", "error");
      } finally {
        setQlBusy(false);
      }
      return;
    }

    if (quickLaunchMode === "video") {
      if (qlEngine === "explainroo") {
        setSimpleHandoff({
          topic: name,
          angle,
          engine: "explainroo",
          aspectRatio: qlPlatform === "reel" ? "9:16" : "16:9",
          autoPreview: true,
        });
        closeCreateModal();
        showView("simple");
        return;
      }
      setTopicDraft(name);
      setAngleDraft(angle);
      setTargetMinutes(qlDuration);
      setSelectedLanguage(qlLang);
      if (qlLang === "hi") setSelectedVoice("hi-IN-SwaraNeural");
      else if (qlLang === "hinglish") setSelectedVoice("en-IN-PrabhatNeural");
      else setSelectedVoice("en-US-AndrewNeural");
      closeCreateModal();
      showView("3", "create");
      return;
    }

    setQlBusy(true);
    try {
      if (qlEngine === "explainroo") {
        const ar = qlPlatform === "reel" ? "9:16" : "16:9";
        const res = await apiPost<any>("/api/simple-video/start", {
          topic: name,
          angle,
          aspectRatio: ar,
          language: qlLang === "hi" ? "hi" : "en",
          target_seconds: qlDuration * 60,
          theme: "studio",
          quality: "fast",
        });
        setSimpleHandoff({ topic: name, angle, aspectRatio: ar, runIdToPoll: res.run_id });
        closeCreateModal();
        showView("simple");
        return;
      }
      const qlVoice =
        qlLang === "hi"
          ? "hi-IN-SwaraNeural"
          : qlLang === "hinglish"
          ? "en-IN-PrabhatNeural"
          : selectedTemplate?.voice || "en-US-AndrewNeural";
      const res = await apiPost<any>("/api/jobs/automate", {
        topic: name,
        angle,
        target_minutes: qlDuration,
        platform: qlPlatform,
        renderEngine: qlEngine,
        visual_mode: qlEngine,
        language: qlLang,
        voice: qlVoice,
        template_id: selectedTemplate?.id || null,
        channel_project_id: activeSeriesProject?.id || null,
      });
      setSelectedJobId(res.job.id);
      await loadJobs();
      closeCreateModal();
      showView("jobs");
      showToast(`Started Autopilot Run #${res.job.id} for "${name}".`, "success");
      log(`Queued automation job #${res.job.id} (${name})`);
    } catch (e: any) {
      showToast(e?.message || "Failed to queue run", "error");
    } finally {
      setQlBusy(false);
    }
  };

  const handleSubmitCreateProject = async () => {
    const name = cpName.trim();
    const niche = cpNiche.trim() || "System Design";
    if (!name) {
      showToast("Enter a Project Name first.", "warning");
      return;
    }
    setCpBusy(true);
    try {
      const res = await apiPost<any>("/api/channel-projects", {
        name,
        niche,
        description: cpDesc.trim(),
      });
      setCpName("");
      setCpNiche("");
      setCpDesc("");
      closeCreateProjectModal();
      const proj = res.project;
      setSelectedChannelProjectId(proj.id);
      applySeriesProjectDefaults(proj);
      await loadChannelProjects();
      showView("projects");
      showToast(`Created "${proj.name}" (${proj.niche}). Configure its default settings below!`, "success");
    } catch (e: any) {
      showToast(e?.message || "Create project failed", "error");
    } finally {
      setCpBusy(false);
    }
  };

  return (
    <>
      {/* Toast Stack */}
      <div id="toastStack" className="fixed bottom-4 right-4 z-[80] flex flex-col gap-2.5 max-w-sm w-full pointer-events-none px-4 sm:px-0">
        {toasts.map((t) => {
          const meta = {
            error: {
              title: "Error",
              accent: "border-l-rose-600",
              badge: "bg-rose-600 text-white",
              icon: <AlertCircle className="w-4 h-4 text-rose-600 dark:text-rose-400 shrink-0 mt-0.5" />,
            },
            warning: {
              title: "Action Needed",
              accent: "border-l-amber-500",
              badge: "bg-amber-600 text-white",
              icon: <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />,
            },
            success: {
              title: "Completed",
              accent: "border-l-emerald-600",
              badge: "bg-emerald-600 text-white",
              icon: <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />,
            },
            info: {
              title: "Notice",
              accent: "border-l-blue-600",
              badge: "bg-blue-600 text-white",
              icon: <Info className="w-4 h-4 text-blue-600 dark:text-blue-400 shrink-0 mt-0.5" />,
            },
          }[t.type];
          return (
            <div
              key={t.id}
              data-toast-type={t.type}
              className={`toast-enter pointer-events-auto flex items-start justify-between gap-2.5 px-3.5 py-3 rounded-xl border border-slate-200 dark:border-white/15 border-l-4 ${meta.accent} bg-white dark:bg-[#13141a] text-slate-900 dark:text-slate-100 shadow-[0_12px_32px_rgba(15,23,42,0.16)] text-xs`}
            >
              <div className="flex items-start gap-2.5 min-w-0 flex-1">
                {meta.icon}
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className={`px-1.5 py-0.5 rounded text-[9.5px] font-bold uppercase tracking-wide ${meta.badge}`}>
                      {meta.title}
                    </span>
                  </div>
                  <p className="mt-1 leading-snug text-slate-800 dark:text-slate-200 font-medium break-words">
                    {t.message}
                  </p>
                  {(t.type === "error" || t.type === "warning") && (
                    <button
                      type="button"
                      onClick={() => {
                        dismissToast(t.id);
                        void showAlertModal(
                          t.message,
                          t.type,
                          t.type === "error" ? "What Went Wrong — Error Details" : "Action Needed to Continue"
                        );
                      }}
                      className="mt-1.5 text-[10.5px] font-bold text-blue-600 dark:text-blue-400 hover:underline"
                    >
                      View in Modal →
                    </button>
                  )}
                </div>
              </div>
              <button
                type="button"
                aria-label="Dismiss notification"
                onClick={() => dismissToast(t.id)}
                className="p-1 rounded-md text-slate-500 hover:text-slate-900 hover:bg-slate-100 dark:text-slate-400 dark:hover:text-white dark:hover:bg-white/10 shrink-0"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          );
        })}
      </div>

      {/* Agent Log Drawer */}
      {agentLogOpen && (
        <div
          id="agentLogBackdrop"
          onClick={() => setAgentLogOpen(false)}
          className="fixed inset-0 z-30 bg-black/60"
        />
      )}
      <aside
        id="agentLogAside"
        className={`fixed inset-y-0 right-0 z-40 w-80 sm:w-96 bg-[#0d0d11] border-l border-white/[0.08] p-4 flex flex-col gap-3 shadow-2xl transform transition-transform duration-200 ${
          agentLogOpen ? "translate-x-0" : "translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between border-b border-white/[0.07] pb-3">
          <div>
            <div className="text-xs font-semibold uppercase tracking-wider text-zinc-200">Activity Log</div>
            <div className="text-[11px] text-zinc-500">Real-time actions &amp; API events</div>
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={clearAgentLogs}
              className="text-[11px] px-2 py-1 rounded bg-white/[0.04] hover:bg-white/10 text-zinc-400"
            >
              Clear
            </button>
            <button
              type="button"
              onClick={() => setAgentLogOpen(false)}
              className="p-1.5 rounded text-zinc-400 hover:text-white hover:bg-white/10"
              aria-label="Close logs"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
        <div id="agentLog" className="flex-1 text-xs mono space-y-1.5 overflow-y-auto text-zinc-300">
          {agentLogs.map((l, i) => (
            <div key={i} className="leading-snug break-words">
              {l}
            </div>
          ))}
        </div>
      </aside>

      {/* Unified Confirm / Alert / Prompt Modal */}
      {appModal?.open && (
        <div
          id="appModal"
          className="fixed inset-0 z-[70] bg-black/70 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={(e) => {
            if (e.target === e.currentTarget) resolveAppModal(false);
          }}
        >
          <div className="toast-enter w-full max-w-md rounded-2xl bg-white dark:bg-[#13141a] border border-slate-200 dark:border-white/15 shadow-2xl overflow-hidden">
            <div className="flex items-start justify-between gap-3 px-5 pt-5 pb-3 border-b border-slate-200 dark:border-white/[0.08]">
              <h3 id="appModalTitle" className="text-sm font-bold text-slate-900 dark:text-white truncate">
                {appModal.title}
              </h3>
              <button
                type="button"
                onClick={() => resolveAppModal(false)}
                className="text-slate-500 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-white p-1 rounded-lg hover:bg-slate-100 dark:hover:bg-white/10 shrink-0"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="px-5 py-4 space-y-3 max-h-[65vh] overflow-y-auto">
              <p id="appModalMsg" className="text-xs sm:text-sm text-slate-700 dark:text-zinc-200 leading-relaxed whitespace-pre-wrap">
                {appModal.message}
              </p>
              {!!appModal.items?.length && (
                <ul className="space-y-1.5 text-xs text-slate-700 dark:text-zinc-300 bg-slate-50 dark:bg-[#0b0c10] border border-slate-200 dark:border-white/[0.08] rounded-xl p-3">
                  {appModal.items.map((it, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <span className="text-blue-600 dark:text-teal-400 font-bold">{idx + 1}.</span>
                      <span>{it}</span>
                    </li>
                  ))}
                </ul>
              )}
              {appModal.showPrompt && (
                <div className="space-y-1.5">
                  <label className="block text-[11px] font-bold uppercase tracking-wider text-blue-700 dark:text-sky-300">
                    {appModal.promptLabel || "Additional Prompt (Optional)"}
                  </label>
                  <textarea
                    rows={4}
                    value={promptInput}
                    onChange={(e) => setPromptInput(e.target.value)}
                    placeholder={appModal.promptPlaceholder || ""}
                    className="w-full p-2.5 rounded-xl bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/15 focus:border-blue-500 text-xs text-slate-900 dark:text-zinc-100"
                  />
                </div>
              )}
            </div>
            <div className="flex items-center justify-end gap-2 px-5 py-3.5 bg-slate-50 dark:bg-[#0e0f14] border-t border-slate-200 dark:border-white/[0.08]">
              {!appModal.isAlert && (
                <button
                  id="appModalCancel"
                  type="button"
                  onClick={() => resolveAppModal(false)}
                  className="px-4 py-2 rounded-lg text-xs font-medium bg-white hover:bg-slate-100 border border-slate-300 text-slate-700 dark:bg-white/5 dark:hover:bg-white/10 dark:border-white/10 dark:text-zinc-200"
                >
                  {appModal.cancelText || "Cancel"}
                </button>
              )}
              <button
                id="appModalConfirm"
                type="button"
                onClick={() => resolveAppModal(true, promptInput)}
                className={`px-4 py-2 rounded-lg text-xs font-semibold ${
                  appModal.tone === "error"
                    ? "bg-rose-600 hover:bg-rose-700 text-white"
                    : "bg-blue-600 hover:bg-blue-700 dark:bg-teal-400 dark:hover:bg-teal-300 text-white dark:text-zinc-950 font-bold"
                }`}
              >
                {appModal.confirmText || "OK"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* + New Video QuickLaunch Modal */}
      {quickLaunchOpen && (
        <div
          id="quickLaunchModal"
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div className="glass-card w-full max-w-xl p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b border-white/[0.08] pb-3">
              <div>
                <h3 id="qlTitle" className="text-base font-semibold text-white">
                  {quickLaunchMode === "choose"
                    ? "New Video"
                    : quickLaunchMode === "project"
                    ? "Create Empty Project"
                    : "Studio Pipeline Video"}
                </h3>
                <p id="qlSubtitle" className="text-xs text-zinc-400 mt-0.5">
                  {quickLaunchMode === "choose"
                    ? "Choose how you want to create your video"
                    : quickLaunchMode === "automate"
                    ? "Runs all 8 stages automatically in the background."
                    : "Generate a script & scenes to review step-by-step."}
                </p>
              </div>
              <button
                type="button"
                onClick={closeCreateModal}
                className="text-zinc-400 hover:text-white p-1.5 rounded-lg hover:bg-white/5"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {quickLaunchMode === "choose" ? (
              <div id="qlChooserBody" className="grid grid-cols-1 gap-2.5 text-xs">
                <button
                  type="button"
                  onClick={() => {
                    closeCreateModal();
                    showView("simple");
                  }}
                  className="text-left glass-card-inner p-4 hover:border-teal-500/50 transition flex items-start justify-between gap-3"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-white text-sm">Instant Video</span>
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-teal-500/15 text-teal-300 border border-teal-500/30 font-medium">
                        Recommended
                      </span>
                    </div>
                    <p className="text-zinc-400 leading-relaxed">
                      Enter a topic or notes and get a narrated 2D diagram video end-to-end with Whisper sync.
                    </p>
                  </div>
                  <span className="text-zinc-500 mt-1">→</span>
                </button>
                <button
                  type="button"
                  onClick={() => openCreateModal("video")}
                  className="text-left glass-card-inner p-4 hover:border-white/25 transition flex items-start justify-between gap-3"
                >
                  <div className="space-y-1">
                    <span className="font-semibold text-white text-sm">Studio Pipeline Video</span>
                    <p className="text-zinc-400 leading-relaxed">
                      Full control over research, script, voiceover, HyperFrames / Revideo render, Critic QA, and publishing.
                    </p>
                  </div>
                  <span className="text-zinc-500 mt-1">→</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    closeCreateModal();
                    showView("analyzer");
                  }}
                  className="text-left glass-card-inner p-4 hover:border-white/25 transition flex items-start justify-between gap-3"
                >
                  <div className="space-y-1">
                    <span className="font-semibold text-white text-sm">Clone from YouTube / Reel URL</span>
                    <p className="text-zinc-400 leading-relaxed">
                      Analyze pacing, transcript, and visual style of a reference video, then recreate it cleanly.
                    </p>
                  </div>
                  <span className="text-zinc-500 mt-1">→</span>
                </button>
                <div className="pt-1 flex items-center justify-between text-[11px] text-zinc-500">
                  <span>Starting a multi-video series?</span>
                  <button
                    type="button"
                    onClick={() => openCreateModal("project")}
                    className="text-zinc-300 hover:text-teal-400"
                  >
                    Create empty project →
                  </button>
                </div>
              </div>
            ) : (
              <>
                <div id="qlFormBody" className="space-y-3 text-xs">
                  {quickLaunchMode !== "project" && (
                    <div
                      id="qlPipelineModeToggle"
                      className="flex items-center gap-1 p-1 rounded-lg bg-[#09090b] border border-white/[0.08]"
                    >
                      <button
                        id="qlModeEditorBtn"
                        type="button"
                        onClick={() => openCreateModal("video")}
                        className={`flex-1 py-1.5 rounded-md text-xs font-medium transition ${
                          quickLaunchMode === "video" ? "bg-white/10 text-white" : "text-zinc-400 hover:text-white"
                        }`}
                      >
                        Step-by-Step Editor
                      </button>
                      <button
                        id="qlModeAutoBtn"
                        type="button"
                        onClick={() => openCreateModal("automate")}
                        className={`flex-1 py-1.5 rounded-md text-xs font-medium transition ${
                          quickLaunchMode === "automate" ? "bg-white/10 text-white" : "text-zinc-400 hover:text-white"
                        }`}
                      >
                        Auto Run in Background
                      </button>
                    </div>
                  )}
                  <div>
                    <label className="block font-medium text-zinc-300 mb-1">
                      {quickLaunchMode === "project" ? "Project Name" : "Video Topic"}
                    </label>
                    <input
                      id="qlNameInput"
                      type="text"
                      value={qlName}
                      onChange={(e) => setQlName(e.target.value)}
                      placeholder="e.g. Kafka Partitioning Explained"
                      className="w-full px-3 py-2.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100 focus:outline-none focus:border-teal-400"
                    />
                  </div>
                  <div>
                    <label className="block font-medium text-zinc-300 mb-1">Niche / Focus Angle</label>
                    <input
                      id="qlAngleInput"
                      type="text"
                      value={qlAngle}
                      onChange={(e) => setQlAngle(e.target.value)}
                      placeholder="e.g. System Design • Visual architecture walkthrough"
                      className="w-full px-3 py-2.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100 focus:outline-none focus:border-teal-400"
                    />
                  </div>
                  <HookSuggestionsBar
                    topic={qlName}
                    testIdPrefix="ql"
                    onSelectHook={(hookAngle) => setQlAngle(hookAngle)}
                  />
                  {quickLaunchMode !== "project" && (
                    <div id="qlVideoOpts" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                      <div>
                        <label className="block font-medium text-zinc-300 mb-1">Visual Style</label>
                        <select
                          id="qlEngineSelect"
                          value={qlEngine}
                          onChange={(e) => setQlEngine(e.target.value)}
                          className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10"
                        >
                          <option value="remotion">Data Charts &amp; Range Bars (Remotion)</option>
                          <option value="hyperframes">Motion Graphics Web (HyperFrames)</option>
                          <option value="explainroo">Instant Video ($0 2D Studio)</option>
                          <option value="revideo">Animated Scene Canvas (Revideo)</option>
                          <option value="inhouse_animated">Fast 2.5D CPU Animator</option>
                        </select>
                      </div>
                      <div>
                        <label className="block font-medium text-zinc-300 mb-1">Platform Output</label>
                        <select
                          id="qlPlatformSelect"
                          value={qlPlatform}
                          onChange={(e) => setQlPlatform(e.target.value)}
                          className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10"
                        >
                          <option value="both">YouTube (16:9) + Reel (9:16)</option>
                          <option value="youtube">YouTube Video (16:9)</option>
                          <option value="reel">Instagram Reel / Short (9:16)</option>
                        </select>
                      </div>
                      <div>
                        <label className="block font-medium text-zinc-300 mb-1">Script Language</label>
                        <select
                          id="qlLangSelect"
                          value={qlLang}
                          onChange={(e) => setQlLang(e.target.value)}
                          className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10"
                        >
                          <option value="en">English</option>
                          <option value="hi">Hindi (हिंदी)</option>
                          <option value="hinglish">Hinglish (Hindi + English)</option>
                        </select>
                      </div>
                      <div>
                        <label className="block font-medium text-zinc-300 mb-1">Target Duration</label>
                        <select
                          id="qlDurationSelect"
                          value={qlDuration}
                          onChange={(e) => setQlDuration(Number(e.target.value))}
                          className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10"
                        >
                          <option value={1}>~1 min (6 slides • Shorts / Reels)</option>
                          <option value={2}>~2 min (12 slides • Explainer)</option>
                          <option value={3}>~3 min (18 slides • Deep Dive)</option>
                          <option value={4}>~4 min (24 slides • Deep Dive)</option>
                          <option value={5}>~5 min (30 slides • Masterclass)</option>
                        </select>
                      </div>
                    </div>
                  )}
                </div>
                <div className="flex items-center justify-between gap-2 pt-2 border-t border-white/[0.08]">
                  <button
                    type="button"
                    onClick={() => openCreateModal("choose")}
                    className="px-3 py-2 rounded-lg text-zinc-400 text-xs hover:text-white"
                  >
                    ← Back
                  </button>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={closeCreateModal}
                      className="px-4 py-2 rounded-lg bg-white/5 text-zinc-300 text-xs hover:bg-white/10"
                    >
                      Cancel
                    </button>
                    <button
                      id="qlSubmitBtn"
                      type="button"
                      disabled={qlBusy}
                      onClick={() => void handleSubmitQuickLaunch()}
                      className="px-5 py-2 rounded-lg bg-teal-500 text-zinc-950 font-semibold text-xs hover:bg-teal-400"
                    >
                      {qlBusy
                        ? "Starting..."
                        : quickLaunchMode === "automate"
                        ? "Start Background Run"
                        : quickLaunchMode === "project"
                        ? "Create Project →"
                        : "Draft Script →"}
                    </button>
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* GPU / RAM Render Confirmation Dialog */}
      {renderConfirm.open && (
        <div
          id="renderConfirmModal"
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div className="glass-card w-full max-w-md p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b border-white/10 pb-3">
              <div>
                <h3 className="text-base font-extrabold text-amber-300">Confirm Scene Generation &amp; Render</h3>
                <p className="text-[11px] text-zinc-400 mt-0.5">
                  Approval protects your 8 GB VRAM (RTX 3050) and system RAM (16 GB)
                </p>
              </div>
              <button
                type="button"
                onClick={() => closeRenderConfirm(false)}
                className="text-zinc-400 hover:text-white p-1 rounded bg-white/5"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="space-y-2 text-xs text-zinc-200 bg-[#09090b] p-3.5 rounded-xl border border-white/10">
              <div>
                <span className="text-zinc-400">Project Topic:</span>{" "}
                <strong className="text-white">{plan?.topic || plan?.slug || "Project"}</strong>
              </div>
              <div>
                <span className="text-zinc-400">Engine / Format:</span>{" "}
                <strong className="text-teal-300 mono">
                  {renderConfirm.mode === "compare" ? "3 Engines" : selectedEngine}
                </strong>{" "}
                • <strong className="text-sky-300 mono">{selectedAspect} (Single Mode)</strong>
              </div>
              <div className="pt-1.5 text-amber-300 text-[11px] leading-relaxed">
                {renderConfirm.mode === "clips"
                  ? `Step 1: Generate ${plan?.scenes?.length || 0} scene clips (${selectedAspect}).`
                  : renderConfirm.mode === "compare"
                  ? `Preview Scene 1 sequentially across 3 engines (${selectedAspect}).`
                  : `Step 2: Stitch ${plan?.scenes?.length || 0} scenes into single ${selectedAspect} MP4.`}{" "}
                Proceed?
              </div>
            </div>
            <div className="flex items-center justify-end gap-2 pt-2 border-t border-white/10">
              <button
                type="button"
                onClick={() => closeRenderConfirm(false)}
                className="px-4 py-2 rounded-lg bg-white/5 text-zinc-300 text-xs hover:bg-white/10 font-semibold"
              >
                Cancel
              </button>
              <button
                id="renderConfirmYesBtn"
                type="button"
                onClick={() => closeRenderConfirm(true)}
                className="px-5 py-2 rounded-lg bg-teal-400 text-zinc-950 font-extrabold text-xs hover:bg-teal-300"
              >
                Yes, Render Now
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Create Series Project Modal */}
      {createProjectModalOpen && (
        <div
          id="createProjectModal"
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div className="glass-card border-teal-500/35 w-full max-w-md p-5 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b border-white/10 pb-3">
              <div>
                <h3 className="text-base font-extrabold text-white">Create New Project</h3>
                <p className="text-[11px] text-zinc-400 mt-0.5">
                  Name your series &amp; niche first — then configure defaults in My Projects.
                </p>
              </div>
              <button
                type="button"
                onClick={closeCreateProjectModal}
                className="text-zinc-400 hover:text-white p-1 rounded bg-white/5"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="space-y-3 text-xs">
              <div>
                <label className="block text-[11px] font-semibold text-zinc-300 mb-1">Project Name</label>
                <input
                  id="cpNameInput"
                  type="text"
                  value={cpName}
                  onChange={(e) => setCpName(e.target.value)}
                  placeholder="e.g. System Design Series or Kids Content"
                  className="w-full px-3 py-2.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100 focus:outline-none focus:border-teal-400"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-zinc-300 mb-1">Niche</label>
                <input
                  id="cpNicheInput"
                  type="text"
                  value={cpNiche}
                  onChange={(e) => setCpNiche(e.target.value)}
                  placeholder="e.g. System Design, Kids Content, Animated Reels"
                  className="w-full px-3 py-2.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100 focus:outline-none focus:border-teal-400"
                />
                <div className="flex flex-wrap gap-1.5 mt-2">
                  {[
                    ["System Design", "System Design Series", "text-teal-200"],
                    ["Kids Content", "Kids Content", "text-amber-200"],
                    ["Animated Reels", "Animated Reels", "text-fuchsia-200"],
                  ].map(([nicheVal, titleVal, cls]) => (
                    <button
                      key={nicheVal}
                      type="button"
                      onClick={() => {
                        setCpNiche(nicheVal);
                        if (!cpName.trim()) setCpName(titleVal);
                      }}
                      className={`px-2 py-0.5 rounded bg-white/[0.05] hover:bg-white/10 border border-white/10 text-[10.5px] ${cls}`}
                    >
                      {nicheVal}
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-zinc-300 mb-1">Description (Optional)</label>
                <input
                  id="cpDescInput"
                  type="text"
                  value={cpDesc}
                  onChange={(e) => setCpDesc(e.target.value)}
                  placeholder="Notes on target audience or release order"
                  className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100 focus:outline-none focus:border-teal-400"
                />
              </div>
            </div>
            <div className="flex items-center justify-end gap-2 pt-2 border-t border-white/10">
              <button
                type="button"
                onClick={closeCreateProjectModal}
                className="px-4 py-2 rounded-lg bg-white/5 text-zinc-300 text-xs hover:bg-white/10 font-semibold"
              >
                Cancel
              </button>
              <button
                id="cpSubmitBtn"
                type="button"
                disabled={cpBusy}
                onClick={() => void handleSubmitCreateProject()}
                className="px-5 py-2 rounded-lg bg-teal-400 text-zinc-950 font-extrabold text-xs hover:bg-teal-300"
              >
                {cpBusy ? "Creating..." : "Create & Configure Defaults →"}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
};
