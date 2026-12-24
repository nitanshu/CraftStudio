import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { HudStage } from "../schema";

interface HudBannerProps {
  title: string;
  subtitle?: string;
  stages: HudStage[];
  vertical?: boolean;
}

/**
 * 7. HudBanner — Crisp 2D top header & stage badge (single active header at a time, zero overlap).
 */
export const HudBanner: React.FC<HudBannerProps> = ({
  title,
  subtitle = "",
  stages,
  vertical = false,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = frame / fps;

  // Enforce single active header at a time
  const activeStage = stages.find((s) => sec >= s.startSec && sec < s.endSec);
  const displayTitle = activeStage ? activeStage.title : title;
  const displayBadge = activeStage ? activeStage.badge : subtitle;

  return (
    <div
      style={{
        position: "absolute",
        top: vertical ? 96 : 32,
        left: "50%",
        transform: "translateX(-50%)",
        zIndex: 20,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        pointerEvents: "none",
        maxWidth: vertical ? "88%" : "72%",
      }}
    >
      <div
        style={{
          background: "rgba(10, 18, 28, 0.88)",
          border: "1.5px solid rgba(102, 252, 241, 0.72)",
          borderRadius: 14,
          padding: vertical ? "12px 24px" : "12px 34px",
          boxShadow: "0 0 28px rgba(102, 252, 241, 0.22)",
          textAlign: "center",
          fontFamily: "Inter, system-ui, sans-serif",
        }}
      >
        <div
          style={{
            color: "#f0f4f8",
            fontSize: vertical ? 24 : 26,
            fontWeight: 800,
            letterSpacing: "0.06em",
            textTransform: "uppercase",
          }}
        >
          {displayTitle}
        </div>
        {displayBadge && (
          <div
            style={{
              color: "#66fcf1",
              fontSize: vertical ? 14 : 13,
              fontWeight: 700,
              letterSpacing: "0.14em",
              marginTop: 4,
              textTransform: "uppercase",
              fontFamily: "monospace",
            }}
          >
            {displayBadge}
          </div>
        )}
      </div>
    </div>
  );
};
