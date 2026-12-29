import React from "react";
import { Activity, Box, Columns3, Database, Home, LayoutTemplate, Play, Settings, Wrench, X, PanelLeftClose } from "lucide-react";
import { useStudio } from "../../context/StudioContext";
import type { ViewId } from "../../types/studio";

export const PRIMARY_NAV: Array<{ id: ViewId; label: string; icon: React.ReactNode }> = [
  { id: "dashboard", label: "Home", icon: <Home className="w-4 h-4 shrink-0" /> },
  { id: "simple", label: "Instant Video", icon: <Play className="w-4 h-4 shrink-0" /> },
  { id: "create", label: "Studio Pro", icon: <Columns3 className="w-4 h-4 shrink-0" /> },
  { id: "3dvideos", label: "3D Videos", icon: <Box className="w-4 h-4 shrink-0" /> },
  { id: "templates", label: "Templates", icon: <LayoutTemplate className="w-4 h-4 shrink-0" /> },
  { id: "jobs", label: "Pipeline", icon: <Activity className="w-4 h-4 shrink-0" /> },
  { id: "tools", label: "Tools", icon: <Wrench className="w-4 h-4 shrink-0" /> },
  { id: "mydata", label: "Library", icon: <Database className="w-4 h-4 shrink-0" /> },
  { id: "settings", label: "Settings", icon: <Settings className="w-4 h-4 shrink-0" /> },
];

export const Sidebar: React.FC = () => {
  const {
    currentView,
    studioNavOrigin,
    sidebarCollapsed,
    setSidebarCollapsed,
    mobileNavOpen,
    setMobileNavOpen,
    showView,
    jobs,
  } = useStudio();

  const activeJobsCount = jobs.filter((j) => j.status === "running" || j.status === "queued").length;

  const isNavActive = (id: ViewId): boolean => {
    if (id === "create") {
      return (
        ["3", "5", "6", "8", "analyzer", "create"].includes(currentView) ||
        (["1", "7"].includes(currentView) && studioNavOrigin === "create")
      );
    }
    if (id === "tools") {
      return (
        ["tools", "retention", "seo", "thumbs"].includes(currentView) ||
        (["1", "7"].includes(currentView) && studioNavOrigin === "tools")
      );
    }
    if (id === "mydata") {
      return ["mydata", "projects", "activities"].includes(currentView);
    }
    return currentView === id;
  };

  return (
    <>
      {mobileNavOpen && (
        <div
          id="mobileNavBackdrop"
          onClick={() => setMobileNavOpen(false)}
          className="fixed inset-0 z-30 bg-black/70 backdrop-blur-xs lg:hidden"
        />
      )}

      <aside
        id="studioSidebar"
        className={`fixed inset-y-0 left-0 z-40 w-64 shrink-0 bg-white dark:bg-[#0a0c12] border-r border-slate-200 dark:border-white/[0.08] p-4 flex flex-col justify-between gap-4 transform transition-transform duration-200 ${
          mobileNavOpen ? "translate-x-0" : "-translate-x-full"
        } ${sidebarCollapsed ? "lg:hidden" : "lg:static lg:translate-x-0"}`}
      >
        <div className="space-y-6">
          <div className="flex items-center justify-between gap-2 px-1">
            <button
              type="button"
              onClick={() => showView("dashboard")}
              className="flex items-center gap-2.5 text-left"
            >
              <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-blue-600 to-blue-700 dark:bg-[#0c121b] dark:from-[#0c121b] dark:to-[#0c121b] border border-blue-600/20 dark:border-teal-400/35 flex items-center justify-center shadow-sm dark:shadow-[0_0_16px_rgba(102,252,241,0.18)]">
                <svg className="w-4 h-4 hidden dark:block" viewBox="0 0 24 24" fill="none">
                  <path
                    d="M12 2L21 7v10l-9 5-9-5V7l9-5z"
                    stroke="url(#csHexGrad)"
                    strokeWidth="1.9"
                    strokeLinejoin="round"
                  />
                  <path
                    d="M12 2v10l9-5M12 12l-9-5M12 12v10"
                    stroke="url(#csHexGrad)"
                    strokeWidth="1.5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                  <circle cx="12" cy="12" r="2.1" fill="#66fcf1" />
                  <defs>
                    <linearGradient id="csHexGrad" x1="3" y1="2" x2="21" y2="22" gradientUnits="userSpaceOnUse">
                      <stop offset="0%" stopColor="#66fcf1" />
                      <stop offset="55%" stopColor="#8b5cf6" />
                      <stop offset="100%" stopColor="#10b981" />
                    </linearGradient>
                  </defs>
                </svg>
                <svg className="w-5 h-5 dark:hidden" viewBox="0 0 24 24" fill="none">
                  <path
                    d="M12 2.5L20.5 7.3v9.4L12 21.5 3.5 16.7V7.3L12 2.5z"
                    stroke="#ffffff"
                    strokeWidth="2"
                    strokeLinejoin="round"
                  />
                  <path
                    d="M10 8.8l6 3.2-6 3.2V8.8z"
                    fill="#ffffff"
                  />
                </svg>
              </div>
              <div className="leading-tight">
                <h1 className="text-base font-bold tracking-tight text-slate-900 dark:text-white">CraftStudio</h1>
                <span className="text-xs font-medium text-blue-600 dark:text-teal-300/80">AI Video Studio</span>
              </div>
            </button>
            <div className="flex items-center gap-1">
              <button
                id="btnCollapseSidebar"
                type="button"
                onClick={() => setSidebarCollapsed(true)}
                className="hidden lg:inline-flex p-1.5 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-slate-100 dark:text-zinc-400 dark:hover:text-white dark:hover:bg-white/5 transition"
                title="Hide Sidebar"
              >
                <PanelLeftClose className="w-4 h-4" />
              </button>
              <button
                type="button"
                onClick={() => setMobileNavOpen(false)}
                className="lg:hidden p-1.5 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-slate-100 dark:text-zinc-400 dark:hover:text-white dark:hover:bg-white/5"
                aria-label="Close menu"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          <nav id="sidebarNav" className="space-y-1">
            {PRIMARY_NAV.map((item) => {
              const active = isNavActive(item.id);
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => showView(item.id, item.id === "tools" ? "tools" : item.id === "create" ? "create" : undefined)}
                  className={`w-full flex items-center justify-between gap-2.5 px-3.5 py-2.5 rounded-xl border text-left text-sm font-semibold transition ${
                    active
                      ? "nav-btn-active"
                      : "border-transparent text-slate-600 hover:text-slate-900 hover:bg-slate-100/80 dark:text-zinc-400 dark:hover:text-white dark:hover:bg-white/[0.04]"
                  }`}
                >
                  <span className="flex items-center gap-2.5 min-w-0">
                    {item.icon}
                    <span className="truncate">{item.label}</span>
                  </span>
                  {item.id === "jobs" && activeJobsCount > 0 && (
                    <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 border border-amber-300 dark:bg-amber-400/20 dark:text-amber-300 dark:border-amber-400/35 text-xs mono">
                      {activeJobsCount}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>
        </div>

        <div className="pt-3 border-t border-slate-200 dark:border-white/[0.07] px-2 flex items-center justify-between text-xs text-slate-500 dark:text-zinc-500">
          <span>Creator Workspace</span>
          <span className="mono font-semibold text-blue-600 dark:text-teal-400/80">v2.4</span>
        </div>
      </aside>
    </>
  );
};
