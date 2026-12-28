import React from "react";

interface MomentumSeries {
  categories: string[];
  searches: number[];
  gaps: number[];
  scripts: number[];
  fixes: number[];
}

export const MomentumChart: React.FC<{ data?: MomentumSeries | null }> = ({ data }) => {
  const cats = data?.categories || ["Today"];
  const sArr = (data?.searches || [0]).map(Number);
  const gArr = (data?.gaps || [0]).map(Number);
  const scArr = (data?.scripts || [0]).map(Number);
  const fArr = (data?.fixes || [0]).map(Number);

  const combined = cats.map((_, i) => (sArr[i] || 0) + (gArr[i] || 0) + (scArr[i] || 0) + (fArr[i] || 0));
  const maxV = Math.max(1, ...combined);
  const w = 360;
  const h = 112;
  const padX = 14;
  const padY = 14;

  const pts = combined.map((v, i) => {
    const x = combined.length === 1 ? w / 2 : padX + (i / (combined.length - 1)) * (w - padX * 2);
    const y = h - padY - (v / maxV) * (h - padY * 2);
    return [Math.round(x), Math.round(y)];
  });

  const lineD =
    pts.length === 1
      ? `M 14 ${pts[0][1]} L 346 ${pts[0][1]}`
      : pts.map((p, i) => `${i === 0 ? "M" : "L"} ${p[0]} ${p[1]}`).join(" ");
  const areaD = `${lineD} L ${pts[pts.length - 1][0]} ${h} L ${pts[0][0]} ${h} Z`;

  const totS = sArr.reduce((a, b) => a + b, 0);
  const totSc = scArr.reduce((a, b) => a + b, 0);
  const totF = fArr.reduce((a, b) => a + b, 0);

  return (
    <div id="dashChart" className="w-full h-44 flex flex-col justify-between space-y-2">
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-28 rounded-lg bg-[#07090e] border border-white/[0.06] p-1">
        <defs>
          <linearGradient id="dashSvgGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#66fcf1" stopOpacity="0.32" />
            <stop offset="100%" stopColor="#10b981" stopOpacity="0.01" />
          </linearGradient>
        </defs>
        <path d={areaD} fill="url(#dashSvgGrad)" />
        <path d={lineD} fill="none" stroke="#66fcf1" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
        {pts.map((p, i) => (
          <circle key={i} cx={p[0]} cy={p[1]} r="3" fill="#10b981" stroke="#07080c" strokeWidth="1.5" />
        ))}
      </svg>
      <div className="grid grid-cols-3 gap-2 text-[11px]">
        <div className="glass-card-inner p-2">
          <span className="text-zinc-400 block">Searches</span>
          <strong className="text-teal-300 text-sm tabular-nums">{totS}</strong>
        </div>
        <div className="glass-card-inner p-2">
          <span className="text-zinc-400 block">Scripts</span>
          <strong className="text-amber-300 text-sm tabular-nums">{totSc}</strong>
        </div>
        <div className="glass-card-inner p-2">
          <span className="text-zinc-400 block">QA Fixed</span>
          <strong className="text-emerald-300 text-sm tabular-nums">{totF}</strong>
        </div>
      </div>
    </div>
  );
};

export const MyDataMetricsChart: React.FC<{
  counts: {
    searches: number;
    selected_gaps: number;
    my_projects: number;
    analyzer_runs: number;
    pipeline_jobs: number;
  };
}> = ({ counts }) => {
  const items = [
    { label: "Searches", value: counts.searches, color: "#2dd4bf" },
    { label: "Clicked Gaps", value: counts.selected_gaps, color: "#10b981" },
    { label: "My Projects", value: counts.my_projects, color: "#38bdf8" },
    { label: "Analyzer Runs", value: counts.analyzer_runs, color: "#a78bfa" },
    { label: "Pipeline Runs", value: counts.pipeline_jobs, color: "#fbbf24" },
  ];
  const maxV = Math.max(1, ...items.map((i) => i.value));

  return (
    <div id="myDataMetricsChart" className="w-full h-56 grid grid-cols-5 gap-3 items-end pt-6 pb-2 px-2">
      {items.map((it) => {
        const hPct = Math.max(8, Math.round((it.value / maxV) * 100));
        return (
          <div key={it.label} className="flex flex-col items-center gap-1.5 h-full justify-end">
            <span className="mono text-xs font-bold text-white tabular-nums">{it.value}</span>
            <div className="w-full max-w-[54px] flex-1 flex items-end">
              <div
                className="w-full rounded-t-lg transition-all duration-300"
                style={{ height: `${hPct}%`, backgroundColor: it.color }}
              />
            </div>
            <span className="text-[10.5px] text-zinc-400 text-center truncate w-full">{it.label}</span>
          </div>
        );
      })}
    </div>
  );
};
