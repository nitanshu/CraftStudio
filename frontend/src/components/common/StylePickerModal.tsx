import React, { useMemo, useState } from "react";
import { useStudio } from "../../context/StudioContext";
import type { TemplateItem } from "../../types/studio";

interface StylePickerModalProps {
  open: boolean;
  onClose: () => void;
  onPickTemplate?: (tpl: TemplateItem) => void;
}

const ENGINE_FILTER_OPTIONS = [
  { id: "all", label: "All Engines" },
  { id: "remotion", label: "Remotion Data Charts" },
  { id: "hyperframes", label: "HyperFrames 2D" },
  { id: "explainroo", label: "Explainroo Sketch" },
  { id: "revideo", label: "Revideo TS" },
  { id: "inhouse_animated", label: "2.5D Isometric" },
  { id: "ai_chars", label: "AI Characters / Action" },
];

export const StylePickerModal: React.FC<StylePickerModalProps> = ({
  open,
  onClose,
  onPickTemplate,
}) => {
  const { templates, applyTemplate } = useStudio();
  const [engineTab, setEngineTab] = useState("all");
  const [search, setSearch] = useState("");

  const filteredTemplates = useMemo(() => {
    const q = search.trim().toLowerCase();
    return templates.filter((t) => {
      const eng = (t.detected_engine || t.engine || "").toLowerCase();
      if (engineTab === "ai_chars") {
        if (!["fal_ai", "gemini_veo"].includes(eng)) return false;
      } else if (engineTab !== "all" && eng !== engineTab) {
        return false;
      }
      if (!q) return true;
      return `${t.name} ${t.category} ${t.technology_label || ""} ${t.diagrams || ""}`.toLowerCase().includes(q);
    });
  }, [templates, engineTab, search]);

  if (!open) return null;

  const chooseTpl = (tpl: TemplateItem) => {
    if (onPickTemplate) {
      onPickTemplate(tpl);
    } else {
      applyTemplate(tpl.id, "studio");
    }
    onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-sm p-3 md:p-6"
      data-testid="stylePickerModal"
    >
      <div className="flex max-h-[90vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-slate-200 dark:border-white/15 bg-white dark:bg-[#0d1118] shadow-2xl">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 dark:border-white/10 px-5 py-3.5">
          <div>
            <h3 className="text-[15px] font-extrabold text-slate-900 dark:text-white">
              Visual Engine &amp; Style Gallery Picker
            </h3>
            <p className="text-[11px] text-slate-600 dark:text-slate-300">
              Preview visual looks instead of guessing dropdown names — pick any Engine Template or 3D Channel Style in 1 click.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 dark:border-white/15 bg-white dark:bg-slate-800 px-3 py-1.5 text-[11px] font-bold text-slate-800 dark:text-white hover:bg-slate-100 dark:hover:bg-slate-700"
          >
            Close ✕
          </button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-slate-900/60 px-5 py-2.5">
          <div className="flex flex-wrap gap-1.5">
            {ENGINE_FILTER_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setEngineTab(opt.id)}
                className={`rounded-lg px-2.5 py-1 text-[11px] font-bold transition-colors ${
                  engineTab === opt.id
                    ? "bg-blue-600 text-white"
                    : "border border-slate-200 dark:border-white/15 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search ByteByteGo, Redis, Sketch, Revideo..."
            className="w-full sm:w-64 rounded-lg border border-slate-300 dark:border-white/15 bg-white dark:bg-slate-900 px-3 py-1.5 text-[11px] text-slate-900 dark:text-white placeholder-slate-400"
          />
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-5">
          {filteredTemplates.length > 0 && (
            <div>
              <div className="mb-2 text-[11px] font-extrabold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Engine Templates &amp; Published YouTube Presets ({filteredTemplates.length})
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {filteredTemplates.map((tpl) => (
                  <div
                    key={tpl.id}
                    className="flex flex-col justify-between rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-slate-900 p-3 hover:border-blue-500 transition-colors"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="rounded bg-blue-600 px-2 py-0.5 text-[9.5px] font-bold text-white">
                          {tpl.created_by_label || `Created by ${tpl.technology_label || tpl.engine}`}
                        </span>
                        <span className="text-[10px] font-mono font-bold text-slate-500 dark:text-slate-400">
                          {tpl.aspect_ratio}
                        </span>
                      </div>
                      <div className="mt-2 text-[12.5px] font-extrabold text-slate-900 dark:text-white leading-snug">
                        {tpl.name}
                      </div>
                      <p className="mt-1 line-clamp-2 text-[10.5px] text-slate-600 dark:text-slate-300">
                        {tpl.diagrams || tpl.description}
                      </p>
                      <div className="mt-2 flex flex-wrap gap-1 text-[9.5px] text-slate-600 dark:text-slate-300">
                        <span className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5">
                          Voice: {tpl.voice || "Auto"}
                        </span>
                        <span className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5">
                          {tpl.dimension || "2D/3D"}
                        </span>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => chooseTpl(tpl)}
                      className="mt-3 w-full rounded-lg bg-blue-600 hover:bg-blue-700 py-1.5 text-[11px] font-bold text-white"
                    >
                      Select {tpl.technology_label || tpl.engine}
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

        </div>
      </div>
    </div>
  );
};
