import React, { useEffect, useState } from "react";
import { Sparkles } from "lucide-react";
import { CreatorAngleSuggestion, saveCreatorAngle, suggestCreatorAngles } from "../../api/client";
import { useStudio } from "../../context/StudioContext";

const _wordCount = (s?: string) => (s || "").trim().split(/\s+/).filter(Boolean).length;

export const CreatorAngleCard: React.FC = () => {
  const {
    plan,
    contextTopic,
    topicDraft,
    sourceNotes,
    creatorAngle,
    setCreatorAngle,
    showToast,
  } = useStudio();

  const [savingAngle, setSavingAngle] = useState(false);
  const [suggestingAngle, setSuggestingAngle] = useState(false);
  const [angleSuggestions, setAngleSuggestions] = useState<CreatorAngleSuggestion[]>([]);
  const [selectedSuggestionIdx, setSelectedSuggestionIdx] = useState<number | null>(null);
  const [suggestedForTopic, setSuggestedForTopic] = useState("");
  const [manualOpen, setManualOpen] = useState(false);

  const effectiveAngleTopic = (topicDraft || plan?.topic || "").trim();
  const hasAnyAngleField = Boolean(
    creatorAngle.my_take.trim() ||
      creatorAngle.real_failure_mode.trim() ||
      creatorAngle.when_not_to_use.trim() ||
      (creatorAngle.sign_in_line || "").trim()
  );

  useEffect(() => {
    if (suggestedForTopic && effectiveAngleTopic !== suggestedForTopic) {
      setAngleSuggestions([]);
      setSelectedSuggestionIdx(null);
    }
  }, [effectiveAngleTopic, suggestedForTopic]);

  const angleTargetSlug =
    plan?.slug ||
    effectiveAngleTopic
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "") ||
    "";

  const applyAngleSuggestion = async (sug: CreatorAngleSuggestion, idx: number, silent = false) => {
    const nextAngle = {
      my_take: sug.my_take || "",
      real_failure_mode: sug.real_failure_mode || "",
      when_not_to_use: sug.when_not_to_use || "",
      sign_in_line: sug.sign_in_line || "",
    };
    setCreatorAngle(nextAngle);
    setSelectedSuggestionIdx(idx);
    const slugToSave = angleTargetSlug || "draft_project";
    try {
      await saveCreatorAngle(slugToSave, nextAngle, effectiveAngleTopic);
      if (!silent) showToast(`Applied "${sug.label}" Creator Angle & saved.`, "success");
    } catch {}
  };

  const handleSaveAngle = async () => {
    const slugToSave = angleTargetSlug || "draft_project";
    setSavingAngle(true);
    try {
      await saveCreatorAngle(slugToSave, creatorAngle, effectiveAngleTopic);
      showToast("Creator Angle saved to project state.", "success");
    } catch (e: any) {
      showToast(e?.message || "Failed to save Creator Angle", "error");
    } finally {
      setSavingAngle(false);
    }
  };

  const handleSuggestCreatorAngle = async () => {
    if (!effectiveAngleTopic) {
      showToast("Enter a Video Topic above first to suggest a Creator Angle.", "warning");
      return;
    }
    setManualOpen(true);
    setSuggestingAngle(true);
    try {
      const res = await suggestCreatorAngles(effectiveAngleTopic, {
        context: contextTopic,
        notes: sourceNotes,
        slug: angleTargetSlug,
      });
      const list = res.suggestions || [];
      setAngleSuggestions(list);
      setSuggestedForTopic(effectiveAngleTopic);
      if (list[0]) {
        await applyAngleSuggestion(list[0], 0, true);
        showToast(`Generated 3 Creator Angle options for "${effectiveAngleTopic}" (applied option 1).`, "success");
      }
    } catch (e: any) {
      showToast(e?.message || "Failed to suggest Creator Angle", "error");
    } finally {
      setSuggestingAngle(false);
    }
  };

  if (!hasAnyAngleField && !manualOpen) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-dashed border-slate-300 dark:border-white/15 bg-slate-50/70 dark:bg-[#0b0e15] px-3.5 py-2.5 text-xs">
        <span className="text-slate-600 dark:text-zinc-400">
          Creator Angle &amp; YPP Originality Shield (Optional) — leave blank to generate directly; YPP check will still flag any originality issues.
        </span>
        <button
          id="btnOpenCreatorAngle"
          type="button"
          onClick={() => setManualOpen(true)}
          className="px-3 py-1 rounded-lg bg-white hover:bg-slate-100 border border-slate-300 text-slate-800 dark:bg-white/10 dark:hover:bg-white/15 dark:border-white/15 dark:text-zinc-100 font-semibold text-[11px] shrink-0"
        >
          + Add Creator Angle (Optional)
        </button>
      </div>
    );
  }

  return (
    <div
      id="creatorAngleCard"
      className="rounded-xl border border-slate-200 bg-slate-50 dark:border-white/10 dark:bg-[#0d1017] p-3.5 space-y-2.5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-blue-600 dark:text-teal-300 shrink-0" />
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h4 className="text-xs font-bold text-slate-900 dark:text-white tracking-tight">
                Creator Angle &amp; YPP Originality Shield
              </h4>
              <span className="px-1.5 py-0.5 rounded-full text-[9.5px] font-bold uppercase tracking-wider bg-slate-200/80 text-slate-700 dark:bg-white/10 dark:text-zinc-300 border border-slate-300/70 dark:border-white/10">
                Optional
              </span>
            </div>
            <p className="text-[11px] text-slate-600 dark:text-zinc-400">
              Optional — if added, woven into Beat 1, body beats &amp; closing contrast. Leaving it blank never blocks generation or QA Fixer.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5 shrink-0">
          {!hasAnyAngleField && (
            <button
              id="btnHideCreatorAngle"
              type="button"
              onClick={() => setManualOpen(false)}
              className="px-2.5 py-1 rounded-lg bg-white hover:bg-slate-100 border border-slate-300 text-slate-700 dark:bg-white/5 dark:hover:bg-white/10 dark:border-white/10 dark:text-zinc-300 font-semibold text-[11px] transition shrink-0"
            >
              Hide
            </button>
          )}
          <button
            id="btnSuggestCreatorAngle"
            type="button"
            disabled={suggestingAngle}
            onClick={() => void handleSuggestCreatorAngle()}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-blue-600 hover:bg-blue-700 text-white dark:bg-sky-500/20 dark:hover:bg-sky-500/30 dark:border dark:border-sky-400/40 dark:text-sky-200 font-semibold text-[11px] transition shrink-0"
          >
            <Sparkles className="w-3 h-3" />
            <span>{suggestingAngle ? "Suggesting..." : "Suggest for Topic"}</span>
          </button>
          <button
            id="btnSaveCreatorAngle"
            type="button"
            disabled={savingAngle}
            onClick={() => void handleSaveAngle()}
            className="px-3 py-1 rounded-lg bg-slate-900 text-white hover:bg-slate-800 dark:bg-teal-400 dark:text-zinc-950 dark:hover:bg-teal-300 font-semibold text-[11px] transition shrink-0"
          >
            {savingAngle ? "Saving..." : "Save Angle"}
          </button>
        </div>
      </div>

      {angleSuggestions.length > 0 && (
        <div id="creatorAngleSuggestionsBar" className="flex flex-wrap items-center gap-1.5 pt-0.5">
          <span className="text-[10.5px] font-bold uppercase tracking-wider text-slate-600 dark:text-zinc-400 mr-1">
            Pick Preset:
          </span>
          {angleSuggestions.map((sug, idx) => (
            <button
              key={`${sug.label}-${idx}`}
              type="button"
              onClick={() => void applyAngleSuggestion(sug, idx)}
              title={`${sug.my_take} | Failure: ${sug.real_failure_mode}`}
              className={`px-2.5 py-1 rounded-lg border text-[11px] font-semibold transition ${
                selectedSuggestionIdx === idx
                  ? "bg-blue-600 border-blue-700 text-white dark:bg-teal-400 dark:border-teal-300 dark:text-zinc-950"
                  : "bg-white border-slate-300 text-slate-800 hover:border-blue-400 dark:bg-[#09090b] dark:border-white/10 dark:text-zinc-200 dark:hover:border-teal-400/50"
              }`}
            >
              {idx + 1}. {sug.label}
            </button>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs">
        <div className="space-y-1">
          <div className="flex items-center justify-between gap-2">
            <label htmlFor="caMyTakeInput" className="text-[11px] font-semibold text-slate-700 dark:text-zinc-300">
              My Take (Opinion / Rule of Thumb)
            </label>
            {_wordCount(creatorAngle.my_take) > 0 && (
              <span
                className={`text-[10px] font-semibold ${
                  _wordCount(creatorAngle.my_take) >= 8
                    ? "text-emerald-700 dark:text-emerald-300"
                    : "text-amber-700 dark:text-amber-300"
                }`}
              >
                {_wordCount(creatorAngle.my_take)} words {_wordCount(creatorAngle.my_take) >= 8 ? "✓" : "(8+ rec.)"}
              </span>
            )}
          </div>
          <input
            id="caMyTakeInput"
            type="text"
            value={creatorAngle.my_take}
            onChange={(e) => setCreatorAngle((p) => ({ ...p, my_take: e.target.value }))}
            placeholder="e.g. Never put Redis Cluster behind NAT without rewriting gossip bus IPs..."
            className="w-full px-2.5 py-1.5 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-xs text-slate-900 dark:text-zinc-100 focus:outline-none focus:border-teal-400"
          />
        </div>

        <div className="space-y-1">
          <div className="flex items-center justify-between gap-2">
            <label htmlFor="caFailureModeInput" className="text-[11px] font-semibold text-slate-700 dark:text-zinc-300">
              Real Failure Mode (Concrete Outage / Edge Case)
            </label>
            {_wordCount(creatorAngle.real_failure_mode) > 0 && (
              <span
                className={`text-[10px] font-semibold ${
                  _wordCount(creatorAngle.real_failure_mode) >= 8
                    ? "text-emerald-700 dark:text-emerald-300"
                    : "text-amber-700 dark:text-amber-300"
                }`}
              >
                {_wordCount(creatorAngle.real_failure_mode)} words{" "}
                {_wordCount(creatorAngle.real_failure_mode) >= 8 ? "✓" : "(8+ rec.)"}
              </span>
            )}
          </div>
          <input
            id="caFailureModeInput"
            type="text"
            value={creatorAngle.real_failure_mode}
            onChange={(e) => setCreatorAngle((p) => ({ ...p, real_failure_mode: e.target.value }))}
            placeholder="e.g. At 40k req/s a split-brain vote froze writes for 9 minutes because..."
            className="w-full px-2.5 py-1.5 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-xs text-slate-900 dark:text-zinc-100 focus:outline-none focus:border-teal-400"
          />
        </div>

        <div className="space-y-1">
          <div className="flex items-center justify-between gap-2">
            <label htmlFor="caWhenNotInput" className="text-[11px] font-semibold text-slate-700 dark:text-zinc-300">
              When Not To Use (Boundary / Trade-off)
            </label>
            {_wordCount(creatorAngle.when_not_to_use) > 0 && (
              <span
                className={`text-[10px] font-semibold ${
                  _wordCount(creatorAngle.when_not_to_use) >= 8
                    ? "text-emerald-700 dark:text-emerald-300"
                    : "text-amber-700 dark:text-amber-300"
                }`}
              >
                {_wordCount(creatorAngle.when_not_to_use)} words{" "}
                {_wordCount(creatorAngle.when_not_to_use) >= 8 ? "✓" : "(8+ rec.)"}
              </span>
            )}
          </div>
          <input
            id="caWhenNotInput"
            type="text"
            value={creatorAngle.when_not_to_use}
            onChange={(e) => setCreatorAngle((p) => ({ ...p, when_not_to_use: e.target.value }))}
            placeholder="e.g. Skip sharding below 50 GB working set where single primary handles latency..."
            className="w-full px-2.5 py-1.5 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-xs text-slate-900 dark:text-zinc-100 focus:outline-none focus:border-teal-400"
          />
        </div>

        <div className="space-y-1">
          <label htmlFor="caSignInInput" className="text-[11px] font-semibold text-slate-700 dark:text-zinc-300">
            Sign-In Line <span className="text-slate-600 dark:text-zinc-400 font-normal">(Optional Beat 2)</span>
          </label>
          <input
            id="caSignInInput"
            type="text"
            value={creatorAngle.sign_in_line || ""}
            onChange={(e) => setCreatorAngle((p) => ({ ...p, sign_in_line: e.target.value }))}
            placeholder="e.g. After debugging this on three prod clusters..."
            className="w-full px-2.5 py-1.5 rounded-lg bg-white dark:bg-[#09090b] border border-slate-300 dark:border-white/10 text-xs text-slate-900 dark:text-zinc-100 focus:outline-none focus:border-teal-400"
          />
        </div>
      </div>
    </div>
  );
};
