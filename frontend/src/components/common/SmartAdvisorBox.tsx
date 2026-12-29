import React, { useState } from "react";
import { useStudio } from "../../context/StudioContext";
import type { RecommendResponse, TemplateRecommendation } from "../../types/studio";

interface SmartAdvisorBoxProps {
  prompt: string;
  angle?: string;
  aspectRatio?: string;
  compact?: boolean;
  onSelectRecommendation?: (rec: TemplateRecommendation) => void;
}

export const SmartAdvisorBox: React.FC<SmartAdvisorBoxProps> = ({
  prompt,
  angle = "",
  aspectRatio = "16:9",
  compact = false,
  onSelectRecommendation,
}) => {
  const { recommendForPrompt, applyRecommendedPreset, showToast } = useStudio();
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<RecommendResponse | null>(null);
  const [collapsed, setCollapsed] = useState(false);

  const runAdvisor = async () => {
    const q = (prompt || "").trim();
    if (!q) {
      showToast("Type your video topic/story first so CraftStudio can recommend the best engine & style.", "warning");
      return;
    }
    setLoading(true);
    setCollapsed(false);
    const res = await recommendForPrompt(q, angle, aspectRatio);
    setLoading(false);
    if (res) {
      setResult(res);
    } else {
      showToast("Could not analyze prompt right now.", "error");
    }
  };

  const handleApply = (rec: TemplateRecommendation, target: "studio" | "instant" = "studio") => {
    if (onSelectRecommendation) {
      onSelectRecommendation(rec);
    } else {
      applyRecommendedPreset(rec, prompt, target);
    }
  };

  return (
    <div
      className={`rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50/90 dark:bg-[#0d1118] ${
        compact ? "p-3" : "p-3.5"
      }`}
      data-testid="smart-advisor-box"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-6 items-center rounded-md bg-blue-600 px-2 text-[10px] font-bold tracking-wide text-white">
            AI ADVISOR
          </span>
          <span className="text-[12px] font-bold text-slate-900 dark:text-white">
            Best Engine &amp; Style for Your Topic
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          {result && (
            <button
              type="button"
              onClick={() => setCollapsed((c) => !c)}
              className="rounded-lg border border-slate-200 dark:border-white/15 bg-white dark:bg-slate-800 px-2 py-1 text-[10px] font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700"
            >
              {collapsed ? "Show" : "Hide"}
            </button>
          )}
          <button
            type="button"
            onClick={runAdvisor}
            disabled={loading}
            data-testid="smartAdvisorBtn"
            className="rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-60 px-3 py-1.5 text-[11px] font-bold text-white shadow-sm transition-colors"
          >
            {loading ? "Analyzing Prompt..." : "Recommend Best Engine"}
          </button>
        </div>
      </div>

      {!result && !loading && (
        <p className="mt-1.5 text-[11px] text-slate-600 dark:text-slate-300">
          Unsure whether to use <b>HyperFrames</b>, <b>Explainer3D (133 styles)</b>, <b>Explainroo</b>, <b>Revideo</b>, or <b>AI Characters</b>? Click <b>Recommend Best Engine</b> based on your prompt.
        </p>
      )}

      {result && !collapsed && (
        <div className="mt-3 space-y-2.5" data-testid="smartAdvisorResults">
          <div className="rounded-lg border border-blue-200 dark:border-blue-500/30 bg-blue-50 dark:bg-blue-950/30 px-3 py-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-extrabold text-blue-900 dark:text-blue-200">
                Detected Intent: {result.detected_category}
              </span>
              {result.needs_ai_characters && (
                <span className="rounded-full bg-amber-600 px-2 py-0.5 text-[10px] font-bold text-white">
                  Human Acting / Action Detected
                </span>
              )}
            </div>
            <p className="mt-1 text-[11px] leading-relaxed text-slate-800 dark:text-slate-200">
              {result.guidance}
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
            {(result.recommendations || []).map((rec) => (
              <div
                key={`${rec.template_id}-${rec.engine}`}
                className="flex flex-col justify-between rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-slate-900/90 p-2.5 shadow-sm"
              >
                <div>
                  {rec.card_url && (
                    <img
                      src={rec.card_url}
                      alt={rec.name}
                      className="mb-2 h-24 w-full rounded-lg border border-slate-200 dark:border-white/10 object-cover"
                    />
                  )}
                  <div className="flex items-center justify-between gap-1">
                    <span className="rounded bg-slate-900 dark:bg-slate-700 px-1.5 py-0.5 text-[9px] font-bold text-white">
                      {rec.engine_label}
                    </span>
                    <span className="text-[10px] font-extrabold text-emerald-700 dark:text-emerald-300">
                      {rec.match_score}% match
                    </span>
                  </div>
                  <div className="mt-1.5 text-[12px] font-extrabold text-slate-900 dark:text-white leading-snug">
                    {rec.name}
                  </div>
                  <div className="mt-0.5 text-[10px] font-semibold text-blue-700 dark:text-blue-300">
                    {rec.intent_badge}
                  </div>
                  <p className="mt-1 text-[10.5px] leading-relaxed text-slate-600 dark:text-slate-300">
                    {rec.why}
                  </p>
                </div>

                <div className="mt-2.5 flex items-center gap-1.5 pt-2 border-t border-slate-100 dark:border-white/10">
                  <button
                    type="button"
                    onClick={() => handleApply(rec, "studio")}
                    className="flex-1 rounded-lg bg-blue-600 hover:bg-blue-700 px-2.5 py-1.5 text-[10.5px] font-bold text-white transition-colors"
                  >
                    Use This Style
                  </button>
                  {(rec.engine === "hyperframes" || rec.engine === "explainroo" || rec.engine === "explainer3d") && !onSelectRecommendation && (
                    <button
                      type="button"
                      onClick={() => handleApply(rec, "instant")}
                      className="rounded-lg border border-slate-300 dark:border-white/20 bg-white dark:bg-slate-800 px-2 py-1.5 text-[10px] font-bold text-slate-800 dark:text-white hover:bg-slate-100 dark:hover:bg-slate-700"
                    >
                      Instant
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
