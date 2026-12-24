import React, { useMemo } from "react";
import { Html } from "@react-three/drei";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import * as THREE from "three";
import { SceneNode, THEME_COLORS } from "../schema";
import { FailoverX } from "./FailoverX";

interface GlassServerNodeProps {
  node: SceneNode;
}

/**
 * 2. GlassServerNode — Frosted dark glass cube using MeshPhysicalMaterial + rim lighting + crisp HTML label.
 */
export const GlassServerNode: React.FC<GlassServerNodeProps> = ({ node }) => {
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

  // Deterministic subtle hover bob + shake on failure
  const bobY = Math.sin(sec * 2.1 + node.position[0]) * 0.08;
  const failShake =
    isFailed && sec - (node.failAtSec ?? 0) < 0.8
      ? Math.sin((sec - (node.failAtSec ?? 0)) * 42) * 0.09
      : 0;

  const edgesGeo = useMemo(() => {
    const box = new THREE.BoxGeometry(1.55, 1.55, 1.55);
    return new THREE.EdgesGeometry(box);
  }, []);

  const dimFactor = isFailed ? 0.45 : 1.0;

  return (
    <group
      position={[
        node.position[0] + failShake,
        node.position[1] + bobY,
        node.position[2],
      ]}
      scale={entryScale}
    >
      {/* Frosted glass cube */}
      <mesh>
        <boxGeometry args={[1.55, 1.55, 1.55]} />
        <meshPhysicalMaterial
          color="#0b1624"
          emissive={accent}
          emissiveIntensity={0.22 * dimFactor}
          roughness={0.2}
          metalness={0.15}
          transmission={0.35}
          thickness={0.6}
          clearcoat={0.85}
          clearcoatRoughness={0.15}
          transparent
          opacity={0.88}
        />
      </mesh>

      {/* Glowing wireframe rim */}
      <lineSegments geometry={edgesGeo} scale={[1.015, 1.015, 1.015]}>
        <lineBasicMaterial color={accent} />
      </lineSegments>

      {/* Rotating inner core */}
      <mesh rotation={[sec * 0.9, sec * 1.3, 0]}>
        <octahedronGeometry args={[0.36, 0]} />
        <meshStandardMaterial
          color={accent}
          emissive={accent}
          emissiveIntensity={isFailed ? 0.4 : 1.2}
        />
      </mesh>

      {/* Subtle rim point light */}
      <pointLight color={accent} intensity={isFailed ? 0.6 : 1.2} distance={5} />

      {/* Failure X indicator */}
      {isFailed && <FailoverX activeSinceSec={node.failAtSec ?? 0} />}

      {/* Crisp 2D DOM label anchored in 3D */}
      <Html
        position={[0, -1.28, 0]}
        center
        style={{ pointerEvents: "none", userSelect: "none" }}
      >
        <div
          style={{
            background: "rgba(10, 18, 28, 0.9)",
            border: `1.5px solid ${accent}`,
            borderRadius: 10,
            padding: "6px 12px",
            textAlign: "center",
            minWidth: 132,
            boxShadow: `0 0 18px ${accent}33`,
            fontFamily: "Inter, system-ui, sans-serif",
            opacity: interpolate(entryScale, [0, 1], [0, 1]),
          }}
        >
          <div
            style={{
              color: "#f0f4f8",
              fontSize: 13,
              fontWeight: 800,
              letterSpacing: "0.04em",
              whiteSpace: "nowrap",
            }}
          >
            {isPromoted ? `${node.label} (PRIMARY)` : node.label}
          </div>
          {node.sublabel && (
            <div
              style={{
                color: accent,
                fontSize: 11,
                fontWeight: 700,
                fontFamily: "monospace",
                marginTop: 2,
                whiteSpace: "nowrap",
              }}
            >
              {isFailed ? "FAILED / TIMEOUT" : node.sublabel}
            </div>
          )}
        </div>
      </Html>
    </group>
  );
};
