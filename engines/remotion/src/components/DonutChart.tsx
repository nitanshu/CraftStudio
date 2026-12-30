import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { COLORS, FONTS, springProgress } from "../theme";

interface DonutChartProps {
  percentage: number;
  caption: string;
  color: string;
  delay?: number;
  size?: number;
}

export const DonutChart: React.FC<DonutChartProps> = ({
  percentage,
  caption,
  color,
  delay = 0,
  size = 200,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const prog = springProgress(frame, fps, delay);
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
        backgroundColor: COLORS.card,
        border: `1px solid ${COLORS.border}`,
        borderRadius: 24,
        padding: "30px 28px",
        flex: 1,
        opacity: prog,
        transform: `translateY(${interpolate(prog, [0, 1], [24, 0])}px)`,
        boxShadow: "0 18px 46px rgba(0, 0, 0, 0.42)",
      }}
    >
      <div style={{ position: "relative", width: size, height: size, marginBottom: 18 }}>
        <svg width={size} height={size} style={{ transform: "rotate(-90deg)" }}>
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
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            fill="transparent"
            strokeDasharray={circumference}
            strokeDashoffset={dashOffset}
            style={{ filter: `drop-shadow(0 0 12px ${color}66)` }}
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
            color: COLORS.white,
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

