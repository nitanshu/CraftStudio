import React, { useMemo, useRef, useState } from "react";
import { Upload } from "lucide-react";
import { apiPost, apiUpload, suggestCreatorAngles } from "../api/client";
import { MomentumChart } from "../components/common/Charts";
import { SmartAdvisorBox } from "../components/common/SmartAdvisorBox";
import { StylePickerModal } from "../components/common/StylePickerModal";
import { useStudio } from "../context/StudioContext";
import type { TemplateItem } from "../types/studio";
import { detectTemplateEngine, extractYouTubeId, fmtNum, fmtShortDate } from "../utils/format";

const ENGINE_LABELS: Record<string, string> = {
  remotion: "Remotion Data Studio",
  hyperframes: "HyperFrames 2D",
  explainroo: "Instant Video",
  inhouse_animated: "2.5D Isometric",
  revideo: "Revideo TS",
  fal_ai: "fal.ai AI",
};

function pickDashboardTemplates(all: TemplateItem[], youtubeOnly = false): TemplateItem[] {
  if (!all.length) return [];
  if (youtubeOnly) {
    const yt = all.filter((t) => t.category === "Published YouTube" || t.is_youtube_live);
    if (yt.length) {
      const picked = yt.slice(0, 4);
      for (const t of all) {
        if (picked.length >= 4) break;
        if (!picked.some((p) => p.id === t.id)) picked.push(t);
      }
      return picked;
    }
  }
  const picked: TemplateItem[] = [];
  const seenCats = new Set<string>();
  for (const t of all) {
    const cat = t.category || "Other";
    if (!seenCats.has(cat)) {
      seenCats.add(cat);
      picked.push(t);
      if (picked.length >= 4) break;
    }
  }
  for (const t of all) {
    if (picked.length >= 4) break;
    if (!picked.some((p) => p.id === t.id)) picked.push(t);
  }
  return picked;
}

export const DashboardPage: React.FC = () => {
  const {
    dashboard,
    loadDashboard,
    jobs,
    loadJobs,
    setSelectedJobId,
    templates,
    loadTemplates,
    selectedTemplate,
    applyTemplate,
    activeSeriesProject,
    loadSavedProjectBySlug,
    discardVideoProject,
    showView,
    showToast,
    log,
    token,
    setSimpleHandoff,
    setPlan,
    setTopicDraft,
    setAngleDraft,
    setTargetMinutes,
    setSelectedStoryMode,
    setCreatorAngle,
    setSelectedEngine,
    setSelectedAspect,
    setQaSlug,
    setQaOriginalUrl,
    setQaFilename,
    setIssues,
    setPlannedFixes,
    setQaSubTab,
    setAnalysisData,
    setAnalyzerHandoff,
  } = useStudio();

  const [bentoPrompt, setBentoPrompt] = useState("");
  const [bentoEngine, setBentoEngine] = useState("hyperframes");
  const [bentoRatio, setBentoRatio] = useState("youtube");
  const [bentoSlides, setBentoSlides] = useState(12);
  const [bentoBusy, setBentoBusy] = useState(false);

  const [analyzerUrl, setAnalyzerUrl] = useState("");
  const [pinBarOpen, setPinBarOpen] = useState(false);
  const [pinTitle, setPinTitle] = useState("");
  const [pinUrl, setPinUrl] = useState("");
  const [socialTab, setSocialTab] = useState<"youtube" | "instagram">("youtube");
  const [insightTab, setInsightTab] = useState<"chart" | "trending" | "qa" | "states" | "ytvids">("chart");
  const [playingTplId, setPlayingTplId] = useState<string | null>(null);
  const [dashTplMode, setDashTplMode] = useState<"mix" | "youtube">("youtube");
  const [syncingYoutube, setSyncingYoutube] = useState(false);
  const [stylePickerOpen, setStylePickerOpen] = useState(false);

  const analyzerFileRef = useRef<HTMLInputElement>(null);
  const qaFileRef = useRef<HTMLInputElement>(null);

  const ytLiveTemplates = useMemo(
    () => templates.filter((t) => t.category === "Published YouTube" || t.is_youtube_live),
    [templates]
  );
  const pickedTemplates = useMemo(
    () => pickDashboardTemplates(templates, dashTplMode === "youtube" && ytLiveTemplates.length > 0),
    [templates, dashTplMode, ytLiveTemplates.length]
  );

  const yt = dashboard?.social_stats?.youtube;
  const ig = dashboard?.social_stats?.instagram;
  const effSocialTab =
    socialTab === "youtube" && !yt?.connected && ig?.connected
      ? "instagram"
      : socialTab === "instagram" && !ig?.connected && yt?.connected
      ? "youtube"
      : socialTab;

  const latestJob = useMemo(() => {
    const running = jobs.find((j) => j.status === "running" || j.status === "queued");
    if (running) return running;
    return (
      [...jobs].sort(
        (a, b) =>
          String(b.updated_at || b.created_at || "").localeCompare(String(a.updated_at || a.created_at || "")) ||
          b.id - a.id
      )[0] || null
    );
  }, [jobs]);

  const launchBentoPrompt = async (mode: "automate" | "draft") => {
    const topic = bentoPrompt.trim();
    if (!topic) {
      showToast("Enter a topic or prompt first (e.g. Distributed Locks with Redis).", "warning");
      return;
    }
    const engine = bentoEngine || selectedTemplate?.engine || "hyperframes";
    const angle = selectedTemplate?.visual_prompt_style || "";
    const estMins = Math.max(1, Math.min(10, Math.round(bentoSlides / 6)));
    const isAiAnim = ["fal_ai"].includes(engine);
    const isKidsMath = /kid|math|1\s*\+\s*2|abc|phonics|counting/i.test(topic);
    const storyMode = isAiAnim ? "animated_reel" : isKidsMath ? "kids_learning" : "tech";

    if (mode === "draft") {
      if (engine === "explainroo") {
        setSimpleHandoff({
          topic,
          angle,
          engine: "explainroo",
          aspectRatio: bentoRatio === "reel" ? "9:16" : "16:9",
          autoPreview: true,
        });
        showView("simple");
        return;
      }
      setPlan(null);
      setTopicDraft(topic);
      setAngleDraft(angle);
      setTargetMinutes(estMins);
      setSelectedStoryMode(storyMode);
      setCreatorAngle({ my_take: "", real_failure_mode: "", when_not_to_use: "", sign_in_line: "" });
      setSelectedAspect(bentoRatio === "reel" ? "9:16" : "16:9");
      setSelectedEngine(engine);
      showView("3", "create");
      showToast(`Loaded "${topic}" into Pro Editor (${bentoSlides} slides · ${ENGINE_LABELS[engine] || engine}).`, "success");
      return;
    }

    setBentoBusy(true);
    try {
      if (engine === "explainroo") {
        const ar = bentoRatio === "reel" ? "9:16" : "16:9";
        const res = await apiPost<any>("/api/simple-video/start", {
          topic,
          angle,
          engine: "explainroo",
          aspectRatio: ar,
          target_seconds: Math.max(45, bentoSlides * 10),
          theme: "studio",
          quality: "fast",
        });
        setBentoPrompt("");
        setSimpleHandoff({ topic, angle, aspectRatio: ar, runIdToPoll: res.run_id });
        showView("simple");
        showToast(`Started Instant Video run #${res.run_id} for "${topic}"`, "success");
        return;
      }
      const sugRes = await suggestCreatorAngles(topic, { context: engine }).catch(() => null);
      const autoAngle = sugRes?.suggestions?.[0]
        ? {
            my_take: sugRes.suggestions[0].my_take,
            real_failure_mode: sugRes.suggestions[0].real_failure_mode,
            when_not_to_use: sugRes.suggestions[0].when_not_to_use,
            sign_in_line: sugRes.suggestions[0].sign_in_line || "",
          }
        : undefined;
      const res = await apiPost<any>("/api/jobs/automate", {
        topic,
        angle: angle || "Obsidian architecture walkthrough",
        target_minutes: isAiAnim ? 1 : estMins,
        target_slides: isAiAnim ? undefined : bentoSlides,
        platform: bentoRatio,
        renderEngine: engine,
        visual_mode: engine,
        voice: selectedTemplate?.voice || "en-US-AndrewNeural",
        template_id: isAiAnim ? "animated_character_reel" : selectedTemplate?.id || null,
        story_mode: isAiAnim ? "animated_reel" : isKidsMath ? "kids_learning" : null,
        audio_mode: isAiAnim ? "music_only" : null,
        channel_project_id: activeSeriesProject?.id || null,
        creator_angle: autoAngle,
      });
      setBentoPrompt("");
      setSelectedJobId(res.job.id);
      await loadJobs();
      showView("jobs");
      showToast(`Queued automated 8-stage pipeline #${res.job.id} for "${topic}"`, "success");
    } catch (e: any) {
      showToast(e?.message || "Failed to launch", "error");
    } finally {
      setBentoBusy(false);
    }
  };

  const runBentoAnalyzer = () => {
    const url = analyzerUrl.trim();
    if (!url) {
      showToast("Paste a YouTube or Instagram link first.", "warning");
      return;
    }
    setAnalyzerHandoff({ url, autoStart: true });
    showView("analyzer", "create");
  };

  const handleBentoAnalyzerUpload = (file?: File | null) => {
    if (!file) return;
    setAnalyzerHandoff({ file, autoStart: true });
    showView("analyzer", "create");
  };

  const handleBentoQaUpload = async (file?: File | null) => {
    if (!file) return;
    showView("7", "tools");
    setQaSubTab("critic");
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await apiUpload<any>("/api/module7/upload", fd);
      setQaSlug(res.slug);
      setQaOriginalUrl(res.video_url);
      setQaFilename(res.filename || file.name);
      setIssues([]);
      setPlannedFixes([]);
      showToast(`Uploaded ${res.filename} — ready for Critic audit.`, "success");
    } catch (e: any) {
      showToast(e?.message || "Upload failed", "error");
    }
  };

  const pinLiveYoutube = async () => {
    const ytId = extractYouTubeId(pinUrl);
    if (!ytId) {
      showToast("Paste a valid YouTube link.", "warning");
      return;
    }
    try {
      await apiPost("/api/projects/state", {
        slug: `yt_${ytId.toLowerCase()}`,
        status: "live",
        title: pinTitle.trim() || `YouTube Live (${ytId})`,
        youtube_url: pinUrl.trim(),
        video_url: "",
      });
      setPinUrl("");
      setPinTitle("");
      setPinBarOpen(false);
      await loadDashboard();
      showToast(`Pinned YouTube video (${ytId}) to Live showcase.`, "success");
    } catch (e: any) {
      showToast(e?.message || "Pin failed", "error");
    }
  };

  const markLive = async (slug: string, status: string, title = "", videoUrl = "", ytUrl = "") => {
    try {
      await apiPost("/api/projects/state", { slug, status, title, video_url: videoUrl, youtube_url: ytUrl });
      await loadDashboard();
      showToast(`Moved "${title || slug}" to ${status.replaceAll("_", " ")}.`, "success");
    } catch (e: any) {
      showToast(e?.message || "Update failed", "error");
    }
  };

  const syncYoutubeChannel = async () => {
    if (syncingYoutube) return;
    setSyncingYoutube(true);
    try {
      const res = await apiPost<any>("/api/social/refresh", {});
      await Promise.all([loadDashboard(), loadTemplates()]);
      const latestTitle = res?.latest_video?.title || res?.youtube?.recent_videos?.[0]?.title || "";
      if (!res?.youtube?.connected) {
        showToast("Connect your YouTube channel in Settings first.", "warning");
        showView("settings");
      } else if (latestTitle) {
        showToast(`YouTube synced! Latest upload: "${latestTitle}".`, "success");
      } else {
        showToast("YouTube channel stats synced.", "success");
      }
      log(`YouTube channel synced${latestTitle ? ` -> ${latestTitle}` : ""}`);
    } catch (e: any) {
      showToast(e?.message || "YouTube sync failed", "error");
    } finally {
      setSyncingYoutube(false);
    }
  };

  const toggle10sPreview = (tplId: string, videoEl: HTMLVideoElement | null) => {
    if (!videoEl) return;
    if (playingTplId === tplId && !videoEl.paused) {
      videoEl.pause();
      setPlayingTplId(null);
      return;
    }
    const dur = Number.isFinite(videoEl.duration) && videoEl.duration > 0 ? videoEl.duration : 24;
    const startAt = dur > 14 ? 3 : 0;
    if (videoEl.currentTime < startAt || videoEl.currentTime >= Math.min(dur, startAt + 10) - 0.2) {
      try {
        videoEl.currentTime = startAt;
      } catch {}
    }
    videoEl.play().catch(() => {
      videoEl.muted = true;
      videoEl.play().catch(() => {});
    });
    setPlayingTplId(tplId);
  };

  const sp = dashboard?.spotlight || {};
  const heroMode = sp.hero_mode || (sp.working ? "working" : sp.live ? "live" : "empty");
  const heroVid = sp.hero || (heroMode === "working" ? sp.working : sp.live);
  const heroYtUrl = heroVid?.youtube_url || (extractYouTubeId(heroVid?.url) ? heroVid?.url : "") || "";
  const heroYtId = extractYouTubeId(heroYtUrl);
  const heroSlug = heroVid?.slug || heroVid?.project || "";

  const ach = dashboard?.achievements || {
    videos_audited: 0,
    issues_found: 0,
    videos_fixed: 0,
    issues_fixed_total: 0,
    recent_fixes: [],
  };

  return (
    <div id="view-dashboard" className="view space-y-4">
      {/* Row 1: Instant Creation + Recent Projects (7) | Working Progress / Latest Live (5) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
        <div className="lg:col-span-7 flex flex-col gap-4">
          <div className="glass-card bento-card p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <h3 className="text-sm font-semibold text-white tracking-tight">Instant Creation Hub</h3>
              </div>
              <button
                type="button"
                onClick={() => showView("simple")}
                className="text-xs text-zinc-400 hover:text-teal-300 shrink-0"
              >
                Instant Video ($0) →
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {/* Prompt -> Flexible Slide Video */}
              <div className="glass-card-inner p-3 space-y-2.5 border border-teal-400/20">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-white">Prompt → {bentoSlides}-Slide Video</span>
                  <span className="text-[11px] text-teal-300 font-medium">
                    {ENGINE_LABELS[bentoEngine] || bentoEngine}
                  </span>
                </div>
                <textarea
                  id="bentoPromptInput"
                  rows={2}
                  value={bentoPrompt}
                  onChange={(e) => setBentoPrompt(e.target.value)}
                  placeholder="Enter topic e.g. Distributed Locks, PostgreSQL B-Trees, Kafka..."
                  className="w-full p-2.5 rounded-lg bg-[#05070b] border border-white/10 focus:border-teal-400/50 text-xs text-zinc-100 placeholder:text-zinc-500 resize-none focus:outline-none leading-relaxed"
                />
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  <button
                    type="button"
                    onClick={() => {
                      setBentoPrompt("How PostgreSQL Indexing Works");
                      setBentoEngine("hyperframes");
                      setBentoRatio("youtube");
                    }}
                    className="px-2 py-0.5 rounded-md bg-white/[0.05] hover:bg-white/10 text-zinc-300"
                  >
                    PostgreSQL
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setBentoPrompt("How 1 + 2 Adds to 3 for Kids");
                      setBentoEngine("hyperframes");
                      setBentoRatio("youtube");
                    }}
                    className="px-2 py-0.5 rounded-md bg-amber-500/15 hover:bg-amber-500/25 border border-amber-400/25 text-amber-200"
                  >
                    1+2=3 Math
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setBentoPrompt("A tiny baby riding a brown pony across a sunny meadow (3D Pixar animated reel)");
                      setBentoEngine("fal_ai");
                      setBentoRatio("reel");
                    }}
                    className="px-2 py-0.5 rounded-md bg-fuchsia-500/15 hover:bg-fuchsia-500/25 border border-fuchsia-400/25 text-fuchsia-200"
                  >
                    Animated Reel
                  </button>
                </div>
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  <select
                    id="bentoPromptEngine"
                    value={bentoEngine}
                    onChange={(e) => setBentoEngine(e.target.value)}
                    className="px-2 py-1 rounded-md bg-[#05070b] border border-white/10 text-zinc-200 text-[11px]"
                    title="Select Render Engine"
                  >
                    <option value="remotion">Remotion Data Charts</option>
                    <option value="hyperframes">HyperFrames 2D</option>
                    <option value="explainroo">Instant Video ($0 2D Studio)</option>
                    <option value="fal_ai">fal.ai (Veo3 / Kling / Hailuo)</option>
                    <option value="revideo">Revideo Canvas</option>
                    <option value="inhouse_animated">2.5D Isometric</option>
                  </select>
                  <select
                    id="bentoPromptSlides"
                    value={bentoSlides}
                    onChange={(e) => setBentoSlides(Number(e.target.value))}
                    className="px-2 py-1 rounded-md bg-[#05070b] border border-white/10 text-zinc-200 text-[11px]"
                    title="Slide count"
                  >
                    <option value={6}>6 Slides (~1 min)</option>
                    <option value={8}>8 Slides</option>
                    <option value={10}>10 Slides</option>
                    <option value={12}>12 Slides (~2 min)</option>
                    <option value={18}>18 Slides (~3 min)</option>
                    <option value={24}>24 Slides (~4 min)</option>
                    <option value={30}>30 Slides (~5 min)</option>
                  </select>
                  <select
                    id="bentoPromptRatio"
                    value={bentoRatio}
                    onChange={(e) => setBentoRatio(e.target.value)}
                    className="px-2 py-1 rounded-md bg-[#05070b] border border-white/10 text-teal-300 text-[11px]"
                  >
                    <option value="youtube">16:9 YouTube</option>
                    <option value="reel">9:16 Reels</option>
                  </select>
                  <button
                    type="button"
                    onClick={() => showView("templates")}
                    className="px-2 py-1 rounded-md bg-blue-600 hover:bg-blue-700 text-white text-[10.5px] font-bold ml-auto"
                  >
                    Visual Styles →
                  </button>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    id="btnBentoBuild"
                    type="button"
                    disabled={bentoBusy}
                    onClick={() => void launchBentoPrompt("automate")}
                    className="flex-1 py-2 px-3 rounded-lg bg-[#66fcf1] hover:bg-teal-300 text-zinc-950 font-bold text-xs shadow-[0_0_16px_rgba(102,252,241,0.2)] transition"
                  >
                    {bentoBusy ? "Queuing..." : "Build Video"}
                  </button>
                  <button
                    type="button"
                    onClick={() => void launchBentoPrompt("draft")}
                    className="px-3 py-2 rounded-lg bg-white/[0.06] hover:bg-white/10 text-zinc-200 font-medium text-xs"
                  >
                    Draft →
                  </button>
                </div>
              </div>

              {/* Video Analyzer */}
              <div className="glass-card-inner p-3 space-y-2.5 border border-violet-400/20 flex flex-col justify-between">
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-white">Video Analyzer</span>
                    <span className="text-[11px] text-violet-300 font-medium">Analyze Pacing &amp; Visuals</span>
                  </div>
                  <input
                    id="bentoAnalyzerUrl"
                    type="url"
                    value={analyzerUrl}
                    onChange={(e) => setAnalyzerUrl(e.target.value)}
                    placeholder="Paste YouTube / Reel URL to analyze structure & pacing..."
                    className="w-full px-2.5 py-2 rounded-lg bg-[#05070b] border border-white/10 focus:border-violet-400/50 text-xs text-zinc-100 placeholder:text-zinc-500 focus:outline-none"
                  />
                  <div className="flex items-center gap-2">
                    <input
                      ref={analyzerFileRef}
                      id="bentoAnalyzerFile"
                      type="file"
                      accept="video/mp4,video/quicktime,video/webm,video/*"
                      className="hidden"
                      onChange={(e) => void handleBentoAnalyzerUpload(e.target.files?.[0])}
                    />
                    <button
                      type="button"
                      onClick={() => analyzerFileRef.current?.click()}
                      className="px-2.5 py-1.5 rounded-lg bg-white/[0.05] hover:bg-white/10 border border-white/10 text-[11px] text-zinc-200 flex items-center gap-1.5"
                    >
                      <Upload className="w-3 h-3" />
                      <span>Upload MP4</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => showView("analyzer", "create")}
                      className="text-[11px] text-violet-300 hover:underline ml-auto"
                    >
                      History →
                    </button>
                  </div>
                </div>
                <button
                  id="btnBentoAnalyze"
                  type="button"
                  onClick={() => void runBentoAnalyzer()}
                  className="w-full py-2 px-3 rounded-lg bg-gradient-to-r from-violet-500 to-fuchsia-500 hover:opacity-95 text-white font-semibold text-xs shadow-[0_0_16px_rgba(139,92,246,0.25)] transition"
                >
                  Analyze Style
                </button>
              </div>
            </div>

            <SmartAdvisorBox
              prompt={bentoPrompt}
              aspectRatio={bentoRatio === "reel" ? "9:16" : "16:9"}
              compact
              onSelectRecommendation={(rec) => {
                setBentoEngine(rec.engine || "hyperframes");
                if (rec.aspect_ratio === "9:16") setBentoRatio("reel");
                else if (rec.aspect_ratio === "16:9") setBentoRatio("youtube");
              }}
            />

            <StylePickerModal
              open={stylePickerOpen}
              onClose={() => setStylePickerOpen(false)}
              onPickTemplate={(tpl) => {
                setBentoEngine(tpl.detected_engine || tpl.engine || "hyperframes");
                if (tpl.aspect_ratio === "9:16") setBentoRatio("reel");
                else setBentoRatio("youtube");
                if (!bentoPrompt.trim() && (tpl.default_topic || tpl.name)) {
                  setBentoPrompt(tpl.default_topic || tpl.name);
                }
              }}
            />
          </div>

          {/* Recent Projects (Max 2) */}
          <div className="glass-card bento-card p-3.5 space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold text-white tracking-tight">Recent Projects</h3>
              <button type="button" onClick={() => showView("3", "create")} className="text-[11px] text-teal-300 hover:underline">
                Open Studio Pro →
              </button>
            </div>
            <div id="dashTopics" className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
              {(dashboard?.recent_topics || []).slice(0, 2).length ? (
                (dashboard?.recent_topics || []).slice(0, 2).map((t) => (
                  <div
                    key={t.slug}
                    className="glass-card-inner px-3 py-2.5 flex items-center justify-between gap-2.5"
                  >
                    <div className="min-w-0">
                      <div className="font-semibold text-white text-xs truncate" title={t.topic}>
                        {t.topic}
                      </div>
                      <div className="text-[11px] text-zinc-400 truncate mt-0.5">
                        {t.scene_count} scenes
                        {t.retention_score != null ? ` · ${t.retention_score}/100` : ""} · {fmtShortDate(t.created_at)}
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <button
                        type="button"
                        onClick={() => void loadSavedProjectBySlug(t.slug, "3")}
                        className="px-2.5 py-1 rounded-md bg-amber-400/15 border border-amber-400/40 text-amber-300 hover:bg-amber-400/25 font-medium text-[11px]"
                      >
                        Resume
                      </button>
                      <button
                        type="button"
                        onClick={() => void discardVideoProject(t.slug, "", t.topic || t.slug)}
                        className="px-2 py-1 rounded-md bg-rose-500/15 hover:bg-rose-500/30 border border-rose-500/35 text-rose-300 text-[11px]"
                        title="Discard project"
                      >
                        ✕
                      </button>
                    </div>
                  </div>
                ))
              ) : (
                <div className="text-zinc-500 text-xs">No scripts generated yet for token "{token}".</div>
              )}
            </div>
          </div>
        </div>

        {/* Right Spotlight */}
        <div className="lg:col-span-5 glass-card bento-card p-4 flex flex-col justify-between space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-white tracking-tight">Working Progress / Latest Live</h3>
            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={() => showView("mydata")}
                className="text-[11px] px-2.5 py-1 rounded-md bg-white/[0.04] border border-white/[0.08] text-rose-300 hover:text-white font-medium"
              >
                My Data →
              </button>
              <button
                type="button"
                onClick={() => setPinBarOpen(!pinBarOpen)}
                className="text-[11px] px-2 py-1 rounded-md bg-white/[0.04] border border-white/[0.08] text-zinc-300 hover:text-white"
              >
                + Pin
              </button>
              <button
                id="btnSyncHeroYoutube"
                type="button"
                disabled={syncingYoutube}
                onClick={() => void syncYoutubeChannel()}
                className="text-[11px] px-2.5 py-1 rounded-md bg-blue-50 border border-blue-200 text-blue-700 hover:bg-blue-100 dark:bg-teal-500/15 dark:border-teal-400/35 dark:text-teal-200 dark:hover:bg-teal-500/25 font-semibold"
                title="Sync YouTube & pull latest uploaded video into Latest Live"
              >
                {syncingYoutube ? "Syncing..." : "↻ Sync YT"}
              </button>
              <button
                id="btnDashRefresh"
                type="button"
                onClick={() => {
                  void loadDashboard();
                  void loadJobs();
                }}
                className="text-[11px] px-2 py-1 rounded-md bg-white/[0.04] border border-white/[0.08] text-zinc-400 hover:text-white"
              >
                ↻
              </button>
            </div>
          </div>

          {pinBarOpen && (
            <div className="glass-card-inner p-2.5 flex gap-1.5">
              <input
                type="text"
                value={pinTitle}
                onChange={(e) => setPinTitle(e.target.value)}
                placeholder="Title (optional)"
                className="w-1/3 px-2.5 py-1.5 rounded bg-[#05070b] border border-white/10 text-[11px]"
              />
              <input
                type="url"
                value={pinUrl}
                onChange={(e) => setPinUrl(e.target.value)}
                placeholder="YouTube URL (watch?v=...)"
                className="flex-1 px-2.5 py-1.5 rounded bg-[#05070b] border border-white/10 text-[11px]"
              />
              <button
                type="button"
                onClick={() => void pinLiveYoutube()}
                className="px-3 py-1.5 rounded bg-teal-400 text-zinc-950 font-bold text-[11px]"
              >
                Pin
              </button>
            </div>
          )}

          <div id="dashVideos" className="flex-1 flex flex-col justify-center">
            {!heroVid ? (
              <div className="glass-card-inner p-4 space-y-2 flex flex-col justify-between">
                <span className="text-[10px] font-bold px-2 py-0.5 rounded border w-fit bg-rose-500/15 text-rose-300 border-rose-500/30">
                  {heroMode === "working" ? "IN PROGRESS • LATEST BUILD" : "LAST LIVE VIDEO"}
                </span>
                <div className="text-xs text-zinc-400 py-6 text-center">
                  Start a topic in Research &amp; Gaps or select a Template below.
                </div>
              </div>
            ) : (
              <div
                className={`glass-card-inner p-3 space-y-2.5 ${
                  heroMode === "working" ? "border-sky-500/45" : "border-rose-500/45"
                }`}
              >
                {heroYtId ? (
                  <iframe
                    className="w-full aspect-video max-h-56 rounded-lg bg-black"
                    src={`https://www.youtube.com/embed/${heroYtId}?rel=0`}
                    title={heroVid.title}
                    allowFullScreen
                  />
                ) : (
                  <video
                    controls
                    preload="metadata"
                    className="w-full aspect-video max-h-56 rounded-lg bg-black border border-white/10"
                    src={heroVid.url ? `${heroVid.url}#t=3` : ""}
                  />
                )}
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span
                      className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border shrink-0 ${
                        heroMode === "working"
                          ? "bg-sky-500/15 text-sky-300 border-sky-500/30"
                          : "bg-rose-500/15 text-rose-300 border-rose-500/30"
                      }`}
                    >
                      {heroMode === "working" ? "IN PROGRESS • LATEST BUILD" : "LAST LIVE VIDEO"}
                    </span>
                    <span className="text-[11px] text-zinc-400 truncate">
                      {heroYtId ? "YouTube Embed" : heroVid.size_mb ? `${heroVid.size_mb} MB` : "Ready"}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {heroMode === "working" && heroSlug && (
                      <button
                        type="button"
                        onClick={() => void markLive(heroSlug, "live", heroVid.title, heroVid.url || "", "")}
                        className="text-[11px] px-2.5 py-1 rounded-md bg-emerald-400 text-zinc-950 hover:bg-emerald-300 font-bold"
                      >
                        ✓ Mark Live
                      </button>
                    )}
                    {heroSlug && (
                      <>
                        <button
                          type="button"
                          onClick={() => void loadSavedProjectBySlug(heroSlug, "7")}
                          className="text-[11px] px-2 py-1 rounded-md bg-sky-500/20 border border-sky-400/40 text-sky-200 hover:bg-sky-500/30 font-semibold"
                        >
                          Critic QA
                        </button>
                        <button
                          type="button"
                          onClick={() => void loadSavedProjectBySlug(heroSlug, "thumbs")}
                          className="text-[11px] px-2 py-1 rounded-md bg-amber-500/20 border border-amber-400/40 text-amber-200 hover:bg-amber-500/30 font-semibold"
                        >
                          SEO &amp; Thumbs
                        </button>
                      </>
                    )}
                    {heroYtUrl ? (
                      <a
                        href={heroYtUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="text-[11px] px-2.5 py-1 rounded-md bg-rose-500/20 border border-rose-400/40 text-rose-200 hover:bg-rose-500/30 font-semibold"
                      >
                        Watch on YouTube ↗
                      </a>
                    ) : (
                      heroVid.url && (
                        <a
                          href={heroVid.url}
                          download
                          className="text-[11px] px-2.5 py-1 rounded-md bg-white/10 text-zinc-200 hover:bg-white/20 font-medium"
                        >
                          ⬇ Download MP4
                        </a>
                      )
                    )}
                    {(heroSlug || heroVid.url) && (
                      <button
                        type="button"
                        onClick={() => void discardVideoProject(heroSlug, heroVid.url || "", heroVid.title || heroSlug)}
                        className="text-[11px] px-2 py-1 rounded-md bg-rose-500/15 hover:bg-rose-500/30 border border-rose-500/35 text-rose-300 font-semibold"
                      >
                        Discard
                      </button>
                    )}
                  </div>
                </div>
                <div className="font-semibold text-white text-[13px] leading-snug truncate" title={heroVid.title}>
                  {heroVid.title}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {(dashboard?.last_working_data || []).length > 0 && (
        <div
          id="dashLastWorkingCard"
          className="glass-card bento-card p-3.5 space-y-2.5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-white tracking-tight">Last Working Data</h3>
              <span className="text-[11px] text-slate-600 dark:text-zinc-400">
                Auto-saved recent runs across Video Analyzer, Auto-Captioner, Ratio Converter, AI Voice &amp; QA
              </span>
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
            {dashboard!.last_working_data!.slice(0, 6).map((item) => (
              <div
                key={`${item.category}-${item.id}`}
                className="glass-card-inner px-3 py-2 flex items-center justify-between gap-2 border border-slate-200 dark:border-white/10"
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="flex items-center gap-1.5">
                    <span className="px-1.5 py-0.5 rounded bg-blue-50 border border-blue-200 text-blue-700 dark:bg-teal-500/15 dark:border-teal-400/35 dark:text-teal-300 text-[9px] font-bold uppercase shrink-0">
                      {item.category_label}
                    </span>
                    <span className="font-semibold text-xs text-slate-900 dark:text-white truncate">{item.title}</span>
                  </div>
                  <div className="text-[10.5px] text-slate-600 dark:text-zinc-400 truncate">
                    {item.subtitle || (item.created_at ? item.created_at.slice(0, 16).replace("T", " ") : "Saved")}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    if (item.category === "analyzer") {
                      if (item.payload && Object.keys(item.payload).length) {
                        setAnalysisData(item.payload);
                      }
                      showView("analyzer", "create");
                    } else if (item.category === "caption" || item.category === "convert" || item.category === "voice") {
                      showView("tools", "tools");
                    } else if (item.category === "critic" && item.slug) {
                      void loadSavedProjectBySlug(item.slug, "7");
                    } else if (item.slug) {
                      void loadSavedProjectBySlug(item.slug, "3");
                    } else {
                      showView(item.view || "dashboard");
                    }
                  }}
                  className="px-2.5 py-1 rounded-md bg-blue-600 hover:bg-blue-700 text-white dark:bg-teal-400 dark:hover:bg-teal-300 dark:text-zinc-950 font-bold text-[10.5px] shrink-0"
                >
                  Open →
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {(dashboard?.ypp_alerts || []).length > 0 && (
        <div
          id="dashYppAlertsBanner"
          className="rounded-xl border border-amber-400/45 bg-amber-950/25 px-4 py-3 space-y-2 text-xs"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-bold text-amber-300">
              ⚠ YPP Originality Warnings ({dashboard!.ypp_alerts!.length} advisory — did not block video generation)
            </span>
            <span className="text-[11px] text-zinc-400">Review originality tips in Critic QA if desired</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {dashboard!.ypp_alerts!.slice(0, 4).map((al) => (
              <div
                key={al.slug}
                className="rounded-lg bg-black/30 border border-white/10 p-2.5 flex items-start justify-between gap-2"
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="flex items-center gap-1.5">
                    <span className="font-semibold text-white truncate">{al.title || al.topic}</span>
                    {al.verdict && (
                      <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-amber-500/20 text-amber-300">
                        {al.verdict} {al.readiness_score ?? 0}/100
                      </span>
                    )}
                  </div>
                  {(al.reasons || []).slice(0, 2).map((r, ri) => (
                    <div key={ri} className="text-[10px] text-zinc-300 truncate">
                      • {r}
                    </div>
                  ))}
                </div>
                {al.slug && (
                  <button
                    type="button"
                    onClick={() => void loadSavedProjectBySlug(al.slug, "7")}
                    className="px-2 py-1 rounded bg-amber-400 hover:bg-amber-300 text-zinc-950 font-bold text-[10px] shrink-0"
                  >
                    Review QA →
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Row 2: 4-Card Templates & Latest YouTube OAuth Previews */}
      <div className="glass-card bento-card p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-white tracking-tight">
              {dashTplMode === "youtube" && ytLiveTemplates.length > 0 ? "Latest YouTube Videos (OAuth)" : "Templates"}
            </h3>
            {ytLiveTemplates.length > 0 && (
              <div className="inline-flex rounded-lg border border-white/10 p-0.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => setDashTplMode("youtube")}
                  className={`px-2 py-0.5 rounded-md font-semibold ${
                    dashTplMode === "youtube" ? "subtab-active" : "text-zinc-400 hover:text-white"
                  }`}
                >
                  Latest YouTube ({ytLiveTemplates.length})
                </button>
                <button
                  type="button"
                  onClick={() => setDashTplMode("mix")}
                  className={`px-2 py-0.5 rounded-md font-semibold ${
                    dashTplMode === "mix" ? "subtab-active" : "text-zinc-400 hover:text-white"
                  }`}
                >
                  All Presets
                </button>
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={() => showView("templates", "create")}
            className="text-xs text-teal-300 hover:text-teal-200 font-semibold"
          >
            All Templates →
          </button>
        </div>
        <div id="dashTemplatesGrid" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {pickedTemplates.map((t) => {
            const isSel = selectedTemplate?.id === t.id;
            const cleanName = String(t.name || "").replace(/^Distributed Craft:\s*/i, "");
            const detEng = detectTemplateEngine(t);
            const techBadge = t.created_by_label || t.technology_label || ENGINE_LABELS[detEng] || detEng;
            return (
              <div
                key={t.id}
                className={`glass-card-inner p-3 space-y-2 ${isSel ? "border-teal-400/60" : "border-white/10"}`}
              >
                <div className="flex items-center justify-between gap-1.5">
                  <span className="px-2 py-0.5 rounded-md bg-white/[0.05] border border-white/10 text-[11px] text-teal-300 font-medium truncate">
                    {t.category || "Template"}
                  </span>
                  <span className="text-[11px] text-zinc-400 shrink-0">
                    {t.published_at || "10s"} · {t.aspect_ratio || "16:9"}
                  </span>
                </div>
                <div className="font-semibold text-white text-xs truncate" title={t.name}>
                  {cleanName}
                </div>
                <div className="relative group">
                  {t.thumbnail_url && playingTplId !== t.id ? (
                    <img
                      src={t.thumbnail_url}
                      alt={cleanName}
                      onClick={() => toggle10sPreview(t.id, document.getElementById(`dash-tpl-vid-${t.id}`) as HTMLVideoElement)}
                      className="w-full aspect-video rounded-lg bg-black object-cover border border-white/10 cursor-pointer"
                    />
                  ) : null}
                  <video
                    id={`dash-tpl-vid-${t.id}`}
                    playsInline
                    preload="metadata"
                    poster={t.thumbnail_url || undefined}
                    onTimeUpdate={(e) => {
                      const v = e.currentTarget;
                      const startAt = (v.duration || 24) > 14 ? 3 : 0;
                      const endAt = Math.min(v.duration || 24, startAt + 10);
                      if (v.currentTime >= endAt) v.currentTime = startAt;
                    }}
                    onPause={() => {
                      if (playingTplId === t.id) setPlayingTplId(null);
                    }}
                    className={`w-full aspect-video rounded-lg bg-black object-cover border border-white/10 cursor-pointer ${
                      t.thumbnail_url && playingTplId !== t.id ? "hidden" : ""
                    }`}
                    src={t.demo_url}
                    onClick={(e) => toggle10sPreview(t.id, e.currentTarget)}
                  />
                  <button
                    type="button"
                    onClick={() => toggle10sPreview(t.id, document.getElementById(`dash-tpl-vid-${t.id}`) as HTMLVideoElement)}
                    className="absolute bottom-1.5 right-1.5 px-2 py-0.5 rounded bg-black/85 hover:bg-teal-500/25 border border-teal-400/40 text-[10px] font-semibold text-teal-300 transition"
                  >
                    {playingTplId === t.id ? "⏸ 10s" : t.thumbnail_url ? "▶ Style" : "▶ 10s"}
                  </button>
                </div>
                <div className="flex items-center justify-between gap-2 pt-0.5">
                  <span className="text-[11px] text-zinc-400 font-medium truncate">{techBadge}</span>
                  <button
                    type="button"
                    onClick={() => void applyTemplate(t.id, "studio")}
                    className="px-2.5 py-1 rounded-md bg-teal-400 hover:bg-teal-300 text-zinc-950 font-bold text-[11px] shrink-0"
                  >
                    Use →
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Row 3: Channel Pulse | Critic & Fixer QA Dropzone | Insights & QA */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
        {/* Channel Pulse */}
        <div id="dashChannelPulseCard" className="lg:col-span-4 glass-card bento-card p-4 flex flex-col justify-between space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-white tracking-tight whitespace-nowrap">Channel Pulse</h3>
            <div className="flex items-center gap-1.5">
              <button
                id="btnSyncYoutube"
                type="button"
                disabled={syncingYoutube}
                onClick={() => void syncYoutubeChannel()}
                className="text-[11px] px-2.5 py-0.5 rounded bg-blue-600 hover:bg-blue-700 text-white dark:bg-teal-400 dark:hover:bg-teal-300 dark:text-zinc-950 font-semibold transition"
                title="Sync latest uploads & channel metrics from YouTube"
              >
                {syncingYoutube ? "Syncing..." : "↻ Sync YouTube"}
              </button>
              <button
                type="button"
                onClick={() => showView("settings")}
                className="text-[11px] px-2 py-0.5 rounded bg-white/[0.04] border border-white/[0.08] text-zinc-300 hover:text-white"
              >
                {yt?.connected ? "✓ YT Connected" : "Connect YT / IG"}
              </button>
            </div>
          </div>

          {(yt?.connected || ig?.connected) && (
            <div className="flex items-center gap-1.5 border-b border-white/[0.07] pb-1.5">
              {yt?.connected && (
                <button
                  type="button"
                  onClick={() => setSocialTab("youtube")}
                  className={`px-3 py-1 rounded-lg text-xs font-semibold border transition ${
                    effSocialTab === "youtube"
                      ? "bg-rose-500/20 border-rose-400/50 text-rose-200"
                      : "bg-white/5 border-white/10 text-zinc-400 hover:text-white"
                  }`}
                >
                  ▶ YouTube ({yt.account_name || "Channel"})
                </button>
              )}
              {ig?.connected && (
                <button
                  type="button"
                  onClick={() => setSocialTab("instagram")}
                  className={`px-3 py-1 rounded-lg text-xs font-semibold border transition ${
                    effSocialTab === "instagram"
                      ? "bg-fuchsia-500/20 border-fuchsia-400/50 text-fuchsia-200"
                      : "bg-white/5 border-white/10 text-zinc-400 hover:text-white"
                  }`}
                >
                  Instagram (@{ig.account_name || "Account"})
                </button>
              )}
            </div>
          )}

          {yt?.connected && effSocialTab === "youtube" ? (
            <div className="grid grid-cols-2 gap-2">
              <div className="glass-card-inner p-2.5 flex items-center gap-2">
                <img
                  src={yt.avatar_url || "/static/distributed_craft_logo.png"}
                  alt="Channel"
                  className="w-7 h-7 rounded-full object-cover border border-white/10 shrink-0"
                />
                <div className="min-w-0">
                  <div className="text-[10px] text-zinc-500">Channel</div>
                  <div className="text-xs font-semibold text-white truncate">{yt.account_name || "Connected"}</div>
                </div>
              </div>
              <div className="glass-card-inner p-2.5">
                <div className="text-[10px] text-zinc-500">Views</div>
                <div className="text-base font-bold text-white tabular-nums">{fmtNum(yt.views)}</div>
              </div>
              <div className="glass-card-inner p-2.5">
                <div className="text-[10px] text-zinc-500">Subscribers</div>
                <div className="text-base font-bold text-teal-300 tabular-nums">{fmtNum(yt.subscribers)}</div>
              </div>
              <div className="glass-card-inner p-2.5">
                <div className="text-[10px] text-zinc-500">Videos</div>
                <div className="text-base font-bold text-white tabular-nums">{fmtNum(yt.total_videos)}</div>
              </div>
            </div>
          ) : ig?.connected && effSocialTab === "instagram" ? (
            <div className="grid grid-cols-3 gap-2">
              <div className="glass-card-inner p-2">
                <div className="text-[10px] text-zinc-500">Instagram</div>
                <div className="text-xs font-semibold text-white truncate">@{ig.account_name}</div>
              </div>
              <div className="glass-card-inner p-2">
                <div className="text-[10px] text-zinc-500">Views</div>
                <div className="text-sm font-bold text-white tabular-nums">{fmtNum(ig.views)}</div>
              </div>
              <div className="glass-card-inner p-2">
                <div className="text-[10px] text-zinc-500">Comments</div>
                <div className="text-sm font-bold text-white tabular-nums">{fmtNum(ig.comments)}</div>
              </div>
            </div>
          ) : (
            <div className="text-[11px] text-zinc-500 py-4">Connect YouTube or Instagram in Settings for live metrics.</div>
          )}

          {latestJob && (
            <div className="pt-2 border-t border-white/[0.07] space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <span id="dashActiveRunsTitle" className="text-[10px] font-semibold uppercase tracking-wider text-teal-300">
                  {latestJob.status === "running" || latestJob.status === "queued" ? "Active Pipeline" : "Latest Pipeline"}
                </span>
                <button type="button" onClick={() => showView("jobs")} className="text-[10px] text-zinc-300 hover:text-white">
                  Monitor →
                </button>
              </div>
              <div className="glass-card-inner p-2 flex items-center justify-between gap-2">
                <div className="min-w-0 flex-1">
                  <div className="font-medium text-white text-[11px] truncate">
                    #{latestJob.id} {latestJob.topic}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedJobId(latestJob.id);
                    showView("jobs");
                  }}
                  className="px-2 py-0.5 rounded bg-white/5 hover:bg-white/10 text-zinc-200 text-[10px] shrink-0"
                >
                  View
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Critic & Fixer QA Dropzone */}
        <div className="lg:col-span-4 glass-card bento-card p-4 flex flex-col justify-between space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-white tracking-tight">Critic &amp; Fixer QA Quick-Drop</h3>
            <button
              type="button"
              onClick={() => showView("7", "tools")}
              className="text-xs text-sky-300 hover:underline font-medium shrink-0"
            >
              Workbench →
            </button>
          </div>
          <input
            ref={qaFileRef}
            id="bentoQaFileInput"
            type="file"
            accept="video/mp4"
            className="hidden"
            onChange={(e) => void handleBentoQaUpload(e.target.files?.[0])}
          />
          <div
            id="bentoQaDropzone"
            onClick={() => qaFileRef.current?.click()}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              void handleBentoQaUpload(e.dataTransfer?.files?.[0]);
            }}
            className="flex-1 min-h-[145px] rounded-xl border border-dashed border-white/15 bg-[#07090e] hover:border-teal-400/50 transition cursor-pointer flex flex-col items-center justify-center p-4 text-center space-y-2"
          >
            <div className="w-9 h-9 rounded-lg bg-violet-500/15 border border-violet-400/30 text-violet-300 flex items-center justify-center">
              <Upload className="w-4 h-4" />
            </div>
            <div className="text-xs font-semibold text-zinc-100">Drop MP4 for 4-Level Audit or Rebuild</div>
            <div className="text-[11px] text-zinc-400">Fixes blank frames, VO sync &amp; branding automatically</div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-1.5 text-[11px]">
            <span className="px-2 py-0.5 rounded bg-white/[0.04] border border-white/10 text-zinc-300">-24 dB BGM &amp; SFX</span>
            <span className="px-2 py-0.5 rounded bg-white/[0.04] border border-white/10 text-teal-300">Obsidian Rebuild</span>
            <button
              type="button"
              onClick={() => showView("7", "tools")}
              className="px-2 py-0.5 rounded bg-sky-500/15 border border-sky-400/30 text-sky-300 font-medium"
            >
              + Upload
            </button>
          </div>
        </div>

        {/* Insights & QA */}
        <div className="lg:col-span-4 glass-card bento-card p-4 flex flex-col justify-between space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.07] pb-2">
            <h3 className="text-sm font-semibold text-white tracking-tight">Insights &amp; QA</h3>
            <div className="flex flex-wrap items-center gap-1 text-[11px]">
              {(
                [
                  ["chart", "Momentum"],
                  ["trending", "Trending"],
                  ["qa", "QA Impact"],
                  ["states", "States"],
                ] as const
              ).map(([tabKey, label]) => (
                <button
                  key={tabKey}
                  type="button"
                  onClick={() => setInsightTab(tabKey)}
                  className={`px-2 py-0.5 rounded border text-xs ${
                    insightTab === tabKey
                      ? "subtab-active"
                      : "border-transparent text-zinc-400 hover:text-white"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {insightTab === "chart" && <MomentumChart data={dashboard?.chart_series} />}

          {insightTab === "trending" && (
            <div className="space-y-1.5 max-h-44 overflow-y-auto text-xs">
              {(dashboard?.trending_videos || []).length ? (
                (dashboard?.trending_videos || []).map((tv, i) => (
                  <div key={i} className="glass-card-inner p-2.5 flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-semibold text-white truncate">{tv.title}</div>
                      <div className="text-[10px] text-zinc-400 truncate">
                        {tv.channel || "YouTube"} {tv.views ? `• ${tv.views}` : ""}
                      </div>
                    </div>
                    {tv.url && (
                      <a
                        href={tv.url}
                        target="_blank"
                        rel="noreferrer"
                        className="px-2 py-1 rounded bg-sky-500/15 border border-sky-500/35 text-sky-300 text-[10px] shrink-0"
                      >
                        Watch
                      </a>
                    )}
                  </div>
                ))
              ) : (
                <div className="text-zinc-500 py-6 text-center">No trending videos scanned yet.</div>
              )}
            </div>
          )}

          {insightTab === "qa" && (
            <div className="space-y-2">
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="glass-card-inner p-2.5">
                  <div className="text-[10px] text-zinc-400">Videos Audited</div>
                  <div className="text-lg font-extrabold text-sky-300">{ach.videos_audited}</div>
                </div>
                <div className="glass-card-inner p-2.5">
                  <div className="text-[10px] text-zinc-400">Issues Found</div>
                  <div className="text-lg font-extrabold text-amber-300">{ach.issues_found}</div>
                </div>
                <div className="glass-card-inner p-2.5">
                  <div className="text-[10px] text-zinc-400">Videos Fixed</div>
                  <div className="text-lg font-extrabold text-emerald-300">{ach.videos_fixed}</div>
                </div>
                <div className="glass-card-inner p-2.5">
                  <div className="text-[10px] text-zinc-400">Issues Fixed</div>
                  <div className="text-lg font-extrabold text-teal-300">{ach.issues_fixed_total}</div>
                </div>
              </div>
            </div>
          )}

          {insightTab === "states" && (
            <div className="space-y-1.5 max-h-44 overflow-y-auto text-xs">
              {(dashboard?.project_states || []).length ? (
                (dashboard?.project_states || []).map((ps) => (
                  <div key={ps.slug} className="glass-card-inner p-2.5 flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-semibold text-white truncate">{ps.title}</div>
                      <div className="text-[10px] text-zinc-500 mono truncate">
                        {ps.last_module} • {ps.updated_at}
                      </div>
                    </div>
                    <span className="text-[10px] px-2 py-0.5 rounded border border-white/10 bg-white/5 text-teal-300 shrink-0">
                      {ps.status.replaceAll("_", " ").toUpperCase()}
                    </span>
                  </div>
                ))
              ) : (
                <div className="text-zinc-500 py-6 text-center">No project states yet.</div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
