import React from "react";
import { Html } from "@react-three/drei";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { SceneNode, THEME_COLORS } from "../schema";

interface DatabaseCylinderProps {
  node: SceneNode;
}

/**
 * 3. DatabaseCylinder — Stylized 3D database/storage cylinder with glowing data rings.
 */
export const DatabaseCylinder: React.FC<DatabaseCylinderProps> = ({ node }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = frame / fps;

  const isFailed = node.failAtSec !== undefined && sec >= node.failAtSec;
  const isPromoted = node.promoteAtSec !== undefined && sec >= node.promoteAtSec;
  const activeStatus = isFailed ? "red" : isPromoted ? "emerald" : node.status;
  const accent = THEME_COLORS[activeStatus];

  const entryScale = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 120 },
  });

  const bobY = Math.sin(sec * 1.8 + node.position[2]) * 0.06;

  return (
    <group
      position={[node.position[0], node.position[1] + bobY, node.position[2]]}
      scale={entryScale}
    >
      <mesh>
        <cylinderGeometry args={[0.85, 0.85, 1.5, 32]} />
        <meshPhysicalMaterial
          color="#0a1622"
          emissive={accent}
          emissiveIntensity={0.2}
          roughness={0.25}
          metalness={0.2}
          clearcoat={0.75}
          transparent
          opacity={0.9}
        />
      </mesh>

      {/* Three glowing platter rings */}
      {[-0.45, 0, 0.45].map((ry, i) => (
        <mesh key={i} position={[0, ry, 0]} rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[0.87, 0.028, 12, 40]} />
          <meshBasicMaterial color={accent} />
        </mesh>
      ))}

      <Html position={[0, -1.25, 0]} center style={{ pointerEvents: "none" }}>
        <div
          style={{
            background: "rgba(10, 18, 28, 0.9)",
            border: `1.5px solid ${accent}`,
            borderRadius: 10,
            padding: "5px 11px",
            textAlign: "center",
            fontFamily: "Inter, system-ui, sans-serif",
          }}
        >
          <div style={{ color: "#f0f4f8", fontSize: 12, fontWeight: 800, whiteSpace: "nowrap" }}>
            {node.label}
          </div>
          {node.sublabel && (
            <div style={{ color: accent, fontSize: 10, fontWeight: 700, fontFamily: "monospace", whiteSpace: "nowrap" }}>
              {node.sublabel}
            </div>
          )}
        </div>
      </Html>
    </group>
  );
};
