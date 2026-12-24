import React from "react";

interface PerspectiveGridProps {
  size?: number;
  divisions?: number;
  y?: number;
}

/**
 * 1. PerspectiveGrid — Subtle dark-obsidian 3D floor grid.
 */
export const PerspectiveGrid: React.FC<PerspectiveGridProps> = ({
  size = 36,
  divisions = 36,
  y = -1.25,
}) => {
  return (
    <group position={[0, y, 0]}>
      <gridHelper args={[size, divisions, "#1f6f78", "#0e1a29"]} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.02, 0]}>
        <planeGeometry args={[size, size]} />
        <meshBasicMaterial color="#07080c" transparent opacity={0.92} />
      </mesh>
    </group>
  );
};
