import React, { useEffect, useMemo, useRef, useState } from "react";
import { Activity, Bell, Folder, Menu, PanelLeftOpen, Plus, Search, Square, Terminal } from "lucide-react";
import { useStudio } from "../../context/StudioContext";
import type { ViewId } from "../../types/studio";
import { PRIMARY_NAV } from "./Sidebar";

const VIEW_TITLES: Record<string, string> = {
  dashboard: "Home",
  jobs: "Pipeline — Automated Creation",
  templates: "Studio Pro — Video Templates",
  simple: "Instant Video",
  analyzer: "Studio Pro — Video Analyzer",
  projects: "Library — My Projects",
  mydata: "Library — My Data",
  settings: "Settings",
  "1": "Tools — Research & Content Gaps",
  "3": "Studio Pro — Script & Prompts",
  "5": "Studio Pro — Voiceover Sync",
  "6": "Studio Pro — Render Studio",
  "7": "Tools — Critic & Prompt Fixer",
  "8": "Tools — Publish & Export Pack",
  tools: "Tools — Media Tools",
  retention: "Tools — Retention Lab",
  seo: "Tools — Title & SEO",
  thumbs: "Tools — Thumbnail Studio",
  activities: "Library — Activity Timeline",
};

const CREATE_HUB_MODS: Array<{ id: ViewId; label: string }> = [
  { id: "3", label: "Studio Pro" },
  { id: "analyzer", label: "Video Analyzer" },
  { id: "templates", label: "Templates" },
];

const TOOL_MODS: Array<{ id: ViewId; label: string }> = [
  { id: "1", label: "Research & Content Gaps" },
  { id: "7", label: "Critic & Prompt Fixer" },
  { id: "tools", label: "Media Tools" },
  { id: "retention", label: "Retention Lab" },
  { id: "seo", label: "Title & SEO" },
  { id: "thumbs", label: "Thumbnails (3×)" },
];

const LIBRARY_HUB_MODS: Array<{ id: ViewId; label: string }> = [
  { id: "projects", label: "My Projects" },
  { id: "mydata", label: "All Projects & Vault" },
  { id: "activities", label: "Activity Timeline" },
];

export const TopHeader: React.FC = () => {
  const {
    currentView,
    studioNavOrigin,
    sidebarCollapsed,
    setSidebarCollapsed,
    setMobileNavOpen,
    plan,
    token,
    switchWorkspaceToken,
    showView,
    jobs,
    templates,
    dashboard,
    applyTemplate,
    loadSavedProjectBySlug,
    activeSeriesProject,
    openCreateProjectModal,
    openCreateModal,
    agentLogOpen,
    setAgentLogOpen,
    hasUnreadLogs,
    busyTask,
    stopActiveStudioTask,
    startFreshStudioVideo,
  } = useStudio();

  const [searchQuery, setSearchQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [tokenInput, setTokenInput] = useState(token);
  const [notifReadCount, setNotifReadCount] = useState<number>(() =>
    Number(localStorage.getItem("craft_notif_read") || "0")
  );
  const searchRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setTokenInput(token);
  }, [token]);

  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === "k") {
        ev.preventDefault();
        searchRef.current?.focus();
        setSearchOpen(true);
      } else if (ev.key === "Escape") {
        setSearchOpen(false);
        setNotifOpen(false);
        setUserMenuOpen(false);
      }
    };
    const onClick = (ev: MouseEvent) => {
      const target = ev.target as HTMLElement;
      if (!target.closest("#globalSearchWrap")) setSearchOpen(false);
      if (!target.closest("#notifMenuWrap")) setNotifOpen(false);
      if (!target.closest("#userMenuWrap")) setUserMenuOpen(false);
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("click", onClick);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("click", onClick);
    };
  }, []);

  const activeJobsCount = jobs.filter((j) => j.status === "running" || j.status === "queued").length;

  const panelTitle =
    currentView === "1" && studioNavOrigin === "create"
      ? "Studio Pro — Research & Gaps"
      : VIEW_TITLES[currentView] || "CraftStudio";

  const notifications = useMemo(() => {
    const list: Array<{ icon: string; tone: string; title: string; sub: string; view: ViewId }> = [];
    (dashboard?.achievements?.recent_fixes || []).slice(0, 3).forEach((fx) => {
      list.push({
        icon: "✓",
        tone: "text-emerald-300",
        title: `QA Fixed: ${fx.title}`,
        sub: `${fx.issues_count} issue(s) resolved`,
        view: "7",
      });
    });
    (dashboard?.live_videos || []).slice(0, 2).forEach((lv) => {
      list.push({
        icon: "●",
        tone: "text-rose-300",
        title: `Live: ${lv.title}`,
        sub: lv.updated_at || "Published",
        view: "mydata",
      });
    });
    jobs
      .filter((j) => j.status === "completed" || j.status === "running")
      .slice(0, 2)
      .forEach((j) => {
        list.push({
          icon: "⚡",
          tone: "text-teal-300",
          title: `Pipeline #${j.id}: ${j.topic}`,
          sub: String(j.status).toUpperCase(),
          view: "jobs",
        });
      });
    if (!list.length) {
      list.push({
        icon: "✦",
        tone: "text-teal-300",
        title: "CraftStudio Workspace Ready",
        sub: "Create from a prompt or clone any video via Analyzer",
        view: "dashboard",
      });
    }
    return list;
  }, [dashboard, jobs]);

  const unreadNotifs = Math.max(0, notifications.length - notifReadCount);

  const searchHits = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const hits: Array<{ kind: string; title: string; sub: string; act: () => void }> = [];
    [...PRIMARY_NAV, { id: "jobs" as ViewId, label: "Automated Pipeline" }].forEach((v) => {
      if (!q || v.label.toLowerCase().includes(q)) {
        hits.push({ kind: "View", title: v.label, sub: "Navigate", act: () => showView(v.id) });
      }
    });
    templates.forEach((t) => {
      if (!q || `${t.name} ${t.category} ${t.engine}`.toLowerCase().includes(q)) {
        hits.push({
          kind: "Template",
          title: t.name,
          sub: `${t.category} • ${t.engine} • ${t.aspect_ratio}`,
          act: () => void applyTemplate(t.id, "studio"),
        });
      }
    });
    (dashboard?.recent_topics || []).forEach((t) => {
      if (!q || `${t.topic} ${t.slug}`.toLowerCase().includes(q)) {
        hits.push({
          kind: "Project",
          title: t.topic,
          sub: `${t.scene_count} scenes`,
          act: () => void loadSavedProjectBySlug(t.slug, "3"),
        });
      }
    });
    return hits.slice(0, 8);
  }, [applyTemplate, dashboard?.recent_topics, loadSavedProjectBySlug, searchQuery, showView, templates]);

  const inCreate =
    ["3", "5", "6", "8", "analyzer", "templates"].includes(currentView) ||
    (["1", "7"].includes(currentView) && studioNavOrigin === "create");

  const inTools =
    ["tools", "retention", "seo", "thumbs"].includes(currentView) ||
    (["1", "7"].includes(currentView) && studioNavOrigin !== "create");

  const inLib = ["projects", "mydata", "activities"].includes(currentView);

  return (
    <>
      <header className="sticky top-0 z-30 border-b border-white/[0.08] bg-[#0a0c12]/90 backdrop-blur px-4 sm:px-6 py-2.5 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          {sidebarCollapsed && (
            <button
              id="btnDesktopSidebarToggle"
              type="button"
              onClick={() => setSidebarCollapsed(false)}
              className="hidden lg:inline-flex p-1.5 rounded-lg border border-white/10 text-zinc-300 hover:text-white hover:bg-white/5 shrink-0 transition"
              title="Show Sidebar"
            >
              <PanelLeftOpen className="w-4 h-4" />
            </button>
          )}
          <button
            type="button"
            onClick={() => setMobileNavOpen(true)}
            className="lg:hidden p-2 rounded-lg border border-white/10 text-zinc-300 hover:text-white hover:bg-white/5 shrink-0"
            aria-label="Open menu"
          >
            <Menu className="w-4 h-4" />
          </button>
          <h2 id="panelTitle" className="text-sm sm:text-base font-semibold text-white truncate">
            {panelTitle}
          </h2>
          <span
            id="activeSlugBadge"
            className="hidden md:inline-block text-[11px] mono px-2.5 py-0.5 rounded-full bg-white/[0.04] border border-white/[0.08] text-zinc-400 truncate max-w-[180px]"
          >
            {plan?.slug || "No active project"}
          </span>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {/* Global Search */}
          <div id="globalSearchWrap" className="relative hidden sm:block">
            <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-white/[0.09] bg-[#07080c] focus-within:border-teal-400/50 transition w-44 md:w-60">
              <Search className="w-3.5 h-3.5 text-zinc-500 shrink-0" />
              <input
                ref={searchRef}
                id="globalSearchInput"
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onFocus={() => setSearchOpen(true)}
                placeholder="Search projects, templates..."
                className="bg-transparent text-xs text-zinc-100 placeholder:text-zinc-500 w-full focus:outline-none"
              />
              <kbd className="hidden lg:inline-block text-[10px] mono px-1.5 rounded bg-white/[0.06] text-zinc-400 border border-white/10">
                ⌘K
              </kbd>
            </div>
            {searchOpen && (
              <div
                id="globalSearchResults"
                className="absolute right-0 mt-2 w-80 sm:w-96 rounded-xl bg-[#0d1118] border border-white/15 shadow-2xl p-2 space-y-1 max-h-80 overflow-y-auto z-50"
              >
                {searchHits.length ? (
                  searchHits.map((it, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => {
                        it.act();
                        setSearchOpen(false);
                      }}
                      className="w-full text-left px-2.5 py-2 rounded-lg hover:bg-white/[0.06] flex items-center justify-between gap-2 transition"
                    >
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-white truncate">{it.title}</div>
                        <div className="text-[10px] text-zinc-400 truncate">{it.sub}</div>
                      </div>
                      <span className="text-[9px] mono px-1.5 py-0.5 rounded bg-teal-500/15 text-teal-300 border border-teal-500/25 shrink-0">
                        {it.kind}
                      </span>
                    </button>
                  ))
                ) : (
                  <div className="p-3 text-center text-xs text-zinc-500">No matches for "{searchQuery}"</div>
                )}
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={() => showView("jobs")}
            className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg border border-white/[0.08] bg-white/[0.03] text-zinc-300 hover:text-white hover:bg-white/[0.07] transition"
            title="Hands-free background 8-stage pipeline"
          >
            <Activity className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Auto Pipeline</span>
            {activeJobsCount > 0 && (
              <span
                id="headerJobsBadge"
                className="text-[10px] px-1.5 rounded-full bg-amber-400/20 text-amber-300 border border-amber-400/35 mono"
              >
                {activeJobsCount}
              </span>
            )}
          </button>

          <button
            id="btnToggleLogs"
            type="button"
            onClick={() => setAgentLogOpen(!agentLogOpen)}
            className="relative inline-flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg border border-white/[0.08] bg-white/[0.03] text-zinc-300 hover:text-white hover:bg-white/[0.07] transition"
          >
            <Terminal className="w-3.5 h-3.5" />
            <span className="hidden md:inline">Logs</span>
            {hasUnreadLogs && <span id="logUnreadDot" className="absolute -top-0.5 -right-0.5 w-2 h-2 rounded-full bg-teal-400" />}
          </button>

          {/* Notification Bell */}
          <div id="notifMenuWrap" className="relative">
            <button
              id="btnNotifications"
              type="button"
              onClick={() => {
                const next = !notifOpen;
                setNotifOpen(next);
                setUserMenuOpen(false);
                if (next) {
                  setNotifReadCount(notifications.length);
                  localStorage.setItem("craft_notif_read", String(notifications.length));
                }
              }}
              className="relative p-1.5 rounded-lg border border-white/[0.08] bg-white/[0.03] text-zinc-300 hover:text-white hover:bg-white/[0.07] transition"
              title="Notifications"
            >
              <Bell className="w-4 h-4" />
              {unreadNotifs > 0 && (
                <span
                  id="notifBadgeCount"
                  className="absolute -top-1 -right-1 min-w-[15px] h-[15px] px-1 rounded-full bg-violet-500 text-white text-[9px] font-bold flex items-center justify-center"
                >
                  {unreadNotifs}
                </span>
              )}
            </button>
            {notifOpen && (
              <div
                id="notifPopover"
                className="absolute right-0 mt-2 w-80 rounded-xl bg-[#0d1118] border border-white/15 shadow-2xl p-3 space-y-2 z-50"
              >
                <div className="flex items-center justify-between border-b border-white/10 pb-2">
                  <span className="text-xs font-bold text-white">Studio Notifications</span>
                  <button
                    type="button"
                    onClick={() => {
                      setNotifReadCount(notifications.length);
                      localStorage.setItem("craft_notif_read", String(notifications.length));
                    }}
                    className="text-[10px] text-teal-300 hover:underline"
                  >
                    Mark read
                  </button>
                </div>
                <div id="notifList" className="space-y-1.5 max-h-64 overflow-y-auto text-xs">
                  {notifications.map((n, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => {
                        setNotifOpen(false);
                        showView(n.view);
                      }}
                      className="w-full text-left p-2 rounded-lg bg-[#080a0f] hover:bg-white/[0.06] border border-white/[0.06] flex items-start gap-2 transition"
                    >
                      <span className={`${n.tone} font-bold text-xs mt-0.5`}>{n.icon}</span>
                      <div className="min-w-0">
                        <div className="font-semibold text-zinc-100 truncate">{n.title}</div>
                        <div className="text-[10px] text-zinc-400 truncate">{n.sub}</div>
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* User Switcher */}
          <div id="userMenuWrap" className="relative">
            <button
              id="btnUserMenu"
              type="button"
              onClick={() => {
                setUserMenuOpen(!userMenuOpen);
                setNotifOpen(false);
              }}
              className="inline-flex items-center gap-1.5 pl-1.5 pr-2.5 py-1 rounded-lg border border-white/[0.09] bg-white/[0.03] hover:bg-white/[0.08] transition"
              title="Workspace User"
            >
              <span
                id="userAvatarBadge"
                className="w-6 h-6 rounded-md bg-gradient-to-br from-teal-400 to-violet-500 text-zinc-950 font-extrabold text-[10px] flex items-center justify-center uppercase"
              >
                {(token.slice(0, 2) || "DC").toUpperCase()}
              </span>
              <span id="userMenuLabel" className="hidden md:inline text-xs font-medium text-zinc-200 max-w-[84px] truncate">
                {token}
              </span>
            </button>
            {userMenuOpen && (
              <div
                id="userMenuPopover"
                className="absolute right-0 mt-2 w-72 rounded-xl bg-[#0d1118] border border-white/15 shadow-2xl p-3 space-y-2.5 z-50 text-xs"
              >
                <div className="border-b border-white/10 pb-2">
                  <div className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">
                    Active Workspace Profile
                  </div>
                  <div id="userMenuActiveToken" className="font-bold text-teal-300 mono mt-0.5 truncate">
                    {token}
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  <input
                    id="headerUserTokenInput"
                    type="text"
                    value={tokenInput}
                    onChange={(e) => setTokenInput(e.target.value)}
                    placeholder="Switch token (e.g. dc_nitanshu)"
                    className="flex-1 px-2.5 py-1.5 rounded-lg bg-[#07080c] border border-white/10 text-xs text-zinc-100 mono focus:outline-none focus:border-teal-400"
                  />
                  <button
                    type="button"
                    onClick={async () => {
                      await switchWorkspaceToken(tokenInput);
                      setUserMenuOpen(false);
                    }}
                    className="px-2.5 py-1.5 rounded-lg bg-teal-400 text-zinc-950 font-bold text-[11px] hover:bg-teal-300"
                  >
                    Switch
                  </button>
                </div>
                <div className="grid grid-cols-2 gap-1.5 pt-1 border-t border-white/10">
                  <button
                    type="button"
                    onClick={() => {
                      setUserMenuOpen(false);
                      showView("mydata");
                    }}
                    className="px-2.5 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-zinc-200 text-left"
                  >
                    My Data
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setUserMenuOpen(false);
                      showView("settings");
                    }}
                    className="px-2.5 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-zinc-200 text-left"
                  >
                    Settings
                  </button>
                </div>
              </div>
            )}
          </div>

          <button
            id="btnActiveSeriesProject"
            type="button"
            onClick={() => showView("projects")}
            className="hidden lg:inline-flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg border border-white/[0.08] bg-white/[0.03] text-zinc-300 hover:text-white hover:border-teal-400/40 transition max-w-[190px]"
            title="Active Series Project (Click to manage My Projects & Defaults)"
          >
            <Folder className="w-3.5 h-3.5 text-teal-300 shrink-0" />
            <span id="activeSeriesProjectLabel" className="truncate">
              {activeSeriesProject ? activeSeriesProject.name : "No Series"}
            </span>
          </button>

          <button
            id="btnCreateProjectHeader"
            type="button"
            onClick={openCreateProjectModal}
            className="inline-flex items-center gap-1 text-xs px-3 py-2 rounded-lg border border-teal-400/35 bg-teal-500/10 text-teal-200 hover:bg-teal-500/20 font-semibold transition"
          >
            <span>+ Create Project</span>
          </button>

          <button
            type="button"
            onClick={() => openCreateModal("choose")}
            className="inline-flex items-center gap-1.5 text-xs px-3.5 py-2 rounded-lg bg-gradient-to-r from-[#66fcf1] via-[#2dd4bf] to-[#8b5cf6] text-zinc-950 font-bold hover:opacity-95 transition shadow-[0_0_18px_rgba(102,252,241,0.22)]"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>New Video</span>
          </button>
        </div>
      </header>

      {inCreate && (
        <div
          id="createHubSubNav"
          className="border-b border-white/[0.08] bg-[#0d0d11] px-4 sm:px-6 py-2 flex flex-wrap items-center gap-1.5 text-xs"
        >
          <span className="text-[10px] uppercase tracking-wider font-bold text-zinc-500 mr-1">Studio Pro:</span>
          {CREATE_HUB_MODS.map((c) => {
            const active =
              (c.id === "3" &&
                (["3", "5", "6", "8"].includes(currentView) ||
                  (["1", "7"].includes(currentView) && studioNavOrigin === "create"))) ||
              c.id === currentView;
            return (
              <button
                key={c.id}
                type="button"
                onClick={() => showView(c.id, "create")}
                className={`px-3 py-1.5 rounded-lg border transition ${
                  active
                    ? "subtab-active font-medium text-teal-300 border-teal-400/35"
                    : "border-transparent text-zinc-400 hover:text-white hover:bg-white/[0.04]"
                }`}
              >
                {c.label}
              </button>
            );
          })}
          <button
            id="btnStartNewVideoCreate"
            type="button"
            onClick={() => startFreshStudioVideo()}
            className="ml-auto px-3 py-1.5 rounded-lg bg-teal-400 hover:bg-teal-300 text-zinc-950 font-extrabold text-[11px] transition shrink-0"
          >
            + Start New Video
          </button>
        </div>
      )}

      {inTools && (
        <div
          id="creatorToolsSubNav"
          className="border-b border-white/[0.08] bg-[#0d0d11] px-4 sm:px-6 py-2 flex flex-wrap items-center gap-1.5 text-xs"
        >
          <span className="text-[10px] uppercase tracking-wider font-bold text-zinc-500 mr-1">Tools:</span>
          {TOOL_MODS.map((t) => {
            const active = t.id === currentView;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => showView(t.id, "tools")}
                className={`px-3 py-1.5 rounded-lg border transition ${
                  active
                    ? "subtab-active font-medium"
                    : "border-transparent text-zinc-400 hover:text-white hover:bg-white/[0.04]"
                }`}
              >
                {t.label}
              </button>
            );
          })}
        </div>
      )}

      {inLib && (
        <div
          id="libraryHubSubNav"
          className="border-b border-white/[0.08] bg-[#0d0d11] px-4 sm:px-6 py-2 flex flex-wrap items-center gap-1.5 text-xs"
        >
          <span className="text-[10px] uppercase tracking-wider font-bold text-zinc-500 mr-1">Library:</span>
          {LIBRARY_HUB_MODS.map((l) => {
            const active = l.id === currentView;
            return (
              <button
                key={l.id}
                type="button"
                onClick={() => showView(l.id)}
                className={`px-3 py-1.5 rounded-lg border transition ${
                  active
                    ? "subtab-active font-medium"
                    : "border-transparent text-zinc-400 hover:text-white hover:bg-white/[0.04]"
                }`}
              >
                {l.label}
              </button>
            );
          })}
        </div>
      )}

      {busyTask.active && (
        <div id="globalTaskBanner" className="border-b border-teal-500/35 bg-teal-950/35 px-5 py-2.5 space-y-1.5">
          <div className="flex items-center justify-between gap-3 text-xs">
            <div className="flex items-center gap-2.5 font-semibold text-teal-200 min-w-0">
              <svg className="w-4 h-4 animate-spin text-teal-300 shrink-0" viewBox="0 0 24 24" fill="none">
                <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" strokeOpacity="0.25" />
                <path d="M22 12a10 10 0 0 1-10 10" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
              </svg>
              <span id="globalTaskMsg" className="truncate">
                {busyTask.label}
              </span>
            </div>
            <div className="flex items-center gap-2.5 shrink-0">
              <span id="globalTaskTimer" className="mono text-[11px] text-teal-300">
                {busyTask.pct}% • {busyTask.remainingLabel}
              </span>
              <button
                id="btnStopGlobalTask"
                type="button"
                onClick={() => void stopActiveStudioTask()}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-rose-500/20 hover:bg-rose-500/35 border border-rose-400/50 text-rose-200 font-bold text-[11px] transition"
              >
                <Square className="w-3 h-3 fill-current" /> Stop
              </button>
            </div>
          </div>
          <div className="w-full h-1.5 rounded-full bg-black/50 overflow-hidden">
            <div
              id="globalTaskProgressBar"
              className="h-full rounded-full bg-gradient-to-r from-teal-400 via-sky-400 to-emerald-400 transition-all duration-300"
              style={{ width: `${busyTask.pct}%` }}
            />
          </div>
        </div>
      )}
    </>
  );
};
