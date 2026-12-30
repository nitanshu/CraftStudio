import { interpolate, spring } from "remotion";

export const COLORS = {
  bg: "#0B0F19",
  card: "#111827",
  cardElevated: "#161F31",
  border: "#1F2937",
  borderStrong: "#334155",
  cyan: "#38BDF8",
  emerald: "#34D399",
  amber: "#FBBF24",
  slate: "#94A3B8",
  white: "#F8FAFC",
} as const;

export const FONTS = {
  heading: '"Plus Jakarta Sans", "Inter", "Noto Sans", "Noto Sans Devanagari", system-ui, -apple-system, sans-serif',
  body: '"Inter", "Plus Jakarta Sans", "Noto Sans", "Noto Sans Devanagari", system-ui, -apple-system, sans-serif',
  mono: '"JetBrains Mono", "Noto Sans Devanagari", ui-monospace, SFMono-Regular, Menlo, monospace',
} as const;

export const SPRING_CONFIG = {
  damping: 18,
  stiffness: 120,
  mass: 0.9,
} as const;

export function springProgress(frame: number, fps: number, delay = 0): number {
  return spring({
    frame: Math.max(0, frame - delay),
    fps,
    config: SPRING_CONFIG,
  });
}

export function easeOutProgress(frame: number, startFrame: number, durationFrames: number): number {
  if (durationFrames <= 0) return 1;
  const t = Math.min(1, Math.max(0, (frame - startFrame) / durationFrames));
  return 1 - Math.pow(1 - t, 3);
}

export function fadeWindow(
  frame: number,
  enterStart: number,
  enterDur = 14,
  exitStart?: number,
  exitDur = 16
): number {
  const fadeIn = interpolate(frame, [enterStart, enterStart + enterDur], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  if (exitStart === undefined) return fadeIn;
  const fadeOut = interpolate(frame, [exitStart, exitStart + exitDur], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  return Math.min(fadeIn, fadeOut);
}

export function ambientPulse(frame: number, period = 90, min = 0.9, max = 1.0): number {
  const phase = ((frame % period) / period) * Math.PI * 2;
  return min + ((Math.sin(phase) + 1) / 2) * (max - min);
}

