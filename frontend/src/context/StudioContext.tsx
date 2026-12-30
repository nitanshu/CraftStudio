import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { apiDelete, apiGet, apiPost, getToken, isCancelError, setStoredToken } from "../api/client";
import type {
  AutomationJob,
  ChannelProject,
  ClipItem,
  CreatorAngle,
  DashboardResponse,
  EngineRenderItem,
  ModalConfig,
  ProjectSnapshot,
  RecommendResponse,
  SavedProjectSummary,
  ScriptPlan,
  StudioNavOrigin,
  TemplateItem,
  TemplateRecommendation,
  ToastMessage,
  ViewId,
  VoiceSegment,
  YppGateResult,
} from "../types/studio";
import { detectTemplateEngine, extractTemplateTopic } from "../utils/format";

export interface BusyTaskState {
  active: boolean;
  label: string;
  pct: number;
  remainingLabel: string;
  stopBtnId?: string;
}

export interface StepErrorEntry {
  actionName: string;
  message: string;
  retryFn?: (() => void) | null;
}

export interface RenderConfirmState {
  open: boolean;
  mode: "clips" | "stitch" | "compare";
  onConfirm?: () => void;
}

export interface AnalyzerHandoff {
  url?: string;
  file?: File | null;
  autoStart?: boolean;
}

export interface RatioConverterHandoff {
  templateId?: string;
  title: string;
  sourceUrl?: string;
  sourceSlug?: string;
  youtubeUrl?: string;
  thumbnailUrl?: string;
  currentAr: string;
  targetAr: string;
  engine?: string;
  voice?: string;
  topic?: string;
}

export interface SimpleDraftPayload {
  topic?: string;
  angle?: string;
  content?: string;
  engine?: string;
  style_id?: string;
  theme?: string;
  aspectRatio?: string;
  voice?: string;
  script_md?: string;
  scenes_js?: string;
  useEdited?: boolean;
  runIdToPoll?: string;
  autoPreview?: boolean;
}

export interface StudioContextValue {
  theme: "light" | "dark";
  setTheme: (t: "light" | "dark") => void;
  toggleTheme: () => void;
  currentView: ViewId;
  studioNavOrigin: StudioNavOrigin;
  sidebarCollapsed: boolean;
  mobileNavOpen: boolean;
  agentLogOpen: boolean;
  agentLogs: string[];
  hasUnreadLogs: boolean;
  toasts: ToastMessage[];
  busyTask: BusyTaskState;
  setBusyTask: React.Dispatch<React.SetStateAction<BusyTaskState>>;
  token: string;

  // Navigation & shell
  showView: (id: ViewId | string, origin?: StudioNavOrigin) => void;
  setSidebarCollapsed: (v: boolean) => void;
  setMobileNavOpen: (v: boolean) => void;
  setAgentLogOpen: (v: boolean) => void;
  clearAgentLogs: () => void;
  log: (msg: string) => void;
  showToast: (message: string, type?: ToastMessage["type"]) => void;
  dismissToast: (id: string) => void;
  switchWorkspaceToken: (newToken: string) => Promise<void>;

  // Modals
  appModal: (ModalConfig & { open: boolean }) | null;
  resolveAppModal: (confirmed: boolean, promptVal?: string) => void;
  showAlertModal: (message: string, type?: ToastMessage["type"], title?: string) => Promise<boolean>;
  showConfirmModal: (cfg: ModalConfig) => Promise<boolean | { confirmed: boolean; prompt: string }>;

  quickLaunchOpen: boolean;
  quickLaunchMode: "choose" | "video" | "automate" | "project";
  openCreateModal: (mode?: "choose" | "video" | "automate" | "project") => void;
  closeCreateModal: () => void;

  createProjectModalOpen: boolean;
  openCreateProjectModal: () => void;
  closeCreateProjectModal: () => void;

  renderConfirm: RenderConfirmState;
  requestRenderConfirm: (mode: "clips" | "stitch" | "compare", onConfirm: () => void) => void;
  closeRenderConfirm: (approved: boolean) => void;

  // Busy task lock + cancellation
  runWithBusyLock: <T>(
    busyLabel: string,
    statusMsg: string,
    fn: (opts: { taskId: string; signal: AbortSignal }) => Promise<T>,
    opts?: { stepViewId?: string; actionName?: string; retryFn?: (() => void) | null; manualProgress?: boolean }
  ) => Promise<T | null>;
  stopActiveStudioTask: () => Promise<void>;
  getActiveAbortSignal: () => AbortSignal | undefined;
  getActiveTaskId: () => string;

  // Domain state
  contextTopic: string;
  setContextTopic: (v: string) => void;
  plan: ScriptPlan | null;
  setPlan: React.Dispatch<React.SetStateAction<ScriptPlan | null>>;
  voiceSegments: VoiceSegment[];
  setVoiceSegments: React.Dispatch<React.SetStateAction<VoiceSegment[]>>;
  clipItems: ClipItem[];
  setClipItems: React.Dispatch<React.SetStateAction<ClipItem[]>>;
  engineRenders: EngineRenderItem[];
  setEngineRenders: React.Dispatch<React.SetStateAction<EngineRenderItem[]>>;
  scenesGenerated: boolean;
  setScenesGenerated: (v: boolean) => void;
  scenesAspect: string;
  setScenesAspect: (v: string) => void;
  scenesEngine: string;
  setScenesEngine: (v: string) => void;
  selectedEngine: string;
  setSelectedEngine: (v: string) => void;
  selectedAspect: string;
  setSelectedAspect: (v: string) => void;
  selectedLanguage: string;
  setSelectedLanguage: (v: string) => void;
  selectedStoryMode: string;
  setSelectedStoryMode: (v: string) => void;
  selectedVoice: string;
  setSelectedVoice: (v: string) => void;
  audioMode: string;
  setAudioMode: (v: string) => void;
  sourceNotes: string;
  setSourceNotes: (v: string) => void;
  topicDraft: string;
  setTopicDraft: (v: string) => void;
  angleDraft: string;
  setAngleDraft: (v: string) => void;
  targetMinutes: number;
  setTargetMinutes: (v: number) => void;
  creatorAngle: CreatorAngle;
  setCreatorAngle: React.Dispatch<React.SetStateAction<CreatorAngle>>;
  yppGateResult: YppGateResult | null;
  setYppGateResult: React.Dispatch<React.SetStateAction<YppGateResult | null>>;

  // QA Critic/Fixer state
  qaSlug: string;
  setQaSlug: (v: string) => void;
  qaOriginalUrl: string;
  setQaOriginalUrl: (v: string) => void;
  qaFixedUrl: string;
  setQaFixedUrl: (v: string) => void;
  qaFilename: string;
  setQaFilename: (v: string) => void;
  qaSubTab: "critic" | "fixer";
  setQaSubTab: (t: "critic" | "fixer") => void;
  issues: any[];
  setIssues: (arr: any[]) => void;
  plannedFixes: string[];
  setPlannedFixes: (arr: string[]) => void;
  criticReport: any;
  setCriticReport: (d: any) => void;
  qaPostVerify: any;
  setQaPostVerify: (d: any) => void;
  researchTrends: Array<{ topic: string; source?: string; url?: string }>;
  setResearchTrends: React.Dispatch<React.SetStateAction<Array<{ topic: string; source?: string; url?: string }>>>;
  researchVideos: Array<{ title: string; channel?: string; url?: string; views?: number; duration?: number }>;
  setResearchVideos: React.Dispatch<React.SetStateAction<Array<{ title: string; channel?: string; url?: string; views?: number; duration?: number }>>>;
  researchGaps: Array<{ title: string; angle?: string; demand_score?: number; recommended_length?: string }>;
  setResearchGaps: React.Dispatch<React.SetStateAction<Array<{ title: string; angle?: string; demand_score?: number; recommended_length?: string }>>>;
  toolsCapRes: any;
  setToolsCapRes: (d: any) => void;
  toolsArRes: any;
  setToolsArRes: (d: any) => void;
  toolsTtsRes: any;
  setToolsTtsRes: (d: any) => void;
  toolsTtsText: string;
  setToolsTtsText: (v: string) => void;
  toolsTtsVoice: string;
  setToolsTtsVoice: (v: string) => void;
  studioStepErrors: Record<string, StepErrorEntry>;
  recordStudioStepError: (viewId: string, actionName: string, message: string, retryFn?: (() => void) | null) => void;
  clearStudioStepError: (viewId: string) => void;
  moveRenderedVideoToCritic: (videoUrl?: string, slug?: string, origin?: StudioNavOrigin) => void;

  // Analyzer <-> Instant Video <-> Studio bridge
  analysisData: any;
  setAnalysisData: (d: any) => void;
  simpleHandoff: SimpleDraftPayload | null;
  setSimpleHandoff: React.Dispatch<React.SetStateAction<SimpleDraftPayload | null>>;
  ratioConverterHandoff: RatioConverterHandoff | null;
  setRatioConverterHandoff: React.Dispatch<React.SetStateAction<RatioConverterHandoff | null>>;
  analyzerHandoff: AnalyzerHandoff | null;
  setAnalyzerHandoff: React.Dispatch<React.SetStateAction<AnalyzerHandoff | null>>;

  // Workspace collections
  dashboard: DashboardResponse | null;
  loadDashboard: () => Promise<DashboardResponse | null>;
  jobs: AutomationJob[];
  selectedJobId: number | null;
  setSelectedJobId: (id: number | null) => void;
  loadJobs: () => Promise<number>;
  templates: TemplateItem[];
  selectedTemplate: TemplateItem | null;
  setSelectedTemplate: (t: TemplateItem | null) => void;
  loadTemplates: () => Promise<TemplateItem[]>;
  applyTemplate: (templateId: string, target?: "studio" | "automate" | "instant") => Promise<void>;
  recommendForPrompt: (prompt: string, angle?: string, aspectRatio?: string) => Promise<RecommendResponse | null>;
  applyRecommendedPreset: (rec: TemplateRecommendation, promptText?: string, target?: "studio" | "instant" | "automate") => void;
  savedProjects: SavedProjectSummary[];
  loadSavedProjects: () => Promise<SavedProjectSummary[]>;
  applyProjectSnapshot: (snap: ProjectSnapshot, targetView?: ViewId | null) => void;
  loadSavedProjectBySlug: (slug: string, targetView?: ViewId | null) => Promise<void>;
  startFreshStudioVideo: (opts?: { keepSeries?: boolean; series?: ChannelProject | null; context?: string; silent?: boolean }) => void;
  discardVideoProject: (slug: string, videoUrl?: string, label?: string) => Promise<void>;

  channelProjects: ChannelProject[];
  activeSeriesProject: ChannelProject | null;
  selectedChannelProjectId: number | null;
  setSelectedChannelProjectId: (id: number | null) => void;
  loadChannelProjects: () => Promise<void>;
  applySeriesProjectDefaults: (proj: ChannelProject) => void;

  // Incrementing refresh keys for child pages
  refreshTick: number;
  triggerGlobalRefresh: () => void;
}

const StudioContext = createContext<StudioContextValue | null>(null);

export const StudioProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setThemeState] = useState<"light" | "dark">(() =>
    localStorage.getItem("craft_theme") === "dark" ? "dark" : "light"
  );
  const setTheme = useCallback((next: "light" | "dark") => {
    setThemeState(next);
    try {
      localStorage.setItem("craft_theme", next);
    } catch {}
    document.documentElement.classList.toggle("dark", next === "dark");
    document.documentElement.setAttribute("data-theme", next);
  }, []);
  const toggleTheme = useCallback(() => {
    setTheme(theme === "dark" ? "light" : "dark");
  }, [theme, setTheme]);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  const [token, setToken] = useState<string>(() => getToken());
  const [currentView, setCurrentView] = useState<ViewId>(() => {
    const p = new URLSearchParams(window.location.search).get("view");
    return (p === "create" ? "3" : (p as ViewId)) || "dashboard";
  });
  const [studioNavOrigin, setStudioNavOrigin] = useState<StudioNavOrigin>(() => {
    const p = new URLSearchParams(window.location.search).get("view") || "";
    return ["3", "5", "6", "8", "analyzer", "templates", "create", "studio"].includes(p) ? "create" : "tools";
  });
  const [sidebarCollapsed, setSidebarCollapsedState] = useState<boolean>(
    () => localStorage.getItem("craft_sidebar_collapsed") === "1"
  );
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [agentLogOpen, setAgentLogOpenState] = useState(false);
  const [agentLogs, setAgentLogs] = useState<string[]>([]);
  const [hasUnreadLogs, setHasUnreadLogs] = useState(false);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const [busyTask, setBusyTask] = useState<BusyTaskState>({
    active: false,
    label: "",
    pct: 0,
    remainingLabel: "",
  });

  // Modals
  const [appModal, setAppModal] = useState<(ModalConfig & { open: boolean }) | null>(null);
  const modalResolverRef = useRef<((val: any) => void) | null>(null);
  const modalMetaRef = useRef<{ returnPromptObject?: boolean }>({});

  const [quickLaunchOpen, setQuickLaunchOpen] = useState(false);
  const [quickLaunchMode, setQuickLaunchMode] = useState<"choose" | "video" | "automate" | "project">("choose");
  const [createProjectModalOpen, setCreateProjectModalOpen] = useState(false);
  const [renderConfirm, setRenderConfirm] = useState<RenderConfirmState>({ open: false, mode: "clips" });
  const renderConfirmCbRef = useRef<(() => void) | null>(null);

  // Active Abort / Task
  const activeAbortRef = useRef<AbortController | null>(null);
  const activeTaskIdRef = useRef<string>("");
  const stoppedByUserRef = useRef<boolean>(false);

  // Domain State (leave blank until user enters or explicitly selects a project)
  const [contextTopic, setContextTopic] = useState("");
  const [plan, setPlan] = useState<ScriptPlan | null>(null);
  const [voiceSegments, setVoiceSegments] = useState<VoiceSegment[]>([]);
  const [clipItems, setClipItems] = useState<ClipItem[]>([]);
  const [engineRenders, setEngineRenders] = useState<EngineRenderItem[]>([]);
  const [scenesGenerated, setScenesGenerated] = useState(false);
  const [scenesAspect, setScenesAspect] = useState("16:9");
  const [scenesEngine, setScenesEngine] = useState("hyperframes");
  const [selectedEngine, setSelectedEngine] = useState("hyperframes");
  const [selectedAspect, setSelectedAspect] = useState("16:9");
  const [selectedLanguage, setSelectedLanguage] = useState("en");
  const [selectedStoryMode, setSelectedStoryMode] = useState("auto");
  const [selectedVoice, setSelectedVoice] = useState("en-US-AndrewNeural");
  const [audioMode, setAudioMode] = useState("narration");
  const [sourceNotes, setSourceNotes] = useState("");
  const [topicDraft, setTopicDraft] = useState("");
  const [angleDraft, setAngleDraft] = useState("");
  const [targetMinutes, setTargetMinutes] = useState(2);
  const [creatorAngle, setCreatorAngle] = useState<CreatorAngle>({
    my_take: "",
    real_failure_mode: "",
    when_not_to_use: "",
    sign_in_line: "",
  });
  const [yppGateResult, setYppGateResult] = useState<YppGateResult | null>(null);

  // QA
  const [qaSlug, setQaSlug] = useState("");
  const [qaOriginalUrl, setQaOriginalUrl] = useState("");
  const [qaFixedUrl, setQaFixedUrl] = useState("");
  const [qaFilename, setQaFilename] = useState("");
  const [qaSubTab, setQaSubTab] = useState<"critic" | "fixer">("critic");
  const [issues, setIssues] = useState<any[]>([]);
  const [plannedFixes, setPlannedFixes] = useState<string[]>([]);
  const [criticReport, setCriticReport] = useState<any>(null);
  const [qaPostVerify, setQaPostVerify] = useState<any>(null);
  const [researchTrends, setResearchTrends] = useState<Array<{ topic: string; source?: string; url?: string }>>([]);
  const [researchVideos, setResearchVideos] = useState<Array<{ title: string; channel?: string; url?: string; views?: number; duration?: number }>>([]);
  const [researchGaps, setResearchGaps] = useState<Array<{ title: string; angle?: string; demand_score?: number; recommended_length?: string }>>([]);
  const [toolsCapRes, setToolsCapRes] = useState<any>(null);
  const [toolsArRes, setToolsArRes] = useState<any>(null);
  const [toolsTtsRes, setToolsTtsRes] = useState<any>(null);
  const [toolsTtsText, setToolsTtsText] = useState("");
  const [toolsTtsVoice, setToolsTtsVoice] = useState("en-US-AndrewNeural");
  const [studioStepErrors, setStudioStepErrors] = useState<Record<string, StepErrorEntry>>({});

  // Analyzer & Instant Video handoffs
  const [analysisData, setAnalysisData] = useState<any>(null);
  const [simpleHandoff, setSimpleHandoff] = useState<SimpleDraftPayload | null>(null);
  const [ratioConverterHandoff, setRatioConverterHandoff] = useState<RatioConverterHandoff | null>(null);
  const [analyzerHandoff, setAnalyzerHandoff] = useState<AnalyzerHandoff | null>(null);

  // Collections
  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null);
  const [jobs, setJobs] = useState<AutomationJob[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<number | null>(null);
  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [selectedTemplate, setSelectedTemplate] = useState<TemplateItem | null>(null);
  const [savedProjects, setSavedProjects] = useState<SavedProjectSummary[]>([]);
  const [channelProjects, setChannelProjects] = useState<ChannelProject[]>([]);
  const [activeSeriesProject, setActiveSeriesProject] = useState<ChannelProject | null>(null);
  const [selectedChannelProjectId, setSelectedChannelProjectId] = useState<number | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const triggerGlobalRefresh = useCallback(() => setRefreshTick((n) => n + 1), []);

  const setSidebarCollapsed = useCallback((v: boolean) => {
    setSidebarCollapsedState(v);
    localStorage.setItem("craft_sidebar_collapsed", v ? "1" : "0");
  }, []);

  const setAgentLogOpen = useCallback((v: boolean) => {
    setAgentLogOpenState(v);
    if (v) setHasUnreadLogs(false);
  }, []);

  const clearAgentLogs = useCallback(() => setAgentLogs([]), []);

  const log = useCallback(
    (msg: string) => {
      const line = `[${new Date().toLocaleTimeString()}] ${msg}`;
      setAgentLogs((prev) => [line, ...prev].slice(0, 120));
      setAgentLogOpenState((open) => {
        if (!open) setHasUnreadLogs(true);
        return open;
      });
    },
    []
  );

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback((message: string, type: ToastMessage["type"] = "info") => {
    const id = `toast_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => {
      const deduped = prev.filter((item) => !(item.message === message && item.type === type));
      return [...deduped, { id, message, type }];
    });
    const ttlMs = type === "error" || type === "warning" ? 6500 : 4500;
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, ttlMs);
  }, []);

  const resolveAppModal = useCallback((confirmed: boolean, promptVal = "") => {
    const resolver = modalResolverRef.current;
    const meta = modalMetaRef.current;
    modalResolverRef.current = null;
    setAppModal(null);
    if (!resolver) return;
    if (meta.returnPromptObject) {
      resolver({ confirmed: Boolean(confirmed), prompt: promptVal });
    } else {
      resolver(Boolean(confirmed));
    }
  }, []);

  const showAlertModal = useCallback((message: string, type: ToastMessage["type"] = "info", title = ""): Promise<boolean> => {
    const titles: Record<string, string> = {
      error: "Action Required",
      warning: "Notice",
      success: "Done",
      info: "Information",
    };
    return new Promise((resolve) => {
      modalResolverRef.current = resolve;
      modalMetaRef.current = { returnPromptObject: false };
      setAppModal({
        open: true,
        isAlert: true,
        tone: type,
        title: title || titles[type] || "Notice",
        message,
        confirmText: "OK",
      });
    });
  }, []);

  const showConfirmModal = useCallback((cfg: ModalConfig): Promise<any> => {
    return new Promise((resolve) => {
      modalResolverRef.current = resolve;
      modalMetaRef.current = { returnPromptObject: Boolean(cfg.returnPromptObject) };
      setAppModal({
        open: true,
        isAlert: false,
        ...cfg,
      });
    });
  }, []);

  const showView = useCallback((id: ViewId | string, explicitOrigin?: StudioNavOrigin) => {
    let target = String(id);
    if (target === "4") target = "6";
    let nextOrigin: StudioNavOrigin | undefined = explicitOrigin;
    if (target === "create") {
      nextOrigin = "create";
      target = "3";
    } else if (["3", "5", "6", "8", "analyzer", "templates"].includes(target)) {
      nextOrigin = "create";
    } else if (["tools", "retention", "seo", "thumbs"].includes(target)) {
      nextOrigin = "tools";
    } else if (target === "polish") {
      nextOrigin = "tools";
      target = "7";
    } else if (target === "library") {
      target = "mydata";
    } else if (target === "studio") {
      nextOrigin = "create";
      target = "3";
    }
    if (nextOrigin) setStudioNavOrigin(nextOrigin);
    setCurrentView(target as ViewId);
    setMobileNavOpen(false);
  }, []);

  const openCreateModal = useCallback((mode: "choose" | "video" | "automate" | "project" = "choose") => {
    setQuickLaunchMode(mode);
    setQuickLaunchOpen(true);
  }, []);

  const closeCreateModal = useCallback(() => setQuickLaunchOpen(false), []);

  const openCreateProjectModal = useCallback(() => setCreateProjectModalOpen(true), []);
  const closeCreateProjectModal = useCallback(() => setCreateProjectModalOpen(false), []);

  const requestRenderConfirm = useCallback((mode: "clips" | "stitch" | "compare", onConfirm: () => void) => {
    renderConfirmCbRef.current = onConfirm;
    setRenderConfirm({ open: true, mode, onConfirm });
  }, []);

  const closeRenderConfirm = useCallback((approved: boolean) => {
    const cb = renderConfirmCbRef.current;
    renderConfirmCbRef.current = null;
    setRenderConfirm({ open: false, mode: "clips" });
    if (approved && cb) cb();
  }, []);

  const recordStudioStepError = useCallback(
    (viewId: string, actionName: string, message: string, retryFn?: (() => void) | null) => {
      setStudioStepErrors((prev) => ({
        ...prev,
        [viewId]: { actionName, message, retryFn },
      }));
    },
    []
  );

  const clearStudioStepError = useCallback((viewId: string) => {
    setStudioStepErrors((prev) => {
      if (!prev[viewId]) return prev;
      const copy = { ...prev };
      delete copy[viewId];
      return copy;
    });
  }, []);

  const stopActiveStudioTask = useCallback(async () => {
    stoppedByUserRef.current = true;
    const tid = activeTaskIdRef.current;
    if (activeAbortRef.current) {
      try {
        activeAbortRef.current.abort();
      } catch {}
    }
    if (tid) {
      try {
        await apiPost("/api/tasks/cancel", { task_id: tid }, { taskId: tid });
      } catch {}
    }
    log("⏹ Requested stop for active task.");
  }, [log]);

  const runWithBusyLock = useCallback(
    async <T,>(
      busyLabel: string,
      statusMsg: string,
      fn: (opts: { taskId: string; signal: AbortSignal }) => Promise<T>,
      opts: { stepViewId?: string; actionName?: string; retryFn?: (() => void) | null; manualProgress?: boolean } = {}
    ): Promise<T | null> => {
      const ctrl = new AbortController();
      const taskId = `studio_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
      activeAbortRef.current = ctrl;
      activeTaskIdRef.current = taskId;
      stoppedByUserRef.current = false;

      if (opts.stepViewId) clearStudioStepError(opts.stepViewId);

      const tStart = Date.now();
      let lastBackendPct = 0;
      setBusyTask({ active: true, label: statusMsg || busyLabel, pct: 6, remainingLabel: "94% left" });

      const pollTimer = opts.manualProgress
        ? null
        : window.setInterval(async () => {
            const sec = (Date.now() - tStart) / 1000;
            const fallbackPct = Math.min(86, Math.round(6 + 80 * (1 - Math.exp(-sec / 16))));
            try {
              const info = await apiGet<{ pct?: number; stage?: string; remaining_label?: string }>(
                `/api/tasks/progress?task_id=${encodeURIComponent(taskId)}`
              );
              const bp = Number(info.pct || 0);
              if (bp > lastBackendPct) lastBackendPct = bp;
              const pct = Math.max(4, Math.min(99, lastBackendPct > 0 ? lastBackendPct : fallbackPct));
              setBusyTask({
                active: true,
                label: info.stage && bp > 0 ? info.stage : statusMsg || busyLabel,
                pct,
                remainingLabel: info.remaining_label && bp > 0 ? info.remaining_label : `${100 - pct}% left`,
              });
            } catch {
              const pct = Math.max(4, Math.min(99, Math.max(lastBackendPct, fallbackPct)));
              setBusyTask((prev) => ({ ...prev, pct, remainingLabel: `${100 - pct}% left` }));
            }
          }, 550);

      try {
        return await fn({ taskId, signal: ctrl.signal });
      } catch (err: any) {
        if (stoppedByUserRef.current || isCancelError(err)) {
          log("⏹ Action stopped by user.");
          showToast("Stopped active action.", "info");
          return null;
        }
        const msg = err?.message || String(err);
        if (opts.stepViewId) {
          recordStudioStepError(opts.stepViewId, opts.actionName || busyLabel, msg, opts.retryFn);
          log(`❌ ${opts.actionName || busyLabel} failed: ${msg}`);
          showToast(`${opts.actionName || busyLabel} failed — click Retry to restart.`, "error");
          return null;
        }
        showToast(msg, "error");
        return null;
      } finally {
        if (pollTimer !== null) window.clearInterval(pollTimer);
        activeAbortRef.current = null;
        activeTaskIdRef.current = "";
        stoppedByUserRef.current = false;
        setBusyTask({ active: false, label: "", pct: 0, remainingLabel: "" });
      }
    },
    [clearStudioStepError, log, recordStudioStepError, showToast]
  );

  const getActiveAbortSignal = useCallback(() => activeAbortRef.current?.signal, []);
  const getActiveTaskId = useCallback(() => activeTaskIdRef.current, []);

  const loadDashboard = useCallback(async (): Promise<DashboardResponse | null> => {
    try {
      const d = await apiGet<DashboardResponse>("/api/dashboard");
      setDashboard(d);
      return d;
    } catch {
      return null;
    }
  }, []);

  const loadJobs = useCallback(async (): Promise<number> => {
    try {
      const data = await apiGet<{ jobs?: AutomationJob[]; active_count?: number }>("/api/jobs");
      const list = data.jobs || [];
      setJobs(list);
      setSelectedJobId((prev) => (prev && list.some((j) => j.id === prev) ? prev : null));
      return Number(data.active_count || 0);
    } catch {
      return 0;
    }
  }, []);

  const loadTemplates = useCallback(async (): Promise<TemplateItem[]> => {
    try {
      const data = await apiGet<{ templates?: TemplateItem[] }>("/api/templates");
      const list = data.templates || [];
      setTemplates(list);
      setSelectedTemplate((prev) =>
        prev && list.some((t) => t.id === prev.id) ? list.find((t) => t.id === prev.id) || null : null
      );
      return list;
    } catch {
      return [];
    }
  }, []);

  const loadSavedProjects = useCallback(async (): Promise<SavedProjectSummary[]> => {
    try {
      const data = await apiGet<{ items?: SavedProjectSummary[] }>("/api/projects/saved");
      const list = (data.items || []).filter(
        (it) => !/^persistence_check_/i.test(String(it.slug || "")) && !/^Persistence Check /i.test(String(it.topic || ""))
      );
      setSavedProjects(list);
      return list;
    } catch {
      return [];
    }
  }, []);

  const applySeriesProjectDefaults = useCallback(
    (proj: ChannelProject) => {
      if (!proj) return;
      setActiveSeriesProject(proj);
      const defs = proj.defaults || {};
      if (defs.template_id) {
        const found = templates.find((t) => t.id === defs.template_id);
        if (found) setSelectedTemplate(found);
      }
      if (defs.engine) setSelectedEngine(defs.engine);
      if (defs.aspect_ratio) setSelectedAspect(defs.aspect_ratio);
      if (defs.default_hook) setAngleDraft(defs.default_hook);
      if (defs.story_mode) setSelectedStoryMode(defs.story_mode);
      if (defs.voice) setSelectedVoice(defs.voice);
    },
    [templates]
  );

  const loadChannelProjects = useCallback(async (): Promise<void> => {
    try {
      const data = await apiGet<{ projects?: ChannelProject[]; active_project?: ChannelProject | null }>(
        "/api/channel-projects"
      );
      const list = data.projects || [];
      setChannelProjects(list);
      if (data.active_project) {
        setActiveSeriesProject(data.active_project);
        setSelectedChannelProjectId((prev) => prev ?? data.active_project!.id);
      } else {
        setActiveSeriesProject(null);
      }
    } catch {}
  }, []);

  const applyProjectSnapshot = useCallback(
    (snap: ProjectSnapshot, targetView: ViewId | null = null) => {
      if (!snap || !snap.plan) return;
      setPlan(snap.plan);
      setContextTopic(snap.context || snap.plan.context || "System Design");
      setClipItems(snap.clips || []);
      setEngineRenders(snap.engine_renders || []);
      setScenesGenerated(Boolean(snap.scenes_generated));
      setScenesAspect(snap.aspect_ratio || "16:9");
      setScenesEngine(snap.clips_engine || snap.render_engine || snap.plan.renderEngine || "hyperframes");
      localStorage.setItem(`craft_active_slug_${getToken()}`, snap.slug);

      setTopicDraft(snap.topic || snap.plan.topic || "");
      setAngleDraft(snap.plan.gap_angle || snap.plan.angle || "");
      setSourceNotes(snap.plan.source_notes || "");

      const tm = Number(snap.target_minutes || snap.plan.target_minutes || 2);
      const bestLen = [1, 2, 3, 5].reduce((a, b) => (Math.abs(b - tm) < Math.abs(a - tm) ? b : a), 2);
      setTargetMinutes(bestLen);

      const rawLang = (snap.language || snap.plan.language || "en").toLowerCase();
      const effLang =
        rawLang === "hinglish" || rawLang === "mixed" || rawLang === "hi-en"
          ? "hinglish"
          : rawLang.startsWith("hi")
          ? "hi"
          : "en";
      setSelectedLanguage(effLang);

      const effVoice =
        snap.voice ||
        snap.plan.voice ||
        (effLang === "hi"
          ? "hi-IN-SwaraNeural"
          : effLang === "hinglish"
          ? "en-IN-PrabhatNeural"
          : "en-US-AndrewNeural");
      setSelectedVoice(effVoice);

      const effEng = (snap.render_engine || snap.plan.renderEngine || "hyperframes").toLowerCase();
      setSelectedEngine(effEng);
      setAudioMode(snap.plan.audio_mode || "narration");
      setSelectedStoryMode((snap.story_mode || snap.plan.story_mode || "tech").toLowerCase());
      if (snap.aspect_ratio && ["16:9", "9:16"].includes(snap.aspect_ratio)) {
        setSelectedAspect(snap.aspect_ratio);
      }
      setVoiceSegments(snap.voiceover_segments || []);
      const loadedAngle = snap.creator_angle || snap.plan.creator_angle;
      setCreatorAngle({
        my_take: loadedAngle?.my_take || "",
        real_failure_mode: loadedAngle?.real_failure_mode || "",
        when_not_to_use: loadedAngle?.when_not_to_use || "",
        sign_in_line: loadedAngle?.sign_in_line || "",
      });
      setYppGateResult(snap.ypp_gate_result || snap.plan.ypp_gate_result || null);

      if (targetView) showView(targetView, "create");
    },
    [showView]
  );

  const loadSavedProjectBySlug = useCallback(
    async (slug: string, targetView: ViewId | null = "3") => {
      try {
        const snap = await apiGet<ProjectSnapshot>(`/api/projects/${encodeURIComponent(slug)}/detail`);
        applyProjectSnapshot(snap, targetView);
        log(`Resumed "${snap.topic}" (${snap.scene_count || 0} scenes).`);
      } catch (e: any) {
        showToast(e?.message || "Failed to load project", "error");
      }
    },
    [applyProjectSnapshot, log, showToast]
  );

  const startFreshStudioVideo = useCallback(
    (opts: { keepSeries?: boolean; series?: ChannelProject | null; context?: string; silent?: boolean } = {}) => {
      const keepSeries = Boolean(opts.keepSeries);
      const sel = opts.series || null;
      const niche = (opts.context || "").trim();

      setContextTopic(niche);
      setPlan(null);
      setVoiceSegments([]);
      setClipItems([]);
      setEngineRenders([]);
      setScenesGenerated(false);
      setIssues([]);
      setPlannedFixes([]);
      setQaSlug("");
      setSourceNotes("");
      setTopicDraft("");
      setAngleDraft("");
      setCreatorAngle({ my_take: "", real_failure_mode: "", when_not_to_use: "", sign_in_line: "" });
      setYppGateResult(null);
      setStudioStepErrors({});
      localStorage.removeItem(`craft_active_slug_${getToken()}`);

      if (keepSeries && sel) {
        applySeriesProjectDefaults(sel);
      }
      showView("1", "create");
      if (!opts.silent) {
        showToast(
          keepSeries && sel
            ? `Started new video in "${sel.name}" (Niche: ${niche}) — Step 01: Research & Content Gaps.`
            : "Started a fresh video — Step 01: Research & Content Gaps is active and all other steps are reset.",
          "success"
        );
      }
    },
    [applySeriesProjectDefaults, showToast, showView]
  );

  const applyTemplate = useCallback(
    async (templateId: string, target: "studio" | "automate" | "instant" = "studio") => {
      const tpl = templates.find((t) => t.id === templateId);
      if (!tpl) return;
      const detEng = detectTemplateEngine(tpl);
      const tplTopic = extractTemplateTopic(tpl);
      const techLabel = tpl.technology_label || detEng;
      const attrs = tpl.technical_attributes;
      setSelectedTemplate({ ...tpl, engine: detEng, detected_engine: detEng });

      setSelectedEngine(detEng);
      if (["16:9", "9:16"].includes(tpl.aspect_ratio)) setSelectedAspect(tpl.aspect_ratio);
      if (tpl.story_mode) setSelectedStoryMode(tpl.story_mode);
      if (tpl.audio_mode) setAudioMode(tpl.audio_mode);
      if (tpl.voice) setSelectedVoice(tpl.voice);
      if (tplTopic) setTopicDraft(tplTopic);
      if (tpl.visual_prompt_style || tpl.diagrams) setAngleDraft(tpl.visual_prompt_style || tpl.diagrams || "");

      if (target === "automate") {
        openCreateModal("automate");
        log(`Applied template "${tpl.name}" (${techLabel}) + all technical attributes to Auto-Run modal.`);
        return;
      }

      if (target === "instant" || detEng === "explainroo") {
        setSimpleHandoff({
          topic: tplTopic,
          angle: tpl.visual_prompt_style || tpl.diagrams || "",
          engine: detEng === "explainroo" || detEng === "hyperframes" || detEng === "remotion" ? detEng : "explainroo",
          theme: tpl.theme || attrs?.theme || undefined,
          aspectRatio: tpl.aspect_ratio,
          voice: tpl.voice,
        });
        showView("simple");
        showToast(`Loaded "${tplTopic || tpl.name}" into Instant Video (${techLabel})!`, "success");
        return;
      }

      if (tpl.source_slug) {
        try {
          const snap = await apiGet<ProjectSnapshot>(`/api/projects/${encodeURIComponent(tpl.source_slug)}/detail`);
          applyProjectSnapshot(snap, "3");
          if (tplTopic) setTopicDraft(snap.topic || tplTopic);
          setSelectedEngine(detEng);
          if (tpl.voice) setSelectedVoice(tpl.voice);
          if (tpl.story_mode) setSelectedStoryMode(tpl.story_mode);
          showToast(`Loaded "${snap.topic || tplTopic}" + all technical attributes (${techLabel})!`, "success");
          return;
        } catch {}
      }

      showView("3", "create");
      showToast(`Loaded "${tplTopic || tpl.name}" in Studio Pro (${techLabel}, ${tpl.aspect_ratio}).`, "success");
    },
    [applyProjectSnapshot, log, openCreateModal, showToast, showView, templates]
  );

  const recommendForPrompt = useCallback(
    async (prompt: string, angle = "", aspectRatio = "16:9"): Promise<RecommendResponse | null> => {
      try {
        const res = await apiPost<RecommendResponse>("/api/templates/recommend", {
          prompt,
          angle,
          aspect_ratio: aspectRatio,
        });
        return res;
      } catch {
        return null;
      }
    },
    []
  );

  const applyRecommendedPreset = useCallback(
    (rec: TemplateRecommendation, promptText = "", target: "studio" | "instant" | "automate" = "studio") => {
      const attrs = rec.technical_attributes;
      const eng = rec.engine || "hyperframes";
      const ratio = ["16:9", "9:16"].includes(rec.aspect_ratio) ? rec.aspect_ratio : selectedAspect;
      const finalTopic = (promptText || "").trim();

      setSelectedEngine(eng);
      if (ratio) setSelectedAspect(ratio);
      if (rec.story_mode) setSelectedStoryMode(rec.story_mode);
      if (attrs?.audio_mode) setAudioMode(attrs.audio_mode);
      if (rec.voice) setSelectedVoice(rec.voice);
      if (finalTopic) setTopicDraft(finalTopic);

      const matchedTpl = templates.find((t) => t.id === rec.template_id);
      if (matchedTpl) {
        setSelectedTemplate(matchedTpl);
      } else {
        setSelectedTemplate({
          id: rec.template_id,
          name: rec.name,
          category: "Recommended",
          engine: eng,
          detected_engine: eng,
          technology_label: rec.engine_label,
          created_by_label: rec.created_by_label,
          aspect_ratio: ratio,
          voice: rec.voice,
          story_mode: rec.story_mode,
          technical_attributes: attrs,
          diagrams: attrs?.diagrams || rec.fit_summary,
          background: attrs?.background || "",
          dimension: attrs?.dimension || "",
          camera_angle: attrs?.camera_angle || "",
        });
      }

      if (target === "automate") {
        openCreateModal("automate");
        showToast(`Advisor selected ${rec.engine_label} (${rec.name}) for Autopilot!`, "success");
        return;
      }
      if (target === "instant") {
        const instantEng =
          eng === "explainroo" || eng === "hyperframes" || eng === "remotion" ? eng : "hyperframes";
        setSimpleHandoff({
          topic: finalTopic,
          angle: rec.fit_summary || "",
          engine: instantEng,
          theme: attrs?.theme || undefined,
          aspectRatio: ratio,
          voice: rec.voice,
        });
        showView("simple");
        showToast(`Applied ${rec.name} (${rec.engine_label}) into Instant Video!`, "success");
        return;
      }
      showView("3", "create");
      showToast(`Applied ${rec.name} (${rec.engine_label}) + specs to Studio Pro!`, "success");
    },
    [openCreateModal, selectedAspect, showToast, showView, templates]
  );

  const discardVideoProject = useCallback(
    async (slug: string, videoUrl = "", label = "") => {
      const targetName = label || slug || "this video";
      const ok = await showConfirmModal({
        title: "Discard Video & Associated Data?",
        message: `Permanently delete "${targetName}" along with all project frames, clips, voiceover audio, saved custom templates, and pipeline records?`,
        confirmText: "Discard Permanently",
        cancelText: "Keep",
        tone: "error",
      });
      if (!ok) return;
      try {
        const res = await apiPost<any>("/api/projects/discard", {
          slug: slug || "",
          video_url: videoUrl || "",
        });
        const discardedSlug = res.slug || slug;
        if (plan?.slug === discardedSlug && res.mode !== "single_file") {
          setPlan(null);
          setClipItems([]);
          setEngineRenders([]);
          setScenesGenerated(false);
          setVoiceSegments([]);
          localStorage.removeItem(`craft_active_slug_${getToken()}`);
        }
        if (qaSlug === discardedSlug && res.mode !== "single_file") {
          setQaSlug("");
        }
        await Promise.allSettled([loadDashboard(), loadJobs(), loadTemplates(), loadSavedProjects(), loadChannelProjects()]);
        triggerGlobalRefresh();
        showToast(`Discarded "${targetName}" and removed associated project files.`, "success");
        log(`🗑 Discarded "${discardedSlug}"`);
      } catch (e: any) {
        showToast(e?.message || "Discard failed", "error");
      }
    },
    [loadChannelProjects, loadDashboard, loadJobs, loadSavedProjects, loadTemplates, log, plan?.slug, qaSlug, showConfirmModal, showToast, triggerGlobalRefresh]
  );

  const moveRenderedVideoToCritic = useCallback(
    (videoUrl = "", slug = "", origin: StudioNavOrigin = "create") => {
      const targetSlug = slug || qaSlug || plan?.slug || "";
      if (!targetSlug) {
        showToast("Generate or select a video first.", "warning");
        return;
      }
      if (qaSlug !== targetSlug) {
        setIssues([]);
        setPlannedFixes([]);
      }
      setQaSlug(targetSlug);
      if (videoUrl) setQaOriginalUrl(videoUrl);
      setQaSubTab("critic");
      showView("7", origin);
    },
    [plan?.slug, qaSlug, showToast, showView]
  );

  const switchWorkspaceToken = useCallback(
    async (newToken: string) => {
      const tok = newToken.trim() || "default";
      setStoredToken(tok);
      setToken(tok);
      try {
        const res = await apiPost<any>("/api/auth/token", { token: tok });
        showToast(`Workspace token switched to "${res.user?.token || tok}".`, "success");
        log(`Token "${tok}" active.`);
      } catch {}
      await Promise.allSettled([loadDashboard(), loadJobs(), loadTemplates(), loadSavedProjects(), loadChannelProjects()]);
      triggerGlobalRefresh();
    },
    [loadChannelProjects, loadDashboard, loadJobs, loadSavedProjects, loadTemplates, log, showToast, triggerGlobalRefresh]
  );

  // Initial bootstrap & auto-polling when jobs are active (never auto-select project or template until user picks one)
  useEffect(() => {
    void (async () => {
      await Promise.allSettled([loadTemplates(), loadChannelProjects(), loadDashboard(), loadJobs(), loadSavedProjects()]);
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const hasActive = jobs.some((j) => j.status === "running" || j.status === "queued");
    if (!hasActive) return;
    const t = window.setInterval(async () => {
      const count = await loadJobs();
      if (count === 0) {
        void loadDashboard();
        triggerGlobalRefresh();
      }
    }, 1500);
    return () => window.clearInterval(t);
  }, [jobs, loadDashboard, loadJobs, triggerGlobalRefresh]);

  return (
    <StudioContext.Provider
      value={{
        theme,
        setTheme,
        toggleTheme,
        currentView,
        studioNavOrigin,
        sidebarCollapsed,
        mobileNavOpen,
        agentLogOpen,
        agentLogs,
        hasUnreadLogs,
        toasts,
        busyTask,
        setBusyTask,
        token,
        showView,
        setSidebarCollapsed,
        setMobileNavOpen,
        setAgentLogOpen,
        clearAgentLogs,
        log,
        showToast,
        dismissToast,
        switchWorkspaceToken,
        appModal,
        resolveAppModal,
        showAlertModal,
        showConfirmModal,
        quickLaunchOpen,
        quickLaunchMode,
        openCreateModal,
        closeCreateModal,
        createProjectModalOpen,
        openCreateProjectModal,
        closeCreateProjectModal,
        renderConfirm,
        requestRenderConfirm,
        closeRenderConfirm,
        runWithBusyLock,
        stopActiveStudioTask,
        getActiveAbortSignal,
        getActiveTaskId,
        contextTopic,
        setContextTopic,
        plan,
        setPlan,
        voiceSegments,
        setVoiceSegments,
        clipItems,
        setClipItems,
        engineRenders,
        setEngineRenders,
        scenesGenerated,
        setScenesGenerated,
        scenesAspect,
        setScenesAspect,
        scenesEngine,
        setScenesEngine,
        selectedEngine,
        setSelectedEngine,
        selectedAspect,
        setSelectedAspect,
        selectedLanguage,
        setSelectedLanguage,
        selectedStoryMode,
        setSelectedStoryMode,
        selectedVoice,
        setSelectedVoice,
        audioMode,
        setAudioMode,
        sourceNotes,
        setSourceNotes,
        topicDraft,
        setTopicDraft,
        angleDraft,
        setAngleDraft,
        targetMinutes,
        setTargetMinutes,
        creatorAngle,
        setCreatorAngle,
        yppGateResult,
        setYppGateResult,
        qaSlug,
        setQaSlug,
        qaOriginalUrl,
        setQaOriginalUrl,
        qaFixedUrl,
        setQaFixedUrl,
        qaFilename,
        setQaFilename,
        qaSubTab,
        setQaSubTab,
        issues,
        setIssues,
        plannedFixes,
        setPlannedFixes,
        criticReport,
        setCriticReport,
        qaPostVerify,
        setQaPostVerify,
        researchTrends,
        setResearchTrends,
        researchVideos,
        setResearchVideos,
        researchGaps,
        setResearchGaps,
        toolsCapRes,
        setToolsCapRes,
        toolsArRes,
        setToolsArRes,
        toolsTtsRes,
        setToolsTtsRes,
        toolsTtsText,
        setToolsTtsText,
        toolsTtsVoice,
        setToolsTtsVoice,
        studioStepErrors,
        recordStudioStepError,
        clearStudioStepError,
        moveRenderedVideoToCritic,
        analysisData,
        setAnalysisData,
        simpleHandoff,
        setSimpleHandoff,
        ratioConverterHandoff,
        setRatioConverterHandoff,
        analyzerHandoff,
        setAnalyzerHandoff,
        dashboard,
        loadDashboard,
        jobs,
        selectedJobId,
        setSelectedJobId,
        loadJobs,
        templates,
        selectedTemplate,
        setSelectedTemplate,
        loadTemplates,
        applyTemplate,
        recommendForPrompt,
        applyRecommendedPreset,
        savedProjects,
        loadSavedProjects,
        applyProjectSnapshot,
        loadSavedProjectBySlug,
        startFreshStudioVideo,
        discardVideoProject,
        channelProjects,
        activeSeriesProject,
        selectedChannelProjectId,
        setSelectedChannelProjectId,
        loadChannelProjects,
        applySeriesProjectDefaults,
        refreshTick,
        triggerGlobalRefresh,
      }}
    >
      {children}
    </StudioContext.Provider>
  );
};

export function useStudio(): StudioContextValue {
  const ctx = useContext(StudioContext);
  if (!ctx) throw new Error("useStudio must be used inside StudioProvider");
  return ctx;
}
