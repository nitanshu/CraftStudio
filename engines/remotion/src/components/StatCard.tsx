import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { COLORS, FONTS, springProgress } from "../theme";

interface StatCardProps {
  title?: string;
  value: string;
  subtitle?: string;
  source?: string;
  badge?: string;
  accentColor?: string;
  delay?: number;
  icon?: React.ReactNode;
  valueFontSize?: number;
  style?: React.CSSProperties;
}

export const StatCard: React.FC<StatCardProps> = ({
  title,
  value,
  subtitle,
  source,
  badge,
  accentColor = COLORS.cyan,
  delay = 0,
  icon,
  valueFontSize = 72,
  style,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const progress = springProgress(frame, fps, delay);
  const translateY = interpolate(progress, [0, 1], [28, 0]);
  const scale = interpolate(progress, [0, 1], [0.96, 1]);

  return (
    <div
      style={{
        backgroundColor: COLORS.card,
        border: `1px solid ${COLORS.border}`,
        borderTop: `3px solid ${accentColor}`,
        borderRadius: 24,
        padding: "32px 36px",
        boxShadow: "0 20px 50px rgba(0, 0, 0, 0.45)",
        opacity: progress,
        transform: `translateY(${translateY}px) scale(${scale})`,
        ...style,
      }}
    >
      {(badge || icon) && (
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14 }}>
          {badge && (
            <span
              style={{
                fontFamily: FONTS.mono,
                fontSize: 13,
                fontWeight: 700,
                letterSpacing: "0.08em",
                textTransform: "uppercase",
                padding: "6px 14px",
                borderRadius: 999,
                backgroundColor: `${accentColor}1A`,
                color: accentColor,
                border: `1px solid ${accentColor}44`,
              }}
            >
              {badge}
            </span>
          )}
          {icon}
        </div>
      )}

      {title && (
        <div style={{ fontFamily: FONTS.heading, fontSize: 22, fontWeight: 600, color: COLORS.slate, marginBottom: 8 }}>
          {title}
        </div>
      )}

      <div
        style={{
          fontFamily: FONTS.mono,
          fontSize: valueFontSize,
          fontWeight: 800,
          color: COLORS.white,
          lineHeight: 1.12,
          letterSpacing: "-0.02em",
          overflowWrap: "break-word",
        }}
      >
        {value}
      </div>

      {subtitle && (
        <div style={{ fontFamily: FONTS.body, fontSize: 21, lineHeight: 1.45, color: COLORS.slate, marginTop: 14 }}>
          {subtitle}
        </div>
      )}

      {source && (
        <div style={{ fontFamily: FONTS.mono, fontSize: 14, color: COLORS.slate, opacity: 0.78, marginTop: 16 }}>
          {source}
        </div>
      )}
    </div>
  );
};

