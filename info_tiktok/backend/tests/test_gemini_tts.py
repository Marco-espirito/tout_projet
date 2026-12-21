import base64
import io
import os
import wave

import httpx
import pytest

from app.audio import providers
from app.core.config import get_settings
from app.core.errors import ProviderUnavailable


@pytest.fixture
def voice(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-speech-key")
    monkeypatch.setenv("TTS_API_KEY", "")
    get_settings.cache_clear()
    yield providers.GeminiTTS()
    get_settings.cache_clear()


@pytest.mark.parametrize(
    "result",
    [
        {"status": "failed"},
        {"status": "completed", "steps": []},
        {
            "steps": [
                {
                    "type": "model_output",
                    "content": [{"type": "audio", "data": "invalid!"}],
                }
            ]
        },
    ],
)
async def test_rejects_missing_or_corrupt_speech(voice, monkeypatch, tmp_path, result):
    async def request(*args, **kwargs):
        return httpx.Response(200, json=result)

    monkeypatch.setattr(providers, "provider_request", request)
    target = tmp_path / "voice.mp3"
    with pytest.raises(ProviderUnavailable):
        await voice.generate("test", target)
    assert not target.exists()


async def test_speech_converts_real_wav_to_mp3(voice, monkeypatch, tmp_path):
    ffmpeg = os.environ.get("TEST_FFMPEG_PATH")
    if not ffmpeg:
        pytest.skip("TEST_FFMPEG_PATH is not configured")
    monkeypatch.setenv("FFMPEG_PATH", ffmpeg)
    get_settings.cache_clear()
    stream = io.BytesIO()
    with wave.open(stream, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(b"\0\0" * 24000)

    async def request(method, url, **kwargs):
        assert kwargs["headers"] == {"x-goog-api-key": "test-speech-key"}
        assert kwargs["retry_safe"] is False
        assert kwargs["json"]["input"][0]["content"][0]["text"] == "test"
        return httpx.Response(
            200,
            json={
                "status": "completed",
                "steps": [
                    {
                        "type": "model_output",
                        "content": [
                            {
                                "type": "audio",
                                "data": base64.b64encode(stream.getvalue()).decode(),
                            }
                        ],
                    }
                ],
            },
        )

    monkeypatch.setattr(providers, "provider_request", request)
    target = await voice.generate("test", tmp_path / "voice.mp3")
    assert target.stat().st_size > 1000
    assert target.read_bytes().startswith(b"ID3")
