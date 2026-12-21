import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from app.core.config import get_settings
from app.core.errors import ProviderUnavailable
from app.core.http import provider_request

T = TypeVar("T", bound=BaseModel)
PROMPTS = Path(__file__).parent / "prompts"


def strict_schema(schema: dict) -> dict:
    result = json.loads(json.dumps(schema))

    def visit(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                node["additionalProperties"] = False
                node["required"] = list(node.get("properties", {}))
            node.pop("default", None)
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for item in node:
                visit(item)

    visit(result)
    return result


class AIProvider(ABC):
    @abstractmethod
    async def structured(self, prompt: str, payload: dict, contract: type[T]) -> T:
        pass

    @abstractmethod
    async def embeddings(self, texts: list[str]) -> list[list[float]]:
        pass


class OpenAIProvider(AIProvider):
    def headers(self) -> dict:
        key = get_settings().openai_api_key
        if not key:
            raise ProviderUnavailable("OPENAI_API_KEY is not configured")
        return {"Authorization": f"Bearer {key}"}

    async def structured(self, prompt: str, payload: dict, contract: type[T]) -> T:
        response = await provider_request(
            "POST",
            "https://api.openai.com/v1/chat/completions",
            headers=self.headers(),
            json={
                "model": get_settings().ai_model,
                "messages": [
                    {"role": "system", "content": prompt},
                    {
                        "role": "user",
                        "content": json.dumps(payload, ensure_ascii=False),
                    },
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": contract.__name__,
                        "strict": True,
                        "schema": strict_schema(contract.model_json_schema()),
                    },
                },
            },
        )
        message = response.json()["choices"][0]["message"]
        if message.get("refusal") or not message.get("content"):
            raise ProviderUnavailable("AI refused the request")
        return contract.model_validate_json(message["content"])

    async def embeddings(self, texts: list[str]) -> list[list[float]]:
        response = await provider_request(
            "POST",
            "https://api.openai.com/v1/embeddings",
            headers=self.headers(),
            json={"model": get_settings().embedding_model, "input": texts},
        )
        rows = sorted(response.json()["data"], key=lambda row: row["index"])
        if len(rows) != len(texts):
            raise ProviderUnavailable("Embedding response count mismatch")
        return [row["embedding"] for row in rows]


class GeminiProvider(AIProvider):
    def headers(self) -> dict:
        key = get_settings().gemini_api_key
        if not key:
            raise ProviderUnavailable("GEMINI_API_KEY is not configured")
        return {"x-goog-api-key": key}

    async def structured(self, prompt: str, payload: dict, contract: type[T]) -> T:
        settings = get_settings()
        response = await provider_request(
            "POST",
            f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent",
            headers=self.headers(),
            timeout=90,
            json={
                "systemInstruction": {"parts": [{"text": prompt}]},
                "contents": [
                    {
                        "role": "user",
                        "parts": [{"text": json.dumps(payload, ensure_ascii=False)}],
                    }
                ],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "responseJsonSchema": contract.model_json_schema(),
                    "maxOutputTokens": 8192,
                },
            },
        )
        candidates = response.json().get("candidates", [])
        if not candidates or candidates[0].get("finishReason") != "STOP":
            raise ProviderUnavailable("Gemini refused or did not complete the response")
        parts = candidates[0].get("content", {}).get("parts", [])
        content = "".join(
            part.get("text", "") for part in parts if not part.get("thought")
        )
        if not content:
            raise ProviderUnavailable("Gemini returned no structured content")
        return contract.model_validate_json(content)

    async def embeddings(self, texts: list[str]) -> list[list[float]]:
        model = get_settings().gemini_embedding_model
        response = await provider_request(
            "POST",
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents",
            headers=self.headers(),
            json={
                "requests": [
                    {
                        "model": "models/" + model,
                        "content": {"parts": [{"text": text}]},
                        "taskType": "CLUSTERING",
                    }
                    for text in texts
                ]
            },
        )
        rows = response.json().get("embeddings", [])
        if len(rows) != len(texts):
            raise ProviderUnavailable("Embedding response count mismatch")
        return [row["values"] for row in rows]


def ai_provider() -> AIProvider:
    return (
        GeminiProvider() if get_settings().ai_provider == "gemini" else OpenAIProvider()
    )


def ai_configured() -> bool:
    config = get_settings()
    return bool(
        config.gemini_api_key
        if config.ai_provider == "gemini"
        else config.openai_api_key
    )


def embedding_identity() -> str:
    config = get_settings()
    return (
        "gemini:" + config.gemini_embedding_model
        if config.ai_provider == "gemini"
        else config.embedding_model
    )


def load_prompt(name: str, overrides: dict | None = None) -> str:
    allowed = {
        "classify_news",
        "summarize_event",
        "fact_check_event",
        "generate_tiktok_script",
        "generate_visual_plan",
    }
    if name not in allowed:
        raise ValueError("Unknown prompt")
    return (overrides or {}).get(name) or (PROMPTS / f"{name}.txt").read_text(
        encoding="utf-8"
    )
