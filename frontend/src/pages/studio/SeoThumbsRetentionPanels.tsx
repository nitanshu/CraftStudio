import React, { useRef, useState } from "react";
import { apiPost, apiUpload } from "../../api/client";
import { useStudio } from "../../context/StudioContext";

export const SeoSuggestPanel: React.FC = () => {
  const { plan, qaSlug, setQaSlug, showView, showToast } = useStudio();
  const [seoResult, setSeoResult] = useState<any>(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const runSeo = async (overrideSlug?: string) => {
    const slug = overrideSlug || qaSlug || plan?.slug;
    if (!slug) return showToast("Upload a video first or generate one in Studio Pro.", "warning");
    setBusy(true);
    try {
      const res = await apiPost<any>("/api/module9/suggest_metadata", { slug, hint_topic: plan?.topic || "" });
      setSeoResult(res);
    } catch (e: any) {
      showToast(e?.message || "SEO generation failed", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div id="view-seo" className="view glass-card p-5 space-y-4">
      <div className="glass-card-inner p-3.5 space-y-2.5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <div className="text-xs font-bold text-teal-300 uppercase tracking-wider">
              Video Review → Title, Description &amp; SEO Suggester
            </div>
            <div className="text-[11px] text-zinc-400">
              AI reviews video audio and suggests topic names, YouTube titles, descriptions &amp; tags.
            </div>
          </div>
          <span className="text-[11px] mono text-zinc-400">Target: {qaSlug || plan?.slug || "Active Video"}</span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={fileRef}
            type="file"
            accept="video/mp4"
            className="hidden"
            onChange={async (e) => {
              const f = e.target.files?.[0];
              if (!f) return;
              const fd = new FormData();
              fd.append("file", f);
              const res = await apiUpload<any>("/api/module7/upload", fd);
              setQaSlug(res.slug);
              setPreviewUrl(res.video_url);
              await runSeo(res.slug);
            }}
          />
          <button
            type="button"
            onClick={() => fileRef.current?.click()}
            className="px-3.5 py-1.5 rounded-lg bg-white/10 hover:bg-white/15 text-white font-semibold text-xs"
          >
            ⬆ Upload Video to Review
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void runSeo()}
            className="px-4 py-1.5 rounded-lg bg-teal-400 text-zinc-950 font-semibold text-xs hover:bg-teal-300"
          >
            {busy ? "Reviewing..." : "Suggest Topic, Title & Description"}
          </button>
        </div>
        {previewUrl && <video controls className="w-full max-h-44 rounded-lg bg-black mt-2" src={previewUrl} />}
      </div>

      {seoResult && (
        <div className="space-y-3 text-xs">
          <div className="glass-card-inner p-3.5 space-y-2">
            <div className="flex items-center justify-between">
              <span className="font-bold text-teal-300">
                Detected Topic: <span className="text-white">{seoResult.detected_topic}</span>
              </span>
              <button
                type="button"
                onClick={() => showView("thumbs", "tools")}
                className="px-3 py-1 rounded bg-amber-400 text-zinc-950 font-semibold text-[11px]"
              >
                Open Thumbnail Studio →
              </button>
            </div>
            {(seoResult.titles || []).map((t: any, idx: number) => (
              <div
                key={idx}
                className="flex items-center justify-between gap-2 p-2 rounded bg-[#09090b] border border-white/5"
              >
                <div>
                  <span className="text-[10px] text-teal-300 uppercase mr-2">[{t.style}]</span>
                  <strong className="text-white">{t.title}</strong>
                </div>
                <button
                  type="button"
                  onClick={() => navigator.clipboard?.writeText(t.title)}
                  className="px-2 py-0.5 rounded bg-white/10 text-zinc-200 text-[11px]"
                >
                  Copy
                </button>
              </div>
            ))}
          </div>
          <div className="glass-card-inner p-3.5 space-y-2">
            <pre className="whitespace-pre-wrap text-zinc-300 bg-[#09090b] p-2.5 rounded border border-white/5">
              {seoResult.youtube_description}
            </pre>
            <div className="text-zinc-400">
              <strong className="text-zinc-200">Tags:</strong> {seoResult.youtube_tags}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export const ThumbnailsPanel: React.FC = () => {
  const { plan, qaSlug, setQaSlug, showToast } = useStudio();
  const [headline, setHeadline] = useState(plan?.topic || "");
  const [subtext, setSubtext] = useState("SYSTEM DESIGN");
  const [source, setSource] = useState("auto");
  const [thumbs, setThumbs] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const runThumbs = async (overrideSlug?: string) => {
    const slug = overrideSlug || qaSlug || plan?.slug || "custom_thumbnails";
    setBusy(true);
    try {
      const res = await apiPost<any>("/api/module10/thumbnails", {
        slug,
        headline: headline.trim() || plan?.topic || "System Design Architecture",
        subtext: subtext.trim() || "SYSTEM DESIGN",
        source,
      });
      setThumbs(res.thumbnails || []);
    } catch (e: any) {
      showToast(e?.message || "Thumbnail generation failed", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div id="view-thumbs" className="view glass-card p-5 space-y-4">
      <div className="glass-card-inner p-3.5 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <div className="text-xs font-bold text-amber-300 uppercase tracking-wider">
              Thumbnail Studio (AI + Web Stock — Fresh 3 Options Every Click)
            </div>
            <div className="text-[11px] text-zinc-400">
              Uses Pollinations Flux / Gemini Image / Pixabay / Stock Bay at 1280×720.
            </div>
          </div>
          <span className="text-[11px] mono text-zinc-400">Target: {qaSlug || plan?.slug || "Active Video"}</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
          <input
            type="text"
            value={headline}
            onChange={(e) => setHeadline(e.target.value)}
            placeholder="Thumbnail headline (e.g. Redis Cluster Failover)"
            className="px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
          />
          <input
            type="text"
            value={subtext}
            onChange={(e) => setSubtext(e.target.value)}
            placeholder="Badge text (e.g. SYSTEM DESIGN)"
            className="px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
          />
          <select
            value={source}
            onChange={(e) => setSource(e.target.value)}
            className="px-3 py-2 rounded-lg bg-[#09090b] border border-white/10 text-xs"
          >
            <option value="auto">Smart AI Cascade</option>
            <option value="pollinations">Pollinations AI Agent (Free Unlimited)</option>
            <option value="gemini_image">Google AI Studio Image</option>
            <option value="pixabay">Pixabay Stock</option>
            <option value="stock_bay">Stock Bay / Pexels</option>
            <option value="video_frames">Local Video Keyframes Only</option>
          </select>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={fileRef}
            type="file"
            accept="video/mp4"
            className="hidden"
            onChange={async (e) => {
              const f = e.target.files?.[0];
              if (!f) return;
              const fd = new FormData();
              fd.append("file", f);
              const res = await apiUpload<any>("/api/module7/upload", fd);
              setQaSlug(res.slug);
              await runThumbs(res.slug);
            }}
          />
          <button
            type="button"
            onClick={() => fileRef.current?.click()}
            className="px-3.5 py-1.5 rounded-lg bg-white/10 hover:bg-white/15 text-white font-semibold text-xs"
          >
            ⬆ Upload Video
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void runThumbs()}
            className="px-4 py-1.5 rounded-lg bg-amber-400 text-zinc-950 font-semibold text-xs hover:bg-amber-300"
          >
            {busy ? "Generating..." : "Generate New Set of 3 Thumbnails"}
          </button>
        </div>
      </div>

      {thumbs.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          {thumbs.map((th, i) => (
            <div key={i} className="glass-card-inner p-3 space-y-2">
              <div className="font-bold text-amber-300 text-xs truncate">{th.name}</div>
              <img src={th.url} alt={th.name} className="w-full rounded-lg border border-white/10" />
              <a
                href={th.url}
                download
                className="block text-center py-1.5 rounded bg-amber-400 text-zinc-950 font-semibold text-xs hover:bg-amber-300"
              >
                Download PNG
              </a>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export const RetentionPanel: React.FC = () => {
  const { plan, contextTopic, showToast } = useStudio();
  const [scriptText, setScriptText] = useState("");
  const [report, setReport] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  const simulate = async () => {
    setBusy(true);
    try {
      const res = await apiPost("/api/retention/simulate", {
        topic: plan?.topic || contextTopic,
        script_text: scriptText,
        slug: plan?.slug || "",
      });
      setReport(res);
    } catch (e: any) {
      showToast(e?.message || "Simulation failed", "error");
    } finally {
      setBusy(false);
    }
  };

  const autofix = async () => {
    setBusy(true);
    try {
      const res = await apiPost<any>("/api/retention/autofix", {
        topic: plan?.topic || contextTopic,
        script_text: scriptText,
        slug: plan?.slug || "",
      });
      setScriptText(res.rewritten_script || "");
      setReport(res.after);
      showToast(
        `Retention boosted: ${res.before?.overall_retention_score} → ${res.after?.overall_retention_score}`,
        "success"
      );
    } catch (e: any) {
      showToast(e?.message || "Autofix failed", "error");
    } finally {
      setBusy(false);
    }
  };

  const pts = (report?.retention_curve || [])
    .map((p: any, idx: number) => `${idx * 52},${100 - p.retention_pct}`)
    .join(" ");

  return (
    <div id="view-retention" className="view glass-card p-5 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <div className="text-sm font-bold text-amber-300">5-Persona Retention Simulator</div>
          <p className="text-xs text-zinc-400">
            Predicts 3s hook hold, drop-off timestamps, and auto-rewrites weak openings before rendering.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => void simulate()}
            className="px-3.5 py-2 rounded-lg bg-amber-400 text-zinc-950 font-semibold text-xs"
          >
            Simulate Retention
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void autofix()}
            className="px-3.5 py-2 rounded-lg bg-emerald-400 text-zinc-950 font-semibold text-xs"
          >
            1-Click Auto-Fix
          </button>
        </div>
      </div>

      <textarea
        rows={5}
        value={scriptText}
        onChange={(e) => setScriptText(e.target.value)}
        placeholder="Paste any draft script here (or leave blank to evaluate your active Script & Prompts project)..."
        className="w-full p-3 rounded-lg bg-[#09090b] border border-white/10 text-xs text-zinc-100"
      />

      {report && (
        <div className="space-y-3 text-xs">
          <div className="grid grid-cols-3 gap-3">
            <div className="glass-card-inner p-3">
              <div className="text-zinc-400">Overall Score</div>
              <div className="text-xl font-extrabold text-amber-300">{report.overall_retention_score}/100</div>
            </div>
            <div className="glass-card-inner p-3">
              <div className="text-zinc-400">3s Hook Hold</div>
              <div className="text-xl font-extrabold text-teal-300">{report.predicted_3s_hold_pct}%</div>
            </div>
            <div className="glass-card-inner p-3">
              <div className="text-zinc-400">Avg View %</div>
              <div className="text-xl font-extrabold text-emerald-300">{report.predicted_avg_view_pct}%</div>
            </div>
          </div>
          <div className="glass-card-inner p-3 space-y-2">
            <div className="font-bold text-teal-300">Retention Curve • {report.viral_verdict}</div>
            {pts && (
              <svg viewBox="0 0 320 105" className="w-full h-24">
                <polyline fill="none" stroke="#2dd4bf" strokeWidth="3" points={pts} />
              </svg>
            )}
            <div className="text-zinc-300">
              <strong>Optimized Hook:</strong> {report.optimized_hook}
            </div>
          </div>
          <div className="space-y-2">
            {(report.persona_verdicts || []).map((p: any, idx: number) => (
              <div key={idx} className="glass-card-inner p-3">
                <div className="font-bold text-white">
                  {p.persona_name} <span className="text-teal-300">(Hook {p.hook_score}%)</span>
                </div>
                <div className="text-zinc-400 mt-1">{p.drop_off_reason}</div>
                <div className="text-emerald-300 mt-1">Fix: {p.exact_fix}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
