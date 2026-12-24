import React from "react";
import { Composition } from "remotion";
import { z } from "zod";
import { SceneConfigSchema } from "./schema";
import { SystemDesignScene } from "./compositions/SystemDesignScene";
import sampleScene from "./sample/scene.json";

const PropsSchema = z.object({
  config: SceneConfigSchema,
});

type RootProps = z.infer<typeof PropsSchema>;
const defaultConfig = SceneConfigSchema.parse(sampleScene);

const FullVideo16x9Comp: React.FC<RootProps> = ({ config }) => (
  <SystemDesignScene config={config} vertical={false} />
);

const ReelShort9x16Comp: React.FC<RootProps> = ({ config }) => (
  <SystemDesignScene config={config} vertical={true} />
);

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="FullVideo16x9"
        component={FullVideo16x9Comp}
        schema={PropsSchema}
        defaultProps={{ config: defaultConfig }}
        fps={30}
        width={1920}
        height={1080}
        durationInFrames={Math.round(defaultConfig.meta.durationInSeconds * 30)}
        calculateMetadata={({ props }) => {
          const parsed = SceneConfigSchema.parse(props.config);
          return {
            fps: parsed.meta.fps,
            durationInFrames: Math.round(parsed.meta.durationInSeconds * parsed.meta.fps),
          };
        }}
      />

      <Composition
        id="ReelShort9x16"
        component={ReelShort9x16Comp}
        schema={PropsSchema}
        defaultProps={{ config: defaultConfig }}
        fps={30}
        width={1080}
        height={1920}
        durationInFrames={Math.round(defaultConfig.meta.durationInSeconds * 30)}
        calculateMetadata={({ props }) => {
          const parsed = SceneConfigSchema.parse(props.config);
          return {
            fps: parsed.meta.fps,
            durationInFrames: Math.round(parsed.meta.durationInSeconds * parsed.meta.fps),
          };
        }}
      />
    </>
  );
};
