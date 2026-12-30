import React, { useEffect, useRef, useState } from "react";
import { ShieldCheck, Upload } from "lucide-react";
import { apiGet, apiPost, apiUpload, evaluateYppGate, isCancelError } from "../../api/client";
import { useStudio } from "../../context/StudioContext";

export const CriticFixerPanel: React.FC = () => {
  const {
    plan,
    creatorAngle,
    yppGateResult,
    setYppGateResult,
    qaSlug,
    setQaSlug,
    qaOriginalUrl,
    setQaOriginalUrl,
    qaFixedUrl,
    setQaFixedUrl,
    qaFilename,
    setQaFilename,
    qaSubTab,
    setQaSubTab,
    issues,
    setIssues,
    plannedFixes,
    setPlannedFixes,
    criticReport,
    setCriticReport,
    qaPostVerify: postVerify,
    setQaPostVerify: setPostVerify,
    loadDashboard,
    loadJobs,
    setSelectedJobId,
    setBusyTask,
    runWithBusyLock,
    showView,
    showConfirmModal,
    showToast,
    log,
    recordStudioStepError,
    clearStudioStepError,
  } = useStudio();

  const [customPrompt, setCustomPrompt] = useState("");
  const [optBgmSfx, setOptBgmSfx] = useState(false);
  const [optBranding, setOptBranding] = useState(false);
  const [optBlankFix, setOptBlankFix] = useState(true);
  const [optRebuild, setOptRebuild] = useState(false);
  const [optIncludeYppFixes, setOptIncludeYppFixes] = useState(false);

  const [qaBusy, setQaBusy] = useState(false);
  const [qaHistory, setQaHistory] = useState<any[]>([]);
  const [fixStatuses, setFixStatuses] = useState<Array<{ label: string; status: "pending" | "running" | "done" }>>([]);

  const applySavedQaRun = (item: any) => {
    if (!item?.slug) return;
    setQaSlug(item.slug);
    setQaFilename(item.topic || item.slug);
    if (item.video_url) setQaOriginalUrl(item.video_url);
    setQaFixedUrl(item.fixed_video_url || "");
    setIssues(item.issues || []);
    setPlannedFixes(item.planned_fixes || []);
    if (item.ypp_gate) setYppGateResult(item.ypp_gate);
    if (item.post_fix_verification) setPostVerify(item.post_fix_verification);
    if (item.score !== undefined || (item.levels || []).length) {
      setCriticReport({
        slug: item.slug,
        score: item.score ?? 100,
        passed: item.passed ?? !(item.issues || []).length,
        levels: item.levels || [],
        issues: item.issues || [],
        planned_fixes: item.planned_fixes || [],
        video_url: item.video_url || "",
      });
    }
  };

  useEffect(() => {
    void apiGet<{ items?: any[] }>("/api/module7/history")
      .then((res) => {
        const list = (res.items || []).slice(0, 3);
        setQaHistory(list);
      })
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const qaAbortRef = useRef<AbortController | null>(null);
  const qaTaskIdRef = useRef<string>("");

  const targetSlug = qaSlug || plan?.slug || "";
  const yppFixes = yppGateResult?.suggested_fixes || [];
  const activeYppFixes = optIncludeYppFixes ? yppFixes : [];
  const canRunFixer = Boolean(
    targetSlug && (plannedFixes.length || activeYppFixes.length || issues.length || customPrompt.trim() || optBgmSfx || optBranding || optRebuild)
  );

  const stopQaAction = async () => {
    const tid = qaTaskIdRef.current;
    qaAbortRef.current?.abort();
    if (tid) {
      try {
        await apiPost("/api/tasks/cancel", { task_id: tid }, { taskId: tid });
      } catch {}
    }
    showToast("Stopped QA action.", "info");
  };

  const runCriticCheck = async (overrideSlug?: string) => {
    const effSlug = overrideSlug || targetSlug;
    if (!effSlug) {
      showToast("Upload a video above or render a project first.", "warning");
      return;
    }
    const ctrl = new AbortController();
    const tid = `qa_critic_${Date.now()}`;
    qaAbortRef.current = ctrl;
    qaTaskIdRef.current = tid;
    clearStudioStepError("7");
    setQaBusy(true);
    try {
      const res = await apiPost<any>("/api/module7/critic", { slug: effSlug }, { signal: ctrl.signal, taskId: tid });
      setCriticReport(res);
      if (res.ypp_gate) setYppGateResult(res.ypp_gate);
      setIssues(res.issues || []);
      setPlannedFixes(res.planned_fixes || []);
      if (!qaOriginalUrl && res.video_url) setQaOriginalUrl(res.video_url);
      log(`Critic finished: ${(res.issues || []).length} issue(s) across 4 levels.`);
    } catch (e: any) {
      if (!isCancelError(e)) {
        recordStudioStepError("7", "Critic AI Check", e?.message || "Critic failed", () => void runCriticCheck(effSlug));
        showToast(`Critic failed: ${e?.message || "Error"}`, "error");
      }
    } finally {
      qaAbortRef.current = null;
      qaTaskIdRef.current = "";
      setQaBusy(false);
    }
  };

  const handleUploadFile = async (file?: File | null) => {
    if (!file) return;
    setQaBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await apiUpload<any>("/api/module7/upload", fd);
      setQaSlug(res.slug);
      setQaOriginalUrl(res.video_url);
      setQaFixedUrl("");
      setQaFilename(res.filename || file.name);
      setIssues([]);
      setPlannedFixes([]);
      setCriticReport(null);
      showToast(`Uploaded ${res.filename} — running Critic inspection...`, "success");
      await runCriticCheck(res.slug);
    } catch (e: any) {
      showToast(e?.message || "Upload failed", "error");
      setQaBusy(false);
    }
  };

  const runYppGateAudit = async () => {
    const effSlug = targetSlug;
    if (!effSlug && !(plan?.scenes || []).length) {
      showToast("Synthesize a script or select a project first.", "warning");
      return;
    }
    setQaBusy(true);
    try {
      const gate = await evaluateYppGate(effSlug || "draft_project", {
        creator_angle: creatorAngle,
        script_beats: plan?.scenes || [],
      });
      setYppGateResult(gate);
      showToast(`YPP-Safety Gate: ${gate.verdict} (${gate.readiness_score}/100)`, gate.verdict === "PASS" ? "success" : "warning");
    } catch (e: any) {
      showToast(e?.message || "YPP Gate audit failed", "error");
    } finally {
      setQaBusy(false);
    }
  };

  const runFixerAgent = async () => {
    if (!targetSlug) return showToast("Upload a video or render a project first.", "warning");
    const previewSteps = [...plannedFixes, ...activeYppFixes.filter((fx) => !plannedFixes.includes(fx))];
    if (optRebuild) previewSteps.push("Transcribe & rebuild into Obsidian Glassdeck HyperFrames blueprint");
    if (optBlankFix) previewSteps.push("Preserve native HD quality & bridge blank transition gaps");
    if (optBranding) previewSteps.push("Add Distributed Craft circular bottom logo & Subscribe CTA");
    if (optBgmSfx) previewSteps.push("Mix subtle -24 dB ambient BGM & transition/reveal SFX");
    if (!previewSteps.length) previewSteps.push("Apply custom prompt instructions & normalize broadcast audio (-15 LUFS)");

    const modalRes = await showConfirmModal({
      title: "Apply Fixer Plan?",
      message: `Fixer will execute ${previewSteps.length} step(s). Edit extra instructions below if needed:`,
      items: previewSteps,
      confirmText: "Apply Fixes",
      cancelText: "Cancel",
      tone: "warning",
      showPrompt: true,
      promptLabel: "Fixer Prompt (Optional — runs together with Critic issues)",
      promptValue: customPrompt,
      returnPromptObject: true,
    });
    if (!modalRes || typeof modalRes !== "object" || !modalRes.confirmed) return;
    const finalPrompt = String(modalRes.prompt || "").trim();
    setCustomPrompt(finalPrompt);

    const steps = [...plannedFixes, ...activeYppFixes.filter((fx) => !plannedFixes.includes(fx))];
    if (finalPrompt && !steps.some((s) => s.toLowerCase().includes("custom prompt"))) {
      steps.push("Apply custom Fixer prompt & voiceover/branding instructions");
    }
    if (!steps.length) steps.push("Apply embedded polish & broadcast normalization");

    setFixStatuses(steps.map((label) => ({ label, status: "pending" })));
    setQaBusy(true);
    try {
      await runWithBusyLock(
        "Running Fixer Agent...",
        `Running Fixer Agent (${steps.length} step(s))...`,
        async ({ taskId, signal }) => {
          qaAbortRef.current = null;
          qaTaskIdRef.current = taskId;
          let fixed = "";
          let verify = null;
          for (let i = 0; i < steps.length; i++) {
            const startPct = Math.max(8, Math.round(((i + 0.15) / steps.length) * 100));
            setBusyTask({
              active: true,
              label: `Fixer Step ${i + 1}/${steps.length}: ${steps[i]}`,
              pct: startPct,
              remainingLabel: `${steps.length - i} step(s) left`,
            });
            setFixStatuses((prev) => prev.map((it, idx) => (idx === i ? { ...it, status: "running" } : it)));
            const res = await apiPost<any>(
              "/api/module7/fixer_step",
              {
                slug: targetSlug,
                action: steps[i],
                issues,
                planned_fixes: i === steps.length - 1 ? previewSteps : [],
                suggested_fixes: activeYppFixes,
                custom_prompt: finalPrompt,
                add_bgm_sfx: optBgmSfx,
                add_branding: optBranding,
                remove_blank_frames: optBlankFix,
                rebuild_blueprint: optRebuild,
                is_last: i === steps.length - 1,
              },
              { signal, taskId }
            );
            if (res.video_url) fixed = res.video_url;
            if (res.post_fix_verification) verify = res.post_fix_verification;
            const donePct = Math.min(99, Math.round(((i + 1) / steps.length) * 100));
            setBusyTask({
              active: true,
              label: `Completed Step ${i + 1}/${steps.length}: ${steps[i]}`,
              pct: donePct,
              remainingLabel: i + 1 === steps.length ? "Finalizing..." : `${steps.length - (i + 1)} step(s) left`,
            });
            setFixStatuses((prev) => prev.map((it, idx) => (idx === i ? { ...it, status: "done" } : it)));
          }
          if (fixed) setQaFixedUrl(fixed);
          setPostVerify(verify);
          await loadDashboard();
          showToast("Fixed video ready & published to Dashboard!", "success");
        },
        { stepViewId: "7", actionName: "Fixer Agent", retryFn: () => void runFixerAgent(), manualProgress: true }
      );
    } finally {
      qaAbortRef.current = null;
      qaTaskIdRef.current = "";
      setQaBusy(false);
    }
  };

  const sendFixToPipeline = async () => {
    if (!targetSlug) return showToast("Upload a video or run Critic first.", "warning");
    try {
      const res = await apiPost<any>("/api/jobs/fix_video", {
        slug: targetSlug,
        title: qaFilename || plan?.topic || targetSlug,
        issues,
        planned_fixes: plannedFixes,
        custom_prompt: customPrompt.trim(),
        add_bgm_sfx: optBgmSfx,
        add_branding: optBranding,
        remove_blank_frames: optBlankFix,
        rebuild_blueprint: optRebuild,
      });
      setSelectedJobId(res.job.id);
      await loadJobs();
      showView("jobs");
      showToast(`Sent video to Automation Pipeline (#${res.job.id})!`, "success");
    } catch (e: any) {
      showToast(e?.message || "Failed to queue pipeline fix", "error");
    }
  };

  const approveAndUnlock = async () => {
    if (!plan) return showToast("Approve & Publish applies to a CraftStudio project.", "warning");
    try {
      await apiPost("/api/module8/package", { slug: plan.slug, approve: true });
      showView("8", "create");
    } catch (e: any) {
      showToast(e?.message || "Approval failed", "error");
    }
  };

  return (
    <div id="view-7" className="view glass-card p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.08] pb-3">
        <div className="flex items-center gap-1.5">
          <button
            id="qaTabCriticBtn"
            type="button"
            onClick={() => setQaSubTab("critic")}
            className={`px-3.5 py-1.5 rounded-lg border text-xs font-semibold transition ${
              qaSubTab === "critic"
                ? "subtab-active text-white dark:text-teal-300 border-blue-700 dark:border-teal-400/35"
                : "border-transparent text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-white"
            }`}
          >
            Critic Audit
          </button>
          <button
            id="qaTabFixerBtn"
            type="button"
            onClick={() => setQaSubTab("fixer")}
            className={`px-3.5 py-1.5 rounded-lg border text-xs font-semibold transition ${
              qaSubTab === "fixer"
                ? "subtab-active text-white dark:text-sky-300 border-blue-700 dark:border-sky-400/35"
                : "border-transparent text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-white"
            }`}
          >
            Prompt Fixer
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] mono text-zinc-400">
            Target: {qaFilename || plan?.topic || targetSlug || "Active Project"}
          </span>
          <input
            ref={fileInputRef}
            id="qaUploadFile"
            type="file"
            accept="video/mp4"
            className="hidden"
            onChange={(e) => void handleUploadFile(e.target.files?.[0])}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/15 text-white font-semibold text-xs"
          >
            ⬆ Upload MP4
          </button>
        </div>
      </div>

      {qaHistory.length > 0 && (
        <div id="qaRecentHistoryCard" className="flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 dark:text-zinc-400 mr-1">
            Last {qaHistory.length} QA Audits:
          </span>
          {qaHistory.map((item) => (
            <button
              key={item.slug}
              type="button"
              onClick={() => applySavedQaRun(item)}
              className={`px-2.5 py-1 rounded-lg border text-[11px] transition truncate max-w-[200px] ${
                targetSlug === item.slug
                  ? "bg-blue-600 border-blue-700 text-white font-bold dark:bg-teal-400 dark:text-zinc-950 dark:border-teal-300"
                  : "bg-slate-50 dark:bg-[#09090b] border-slate-200 dark:border-white/10 text-slate-700 dark:text-zinc-300"
              }`}
            >
              {item.topic || item.slug}
              {item.score !== undefined ? ` (${item.score}/100)` : ""}
            </button>
          ))}
        </div>
      )}

      {qaSubTab === "critic" && (
        <div
          id="qaUploadDropzone"
          onClick={() => fileInputRef.current?.click()}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            void handleUploadFile(e.dataTransfer?.files?.[0]);
          }}
          className="rounded-xl border border-dashed border-white/15 bg-[#07090e] hover:border-teal-400/50 transition cursor-pointer flex flex-col items-center justify-center p-5 text-center space-y-1.5"
        >
          <div className="w-9 h-9 rounded-lg bg-violet-500/15 border border-violet-400/30 text-violet-300 flex items-center justify-center">
            <Upload className="w-4 h-4" />
          </div>
          <div className="text-xs font-semibold text-zinc-100">
            Drop MP4 or Click to Upload — Automatically Runs 4-Level Critic Inspection
          </div>
          <div className="text-[11px] text-zinc-400">
            Audits Visual Diagrams, Voiceover Sync, Content Accuracy &amp; Motion
          </div>
        </div>
      )}

      {(qaOriginalUrl || qaFixedUrl) && (
        <div className={qaFixedUrl ? "grid grid-cols-1 md:grid-cols-2 gap-3" : ""}>
          {qaOriginalUrl && (
            <div className="glass-card-inner p-2.5 space-y-1.5">
              {qaFixedUrl && <div className="text-[11px] font-bold text-zinc-400 uppercase">Before Fix</div>}
              <video controls className="w-full max-h-52 rounded-lg bg-black" src={qaOriginalUrl} />
            </div>
          )}
          {qaFixedUrl && (
            <div className="glass-card-inner p-2.5 space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold text-emerald-300 uppercase">Fixed Video</span>
                <a href={qaFixedUrl} download={`${targetSlug}_fixed.mp4`} className="px-2.5 py-1 rounded bg-emerald-400 text-zinc-950 font-semibold text-[11px]">
                  Download Fixed
                </a>
              </div>
              <video controls className="w-full max-h-52 rounded-lg bg-black" src={qaFixedUrl} />
            </div>
          )}
        </div>
      )}

      {qaSubTab === "fixer" && (
        <div id="qaFixerPanel" className="glass-card-inner p-3.5 space-y-2.5 border border-sky-500/20">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label htmlFor="fixerCustomPrompt" className="text-xs font-bold text-sky-300 uppercase tracking-wider">
              Prompt Fixer &amp; Channel Polish
            </label>
            <button
              type="button"
              onClick={() => {
                if (!customPrompt.trim()) {
                  setCustomPrompt(
                    "Fix brand casing, remove blank transition gaps, mix subtle -24 dB ambient BGM with UI SFX fading out over the last 3s, add Distributed Craft logo, and end with a Subscribe CTA."
                  );
                }
                setOptBgmSfx(true);
                setOptBranding(true);
                setOptBlankFix(true);
              }}
              className="text-[11px] px-2.5 py-1 rounded bg-sky-500/15 hover:bg-sky-500/25 border border-sky-500/35 text-sky-200 font-semibold"
            >
              Insert Branding + BGM Preset
            </button>
          </div>
          <textarea
            id="fixerCustomPrompt"
            rows={3}
            value={customPrompt}
            onChange={(e) => setCustomPrompt(e.target.value)}
            placeholder='Paste multi-point QA prompt, timestamp voiceover rewrites, or branding/BGM instructions...'
            className="w-full p-2.5 rounded-lg bg-[#09090b] border border-white/10 focus:border-sky-400/50 text-xs text-zinc-100"
          />
          <div className="flex flex-wrap items-center gap-4 text-[11px] text-zinc-300">
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={optBgmSfx} onChange={(e) => setOptBgmSfx(e.target.checked)} />
              <span>Ambient BGM (-24 dB) + SFX</span>
            </label>
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={optBranding} onChange={(e) => setOptBranding(e.target.checked)} />
              <span>Distributed Craft Logo &amp; Subscribe CTA</span>
            </label>
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={optBlankFix} onChange={(e) => setOptBlankFix(e.target.checked)} />
              <span>Auto-Bridge Blank Gaps</span>
            </label>
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={optRebuild} onChange={(e) => setOptRebuild(e.target.checked)} />
              <span className="text-teal-300 font-semibold">Rebuild in Obsidian Glassdeck Blueprint</span>
            </label>
          </div>
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <button
          id="btnRunCritic"
          type="button"
          disabled={qaBusy || !targetSlug}
          onClick={() => void runCriticCheck()}
          className="px-4 py-2 rounded-lg bg-amber-400 text-zinc-950 font-semibold text-xs hover:bg-amber-300"
        >
          1. Run Critic AI Check
        </button>
        <button
          id="btnRunYppGate"
          type="button"
          disabled={qaBusy || (!targetSlug && !(plan?.scenes || []).length)}
          onClick={() => void runYppGateAudit()}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-violet-500/20 hover:bg-violet-500/30 border border-violet-400/40 text-violet-200 font-semibold text-xs"
        >
          <ShieldCheck className="w-3.5 h-3.5" /> Run YPP-Safety Gate
        </button>
        <button
          id="btnRunFixer"
          type="button"
          disabled={qaBusy || !canRunFixer}
          onClick={() => void runFixerAgent()}
          className="px-4 py-2 rounded-lg bg-sky-400 text-zinc-950 font-semibold text-xs hover:bg-sky-300"
        >
          2. Run Fixer Agent
        </button>
        <button
          id="btnSendFixToPipeline"
          type="button"
          disabled={qaBusy || !canRunFixer}
          onClick={() => void sendFixToPipeline()}
          className="px-4 py-2 rounded-lg bg-teal-400 text-zinc-950 font-extrabold text-xs hover:bg-teal-300"
        >
          I Want to Fix This → Pipeline
        </button>
        {qaBusy && (
          <button
            id="btnStopQa"
            type="button"
            onClick={() => void stopQaAction()}
            className="px-3.5 py-2 rounded-lg bg-rose-500/20 hover:bg-rose-500/35 border border-rose-400/50 text-rose-200 font-bold text-xs"
          >
            ⏹ Stop QA
          </button>
        )}
        <button
          id="btnApproveUnlock"
          type="button"
          disabled={qaBusy || !plan}
          onClick={() => void approveAndUnlock()}
          className="px-4 py-2 rounded-lg bg-emerald-400 text-zinc-950 font-semibold text-xs hover:bg-emerald-300"
        >
          3. Approve &amp; Unlock Publish
        </button>
      </div>

      {/* Results */}
      <div className="space-y-3 text-xs">
        {yppGateResult && (
          <div
            id="yppGateResultCard"
            className={`glass-card-inner p-3.5 space-y-2 border ${
              yppGateResult.verdict === "PASS"
                ? "border-emerald-500/35 bg-emerald-950/20"
                : yppGateResult.verdict === "NEEDS_REVIEW"
                ? "border-amber-500/40 bg-amber-950/20"
                : "border-rose-500/45 bg-rose-950/25"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-teal-300 shrink-0" />
                <span className="font-bold text-white">YPP Originality Check</span>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-white/10 border border-white/15 text-zinc-300">
                  Optional • Non-Blocking
                </span>
                <span
                  className={`px-2 py-0.5 rounded-full text-[10px] font-extrabold uppercase border ${
                    yppGateResult.verdict === "PASS"
                      ? "bg-emerald-500/20 border-emerald-400/45 text-emerald-300"
                      : yppGateResult.verdict === "NEEDS_REVIEW"
                      ? "bg-amber-500/20 border-amber-400/45 text-amber-300"
                      : "bg-rose-500/20 border-rose-400/45 text-rose-300"
                  }`}
                >
                  {yppGateResult.verdict}
                </span>
              </div>
              <span className="font-mono text-sm font-extrabold text-white">
                {yppGateResult.readiness_score}/100
              </span>
            </div>
            {yppGateResult.breakdown && (
              <div className="flex flex-wrap gap-1.5 text-[10px]">
                {Object.entries(yppGateResult.breakdown).map(([k, v]) => (
                  <span key={k} className="px-2 py-0.5 rounded bg-black/30 border border-white/10 text-zinc-300 font-mono">
                    {k}: <strong className="text-teal-300">{v}</strong>
                  </span>
                ))}
              </div>
            )}
            {(yppGateResult.reasons || []).length > 0 && (
              <div className="space-y-1 text-[11px] text-zinc-200">
                {yppGateResult.reasons.map((r, idx) => (
                  <div key={idx}>• {r}</div>
                ))}
              </div>
            )}
            {(yppGateResult.suggested_fixes || []).length > 0 && (
              <div className="pt-1.5 border-t border-white/10 text-[11px] text-sky-300 space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-semibold">Optional YPP Originality Tips:</div>
                  <label className="inline-flex items-center gap-1.5 cursor-pointer text-[10.5px] text-zinc-200">
                    <input
                      id="chkIncludeYppFixes"
                      type="checkbox"
                      checked={optIncludeYppFixes}
                      onChange={(e) => setOptIncludeYppFixes(e.target.checked)}
                    />
                    <span>Include these YPP suggestions in Fixer run (optional)</span>
                  </label>
                </div>
                {yppGateResult.suggested_fixes.map((fx, idx) => (
                  <div key={idx}>→ {fx}</div>
                ))}
              </div>
            )}
          </div>
        )}
        {criticReport && (
          <div className="space-y-2.5">
            <div className="glass-card-inner p-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="text-sm font-extrabold px-2.5 py-1 rounded-lg border border-teal-400/40 bg-teal-500/10 text-teal-300">
                  {criticReport.score ?? 100}/100
                </span>
                <span className="font-semibold text-white">
                  {criticReport.vision_used ? `${criticReport.vision_provider || "Vision AI"} + FFmpeg` : "FFmpeg + LLM Deep Audit"}
                </span>
              </div>
              <span className="text-[11px] text-zinc-400">{issues.length} issue(s) found</span>
            </div>
            {(criticReport.levels || []).map((lv: any, idx: number) => (
              <div key={idx} className="glass-card-inner p-3 space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-white">{lv.name}</span>
                  <span
                    className={`text-[11px] px-2 py-0.5 rounded ${
                      lv.passed ? "bg-emerald-500/15 text-emerald-300" : "bg-amber-500/15 text-amber-300"
                    }`}
                  >
                    {lv.passed ? "✓ Passed" : `${lv.issues?.length || 0} Issue(s)`}
                  </span>
                </div>
                {(lv.issues || []).map((iss: any, j: number) => (
                  <div key={j} className="text-amber-200 text-xs">
                    • {iss.timestamp ? `[${iss.timestamp}] ` : ""}
                    {iss.detail || String(iss)}
                  </div>
                ))}
              </div>
            ))}
          </div>
        )}

        {fixStatuses.length > 0 && (() => {
          const doneCount = fixStatuses.filter((f) => f.status === "done").length;
          const runningCount = fixStatuses.filter((f) => f.status === "running").length;
          const fixPct = Math.round(((doneCount + runningCount * 0.35) / fixStatuses.length) * 100);
          return (
            <div id="fixerExecutionBox" className="glass-card-inner p-3 space-y-2 border border-teal-500/30">
              <div className="flex items-center justify-between gap-2 text-xs">
                <div className="font-bold text-blue-700 dark:text-sky-300">
                  Fixer Execution ({doneCount}/{fixStatuses.length} step(s) done)
                </div>
                <span className="mono text-[11px] font-semibold text-blue-700 dark:text-teal-300">{fixPct}%</span>
              </div>
              <div className="w-full h-1.5 rounded-full bg-slate-200 dark:bg-black/50 overflow-hidden">
                <div
                  className="h-full rounded-full bg-blue-600 dark:bg-gradient-to-r dark:from-teal-400 dark:to-emerald-400 transition-all duration-300"
                  style={{ width: `${fixPct}%` }}
                />
              </div>
              {fixStatuses.map((fs, i) => (
                <div key={i} className="flex items-center justify-between gap-2 p-2 rounded bg-white border border-slate-200 text-slate-800 dark:bg-[#09090b] dark:border-white/5 dark:text-zinc-200">
                  <span>
                    {i + 1}. {fs.label}
                  </span>
                  <span
                    className={`mono text-[11px] font-semibold uppercase ${
                      fs.status === "done"
                        ? "text-emerald-700 dark:text-emerald-300"
                        : fs.status === "running"
                        ? "text-blue-700 dark:text-teal-300 animate-pulse"
                        : "text-slate-600 dark:text-zinc-400"
                    }`}
                  >
                    {fs.status}
                  </span>
                </div>
              ))}
              {postVerify && (
                <div className="mt-2 p-2 rounded border border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-500/35 dark:bg-emerald-950/30 dark:text-emerald-300">
                  {postVerify.passed
                    ? `✅ Post-Fix Verification Passed (${postVerify.duration}s)`
                    : `⚠ ${(postVerify.remaining_issues || []).join("; ")}`}
                </div>
              )}
            </div>
          );
        })()}
      </div>
    </div>
  );
};
