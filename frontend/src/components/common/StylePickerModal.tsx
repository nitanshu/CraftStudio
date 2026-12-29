import React, { useEffect, useMemo, useState } from "react";
import { apiGet } from "../../api/client";
import { useStudio } from "../../context/StudioContext";
import type { TemplateItem } from "../../types/studio";

interface Explainer3DStyleItem {
  id: string;
  title: string;
  station: string;
  station_title: string;
  benchmark_handle?: string;
  description?: string;
  world_preset?: string;
  card_url?: string;
}

interface StylePickerModalProps {
  open: boolean;
  onClose: () => void;
  onPickTemplate?: (tpl: TemplateItem) => void;
  onPickExplainer3d?: (styleId: string, title: string) => void;
}

const ENGINE_FILTER_OPTIONS = [
  { id: "all", label: "All Engines" },
  { id: "explainer3d", label: "Explainer3D (133)" },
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
  onPickExplainer3d,
}) => {
  const { templates, applyTemplate, setSelectedEngine, setExplainer3dStyleId, showToast } = useStudio();
  const [engineTab, setEngineTab] = useState("all");
  const [search, setSearch] = useState("");
  const [styles3d, setStyles3d] = useState<Explainer3DStyleItem[]>([]);
  const [loading3d, setLoading3d] = useState(false);

  useEffect(() => {
    if (!open || styles3d.length > 0) return;
    setLoading3d(true);
    apiGet<{ styles: Explainer3DStyleItem[] }>("/api/explainer3d/styles")
      .then((res) => setStyles3d(res.styles || []))
      .catch(() => {})
      .finally(() => setLoading3d(false));
  }, [open, styles3d.length]);

  const filteredTemplates = useMemo(() => {
    if (engineTab === "explainer3d") return [];
    const q = search.trim().toLowerCase();
    return templates.filter((t) => {
      const eng = (t.detected_engine || t.engine || "").toLowerCase();
      if (engineTab === "ai_chars") {
        if (!["comfyui_wan22", "fal_ai", "gemini_veo"].includes(eng)) return false;
      } else if (engineTab !== "all" && eng !== engineTab) {
        return false;
      }
      if (!q) return true;
      return `${t.name} ${t.category} ${t.technology_label || ""} ${t.diagrams || ""}`.toLowerCase().includes(q);
    });
  }, [templates, engineTab, search]);

  const filtered3d = useMemo(() => {
    if (engineTab !== "all" && engineTab !== "explainer3d") return [];
    const q = search.trim().toLowerCase();
    const list = q
      ? styles3d.filter((s) =>
          `${s.title} ${s.station_title} ${s.benchmark_handle || ""} ${s.description || ""}`
            .toLowerCase()
            .includes(q)
        )
      : styles3d;
    return engineTab === "all" ? list.slice(0, 18) : list;
  }, [styles3d, engineTab, search]);

  if (!open) return null;

  const chooseTpl = (tpl: TemplateItem) => {
    if (onPickTemplate) {
      onPickTemplate(tpl);
    } else {
      applyTemplate(tpl.id, "studio");
    }
    onClose();
  };

  const choose3d = (st: Explainer3DStyleItem) => {
    if (onPickExplainer3d) {
      onPickExplainer3d(st.id, st.title);
    } else {
      setSelectedEngine("explainer3d");
      setExplainer3dStyleId(st.id);
      showToast(`Selected Three.js 3D look: ${st.title}`, "success");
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
            placeholder="Search Vox, ByteByteGo, Redis, Wan 2.2, Sketch..."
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

          {(filtered3d.length > 0 || loading3d) && (
            <div>
              <div className="mb-2 flex items-center justify-between">
                <span className="text-[11px] font-extrabold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  Explainer3D Three.js Visual Styles ({engineTab === "all" && !search ? `Top ${filtered3d.length} of ${styles3d.length}` : filtered3d.length})
                </span>
                {engineTab === "all" && !search && styles3d.length > 18 && (
                  <button
                    type="button"
                    onClick={() => setEngineTab("explainer3d")}
                    className="text-[11px] font-bold text-blue-600 dark:text-blue-400 hover:underline"
                  >
                    Browse All {styles3d.length} Styles →
                  </button>
                )}
              </div>
              {loading3d ? (
                <div className="py-8 text-center text-[12px] text-slate-500">Loading 133 Three.js visual cards...</div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                  {filtered3d.map((st) => (
                    <div
                      key={st.id}
                      className="flex flex-col justify-between rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-slate-900 p-2.5 hover:border-blue-500 transition-colors"
                    >
                      <div>
                        {st.card_url && (
                          <img
                            src={st.card_url}
                            alt={st.title}
                            loading="lazy"
                            className="mb-2 h-28 w-full rounded-lg border border-slate-200 dark:border-white/10 object-cover"
                          />
                        )}
                        <div className="flex items-center justify-between gap-1">
                          <span className="text-[10px] font-bold text-blue-700 dark:text-blue-300">
                            {st.station_title}
                          </span>
                          {st.benchmark_handle && (
                            <span className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-[9.5px] font-bold text-slate-700 dark:text-slate-200">
                              {st.benchmark_handle}
                            </span>
                          )}
                        </div>
                        <div className="mt-1 text-[12px] font-extrabold text-slate-900 dark:text-white">
                          {st.title}
                        </div>
                        <p className="mt-0.5 line-clamp-2 text-[10.5px] text-slate-600 dark:text-slate-300">
                          {st.description}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => choose3d(st)}
                        className="mt-2.5 w-full rounded-lg bg-blue-600 hover:bg-blue-700 py-1.5 text-[11px] font-bold text-white"
                      >
                        Use 3D Style
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
