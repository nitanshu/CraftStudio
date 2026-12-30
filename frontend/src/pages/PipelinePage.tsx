import React, { useMemo, useState } from "react";
import { AlertCircle, Box, CheckCircle2, Circle, Download, RotateCcw, Square } from "lucide-react";
import { apiPost } from "../api/client";
import { VideoReviewStrip } from "../components/common/VideoReviewStrip";
import { useStudio } from "../context/StudioContext";
import { fmtMmSs } from "../utils/format";

export const PipelinePage: React.FC = () => {
  const {
    jobs,
    selectedJobId,
    setSelectedJobId,
    loadJobs,
    loadDashboard,
    loadSavedProjectBySlug,
    openCreateModal,
    discardVideoProject,
    showToast,
    log,
  } = useStudio();

  const [stepFilter, setStepFilter] = useState<string>("all");
  const [drawerTab, setDrawerTab] = useState<"logs" | "prompts" | "qa" | "seo" | "assets" | "trace">("logs");
  const [busyAction, setBusyAction] = useState(false);

  const hasLiveRun = jobs.some((j) => j.status === "running" || j.status === "queued");
  const activeJob = useMemo(() => {
    if (!jobs.length || selectedJobId == null) return null;
    return jobs.find((j) => j.id === selectedJobId) || null;
  }, [jobs, selectedJobId]);

  const cancelJob = async (jobId: number) => {
    setBusyAction(true);
    try {
      await apiPost(`/api/jobs/${jobId}/cancel`, {});
      await loadJobs();
      await loadDashboard();
      showToast(`Stopped run #${jobId}.`, "info");
      log(`⏹ Stopped background run #${jobId}.`);
    } catch (e: any) {
      showToast(e?.message || "Stop failed", "error");
    } finally {
      setBusyAction(false);
    }
  };

  const retryJob = async (jobId: number, fromStep: string | null = null, resume = true) => {
    setBusyAction(true);
    try {
      const body: Record<string, any> = { resume };
      if (fromStep) body.from_step = fromStep;
      const res = await apiPost<any>(`/api/jobs/${jobId}/retry`, body);
      if (res?.job?.id) setSelectedJobId(res.job.id);
      setStepFilter(fromStep || res?.resumed_from || "all");
      await loadJobs();
      showToast(
        res?.in_place
          ? `Retrying Run #${jobId} from ${String(res?.resumed_from || fromStep || "script").toUpperCase()}...`
          : `Restarted run #${res?.job?.id || jobId}.`,
        "info"
      );
    } catch (e: any) {
      showToast(e?.message || "Retry failed", "error");
    } finally {
      setBusyAction(false);
    }
  };

  const jobSteps = activeJob?.steps || [];
  const doneCount = jobSteps.filter((s) => s.status === "done").length;
  const pct = activeJob?.status === "completed" ? 100 : Math.round((doneCount / Math.max(1, jobSteps.length)) * 100);

  const computeElapsed = (): string => {
    if (!activeJob) return "00:00";
    const starts = jobSteps.map((s) => (s.started_at ? Date.parse(s.started_at) : 0)).filter(Boolean);
    const t0 = starts.length ? Math.min(...starts) : activeJob.created_at ? Date.parse(activeJob.created_at) : 0;
    if (!t0) return "00:00";
    const fins = jobSteps.map((s) => (s.finished_at ? Date.parse(s.finished_at) : 0)).filter(Boolean);
    const isLive = activeJob.status === "running" || activeJob.status === "queued";
    const t1 = isLive ? Date.now() : fins.length ? Math.max(...fins) : Date.now();
    return fmtMmSs(Math.max(0, (t1 - t0) / 1000));
  };

  const res = activeJob?.result || {};
  const centerVideoSrc = res.video_fixed || res.video_16x9 || res.video_9x16 || "";
  const critIssues = res.critic?.issues || [];
  const seo = res.seo || {};
  const thumbs = res.thumbnails || [];
  const visibleSteps = stepFilter === "all" ? jobSteps : jobSteps.filter((s) => s.key === stepFilter);
  const runningStep = jobSteps.find((s) => s.status === "running") || jobSteps.find((s) => s.status === "failed") || jobSteps[0];

  const liveJob = jobs.find((j) => j.status === "running" || j.status === "queued") || activeJob;

  return (
    <div id="view-jobs" className="view space-y-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-3 pb-1">
        <div className="flex flex-wrap items-center gap-2.5 min-w-0 flex-1">
          <div className="text-sm font-bold text-slate-900 dark:text-white tracking-tight shrink-0">Autopilot Runs</div>
          <span className="px-2.5 py-0.5 rounded-full bg-blue-50 border border-blue-200 text-blue-700 dark:bg-[#66fcf1]/15 dark:border-[#66fcf1]/40 dark:text-[#66fcf1] text-xs font-bold uppercase tracking-wider shrink-0">
            AUTOPILOT · HANDS-FREE QUEUE
          </span>
          <span className="hidden xl:inline text-slate-600 dark:text-zinc-400 truncate">
            Submit a topic once — Stages 01 → 08 execute automatically in background
          </span>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {hasLiveRun && liveJob && (
            <>
              <button
                id="btnPauseActiveJob"
                type="button"
                disabled={busyAction}
                onClick={() => void cancelJob(liveJob.id)}
                className="px-3 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 border border-amber-400/45 text-amber-200 font-bold transition"
              >
                ⏸ Pause
              </button>
              <button
                id="btnAbortActiveJob"
                type="button"
                disabled={busyAction}
                onClick={() => void cancelJob(liveJob.id)}
                className="px-3 py-1.5 rounded-lg bg-rose-500/20 hover:bg-rose-500/35 border border-rose-400/50 text-rose-200 font-bold transition"
              >
                ⏹ Abort Run
              </button>
            </>
          )}
          <button
            id="btnNewAutoVideo"
            type="button"
            disabled={hasLiveRun}
            onClick={() => openCreateModal("automate")}
            className="px-3.5 py-1.5 rounded-lg bg-[#66fcf1] text-zinc-950 font-bold hover:bg-teal-300 transition"
          >
            + New Automated Video
          </button>
        </div>
      </div>

      {jobs.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 pb-1">
          <div className="flex items-center gap-2 min-w-0 flex-1 max-w-2xl">
            <span
              className={`w-2 h-2 rounded-full shrink-0 ${
                activeJob?.status === "completed"
                  ? "bg-emerald-400"
                  : activeJob?.status === "running"
                  ? "bg-teal-400 animate-pulse"
                  : activeJob?.status === "paused"
                  ? "bg-amber-400"
                  : activeJob?.status === "failed"
                  ? "bg-rose-400"
                  : "bg-slate-400 dark:bg-zinc-500"
              }`}
            />
            <label htmlFor="autopilotRunSelect" className="text-[11px] font-semibold uppercase tracking-wider text-slate-600 dark:text-zinc-400">
              Run
            </label>
            <select
              id="autopilotRunSelect"
              value={selectedJobId ?? ""}
              onChange={(e) => {
                const raw = e.target.value;
                setSelectedJobId(raw ? Number(raw) : null);
                setStepFilter("all");
              }}
              className="w-full max-w-md bg-white border border-slate-300 text-slate-900 dark:bg-[#0b0d12] dark:border-white/[0.09] dark:text-zinc-100 rounded-lg px-2.5 py-1.5 text-xs"
            >
              <option value="">Choose a pipeline run...</option>
              {jobs.slice(0, 25).map((j) => (
                <option key={j.id} value={j.id}>
                  #{j.id} · {j.topic} · {String(j.status).toUpperCase()}
                </option>
              ))}
            </select>
            <span className="text-[10px] font-mono text-slate-600 dark:text-zinc-400 shrink-0">
              {jobs.length} run{jobs.length === 1 ? "" : "s"}
            </span>
          </div>
        </div>
      )}

      {!activeJob ? (
        <div className="rounded-2xl border border-slate-200 bg-white dark:border-white/[0.08] dark:bg-[#0c0e14] p-10 text-center text-slate-600 dark:text-zinc-400">
          {jobs.length > 0 ? (
            <>
              Select a run from <strong className="text-slate-900 dark:text-white">Run</strong> above to inspect stages &amp; logs, or click{" "}
              <strong className="text-blue-700 dark:text-teal-300">+ New Automated Video</strong> to queue a new 8-stage run.
            </>
          ) : (
            <>
              No background automation runs yet. Click <strong className="text-blue-700 dark:text-teal-300">+ New Automated Video</strong> to queue a full 8-stage run.
            </>
          )}
        </div>
      ) : (
        <>

          <div id="studioWorkspaceRoot" className="rounded-2xl border border-white/[0.08] bg-[#0a0c11] overflow-hidden shadow-2xl">
            {/* Workspace Header */}
            <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-white/[0.08] bg-[#0c0e14]">
              <div className="flex flex-wrap items-center gap-2.5 min-w-0">
                <Box className="w-4 h-4 text-teal-400 shrink-0" />
                <span className="font-mono text-[11px] font-bold tracking-wider text-zinc-400 uppercase">Studio</span>
                <span className="text-zinc-400">•</span>
                <span className="font-mono text-[11px] font-semibold text-zinc-300">RUN #{activeJob.id}</span>
                <span className="px-2.5 py-0.5 rounded-md bg-white/[0.05] border border-white/[0.08] text-xs font-semibold text-white truncate max-w-[280px]">
                  {activeJob.topic}
                </span>
                <span className="px-2 py-0.5 rounded-full border border-white/10 text-[10px] font-bold uppercase text-teal-300">
                  {activeJob.status}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-3 shrink-0">
                <div className="flex items-center gap-2">
                  <div className="w-28 h-1.5 rounded-full bg-zinc-800 overflow-hidden">
                    <div
                      className={`h-full transition-all ${activeJob.status === "failed" ? "bg-rose-400" : "bg-teal-400"}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                  <span className="font-mono text-[11px] text-zinc-300 tabular-nums">{pct}% Complete</span>
                </div>
                {(activeJob.slug || res.slug) && (
                  <button
                    type="button"
                    onClick={() => void loadSavedProjectBySlug(activeJob.slug || res.slug || "", "3")}
                    className="px-2.5 py-1 rounded-lg bg-white/[0.06] hover:bg-white/10 border border-white/10 text-amber-200 font-semibold text-[11px]"
                  >
                    Edit in Studio
                  </button>
                )}
                {activeJob.status === "running" || activeJob.status === "queued" ? (
                  <button
                    id="cancelAutomationJob"
                    type="button"
                    disabled={busyAction}
                    onClick={() => void cancelJob(activeJob.id)}
                    className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/40 text-rose-200 font-semibold text-[11px]"
                  >
                    <Square className="w-3 h-3 fill-current" /> Stop Run
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={busyAction}
                    onClick={() =>
                      void retryJob(
                        activeJob.id,
                        activeJob.failed_step === "ypp_gate" ? "seo" : activeJob.failed_step || "script",
                        activeJob.status === "failed" || activeJob.status === "paused"
                      )
                    }
                    className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-teal-400 hover:bg-teal-300 text-zinc-950 font-bold text-[11px]"
                  >
                    <RotateCcw className="w-3 h-3" />{" "}
                    {activeJob.status === "paused"
                      ? "Resume YPP Gate"
                      : activeJob.status === "failed"
                      ? `Retry ${activeJob.failed_step || "Step"}`
                      : "Restart Run"}
                  </button>
                )}
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-0">
              {/* Left Vertical Stepper */}
              <div className="lg:col-span-4 p-4 border-b lg:border-b-0 lg:border-r border-white/[0.08] bg-[#090b10] max-h-[680px] overflow-y-auto">
                {jobSteps.map((st, idx) => {
                  const isSel = stepFilter === st.key;
                  const canRetry =
                    st.status === "failed" || (activeJob.status === "cancelled" && activeJob.failed_step === st.key);
                  return (
                    <div key={st.key} className={`relative ${idx < jobSteps.length - 1 ? "pb-2" : ""}`}>
                      {idx < jobSteps.length - 1 && (
                        <div className="absolute left-[18px] top-7 bottom-0 w-px bg-white/[0.06]" />
                      )}
                      <div
                        role="button"
                        tabIndex={0}
                        onClick={() => setStepFilter(st.key)}
                        className={`cursor-pointer relative w-full text-left rounded-xl border px-3 py-2.5 transition ${
                          st.status === "running"
                            ? "border-teal-400/65 bg-teal-500/[0.07]"
                            : st.status === "failed"
                            ? "border-rose-500/55 bg-rose-500/[0.07]"
                            : "border-white/[0.08] bg-[#0d1017] hover:border-white/20"
                        } ${isSel ? "ring-1 ring-teal-400/70" : ""}`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex items-center gap-2 min-w-0">
                            {st.status === "done" ? (
                              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                            ) : st.status === "failed" ? (
                              <AlertCircle className="w-3.5 h-3.5 text-rose-400 shrink-0" />
                            ) : st.status === "running" ? (
                              <span className="w-3 h-3 rounded-full bg-teal-400 animate-pulse shrink-0" />
                            ) : (
                              <Circle className="w-3.5 h-3.5 text-zinc-600 shrink-0" />
                            )}
                            <span className="font-mono text-[10px] text-zinc-500 tabular-nums">0{idx + 1}</span>
                            <span className="font-semibold text-[12px] text-zinc-100 truncate">{st.label}</span>
                          </div>
                          <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-white/[0.04] text-zinc-300 uppercase">
                            {st.status}
                          </span>
                        </div>
                        {st.detail && <div className="mt-1 pl-5 text-[10px] text-zinc-400 truncate">{st.detail}</div>}
                        {canRetry && (
                          <div className="mt-2 pl-5">
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                void retryJob(activeJob.id, st.key, true);
                              }}
                              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-teal-500/20 border border-teal-400/45 text-teal-200 font-bold text-[10px]"
                            >
                              <RotateCcw className="w-3 h-3" /> Retry from this step
                            </button>
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Right Live Canvas & Drawer */}
              <div className="lg:col-span-8 flex flex-col">
                <div className="p-4 border-b border-white/[0.08] bg-[#08090d]">
                  {centerVideoSrc ? (
                    <div className="space-y-2.5">
                      <video
                        controls
                        preload="metadata"
                        className="w-full aspect-video rounded-xl bg-black border border-white/[0.08]"
                        src={centerVideoSrc}
                      />
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-zinc-400">
                        <span>
                          {res.video_fixed ? "QA Fixed Ready" : "Render Ready"} • {activeJob.visual_mode || "hyperframes"} •{" "}
                          {computeElapsed()} total
                        </span>
                        <div className="flex items-center gap-2">
                          <a
                            href={centerVideoSrc}
                            download
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-400 hover:bg-teal-300 text-zinc-950 font-bold text-[11px]"
                          >
                            <Download className="w-3.5 h-3.5" /> Download Video
                          </a>
                          <button
                            type="button"
                            onClick={() =>
                              void discardVideoProject(activeJob.slug || res.slug || "", centerVideoSrc, activeJob.topic)
                            }
                            className="px-2.5 py-1.5 rounded-lg bg-rose-500/15 hover:bg-rose-500/30 border border-rose-500/35 text-rose-300 font-semibold text-[11px]"
                          >
                            Discard
                          </button>
                        </div>
                      </div>
                    </div>
                  ) : activeJob.status === "failed" || activeJob.status === "cancelled" ? (
                    <div className="studio-grid-bg rounded-xl border border-rose-500/35 aspect-video flex flex-col items-center justify-center p-6 text-center space-y-3">
                      <AlertCircle className="w-8 h-8 text-rose-400" />
                      <div className="text-xs font-bold uppercase tracking-wider text-rose-300">
                        Pipeline {activeJob.status} at {activeJob.failed_step || "Step"}
                      </div>
                      <div className="text-xs font-mono text-rose-800 bg-rose-50 border-rose-200 dark:text-rose-200 dark:bg-black/50 px-3 py-2.5 rounded-lg border dark:border-rose-500/20 max-w-lg">
                        {activeJob.error_message || "Stopped"}
                      </div>
                      <button
                        type="button"
                        onClick={() => void retryJob(activeJob.id, activeJob.failed_step || null, true)}
                        className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-teal-400 text-zinc-950 font-bold text-[11px]"
                      >
                        <RotateCcw className="w-3.5 h-3.5" /> Retry from Failed Step
                      </button>
                    </div>
                  ) : (
                    <div className="studio-grid-bg rounded-xl border border-white/[0.08] aspect-video flex flex-col justify-between p-5">
                      <div className="flex items-center justify-between text-[10px] font-mono text-zinc-400">
                        <span className="text-teal-300">LIVE STAGE • {(runningStep?.label || "Processing").toUpperCase()}</span>
                        <span>
                          {(activeJob.platform || "16:9").toUpperCase()} • {pct}%
                        </span>
                      </div>
                      <div className="my-auto text-center space-y-2">
                        <div className="text-sm font-bold text-white">{activeJob.topic}</div>
                        <div className="text-xs text-teal-300">{runningStep?.detail || "Executing pipeline stage..."}</div>
                      </div>
                      <div className="text-[10px] font-mono text-zinc-400">
                        Elapsed: {computeElapsed()} • {doneCount}/{jobSteps.length} stages completed
                      </div>
                    </div>
                  )}
                </div>

                {/* Drawer Tabs */}
                <div className="flex flex-wrap items-center justify-between gap-2 px-3 border-b border-white/[0.08] bg-[#0c0e14]">
                  <div className="flex flex-wrap items-center gap-1">
                    {(
                      [
                        ["logs", "Logs"],
                        ["prompts", "Prompts"],
                        ["qa", `QA Audit (${critIssues.length})`],
                        ["seo", "Title & SEO"],
                        ["assets", "Thumbnails & Exports"],
                        ["trace", "Trace"],
                      ] as const
                    ).map(([id, lbl]) => (
                      <button
                        key={id}
                        type="button"
                        onClick={() => setDrawerTab(id)}
                        className={`px-2.5 py-2 text-[11px] font-semibold border-b-2 transition ${
                          drawerTab === id ? "border-teal-400 text-white" : "border-transparent text-zinc-400 hover:text-zinc-200"
                        }`}
                      >
                        {lbl}
                      </button>
                    ))}
                  </div>
                  <div className="flex items-center gap-1 py-1">
                    <button
                      type="button"
                      onClick={() => setStepFilter("all")}
                      className={`px-2 py-0.5 rounded text-[10px] font-mono ${
                        stepFilter === "all" ? "bg-teal-400/20 text-teal-300" : "text-zinc-400"
                      }`}
                    >
                      All
                    </button>
                    {jobSteps.map((s, idx) => (
                      <button
                        key={s.key}
                        type="button"
                        onClick={() => setStepFilter(s.key)}
                        className={`px-1.5 py-0.5 rounded text-[10px] font-mono ${
                          stepFilter === s.key ? "bg-teal-400/20 text-teal-300" : "text-zinc-500"
                        }`}
                      >
                        0{idx + 1}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="p-3 bg-[#090b10] max-h-[260px] overflow-y-auto space-y-2">
                  {drawerTab === "logs" && (
                    <div className="font-mono tabular-nums text-[11px] space-y-1">
                      {visibleSteps.flatMap((st) =>
                        (st.logs || []).map((line, i) => (
                          <div key={`${st.key}-${i}`} className="text-zinc-300 break-words">
                            <span className="text-zinc-500 mr-1.5">[{st.label}]</span>
                            {line}
                          </div>
                        ))
                      )}
                    </div>
                  )}

                  {drawerTab === "qa" && (
                    <div className="space-y-2">
                      {res.ypp_gate && (
                        <div className="p-2.5 rounded-lg bg-violet-950/25 border border-violet-400/30 space-y-1">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-violet-200">
                              YPP Originality Check (Optional • Non-Blocking)
                            </span>
                            <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded bg-black/40 text-amber-300">
                              {res.ypp_gate.verdict} · {res.ypp_gate.readiness_score}/100
                            </span>
                          </div>
                          {(res.ypp_gate.reasons || []).map((r: string, ri: number) => (
                            <div key={ri} className="text-[11px] text-zinc-300">
                              • {r}
                            </div>
                          ))}
                        </div>
                      )}
                      {critIssues.length ? (
                        critIssues.map((ci, i) => (
                          <div key={i} className="p-2 rounded bg-amber-950/30 border border-amber-500/35 text-amber-100">
                            [{ci.type || "qa"}] {ci.detail}
                          </div>
                        ))
                      ) : (
                        <div className="text-zinc-400">No Critic issues flagged for this run yet.</div>
                      )}
                      <VideoReviewStrip review={res.video_review} />
                    </div>
                  )}

                  {drawerTab === "seo" && (
                    <div className="space-y-2">
                      {(seo.titles || []).map((t, i) => (
                        <div key={i} className="p-2 rounded bg-[#08090d] border border-white/[0.07]">
                          <strong className="text-white">{t.title}</strong>
                        </div>
                      ))}
                      {seo.youtube_description && (
                        <pre className="whitespace-pre-wrap text-[11px] text-zinc-300 bg-[#08090d] p-2 rounded">
                          {seo.youtube_description}
                        </pre>
                      )}
                    </div>
                  )}

                  {drawerTab === "assets" && (
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                      {thumbs.map((th, i) => (
                        <div key={i} className="p-2 rounded-xl bg-[#08090d] border border-white/[0.08] space-y-1.5">
                          <div className="font-semibold text-zinc-200 text-[11px] truncate">{th.name}</div>
                          <img src={th.url} alt="" className="w-full rounded border border-white/10" />
                        </div>
                      ))}
                    </div>
                  )}

                  {drawerTab === "prompts" && (
                    <div className="space-y-2">
                      {(jobSteps.find((s) => s.key === "script")?.trace?.scenes_preview || []).map((sc: any, i: number) => (
                        <div key={i} className="p-2.5 rounded-lg bg-[#08090d] border border-white/[0.06] space-y-1">
                          <div className="font-semibold text-white">
                            Scene {i + 1} • {sc.title || sc.clip}
                          </div>
                          <div className="text-zinc-300">{sc.narration}</div>
                          <div className="text-zinc-400">{sc.visual_prompt}</div>
                        </div>
                      ))}
                    </div>
                  )}

                  {drawerTab === "trace" && (
                    <pre className="whitespace-pre-wrap font-mono text-[10px] text-zinc-300">
                      {JSON.stringify(
                        visibleSteps.map((s) => ({ step: s.key, trace: s.trace })),
                        null,
                        2
                      )}
                    </pre>
                  )}
                </div>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
