"""Pydantic request schemas for CraftStudio modules."""
from typing import Optional
from pydantic import BaseModel


class TrendReq(BaseModel):
    context: str


class GapReq(BaseModel):
    context: str
    trends: list
    videos: list


class ScriptReq(BaseModel):
    context: str
    topic: str
    gap_angle: str = ""
    target_minutes: int = 2
    source_url: str = ""
    source_notes: str = ""


class UrlIngestReq(BaseModel):
    url: str


class GenerateVisualsReq(BaseModel):
    slug: str
    mode: str = "threejs_3d"  # threejs_3d, pixabay, stock_bay, gemini_veo, fal_ai, inhouse_animated


class SettingsReq(BaseModel):
    google_ai_studio_key: str = ""
    gemini_api_key: str = ""  # backward-compat alias
    pixabay_api_key: str = ""
    stock_api_key: str = ""
    fal_api_key: str = ""
    vertex_project_id: Optional[str] = None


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
    voice: str = "en-US-ChristopherNeural"
    scenes: list
    lexicon_text: Optional[str] = None


class RenderReq(BaseModel):
    slug: str
    master_audio: bool = True
    use_bgm: bool = True
    bgm_volume: float = 0.14
    use_gpu: bool = True
    punch_in_zoom: bool = True
    motion_cards: bool = True
    magic_shorts: bool = True


class FixerReq(BaseModel):
    slug: str
    issues: list


class PackageReq(BaseModel):
    slug: str
    approve: bool = True
    youtube_title: Optional[str] = None
    youtube_description: Optional[str] = None
    youtube_tags: Optional[str] = None
    instagram_caption: Optional[str] = None
