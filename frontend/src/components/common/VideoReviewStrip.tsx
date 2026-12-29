import React from "react";
import type { VideoReviewReport } from "../../types/studio";

export const VideoReviewStrip: React.FC<{ review?: VideoReviewReport | null }> = ({ review }) => {
  if (!review || !review.ok) return null;
  const passed = review.passed !== false && !(review.issues || []).length;
  const frames = (review.frames || []).slice(0, 4);

  return (
    <div
      className={`mt-3 p-3.5 rounded-xl bg-slate-50 dark:bg-[#09090b] border ${
        passed ? "border-emerald-300 dark:border-emerald-500/35" : "border-amber-300 dark:border-amber-500/45"
      } space-y-2.5`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div
          className={`text-xs font-extrabold ${
            passed ? "text-emerald-700 dark:text-emerald-300" : "text-amber-700 dark:text-amber-300"
          }`}
        >
          Automated Video Quality Review • Score {review.score ?? 0}/100
        </div>
        <div className="flex flex-wrap gap-1.5 text-[10.5px] mono text-slate-700 dark:text-zinc-300">
          <span className="px-2 py-0.5 rounded bg-white dark:bg-white/5 border border-slate-200 dark:border-white/10">
            Visual Change: {review.visual_diversity_pct ?? 0}%
          </span>
          <span className="px-2 py-0.5 rounded bg-white dark:bg-white/5 border border-slate-200 dark:border-white/10">
            {review.scene_count || 0} scenes (~{review.avg_seconds_per_scene || 0}s/scene)
          </span>
          <span className="px-2 py-0.5 rounded bg-white dark:bg-white/5 border border-slate-200 dark:border-white/10">
            {review.width || 0}×{review.height || 0} • {review.duration || 0}s
          </span>
        </div>
      </div>

      {(review.issues || []).length ? (
        <ul className="text-[11px] text-amber-800 dark:text-amber-200 space-y-0.5">
          {(review.issues || []).map((iss, idx) => (
            <li key={idx}>• {iss}</li>
          ))}
        </ul>
      ) : (
        <div className="text-[11px] font-medium text-emerald-700 dark:text-emerald-300">
          ✓ Passed visual motion/diversity ({review.visual_diversity_pct}%), scene pacing (~
          {review.avg_seconds_per_scene}s/scene), and audio checks.
        </div>
      )}

      {frames.length > 0 && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
          {frames.map((fr, i) => (
            <a
              key={i}
              href={fr.url}
              target="_blank"
              rel="noreferrer"
              className="block rounded-lg overflow-hidden border border-slate-200 dark:border-white/10 hover:border-blue-500 bg-white dark:bg-black"
            >
              <img src={fr.url} alt={`Review ${fr.timestamp}s`} className="w-full h-24 object-cover bg-slate-900" />
              <div className="px-2 py-0.5 text-[10px] mono font-semibold text-slate-700 dark:text-zinc-300 bg-slate-100 dark:bg-black/80">
                {fr.timestamp}s
              </div>
            </a>
          ))}
        </div>
      )}
    </div>
  );
};
