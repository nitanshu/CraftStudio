import React, { useEffect, useState } from "react";
import { apiGet } from "../api/client";
import { useStudio } from "../context/StudioContext";
import { fmtLibraryDate } from "../utils/format";

export const ActivitiesPage: React.FC = () => {
  const { loadSavedProjectBySlug, setContextTopic, showView, refreshTick } = useStudio();
  const [activities, setActivities] = useState<any[]>([]);
  const [metaText, setMetaText] = useState("Loading...");

  const load = async () => {
    try {
      const data = await apiGet<any>("/api/activities?limit=30");
      setActivities(data.activities || []);
      setMetaText(`Token: ${data.user?.token || "default"} • Saved activities: ${data.count || 0}`);
    } catch {}
  };

  useEffect(() => {
    void load();
  }, [refreshTick]);

  return (
    <div id="view-activities" className="view glass-card p-5 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <div className="text-sm font-bold text-sky-300">Activity Vault</div>
          <div className="text-xs text-zinc-400 mt-0.5">{metaText}</div>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-xs text-sky-300 hover:bg-white/10"
        >
          ↻ Refresh
        </button>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs">
        {activities.length ? (
          activities.map((a) => (
            <div key={a.id} className="glass-card-inner p-3 flex items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="font-bold text-sky-300 truncate">
                  {a.module} • {a.action}
                </div>
                <div className="text-zinc-300 truncate">{a.topic_or_context || a.slug || "-"}</div>
                <div className="text-[10px] text-zinc-500">{fmtLibraryDate(a.created_at)}</div>
              </div>
              {(a.module === "module3_script" || a.module === "module1_trends") && (
                <button
                  type="button"
                  onClick={() => {
                    if (a.slug) void loadSavedProjectBySlug(a.slug, "3");
                    else {
                      setContextTopic(a.topic_or_context || "System Design");
                      showView("1", "tools");
                    }
                  }}
                  className="px-2.5 py-1 rounded bg-sky-500/15 border border-sky-500/40 text-sky-300 text-[11px] shrink-0"
                >
                  Load
                </button>
              )}
            </div>
          ))
        ) : (
          <div className="text-zinc-400">No activities recorded yet.</div>
        )}
      </div>
    </div>
  );
};
