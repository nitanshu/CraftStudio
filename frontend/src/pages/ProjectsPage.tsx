import React, { useEffect, useState } from "react";
import { apiDelete, apiGet, apiPatch, apiPost } from "../api/client";
import { VideoSettingsPills } from "../components/common/VideoSettingsPills";
import { useStudio } from "../context/StudioContext";

export const ProjectsPage: React.FC = () => {
  const {
    channelProjects,
    selectedChannelProjectId,
    setSelectedChannelProjectId,
    loadChannelProjects,
    applySeriesProjectDefaults,
    templates,
    openCreateProjectModal,
    startFreshStudioVideo,
    loadSavedProjectBySlug,
    showConfirmModal,
    showToast,
  } = useStudio();

  const [availVideos, setAvailVideos] = useState<any[]>([]);
  const [linkSlug, setLinkSlug] = useState("");
  const [editName, setEditName] = useState("");
  const [editNiche, setEditNiche] = useState("");
  const [defTemplate, setDefTemplate] = useState("obsidian_technical_blueprint");
  const [defEngine, setDefEngine] = useState("hyperframes");
  const [defAspect, setDefAspect] = useState("16:9");
  const [defFov, setDefFov] = useState("Static Wide Stage + Synchronized Card Reveals (16:9)");
  const [defStoryMode, setDefStoryMode] = useState("auto");
  const [defVoice, setDefVoice] = useState("en-US-AndrewNeural");
  const [defHook, setDefHook] = useState("");
  const [saving, setSaving] = useState(false);

  const loadAvail = async () => {
    try {
      const data = await apiGet<any>("/api/channel-projects");
      setAvailVideos(data.available_videos || []);
    } catch {}
  };

  useEffect(() => {
    void loadChannelProjects();
    void loadAvail();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const sel =
    channelProjects.find((p) => p.id === selectedChannelProjectId) ||
    channelProjects.find((p) => p.is_active) ||
    channelProjects[0] ||
    null;

  useEffect(() => {
    if (!sel) return;
    const d = sel.defaults || {};
    setEditName(sel.name || "");
    setEditNiche(sel.niche || "");
    setDefTemplate(d.template_id || "obsidian_technical_blueprint");
    setDefEngine(d.engine || "hyperframes");
    setDefAspect(d.aspect_ratio || "16:9");
    setDefFov(d.camera_fov || "Static Wide Stage + Synchronized Card Reveals (16:9)");
    setDefStoryMode(d.story_mode || "auto");
    setDefVoice(d.voice || "en-US-AndrewNeural");
    setDefHook(d.default_hook || "");
  }, [sel]);

  const saveDefaults = async () => {
    if (!sel) return;
    setSaving(true);
    try {
      const res = await apiPatch<any>(`/api/channel-projects/${sel.id}`, {
        name: editName.trim() || sel.name,
        niche: editNiche.trim() || sel.niche,
        defaults: {
          template_id: defTemplate,
          engine: defEngine,
          aspect_ratio: defAspect,
          camera_fov: defFov,
          story_mode: defStoryMode,
          voice: defVoice,
          default_hook: defHook.trim(),
        },
      });
      if (res.project?.is_active) applySeriesProjectDefaults(res.project);
      await loadChannelProjects();
      showToast(`Saved default settings for "${editName.trim() || sel.name}"!`, "success");
    } catch (e: any) {
      showToast(e?.message || "Save failed", "error");
    } finally {
      setSaving(false);
    }
  };

  const activateProject = async () => {
    if (!sel) return;
    const res = await apiPost<any>(`/api/channel-projects/${sel.id}/activate`, {});
    if (res.project) applySeriesProjectDefaults(res.project);
    await loadChannelProjects();
    showToast(`Activated "${sel.name}"!`, "success");
  };

  const deleteProject = async () => {
    if (!sel) return;
    const ok = await showConfirmModal({
      title: "Delete Series Project?",
      message: `Remove "${sel.name}" series grouping?`,
      confirmText: "Delete Series",
      tone: "error",
    });
    if (!ok) return;
    await apiDelete(`/api/channel-projects/${sel.id}`);
    setSelectedChannelProjectId(null);
    await loadChannelProjects();
    showToast(`Deleted series "${sel.name}".`, "success");
  };

  const reorderVideo = async (slug: string, action: string) => {
    if (!sel) return;
    await apiPost(`/api/channel-projects/${sel.id}/videos`, { action, slug });
    await loadChannelProjects();
  };

  const linkVideo = async () => {
    if (!sel || !linkSlug) return;
    const opt = availVideos.find((v) => v.slug === linkSlug);
    await apiPost(`/api/channel-projects/${sel.id}/videos`, {
      action: "add",
      slug: linkSlug,
      title: opt?.title || linkSlug,
      video_url: opt?.video_url || "",
      engine: opt?.engine || "",
    });
    setLinkSlug("");
    await loadChannelProjects();
    await loadAvail();
    showToast(`Linked "${opt?.title || linkSlug}" to "${sel.name}"!`, "success");
  };

  const createNextVideo = async () => {
    if (!sel) return;
    try {
      await apiPost(`/api/channel-projects/${sel.id}/activate`, {});
    } catch {}
    startFreshStudioVideo({ keepSeries: true, series: sel, context: sel.niche || "System Design" });
  };

  const linkedSet = new Set((sel?.video_items || []).map((v) => v.slug));
  const linkable = availVideos.filter((v) => !linkedSet.has(v.slug));

  return (
    <div id="view-projects" className="view space-y-4 text-xs pb-8">
      <div className="glass-card p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-teal-500/10 text-teal-300 border border-teal-500/25 text-[10px] font-bold uppercase tracking-wider mb-1">
            Series &amp; Niche Workspaces
          </div>
          <h3 className="text-xl font-extrabold text-white tracking-tight">My Projects</h3>
          <p className="text-zinc-400 mt-0.5">
            Group your videos in episode order with each project's own default template, engine, FOV, hooks &amp; voice.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateProjectModal}
          className="px-3.5 py-2 rounded-lg bg-teal-400 hover:bg-teal-300 text-zinc-950 font-extrabold shrink-0"
        >
          + Create Project
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* Series List */}
        <div className="lg:col-span-4 glass-card p-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-zinc-400">Your Series Projects</span>
            <span className="mono text-[11px] px-2 py-0.5 rounded-full bg-white/5 border border-white/10 text-teal-300">
              {channelProjects.length}
            </span>
          </div>
          <div className="space-y-2">
            {channelProjects.length ? (
              channelProjects.map((p) => (
                <div
                  key={p.id}
                  onClick={() => setSelectedChannelProjectId(p.id)}
                  className={`glass-card-inner p-3 space-y-1.5 cursor-pointer transition ${
                    sel?.id === p.id ? "border-teal-400/70 ring-1 ring-teal-400/35" : "border-white/10 hover:border-white/20"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-white truncate">{p.name}</span>
                    {p.is_active && (
                      <span className="px-1.5 py-0.5 rounded bg-emerald-500/20 border border-emerald-400/40 text-emerald-300 text-[9px] font-bold">
                        ACTIVE
                      </span>
                    )}
                  </div>
                  <div className="flex items-center justify-between text-[10px] text-zinc-400">
                    <span className="text-teal-300 truncate">{p.niche || "General"}</span>
                    <span className="mono shrink-0">{p.video_count || 0} video(s)</span>
                  </div>
                </div>
              ))
            ) : (
              <div className="text-zinc-500 py-4 text-center">No series projects yet.</div>
            )}
          </div>
        </div>

        {/* Selected Series Detail */}
        <div className="lg:col-span-8 space-y-4">
          {!sel ? (
            <div className="glass-card p-8 text-center text-zinc-400 space-y-3">
              <div className="text-sm font-bold text-white">No Series Project Selected</div>
              <p className="text-xs">Click + Create Project to set up a niche series.</p>
            </div>
          ) : (
            <>
              <div className="glass-card p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
                  <div>
                    <div className="text-[10px] font-bold uppercase tracking-wider text-teal-300">Series Default Settings</div>
                    <h4 className="text-base font-extrabold text-white">
                      {sel.name} ({sel.niche || "General"})
                    </h4>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => void activateProject()}
                      className="px-3 py-1.5 rounded-lg bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-400/40 text-emerald-200 font-bold text-[11px]"
                    >
                      {sel.is_active ? "✓ Active Workspace" : "Set Active Workspace"}
                    </button>
                    <button
                      type="button"
                      onClick={() => void deleteProject()}
                      className="px-2.5 py-1.5 rounded-lg bg-rose-500/15 hover:bg-rose-500/30 border border-rose-500/35 text-rose-300 font-semibold text-[11px]"
                    >
                      Delete Series
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[11px] font-semibold text-zinc-300 mb-1">Project Name</label>
                    <input
                      type="text"
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-zinc-300 mb-1">Niche</label>
                    <input
                      type="text"
                      value={editNiche}
                      onChange={(e) => setEditNiche(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div>
                    <label className="block text-[11px] font-semibold text-zinc-300 mb-1">Default Template</label>
                    <select
                      id="projDefaultTemplate"
                      value={defTemplate}
                      onChange={(e) => setDefTemplate(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-teal-200"
                    >
                      {templates.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-zinc-300 mb-1">Default Engine</label>
                    <select
                      id="projDefaultEngine"
                      value={defEngine}
                      onChange={(e) => setDefEngine(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100"
                    >
                      <option value="hyperframes">HyperFrames 2D ($0)</option>
                      <option value="explainroo">Instant Video 2D Sketch ($0)</option>
                      <option value="inhouse_animated">2.5D Isometric CPU ($0)</option>
                      <option value="revideo">Revideo Scene2D ($0)</option>
                      <option value="comfyui_wan22">Wan 2.2 AI Video ($0)</option>
                      <option value="fal_ai">fal.ai</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-zinc-300 mb-1">Default Aspect</label>
                    <select
                      value={defAspect}
                      onChange={(e) => setDefAspect(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100"
                    >
                      <option value="16:9">16:9 YouTube (1080p)</option>
                      <option value="9:16">9:16 Reels / Shorts</option>
                    </select>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div>
                    <label className="block text-[11px] font-semibold text-zinc-300 mb-1">Default FOV</label>
                    <input
                      type="text"
                      value={defFov}
                      onChange={(e) => setDefFov(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-zinc-300 mb-1">Default Format</label>
                    <select
                      value={defStoryMode}
                      onChange={(e) => setDefStoryMode(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100"
                    >
                      <option value="auto">Auto-Detect Format</option>
                      <option value="tech">Technical Explainer</option>
                      <option value="paper_sketch">Whiteboard / Paper Sketch</option>
                      <option value="kids_learning">Kids Study Slides</option>
                      <option value="animated_reel">2D / 3D Animated Story</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-zinc-300 mb-1">Default Voice</label>
                    <select
                      value={defVoice}
                      onChange={(e) => setDefVoice(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100"
                    >
                      <option value="en-US-AndrewNeural">en-US-AndrewNeural</option>
                      <option value="en-US-AriaNeural">en-US-AriaNeural</option>
                      <option value="en-US-ChristopherNeural">en-US-ChristopherNeural</option>
                      <option value="af_heart">af_heart</option>
                    </select>
                  </div>
                </div>

                <input
                  type="text"
                  value={defHook}
                  onChange={(e) => setDefHook(e.target.value)}
                  placeholder="Default Hooks & Angle Style..."
                  className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-zinc-100"
                />

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => void saveDefaults()}
                    className="px-4 py-2 rounded-lg bg-teal-400 hover:bg-teal-300 text-zinc-950 font-extrabold text-xs"
                  >
                    {saving ? "Saving..." : "Save Default Settings"}
                  </button>
                  <button
                    type="button"
                    onClick={() => void createNextVideo()}
                    className="px-4 py-2 rounded-lg bg-gradient-to-r from-violet-500 to-teal-400 text-zinc-950 font-extrabold text-xs"
                  >
                    + Create Next Video in This Project →
                  </button>
                </div>
              </div>

              <div className="glass-card p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="text-sm font-extrabold text-white">Ordered Videos in This Project</h4>
                  <div className="flex items-center gap-2">
                    <select
                      value={linkSlug}
                      onChange={(e) => setLinkSlug(e.target.value)}
                      className="max-w-[230px] px-2.5 py-1.5 rounded-lg bg-[#09090b] border border-white/10 text-zinc-200 text-[11px]"
                    >
                      <option value="">{linkable.length ? "Select video to link..." : "All videos linked"}</option>
                      {linkable.map((v) => (
                        <option key={v.slug} value={v.slug}>
                          {v.title}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      onClick={() => void linkVideo()}
                      className="px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/15 border border-white/15 text-teal-200 font-bold text-[11px]"
                    >
                      + Link Video
                    </button>
                  </div>
                </div>

                <div className="space-y-2">
                  {(sel.video_items || []).length ? (
                    (sel.video_items || []).map((v, idx) => (
                      <div key={v.slug} className="glass-card-inner p-3 space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2.5">
                          <div className="flex items-center gap-2.5 min-w-0 flex-1">
                            <span className="w-6 h-6 rounded-md bg-teal-500/15 border border-teal-400/35 text-teal-300 font-extrabold text-[11px] flex items-center justify-center shrink-0">
                              #{idx + 1}
                            </span>
                            <div className="min-w-0">
                              <div className="font-bold text-white truncate">{v.title || v.slug}</div>
                              <div className="text-[10px] mono text-zinc-400 truncate">{v.slug}</div>
                            </div>
                          </div>
                          <div className="flex items-center gap-1.5 shrink-0">
                            <button
                              type="button"
                              disabled={idx === 0}
                              onClick={() => void reorderVideo(v.slug, "move_up")}
                              className="px-2 py-1 rounded bg-white/5 hover:bg-white/15 text-zinc-200 text-[11px]"
                            >
                              ↑
                            </button>
                            <button
                              type="button"
                              disabled={idx === (sel.video_items || []).length - 1}
                              onClick={() => void reorderVideo(v.slug, "move_down")}
                              className="px-2 py-1 rounded bg-white/5 hover:bg-white/15 text-zinc-200 text-[11px]"
                            >
                              ↓
                            </button>
                            {v.can_resume && (
                              <button
                                type="button"
                                onClick={() => void loadSavedProjectBySlug(v.slug, "3")}
                                className="px-2.5 py-1 rounded bg-sky-500/20 border border-sky-400/40 text-sky-200 font-semibold text-[11px]"
                              >
                                Open
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => void reorderVideo(v.slug, "remove")}
                              className="px-2 py-1 rounded bg-rose-500/15 text-rose-300 text-[11px]"
                            >
                              ✕
                            </button>
                          </div>
                        </div>
                        <div className="pl-8">
                          <VideoSettingsPills video={v} />
                        </div>
                      </div>
                    ))
                  ) : (
                    <div className="text-zinc-500 py-4 text-center">No videos in this project yet.</div>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
