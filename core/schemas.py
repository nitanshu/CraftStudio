"""Pydantic request schemas for CraftStudio modules."""
from typing import Literal, Optional
from pydantic import BaseModel


class CreatorAngle(BaseModel):
    my_take: str = ""
    real_failure_mode: str = ""
    when_not_to_use: str = ""
    sign_in_line: str = ""


class CreatorAngleSuggestReq(BaseModel):
    topic: str
    context: str = ""
    notes: str = ""
    slug: str = ""


class YppGateResult(BaseModel):
    readiness_score: int
    verdict: Literal["PASS", "NEEDS_REVIEW", "BLOCK"]
    breakdown: dict[str, int]
    reasons: list[str] = []
    suggested_fixes: list[str] = []


class TrendReq(BaseModel):
    context: str


class GapReq(BaseModel):
    context: str
    trends: list
    videos: list
    creator_angle: Optional[CreatorAngle] = None


class ScriptReq(BaseModel):
    context: str
    topic: str
    gap_angle: str = ""
    target_minutes: int = 2
    target_slides: Optional[int] = None
    source_url: str = ""
    source_notes: str = ""
    template_id: Optional[str] = None
    story_mode: Optional[str] = None  # auto | tech | paper_sketch | kids_learning | animated_reel
    language: str = "en"  # en | hi | hinglish
    character_bible: Optional[dict] = None
    channel_project_id: Optional[int] = None
    engine: Optional[str] = None
    aspect_ratio: Optional[str] = None
    camera_fov: Optional[str] = None
    voice: Optional[str] = None
    voice_style: Optional[str] = None
    creator_angle: Optional[CreatorAngle] = None


class UrlIngestReq(BaseModel):
    url: str


class GenerateVisualsReq(BaseModel):
    slug: str
    renderEngine: Optional[str] = None  # canonical: hyperframes | revideo
    aspectRatio: str = "16:9"  # 16:9 | 9:16
    mode: str = "hyperframes"  # hyperframes, revideo, pixabay, stock_bay, gemini_veo, fal_ai, inhouse_animated
    skip_existing: bool = False
    fal_model: str = "veo3/fast"  # veo3/fast | kling-video | hailuo
    image_url: Optional[str] = None
    start_image_path: Optional[str] = None


class GenerateSingleSceneReq(BaseModel):
    slug: str
    scene_index: int  # 0-based index into plan["scenes"]
    renderEngine: Optional[str] = None
    aspectRatio: str = "16:9"
    mode: str = "hyperframes"
    voice: str = "en-US-AndrewNeural"
    ensure_voiceover: bool = True
    prompt_override: Optional[str] = None
    fal_model: str = "veo3/fast"
    image_url: Optional[str] = None
    start_image_path: Optional[str] = None


class SettingsReq(BaseModel):
    google_ai_studio_key: str = ""
    gemini_api_key: str = ""  # backward-compat alias
    pixabay_api_key: str = ""
    stock_api_key: str = ""
    fal_api_key: str = ""
    vertex_project_id: Optional[str] = None
    youtube_client_id: str = ""
    youtube_client_secret: str = ""
    instagram_client_id: str = ""
    instagram_client_secret: str = ""
    local_first_mode: Optional[bool] = None
    enable_llm_cache: Optional[bool] = None
    ollama_base_url: Optional[str] = None
    ollama_model: Optional[str] = None
    api_budget_cap_usd: Optional[float] = None
    clear_budget_cap: bool = False


class RetentionSimulateReq(BaseModel):
    topic: str
    script_text: str = ""
    slug: str = ""
    platform: str = "YouTube Shorts"


class RetentionAutoFixReq(BaseModel):
    topic: str
    script_text: str = ""
    slug: str = ""
    platform: str = "YouTube Shorts"


class VoiceReq(BaseModel):
    slug: str
    voice: str = "en-US-AndrewNeural"
    scenes: list
    lexicon_text: Optional[str] = None
    preserve_recorded: bool = True


class RenderReq(BaseModel):
    slug: str
    renderEngine: Optional[str] = None  # optional override: hyperframes | revideo | explainroo | fal_ai
    aspectRatio: Optional[str] = None  # single-mode: "16:9" (default) | "9:16" | "both"
    audio_mode: Optional[str] = None  # narration | music_only | native_audio
    master_audio: bool = True
    use_bgm: bool = True
    bgm_volume: float = 0.14
    use_gpu: bool = True
    punch_in_zoom: bool = True
    motion_cards: bool = True
    magic_shorts: bool = True
    reveal_sfx: bool = True
    explainroo_look: Optional[str] = None
    explainroo_voice: Optional[str] = None
    explainroo_quality: Optional[str] = None
    explainroo_pace: Optional[float] = None
    include_facecam: bool = True
    facecam_shape: str = "circle"  # circle | rounded
    facecam_position: str = "bottom_left"  # bottom_left | bottom_right


class FixerReq(BaseModel):
    slug: str
    issues: list = []
    custom_prompt: str = ""
    add_bgm_sfx: Optional[bool] = None
    add_branding: Optional[bool] = None
    remove_blank_frames: bool = True
    rebuild_blueprint: bool = False
    suggested_fixes: list[str] = []
    ypp_gate_result: Optional[YppGateResult] = None


class PackageReq(BaseModel):
    slug: str
    approve: bool = True
    youtube_title: Optional[str] = None
    youtube_description: Optional[str] = None
    youtube_tags: Optional[str] = None
    instagram_caption: Optional[str] = None
