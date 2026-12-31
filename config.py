"""Centralized configuration and YouTube Data API v3 quota constants."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


# YouTube Data API v3 official unit costs
QUOTA_COSTS = {
    "search.list": 100,
    "videos.list": 1,
    "channels.list": 1,
    "playlistItems.list": 1,
    "playlistItems.insert": 50,
    "playlists.list": 1,
    "playlists.insert": 50,
    "videos.insert": 1600,
    "thumbnails.set": 50,
}


@dataclass(frozen=True)
class Config:
    base_dir: Path = BASE_DIR
    data_dir: Path = BASE_DIR / "data"
    output_dir: Path = BASE_DIR / "output"
    assets_dir: Path = BASE_DIR / "assets"
    db_path: Path = BASE_DIR / "data" / "state.db"

    # YouTube
    youtube_api_key: str = os.getenv("YOUTUBE_API_KEY", "")
    youtube_client_secrets: Path = BASE_DIR / os.getenv("YOUTUBE_CLIENT_SECRETS_FILE", "client_secrets.json")
    youtube_token_file: Path = BASE_DIR / os.getenv("YOUTUBE_TOKEN_FILE", "token.json")
    youtube_daily_quota_limit: int = int(os.getenv("YOUTUBE_DAILY_QUOTA_LIMIT", "10000"))
    max_videos_per_day: int = int(os.getenv("MAX_VIDEOS_PER_DAY", "1"))
    youtube_privacy_status: str = os.getenv("YOUTUBE_PRIVACY_STATUS", "private")
    youtube_made_for_kids: bool = os.getenv("YOUTUBE_MADE_FOR_KIDS", "false").lower() == "true"
    youtube_contains_synthetic_media: bool = os.getenv("YOUTUBE_CONTAINS_SYNTHETIC_MEDIA", "true").lower() == "true"
    youtube_category_id: str = os.getenv("YOUTUBE_CATEGORY_ID", "")
    youtube_playlist_id: str = os.getenv("YOUTUBE_PLAYLIST_ID", "")
    youtube_default_language: str = os.getenv("YOUTUBE_DEFAULT_LANGUAGE", os.getenv("STORY_LANGUAGE", "hi"))

    # Auto-promotion (optional Telegram / Webhook)
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "")
    social_webhook_url: str = os.getenv("SOCIAL_WEBHOOK_URL", "")

    # Gemini
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

    # Story & TTS
    story_language: str = os.getenv("STORY_LANGUAGE", "hi")
    tts_provider: str = os.getenv("TTS_PROVIDER", "edge")
    edge_tts_voice: str = os.getenv("EDGE_TTS_VOICE", "hi-IN-SwaraNeural")
    elevenlabs_api_key: str = os.getenv("ELEVENLABS_API_KEY", "")
    elevenlabs_voice_id: str = os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")

    # Visuals
    visual_provider: str = os.getenv("VISUAL_PROVIDER", "blender_3d")
    fal_key: str = os.getenv("FAL_KEY", "")
    fal_video_model: str = os.getenv("FAL_VIDEO_MODEL", "fal-ai/wan/v2.2-5b/text-to-video")
    vertex_project: str = os.getenv("GOOGLE_CLOUD_PROJECT", "stha-study-ai")
    vertex_location: str = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    vertex_credentials_file: Path = BASE_DIR / os.getenv(
        "VERTEX_CREDENTIALS_FILE", "vertex_service_account.json"
    )
    veo_model: str = os.getenv("VEO_MODEL", "veo-3.1-generate-001")

    # Video Format & Pipeline Mode
    content_mode: str = os.getenv("CONTENT_MODE", "story")
    drawing_topic: str = os.getenv("DRAWING_TOPIC", "")
    drawing_chapters: int = int(os.getenv("DRAWING_CHAPTERS", "7"))
    video_format: str = os.getenv("VIDEO_FORMAT", "shorts")
    burn_subtitles: bool = os.getenv("BURN_SUBTITLES", "false").lower() == "true"
    logo_path: Path = BASE_DIR / os.getenv("LOGO_PATH", "assets/logo.png")
    target_niches: list[str] = field(
        default_factory=lambda: [
            n.strip()
            for n in os.getenv(
                "TARGET_NICHES",
                "3d kids moral story hindi,3d cartoon story for kids,pixar style kids story,viral kids cartoon story",
            ).split(",")
            if n.strip()
        ]
    )
    drawing_niches: list[str] = field(
        default_factory=lambda: [
            n.strip()
            for n in os.getenv(
                "DRAWING_NICHES",
                "how to draw and color for kids,kids drawing and coloring step by step,cute drawing easy for kids,bachon ki drawing color",
            ).split(",")
            if n.strip()
        ]
    )

    @property
    def video_resolution(self) -> tuple[int, int]:
        return (1080, 1920) if self.video_format == "shorts" else (1920, 1080)

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.assets_dir.mkdir(parents=True, exist_ok=True)


def load_config() -> Config:
    cfg = Config()
    cfg.ensure_dirs()
    return cfg
