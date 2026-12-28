import React from "react";
import type { VideoReviewReport } from "../../types/studio";

export const VideoReviewStrip: React.FC<{ review?: VideoReviewReport | null }> = ({ review }) => {
  if (!review || !review.ok) return null;
  const passed = review.passed !== false && !(review.issues || []).length;
  const frames = (review.frames || []).slice(0, 4);

  return (
    <div
      className={`mt-3 p-3 rounded-xl bg-[#09090b] border ${
        passed ? "border-emerald-500/35" : "border-amber-500/45"
      } space-y-2.5`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className={`text-xs font-extrabold ${passed ? "text-emerald-300" : "text-amber-300"}`}>
          Automated Video Quality Review • Score {review.score ?? 0}/100
        </div>
        <div className="flex flex-wrap gap-1.5 text-[10px] mono text-zinc-300">
          <span className="px-2 py-0.5 rounded bg-white/5 border border-white/10">
            Visual Change: {review.visual_diversity_pct ?? 0}%
          </span>
          <span className="px-2 py-0.5 rounded bg-white/5 border border-white/10">
            {review.scene_count || 0} scenes (~{review.avg_seconds_per_scene || 0}s/scene)
          </span>
          <span className="px-2 py-0.5 rounded bg-white/5 border border-white/10">
            {review.width || 0}×{review.height || 0} • {review.duration || 0}s
          </span>
        </div>
      </div>

      {(review.issues || []).length ? (
        <ul className="text-[11px] text-amber-200 space-y-0.5">
          {(review.issues || []).map((iss, idx) => (
            <li key={idx}>• {iss}</li>
          ))}
        </ul>
      ) : (
        <div className="text-[11px] text-emerald-300">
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
              className="block rounded-lg overflow-hidden border border-white/10 hover:border-teal-400 bg-black"
            >
              <img src={fr.url} alt={`Review ${fr.timestamp}s`} className="w-full h-24 object-cover" />
              <div className="px-1.5 py-0.5 text-[9px] mono text-zinc-400 bg-black/80">{fr.timestamp}s</div>
            </a>
          ))}
        </div>
      )}
    </div>
  );
};
