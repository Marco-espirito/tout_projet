import asyncio
import base64
import binascii
import io
import wave
from abc import ABC, abstractmethod
from pathlib import Path
from tempfile import TemporaryDirectory

from app.core.config import get_settings
from app.core.errors import ProviderUnavailable
from app.core.http import provider_request


class TTSProvider(ABC):
    @abstractmethod
    async def generate(self, text: str, target: Path) -> Path:
        pass


class OpenAITTS(TTSProvider):
    async def generate(self, text: str, target: Path) -> Path:
        settings = get_settings()
        key = settings.tts_api_key or settings.openai_api_key
        if not key:
            raise ProviderUnavailable("Configure OPENAI_API_KEY or TTS_API_KEY")
        response = await provider_request(
            "POST",
            "https://api.openai.com/v1/audio/speech",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": settings.tts_model,
                "voice": settings.tts_voice,
                "input": text,
                "response_format": "mp3",
            },
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(response.content)
        return target


class ElevenLabsTTS(TTSProvider):
    async def generate(self, text: str, target: Path) -> Path:
        settings = get_settings()
        if not settings.tts_api_key or not settings.elevenlabs_voice_id:
            raise ProviderUnavailable("Configure ElevenLabs key and voice ID")
        response = await provider_request(
            "POST",
            f"https://api.elevenlabs.io/v1/text-to-speech/{settings.elevenlabs_voice_id}",
            headers={"xi-api-key": settings.tts_api_key},
            json={"text": text, "model_id": "eleven_multilingual_v2"},
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(response.content)
        return target


class GeminiTTS(TTSProvider):
    async def generate(self, text: str, target: Path) -> Path:
        settings = get_settings()
        key = settings.tts_api_key or settings.gemini_api_key
        if not key:
            raise ProviderUnavailable("Configure GEMINI_API_KEY or TTS_API_KEY")
        response = await provider_request(
            "POST",
            "https://generativelanguage.googleapis.com/v1beta/interactions",
            headers={"x-goog-api-key": key},
            timeout=120,
            retry_safe=False,
            json={
                "model": settings.gemini_tts_model,
                "input": [
                    {
                        "type": "user_input",
                        "content": [
                            {
                                "type": "text",
                                "text": text,
                                "annotations": [
                                    {
                                        "type": "speech_metadata",
                                        "style": (
                                            "Neutral news narration. "
                                            "Read the transcript verbatim."
                                        ),
                                    }
                                ],
                            }
                        ],
                    }
                ],
                "response_format": {"type": "audio", "mime_type": "audio/wav"},
                "generation_config": {
                    "speech_config": [{"voice": settings.gemini_tts_voice}]
                },
            },
        )
        result = response.json()
        if result.get("status") not in (None, "completed"):
            raise ProviderUnavailable("Gemini speech generation is incomplete")
        audio = [
            part
            for step in result.get("steps", [])
            if step.get("type") == "model_output"
            for part in step.get("content", [])
            if part.get("type") == "audio"
        ]
        if len(audio) != 1 or not audio[0].get("data"):
            raise ProviderUnavailable("Gemini returned no complete speech audio")
        try:
            data = base64.b64decode(audio[0]["data"], validate=True)
            with wave.open(io.BytesIO(data), "rb") as wav:
                if (
                    wav.getnframes() <= 0
                    or wav.getnchannels() != 1
                    or wav.getsampwidth() != 2
                ):
                    raise ValueError("Invalid speech waveform")
        except (binascii.Error, wave.Error, EOFError, ValueError):
            raise ProviderUnavailable("Gemini returned invalid WAV audio") from None
        target.parent.mkdir(parents=True, exist_ok=True)
        from app.video.render import run

        with TemporaryDirectory(dir=target.parent) as temporary:
            source = Path(temporary) / "speech.wav"
            source.write_bytes(data)
            await asyncio.to_thread(
                run,
                [
                    settings.ffmpeg_path,
                    "-y",
                    "-i",
                    str(source),
                    "-codec:a",
                    "libmp3lame",
                    str(target),
                ],
            )
        return target


def tts_provider(name: str | None = None) -> TTSProvider:
    name = name or get_settings().tts_provider
    if name == "openai":
        return OpenAITTS()
    if name == "elevenlabs":
        return ElevenLabsTTS()
    if name == "gemini":
        return GeminiTTS()
    raise ProviderUnavailable("Unknown TTS provider")
