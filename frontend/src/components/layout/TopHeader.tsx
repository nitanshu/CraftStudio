import React, { useEffect, useMemo, useRef, useState } from "react";
import { Activity, Bell, Folder, Menu, Moon, PanelLeftOpen, Plus, Search, Square, Sun, Terminal } from "lucide-react";
import { useStudio } from "../../context/StudioContext";
import type { ViewId } from "../../types/studio";
import { PRIMARY_NAV } from "./Sidebar";

const VIEW_TITLES: Record<string, string> = {
  dashboard: "Home",
  jobs: "Pipeline — Autopilot Runs & Monitor",
  simple: "Create Video — Quick Video",
  "3dvideos": "Create Video — 3D Studio",
  templates: "Templates — Styles & Published YouTube",
  analyzer: "Create Video — Video Analyzer",
  projects: "Library — My Projects",
  mydata: "Library — My Data",
  settings: "Settings",
  "1": "Tools — Research & Content Gaps",
  "3": "Create Video — Pro Editor (Script & Prompts)",
  "5": "Create Video — Pro Editor (Voiceover Sync)",
  "6": "Create Video — Pro Editor (Visual Engine & Clips)",
  "7": "Tools — Critic & Prompt Fixer",
  "8": "Create Video — Pro Editor (Publish & Export)",
  tools: "Tools — Media Tools",
  retention: "Tools — Retention Lab",
  seo: "Tools — Title & SEO",
  thumbs: "Tools — Thumbnail Studio",
  activities: "Library — Activity Timeline",
};

const CREATE_HUB_MODS: Array<{ id: ViewId; label: string }> = [
  { id: "simple", label: "Quick Video" },
  { id: "3dvideos", label: "3D Studio" },
  { id: "3", label: "Pro Editor" },
  { id: "analyzer", label: "Video Analyzer" },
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
    theme,
    setTheme,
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
    ["simple", "3dvideos", "3", "5", "6", "8", "analyzer", "create"].includes(currentView) ||
    (["1", "7"].includes(currentView) && studioNavOrigin === "create");

  const inTools =
    ["tools", "retention", "seo", "thumbs"].includes(currentView) ||
    (["1", "7"].includes(currentView) && studioNavOrigin !== "create");

  const inLib = ["projects", "mydata", "activities"].includes(currentView);

  return (
    <>
      <header className="sticky top-0 z-30 border-b border-slate-200 dark:border-white/[0.08] bg-white/95 dark:bg-[#0a0c12]/90 backdrop-blur px-4 sm:px-6 py-3 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0 shrink-0">
          {sidebarCollapsed && (
            <button
              id="btnDesktopSidebarToggle"
              type="button"
              onClick={() => setSidebarCollapsed(false)}
              className="hidden lg:inline-flex p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:text-slate-900 hover:bg-slate-100 dark:border-white/10 dark:text-zinc-300 dark:hover:text-white dark:hover:bg-white/5 shrink-0 transition"
              title="Show Sidebar"
            >
              <PanelLeftOpen className="w-4 h-4" />
            </button>
          )}
          <button
            type="button"
            onClick={() => setMobileNavOpen(true)}
            className="lg:hidden p-2 rounded-lg border border-slate-200 text-slate-600 hover:text-slate-900 hover:bg-slate-100 dark:border-white/10 dark:text-zinc-300 dark:hover:text-white dark:hover:bg-white/5 shrink-0"
            aria-label="Open menu"
          >
            <Menu className="w-4 h-4" />
          </button>
          <h2 id="panelTitle" className="text-base font-bold text-slate-900 dark:text-white truncate max-w-[160px] xl:max-w-[210px]">
            {panelTitle}
          </h2>
          {currentView !== "dashboard" && plan?.slug && !/^persistence_check_/i.test(plan.slug) && (
            <span
              id="activeSlugBadge"
              className="hidden 2xl:inline-block text-xs mono px-2.5 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-slate-600 dark:bg-white/[0.04] dark:border-white/[0.08] dark:text-zinc-400 truncate max-w-[160px]"
            >
              {plan.slug}
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {/* Global Search */}
          <div id="globalSearchWrap" className="relative hidden sm:block">
            <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border border-slate-200 bg-slate-50 focus-within:border-blue-500 focus-within:bg-white dark:border-white/[0.09] dark:bg-[#07080c] dark:focus-within:border-teal-400/50 transition w-36 xl:w-44">
              <Search className="w-4 h-4 text-slate-400 dark:text-zinc-500 shrink-0" />
              <input
                ref={searchRef}
                id="globalSearchInput"
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onFocus={() => setSearchOpen(true)}
                placeholder="Search projects, templates..."
                className="bg-transparent text-sm text-slate-900 placeholder:text-slate-400 dark:text-zinc-100 dark:placeholder:text-zinc-500 w-full focus:outline-none"
              />
              <kbd className="hidden lg:inline-block text-xs mono px-1.5 rounded bg-white text-slate-500 border border-slate-200 dark:bg-white/[0.06] dark:text-zinc-400 dark:border-white/10">
                ⌘K
              </kbd>
            </div>
            {searchOpen && (
              <div
                id="globalSearchResults"
                className="absolute right-0 mt-2 w-80 sm:w-96 rounded-xl bg-white border border-slate-200 shadow-xl dark:bg-[#0d1118] dark:border-white/15 dark:shadow-2xl p-2 space-y-1 max-h-80 overflow-y-auto z-50"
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
                      className="w-full text-left px-3 py-2 rounded-lg hover:bg-slate-100 dark:hover:bg-white/[0.06] flex items-center justify-between gap-2 transition"
                    >
                      <div className="min-w-0">
                        <div className="text-sm font-semibold text-slate-900 dark:text-white truncate">{it.title}</div>
                        <div className="text-xs text-slate-500 dark:text-zinc-400 truncate">{it.sub}</div>
                      </div>
                      <span className="text-xs mono px-2 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-200 dark:bg-teal-500/15 dark:text-teal-300 dark:border-teal-500/25 shrink-0">
                        {it.kind}
                      </span>
                    </button>
                  ))
                ) : (
                  <div className="p-3 text-center text-sm text-slate-500 dark:text-zinc-500">No matches for "{searchQuery}"</div>
                )}
              </div>
            )}
          </div>

          {/* Light / Dark Theme Switcher */}
          <div
            id="themeToggleWrap"
            className="inline-flex items-center rounded-full bg-slate-100 border border-slate-200 dark:bg-white/[0.05] dark:border-white/10 p-0.5 gap-0.5"
            role="group"
            aria-label="Theme mode"
          >
            <button
              id="btnThemeLight"
              type="button"
              onClick={() => setTheme("light")}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold transition ${
                theme === "light"
                  ? "bg-white text-blue-700 shadow-xs border border-slate-200/80"
                  : "text-slate-500 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-white"
              }`}
              title="Light Mode"
            >
              <Sun className="w-3.5 h-3.5" />
              <span className="hidden xl:inline">Light</span>
            </button>
            <button
              id="btnThemeDark"
              type="button"
              onClick={() => setTheme("dark")}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold transition ${
                theme === "dark"
                  ? "bg-zinc-900 text-teal-300 shadow-xs border border-white/15"
                  : "text-slate-500 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-white"
              }`}
              title="Dark Mode"
            >
              <Moon className="w-3.5 h-3.5" />
              <span className="hidden xl:inline">Dark</span>
            </button>
          </div>

          <button
            type="button"
            onClick={() => showView("jobs")}
            className="inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-white/[0.08] dark:bg-white/[0.03] dark:text-zinc-300 dark:hover:text-white dark:hover:bg-white/[0.07] transition"
            title="Hands-free background 8-stage pipeline"
          >
            <Activity className="w-3.5 h-3.5 text-blue-600 dark:text-teal-300" />
            <span className="hidden xl:inline">Auto Pipeline</span>
            {activeJobsCount > 0 && (
              <span
                id="headerJobsBadge"
                className="text-xs px-1.5 rounded-full bg-amber-100 text-amber-800 border border-amber-300 dark:bg-amber-400/20 dark:text-amber-300 dark:border-amber-400/35 mono"
              >
                {activeJobsCount}
              </span>
            )}
          </button>

          <button
            id="btnToggleLogs"
            type="button"
            onClick={() => setAgentLogOpen(!agentLogOpen)}
            className="relative inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-xl border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-white/[0.08] dark:bg-white/[0.03] dark:text-zinc-300 dark:hover:text-white dark:hover:bg-white/[0.07] transition"
          >
            <Terminal className="w-3.5 h-3.5" />
            <span className="hidden md:inline">Logs</span>
            {hasUnreadLogs && <span id="logUnreadDot" className="absolute -top-0.5 -right-0.5 w-2 h-2 rounded-full bg-blue-600 dark:bg-teal-400" />}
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
              className="relative p-2 rounded-xl border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-white/[0.08] dark:bg-white/[0.03] dark:text-zinc-300 dark:hover:text-white dark:hover:bg-white/[0.07] transition"
              title="Notifications"
            >
              <Bell className="w-4 h-4" />
              {unreadNotifs > 0 && (
                <span
                  id="notifBadgeCount"
                  className="absolute -top-1 -right-1 min-w-[16px] h-[16px] px-1 rounded-full bg-blue-600 dark:bg-violet-500 text-white text-[10px] font-bold flex items-center justify-center"
                >
                  {unreadNotifs}
                </span>
              )}
            </button>
            {notifOpen && (
              <div
                id="notifPopover"
                className="absolute right-0 mt-2 w-80 rounded-xl bg-white border border-slate-200 shadow-xl dark:bg-[#0d1118] dark:border-white/15 dark:shadow-2xl p-3 space-y-2 z-50"
              >
                <div className="flex items-center justify-between border-b border-slate-200 dark:border-white/10 pb-2">
                  <span className="text-sm font-bold text-slate-900 dark:text-white">Studio Notifications</span>
                  <button
                    type="button"
                    onClick={() => {
                      setNotifReadCount(notifications.length);
                      localStorage.setItem("craft_notif_read", String(notifications.length));
                    }}
                    className="text-xs text-blue-600 dark:text-teal-300 hover:underline font-semibold"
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
                      className="w-full text-left p-2.5 rounded-lg bg-slate-50 hover:bg-slate-100 border border-slate-200 dark:bg-[#080a0f] dark:hover:bg-white/[0.06] dark:border-white/[0.06] flex items-start gap-2 transition"
                    >
                      <span className={`${n.tone} font-bold text-xs mt-0.5`}>{n.icon}</span>
                      <div className="min-w-0">
                        <div className="font-semibold text-slate-900 dark:text-zinc-100 truncate">{n.title}</div>
                        <div className="text-xs text-slate-500 dark:text-zinc-400 truncate">{n.sub}</div>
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
              className="inline-flex items-center gap-1.5 pl-1.5 pr-3 py-1 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 dark:border-white/[0.09] dark:bg-white/[0.03] dark:hover:bg-white/[0.08] transition"
              title="Workspace User"
            >
              <span
                id="userAvatarBadge"
                className="w-6 h-6 rounded-lg bg-blue-600 text-white dark:bg-gradient-to-br dark:from-teal-400 dark:to-violet-500 dark:text-zinc-950 font-extrabold text-xs flex items-center justify-center uppercase"
              >
                {(token.slice(0, 2) || "DC").toUpperCase()}
              </span>
            <span id="userMenuLabel" className="hidden 2xl:inline text-xs font-semibold text-slate-700 dark:text-zinc-200 max-w-[76px] truncate">
                {token}
              </span>
            </button>
            {userMenuOpen && (
              <div
                id="userMenuPopover"
                className="absolute right-0 mt-2 w-72 rounded-xl bg-white border border-slate-200 shadow-xl dark:bg-[#0d1118] dark:border-white/15 dark:shadow-2xl p-3 space-y-2.5 z-50 text-xs"
              >
                <div className="border-b border-slate-200 dark:border-white/10 pb-2">
                  <div className="text-xs uppercase tracking-wider text-slate-500 dark:text-zinc-500 font-semibold">
                    Active Workspace Profile
                  </div>
                  <div id="userMenuActiveToken" className="font-bold text-blue-700 dark:text-teal-300 mono mt-0.5 truncate">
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
                    className="flex-1 px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-300 text-xs text-slate-900 dark:bg-[#07080c] dark:border-white/10 dark:text-zinc-100 mono focus:outline-none focus:border-blue-600 dark:focus:border-teal-400"
                  />
                  <button
                    type="button"
                    onClick={async () => {
                      await switchWorkspaceToken(tokenInput);
                      setUserMenuOpen(false);
                    }}
                    className="px-3 py-1.5 rounded-lg bg-blue-600 text-white hover:bg-blue-700 dark:bg-teal-400 dark:text-zinc-950 font-bold text-xs dark:hover:bg-teal-300"
                  >
                    Switch
                  </button>
                </div>
                <div className="grid grid-cols-2 gap-1.5 pt-1 border-t border-slate-200 dark:border-white/10">
                  <button
                    type="button"
                    onClick={() => {
                      setUserMenuOpen(false);
                      showView("mydata");
                    }}
                    className="px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-800 dark:bg-white/5 dark:hover:bg-white/10 dark:text-zinc-200 text-left font-medium"
                  >
                    My Data
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setUserMenuOpen(false);
                      showView("settings");
                    }}
                    className="px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-800 dark:bg-white/5 dark:hover:bg-white/10 dark:text-zinc-200 text-left font-medium"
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
            className="hidden xl:inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-slate-700 hover:border-blue-500 dark:border-white/[0.08] dark:bg-white/[0.03] dark:text-zinc-300 dark:hover:text-white dark:hover:border-teal-400/40 transition max-w-[140px]"
            title="Active Series Project (Click to manage My Projects & Defaults)"
          >
            <Folder className="w-3.5 h-3.5 text-blue-600 dark:text-teal-300 shrink-0" />
            <span id="activeSeriesProjectLabel" className="truncate">
              {activeSeriesProject ? activeSeriesProject.name : "No Series"}
            </span>
          </button>

          <button
            id="btnCreateProjectHeader"
            type="button"
            onClick={openCreateProjectModal}
            className="inline-flex items-center gap-1 text-xs px-3 py-2 rounded-xl border border-blue-200 bg-blue-50 text-blue-700 hover:bg-blue-100 dark:border-teal-400/35 dark:bg-teal-500/10 dark:text-teal-200 dark:hover:bg-teal-500/20 font-semibold transition"
          >
            <span>+ Create Project</span>
          </button>

          <button
            type="button"
            onClick={() => openCreateModal("choose")}
            className="inline-flex items-center gap-1.5 text-xs px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white dark:bg-gradient-to-r dark:from-[#66fcf1] dark:via-[#2dd4bf] dark:to-[#8b5cf6] dark:text-zinc-950 font-bold hover:opacity-95 transition shadow-sm dark:shadow-[0_0_18px_rgba(102,252,241,0.22)]"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>New Video</span>
          </button>
        </div>
      </header>

      {inCreate && (
        <div
          id="createHubSubNav"
          className="border-b border-slate-200 bg-white dark:border-white/[0.08] dark:bg-[#0d0d11] px-4 sm:px-6 py-2.5 flex flex-wrap items-center gap-2 text-sm"
        >
          <span className="text-xs uppercase tracking-wider font-bold text-slate-500 dark:text-zinc-500 mr-1">Create Video:</span>
          {CREATE_HUB_MODS.map((c) => {
            const active =
              (c.id === "3" &&
                (["3", "5", "6", "8", "create"].includes(currentView) ||
                  (["1", "7"].includes(currentView) && studioNavOrigin === "create"))) ||
              c.id === currentView;
            return (
              <button
                key={c.id}
                type="button"
                onClick={() => showView(c.id, "create")}
                className={`px-3.5 py-1.5 rounded-lg border transition text-xs font-semibold ${
                  active
                    ? "subtab-active"
                    : "border-transparent text-slate-600 hover:text-slate-900 hover:bg-slate-100 dark:text-zinc-400 dark:hover:text-white dark:hover:bg-white/[0.04]"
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
            className="ml-auto px-3.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white dark:bg-teal-400 dark:hover:bg-teal-300 dark:text-zinc-950 font-bold text-xs transition shrink-0"
          >
            + Start New Video
          </button>
        </div>
      )}

      {inTools && (
        <div
          id="creatorToolsSubNav"
          className="border-b border-slate-200 bg-white dark:border-white/[0.08] dark:bg-[#0d0d11] px-4 sm:px-6 py-2.5 flex flex-wrap items-center gap-2 text-sm"
        >
          <span className="text-xs uppercase tracking-wider font-bold text-slate-500 dark:text-zinc-500 mr-1">Tools:</span>
          {TOOL_MODS.map((t) => {
            const active = t.id === currentView;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => showView(t.id, "tools")}
                className={`px-3.5 py-1.5 rounded-lg border transition text-xs font-semibold ${
                  active
                    ? "subtab-active"
                    : "border-transparent text-slate-600 hover:text-slate-900 hover:bg-slate-100 dark:text-zinc-400 dark:hover:text-white dark:hover:bg-white/[0.04]"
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
          className="border-b border-slate-200 bg-white dark:border-white/[0.08] dark:bg-[#0d0d11] px-4 sm:px-6 py-2.5 flex flex-wrap items-center gap-2 text-sm"
        >
          <span className="text-xs uppercase tracking-wider font-bold text-slate-500 dark:text-zinc-500 mr-1">Library:</span>
          {LIBRARY_HUB_MODS.map((l) => {
            const active = l.id === currentView;
            return (
              <button
                key={l.id}
                type="button"
                onClick={() => showView(l.id)}
                className={`px-3.5 py-1.5 rounded-lg border transition text-xs font-semibold ${
                  active
                    ? "subtab-active"
                    : "border-transparent text-slate-600 hover:text-slate-900 hover:bg-slate-100 dark:text-zinc-400 dark:hover:text-white dark:hover:bg-white/[0.04]"
                }`}
              >
                {l.label}
              </button>
            );
          })}
        </div>
      )}

      {busyTask.active && (
        <div id="globalTaskBanner" className="border-b border-blue-200 bg-blue-50 dark:border-teal-500/35 dark:bg-teal-950/35 px-5 py-2.5 space-y-1.5">
          <div className="flex items-center justify-between gap-3 text-xs">
            <div className="flex items-center gap-2.5 font-semibold text-blue-800 dark:text-teal-200 min-w-0">
              <svg className="w-4 h-4 animate-spin text-blue-600 dark:text-teal-300 shrink-0" viewBox="0 0 24 24" fill="none">
                <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" strokeOpacity="0.25" />
                <path d="M22 12a10 10 0 0 1-10 10" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
              </svg>
              <span id="globalTaskMsg" className="truncate">
                {busyTask.label}
              </span>
            </div>
            <div className="flex items-center gap-2.5 shrink-0">
              <span id="globalTaskTimer" className="mono text-xs text-blue-700 dark:text-teal-300 font-semibold">
                {busyTask.pct}% • {busyTask.remainingLabel}
              </span>
              <button
                id="btnStopGlobalTask"
                type="button"
                onClick={() => void stopActiveStudioTask()}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-rose-100 hover:bg-rose-200 border border-rose-300 text-rose-800 dark:bg-rose-500/20 dark:hover:bg-rose-500/35 dark:border-rose-400/50 dark:text-rose-200 font-bold text-xs transition"
              >
                <Square className="w-3 h-3 fill-current" /> Stop
              </button>
            </div>
          </div>
          <div className="w-full h-1.5 rounded-full bg-blue-200 dark:bg-black/50 overflow-hidden">
            <div
              id="globalTaskProgressBar"
              className="h-full rounded-full bg-blue-600 dark:bg-gradient-to-r dark:from-teal-400 dark:via-sky-400 dark:to-emerald-400 transition-all duration-300"
              style={{ width: `${busyTask.pct}%` }}
            />
          </div>
        </div>
      )}
    </>
  );
};
