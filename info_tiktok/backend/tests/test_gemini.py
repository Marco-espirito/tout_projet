import httpx
import pytest
from pydantic import BaseModel, ValidationError

from app.ai import provider
from app.core.config import get_settings
from app.core.errors import ProviderUnavailable


class Answer(BaseModel):
    message: str


@pytest.fixture
def gemini(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-only-secret")
    get_settings.cache_clear()
    yield provider.ai_provider()
    get_settings.cache_clear()


async def test_gemini_structured_response(gemini, monkeypatch):
    async def request(method, url, **kwargs):
        assert kwargs["headers"] == {"x-goog-api-key": "test-only-secret"}
        assert "test-only-secret" not in url
        assert (
            kwargs["json"]["generationConfig"]["responseJsonSchema"]
            == Answer.model_json_schema()
        )
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {
                            "parts": [
                                {"thought": True, "text": "hidden"},
                                {"text": '{"message":"valid"}'},
                            ]
                        },
                    }
                ]
            },
        )

    monkeypatch.setattr(provider, "provider_request", request)
    assert (await gemini.structured("test", {}, Answer)).message == "valid"
    assert provider.ai_configured()
    assert provider.embedding_identity().startswith("gemini:")


@pytest.mark.parametrize("candidates", [[], [{"finishReason": "MAX_TOKENS"}]])
async def test_gemini_rejects_incomplete(gemini, monkeypatch, candidates):
    async def request(*args, **kwargs):
        return httpx.Response(200, json={"candidates": candidates})

    monkeypatch.setattr(provider, "provider_request", request)
    with pytest.raises(ProviderUnavailable):
        await gemini.structured("test", {}, Answer)


async def test_gemini_rejects_invalid_json(gemini, monkeypatch):
    async def request(*args, **kwargs):
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"finishReason": "STOP", "content": {"parts": [{"text": "{}"}]}}
                ]
            },
        )

    monkeypatch.setattr(provider, "provider_request", request)
    with pytest.raises(ValidationError):
        await gemini.structured("test", {}, Answer)


async def test_gemini_embedding_count(gemini, monkeypatch):
    async def request(method, url, **kwargs):
        assert kwargs["json"]["requests"][0]["taskType"] == "CLUSTERING"
        return httpx.Response(200, json={"embeddings": [{"values": [0.1, 0.2]}]})

    monkeypatch.setattr(provider, "provider_request", request)
    assert await gemini.embeddings(["one"]) == [[0.1, 0.2]]
    with pytest.raises(ProviderUnavailable, match="count mismatch"):
        await gemini.embeddings(["one", "two"])
