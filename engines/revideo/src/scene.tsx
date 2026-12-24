import { Audio, Circle, Layout, Line, Node, Rect, Txt, makeScene2D } from '@revideo/2d';
import { Vector2, all, createRef, useScene, waitFor } from '@revideo/core';

interface SceneNodeSpec {
  id?: string;
  label: string;
  sublabel?: string;
  accent?: string;
}

interface SceneSegmentSpec {
  id?: string;
  title?: string;
  subtitle?: string;
  startSec?: number;
  durationSec?: number;
  nodes?: SceneNodeSpec[];
  edges?: [number, number][];
  takeaway?: string;
  caption?: string;
}

interface PayloadSpec {
  title: string;
  badge: string;
  aspectRatio: '16:9' | '9:16';
  width: number;
  height: number;
  fps: number;
  durationSec: number;
  takeaway?: string;
  audioUrl?: string;
  captions?: Array<{ start: number; end: number; text: string }>;
  scenes: SceneSegmentSpec[];
}

function getNodePositions(count: number, isVertical: boolean): Vector2[] {
  const safeCount = Math.max(1, count);
  if (isVertical) {
    // Revideo centers (0,0) on canvas: vertical stack kept inside 80% safe region
    const topY = -280;
    const bottomY = 300;
    const step = safeCount > 1 ? (bottomY - topY) / (safeCount - 1) : 0;
    return Array.from({ length: safeCount }, (_, i) => new Vector2(0, Math.round(topY + i * step)));
  }
  const leftX = safeCount <= 2 ? -360 : -540;
  const rightX = safeCount <= 2 ? 360 : 540;
  const step = safeCount > 1 ? (rightX - leftX) / (safeCount - 1) : 0;
  return Array.from({ length: safeCount }, (_, i) => new Vector2(Math.round(leftX + i * step), 20));
}

export default makeScene2D('main', function* (view) {
  const payload = useScene().variables.get<PayloadSpec>('payload', {
    title: 'Pipeline Overview',
    badge: 'VISUAL BREAKDOWN',
    aspectRatio: '16:9',
    width: 1920,
    height: 1080,
    fps: 30,
    durationSec: 6,
    scenes: [
      {
        title: 'Pipeline Overview',
        durationSec: 6,
        nodes: [
          { label: 'Input', sublabel: 'STAGE 01', accent: '#66fcf1' },
          { label: 'Process', sublabel: 'STAGE 02', accent: '#38bdf8' },
          { label: 'Output', sublabel: 'STAGE 03', accent: '#10b981' },
        ],
        edges: [
          [0, 1],
          [1, 2],
        ],
        takeaway: 'Clean modular stage progression',
        caption: '',
      },
    ],
  })();

  const W = payload.width || 1920;
  const H = payload.height || 1080;
  const isVertical = H > W;
  const scenes = payload.scenes && payload.scenes.length ? payload.scenes : [];

  const hudRef = createRef<Layout>();
  const stageRoot = createRef<Layout>();
  const captionTextRef = createRef<Txt>();
  const captionWrapRef = createRef<Rect>();

  // Ambient obsidian grid backdrop
  const gridCols = Math.ceil(W / 96);
  const gridRows = Math.ceil(H / 96);
  view.add(
    <>
      <Rect width={W} height={H} fill="#07080c" />
      {Array.from({ length: gridCols }, (_, i) => {
        const x = -W / 2 + i * 96;
        return <Line key={`gx-${i}`} points={[[x, -H / 2], [x, H / 2]]} stroke="rgba(102,252,241,0.06)" lineWidth={1} />;
      })}
      {Array.from({ length: gridRows }, (_, i) => {
        const y = -H / 2 + i * 96;
        return <Line key={`gy-${i}`} points={[[-W / 2, y], [W / 2, y]]} stroke="rgba(102,252,241,0.06)" lineWidth={1} />;
      })}
    </>,
  );

  // Optional synced voiceover track served locally via Vite public folder
  if (payload.audioUrl) {
    view.add(<Audio src={payload.audioUrl} play={true} />);
  }

  // Non-overlapping Top HUD (80% title-safe zone)
  const hudY = isVertical ? -H / 2 + 235 : -H / 2 + 125;
  view.add(
    <Layout ref={hudRef} y={hudY} direction="column" alignItems="center" gap={14} opacity={0} layout>
      <Rect
        paddingLeft={22}
        paddingRight={22}
        paddingTop={8}
        paddingBottom={8}
        radius={999}
        fill="#0e222a"
        stroke="#66fcf1"
        lineWidth={2}
      >
        <Txt
          text={String(payload.badge || 'EXPLAINER').toUpperCase()}
          fontFamily="DejaVu Sans Mono, monospace"
          fontSize={isVertical ? 22 : 19}
          fontWeight={700}
          fill="#66fcf1"
        />
      </Rect>
      <Txt
        text={payload.title || 'Visual Explainer'}
        fontFamily="DejaVu Sans, sans-serif"
        fontSize={isVertical ? 48 : 50}
        fontWeight={800}
        fill="#f8fafc"
        textAlign="center"
        textWrap={true}
        maxWidth={Math.round(W * 0.82)}
      />
    </Layout>,
  );

  view.add(<Layout ref={stageRoot} />);

  // Dedicated bottom caption track inside safe zone (never collides with nodes or platform chrome)
  const capY = isVertical ? H / 2 - 265 : H / 2 - 90;
  view.add(
    <Rect
      ref={captionWrapRef}
      y={capY}
      paddingLeft={28}
      paddingRight={28}
      paddingTop={14}
      paddingBottom={14}
      radius={16}
      fill="rgba(7, 8, 12, 0.90)"
      stroke="rgba(255, 255, 255, 0.18)"
      lineWidth={1.5}
      opacity={0}
      layout
    >
      <Txt
        ref={captionTextRef}
        text=""
        fontFamily="DejaVu Sans, sans-serif"
        fontSize={isVertical ? 28 : 24}
        fontWeight={700}
        fill="#ffffff"
        textAlign="center"
        textWrap={true}
        maxWidth={Math.round(W * 0.78)}
      />
    </Rect>,
  );

  yield* hudRef().opacity(1, 0.35);

  const nodeW = isVertical ? 540 : 370;
  const nodeH = isVertical ? 156 : 176;

  for (let sIdx = 0; sIdx < scenes.length; sIdx += 1) {
    const sc = scenes[sIdx];
    const dur = Math.max(1.5, Number(sc.durationSec || payload.durationSec || 6));
    const nodes = sc.nodes || [];
    const edges = sc.edges || [];
    const positions = getNodePositions(nodes.length, isVertical);

    const layerRef = createRef<Layout>();
    const nodeRefs = nodes.map(() => createRef<Rect>());
    const pktRefs = edges.map(() => createRef<Circle>());
    const takeawayRef = createRef<Rect>();

    const subY = isVertical ? -H / 2 + 375 : -H / 2 + 245;
    const takeawayY = isVertical ? 490 : H / 2 - (sc.caption ? 185 : 105);

    stageRoot().add(
      <Layout ref={layerRef} opacity={0}>
        <Rect
          y={subY}
          paddingLeft={24}
          paddingRight={24}
          paddingTop={8}
          paddingBottom={8}
          radius={12}
          fill="rgba(255,255,255,0.05)"
          stroke="rgba(255,255,255,0.14)"
          lineWidth={1}
          layout
        >
          <Txt
            text={sc.title || payload.title}
            fontFamily="DejaVu Sans, sans-serif"
            fontSize={isVertical ? 26 : 24}
            fontWeight={700}
            fill="#cbd5e1"
          />
        </Rect>

        {edges.map((edge, eIdx) => {
          const pA = positions[edge[0]];
          const pB = positions[edge[1]];
          if (!pA || !pB) return null;
          const startPt = isVertical ? new Vector2(pA.x, pA.y + nodeH / 2) : new Vector2(pA.x + nodeW / 2, pA.y);
          const endPt = isVertical ? new Vector2(pB.x, pB.y - nodeH / 2) : new Vector2(pB.x - nodeW / 2, pB.y);
          const col = nodes[edge[1]]?.accent || '#66fcf1';
          return (
            <Node key={`edge-grp-${eIdx}`}>
              <Line
                points={[startPt, endPt]}
                stroke={col}
                lineWidth={isVertical ? 5 : 4}
                lineDash={[12, 8]}
                endArrow
                arrowSize={14}
                opacity={0.9}
              />
              <Circle
                ref={pktRefs[eIdx]}
                position={startPt}
                size={isVertical ? 22 : 18}
                fill="#ffffff"
                stroke={col}
                lineWidth={4}
              />
            </Node>
          );
        })}

        {nodes.map((nd, nIdx) => {
          const pos = positions[nIdx];
          const col = nd.accent || '#66fcf1';
          return (
            <Rect
              ref={nodeRefs[nIdx]}
              x={pos.x}
              y={pos.y}
              width={nodeW}
              height={nodeH}
              radius={22}
              fill="#0f151f"
              stroke={col}
              lineWidth={3}
              opacity={0}
              scale={0.92}
              direction="column"
              alignItems="center"
              justifyContent="center"
              gap={10}
              padding={18}
              layout
            >
              <Txt
                text={String(nd.sublabel || `STAGE 0${nIdx + 1}`).toUpperCase()}
                fontFamily="DejaVu Sans Mono, monospace"
                fontSize={isVertical ? 20 : 17}
                fontWeight={700}
                fill={col}
              />
              <Txt
                text={nd.label || `Stage ${nIdx + 1}`}
                fontFamily="DejaVu Sans, sans-serif"
                fontSize={isVertical ? 32 : 28}
                fontWeight={800}
                fill="#f8fafc"
                textAlign="center"
                textWrap={true}
                maxWidth={nodeW - 36}
              />
            </Rect>
          );
        })}

        {sc.takeaway ? (
          <Rect
            ref={takeawayRef}
            y={takeawayY}
            paddingLeft={28}
            paddingRight={28}
            paddingTop={14}
            paddingBottom={14}
            radius={16}
            fill="rgba(16, 185, 129, 0.14)"
            stroke="rgba(16, 185, 129, 0.60)"
            lineWidth={2}
            opacity={0}
            layout
          >
            <Txt
              text={sc.takeaway}
              fontFamily="DejaVu Sans, sans-serif"
              fontSize={isVertical ? 26 : 24}
              fontWeight={700}
              fill="#d1fae5"
              textAlign="center"
              textWrap={true}
              maxWidth={Math.round(W * 0.78)}
            />
          </Rect>
        ) : null}
      </Layout>,
    );

    const capLine = (sc.caption || '').trim();
    if (capLine) {
      captionTextRef().text(capLine);
    }

    const introT = Math.min(0.4, dur * 0.16);
    const nodeAnims = nodeRefs.map((nr) => all(nr().opacity(1, 0.35), nr().scale(1, 0.35)));
    yield* all(
      layerRef().opacity(1, introT),
      capLine ? captionWrapRef().opacity(1, 0.25) : waitFor(0),
      ...nodeAnims,
    );

    const packetDur = Math.max(0.6, dur - introT - 0.55);
    const packetAnims = edges
      .map((edge, eIdx) => {
        const pA = positions[edge[0]];
        const pB = positions[edge[1]];
        const pkt = pktRefs[eIdx]?.();
        if (!pA || !pB || !pkt) return null;
        const endPt = isVertical ? new Vector2(pB.x, pB.y - nodeH / 2) : new Vector2(pB.x - nodeW / 2, pB.y);
        return pkt.position(endPt, packetDur);
      })
      .filter(Boolean);

    yield* all(
      sc.takeaway ? takeawayRef().opacity(1, 0.35) : waitFor(0),
      ...packetAnims,
    );

    const spent = introT + packetDur;
    const rem = dur - spent;
    if (sIdx < scenes.length - 1) {
      const fadeOut = Math.min(0.3, Math.max(0.15, rem * 0.5));
      if (rem - fadeOut > 0.05) yield* waitFor(rem - fadeOut);
      yield* all(layerRef().opacity(0, fadeOut), captionWrapRef().opacity(0, fadeOut * 0.8));
      layerRef().remove();
    } else if (rem > 0.05) {
      yield* waitFor(rem);
    }
  }
});
