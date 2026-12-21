from typing import Literal

import pycountry
from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(StrictModel):
    text: str = Field(min_length=1)
    article_ids: list[int] = Field(min_length=1)


class ExtractedEntity(StrictModel):
    name: str
    type: Literal["person", "country", "city", "institution", "company", "organization"]
    importance: int = Field(ge=0, le=100)


class FactCheck(StrictModel):
    confirmed_facts: list[Evidence]
    official_statements: list[Evidence]
    claims: list[Evidence]
    disputed_information: list[Evidence]
    unknown_information: list[str]
    estimates: list[Evidence]
    opinions: list[Evidence]


class Classification(StrictModel):
    category: Literal[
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
    ]
    region: Literal[
        "Europe",
        "Africa",
        "North America",
        "South America",
        "Middle East",
        "Asia",
        "Oceania",
        "Global",
    ]
    countries: list[str]
    entities: list[ExtractedEntity]
    sensitive: bool
    urgency: int = Field(ge=0, le=100)
    geopolitical_impact: int = Field(ge=0, le=100)

    @field_validator("countries")
    @classmethod
    def iso_countries(cls, values):
        if any(pycountry.countries.get(alpha_2=value) is None for value in values):
            raise ValueError("Countries must be ISO 3166-1 alpha-2")
        return values


class Summary(StrictModel):
    headline: str
    what_happened: str
    where: str
    when: str
    who: list[str]
    why_it_matters: str
    context: str
    sources: list[int]


class AnalysisOutput(StrictModel):
    classification: Classification
    fact_check: FactCheck
    summary: Summary


class Scene(StrictModel):
    scene: int = Field(ge=1)
    duration: float = Field(gt=0)
    text: str
    visual_query: str
    type: Literal["image", "video", "map", "text", "flag", "chart"]


class ScriptOutput(StrictModel):
    hook_a: str
    hook_b: str
    hook_c: str
    introduction: str
    body: str
    conclusion: str
    title: str
    caption: str
    hashtags: list[str]
    scenes: list[Scene] = Field(min_length=1, max_length=8)
