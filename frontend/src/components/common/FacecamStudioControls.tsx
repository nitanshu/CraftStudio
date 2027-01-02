import React, { useEffect, useRef } from "react";
import { Loader2, Maximize2, Upload, X } from "lucide-react";
import type {
  FacecamBgMode,
  FacecamPosition,
  FacecamSegStatus,
  FacecamShape,
} from "../../hooks/useFacecamProcessor";

const BG_OPTIONS: Array<{ id: FacecamBgMode; label: string }> = [
  { id: "none", label: "Original" },
  { id: "blur_soft", label: "Blur" },
  { id: "blur_strong", label: "Strong Blur" },
  { id: "studio_dark", label: "Studio Dark" },
  { id: "tech_glow", label: "Tech Glow" },
  { id: "warm_office", label: "Warm Office" },
  { id: "custom", label: "Custom Image" },
];

interface FacecamStreamVideoProps {
  stream: MediaStream | null;
  className?: string;
}

export const FacecamStreamVideo: React.FC<FacecamStreamVideoProps> = ({ stream, className = "" }) => {
  const ref = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (el.srcObject !== stream) {
      el.srcObject = stream;
    }
    if (stream) {
      void el.play().catch(() => {});
    }
  }, [stream]);

  return <video ref={ref} muted playsInline autoPlay className={className} />;
};

interface FacecamControlsBarProps {
  bgMode: FacecamBgMode;
  onBgModeChange: (mode: FacecamBgMode) => void;
  customBgUrl: string | null;
  onCustomBgSelect: (file: File) => void;
  shape: FacecamShape;
  onShapeChange: (shape: FacecamShape) => void;
  position?: FacecamPosition;
  onPositionChange?: (pos: FacecamPosition) => void;
  onEnlarge?: () => void;
  segStatus?: FacecamSegStatus;
  compact?: boolean;
}

export const FacecamControlsBar: React.FC<FacecamControlsBarProps> = ({
  bgMode,
  onBgModeChange,
  customBgUrl,
  onCustomBgSelect,
  shape,
  onShapeChange,
  position,
  onPositionChange,
  onEnlarge,
  segStatus = "idle",
  compact = false,
}) => {
  const fileRef = useRef<HTMLInputElement | null>(null);

  const handleFileChange = (file?: File | null) => {
    if (!file) return;
    onCustomBgSelect(file);
    onBgModeChange("custom");
    if (fileRef.current) fileRef.current.value = "";
  };

  return (
    <div className={`space-y-2 ${compact ? "text-[10.5px]" : "text-[11px]"}`}>
      <input
        ref={fileRef}
        type="file"
        accept="image/*"
        className="hidden"
        onChange={(e) => handleFileChange(e.target.files?.[0])}
      />

      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 dark:text-zinc-400 mr-0.5">
          Background:
        </span>
        {BG_OPTIONS.map((opt) => {
          const active = bgMode === opt.id;
          return (
            <button
              key={opt.id}
              type="button"
              onClick={() => {
                if (opt.id === "custom" && !customBgUrl) {
                  fileRef.current?.click();
                  return;
                }
                onBgModeChange(opt.id);
              }}
              className={`px-2.5 py-1 rounded-lg border font-semibold transition ${
                active
                  ? "bg-sky-600 border-sky-600 text-white"
                  : "bg-white hover:bg-slate-100 border-slate-300 text-slate-700 dark:bg-white/5 dark:hover:bg-white/10 dark:border-white/15 dark:text-zinc-200"
              }`}
            >
              {opt.label}
            </button>
          );
        })}
        <button
          type="button"
          onClick={() => fileRef.current?.click()}
          className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-white hover:bg-slate-100 border border-dashed border-sky-400 text-sky-700 dark:bg-sky-500/10 dark:hover:bg-sky-500/20 dark:border-sky-400/50 dark:text-sky-200 font-semibold"
          title="Upload your own background image"
        >
          <Upload className="w-3 h-3" /> {customBgUrl ? "Change Photo" : "Upload BG"}
        </button>

        {segStatus === "loading" && (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-200 font-semibold text-[10px]">
            <Loader2 className="w-3 h-3 animate-spin" /> Loading background AI...
          </span>
        )}
        {segStatus === "fallback" && bgMode !== "none" && (
          <span className="px-2 py-0.5 rounded-full bg-slate-200 text-slate-700 dark:bg-white/10 dark:text-zinc-300 text-[10px]">
            Soft focus fallback active
          </span>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div className="inline-flex items-center gap-1">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 dark:text-zinc-400">
            Shape:
          </span>
          {(["circle", "rounded"] as const).map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => onShapeChange(s)}
              className={`px-2 py-0.5 rounded-md border font-semibold ${
                shape === s
                  ? "bg-slate-900 border-slate-900 text-white dark:bg-white dark:border-white dark:text-zinc-950"
                  : "bg-white dark:bg-black/30 border-slate-300 dark:border-white/15 text-slate-700 dark:text-zinc-300"
              }`}
            >
              {s === "circle" ? "Circle" : "Rounded"}
            </button>
          ))}
        </div>

        {position && onPositionChange && (
          <div className="inline-flex items-center gap-1">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 dark:text-zinc-400">
              Corner:
            </span>
            {(
              [
                ["bottom_left", "Bottom-Left"],
                ["bottom_right", "Bottom-Right"],
              ] as const
            ).map(([p, lbl]) => (
              <button
                key={p}
                type="button"
                onClick={() => onPositionChange(p)}
                className={`px-2 py-0.5 rounded-md border font-semibold ${
                  position === p
                    ? "bg-slate-900 border-slate-900 text-white dark:bg-white dark:border-white dark:text-zinc-950"
                    : "bg-white dark:bg-black/30 border-slate-300 dark:border-white/15 text-slate-700 dark:text-zinc-300"
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>
        )}

        {onEnlarge && (
          <button
            type="button"
            onClick={onEnlarge}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-sky-50 hover:bg-sky-100 border border-sky-300 text-sky-800 dark:bg-sky-500/15 dark:hover:bg-sky-500/25 dark:border-sky-400/40 dark:text-sky-200 font-bold"
          >
            <Maximize2 className="w-3.5 h-3.5" /> Enlarge Preview
          </button>
        )}
      </div>
    </div>
  );
};

interface FacecamEnlargeModalProps {
  open: boolean;
  onClose: () => void;
  stream: MediaStream | null;
  cameraError?: string;
  bgMode: FacecamBgMode;
  onBgModeChange: (mode: FacecamBgMode) => void;
  customBgUrl: string | null;
  onCustomBgSelect: (file: File) => void;
  shape: FacecamShape;
  onShapeChange: (shape: FacecamShape) => void;
  position?: FacecamPosition;
  onPositionChange?: (pos: FacecamPosition) => void;
  segStatus?: FacecamSegStatus;
}

export const FacecamEnlargeModal: React.FC<FacecamEnlargeModalProps> = ({
  open,
  onClose,
  stream,
  cameraError,
  bgMode,
  onBgModeChange,
  customBgUrl,
  onCustomBgSelect,
  shape,
  onShapeChange,
  position,
  onPositionChange,
  segStatus = "idle",
}) => {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl rounded-2xl border border-slate-300 dark:border-white/15 bg-white dark:bg-[#0d1118] shadow-2xl p-5 space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between gap-2">
          <div>
            <h4 className="text-base font-extrabold text-slate-900 dark:text-white">
              Facecam Studio Mirror
            </h4>
            <p className="text-[11px] text-slate-600 dark:text-zinc-400">
              Check your framing, lighting, and background. Changes apply live to both preview and recording.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-lg bg-slate-100 hover:bg-slate-200 dark:bg-white/10 dark:hover:bg-white/20 text-slate-700 dark:text-zinc-200"
            title="Close enlarged preview (Esc)"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex items-center justify-center py-2">
          <div
            className={`w-[320px] h-[320px] sm:w-[440px] sm:h-[440px] overflow-hidden border-4 border-sky-400 shadow-2xl bg-black relative ${
              shape === "circle" ? "rounded-full" : "rounded-3xl"
            }`}
          >
            {stream ? (
              <FacecamStreamVideo stream={stream} className="w-full h-full object-cover scale-x-[-1]" />
            ) : (
              <div className="w-full h-full flex items-center justify-center p-6 text-center text-xs text-zinc-300">
                {cameraError || "Starting camera preview..."}
              </div>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-[#090b10] p-3.5">
          <FacecamControlsBar
            bgMode={bgMode}
            onBgModeChange={onBgModeChange}
            customBgUrl={customBgUrl}
            onCustomBgSelect={onCustomBgSelect}
            shape={shape}
            onShapeChange={onShapeChange}
            position={position}
            onPositionChange={onPositionChange}
            segStatus={segStatus}
          />
        </div>
      </div>
    </div>
  );
};
