import React from "react";
import { ThreeCanvas } from "@remotion/three";
import { EffectComposer, Bloom } from "@react-three/postprocessing";
import { useThree } from "@react-three/fiber";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { SceneConfig } from "../schema";
import { PerspectiveGrid } from "../components/PerspectiveGrid";
import { GlassServerNode } from "../components/GlassServerNode";
import { DatabaseCylinder } from "../components/DatabaseCylinder";
import { PacketBeam } from "../components/PacketBeam";
import { ShieldRing } from "../components/ShieldRing";
import { HudBanner } from "../components/HudBanner";
import { CaptionBar } from "../components/CaptionBar";

interface CameraRigProps {
  radius: number;
  height: number;
  orbitRadians: number;
}

const DeterministicCameraRig: React.FC<CameraRigProps> = ({
  radius,
  height,
  orbitRadians,
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const { camera } = useThree();

  const progress = interpolate(frame, [0, Math.max(1, durationInFrames - 1)], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const angle = -orbitRadians * 0.5 + progress * orbitRadians;
  const r = radius - Math.sin(progress * Math.PI) * 0.9;
  camera.position.set(
    Math.sin(angle) * r,
    height + Math.sin(progress * Math.PI * 2) * 0.25,
    Math.cos(angle) * r
  );
  camera.lookAt(0, 0.2, 0);
  return null;
};

interface SystemDesignSceneProps {
  config: SceneConfig;
  vertical?: boolean;
}

export const SystemDesignScene: React.FC<SystemDesignSceneProps> = ({
  config,
  vertical = false,
}) => {
  const { width, height } = useVideoConfig();
  const camRadius = vertical
    ? config.camera.radius9x16
    : config.camera.radius16x9;

  return (
    <AbsoluteFill style={{ backgroundColor: "#07080c" }}>
      <ThreeCanvas
        width={width}
        height={height}
        camera={{ fov: vertical ? 52 : 40, near: 0.1, far: 120 }}
      >
        <color attach="background" args={["#07080c"]} />
        <fogExp2 attach="fog" args={["#07080c", 0.032]} />

        <DeterministicCameraRig
          radius={camRadius}
          height={config.camera.height}
          orbitRadians={config.camera.orbitRadians}
        />

        <ambientLight intensity={0.65} color="#88ccff" />
        <directionalLight position={[6, 12, 8]} intensity={1.35} color="#66fcf1" />
        <pointLight position={[-6, 5, -5]} intensity={1.1} color="#10b981" />

        <PerspectiveGrid />

        {config.nodes.map((node) =>
          node.kind === "database" ? (
            <DatabaseCylinder key={node.id} node={node} />
          ) : (
            <GlassServerNode key={node.id} node={node} />
          )
        )}

        {config.beams.map((beam) => (
          <PacketBeam key={beam.id} beam={beam} nodes={config.nodes} />
        ))}

        {config.shields.map((shield) => (
          <ShieldRing key={shield.id} shield={shield} nodes={config.nodes} />
        ))}

        <EffectComposer multisampling={0}>
          <Bloom
            intensity={0.45}
            luminanceThreshold={0.75}
            luminanceSmoothing={0.35}
            mipmapBlur
          />
        </EffectComposer>
      </ThreeCanvas>

      {/* Crisp 2D HUD overlays layered above ThreeCanvas */}
      <HudBanner
        title={config.meta.title}
        subtitle={config.meta.subtitle}
        stages={config.hudStages}
        vertical={vertical}
      />

      <CaptionBar captions={config.captions} vertical={vertical} />
    </AbsoluteFill>
  );
};
