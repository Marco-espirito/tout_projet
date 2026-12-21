from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(Path(__file__).resolve().parents[3] / ".env", ".env"),
        extra="ignore",
    )

    database_url: str = (
        "postgresql+psycopg://geoflash@localhost:5432/geoflash"
    )
    redis_url: str = "redis://localhost:6379/0"
    app_env: str = "development"
    collection_interval_seconds: int = Field(default=300, ge=60)
    http_timeout_seconds: float = Field(default=20, gt=0, le=120)
    http_retries: int = Field(default=3, ge=1, le=5)
    max_feed_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    cors_origins: list[str] = []
    jwt_secret: str = ""
    jwt_expiry_minutes: int = Field(default=60, ge=5, le=1440)
    encryption_key: str = ""
    openai_api_key: str = ""
    ai_provider: Literal["openai", "gemini"] = "openai"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    ai_model: str = "gpt-4.1-mini"
    embedding_model: str = "text-embedding-3-small"
    tts_provider: str = "openai"
    tts_api_key: str = ""
    tts_model: str = "gpt-4o-mini-tts"
    tts_voice: str = "coral"
    gemini_tts_model: str = "gemini-3.8-flash-lite-tts"
    gemini_tts_voice: str = "Kore"
    elevenlabs_voice_id: str = ""
    media_storage_path: str = "../storage"
    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    auto_analyze: bool = False
    auto_visuals: bool = False
    auto_generate_video: bool = False
    auto_video_min_importance: int = Field(default=85, ge=0, le=100)
    semantic_threshold: float = Field(default=0.82, gt=0, le=1)
    clustering_window_hours: int = Field(default=48, ge=1, le=168)
    confidence_verified: int = Field(default=70, ge=1, le=100)
    confidence_uncertain: int = Field(default=40, ge=0, le=100)
    sensitive_min_sources: int = Field(default=3, ge=2, le=20)
    rate_limit_per_minute: int = Field(default=120, ge=1)
    tiktok_client_id: str = ""
    tiktok_client_secret: str = ""
    tiktok_redirect_uri: str = "http://localhost:8000/api/auth/tiktok/callback"
    public_media_url: str = ""
    allowed_media_hosts: list[str] = []


@lru_cache
def get_settings() -> Settings:
    return Settings()
