import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { COLORS, FONTS, springProgress } from "../theme";
import type { BarDatum } from "../types";

interface BarChartProps {
  title: string;
  source?: string;
  maxScale: number;
  bars: ReadonlyArray<BarDatum>;
  unitSuffix?: string;
  startDelay?: number;
  isVertical?: boolean;
}

export const BarChart: React.FC<BarChartProps> = ({
  title,
  source,
  maxScale,
  bars,
  unitSuffix = "×",
  startDelay = 0,
  isVertical = false,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const headerOpacity = springProgress(frame, fps, startDelay);
  const safeMax = Math.max(1, maxScale || 20);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(safeMax * f));

  return (
    <div
      style={{
        width: "100%",
        backgroundColor: COLORS.card,
        border: `1px solid ${COLORS.border}`,
        borderRadius: 28,
        padding: isVertical ? "28px 24px" : "36px 46px",
        boxShadow: "0 24px 60px rgba(0, 0, 0, 0.48)",
      }}
    >
      <div
        style={{
          display: "flex",
          flexDirection: isVertical ? "column" : "row",
          justifyContent: "space-between",
          alignItems: isVertical ? "flex-start" : "baseline",
          gap: 10,
          marginBottom: 28,
          opacity: headerOpacity,
        }}
      >
        <div style={{ fontFamily: FONTS.heading, fontSize: isVertical ? 30 : 34, fontWeight: 700, color: COLORS.white }}>
          {title}
        </div>
        {source && (
          <div style={{ fontFamily: FONTS.mono, fontSize: 16, color: COLORS.cyan }}>
            {source}
          </div>
        )}
      </div>

      <div style={{ position: "relative", height: isVertical ? 380 : 360, display: "flex" }}>
        <div
          style={{
            width: 64,
            height: "100%",
            display: "flex",
            flexDirection: "column-reverse",
            justifyContent: "space-between",
            paddingBottom: 50,
            fontFamily: FONTS.mono,
            fontSize: 15,
            color: COLORS.slate,
          }}
        >
          {ticks.map((t) => (
            <span key={t}>
              {t}
              {unitSuffix}
            </span>
          ))}
        </div>

        <div
          style={{
            flex: 1,
            position: "relative",
            display: "flex",
            alignItems: "flex-end",
            justifyContent: "space-around",
            paddingBottom: 50,
            borderLeft: `1px solid ${COLORS.borderStrong}`,
            borderBottom: `1px solid ${COLORS.borderStrong}`,
          }}
        >
          {[0.25, 0.5, 0.75, 1].map((frac) => (
            <div
              key={frac}
              style={{
                position: "absolute",
                left: 0,
                right: 0,
                bottom: `calc(50px + ${frac * 100}% * 0.84)`,
                borderTop: `1px dashed ${COLORS.border}`,
                pointerEvents: "none",
              }}
            />
          ))}

          {bars.map((bar, idx) => {
            const barColor = bar.color || (idx % 2 === 0 ? COLORS.cyan : COLORS.emerald);
            const barProgress = springProgress(frame, fps, startDelay + 14 + idx * 14);
            const heightPct = (Math.min(safeMax, Math.max(0.5, bar.value)) / safeMax) * 84 * barProgress;
            const labelOpacity = interpolate(barProgress, [0.4, 1], [0, 1], { extrapolateLeft: "clamp" });

            return (
              <div
                key={`${bar.label}-${idx}`}
                style={{
                  display: "flex",
                  flexDirection: "column",
                  alignItems: "center",
                  width: Math.max(120, Math.floor(540 / Math.max(1, bars.length))),
                  height: "100%",
                  justifyContent: "flex-end",
                  position: "relative",
                }}
              >
                <div
                  style={{
                    marginBottom: 10,
                    textAlign: "center",
                    opacity: labelOpacity,
                    transform: `translateY(${interpolate(barProgress, [0, 1], [10, 0])}px)`,
                  }}
                >
                  <div style={{ fontFamily: FONTS.mono, fontSize: isVertical ? 26 : 32, fontWeight: 800, color: barColor }}>
                    {bar.displayValue}
                  </div>
                  {bar.note && (
                    <div style={{ fontFamily: FONTS.mono, fontSize: 15, color: COLORS.white, opacity: 0.9 }}>
                      {bar.note}
                    </div>
                  )}
                </div>

                <div
                  style={{
                    width: isVertical ? 84 : 112,
                    height: `${heightPct}%`,
                    borderRadius: "14px 14px 0 0",
                    background: `linear-gradient(180deg, ${barColor} 0%, ${barColor}44 100%)`,
                    borderTop: `3px solid ${barColor}`,
                    boxShadow: `0 0 28px ${barColor}33`,
                  }}
                />

                <div
                  style={{
                    position: "absolute",
                    bottom: -40,
                    fontFamily: FONTS.heading,
                    fontSize: isVertical ? 17 : 20,
                    fontWeight: 600,
                    color: COLORS.white,
                    textAlign: "center",
                    whiteSpace: "nowrap",
                  }}
                >
                  {bar.label}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};

