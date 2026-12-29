import React, { useMemo, useState } from "react";
import { Sparkles } from "lucide-react";
import { apiPost } from "../../api/client";
import { useStudio } from "../../context/StudioContext";

export interface HookSuggestionItem {
  label: string;
  hook_angle: string;
  key_points?: string;
}

interface HookSuggestionsBarProps {
  topic: string;
  content?: string;
  onSelectHook: (hookAngle: string, keyPoints?: string) => void;
  testIdPrefix?: string;
  buttonId?: string;
  listId?: string;
}

export const HookSuggestionsBar: React.FC<HookSuggestionsBarProps> = ({
  topic,
  content = "",
  onSelectHook,
  testIdPrefix = "hooks",
  buttonId,
  listId,
}) => {
  const { showToast } = useStudio();
  const [busy, setBusy] = useState(false);
  const [aiHooks, setAiHooks] = useState<HookSuggestionItem[]>([]);

  const starterHooks = useMemo<HookSuggestionItem[]>(() => {
    const t = (topic || "").trim();
    const subject = t || "this concept";
    return [
      {
        label: "First-Principles Visual",
        hook_angle: t
          ? `Visual step-by-step mental model of ${t} from first principles`
          : "Visual step-by-step mental model from first principles",
      },
      {
        label: "Problem → Breakthrough",
        hook_angle: `The exact bottleneck that forced engineers to build ${subject}`,
      },
      {
        label: "Real-World Tradeoffs",
        hook_angle: `How ${subject} actually behaves under scale & failure`,
      },
    ];
  }, [topic]);

  const displayed = aiHooks.length > 0 ? aiHooks : starterHooks;

  const fetchAiHooks = async () => {
    const q = (topic || "").trim();
    if (!q) {
      showToast("Enter a Video Topic first to generate custom AI hook angles.", "warning");
      return;
    }
    setBusy(true);
    try {
      const res = await apiPost<{
        suggestions?: Array<{
          label?: string;
          hook_angle?: string;
          key_points?: string;
          angle?: string;
          hook?: string;
        }>;
      }>("/api/simple-video/suggest-angle", { topic: q, content });
      const normalized: HookSuggestionItem[] = (res.suggestions || [])
        .map((s) => ({
          label: String(s.label || "Suggested Angle").trim(),
          hook_angle: String(s.hook_angle || s.angle || s.hook || "").trim(),
          key_points: s.key_points ? String(s.key_points).trim() : "",
        }))
        .filter((s) => Boolean(s.hook_angle));
      if (normalized.length) {
        setAiHooks(normalized);
      }
    } catch (e: any) {
      showToast(e?.message || "Failed to suggest hooks", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div id={`${testIdPrefix}HookSuggestionsWrap`} className="space-y-1.5" data-testid="hookSuggestionsBar">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[10.5px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
          Suggested Hooks
        </span>
        <button
          id={buttonId || `${testIdPrefix}SuggestHooksBtn`}
          type="button"
          disabled={busy}
          onClick={() => void fetchAiHooks()}
          className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-md bg-blue-50 hover:bg-blue-100 border border-blue-200 text-blue-700 dark:bg-sky-500/15 dark:hover:bg-sky-500/25 dark:border-sky-400/35 dark:text-sky-200 font-bold text-[10.5px] transition"
        >
          <Sparkles className="w-3 h-3" />
          <span>{busy ? "Generating Hooks..." : "Suggest Hook & Focus"}</span>
        </button>
      </div>
      <div id={listId || `${testIdPrefix}HookSuggestionsList`} className="flex flex-wrap gap-1.5">
        {displayed.map((h, i) => (
          <button
            key={`${h.label}-${i}`}
            type="button"
            onClick={() => onSelectHook(h.hook_angle, h.key_points)}
            className="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-blue-50 border border-slate-200 hover:border-blue-300 text-slate-800 dark:bg-white/[0.06] dark:hover:bg-sky-500/15 dark:border-white/10 dark:hover:border-sky-400/40 dark:text-slate-200 text-[11px] font-medium text-left transition"
            title={h.hook_angle}
          >
            <strong className="text-blue-700 dark:text-sky-300">{h.label}:</strong> {h.hook_angle}
          </button>
        ))}
      </div>
    </div>
  );
};
