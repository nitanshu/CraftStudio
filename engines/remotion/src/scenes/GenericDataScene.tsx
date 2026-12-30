import React from "react";
import {
  AlertTriangle,
  ArrowRight,
  Bell,
  CheckCircle2,
  Cloud,
  Code2,
  Cpu,
  Database,
  Layers,
  MessageSquare,
  Network,
  Plus,
  ShieldCheck,
  Webhook,
  XCircle,
} from "lucide-react";
import { Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { BarChart } from "../components/BarChart";
import { ComparisonTable } from "../components/ComparisonTable";
import { DonutChart } from "../components/DonutChart";
import { RangeBar } from "../components/RangeBar";
import { StatCard } from "../components/StatCard";
import { COLORS, FONTS, ambientPulse, easeOutProgress, springProgress } from "../theme";
import type { RemotionSceneSpec } from "../types";

interface GenericDataSceneProps {
  scene: RemotionSceneSpec;
  logoFile?: string;
  isVertical: boolean;
}

export const GenericDataScene: React.FC<GenericDataSceneProps> = ({
  scene,
  logoFile = "distributed_craft_logo.png",
  isVertical,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const d = scene.chartData || {};
  const vtype = scene.visualType || "key_points_grid";
  const dur = Math.max(45, scene.durationInFrames || 120);

  const smoothWin = (start: number, end: number, ramp = 10) => {
    const enter = interpolate(frame, [start - ramp / 2, start + ramp / 2], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
    const exit = interpolate(frame, [end - ramp / 2, end + ramp / 2], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
    return enter * exit;
  };

  const hdr = springProgress(frame, fps, 0);
  const hdrY = interpolate(hdr, [0, 1], [-14, 0]);
  const pad = isVertical ? "105px 44px 70px" : "92px 90px 64px";

  const HeaderBlock = (
    <div style={{ textAlign: "center", opacity: hdr, transform: `translateY(${hdrY}px)`, maxWidth: isVertical ? 960 : 1460 }}>
      <div
        style={{
          fontFamily: FONTS.heading,
          fontSize: isVertical ? 38 : 48,
          fontWeight: 800,
          color: COLORS.white,
          lineHeight: 1.2,
          overflowWrap: "break-word",
          whiteSpace: "normal",
        }}
      >
        {scene.title}
      </div>
      {scene.subtitle && (
        <div style={{ fontFamily: FONTS.body, fontSize: isVertical ? 20 : 23, color: COLORS.slate, marginTop: 8 }}>
          {scene.subtitle}
        </div>
      )}
    </div>
  );

  // 0. CLEAN TITLE HERO (Kafka-101 / non-% opening — never says "OPENING HOOK")
  if (vtype === "title_hero") {
    const badgeSpring = springProgress(frame, fps, 4);
    const titleSpring = springProgress(frame, fps, 14);
    const subSpring = springProgress(frame, fps, 28);
    const pills = (d.heroPills || []).slice(0, 4);
    const pulse = ambientPulse(frame, 68, 0.94, 1.04);
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 28 }}>
        <div
          style={{
            width: 88,
            height: 88,
            borderRadius: 24,
            backgroundColor: "rgba(56, 189, 248, 0.12)",
            border: `2px solid ${COLORS.cyan}88`,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            opacity: badgeSpring,
            transform: `scale(${badgeSpring * pulse})`,
            boxShadow: "0 0 42px rgba(56, 189, 248, 0.25)",
          }}
        >
          <Network size={44} color={COLORS.cyan} />
        </div>
        {d.heroBadge && (
          <div
            style={{
              padding: "9px 22px",
              borderRadius: 999,
              backgroundColor: "rgba(52, 211, 153, 0.12)",
              border: `1px solid ${COLORS.emerald}66`,
              fontFamily: FONTS.mono,
              fontSize: 18,
              fontWeight: 700,
              color: COLORS.emerald,
              letterSpacing: "0.08em",
              opacity: badgeSpring,
            }}
          >
            {d.heroBadge}
          </div>
        )}
        <div
          style={{
            fontFamily: FONTS.heading,
            fontSize: isVertical ? 54 : 74,
            fontWeight: 800,
            color: COLORS.white,
            textAlign: "center",
            lineHeight: 1.12,
            letterSpacing: "-0.02em",
            maxWidth: isVertical ? 940 : 1380,
            opacity: titleSpring,
            transform: `translateY(${interpolate(titleSpring, [0, 1], [22, 0])}px)`,
            textShadow: "0 0 48px rgba(56, 189, 248, 0.22)",
          }}
        >
          {scene.title}
        </div>
        {scene.subtitle && (
          <div
            style={{
              fontFamily: FONTS.body,
              fontSize: isVertical ? 22 : 28,
              color: COLORS.slate,
              textAlign: "center",
              lineHeight: 1.45,
              maxWidth: isVertical ? 900 : 1120,
              opacity: subSpring,
            }}
          >
            {scene.subtitle}
          </div>
        )}
        {pills.length > 0 && (
          <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "center", gap: 16, marginTop: 10 }}>
            {pills.map((p, idx) => {
              const col = [COLORS.cyan, COLORS.emerald, COLORS.amber][idx % 3];
              const pa = springProgress(frame, fps, 36 + idx * 14);
              return (
                <div
                  key={`${p}-${idx}`}
                  style={{
                    padding: "13px 26px",
                    borderRadius: 999,
                    backgroundColor: COLORS.card,
                    border: `1.5px solid ${col}66`,
                    fontFamily: FONTS.mono,
                    fontSize: isVertical ? 17 : 19,
                    fontWeight: 700,
                    color: COLORS.white,
                    opacity: pa,
                    transform: `translateY(${interpolate(pa, [0, 1], [14, 0])}px)`,
                  }}
                >
                  {p}
                </div>
              );
            })}
          </div>
        )}
      </div>
    );
  }

  // 1. HERO COUNTER + OPTIONAL SPLIT CONTRAST PILL
  if (vtype === "hero_counter") {
    const target = Number(d.counterTarget ?? 100);
    const pct = easeOutProgress(frame, 8, 52);
    const val = Math.round(target * pct);
    const badgeSpring = springProgress(frame, fps, 24);
    const contrastSpring = springProgress(frame, fps, 48);
    const pulse = ambientPulse(frame, 60, 0.94, 1.04);

    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad }}>
        {d.surgeBadge && (
          <div
            style={{
              marginBottom: 22,
              padding: "10px 24px",
              borderRadius: 999,
              backgroundColor: "rgba(56, 189, 248, 0.12)",
              border: `1px solid ${COLORS.cyan}66`,
              fontFamily: FONTS.mono,
              fontSize: isVertical ? 19 : 22,
              fontWeight: 700,
              color: COLORS.cyan,
              opacity: badgeSpring,
              transform: `scale(${interpolate(badgeSpring, [0, 1], [0.85, 1]) * pulse})`,
            }}
          >
            {d.surgeBadge}
          </div>
        )}

        <div
          style={{
            fontFamily: FONTS.mono,
            fontSize: isVertical ? 116 : 176,
            fontWeight: 800,
            color: COLORS.white,
            letterSpacing: "-0.04em",
            lineHeight: 1,
            textShadow: "0 0 60px rgba(56, 189, 248, 0.35)",
          }}
        >
          <span style={{ color: COLORS.cyan }}>{d.counterPrefix || ""}</span>
          {val.toLocaleString("en-IN")}
          <span style={{ color: COLORS.emerald }}>{d.counterSuffix || ""}</span>
        </div>

        <div style={{ marginTop: 22, fontFamily: FONTS.heading, fontSize: isVertical ? 26 : 34, fontWeight: 600, color: COLORS.slate, textAlign: "center", maxWidth: 1180 }}>
          {d.subtitle || scene.title}
        </div>

        {d.contrastLeft && d.contrastRight && (
          <div
            style={{
              marginTop: 34,
              display: "inline-flex",
              flexDirection: isVertical ? "column" : "row",
              alignItems: "center",
              gap: isVertical ? 10 : 20,
              padding: "16px 32px",
              borderRadius: 20,
              backgroundColor: "rgba(17, 24, 39, 0.9)",
              border: `1px solid ${COLORS.borderStrong}`,
              opacity: contrastSpring,
              transform: `translateY(${interpolate(contrastSpring, [0, 1], [16, 0])}px)`,
            }}
          >
            <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
              <span style={{ fontFamily: FONTS.mono, fontSize: 34, fontWeight: 800, color: COLORS.amber }}>{d.contrastLeft.value}</span>
              <span style={{ fontFamily: FONTS.mono, fontSize: 15, color: COLORS.slate }}>({d.contrastLeft.label})</span>
            </div>
            <span style={{ fontFamily: FONTS.mono, fontSize: 22, fontWeight: 800, color: COLORS.cyan }}>vs</span>
            <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
              <span style={{ fontFamily: FONTS.mono, fontSize: 34, fontWeight: 800, color: COLORS.emerald }}>{d.contrastRight.value}</span>
              <span style={{ fontFamily: FONTS.mono, fontSize: 15, color: COLORS.slate }}>({d.contrastRight.label})</span>
            </div>
          </div>
        )}
      </div>
    );
  }

  // 2. VERTICAL BAR CHART (0 - maxScale)
  if (vtype === "bar_chart") {
    const bars = d.bars || [];
    const chips = d.chips || [];
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 22 }}>
        <div style={{ width: "100%", maxWidth: isVertical ? 960 : 1380 }}>
          <BarChart
            title={scene.title}
            source={d.sourceLabel}
            maxScale={Number(d.maxScale || 20)}
            bars={bars}
            startDelay={10}
            isVertical={isVertical}
          />
        </div>
        {chips.length > 0 && (
          <div style={{ display: "flex", flexDirection: isVertical ? "column" : "row", gap: 16, width: "100%", maxWidth: isVertical ? 960 : 1380 }}>
            {chips.slice(0, 4).map((ch, idx) => {
              const col = [COLORS.cyan, COLORS.emerald, COLORS.amber, COLORS.cyan][idx % 4];
              const anim = springProgress(frame, fps, 60 + idx * 45);
              return (
                <div
                  key={`${ch}-${idx}`}
                  style={{
                    flex: 1,
                    padding: "13px 18px",
                    borderRadius: 14,
                    backgroundColor: COLORS.card,
                    border: `1px solid ${col}55`,
                    fontFamily: FONTS.mono,
                    fontSize: 17,
                    fontWeight: 700,
                    color: col,
                    textAlign: "center",
                    opacity: anim,
                    transform: `translateY(${interpolate(anim, [0, 1], [14, 0])}px)`,
                  }}
                >
                  {ch}
                </div>
              );
            })}
          </div>
        )}
      </div>
    );
  }

  // 3. DONUT / RING PROGRESS GRID (sequential spotlighting synced across scene duration)
  if (vtype === "donut_grid") {
    const donuts = d.donuts || [];
    const bottomAnim = springProgress(frame, fps, 42);
    const seqCount = donuts.length + (d.calloutValue ? 1 : 0);
    const winStart = Math.min(36, Math.round(dur * 0.22));
    const winSpan = Math.max(24, Math.floor((dur - winStart - 8) / Math.max(1, seqCount)));
    const activeWeights = Array.from({ length: seqCount }, (_, i) =>
      smoothWin(winStart + i * winSpan, winStart + (i + 1) * winSpan, 10)
    );
    const anySeq = Math.max(0, ...activeWeights);
    const calloutW = d.calloutValue ? activeWeights[donuts.length] || 0 : 0;
    const pillPulse = ambientPulse(frame, 48, 0.96, 1.04);
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 32 }}>
        <div style={{ textAlign: "center", opacity: hdr, transform: `translateY(${hdrY}px)` }}>
          <div style={{ fontFamily: FONTS.heading, fontSize: isVertical ? 38 : 48, fontWeight: 800, color: COLORS.white }}>{scene.title}</div>
          {d.sourceLabel && <div style={{ fontFamily: FONTS.mono, fontSize: 18, color: COLORS.cyan, marginTop: 8 }}>{d.sourceLabel}</div>}
        </div>

        <div style={{ display: "flex", flexDirection: isVertical ? "column" : "row", gap: 32, width: "100%", maxWidth: isVertical ? 900 : 1340 }}>
          {donuts.map((dn, idx) => {
            const fw = interpolate(anySeq, [0, 1], [0.5, 0.1 + 0.9 * (activeWeights[idx] || 0) + 0.2 * calloutW]);
            return (
              <DonutChart
                key={`${dn.percentage}-${idx}`}
                percentage={dn.percentage}
                caption={dn.caption}
                color={dn.color || (idx % 2 === 0 ? COLORS.cyan : COLORS.emerald)}
                delay={10 + idx * 18}
                size={isVertical ? 160 : 200}
                focusWeight={fw}
              />
            );
          })}
        </div>

        {(d.calloutValue || d.reminderPill) && (
          <div
            style={{
              display: "flex",
              flexDirection: isVertical ? "column" : "row",
              alignItems: "center",
              justifyContent: "center",
              gap: 20,
              width: "100%",
              maxWidth: isVertical ? 900 : 1340,
              opacity: bottomAnim,
              transform: `translateY(${interpolate(bottomAnim, [0, 1], [16, 0])}px)`,
            }}
          >
            {d.calloutValue && (
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 16,
                  padding: "16px 28px",
                  borderRadius: 18,
                  backgroundColor: calloutW > 0.25 ? COLORS.cardElevated : COLORS.card,
                  border: `${1 + calloutW}px solid ${calloutW > 0.2 ? COLORS.amber : `${COLORS.amber}66`}`,
                  transform: `scale(${1 + calloutW * 0.04 * pillPulse})`,
                  boxShadow: calloutW > 0.1 ? `0 0 ${34 * calloutW}px rgba(251, 191, 36, ${0.38 * calloutW})` : "none",
                }}
              >
                <span style={{ fontFamily: FONTS.mono, fontSize: 36, fontWeight: 800, color: COLORS.amber }}>{d.calloutValue}</span>
                <span style={{ fontFamily: FONTS.body, fontSize: 20, fontWeight: 600, color: COLORS.white }}>{d.calloutText || ""}</span>
              </div>
            )}
            {d.reminderPill && (
              <div style={{ padding: "16px 26px", borderRadius: 999, backgroundColor: "rgba(251, 191, 36, 0.12)", border: `1px solid ${COLORS.amber}66`, fontFamily: FONTS.mono, fontSize: 18, fontWeight: 700, color: COLORS.amber }}>
                {d.reminderPill}
              </div>
            )}
          </div>
        )}
      </div>
    );
  }

  // 4. SHARED-AXIS HORIZONTAL RANGE BARS (auto sequential milestone spotlighting)
  if (vtype === "range_bars") {
    const ranges = d.ranges || [];
    const cardSpring = springProgress(frame, fps, 68);
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 22 }}>
        {HeaderBlock}
        <div style={{ width: "100%", maxWidth: isVertical ? 960 : 1380, display: "flex", flexDirection: "column", gap: 20 }}>
          {ranges.map((rb, idx) => {
            const msCount = rb.milestones?.length || 0;
            const winStart = Math.min(48, Math.round(dur * 0.28));
            const winSpan = msCount > 0 ? Math.max(18, Math.floor((dur - winStart - 8) / msCount)) : 0;
            const mWindows = msCount > 0
              ? rb.milestones!.map((_, mi) => ({ startFrame: winStart + mi * winSpan, endFrame: winStart + (mi + 1) * winSpan }))
              : undefined;
            return (
              <RangeBar
                key={`${rb.title}-${idx}`}
                title={rb.title}
                meta={rb.meta}
                minVal={rb.minVal}
                maxVal={rb.maxVal}
                scaleMax={Number(d.scaleMax || 80)}
                unit={d.unit || "LPA"}
                accentColor={rb.color || (idx === 0 ? COLORS.amber : COLORS.cyan)}
                gradientTo={rb.gradientTo || (idx > 0 ? COLORS.emerald : undefined)}
                rangeHeadline={rb.rangeHeadline}
                marker={rb.marker}
                milestones={rb.milestones}
                milestoneWindows={mWindows}
                delay={10 + idx * 24}
              />
            );
          })}

          {d.summaryCard && (
            <div
              style={{
                display: "flex",
                flexDirection: isVertical ? "column" : "row",
                alignItems: isVertical ? "flex-start" : "center",
                justifyContent: "space-between",
                gap: 12,
                padding: "20px 32px",
                borderRadius: 20,
                backgroundColor: COLORS.cardElevated,
                border: `1.5px solid ${COLORS.emerald}77`,
                opacity: cardSpring,
                transform: `translateY(${interpolate(cardSpring, [0, 1], [16, 0])}px)`,
              }}
            >
              <div style={{ display: "flex", alignItems: "baseline", gap: 18, flexWrap: "wrap" }}>
                <span style={{ fontFamily: FONTS.mono, fontSize: 40, fontWeight: 800, color: COLORS.emerald }}>{d.summaryCard.amount}</span>
                <span style={{ fontFamily: FONTS.heading, fontSize: 22, fontWeight: 700, color: COLORS.white }}>{d.summaryCard.label}</span>
              </div>
              {d.summaryCard.badge && (
                <span style={{ padding: "7px 16px", borderRadius: 999, backgroundColor: "rgba(56, 189, 248, 0.14)", border: `1px solid ${COLORS.cyan}55`, fontFamily: FONTS.mono, fontSize: 15, fontWeight: 700, color: COLORS.cyan }}>
                  {d.summaryCard.badge}
                </span>
              )}
            </div>
          )}
        </div>
      </div>
    );
  }

  // 5. SIDE-BY-SIDE COMPARISON TABLE
  if (vtype === "comparison_table") {
    const footerSpring = springProgress(frame, fps, 85);
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 30 }}>
        {HeaderBlock}
        <ComparisonTable
          leftTitle={d.leftColumnTitle || "Baseline / Traditional"}
          rightTitle={d.rightColumnTitle || "Modern / Target"}
          rows={d.rows || []}
          isVertical={isVertical}
        />
        {d.footerNote && (
          <div style={{ padding: "12px 26px", borderRadius: 16, backgroundColor: COLORS.card, border: `1px solid ${COLORS.border}`, fontFamily: FONTS.body, fontSize: 20, color: COLORS.white, opacity: footerSpring }}>
            {d.footerNote}
          </div>
        )}
      </div>
    );
  }

  // 6. STAT CALLOUT + CAUSE TAGS
  if (vtype === "stat_callout") {
    const tags = d.tags || [];
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 26 }}>
        <div style={{ width: "100%", maxWidth: isVertical ? 940 : 1080 }}>
          <StatCard
            title={scene.title}
            value={d.statValue || "—"}
            valueFontSize={isVertical ? 88 : 124}
            subtitle={d.statSubtitle || scene.subtitle}
            source={d.sourceLabel}
            badge={d.statBadge || "KEY INSIGHT"}
            accentColor={COLORS.amber}
            icon={<AlertTriangle size={26} color={COLORS.amber} />}
            delay={4}
          />
        </div>
        {tags.length > 0 && (
          <div style={{ display: "flex", flexDirection: isVertical ? "column" : "row", gap: 16, width: "100%", maxWidth: isVertical ? 940 : 1080 }}>
            {tags.slice(0, 4).map((t, idx) => {
              const anim = springProgress(frame, fps, 40 + idx * 24);
              return (
                <div
                  key={`${t}-${idx}`}
                  style={{
                    flex: 1,
                    padding: "16px 20px",
                    borderRadius: 16,
                    backgroundColor: COLORS.card,
                    border: `1px solid ${COLORS.amber}55`,
                    fontFamily: FONTS.mono,
                    fontSize: 18,
                    fontWeight: 700,
                    color: COLORS.white,
                    textAlign: "center",
                    opacity: anim,
                    transform: `translateY(${interpolate(anim, [0, 1], [14, 0])}px)`,
                  }}
                >
                  {t}
                </div>
              );
            })}
          </div>
        )}
      </div>
    );
  }

  // 7A. KAFKA-101 NUMBERED ROADMAP GRID
  if (vtype === "roadmap_grid") {
    const steps = (d.roadmapSteps || []).slice(0, 6);
    const cols = isVertical ? 1 : steps.length <= 4 ? 2 : 3;
    const activeIdx = Math.min(steps.length - 1, Math.floor((frame / Math.max(1, dur)) * steps.length));
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 30 }}>
        {HeaderBlock}
        <div style={{ display: "grid", gridTemplateColumns: `repeat(${cols}, 1fr)`, gap: 22, width: "100%", maxWidth: isVertical ? 940 : 1500 }}>
          {steps.map((st, idx) => {
            const col = [COLORS.cyan, COLORS.emerald, COLORS.amber][idx % 3];
            const cardSpring = springProgress(frame, fps, 8 + idx * 12);
            const isAct = idx === activeIdx;
            return (
              <div
                key={`${st.num}-${st.title}`}
                style={{
                  backgroundColor: isAct ? COLORS.cardElevated : COLORS.card,
                  border: `1.5px solid ${isAct ? col : `${col}44`}`,
                  borderRadius: 22,
                  padding: "22px 26px",
                  display: "flex",
                  flexDirection: "column",
                  gap: 12,
                  opacity: cardSpring * (isAct ? 1 : 0.78),
                  transform: `translateY(${interpolate(cardSpring, [0, 1], [18, 0])}px) scale(${isAct ? 1.025 : 0.99})`,
                  boxShadow: isAct ? `0 16px 40px rgba(0,0,0,0.45), 0 0 30px ${col}2A` : "none",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <div
                    style={{
                      width: 36,
                      height: 36,
                      borderRadius: "50%",
                      backgroundColor: `${col}22`,
                      border: `2px solid ${col}`,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      fontFamily: FONTS.mono,
                      fontSize: 18,
                      fontWeight: 800,
                      color: col,
                      flexShrink: 0,
                    }}
                  >
                    {st.num}
                  </div>
                  <div style={{ fontFamily: FONTS.heading, fontSize: 23, fontWeight: 800, color: COLORS.white, lineHeight: 1.25 }}>
                    {st.title}
                  </div>
                </div>
                {st.detail && (
                  <div style={{ fontFamily: FONTS.body, fontSize: 17, color: COLORS.slate, lineHeight: 1.4, paddingLeft: 48 }}>
                    {st.detail}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  // 7B. KAFKA-101 PIPELINE FLOW (Producer -> Broker w/ Partition Slots -> Consumer + traveling packet)
  if (vtype === "pipeline_flow") {
    const steps = (d.pipelineSteps || []).slice(0, 3);
    const activeIdx = Math.min(Math.max(0, steps.length - 1), Math.floor((frame / Math.max(1, dur)) * Math.max(1, steps.length)));
    const packetT = (frame % 75) / 75;
    const dashOffset = -(frame * 2.4);
    const icons = [Code2, Database, Cpu];
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 30 }}>
        {HeaderBlock}
        <div
          style={{
            position: "relative",
            width: "100%",
            maxWidth: isVertical ? 940 : 1540,
            backgroundColor: "rgba(17, 24, 39, 0.56)",
            border: `1px solid ${COLORS.border}`,
            borderRadius: 28,
            padding: isVertical ? "28px 24px" : "44px 40px",
            display: "flex",
            flexDirection: isVertical ? "column" : "row",
            alignItems: "center",
            justifyContent: "space-between",
            gap: isVertical ? 22 : 20,
          }}
        >
          {steps.map((st, idx) => {
            const Icon = icons[idx % icons.length];
            const col = [COLORS.cyan, COLORS.emerald, COLORS.amber][idx % 3];
            const isAct = idx === activeIdx;
            const enter = springProgress(frame, fps, 10 + idx * 18);
            const hasSlots = Boolean(st.slots && st.slots.length > 0);
            return (
              <React.Fragment key={`${st.label}-${idx}`}>
                <div
                  style={{
                    flex: hasSlots ? 1.45 : 1,
                    width: isVertical ? "100%" : undefined,
                    backgroundColor: isAct ? COLORS.cardElevated : COLORS.card,
                    border: `2px solid ${isAct ? col : `${col}55`}`,
                    borderRadius: 22,
                    padding: hasSlots ? "26px 26px" : "30px 24px",
                    opacity: enter * (isAct ? 1 : 0.78),
                    transform: `translateY(${interpolate(enter, [0, 1], [16, 0])}px) scale(${isAct ? 1.025 : 0.99})`,
                    boxShadow: isAct ? `0 18px 46px rgba(0,0,0,0.48), 0 0 32px ${col}30` : "none",
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "center",
                    textAlign: "center",
                    gap: 12,
                  }}
                >
                  <div style={{ width: 52, height: 52, borderRadius: 16, backgroundColor: `${col}1F`, border: `1.5px solid ${col}66`, display: "flex", alignItems: "center", justifyContent: "center" }}>
                    <Icon size={28} color={col} />
                  </div>
                  <div style={{ fontFamily: FONTS.heading, fontSize: 25, fontWeight: 800, color: COLORS.white }}>{st.label}</div>
                  {st.sublabel && <div style={{ fontFamily: FONTS.mono, fontSize: 15, color: COLORS.slate }}>{st.sublabel}</div>}
                  {hasSlots && (
                    <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "center", gap: 8, marginTop: 6 }}>
                      {st.slots!.slice(0, 8).map((sl, si) => {
                        const slotHot = (Math.floor(frame / 18) % st.slots!.length) === si;
                        return (
                          <div
                            key={`${sl}-${si}`}
                            style={{
                              minWidth: 44,
                              padding: "8px 10px",
                              borderRadius: 8,
                              backgroundColor: slotHot ? `${col}33` : "#0B1220",
                              border: `1.5px solid ${slotHot ? col : COLORS.borderStrong}`,
                              fontFamily: FONTS.mono,
                              fontSize: 15,
                              fontWeight: 700,
                              color: slotHot ? COLORS.white : COLORS.slate,
                            }}
                          >
                            {sl}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
                {idx < steps.length - 1 && !isVertical && (
                  <div style={{ position: "relative", width: 78, height: 28, display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>
                    <svg width="78" height="28" viewBox="0 0 78 28" style={{ overflow: "visible" }}>
                      <line x1="0" y1="14" x2="66" y2="14" stroke={COLORS.cyan} strokeWidth="3.5" strokeDasharray="8 6" strokeDashoffset={dashOffset} strokeLinecap="round" />
                      <polygon points="74,14 60,6 60,22" fill={COLORS.cyan} />
                      <circle cx={6 + packetT * 58} cy="14" r="5" fill={COLORS.white} stroke={COLORS.emerald} strokeWidth="2.5" />
                    </svg>
                  </div>
                )}
              </React.Fragment>
            );
          })}
        </div>
        {d.pipelineCaption && (
          <div style={{ padding: "12px 26px", borderRadius: 999, backgroundColor: "rgba(52, 211, 153, 0.1)", border: `1px solid ${COLORS.emerald}55`, fontFamily: FONTS.mono, fontSize: 17, color: COLORS.emerald }}>
            {d.pipelineCaption}
          </div>
        )}
      </div>
    );
  }

  // 7C. KAFKA-101 4-QUADRANT REAL-WORLD USE CASES
  if (vtype === "use_case_quadrants") {
    const quads = (d.quadrants || []).slice(0, 4);
    const activeIdx = Math.min(Math.max(0, quads.length - 1), Math.floor((frame / Math.max(1, dur)) * Math.max(1, quads.length)));
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 28 }}>
        {HeaderBlock}
        <div style={{ display: "grid", gridTemplateColumns: isVertical ? "1fr" : "1fr 1fr", gap: 24, width: "100%", maxWidth: isVertical ? 940 : 1500 }}>
          {quads.map((q, idx) => {
            const col = q.color || [COLORS.emerald, COLORS.cyan, COLORS.amber, COLORS.cyan][idx % 4];
            const enter = springProgress(frame, fps, 8 + idx * 14);
            const isAct = idx === activeIdx;
            return (
              <div
                key={`${q.num}-${q.title}`}
                style={{
                  backgroundColor: isAct ? COLORS.cardElevated : COLORS.card,
                  border: `1.5px solid ${isAct ? col : `${col}44`}`,
                  borderRadius: 22,
                  padding: "26px 28px",
                  display: "flex",
                  flexDirection: "column",
                  gap: 18,
                  opacity: enter * (isAct ? 1 : 0.78),
                  transform: `scale(${isAct ? 1.02 : 0.99})`,
                  boxShadow: isAct ? `0 16px 40px rgba(0,0,0,0.45), 0 0 28px ${col}2A` : "none",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <span style={{ padding: "5px 14px", borderRadius: 999, backgroundColor: `${col}22`, border: `1px solid ${col}`, fontFamily: FONTS.mono, fontSize: 15, fontWeight: 800, color: col }}>
                    {q.num} · {q.title}
                  </span>
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10 }}>
                  {q.flow.map((step, si) => (
                    <React.Fragment key={`${step}-${si}`}>
                      <span
                        style={{
                          padding: "10px 16px",
                          borderRadius: 12,
                          backgroundColor: "#0B1220",
                          border: `1px solid ${si === Math.floor(q.flow.length / 2) ? col : COLORS.borderStrong}`,
                          fontFamily: FONTS.mono,
                          fontSize: 16,
                          fontWeight: 700,
                          color: si === Math.floor(q.flow.length / 2) ? col : COLORS.white,
                        }}
                      >
                        {step}
                      </span>
                      {si < q.flow.length - 1 && <ArrowRight size={18} color={COLORS.slate} />}
                    </React.Fragment>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  // 7. ARCHITECTURE WORKFLOW DIAGRAM (with continuous emerald dash-flow feedback loop)
  if (vtype === "arch_flow") {
    const rightNodes = (d.nodes && d.nodes.length ? d.nodes : [{ label: "APIs", sublabel: "Service Layer" }, { label: "Data", sublabel: "Stores" }, { label: "Cloud", sublabel: "Security" }, { label: "AI", sublabel: "Production" }]).slice(0, 4);
    const arcProg = easeOutProgress(frame, 18, 42);
    const fbDash = -(frame * 2.5);
    const fbPulse = ambientPulse(frame, 60, 0.72, 1);
    const icons = [Webhook, Database, Cloud, Cpu];
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 24 }}>
        {HeaderBlock}
        <div
          style={{
            position: "relative",
            width: "100%",
            maxWidth: isVertical ? 940 : 1520,
            backgroundColor: "rgba(17, 24, 39, 0.6)",
            border: `1px solid ${COLORS.border}`,
            borderRadius: 28,
            padding: isVertical ? 28 : "36px 40px 54px",
            display: "grid",
            gridTemplateColumns: isVertical ? "1fr" : "1fr 0.9fr 1.4fr",
            gap: 28,
            alignItems: "center",
          }}
        >
          <div style={{ backgroundColor: COLORS.card, border: `1px solid ${COLORS.cyan}55`, borderRadius: 20, padding: "26px 24px", opacity: springProgress(frame, fps, 10) }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 10 }}>
              <Code2 size={26} color={COLORS.cyan} />
              <span style={{ fontFamily: FONTS.heading, fontSize: 24, fontWeight: 800, color: COLORS.white }}>{d.leftTitle || "Core Engineering"}</span>
            </div>
            <div style={{ fontFamily: FONTS.body, fontSize: 18, color: COLORS.slate }}>{d.leftSub || "Internal repositories & versioned releases"}</div>
          </div>

          <div
            style={{
              backgroundColor: "rgba(251, 191, 36, 0.08)",
              border: `2px dashed ${COLORS.amber}88`,
              borderRadius: 20,
              padding: "22px 20px",
              textAlign: "center",
              opacity: springProgress(frame, fps, 24),
            }}
          >
            <div style={{ fontFamily: FONTS.mono, fontSize: 14, fontWeight: 800, color: COLORS.cyan, marginBottom: 8 }}>
              {d.bridgeTitle || "BRIDGE"}
            </div>
            <div style={{ fontFamily: FONTS.heading, fontSize: 21, fontWeight: 800, color: COLORS.amber, marginBottom: 12 }}>
              {d.barrierTitle || "Production Complexity"}
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {(d.barrierChips || ["Legacy APIs", "Data Governance", "Zero-Trust"]).slice(0, 3).map((ch) => (
                <div key={ch} style={{ padding: "6px 10px", borderRadius: 8, backgroundColor: COLORS.card, border: `1px solid ${COLORS.amber}44`, fontFamily: FONTS.mono, fontSize: 13, color: COLORS.white }}>
                  {ch}
                </div>
              ))}
            </div>
          </div>

          <div style={{ backgroundColor: COLORS.cardElevated, border: `1.5px solid ${COLORS.emerald}66`, borderRadius: 22, padding: 24, opacity: arcProg }}>
            <div style={{ fontFamily: FONTS.heading, fontSize: 24, fontWeight: 800, color: COLORS.emerald, marginBottom: 16 }}>
              {d.rightTitle || "Live Client Production"}
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
              {rightNodes.map((nd, idx) => {
                const Icon = icons[idx % icons.length];
                return (
                  <div key={`${nd.label}-${idx}`} style={{ backgroundColor: COLORS.card, border: `1px solid ${COLORS.borderStrong}`, borderRadius: 14, padding: "12px 14px", display: "flex", alignItems: "center", gap: 10 }}>
                    <Icon size={22} color={idx % 2 === 0 ? COLORS.cyan : COLORS.emerald} />
                    <div>
                      <div style={{ fontFamily: FONTS.heading, fontSize: 17, fontWeight: 700, color: COLORS.white }}>{nd.label}</div>
                      {nd.sublabel && <div style={{ fontFamily: FONTS.mono, fontSize: 12, color: COLORS.slate }}>{nd.sublabel}</div>}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {!isVertical && (
            <div
              style={{
                position: "absolute",
                left: 160,
                right: 160,
                bottom: 14,
                display: "flex",
                alignItems: "center",
                gap: 12,
                opacity: arcProg * fbPulse,
              }}
            >
              <svg width="100%" height="14" viewBox="0 0 800 14" preserveAspectRatio="none" style={{ flex: 1 }}>
                <line x1="800" y1="7" x2="14" y2="7" stroke={COLORS.emerald} strokeWidth="3" strokeDasharray="12 8" strokeDashoffset={fbDash} />
                <polygon points="4,7 18,1 18,13" fill={COLORS.emerald} />
              </svg>
              <span style={{ padding: "4px 14px", borderRadius: 999, backgroundColor: COLORS.card, border: `1px solid ${COLORS.emerald}66`, fontFamily: FONTS.mono, fontSize: 13, fontWeight: 700, color: COLORS.emerald, whiteSpace: "nowrap" }}>
                {d.feedbackLabel || "Feedback Loop → Core Product"}
              </span>
            </div>
          )}
        </div>
      </div>
    );
  }

  // 8. COMPLEMENTARY PILLARS + SKILL CARDS (Plus connector + sequential active spotlight)
  if (vtype === "pillars_bridge") {
    const pillars = d.pillars || [];
    const pillarIcons = [Network, ShieldCheck, MessageSquare];
    const bridgeAnim = springProgress(frame, fps, 42);
    const activePillar = Math.min(Math.max(0, pillars.length - 1), Math.floor((frame / Math.max(1, dur)) * Math.max(1, pillars.length)));
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 30 }}>
        {HeaderBlock}
        {pillars.length > 0 && (
          <div style={{ display: "grid", gridTemplateColumns: isVertical ? "1fr" : `repeat(${Math.min(3, pillars.length)}, 1fr)`, gap: 24, width: "100%", maxWidth: isVertical ? 940 : 1500 }}>
            {pillars.slice(0, 3).map((p, idx) => {
              const Icon = pillarIcons[idx % pillarIcons.length];
              const col = p.color || [COLORS.cyan, COLORS.emerald, COLORS.amber][idx % 3];
              const isAct = idx === activePillar;
              return (
                <StatCard
                  key={`${p.title}-${idx}`}
                  badge={`PILLAR ${p.num || `0${idx + 1}`}${isAct ? " • ACTIVE" : ""}`}
                  value={p.title}
                  valueFontSize={28}
                  subtitle={p.desc}
                  accentColor={col}
                  icon={<Icon size={24} color={col} />}
                  delay={8 + idx * 16}
                  style={{
                    transform: `scale(${isAct ? 1.025 : 0.99})`,
                    boxShadow: isAct ? `0 18px 46px ${col}2A` : undefined,
                    filter: isAct ? "none" : "brightness(0.76)",
                  }}
                />
              );
            })}
          </div>
        )}
        {(d.bridgeLeft || d.bridgeRight) && (
          <div
            style={{
              display: "flex",
              flexDirection: isVertical ? "column" : "row",
              alignItems: "center",
              gap: 20,
              width: "100%",
              maxWidth: isVertical ? 940 : 1500,
              opacity: bridgeAnim,
              transform: `translateY(${interpolate(bridgeAnim, [0, 1], [16, 0])}px)`,
            }}
          >
            <div style={{ flex: 1, display: "flex", alignItems: "center", gap: 14, padding: "18px 24px", borderRadius: 18, backgroundColor: COLORS.cardElevated, border: `1.5px solid ${COLORS.cyan}66` }}>
              <CheckCircle2 size={26} color={COLORS.cyan} />
              <span style={{ fontFamily: FONTS.heading, fontSize: 22, fontWeight: 700, color: COLORS.white }}>{d.bridgeLeft}</span>
            </div>
            <div style={{ width: 48, height: 48, borderRadius: "50%", backgroundColor: "rgba(52, 211, 153, 0.16)", border: `2px solid ${COLORS.emerald}`, display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>
              <Plus size={26} color={COLORS.emerald} strokeWidth={3} />
            </div>
            <div style={{ flex: 1, display: "flex", alignItems: "center", gap: 14, padding: "18px 24px", borderRadius: 18, backgroundColor: COLORS.cardElevated, border: `1.5px solid ${COLORS.emerald}66` }}>
              <CheckCircle2 size={26} color={COLORS.emerald} />
              <span style={{ fontFamily: FONTS.heading, fontSize: 22, fontWeight: 700, color: COLORS.white }}>{d.bridgeRight}</span>
            </div>
          </div>
        )}
      </div>
    );
  }

  // 9. DECISION FILTER (BOUNDARY / SKIP VS PURSUE)
  if (vtype === "decision_filter") {
    const leftAnim = springProgress(frame, fps, 14);
    const rightAnim = springProgress(frame, fps, 34);
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 32 }}>
        {HeaderBlock}
        <div style={{ display: "grid", gridTemplateColumns: isVertical ? "1fr" : "1fr 1fr", gap: 32, width: "100%", maxWidth: isVertical ? 940 : 1420 }}>
          <div style={{ backgroundColor: COLORS.card, border: `1.5px solid ${COLORS.amber}66`, borderRadius: 24, padding: "36px 34px", opacity: leftAnim, display: "flex", flexDirection: "column", gap: 16 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <XCircle size={28} color={COLORS.amber} />
              <span style={{ fontFamily: FONTS.heading, fontSize: 26, fontWeight: 800, color: COLORS.amber }}>{d.skipTitle || "When Not To Use / Skip"}</span>
            </div>
            {(d.skipPoints || []).map((pt) => (
              <div key={pt} style={{ fontFamily: FONTS.body, fontSize: 21, color: COLORS.slate, lineHeight: 1.45 }}>• {pt}</div>
            ))}
          </div>

          <div style={{ backgroundColor: COLORS.cardElevated, border: `1.5px solid ${COLORS.emerald}77`, borderRadius: 24, padding: "36px 34px", opacity: rightAnim, display: "flex", flexDirection: "column", gap: 16 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <CheckCircle2 size={28} color={COLORS.emerald} />
              <span style={{ fontFamily: FONTS.heading, fontSize: 26, fontWeight: 800, color: COLORS.emerald }}>{d.pursueTitle || "When It Delivers ROI"}</span>
            </div>
            {(d.pursuePoints || []).map((pt) => (
              <div key={pt} style={{ fontFamily: FONTS.body, fontSize: 21, color: COLORS.white, lineHeight: 1.45 }}>• {pt}</div>
            ))}
          </div>
        </div>
      </div>
    );
  }

  // 10. OUTRO CTA
  if (vtype === "outro_cta") {
    const cardSpring = springProgress(frame, fps, 6);
    const ctaSpring = springProgress(frame, fps, 28);
    const ctaPulse = ambientPulse(frame, 55, 0.96, 1.05);
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", padding: pad }}>
        <div
          style={{
            width: "100%",
            maxWidth: isVertical ? 900 : 1120,
            backgroundColor: COLORS.card,
            border: `1px solid ${COLORS.border}`,
            borderRadius: 32,
            padding: isVertical ? "56px 34px" : "70px 60px",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            textAlign: "center",
            gap: 26,
            opacity: cardSpring,
            transform: `scale(${interpolate(cardSpring, [0, 1], [0.94, 1])})`,
            boxShadow: "0 28px 80px rgba(0, 0, 0, 0.6), 0 0 70px rgba(56, 189, 248, 0.12)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 18 }}>
            {logoFile && (
              <Img
                src={staticFile(logoFile)}
                style={{ width: 64, height: 64, borderRadius: "50%", objectFit: "cover", border: `2px solid ${COLORS.cyan}` }}
              />
            )}
            <span style={{ fontFamily: FONTS.heading, fontSize: isVertical ? 44 : 62, fontWeight: 800, color: COLORS.white, letterSpacing: "-0.02em" }}>
              {d.channelName || "Distributed Craft"}
            </span>
          </div>
          <div style={{ fontFamily: FONTS.mono, fontSize: 19, color: COLORS.slate }}>{d.tagline || "Deep Systems • Production AI • Real Engineering Numbers"}</div>
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 14,
              padding: "16px 44px",
              borderRadius: 999,
              background: `linear-gradient(90deg, ${COLORS.cyan} 0%, ${COLORS.emerald} 100%)`,
              color: COLORS.bg,
              fontFamily: FONTS.heading,
              fontSize: 26,
              fontWeight: 800,
              opacity: ctaSpring,
              transform: `scale(${ctaSpring * ctaPulse})`,
            }}
          >
            <Bell size={24} color={COLORS.bg} strokeWidth={2.5} />
            <span>{d.subscribeText || "Subscribe"}</span>
          </div>
          {d.commentPrompt && (
            <div style={{ fontFamily: FONTS.body, fontSize: 24, color: COLORS.white }}>{d.commentPrompt}</div>
          )}
        </div>
      </div>
    );
  }

  // 11. DEFAULT FALLBACK: ANIMATED KEY POINTS CARDS with sequential spotlighting
  const items = d.items || [];
  const cols = isVertical ? 1 : items.length <= 2 ? 2 : items.length === 4 ? 2 : 3;
  const activeCard = Math.min(Math.max(0, items.length - 1), Math.floor((frame / Math.max(1, dur)) * Math.max(1, items.length)));
  return (
    <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 32 }}>
      {HeaderBlock}
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${cols}, 1fr)`, gap: 24, width: "100%", maxWidth: isVertical ? 940 : 1460 }}>
        {items.slice(0, 6).map((txt, idx) => {
          const col = [COLORS.cyan, COLORS.emerald, COLORS.amber][idx % 3];
          const anim = springProgress(frame, fps, 10 + idx * 14);
          const isAct = items.length > 1 && idx === activeCard;
          return (
            <div
              key={`${txt}-${idx}`}
              style={{
                backgroundColor: isAct ? COLORS.cardElevated : COLORS.card,
                border: `1.5px solid ${isAct ? col : `${col}55`}`,
                borderLeft: `5px solid ${col}`,
                borderRadius: 20,
                padding: "28px 30px",
                display: "flex",
                alignItems: "center",
                gap: 18,
                opacity: anim * (items.length <= 1 || isAct ? 1 : 0.78),
                transform: `translateY(${interpolate(anim, [0, 1], [18, 0])}px) scale(${isAct ? 1.02 : 0.99})`,
                boxShadow: isAct ? `0 16px 40px rgba(0,0,0,0.45), 0 0 26px ${col}26` : "none",
              }}
            >
              <Layers size={26} color={col} style={{ flexShrink: 0 }} />
              <span style={{ fontFamily: FONTS.heading, fontSize: isVertical ? 24 : 26, fontWeight: 700, color: COLORS.white, lineHeight: 1.35 }}>
                {txt}
              </span>
            </div>
          );
        })}
      </div>
      {d.callout && (
        <div style={{ padding: "14px 32px", borderRadius: 999, backgroundColor: COLORS.cardElevated, border: `1px solid ${COLORS.emerald}66`, fontFamily: FONTS.mono, fontSize: 22, color: COLORS.cyan }}>
          {d.callout}
        </div>
      )}
    </div>
  );
};

