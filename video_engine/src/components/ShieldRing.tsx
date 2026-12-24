import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { SceneNode, SceneShield, THEME_COLORS } from "../schema";

interface ShieldRingProps {
  shield: SceneShield;
  nodes: SceneNode[];
}

/**
 * 6. ShieldRing — Glowing emerald guardrail / quorum ring around a target node.
 */
export const ShieldRing: React.FC<ShieldRingProps> = ({ shield, nodes }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = frame / fps;

  const target = nodes.find((n) => n.id === shield.targetNodeId);
  if (!target) return null;

  const active =
    sec >= (shield.startSec ?? 0) &&
    (shield.endSec === undefined || sec <= shield.endSec);
  if (!active) return null;

  const localFrame = Math.max(0, frame - Math.round((shield.startSec ?? 0) * fps));
  const scaleIn = spring({
    frame: localFrame,
    fps,
    config: { damping: 14, stiffness: 120 },
  });
  const pulse = 1 + Math.sin(sec * 3.5) * 0.04;

  return (
    <group
      position={target.position}
      rotation={[Math.PI / 2, 0, sec * 0.85]}
      scale={scaleIn * pulse}
    >
      <mesh>
        <torusGeometry args={[1.55, 0.045, 16, 64]} />
        <meshBasicMaterial color={THEME_COLORS.emerald} transparent opacity={0.85} />
      </mesh>
      <mesh rotation={[0, 0, Math.PI / 6]}>
        <torusGeometry args={[1.72, 0.02, 12, 64]} />
        <meshBasicMaterial color={THEME_COLORS.cyan} transparent opacity={0.45} />
      </mesh>
    </group>
  );
};
