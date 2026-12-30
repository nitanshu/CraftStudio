import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { COLORS, FONTS, ambientPulse, springProgress } from "../theme";

interface DonutChartProps {
  percentage: number;
  caption: string;
  color: string;
  delay?: number;
  size?: number;
  focusWeight?: number;
}

export const DonutChart: React.FC<DonutChartProps> = ({
  percentage,
  caption,
  color,
  delay = 0,
  size = 200,
  focusWeight = 0.5,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const prog = springProgress(frame, fps, delay);
  const clamped = Math.max(0, Math.min(1, focusWeight));
  const activeBoost = interpolate(clamped, [0.5, 1], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const dimFactor = interpolate(clamped, [0, 0.5], [0.6, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const cardScale = interpolate(clamped, [0, 0.5, 1], [0.985, 1, 1.03]);
  const strokePulse = ambientPulse(frame + delay, 75, 0.85, 1);
  const glowAlpha = Math.round(activeBoost * 0.34 * 255).toString(16).padStart(2, "0");
  const borderAlpha = Math.round((0.15 + 0.7 * activeBoost) * 255).toString(16).padStart(2, "0");

  const strokeWidth = 18;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const targetRatio = Math.max(0, Math.min(100, percentage)) / 100;
  const dashOffset = circumference * (1 - targetRatio * prog);
  const displayPct = Math.round(percentage * prog);

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        backgroundColor: activeBoost > 0.35 ? COLORS.cardElevated : COLORS.card,
        border: `1.5px solid ${activeBoost > 0.05 ? `${color}${borderAlpha}` : COLORS.border}`,
        borderRadius: 24,
        padding: "30px 28px",
        flex: 1,
        opacity: prog * dimFactor,
        transform: `translateY(${interpolate(prog, [0, 1], [24, 0])}px) scale(${cardScale})`,
        boxShadow:
          activeBoost > 0.05
            ? `0 18px 50px rgba(0, 0, 0, 0.5), 0 0 38px ${color}${glowAlpha}`
            : "0 18px 46px rgba(0, 0, 0, 0.42)",
      }}
    >
      <div style={{ position: "relative", width: size, height: size, marginBottom: 18 }}>
        <svg width={size} height={size} style={{ transform: "rotate(-90deg)", overflow: "visible" }}>
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            stroke={COLORS.border}
            strokeWidth={strokeWidth}
            fill="transparent"
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            stroke={color}
            strokeWidth={strokeWidth + activeBoost * 3}
            strokeLinecap="round"
            fill="transparent"
            strokeDasharray={circumference}
            strokeDashoffset={dashOffset}
            style={{
              opacity: strokePulse,
              filter: `drop-shadow(0 0 ${12 + activeBoost * 10}px ${color}${activeBoost > 0.2 ? "AA" : "66"})`,
            }}
          />
        </svg>

        <div
          style={{
            position: "absolute",
            inset: 0,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontFamily: FONTS.mono,
            fontSize: 50,
            fontWeight: 800,
            color: activeBoost > 0.35 ? color : COLORS.white,
            transform: `scale(${1 + activeBoost * 0.06})`,
          }}
        >
          {displayPct}%
        </div>
      </div>

      <div
        style={{
          fontFamily: FONTS.body,
          fontSize: 21,
          lineHeight: 1.4,
          color: COLORS.white,
          textAlign: "center",
          maxWidth: 380,
        }}
      >
        {caption}
      </div>
    </div>
  );
};

