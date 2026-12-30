export type VisualType =
  | "hero_counter"
  | "bar_chart"
  | "donut_grid"
  | "range_bars"
  | "comparison_table"
  | "stat_callout"
  | "arch_flow"
  | "pillars_bridge"
  | "decision_filter"
  | "outro_cta"
  | "key_points_grid";

export interface BarDatum {
  label: string;
  value: number;
  displayValue: string;
  note?: string;
  color?: string;
}

export interface DonutDatum {
  percentage: number;
  caption: string;
  color?: string;
}

export interface RangeMilestone {
  value: number;
  label: string;
  pctLabel: string;
}

export interface RangeBarDatum {
  title: string;
  meta?: string;
  minVal: number;
  maxVal: number;
  rangeHeadline?: string;
  color?: string;
  gradientTo?: string;
  marker?: { value: number; label: string };
  milestones?: RangeMilestone[];
}

export interface ComparisonRowDatum {
  label: string;
  left: string;
  right: string;
}

export interface ArchNodeDatum {
  label: string;
  sublabel?: string;
  accent?: string;
}

export interface SceneChartData {
  // hero_counter
  counterTarget?: number;
  counterPrefix?: string;
  counterSuffix?: string;
  surgeBadge?: string;
  subtitle?: string;
  contrastLeft?: { value: string; label: string };
  contrastRight?: { value: string; label: string };

  // bar_chart
  maxScale?: number;
  bars?: BarDatum[];
  sourceLabel?: string;
  chips?: string[];

  // donut_grid
  donuts?: DonutDatum[];
  calloutValue?: string;
  calloutText?: string;
  reminderPill?: string;

  // range_bars
  unit?: string;
  scaleMax?: number;
  ranges?: RangeBarDatum[];
  summaryCard?: { amount: string; label: string; badge?: string };

  // comparison_table
  leftColumnTitle?: string;
  rightColumnTitle?: string;
  rows?: ComparisonRowDatum[];
  footerNote?: string;

  // stat_callout
  statValue?: string;
  statBadge?: string;
  statSubtitle?: string;
  tags?: string[];

  // arch_flow
  leftTitle?: string;
  leftSub?: string;
  barrierTitle?: string;
  barrierChips?: string[];
  rightTitle?: string;
  bridgeTitle?: string;
  bridgeSub?: string;
  feedbackLabel?: string;
  nodes?: ArchNodeDatum[];

  // pillars_bridge
  pillars?: Array<{ num: string; title: string; desc: string; color?: string }>;
  bridgeLeft?: string;
  bridgeRight?: string;

  // decision_filter
  skipTitle?: string;
  skipPoints?: string[];
  pursueTitle?: string;
  pursuePoints?: string[];

  // key_points_grid
  items?: string[];
  callout?: string;

  // outro_cta
  channelName?: string;
  tagline?: string;
  subscribeText?: string;
  commentPrompt?: string;
}

export interface RemotionSceneSpec {
  id: string;
  index: number;
  badge: string;
  title: string;
  subtitle?: string;
  visualType: VisualType;
  durationInFrames: number;
  revealTimes?: number[];
  beatRole?: string | null;
  chartData: SceneChartData;
}

export interface RemotionRenderProps {
  title: string;
  channelName: string;
  width: number;
  height: number;
  fps: number;
  totalFrames: number;
  audioFile?: string;
  logoFile?: string;
  showWatermark?: boolean;
  scenes: RemotionSceneSpec[];
}

