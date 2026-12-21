from typing import Literal

import pycountry
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Input):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class SourceCreate(Input):
    name: str = Field(min_length=1, max_length=200)
    url: HttpUrl
    rss_url: HttpUrl | None = None
    country: str | None = Field(default=None, pattern="^[A-Z]{2}$")
    language: str = Field(default="und", max_length=16)
    source_type: Literal["rss", "api", "scraper", "official"] = "rss"
    reliability_score: int | None = Field(default=None, ge=0, le=100)
    independence_group: str | None = Field(default=None, max_length=200)
    active: bool = True
    adapter_config: dict | None = None


class SourcePatch(Input):
    active: bool | None = None
    reliability_score: int | None = Field(default=None, ge=0, le=100)
    independence_group: str | None = Field(default=None, max_length=200)
    rss_url: HttpUrl | None = None


class GenerateRequest(Input):
    duration: Literal[30, 60, 90] = 60
    language: Literal["fr", "en"] = "fr"


class VideoRequest(GenerateRequest):
    script_id: int | None = None


class ScriptEdit(Input):
    hook: str = Field(min_length=1, max_length=1000)
    full_script: str = Field(min_length=1, max_length=6000)
    title: str = Field(min_length=1, max_length=200)
    caption: str = Field(max_length=2200)
    hashtags: list[str] = Field(max_length=30)


class PublishRequest(Input):
    channel_id: int
    privacy_level: str = Field(min_length=1)
    disable_comment: bool = False
    disable_duet: bool = True
    disable_stitch: bool = True
    public_video_url: HttpUrl | None = None
    x_media_id: str | None = None


class ChannelCreate(Input):
    name: str = Field(min_length=1, max_length=200)
    platform: Literal["tiktok", "youtube", "instagram", "x"] = "tiktok"
    language: Literal["fr", "en"] = "fr"


class ChannelCredentials(Input):
    access_token: str = Field(min_length=1)
    refresh_token: str | None = None
    account_id: str | None = None
    api_version: str | None = None
    expires_at: float | None = None


class EditorialSettings(Input):
    semantic_threshold: float = Field(default=0.82, gt=0, le=1)
    confidence_verified: int = Field(default=70, ge=1, le=100)
    confidence_uncertain: int = Field(default=40, ge=0, le=100)
    sensitive_min_sources: int = Field(default=3, ge=2, le=20)
    tts_provider: Literal["openai", "elevenlabs", "gemini"] = "openai"
    categories: list[str] = []
    countries: list[str] = []
    prompts: dict[str, str] = {}

    @field_validator("countries")
    @classmethod
    def valid_countries(cls, values: list[str]) -> list[str]:
        if any(pycountry.countries.get(alpha_2=value) is None for value in values):
            raise ValueError("Countries must be ISO alpha-2 codes")
        return values

    @field_validator("categories")
    @classmethod
    def valid_categories(cls, values: list[str]) -> list[str]:
        allowed = {
            "politics",
            "geopolitics",
            "conflict",
            "diplomacy",
            "economy",
            "elections",
            "defense",
            "energy",
            "migration",
            "climate",
            "technology",
            "international",
            "other",
        }
        if set(values) - allowed:
            raise ValueError("Unknown category")
        return values


class AssetRequest(Input):
    url: HttpUrl
    type: Literal["image", "video", "flag", "logo", "screenshot", "audio"] = "image"
    license: Literal["CC0", "CC-BY", "CC-BY-SA", "public-domain", "owned", "licensed"]
    attribution: str = Field(min_length=1, max_length=2000)


class MapRequest(Input):
    countries: list[str] = Field(min_length=1, max_length=10)

    @field_validator("countries")
    @classmethod
    def valid_countries(cls, values: list[str]) -> list[str]:
        return EditorialSettings.valid_countries(values)


class UserCreate(Input):
    email: str = Field(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$", max_length=254)
    password: str = Field(min_length=12, max_length=1024)
    role: Literal["admin", "editor"] = "editor"


class UserPatch(Input):
    active: bool
    role: Literal["admin", "editor"]


class SubscriptionEdit(Input):
    plan: str = Field(min_length=1, max_length=30)
    monthly_video_limit: int = Field(ge=0, le=100000)
    active: bool
