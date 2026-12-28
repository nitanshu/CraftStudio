import React, { useEffect, useState } from "react";
import { apiPost } from "../../api/client";
import { useStudio } from "../../context/StudioContext";

export const PublishPackPanel: React.FC = () => {
  const { plan, qaSlug, qaFixedUrl, dashboard, showConfirmModal, loadTemplates, showView, showToast, log } = useStudio();

  const [pkgData, setPkgData] = useState<any>(null);
  const [title, setTitle] = useState("");
  const [desc, setDesc] = useState("");
  const [tags, setTags] = useState("");
  const [chapters, setChapters] = useState("");
  const [feedMode, setFeedMode] = useState<"desktop" | "mobile">("desktop");
  const [feedTheme, setFeedTheme] = useState<"dark" | "light">("dark");
  const [activePreviewUrl, setActivePreviewUrl] = useState("");
  const [saving, setSaving] = useState(false);

  const loadPreview = async () => {
    if (!plan) return;
    try {
      const res = await apiPost<any>("/api/module8/package", { slug: plan.slug, approve: false });
      setPkgData(res);
      setTitle(res.youtube_title || "");
      setDesc(res.youtube_description || "");
      setTags(res.youtube_tags || "");
      setChapters(res.chapters_txt || "");
      setActivePreviewUrl(res.video_fixed || qaFixedUrl || res.video_16x9 || res.video_9x16 || res.video_preview_url || "");
    } catch {}
  };

  useEffect(() => {
    if (plan?.slug) void loadPreview();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [plan?.slug]);

  const saveAndApprove = async () => {
    if (!plan) return showToast("Load or create a project first.", "warning");
    setSaving(true);
    try {
      const res = await apiPost<any>("/api/module8/package", {
        slug: plan.slug,
        approve: true,
        youtube_title: title,
        youtube_description: desc,
        youtube_tags: tags,
      });
      setPkgData(res);
      showToast("Package saved & approved.", "success");
      log(`Saved & approved "${plan.slug}".`);
    } catch (e: any) {
      showToast(e?.message || "Save failed", "error");
    } finally {
      setSaving(false);
    }
  };

  const saveAsTemplate = async () => {
    const slug = plan?.slug || qaSlug || "";
    const defName = plan?.topic ? `${plan.topic} Style` : "Custom Distributed Craft Style";
    const modalRes = await showConfirmModal({
      title: "Save Reusable Template",
      message: `Save "${defName}" as a reusable template?`,
      confirmText: "Save Template",
      cancelText: "Cancel",
      showPrompt: true,
      promptLabel: "Template Name",
      promptValue: defName,
      returnPromptObject: true,
    });
    if (!modalRes || typeof modalRes !== "object" || !modalRes.confirmed) return;
    try {
      const res = await apiPost<any>("/api/templates/save", {
        name: String(modalRes.prompt || "").trim() || defName,
        slug,
        default_topic: plan?.topic || "",
        engine: plan?.renderEngine || "hyperframes",
        voice: plan?.voice || "en-US-AndrewNeural",
        aspect_ratio: plan?.aspectRatio || "16:9",
      });
      showToast(`Saved template "${res.template.name}"!`, "success");
      await loadTemplates();
      showView("templates", "create");
    } catch (e: any) {
      showToast(e?.message || "Save failed", "error");
    }
  };

  const candidates = [
    pkgData?.video_fixed || qaFixedUrl ? { label: "QA Fixed Render", url: pkgData?.video_fixed || qaFixedUrl } : null,
    pkgData?.video_16x9 ? { label: "16:9 YouTube", url: pkgData.video_16x9 } : null,
    pkgData?.video_9x16 ? { label: "9:16 Reels", url: pkgData.video_9x16 } : null,
    pkgData?.video_preview_url ? { label: "Rendered Video", url: pkgData.video_preview_url } : null,
  ].filter(Boolean) as Array<{ label: string; url: string }>;

  const chName = dashboard?.social_stats?.youtube?.account_name || "";
  const dispTitle = feedMode === "mobile" && title.length > 60 ? `${title.slice(0, 57)}...` : title || "Your YouTube Title";

  return (
    <div id="view-8" className="view glass-card p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="text-sm font-bold text-teal-300">Packaging, YouTube Feed Simulator &amp; Export Pack</div>
          <p className="text-xs text-zinc-400">
            Preview mobile/desktop truncation, copy auto-chapters, and download your complete ZIP pack.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void loadPreview()}
            className="px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/15 text-zinc-200 text-xs"
          >
            ↻ Load Project
          </button>
          <button
            type="button"
            onClick={() => void saveAsTemplate()}
            className="px-3 py-1.5 rounded-lg bg-violet-500/20 hover:bg-violet-500/30 border border-violet-400/40 text-violet-200 font-semibold text-xs"
          >
            Save as Template
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => void saveAndApprove()}
            className="px-3.5 py-1.5 rounded-lg bg-emerald-400 text-zinc-950 font-semibold text-xs hover:bg-emerald-300"
          >
            {saving ? "Saving..." : "✓ Save & Approve"}
          </button>
          {pkgData?.export_zip_url && (
            <a
              href={pkgData.export_zip_url}
              className="px-3.5 py-1.5 rounded-lg bg-teal-400 text-zinc-950 font-semibold text-xs hover:bg-teal-300"
            >
              Download Export Pack (.zip)
            </a>
          )}
        </div>
      </div>

      {candidates.length > 0 && (
        <div id="publishVideoPreviewBox" className="glass-card-inner p-3.5 space-y-2.5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-[11px] font-bold uppercase tracking-wider text-teal-300">Preview Video Before Publishing</div>
            <div className="flex flex-wrap items-center gap-1.5">
              {candidates.map((c) => (
                <button
                  key={c.url}
                  type="button"
                  onClick={() => setActivePreviewUrl(c.url)}
                  className={`px-2.5 py-1 rounded-md border text-[11px] font-semibold ${
                    activePreviewUrl === c.url
                      ? "bg-teal-400/20 border-teal-400/50 text-teal-200"
                      : "bg-white/5 border-white/10 text-zinc-300"
                  }`}
                >
                  {c.label}
                </button>
              ))}
            </div>
          </div>
          {activePreviewUrl && (
            <video controls preload="metadata" className="w-full max-h-[380px] rounded-lg bg-black border border-white/10" src={activePreviewUrl} />
          )}
        </div>
      )}

      {pkgData && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 text-xs">
          <div className="lg:col-span-7 glass-card-inner p-3.5 space-y-2.5">
            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="font-semibold text-zinc-300">YouTube Title</label>
                <span className={`text-[11px] mono ${title.length > 60 ? "text-amber-300" : "text-emerald-300"}`}>
                  {title.length} chars {title.length > 60 ? "(truncates on mobile)" : "(mobile-safe)"}
                </span>
              </div>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full px-3 py-2 rounded bg-[#09090b] border border-white/10 text-zinc-100"
              />
            </div>
            <div>
              <label className="block font-semibold text-zinc-300 mb-1">Description</label>
              <textarea
                rows={3}
                value={desc}
                onChange={(e) => setDesc(e.target.value)}
                className="w-full p-2.5 rounded bg-[#09090b] border border-white/10 text-zinc-100"
              />
            </div>
            <div>
              <label className="block font-semibold text-zinc-300 mb-1">Tags</label>
              <input
                type="text"
                value={tags}
                onChange={(e) => setTags(e.target.value)}
                className="w-full px-3 py-2 rounded bg-[#09090b] border border-white/10 text-zinc-100"
              />
            </div>
            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="font-semibold text-zinc-300">Auto-Generated Chapters</label>
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard?.writeText(chapters);
                    showToast("Copied chapters!", "info");
                  }}
                  className="text-[11px] text-teal-300 hover:underline"
                >
                  Copy Chapters
                </button>
              </div>
              <textarea
                readOnly
                rows={4}
                value={chapters}
                className="w-full p-2.5 rounded bg-[#09090b] border border-white/10 text-teal-300 mono text-[11px]"
              />
            </div>
          </div>

          <div className="lg:col-span-5 glass-card-inner p-3.5 space-y-3">
            <div className="flex items-center justify-between">
              <span className="font-bold text-teal-300 uppercase text-[11px]">YouTube Feed Simulator</span>
              <div className="flex gap-1 text-[11px]">
                <button
                  type="button"
                  onClick={() => setFeedMode("desktop")}
                  className={`px-2 py-0.5 rounded border ${
                    feedMode === "desktop" ? "bg-teal-400/20 text-teal-300 border-teal-400/40" : "bg-white/5 text-zinc-400 border-white/10"
                  }`}
                >
                  Desktop
                </button>
                <button
                  type="button"
                  onClick={() => setFeedMode("mobile")}
                  className={`px-2 py-0.5 rounded border ${
                    feedMode === "mobile" ? "bg-teal-400/20 text-teal-300 border-teal-400/40" : "bg-white/5 text-zinc-400 border-white/10"
                  }`}
                >
                  Mobile
                </button>
                <button
                  type="button"
                  onClick={() => setFeedTheme((t) => (t === "dark" ? "light" : "dark"))}
                  className="px-2 py-0.5 rounded bg-white/5 text-zinc-300 border border-white/10"
                >
                  {feedTheme === "dark" ? "Light" : "Dark"}
                </button>
              </div>
            </div>

            <div
              className={`rounded-xl p-3 border space-y-2 transition-all ${
                feedTheme === "dark" ? "bg-[#0f0f0f] text-white border-white/10" : "bg-white text-zinc-900 border-zinc-300"
              } ${feedMode === "mobile" ? "max-w-[300px] mx-auto" : "w-full"}`}
            >
              <div className="aspect-video rounded-lg bg-gradient-to-br from-[#07080c] via-[#0e222a] to-[#07080c] border border-teal-400/30 flex flex-col items-center justify-center p-3 text-center relative">
                <div className="text-[10px] mono uppercase tracking-widest text-teal-300 mb-1">
                  {chName ? chName.toUpperCase() : "CRAFTSTUDIO"}
                </div>
                <div className="text-sm font-extrabold text-white leading-tight line-clamp-2">
                  {plan?.header_title || title.slice(0, 28) || "System Design"}
                </div>
                <span className="absolute bottom-1.5 right-1.5 px-1.5 py-0.5 rounded bg-black/80 text-[10px] mono text-white">
                  02:00
                </span>
              </div>
              <div className="flex gap-2.5 items-start">
                <div className="w-8 h-8 rounded-full bg-teal-500/15 border border-white/15 flex items-center justify-center text-xs font-bold text-teal-300 shrink-0">
                  {chName ? chName.slice(0, 2).toUpperCase() : "CS"}
                </div>
                <div className="min-w-0">
                  <div className="font-semibold text-xs leading-snug break-words">{dispTitle}</div>
                  <div className="text-[11px] opacity-65 mt-0.5">{chName || "Your Channel"} • Preview</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
