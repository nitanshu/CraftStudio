import React, { useEffect, useState } from "react";
import { apiGet, apiPost } from "../api/client";
import { useStudio } from "../context/StudioContext";

export const SettingsPage: React.FC = () => {
  const { token, switchWorkspaceToken, showToast, refreshTick, loadDashboard, loadTemplates } = useStudio();

  const [tokenInput, setTokenInput] = useState(token);
  const [settingsData, setSettingsData] = useState<any>({});
  const [socialStatus, setSocialStatus] = useState<any>({});
  const [syncingSocial, setSyncingSocial] = useState(false);
  const [healthChecks, setHealthChecks] = useState<any[]>([]);
  const [healthBadge, setHealthBadge] = useState("— / — Ready");

  const [googleKey, setGoogleKey] = useState("");
  const [pixabayKey, setPixabayKey] = useState("");
  const [stockKey, setStockKey] = useState("");
  const [falKey, setFalKey] = useState("");
  const [vertexId, setVertexId] = useState("");
  const [ytClientId, setYtClientId] = useState("");
  const [ytClientSecret, setYtClientSecret] = useState("");
  const [igClientId, setIgClientId] = useState("");
  const [igClientSecret, setIgClientSecret] = useState("");
  const [localFirst, setLocalFirst] = useState(true);
  const [enableCache, setEnableCache] = useState(true);
  const [budgetCap, setBudgetCap] = useState("");
  const [ollamaUrl, setOllamaUrl] = useState("http://127.0.0.1:11434");
  const [ollamaModel, setOllamaModel] = useState("qwen2.5:7b");
  const [saving, setSaving] = useState(false);

  const loadSettings = async () => {
    try {
      const s = await apiGet<any>("/api/settings");
      setSettingsData(s);
      setVertexId(s.vertex_project_id || "");
      setLocalFirst(s.local_first_mode !== false);
      setEnableCache(s.enable_llm_cache !== false);
      setOllamaUrl(s.ollama_base_url || "http://127.0.0.1:11434");
      setOllamaModel(s.ollama_model || "qwen2.5:7b");
      setBudgetCap(s.api_budget_cap_usd != null ? String(s.api_budget_cap_usd) : "");
    } catch {}
  };

  const runHealthCheck = async () => {
    try {
      const data = await apiGet<any>("/api/settings/health-check");
      setHealthChecks(data.checks || []);
      setHealthBadge(`${data.ready_count} / ${data.total_count} Ready`);
    } catch {}
  };

  const loadSocialStatus = async () => {
    try {
      const st = await apiGet<any>("/api/social/status");
      setSocialStatus(st || {});
    } catch {}
  };

  const handleSyncYoutube = async () => {
    setSyncingSocial(true);
    try {
      const res = await apiPost<any>("/api/social/refresh", {});
      setSocialStatus(res || {});
      await Promise.all([loadDashboard(), loadTemplates()]);
      if (!res?.youtube?.connected) {
        showToast("Connect your YouTube channel first.", "warning");
      } else {
        const latest = res?.latest_video?.title || res?.youtube?.recent_videos?.[0]?.title || "";
        showToast(latest ? `YouTube synced! Latest video: "${latest}".` : "YouTube channel synced.", "success");
      }
    } catch (e: any) {
      showToast(e?.message || "YouTube sync failed", "error");
    } finally {
      setSyncingSocial(false);
    }
  };

  const handleConnectYoutube = async () => {
    try {
      const res = await apiGet<any>("/api/social/youtube/auth");
      if (res?.auth_url) window.open(res.auth_url, "_blank", "noopener,noreferrer");
    } catch (e: any) {
      showToast(e?.message || "Add YouTube OAuth credentials first", "warning");
    }
  };

  useEffect(() => {
    setTokenInput(token);
    void loadSettings();
    void loadSocialStatus();
    void runHealthCheck();
  }, [token, refreshTick]);

  const saveAll = async () => {
    setSaving(true);
    try {
      const payload: Record<string, any> = {
        vertex_project_id: vertexId,
        local_first_mode: localFirst,
        enable_llm_cache: enableCache,
        ollama_base_url: ollamaUrl.trim() || "http://127.0.0.1:11434",
        ollama_model: ollamaModel.trim() || "qwen2.5:7b",
        api_budget_cap_usd: budgetCap.trim() ? Number(budgetCap) : null,
      };
      if (googleKey.trim()) payload.google_ai_studio_key = googleKey.trim();
      if (pixabayKey.trim()) payload.pixabay_api_key = pixabayKey.trim();
      if (stockKey.trim()) payload.stock_api_key = stockKey.trim();
      if (falKey.trim()) payload.fal_api_key = falKey.trim();
      if (ytClientId.trim()) payload.youtube_client_id = ytClientId.trim();
      if (ytClientSecret.trim()) payload.youtube_client_secret = ytClientSecret.trim();
      if (igClientId.trim()) payload.instagram_client_id = igClientId.trim();
      if (igClientSecret.trim()) payload.instagram_client_secret = igClientSecret.trim();

      await apiPost("/api/settings", payload);
      setGoogleKey("");
      setPixabayKey("");
      setStockKey("");
      setFalKey("");
      await loadSettings();
      await runHealthCheck();
      showToast("Settings saved cleanly.", "success");
    } catch (e: any) {
      showToast(e?.message || "Failed to save settings", "error");
    } finally {
      setSaving(false);
    }
  };

  const u = settingsData.usage || {};

  return (
    <div id="view-settings" className="view space-y-5 text-xs pb-8">
      <div className="glass-card p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h3 className="text-xl font-extrabold text-white tracking-tight">Platform Settings &amp; APIs</h3>
          <div className="text-zinc-400 mt-1">
            Token "{settingsData.token || token}" • Mode:{" "}
            {localFirst ? "Local-First ($0 Ollama → Gemini)" : "Cloud-First"}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3 shrink-0">
          <div className="flex items-center gap-1.5 bg-[#09090b] border border-white/10 rounded-lg px-3 py-1.5">
            <span className="text-[11px] text-zinc-400">Workspace Token</span>
            <input
              type="text"
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
              className="bg-transparent text-xs text-teal-300 w-28 focus:outline-none mono"
            />
            <button
              type="button"
              onClick={() => void switchWorkspaceToken(tokenInput)}
              className="text-[11px] px-2.5 py-0.5 rounded-md bg-white/10 text-white font-semibold hover:bg-white/20"
            >
              Switch
            </button>
          </div>
          <button
            type="button"
            disabled={saving}
            onClick={() => void saveAll()}
            className="px-5 py-2.5 rounded-lg bg-teal-400 text-zinc-950 font-bold text-xs hover:bg-teal-300"
          >
            {saving ? "Saving..." : "Save Configuration"}
          </button>
        </div>
      </div>

      {/* Engine Health Diagnostics */}
      <div className="glass-card p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-white/10">
          <div>
            <div className="text-sm font-extrabold text-white uppercase tracking-wider flex items-center gap-2">
              <span>Engine Health Diagnostics</span>
              <span className="text-[11px] mono px-2 py-0.5 rounded-full bg-teal-500/15 border border-teal-500/30 text-teal-300">
                {healthBadge}
              </span>
            </div>
            <p className="text-zinc-400 mt-1">
              Local $0 engines (Ollama, Edge-TTS, Whisper, FFmpeg GPU, HyperFrames, Revideo, Instant Video) &amp; APIs.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void runHealthCheck()}
            className="px-4 py-2 rounded-lg bg-white/5 border border-teal-500/35 text-teal-300 font-semibold hover:bg-teal-500/15 shrink-0"
          >
            Test All Connections
          </button>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
          {healthChecks.map((c, idx) => (
            <div
              key={idx}
              className={`p-3 rounded-xl border flex items-start justify-between gap-2 ${
                c.ready ? "bg-emerald-500/[0.06] border-emerald-500/25" : "bg-[#09090b] border-white/10"
              }`}
            >
              <div className="min-w-0">
                <div className="font-bold text-white truncate">{c.name}</div>
                <div className="text-[11px] text-zinc-400 mono truncate mt-0.5">{c.detail}</div>
              </div>
              <span className="shrink-0 text-sm">{c.ready ? "✅" : "⚪"}</span>
            </div>
          ))}
        </div>
      </div>

      {/* Connected YouTube & Social Channels */}
      <div id="settingsSocialCard" className="glass-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3 pb-2 border-b border-white/10">
          <div>
            <div className="text-sm font-extrabold text-white uppercase tracking-wider">YouTube Channel Sync</div>
            <p className="text-zinc-400 mt-0.5">
              Sync live channel analytics and fetch your latest uploaded video into the Home Latest Live section.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {socialStatus?.youtube?.connected ? (
              <button
                id="btnSettingsSyncYt"
                type="button"
                disabled={syncingSocial}
                onClick={() => void handleSyncYoutube()}
                className="px-4 py-2 rounded-lg bg-teal-400 text-zinc-950 font-bold text-xs hover:bg-teal-300"
              >
                {syncingSocial ? "Syncing..." : "↻ Sync YouTube Now"}
              </button>
            ) : (
              <button
                id="btnSettingsConnectYt"
                type="button"
                onClick={() => void handleConnectYoutube()}
                className="px-4 py-2 rounded-lg bg-rose-500/20 border border-rose-400/45 text-rose-200 font-bold text-xs hover:bg-rose-500/30"
              >
                Connect YouTube Channel
              </button>
            )}
          </div>
        </div>
        {socialStatus?.youtube?.connected ? (
          <div className="flex flex-wrap items-center justify-between gap-3 text-xs glass-card-inner p-3">
            <div className="flex items-center gap-2.5 min-w-0">
              <img
                src={socialStatus.youtube.avatar_url || "/static/distributed_craft_logo.png"}
                alt="Channel"
                className="w-8 h-8 rounded-full border border-white/10 shrink-0"
              />
              <div className="min-w-0">
                <div className="font-bold text-white truncate">{socialStatus.youtube.account_name || "YouTube Channel"}</div>
                <div className="text-[11px] text-zinc-400">
                  {Number(socialStatus.youtube.subscribers || 0).toLocaleString()} subscribers •{" "}
                  {Number(socialStatus.youtube.total_videos || 0).toLocaleString()} videos
                </div>
              </div>
            </div>
            {socialStatus.youtube.recent_videos?.[0] && (
              <div className="text-[11px] text-teal-300 font-semibold truncate max-w-md">
                Latest Upload: {socialStatus.youtube.recent_videos[0].title}
              </div>
            )}
          </div>
        ) : (
          <div className="text-xs text-zinc-400">Save YouTube OAuth Client ID &amp; Secret below, then click Connect YouTube Channel.</div>
        )}
      </div>

      {/* API Keys & OAuth */}
      <div className="glass-card p-5 space-y-4">
        <div className="text-sm font-extrabold text-white uppercase tracking-wider border-b border-white/10 pb-2">
          API Keys &amp; Channel OAuth
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block font-bold text-zinc-200 text-[11px] mb-1">
              Google AI Studio Key ({settingsData.has_google_ai_studio_key ? settingsData.google_masked : "Not set"})
            </label>
            <input
              type="password"
              value={googleKey}
              onChange={(e) => setGoogleKey(e.target.value)}
              placeholder="AIza... (leave blank to keep saved)"
              className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
            />
          </div>
          <div>
            <label className="block font-bold text-zinc-200 text-[11px] mb-1">
              Pixabay Key ({settingsData.has_pixabay_key ? settingsData.pixabay_masked : "Not set"})
            </label>
            <input
              type="password"
              value={pixabayKey}
              onChange={(e) => setPixabayKey(e.target.value)}
              placeholder="Pixabay stock key..."
              className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
            />
          </div>
          <div>
            <label className="block font-bold text-zinc-200 text-[11px] mb-1">
              Stock Bay / Pexels Key ({settingsData.has_stock_key ? settingsData.stock_masked : "Not set"})
            </label>
            <input
              type="password"
              value={stockKey}
              onChange={(e) => setStockKey(e.target.value)}
              placeholder="Pexels free API key..."
              className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
            />
          </div>
          <div>
            <label className="block font-bold text-zinc-200 text-[11px] mb-1">
              fal.ai API Key ({settingsData.has_fal_key ? settingsData.fal_masked : "Not set"})
            </label>
            <input
              type="password"
              value={falKey}
              onChange={(e) => setFalKey(e.target.value)}
              placeholder="fal_... (optional)"
              className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
            />
          </div>
          <div>
            <label className="block text-zinc-300 font-medium mb-1">YouTube OAuth Client ID</label>
            <input
              type="text"
              value={ytClientId}
              onChange={(e) => setYtClientId(e.target.value)}
              placeholder="...apps.googleusercontent.com"
              className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
            />
          </div>
          <div>
            <label className="block text-zinc-300 font-medium mb-1">YouTube OAuth Client Secret</label>
            <input
              type="password"
              value={ytClientSecret}
              onChange={(e) => setYtClientSecret(e.target.value)}
              placeholder="GOCSPX-..."
              className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
            />
          </div>
          <div>
            <label className="block text-zinc-300 font-medium mb-1">Instagram / Meta App ID</label>
            <input
              type="text"
              value={igClientId}
              onChange={(e) => setIgClientId(e.target.value)}
              placeholder="Meta App ID..."
              className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
            />
          </div>
          <div>
            <label className="block text-zinc-300 font-medium mb-1">Instagram / Meta App Secret</label>
            <input
              type="password"
              value={igClientSecret}
              onChange={(e) => setIgClientSecret(e.target.value)}
              placeholder="Meta App Secret..."
              className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
            />
          </div>
        </div>
      </div>

      {/* Local-First & Credit Guard */}
      <div className="glass-card p-5 space-y-4">
        <div className="text-sm font-extrabold text-white uppercase tracking-wider border-b border-white/10 pb-2">
          Local-First &amp; API Credit Guard
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <label className="glass-card-inner p-4 flex items-start justify-between gap-3 cursor-pointer">
            <div>
              <div className="font-bold text-white">Local-First Cascade (Ollama First)</div>
              <div className="text-[11px] text-zinc-400 mt-1">Tries local Ollama before escalating to Google AI Studio.</div>
            </div>
            <input
              type="checkbox"
              checked={localFirst}
              onChange={(e) => setLocalFirst(e.target.checked)}
              className="mt-1 h-4 w-4 accent-teal-400"
            />
          </label>
          <label className="glass-card-inner p-4 flex items-start justify-between gap-3 cursor-pointer">
            <div>
              <div className="font-bold text-white">Smart Response Cache ($0 Repeat Hits)</div>
              <div className="text-[11px] text-zinc-400 mt-1">Caches identical LLM prompts for 24 hours.</div>
            </div>
            <input
              type="checkbox"
              checked={enableCache}
              onChange={(e) => setEnableCache(e.target.checked)}
              className="mt-1 h-4 w-4 accent-teal-400"
            />
          </label>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label className="block font-bold text-zinc-200 text-[11px] mb-1">API Budget Cap ($ USD)</label>
            <input
              type="number"
              step="0.05"
              min="0"
              value={budgetCap}
              onChange={(e) => setBudgetCap(e.target.value)}
              placeholder="e.g. 0.50"
              className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
            />
          </div>
          <div>
            <label className="block font-bold text-zinc-200 text-[11px] mb-1">Ollama Base URL</label>
            <input
              type="text"
              value={ollamaUrl}
              onChange={(e) => setOllamaUrl(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs mono"
            />
          </div>
          <div>
            <label className="block font-bold text-zinc-200 text-[11px] mb-1">Ollama Local Model</label>
            <input
              type="text"
              value={ollamaModel}
              onChange={(e) => setOllamaModel(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs mono"
            />
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
          <div className="glass-card-inner p-3">
            <div className="text-[10px] text-zinc-400 uppercase font-semibold">LLM Calls</div>
            <div className="text-base font-extrabold text-white mono mt-0.5">{Number(u.total_calls || 0).toLocaleString()}</div>
          </div>
          <div className="glass-card-inner p-3">
            <div className="text-[10px] text-zinc-400 uppercase font-semibold">Cache Hits ($0)</div>
            <div className="text-base font-extrabold text-emerald-400 mono mt-0.5">{Number(u.cache_hits || 0).toLocaleString()}</div>
          </div>
          <div className="glass-card-inner p-3">
            <div className="text-[10px] text-zinc-400 uppercase font-semibold">Est. Cloud Spend</div>
            <div className="text-base font-extrabold text-amber-300 mono mt-0.5">${Number(u.total_cost_usd || 0).toFixed(4)}</div>
          </div>
          <div className="glass-card-inner p-3">
            <div className="text-[10px] text-zinc-400 uppercase font-semibold">Est. Local Savings</div>
            <div className="text-base font-extrabold text-teal-300 mono mt-0.5">${Number(u.estimated_savings_usd || 0).toFixed(4)}</div>
          </div>
        </div>
      </div>
    </div>
  );
};
