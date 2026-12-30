import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { COLORS, FONTS, springProgress } from "../theme";
import type { ComparisonRowDatum } from "../types";

interface ComparisonTableProps {
  leftTitle: string;
  rightTitle: string;
  rows: ReadonlyArray<ComparisonRowDatum>;
  startDelay?: number;
  rowStaggerFrames?: number;
  isVertical?: boolean;
}

export const ComparisonTable: React.FC<ComparisonTableProps> = ({
  leftTitle,
  rightTitle,
  rows,
  startDelay = 12,
  rowStaggerFrames = 42,
  isVertical = false,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const headerProg = springProgress(frame, fps, 0);

  return (
    <div style={{ width: "100%", maxWidth: isVertical ? 960 : 1480, display: "flex", flexDirection: "column", gap: 18 }}>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: isVertical ? "1fr 1fr" : "260px 1fr 1fr",
          gap: 18,
          opacity: headerProg,
          transform: `translateY(${interpolate(headerProg, [0, 1], [-14, 0])}px)`,
        }}
      >
        {!isVertical && <div />}
        <div
          style={{
            backgroundColor: COLORS.card,
            border: `1px solid ${COLORS.border}`,
            borderRadius: 16,
            padding: "16px 24px",
            fontFamily: FONTS.mono,
            fontSize: 19,
            fontWeight: 700,
            color: COLORS.slate,
            textAlign: "center",
          }}
        >
          {leftTitle}
        </div>
        <div
          style={{
            backgroundColor: "rgba(56, 189, 248, 0.1)",
            border: `1px solid ${COLORS.cyan}66`,
            borderRadius: 16,
            padding: "16px 24px",
            fontFamily: FONTS.mono,
            fontSize: 19,
            fontWeight: 700,
            color: COLORS.cyan,
            textAlign: "center",
          }}
        >
          {rightTitle}
        </div>
      </div>

      {rows.map((row, idx) => {
        const prog = springProgress(frame, fps, startDelay + idx * rowStaggerFrames);
        const y = interpolate(prog, [0, 1], [24, 0]);
        return (
          <div
            key={`${row.label}-${idx}`}
            style={{
              display: "grid",
              gridTemplateColumns: isVertical ? "1fr 1fr" : "260px 1fr 1fr",
              gap: 18,
              alignItems: "stretch",
              opacity: prog,
              transform: `translateY(${y}px)`,
            }}
          >
            {!isVertical && (
              <div
                style={{
                  backgroundColor: COLORS.card,
                  border: `1px solid ${COLORS.border}`,
                  borderLeft: `4px solid ${COLORS.amber}`,
                  borderRadius: 16,
                  padding: "22px 20px",
                  display: "flex",
                  alignItems: "center",
                  fontFamily: FONTS.mono,
                  fontSize: 18,
                  fontWeight: 700,
                  color: COLORS.amber,
                }}
              >
                {row.label}
              </div>
            )}
            <div
              style={{
                backgroundColor: COLORS.card,
                border: `1px solid ${COLORS.border}`,
                borderRadius: 16,
                padding: "22px 26px",
                display: "flex",
                alignItems: "center",
                fontFamily: FONTS.body,
                fontSize: isVertical ? 20 : 23,
                lineHeight: 1.4,
                color: COLORS.slate,
              }}
            >
              {row.left}
            </div>
            <div
              style={{
                backgroundColor: COLORS.cardElevated,
                border: `1px solid ${COLORS.emerald}44`,
                borderRadius: 16,
                padding: "22px 26px",
                display: "flex",
                alignItems: "center",
                fontFamily: FONTS.body,
                fontSize: isVertical ? 20 : 23,
                fontWeight: 600,
                lineHeight: 1.4,
                color: COLORS.white,
              }}
            >
              {row.right}
            </div>
          </div>
        );
      })}
    </div>
  );
};

