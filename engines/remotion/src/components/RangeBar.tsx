import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { COLORS, FONTS, ambientPulse, springProgress } from "../theme";
import type { RangeMilestone } from "../types";

export interface MilestoneWindow {
  startFrame: number;
  endFrame: number;
}

interface RangeBarProps {
  title: string;
  meta?: string;
  minVal: number;
  maxVal: number;
  scaleMax: number;
  unit?: string;
  accentColor: string;
  gradientTo?: string;
  marker?: { value: number; label: string };
  milestones?: ReadonlyArray<RangeMilestone>;
  milestoneWindows?: ReadonlyArray<MilestoneWindow>;
  rangeHeadline?: string;
  delay?: number;
}

function mWindow(frame: number, start: number, end: number, ramp = 10): number {
  const enter = interpolate(frame, [start - ramp / 2, start + ramp / 2], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const exit = interpolate(frame, [end - ramp / 2, end + ramp / 2], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  return enter * exit;
}

export const RangeBar: React.FC<RangeBarProps> = ({
  title,
  meta,
  minVal,
  maxVal,
  scaleMax,
  unit = "LPA",
  accentColor,
  gradientTo,
  marker,
  milestones,
  milestoneWindows,
  rangeHeadline,
  delay = 0,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const cardAnim = springProgress(frame, fps, delay);
  const fillAnim = springProgress(frame, fps, delay + 14);
  const pulse = ambientPulse(frame + delay, 90, 0.85, 1.15);

  const safeScale = Math.max(1, scaleMax || 80);
  const leftPct = (minVal / safeScale) * 100;
  const fullWidthPct = Math.max(4, ((maxVal - minVal) / safeScale) * 100);
  const currentWidthPct = fullWidthPct * fillAnim;

  return (
    <div
      style={{
        backgroundColor: COLORS.card,
        border: `1px solid ${COLORS.border}`,
        borderRadius: 24,
        padding: "28px 36px",
        opacity: cardAnim,
        transform: `translateY(${interpolate(cardAnim, [0, 1], [20, 0])}px)`,
        boxShadow: "0 16px 42px rgba(0, 0, 0, 0.4)",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 20 }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: 14, flexWrap: "wrap" }}>
          <span style={{ fontFamily: FONTS.heading, fontSize: 28, fontWeight: 700, color: COLORS.white }}>{title}</span>
          {meta && <span style={{ fontFamily: FONTS.mono, fontSize: 16, color: COLORS.slate }}>{meta}</span>}
        </div>
        {rangeHeadline && (
          <span style={{ fontFamily: FONTS.mono, fontSize: 28, fontWeight: 700, color: accentColor }}>
            {rangeHeadline}
          </span>
        )}
      </div>

      <div
        style={{
          position: "relative",
          height: 22,
          borderRadius: 999,
          backgroundColor: "#0F172A",
          border: `1px solid ${COLORS.border}`,
          marginTop: milestones ? 52 : 24,
          marginBottom: milestones ? 52 : 48,
        }}
      >
        <div
          style={{
            position: "absolute",
            left: `${leftPct}%`,
            width: `${currentWidthPct}%`,
            top: 0,
            bottom: 0,
            borderRadius: 999,
            background: gradientTo ? `linear-gradient(90deg, ${accentColor} 0%, ${gradientTo} 100%)` : accentColor,
            boxShadow: `0 0 24px ${accentColor}55`,
          }}
        />

        {marker && (
          <div
            style={{
              position: "absolute",
              left: `${(marker.value / safeScale) * 100}%`,
              top: "50%",
              transform: "translate(-50%, -50%)",
              opacity: interpolate(fillAnim, [0.4, 1], [0, 1], { extrapolateLeft: "clamp" }),
            }}
          >
            <div
              style={{
                width: 24,
                height: 24,
                borderRadius: "50%",
                backgroundColor: COLORS.white,
                border: `4px solid ${accentColor}`,
                boxShadow: `0 0 18px ${accentColor}`,
                transform: `scale(${pulse})`,
              }}
            />
            <div
              style={{
                position: "absolute",
                top: 32,
                left: "50%",
                transform: "translateX(-50%)",
                whiteSpace: "nowrap",
                fontFamily: FONTS.mono,
                fontSize: 18,
                fontWeight: 700,
                color: accentColor,
              }}
            >
              {marker.label}
            </div>
          </div>
        )}

        {milestones?.map((m, idx) => {
          const pinAnim = springProgress(frame, fps, delay + 22 + idx * 14);
          const posPct = (m.value / safeScale) * 100;
          const isTop = idx % 2 === 0;
          const dotColor = idx >= 2 ? COLORS.emerald : COLORS.cyan;
          const hasWindows = milestoneWindows && milestoneWindows.length === milestones.length;
          const anyActive = hasWindows
            ? mWindow(frame, milestoneWindows[0].startFrame, milestoneWindows[milestoneWindows.length - 1].endFrame, 12)
            : 0;
          const thisActive = hasWindows
            ? mWindow(frame, milestoneWindows[idx].startFrame, milestoneWindows[idx].endFrame, 10)
            : 0;
          const markerOpacity = pinAnim * interpolate(anyActive, [0, 1], [1, 0.44 + 0.56 * thisActive]);
          const dotScale = 1 + thisActive * (0.34 * ambientPulse(frame + idx * 14, 48, 0.9, 1.12));
          const labelScale = interpolate(anyActive, [0, 1], [1, 0.94 + 0.16 * thisActive]);
          const haloScale = 1.6 + 0.7 * (((frame + idx * 15) % 45) / 45);
          const haloOpacity = thisActive * Math.max(0, 1 - ((frame + idx * 15) % 45) / 45) * 0.72;
          return (
            <div
              key={`${m.pctLabel}-${idx}`}
              style={{
                position: "absolute",
                left: `${posPct}%`,
                top: "50%",
                transform: "translate(-50%, -50%)",
                opacity: markerOpacity,
                zIndex: thisActive > 0.2 ? 10 : 1,
              }}
            >
              {thisActive > 0.05 && (
                <div
                  style={{
                    position: "absolute",
                    left: "50%",
                    top: "50%",
                    width: 22,
                    height: 22,
                    borderRadius: "50%",
                    border: `2.5px solid ${dotColor}`,
                    transform: `translate(-50%, -50%) scale(${haloScale})`,
                    opacity: haloOpacity,
                    pointerEvents: "none",
                  }}
                />
              )}
              <div
                style={{
                  width: 18,
                  height: 18,
                  borderRadius: "50%",
                  backgroundColor: COLORS.white,
                  border: `3.5px solid ${dotColor}`,
                  boxShadow: thisActive > 0.1 ? `0 0 ${20 + thisActive * 10}px ${dotColor}` : `0 0 14px ${dotColor}`,
                  transform: `scale(${dotScale})`,
                }}
              />
              <div
                style={{
                  position: "absolute",
                  [isTop ? "bottom" : "top"]: 26,
                  left: "50%",
                  transform: `translateX(-50%) scale(${labelScale})`,
                  whiteSpace: "nowrap",
                  textAlign: "center",
                  padding: thisActive > 0.15 ? "5px 12px" : "2px 6px",
                  borderRadius: 10,
                  backgroundColor: thisActive > 0.15 ? `rgba(17, 24, 39, ${0.9 * thisActive})` : "transparent",
                  border: thisActive > 0.15 ? `1.5px solid ${dotColor}` : "1.5px solid transparent",
                  boxShadow: thisActive > 0.15 ? `0 0 22px ${dotColor}44` : "none",
                }}
              >
                <div style={{ fontFamily: FONTS.mono, fontSize: 18, fontWeight: 700, color: thisActive > 0.25 ? dotColor : idx >= 2 ? COLORS.emerald : COLORS.white }}>
                  {m.label}
                </div>
                <div style={{ fontFamily: FONTS.mono, fontSize: 13, color: thisActive > 0.25 ? COLORS.white : COLORS.slate }}>{m.pctLabel}</div>
              </div>
            </div>
          );
        })}
      </div>

      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          fontFamily: FONTS.mono,
          fontSize: 13,
          color: COLORS.slate,
          opacity: 0.65,
          borderTop: `1px solid ${COLORS.border}`,
          paddingTop: 10,
        }}
      >
        {[0, 0.25, 0.5, 0.75, 1].map((f) => (
          <span key={f}>
            {Math.round(safeScale * f)} {unit}
          </span>
        ))}
      </div>
    </div>
  );
};

