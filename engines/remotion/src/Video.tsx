import React from "react";
import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { loadFont as loadJetBrainsMono } from "@remotion/google-fonts/JetBrainsMono";
import { loadFont as loadPlusJakartaSans } from "@remotion/google-fonts/PlusJakartaSans";
import { AbsoluteFill, Audio, Series, staticFile, useCurrentFrame } from "remotion";
import { ProgressBar, SectionChrome } from "./components/SectionChrome";
import { GenericDataScene } from "./scenes/GenericDataScene";
import { COLORS, FONTS } from "./theme";
import type { RemotionRenderProps } from "./types";

loadPlusJakartaSans("normal", { weights: ["600", "700", "800"], subsets: ["latin"] });
loadInter("normal", { weights: ["400", "500", "600", "700"], subsets: ["latin"] });
loadJetBrainsMono("normal", { weights: ["600", "700", "800"], subsets: ["latin"] });

export const CraftStudioRemotionVideo: React.FC<RemotionRenderProps> = (props) => {
  const frame = useCurrentFrame();
  const isVertical = props.height > props.width;
  const gridDriftX = (frame * 0.22) % 48;
  const gridDriftY = (frame * 0.14) % 48;

  return (
    <AbsoluteFill
      style={{
        backgroundColor: COLORS.bg,
        color: COLORS.white,
        fontFamily: FONTS.body,
        overflow: "hidden",
      }}
    >
      <div
        style={{
          position: "absolute",
          inset: -64,
          backgroundImage:
            "linear-gradient(to right, rgba(56, 189, 248, 0.045) 1px, transparent 1px), linear-gradient(to bottom, rgba(56, 189, 248, 0.045) 1px, transparent 1px)",
          backgroundSize: "48px 48px",
          transform: `translate3d(${gridDriftX}px, ${gridDriftY}px, 0)`,
          pointerEvents: "none",
        }}
      />

      {props.audioFile && <Audio src={staticFile(props.audioFile)} volume={1} />}

      <Series>
        {props.scenes.map((sc) => (
          <Series.Sequence key={sc.id} durationInFrames={Math.max(15, sc.durationInFrames)}>
            <AbsoluteFill>
              <SectionChrome
                badge={sc.badge}
                logoFile={props.logoFile}
                showWatermark={props.showWatermark}
                isVertical={isVertical}
              />
              <GenericDataScene scene={sc} logoFile={props.logoFile} isVertical={isVertical} />
            </AbsoluteFill>
          </Series.Sequence>
        ))}
      </Series>

      <ProgressBar scenes={props.scenes} totalFrames={props.totalFrames} />
    </AbsoluteFill>
  );
};

