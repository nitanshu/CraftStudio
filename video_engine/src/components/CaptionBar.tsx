import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { CaptionWord } from "../schema";

interface CaptionBarProps {
  captions: CaptionWord[];
  vertical?: boolean;
}

/**
 * 8. CaptionBar — Word-level highlighted subtitle bar driven by timestamp JSON.
 */
export const CaptionBar: React.FC<CaptionBarProps> = ({
  captions,
  vertical = false,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = frame / fps;

  if (!captions.length) return null;

  const activeIdx = captions.findIndex(
    (c) => sec >= c.startSec && sec <= c.endSec
  );
  if (activeIdx === -1) return null;

  // Show a clean 6-word rolling window around the active word
  const windowSize = vertical ? 5 : 7;
  const half = Math.floor(windowSize / 2);
  const start = Math.max(0, activeIdx - half);
  const end = Math.min(captions.length, start + windowSize);
  const slice = captions.slice(start, end);

  return (
    <div
      style={{
        position: "absolute",
        bottom: vertical ? 210 : 44,
        left: "50%",
        transform: "translateX(-50%)",
        zIndex: 20,
        maxWidth: vertical ? "88%" : "78%",
        background: "rgba(7, 8, 12, 0.86)",
        border: "1px solid rgba(102, 252, 241, 0.35)",
        borderRadius: 12,
        padding: vertical ? "12px 20px" : "10px 24px",
        display: "flex",
        flexWrap: "wrap",
        justifyContent: "center",
        gap: "8px",
        fontFamily: "Inter, system-ui, sans-serif",
        pointerEvents: "none",
      }}
    >
      {slice.map((item, i) => {
        const isCurrent = start + i === activeIdx;
        return (
          <span
            key={`${item.startSec}-${i}`}
            style={{
              fontSize: vertical ? 26 : 22,
              fontWeight: isCurrent ? 800 : 600,
              color: isCurrent ? "#66fcf1" : "#cbd5e1",
              textShadow: isCurrent ? "0 0 12px rgba(102,252,241,0.55)" : "none",
            }}
          >
            {item.word}
          </span>
        );
      })}
    </div>
  );
};
