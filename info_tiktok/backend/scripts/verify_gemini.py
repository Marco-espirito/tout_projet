"""Small live check; reads the ignored root .env without printing credentials."""

import asyncio
import os
from pathlib import Path

from dotenv import dotenv_values
from pydantic import BaseModel

from app.ai.provider import ai_provider
from app.core.errors import ProviderUnavailable

for name, value in dotenv_values(Path(__file__).resolve().parents[2] / ".env").items():
    if name.startswith("GEMINI_") or name == "AI_PROVIDER":
        if value is not None:
            os.environ[name] = value


class Check(BaseModel):
    message: str
    is_test: bool


async def main():
    provider = ai_provider()
    for label, operation in [
        (
            "structured generation",
            provider.structured(
                "Return a brief French message confirming a technical test. "
                "Set is_test true.",
                {"purpose": "GEOFLASH connection test, no news claims"},
                Check,
            ),
        ),
        ("embeddings", provider.embeddings(["Test technique GEOFLASH"])),
    ]:
        try:
            result = await operation
            if isinstance(result, BaseModel):
                print(label, result.model_dump_json())
            else:
                print(label, "vector dimension:", len(result[0]))
        except ProviderUnavailable as exc:
            print(label, "FAILED:", str(exc))


if __name__ == "__main__":
    asyncio.run(main())
