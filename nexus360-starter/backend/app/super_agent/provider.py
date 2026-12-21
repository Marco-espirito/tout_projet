import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx
from .config import Settings


class ProviderError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class ProviderStatus:
    status: str
    loaded_models: list[str]


@dataclass(frozen=True)
class Chunk:
    text: str = ''
    done: bool = False
    input_tokens: int | None = None
    output_tokens: int | None = None


def _token_count(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


class OllamaProvider:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.transport = transport

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.settings.ollama_url,
            timeout=httpx.Timeout(self.settings.read_timeout_seconds, connect=3),
            follow_redirects=False, trust_env=False, transport=self.transport,
            headers={'Accept-Encoding': 'identity'})

    async def _json(self, client: httpx.AsyncClient, path: str) -> dict:
        try:
            async with client.stream('GET', path) as response:
                if response.status_code != 200:
                    raise ProviderError('provider_unavailable')
                body = bytearray()
                async for part in response.aiter_bytes(chunk_size=4096):
                    body.extend(part)
                    if len(body) > 256_000:
                        raise ProviderError('response_too_large')
            value = json.loads(body)
            if not isinstance(value, dict):
                raise ValueError
            return value
        except httpx.TimeoutException:
            raise ProviderError('timeout') from None
        except httpx.HTTPError:
            raise ProviderError('provider_unavailable') from None
        except (ValueError, UnicodeDecodeError):
            raise ProviderError('invalid_response') from None

    async def diagnostics(self) -> ProviderStatus:
        try:
            async with asyncio.timeout(5):
                return await self._diagnostics()
        except TimeoutError:
            return ProviderStatus('unavailable', [])

    async def _diagnostics(self) -> ProviderStatus:
        async with self.client() as client:
            try:
                version = await self._json(client, '/api/version')
                if not isinstance(version.get('version'), str):
                    raise ProviderError('invalid_response')
                tags = await self._json(client, '/api/tags')
                models = tags.get('models')
                if not isinstance(models, list):
                    raise ProviderError('invalid_response')
                configured = self.settings.model if ':' in self.settings.model else self.settings.model + ':latest'
                installed = next((entry for entry in models if isinstance(entry, dict)
                    and entry.get('name', entry.get('model')) == configured), None)
                if installed is None:
                    return ProviderStatus('model_missing', [])
                details = installed.get('details', {})
                if (installed.get('remote_model') or installed.get('remote_host')
                    or not isinstance(details, dict) or details.get('format') != 'gguf'
                    or not isinstance(installed.get('size'), int) or installed['size'] <= 0
                    or 'cloud' in str(installed.get('name', '')).lower()):
                    return ProviderStatus('unsafe_model', [])
                try:
                    async with asyncio.timeout(1):
                        running = await self._json(client, '/api/ps')
                    active = running.get('models', [])
                    loaded = [entry['name'] for entry in active if isinstance(entry, dict)
                        and isinstance(entry.get('name'), str) and len(entry['name']) <= 120][:10] if isinstance(active, list) else []
                except (ProviderError, TimeoutError):
                    loaded = []  # Older Ollama versions may omit the optional /api/ps endpoint.
                return ProviderStatus('ready', loaded)
            except ProviderError:
                return ProviderStatus('unavailable', [])

    async def stream(self, *, model: str, system_prompt: str, prompt: str,
                     response_schema: dict | None = None, max_output_tokens: int | None = None,
                     keep_alive_seconds: int = 0) -> AsyncIterator[Chunk]:
        if model != self.settings.model:
            raise ProviderError('model_unavailable')
        limit = self.settings.num_predict if max_output_tokens is None else max_output_tokens
        if (type(limit) is not int or not 1 <= limit <= self.settings.num_predict
                or type(keep_alive_seconds) is not int or keep_alive_seconds not in (0, 30)):
            raise ProviderError('configuration_error')
        payload = {'model': model, 'messages': [
            {'role': 'system', 'content': system_prompt}, {'role': 'user', 'content': prompt}],
            'stream': True, 'keep_alive': keep_alive_seconds,
            'options': {'num_ctx': self.settings.num_ctx, 'num_predict': limit}}
        if response_schema is not None:
            payload['format'] = response_schema  # Server-owned schemas only.
            payload['options']['temperature'] = 0
        try:
            async with self.client() as client:
                async with client.stream('POST', '/api/chat', json=payload) as response:
                    if response.status_code != 200:
                        raise ProviderError('inference_failed')
                    buffer = bytearray()
                    total = 0
                    completed = False
                    async for part in response.aiter_bytes(chunk_size=4096):
                        total += len(part)
                        if total > 512_000:
                            raise ProviderError('response_too_large')
                        buffer.extend(part)
                        while b'\n' in buffer:
                            raw, _, remaining = buffer.partition(b'\n')
                            buffer = bytearray(remaining)
                            if len(raw) > 64_000:
                                raise ProviderError('response_too_large')
                            if not raw.strip():
                                continue
                            chunk = self._chunk(raw)
                            yield chunk
                            if chunk.done:
                                completed = True
                                return
                        if len(buffer) > 64_000:
                            raise ProviderError('response_too_large')
                    if buffer.strip():
                        chunk = self._chunk(buffer)
                        yield chunk
                        completed = chunk.done
                    if not completed:
                        raise ProviderError('invalid_response')
        except httpx.TimeoutException:
            raise ProviderError('timeout') from None
        except httpx.HTTPError:
            raise ProviderError('provider_unavailable') from None

    @staticmethod
    def _chunk(raw: bytes) -> Chunk:
        try:
            value = json.loads(raw)
            if not isinstance(value, dict) or value.get('error'):
                raise ValueError
            message = value.get('message', {})
            if not isinstance(message, dict) or not isinstance(message.get('content', ''), str):
                raise ValueError
            done = value.get('done')
            if not isinstance(done, bool):
                raise ValueError
            return Chunk(message.get('content', ''), done,
                _token_count(value.get('prompt_eval_count')), _token_count(value.get('eval_count')))
        except (ValueError, UnicodeDecodeError):
            raise ProviderError('invalid_response') from None
