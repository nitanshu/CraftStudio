export type ViewId =
  | "dashboard"
  | "simple"
  | "create"
  | "templates"
  | "jobs"
  | "tools"
  | "mydata"
  | "projects"
  | "activities"
  | "analyzer"
  | "settings"
  | "1"
  | "podcast"
  | "3"
  | "5"
  | "6"
  | "dub"
  | "7"
  | "8"
  | "retention"
  | "seo"
  | "thumbs";

export type StudioNavOrigin = "create" | "tools";

export type RenderEngine =
  | "remotion"
  | "hyperframes"
  | "explainroo"
  | "revideo"
  | "inhouse_animated"
  | "pixabay"
  | "stock_bay"
  | "gemini_veo"
  | "fal_ai"
  | "manual";

export interface CreatorAngle {
  my_take: string;
  real_failure_mode: string;
  when_not_to_use: string;
  sign_in_line?: string;
}

export interface YppGateResult {
  readiness_score: number;
  verdict: "PASS" | "NEEDS_REVIEW" | "BLOCK";
  breakdown: Record<string, number>;
  reasons: string[];
  suggested_fixes: string[];
}

export interface SceneItem {
  clip: string;
  scene_title?: string;
  title?: string;
  narration: string;
  visual_prompt: string;
  duration_sec?: number;
  diagram_type?: string;
  beat_role?: "hook" | "sign_in" | "my_take" | "failure_mode" | "boundary" | "body" | "close" | string;
}

export interface RetentionReport {
  overall_retention_score: number;
  predicted_3s_hold_pct: number;
  predicted_avg_view_pct: number;
  viral_verdict?: string;
  optimized_hook?: string;
  retention_curve?: Array<{ t?: number; retention_pct: number }>;
  persona_verdicts?: Array<{
    persona_name: string;
    hook_score: number;
    drop_off_reason: string;
    exact_fix: string;
  }>;
}

export interface ScriptPlan {
  slug: string;
  topic: string;
  context?: string;
  gap_angle?: string;
  angle?: string;
  target_minutes?: number;
  language?: string;
  story_mode?: string;
  renderEngine?: string;
  aspectRatio?: string;
  audio_mode?: string;
  fal_model?: string;
  voice?: string;
  voice_style?: string;
  hook_focus?: string;
  length_label?: string;
  youtube_title?: string;
  youtube_description?: string;
  header_title?: string;
  header_badge?: string;
  source_notes?: string;
  reference_image_url?: string;
  explainroo_look?: string;
  explainroo_voice?: string;
  explainroo_quality?: string;
  explainroo_pace?: number;
  scenes: SceneItem[];
  creator_angle?: CreatorAngle;
  ypp_gate_result?: YppGateResult;
  retention?: RetentionReport;
  voiceover_segments?: VoiceSegment[];
  teleprompter_translations?: Record<string, string[]>;
  podcast_audio_url?: string;
}

export interface VoiceSegment {
  id?: number;
  scene_index?: number;
  clip: string;
  audio_url: string;
  audio_duration: number;
  clip_duration: number;
  fits_window?: boolean;
  source?: "recorded" | "tts" | string;
  language?: string;
  recorded_at?: string;
}

export interface ClipItem {
  filename: string;
  url: string;
  duration?: number;
  clip_duration?: number;
  audio_duration?: number;
  synced_preview_url?: string;
  audio_url?: string;
  engine?: string;
  aspectRatio?: string;
  fits_window?: boolean;
  reused?: boolean;
}

export interface EngineRenderItem {
  engine: string;
  aspectRatio: string;
  kind?: string;
  url: string;
  ok?: boolean;
}

export interface ProjectSnapshot {
  slug: string;
  topic: string;
  context?: string;
  plan: ScriptPlan;
  voiceover_segments?: VoiceSegment[];
  clips?: ClipItem[];
  engine_renders?: EngineRenderItem[];
  scenes_generated?: boolean;
  aspect_ratio?: string;
  clips_engine?: string;
  render_engine?: string;
  story_mode?: string;
  language?: string;
  voice?: string;
  target_minutes?: number;
  creator_angle?: CreatorAngle;
  ypp_gate_result?: YppGateResult;
  video_16x9?: string;
  video_9x16?: string;
  scene_count?: number;
  voiceover_count?: number;
  full_transcript?: string;
}

export interface SavedProjectSummary {
  slug: string;
  topic: string;
  scene_count: number;
  voiceover_count?: number;
  scenes_generated?: boolean;
  video_16x9?: string;
  video_9x16?: string;
}

export interface TemplateTechnicalAttributes {
  engine: string;
  engine_label: string;
  created_by_label?: string;
  style_id?: string;
  station?: string;
  aspect_ratio?: string;
  fps?: number;
  resolution?: string;
  voice?: string;
  dimension?: string;
  camera_angle?: string;
  background?: string;
  diagrams?: string;
  audio_profile?: string;
  story_mode?: string;
  audio_mode?: string;
  theme?: string;
  bgm_db?: number;
  sfx_enabled?: boolean;
  outro_cta?: string;
  blueprint_slides?: number;
  color_palette?: string[];
}

export interface TemplateRecommendation {
  kind: "template";
  template_id: string;
  style_id?: string;
  name: string;
  engine: string;
  engine_label: string;
  created_by_label?: string;
  aspect_ratio: string;
  story_mode?: string;
  voice?: string;
  demo_url?: string;
  card_url?: string;
  match_score: number;
  intent_badge: string;
  why: string;
  fit_summary: string;
  technical_attributes?: TemplateTechnicalAttributes;
}

export interface RecommendResponse {
  ok: boolean;
  prompt: string;
  detected_category: string;
  guidance: string;
  needs_ai_characters?: boolean;
  recommendations: TemplateRecommendation[];
}

export interface TemplateItem {
  id: string;
  name: string;
  category: string;
  engine: string;
  detected_engine?: string;
  technology_label?: string;
  created_by_label?: string;
  aspect_ratio: string;
  voice?: string;
  theme?: string;
  dimension?: string;
  camera_angle?: string;
  background?: string;
  diagrams?: string;
  audio_profile?: string;
  visual_prompt_style?: string;
  story_mode?: string;
  audio_mode?: string;
  description?: string;
  demo_url?: string;
  demo_duration?: number;
  thumbnail_url?: string;
  published_at?: string;
  views?: number;
  is_youtube_live?: boolean;
  blueprint_slides?: number;
  source_slug?: string;
  source_label?: string;
  default_topic?: string;
  topic?: string;
  youtube_url?: string;
  is_default?: boolean;
  is_builtin?: boolean;
  technical_attributes?: TemplateTechnicalAttributes;
}

export interface ChannelProjectVideoSettings {
  aspect_ratio?: string;
  engine?: string;
  template_id?: string;
  template_name?: string;
  camera_fov?: string;
  story_mode?: string;
  voice?: string;
  voice_style?: string;
}

export interface ChannelProjectVideo {
  slug: string;
  title: string;
  video_url?: string;
  engine?: string;
  scene_count?: number;
  can_resume?: boolean;
  updated_at?: string;
  created_at?: string;
  settings?: ChannelProjectVideoSettings;
}

export interface ChannelProjectDefaults {
  template_id?: string;
  engine?: string;
  aspect_ratio?: string;
  camera_fov?: string;
  story_mode?: string;
  voice?: string;
  default_hook?: string;
}

export interface ChannelProject {
  id: number;
  name: string;
  niche: string;
  description?: string;
  is_active?: boolean;
  video_count?: number;
  defaults?: ChannelProjectDefaults;
  video_items?: ChannelProjectVideo[];
  updated_at?: string;
  created_at?: string;
}

export interface AutomationJobStep {
  key: string;
  label: string;
  status: "pending" | "running" | "done" | "failed" | "skipped";
  detail?: string;
  error?: string;
  started_at?: string;
  finished_at?: string;
  logs?: string[];
  trace?: Record<string, any>;
}

export interface AutomationJob {
  id: number;
  topic: string;
  slug?: string;
  status: "queued" | "running" | "paused" | "completed" | "failed" | "cancelled";
  visual_mode?: string;
  platform?: string;
  voice?: string;
  current_step?: string;
  failed_step?: string;
  error_message?: string;
  created_at?: string;
  updated_at?: string;
  steps?: AutomationJobStep[];
  result?: {
    slug?: string;
    video_16x9?: string;
    video_9x16?: string;
    video_fixed?: string;
    critic?: {
      issues?: Array<{ type?: string; detail?: string; severity?: string; timestamp?: string }>;
      levels?: Array<{ name: string; passed: boolean; issues: any[] }>;
    };
    seo?: {
      titles?: Array<{ style: string; title: string }>;
      youtube_description?: string;
      youtube_tags?: string;
    };
    thumbnails?: Array<{ id?: string | number; name: string; url: string }>;
    video_review?: VideoReviewReport;
    ypp_gate?: YppGateResult;
  };
}

export interface VideoReviewReport {
  ok?: boolean;
  passed?: boolean;
  score?: number;
  visual_diversity_pct?: number;
  scene_count?: number;
  avg_seconds_per_scene?: number;
  width?: number;
  height?: number;
  duration?: number;
  issues?: string[];
  frames?: Array<{ url: string; timestamp: number }>;
}

export interface SimpleRunStep {
  label: string;
  status: "pending" | "running" | "done" | "failed" | "cancelled";
}

export interface SimpleVideoResult {
  slug: string;
  engine?: string;
  topic: string;
  angle?: string;
  theme?: string;
  aspectRatio?: string;
  voice?: string;
  duration?: number;
  target_seconds?: number;
  width?: number;
  height?: number;
  output_format?: string;
  video_url: string;
  player_url?: string;
  cover_url?: string;
  sheet_url?: string;
  chapters_url?: string;
  chapters_text?: string;
  srt_url?: string;
  vtt_url?: string;
  srt_text?: string;
  youtube_description?: string;
  scene_prompts?: Array<{ id: number | string; duration_sec?: number; prompt: string }>;
  stills?: string[];
  script_md?: string;
  scenes_js?: string;
  verify?: { ok?: boolean; issues?: string[] };
  video_review?: VideoReviewReport;
}

export interface SimpleVideoRun {
  run_id: string;
  status: "running" | "done" | "error" | "cancelled";
  progress_pct: number;
  stage: string;
  error?: string;
  failed_step?: number;
  failed_step_name?: string;
  steps?: SimpleRunStep[];
  logs?: Array<{ ts: string; msg: string }>;
  result?: SimpleVideoResult;
}

export interface DashboardResponse {
  user: { token: string };
  social_stats?: {
    youtube?: {
      connected?: boolean;
      account_name?: string;
      channel_handle?: string;
      avatar_url?: string;
      views?: number;
      subscribers?: number;
      total_videos?: number;
      recent_videos?: Array<{
        id: string;
        title: string;
        thumbnail?: string;
        views?: number;
        likes?: number;
        comments?: number;
        url: string;
      }>;
    };
    instagram?: {
      connected?: boolean;
      account_name?: string;
      views?: number;
      comments?: number;
    };
  };
  chart_series?: {
    categories: string[];
    searches: number[];
    gaps: number[];
    scripts: number[];
    fixes: number[];
  };
  trending_videos?: Array<{ title: string; channel?: string; views?: string; url?: string }>;
  spotlight?: {
    hero_mode?: "working" | "live" | "empty";
    hero?: SpotlightVideo | null;
    working?: SpotlightVideo | null;
    live?: SpotlightVideo | null;
  };
  project_states?: Array<{
    slug: string;
    title: string;
    status: string;
    last_module: string;
    last_action: string;
    updated_at: string;
    video_url?: string;
  }>;
  achievements?: {
    videos_audited: number;
    issues_found: number;
    videos_fixed: number;
    issues_fixed_total: number;
    recent_fixes: Array<{
      title: string;
      issues_count: number;
      actions_fixed?: string[];
      video_url?: string;
    }>;
  };
  recent_searches?: Array<{
    id: number;
    context: string;
    used?: boolean;
    trends_count: number;
    videos_count: number;
    created_at: string;
  }>;
  recent_gaps?: Array<{ title: string; angle?: string; context?: string }>;
  recent_topics?: Array<{
    slug: string;
    topic: string;
    scene_count: number;
    retention_score?: number;
    created_at?: string;
  }>;
  live_videos?: Array<{ title: string; slug: string; youtube_url?: string; updated_at?: string }>;
  ypp_alerts?: Array<{
    slug: string;
    title: string;
    topic?: string;
    readiness_score?: number;
    verdict?: string;
    reasons?: string[];
    updated_at?: string;
  }>;
  last_working_data?: LastWorkingDataItem[];
}

export interface LastWorkingDataItem {
  id: string;
  category: "analyzer" | "caption" | "convert" | "voice" | "critic" | "studio" | "instant" | string;
  category_label: string;
  title: string;
  subtitle: string;
  slug: string;
  url: string;
  view: string;
  created_at: string;
  payload?: any;
}

export interface SpotlightVideo {
  title: string;
  slug?: string;
  project?: string;
  url?: string;
  youtube_url?: string;
  size_mb?: number;
  last_action?: string;
}

export interface MyDataResponse {
  user: { token: string };
  counts: Record<string, number>;
  searches: Array<{
    id: number;
    context: string;
    used?: boolean;
    trends_count: number;
    videos_count: number;
    top_trends?: string[];
    created_at: string;
  }>;
  selected_gaps: Array<{ title: string; context?: string; angle?: string; created_at?: string }>;
  my_projects: ChannelProject[];
  used_projects: any[];
  live_videos: any[];
  generated_videos: any[];
  analyzer_runs: Array<{
    title: string;
    aspect_ratio?: string;
    duration?: number;
    recommended_engine?: string;
    analyzed_at?: string;
    payload: any;
  }>;
  pipeline_jobs: AutomationJob[];
  activities: any[];
}

export interface ToastMessage {
  id: string;
  message: string;
  type: "info" | "success" | "warning" | "error";
}

export interface ModalConfig {
  title: string;
  message: string;
  items?: string[];
  confirmText?: string;
  cancelText?: string;
  tone?: "info" | "success" | "warning" | "error";
  isAlert?: boolean;
  showPrompt?: boolean;
  promptLabel?: string;
  promptValue?: string;
  promptPlaceholder?: string;
  returnPromptObject?: boolean;
}
