import React from "react";
import {
  AlertTriangle,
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

  // 3. DONUT / RING PROGRESS GRID
  if (vtype === "donut_grid") {
    const donuts = d.donuts || [];
    const bottomAnim = springProgress(frame, fps, 64);
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 32 }}>
        <div style={{ textAlign: "center", opacity: hdr, transform: `translateY(${hdrY}px)` }}>
          <div style={{ fontFamily: FONTS.heading, fontSize: isVertical ? 38 : 48, fontWeight: 800, color: COLORS.white }}>{scene.title}</div>
          {d.sourceLabel && <div style={{ fontFamily: FONTS.mono, fontSize: 18, color: COLORS.cyan, marginTop: 8 }}>{d.sourceLabel}</div>}
        </div>

        <div style={{ display: "flex", flexDirection: isVertical ? "column" : "row", gap: 32, width: "100%", maxWidth: isVertical ? 900 : 1340 }}>
          {donuts.map((dn, idx) => (
            <DonutChart
              key={`${dn.percentage}-${idx}`}
              percentage={dn.percentage}
              caption={dn.caption}
              color={dn.color || (idx % 2 === 0 ? COLORS.cyan : COLORS.emerald)}
              delay={14 + idx * 24}
              size={isVertical ? 160 : 200}
            />
          ))}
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
              <div style={{ display: "flex", alignItems: "center", gap: 16, padding: "16px 28px", borderRadius: 18, backgroundColor: COLORS.card, border: `1px solid ${COLORS.amber}66` }}>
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

  // 4. SHARED-AXIS HORIZONTAL RANGE BARS
  if (vtype === "range_bars") {
    const ranges = d.ranges || [];
    const cardSpring = springProgress(frame, fps, 68);
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 22 }}>
        {HeaderBlock}
        <div style={{ width: "100%", maxWidth: isVertical ? 960 : 1380, display: "flex", flexDirection: "column", gap: 20 }}>
          {ranges.map((rb, idx) => (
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
              delay={12 + idx * 36}
            />
          ))}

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

  // 7. ARCHITECTURE WORKFLOW DIAGRAM
  if (vtype === "arch_flow") {
    const rightNodes = (d.nodes && d.nodes.length ? d.nodes : [{ label: "APIs", sublabel: "Service Layer" }, { label: "Data", sublabel: "Stores" }, { label: "Cloud", sublabel: "Security" }, { label: "AI", sublabel: "Production" }]).slice(0, 4);
    const arcProg = easeOutProgress(frame, 20, 46);
    const icons = [Webhook, Database, Cloud, Cpu];
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 28 }}>
        {HeaderBlock}
        <div
          style={{
            width: "100%",
            maxWidth: isVertical ? 940 : 1520,
            backgroundColor: "rgba(17, 24, 39, 0.6)",
            border: `1px solid ${COLORS.border}`,
            borderRadius: 28,
            padding: isVertical ? 28 : 40,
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
        </div>
      </div>
    );
  }

  // 8. COMPLEMENTARY PILLARS + SKILL CARDS (Plus connector, never VS)
  if (vtype === "pillars_bridge") {
    const pillars = d.pillars || [];
    const pillarIcons = [Network, ShieldCheck, MessageSquare];
    const bridgeAnim = springProgress(frame, fps, 48);
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 30 }}>
        {HeaderBlock}
        {pillars.length > 0 && (
          <div style={{ display: "grid", gridTemplateColumns: isVertical ? "1fr" : `repeat(${Math.min(3, pillars.length)}, 1fr)`, gap: 24, width: "100%", maxWidth: isVertical ? 940 : 1500 }}>
            {pillars.slice(0, 3).map((p, idx) => {
              const Icon = pillarIcons[idx % pillarIcons.length];
              const col = p.color || [COLORS.cyan, COLORS.emerald, COLORS.amber][idx % 3];
              return (
                <StatCard
                  key={`${p.title}-${idx}`}
                  badge={`PILLAR ${p.num || `0${idx + 1}`}`}
                  value={p.title}
                  valueFontSize={28}
                  subtitle={p.desc}
                  accentColor={col}
                  icon={<Icon size={24} color={col} />}
                  delay={10 + idx * 20}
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

  // 11. DEFAULT FALLBACK: ANIMATED KEY POINTS CARDS (never raw unstyled placeholders)
  const items = d.items || [];
  const cols = isVertical ? 1 : items.length <= 2 ? 2 : items.length === 4 ? 2 : 3;
  return (
    <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: pad, gap: 32 }}>
      {HeaderBlock}
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${cols}, 1fr)`, gap: 24, width: "100%", maxWidth: isVertical ? 940 : 1460 }}>
        {items.slice(0, 6).map((txt, idx) => {
          const col = [COLORS.cyan, COLORS.emerald, COLORS.amber][idx % 3];
          const anim = springProgress(frame, fps, 10 + idx * 18);
          return (
            <div
              key={`${txt}-${idx}`}
              style={{
                backgroundColor: COLORS.card,
                border: `1px solid ${col}55`,
                borderLeft: `5px solid ${col}`,
                borderRadius: 20,
                padding: "28px 30px",
                display: "flex",
                alignItems: "center",
                gap: 18,
                opacity: anim,
                transform: `translateY(${interpolate(anim, [0, 1], [18, 0])}px)`,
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

