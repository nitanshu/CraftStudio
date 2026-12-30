import React from "react";
import { Composition } from "remotion";
import type { RemotionRenderProps } from "./types";
import { CraftStudioRemotionVideo } from "./Video";

const DEFAULT_PROPS: RemotionRenderProps = {
  title: "CraftStudio Data Explainer",
  channelName: "Distributed Craft",
  width: 1920,
  height: 1080,
  fps: 30,
  totalFrames: 180,
  logoFile: "distributed_craft_logo.png",
  showWatermark: true,
  scenes: [
    {
      id: "scene_1",
      index: 0,
      badge: "01 / OVERVIEW",
      title: "CraftStudio Remotion Data Studio",
      visualType: "hero_counter",
      durationInFrames: 180,
      chartData: {
        counterTarget: 100,
        counterPrefix: "+",
        counterSuffix: "%",
        surgeBadge: "Data-Driven Motion Graphics",
        subtitle: "Interactive charts, range bars, and synchronized scenes",
      },
    },
  ],
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="CraftStudioExplainer"
      component={CraftStudioRemotionVideo as unknown as React.ComponentType<Record<string, unknown>>}
      durationInFrames={DEFAULT_PROPS.totalFrames}
      fps={DEFAULT_PROPS.fps}
      width={DEFAULT_PROPS.width}
      height={DEFAULT_PROPS.height}
      defaultProps={DEFAULT_PROPS as unknown as Record<string, unknown>}
      calculateMetadata={({ props }) => {
        const typedProps = props as unknown as RemotionRenderProps;
        const scenes = Array.isArray(typedProps.scenes) ? typedProps.scenes : DEFAULT_PROPS.scenes;
        const summedFrames = scenes.reduce((acc, s) => acc + Math.max(15, Number(s.durationInFrames || 90)), 0);
        return {
          width: Number(typedProps.width || 1920),
          height: Number(typedProps.height || 1080),
          fps: Number(typedProps.fps || 30),
          durationInFrames: Math.max(15, Number(typedProps.totalFrames || summedFrames)),
        };
      }}
    />
  );
};
