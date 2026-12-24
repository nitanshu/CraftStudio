import React, { useMemo } from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import * as THREE from "three";
import { SceneBeam, SceneNode, THEME_COLORS } from "../schema";

interface PacketBeamProps {
  beam: SceneBeam;
  nodes: SceneNode[];
}

/**
 * 4. PacketBeam — Deterministic glowing data packets traveling along a CatmullRomCurve3.
 */
export const PacketBeam: React.FC<PacketBeamProps> = ({ beam, nodes }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = frame / fps;

  const fromNode = nodes.find((n) => n.id === beam.fromId);
  const toNode = nodes.find((n) => n.id === beam.toId);
  if (!fromNode || !toNode) return null;

  const active =
    sec >= (beam.startSec ?? 0) &&
    (beam.endSec === undefined || sec <= beam.endSec);

  const isFailed = beam.failOnSec !== undefined && sec >= beam.failOnSec;
  const colorHex = isFailed ? THEME_COLORS.red : THEME_COLORS[beam.color];

  const { curve, tubeGeo } = useMemo(() => {
    const p0 = new THREE.Vector3(...fromNode.position);
    const p2 = new THREE.Vector3(...toNode.position);
    const mid = p0.clone().add(p2).multiplyScalar(0.5);
    mid.y += 1.05;
    const c = new THREE.CatmullRomCurve3([p0, mid, p2]);
    const g = new THREE.TubeGeometry(c, 36, 0.032, 8, false);
    return { curve: c, tubeGeo: g };
  }, [fromNode.position, toNode.position]);

  if (!active) return null;

  const packetOffsets = [0, 0.33, 0.66];

  return (
    <group>
      <mesh geometry={tubeGeo}>
        <meshBasicMaterial
          color={colorHex}
          transparent
          opacity={isFailed ? 0.18 : 0.42}
        />
      </mesh>
      {!isFailed &&
        packetOffsets.map((off, idx) => {
          const u = ((sec * beam.speed + off) % 1 + 1) % 1;
          const pos = curve.getPointAt(u);
          return (
            <mesh key={idx} position={[pos.x, pos.y, pos.z]}>
              <sphereGeometry args={[0.13, 14, 14]} />
              <meshBasicMaterial color={colorHex} />
            </mesh>
          );
        })}
    </group>
  );
};
