import React from "react";
import { Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { COLORS, FONTS, springProgress } from "../theme";
import type { RemotionSceneSpec } from "../types";

interface SectionChromeProps {
  badge: string;
  logoFile?: string;
  showWatermark?: boolean;
  isVertical: boolean;
}

export const SectionChrome: React.FC<SectionChromeProps> = ({
  badge,
  logoFile = "distributed_craft_logo.png",
  showWatermark = true,
  isVertical,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = springProgress(frame, fps, 0);
  const translateY = interpolate(pop, [0, 1], [-10, 0]);

  return (
    <>
      <div
        style={{
          position: "absolute",
          top: isVertical ? 36 : 38,
          left: isVertical ? 36 : 56,
          display: "inline-flex",
          alignItems: "center",
          gap: 10,
          padding: "9px 18px",
          borderRadius: 999,
          backgroundColor: "rgba(17, 24, 39, 0.88)",
          border: `1px solid ${COLORS.border}`,
          boxShadow: "0 8px 24px rgba(0, 0, 0, 0.35)",
          transform: `translateY(${translateY}px)`,
          opacity: pop,
          pointerEvents: "none",
          zIndex: 40,
        }}
      >
        <span
          style={{
            width: 8,
            height: 8,
            borderRadius: "50%",
            backgroundColor: COLORS.cyan,
            boxShadow: `0 0 12px ${COLORS.cyan}`,
          }}
        />
        <span
          style={{
            fontFamily: FONTS.mono,
            fontSize: isVertical ? 15 : 16,
            fontWeight: 600,
            letterSpacing: "0.08em",
            color: COLORS.slate,
          }}
        >
          {badge}
        </span>
      </div>

      {showWatermark && logoFile && (
        <div
          style={{
            position: "absolute",
            right: 28,
            bottom: 24,
            pointerEvents: "none",
            zIndex: 80,
          }}
        >
          <Img
            src={staticFile(logoFile)}
            style={{
              width: 46,
              height: 46,
              borderRadius: "50%",
              objectFit: "cover",
              border: "1.5px solid rgba(102, 252, 241, 0.48)",
              boxShadow: "0 4px 16px rgba(0, 0, 0, 0.45)",
              opacity: 0.9,
              display: "block",
            }}
          />
        </div>
      )}
    </>
  );
};

interface ProgressBarProps {
  scenes: RemotionSceneSpec[];
  totalFrames: number;
}

export const ProgressBar: React.FC<ProgressBarProps> = ({ scenes, totalFrames }) => {
  const frame = useCurrentFrame();
  const pct = interpolate(frame, [0, Math.max(1, totalFrames)], [0, 100], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  let cumulative = 0;
  const ticks = scenes.slice(0, -1).map((s) => {
    cumulative += s.durationInFrames;
    return (cumulative / Math.max(1, totalFrames)) * 100;
  });

  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        bottom: 0,
        height: 6,
        backgroundColor: "rgba(31, 41, 55, 0.85)",
        zIndex: 50,
      }}
    >
      <div
        style={{
          width: `${pct}%`,
          height: "100%",
          background: `linear-gradient(90deg, ${COLORS.cyan} 0%, ${COLORS.emerald} 100%)`,
          boxShadow: "0 0 14px rgba(56, 189, 248, 0.55)",
        }}
      />
      {ticks.map((leftPct, i) => (
        <div
          key={i}
          style={{
            position: "absolute",
            left: `${leftPct}%`,
            top: 0,
            bottom: 0,
            width: 2,
            backgroundColor: COLORS.bg,
          }}
        />
      ))}
    </div>
  );
};

