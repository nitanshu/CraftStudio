export type VisualType =
  | "title_hero"
  | "hero_counter"
  | "bar_chart"
  | "donut_grid"
  | "range_bars"
  | "comparison_table"
  | "stat_callout"
  | "arch_flow"
  | "roadmap_grid"
  | "pipeline_flow"
  | "use_case_quadrants"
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
  // title_hero (clean opening for non-% topics — never "OPENING HOOK")
  heroBadge?: string;
  heroPills?: string[];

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

  // roadmap_grid (Kafka 101 numbered architecture roadmap)
  roadmapSteps?: Array<{ num: number; title: string; detail?: string }>;

  // pipeline_flow (Kafka 101 Producer -> Core/Partitions -> Consumer)
  pipelineSteps?: Array<{ label: string; sublabel?: string; slots?: string[] }>;
  pipelineCaption?: string;

  // use_case_quadrants (Kafka 101 4-card real-world use cases)
  quadrants?: Array<{ num: number; title: string; flow: string[]; color?: string }>;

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

