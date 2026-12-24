import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { THEME_COLORS } from "../schema";

interface FailoverXProps {
  activeSinceSec: number;
}

/**
 * 5. FailoverX — Red 3D failure indicator & shake state synced to timestamp.
 */
export const FailoverX: React.FC<FailoverXProps> = ({ activeSinceSec }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const triggerFrame = Math.round(activeSinceSec * fps);
  const localFrame = Math.max(0, frame - triggerFrame);

  const pop = spring({
    frame: localFrame,
    fps,
    config: { damping: 10, stiffness: 180 },
  });

  const pulse = 1 + Math.sin((localFrame / fps) * 8) * 0.06;

  return (
    <group position={[0, 0, 0.95]} scale={pop * pulse}>
      <mesh rotation={[0, 0, Math.PI / 4]}>
        <boxGeometry args={[1.65, 0.18, 0.16]} />
        <meshBasicMaterial color={THEME_COLORS.red} />
      </mesh>
      <mesh rotation={[0, 0, -Math.PI / 4]}>
        <boxGeometry args={[1.65, 0.18, 0.16]} />
        <meshBasicMaterial color={THEME_COLORS.red} />
      </mesh>
    </group>
  );
};
