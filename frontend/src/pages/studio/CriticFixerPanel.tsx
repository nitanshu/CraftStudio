import React, { useRef, useState } from "react";
import { Upload } from "lucide-react";
import { apiPost, apiUpload, isCancelError } from "../../api/client";
import { useStudio } from "../../context/StudioContext";

export const CriticFixerPanel: React.FC = () => {
  const {
    plan,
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
    loadDashboard,
    loadJobs,
    setSelectedJobId,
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

  const [qaBusy, setQaBusy] = useState(false);
  const [criticReport, setCriticReport] = useState<any>(null);
  const [fixStatuses, setFixStatuses] = useState<Array<{ label: string; status: "pending" | "running" | "done" }>>([]);
  const [postVerify, setPostVerify] = useState<any>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const qaAbortRef = useRef<AbortController | null>(null);
  const qaTaskIdRef = useRef<string>("");

  const targetSlug = qaSlug || plan?.slug || "";
  const canRunFixer = Boolean(
    targetSlug && (plannedFixes.length || issues.length || customPrompt.trim() || optBgmSfx || optBranding || optRebuild)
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

  const runFixerAgent = async () => {
    if (!targetSlug) return showToast("Upload a video or render a project first.", "warning");
    const previewSteps = [...plannedFixes];
    if (optRebuild) previewSteps.push("Transcribe & rebuild into 8-slide Obsidian Glass HyperFrames blueprint");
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

    const steps = [...plannedFixes];
    if (finalPrompt && !steps.some((s) => s.toLowerCase().includes("custom prompt"))) {
      steps.push("Apply custom Fixer prompt & voiceover/branding instructions");
    }
    if (!steps.length) steps.push("Apply embedded polish & broadcast normalization");

    setFixStatuses(steps.map((label) => ({ label, status: "pending" })));
    const ctrl = new AbortController();
    const tid = `qa_fixer_${Date.now()}`;
    qaAbortRef.current = ctrl;
    qaTaskIdRef.current = tid;
    setQaBusy(true);

    try {
      let fixed = "";
      let verify = null;
      for (let i = 0; i < steps.length; i++) {
        setFixStatuses((prev) => prev.map((it, idx) => (idx === i ? { ...it, status: "running" } : it)));
        const res = await apiPost<any>(
          "/api/module7/fixer_step",
          {
            slug: targetSlug,
            action: steps[i],
            issues,
            planned_fixes: i === steps.length - 1 ? previewSteps : [],
            custom_prompt: finalPrompt,
            add_bgm_sfx: optBgmSfx,
            add_branding: optBranding,
            remove_blank_frames: optBlankFix,
            rebuild_blueprint: optRebuild,
            is_last: i === steps.length - 1,
          },
          { signal: ctrl.signal, taskId: tid }
        );
        if (res.video_url) fixed = res.video_url;
        if (res.post_fix_verification) verify = res.post_fix_verification;
        setFixStatuses((prev) => prev.map((it, idx) => (idx === i ? { ...it, status: "done" } : it)));
      }
      if (fixed) setQaFixedUrl(fixed);
      setPostVerify(verify);
      await loadDashboard();
      showToast("Fixed video ready & published to Dashboard!", "success");
    } catch (e: any) {
      if (!isCancelError(e)) {
        recordStudioStepError("7", "Fixer Agent", e?.message || "Fixer failed", () => void runFixerAgent());
        showToast(`Fixer failed: ${e?.message || "Error"}`, "error");
      }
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
              <span className="text-teal-300 font-semibold">Rebuild in 8-Slide Obsidian Blueprint</span>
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

        {fixStatuses.length > 0 && (
          <div className="glass-card-inner p-3 space-y-1.5 border border-teal-500/30">
            <div className="font-bold text-sky-300">Fixer Execution ({fixStatuses.length} step(s)):</div>
            {fixStatuses.map((fs, i) => (
              <div key={i} className="flex items-center justify-between gap-2 p-2 rounded bg-[#09090b] border border-white/5">
                <span>
                  {i + 1}. {fs.label}
                </span>
                <span className="mono text-[11px] text-teal-300 uppercase">{fs.status}</span>
              </div>
            ))}
            {postVerify && (
              <div className="mt-2 p-2 rounded border border-emerald-500/35 bg-emerald-950/30 text-emerald-300">
                {postVerify.passed
                  ? `✅ Post-Fix Verification Passed (${postVerify.duration}s)`
                  : `⚠ ${(postVerify.remaining_issues || []).join("; ")}`}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
