import asyncio
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings
from app.core.errors import ProviderRateLimited, ProviderUnavailable


def quota_error(response: httpx.Response, url: str) -> ProviderRateLimited:
    hostname = urlparse(url).hostname
    provider = {
        "generativelanguage.googleapis.com": "Gemini",
        "commons.wikimedia.org": "Wikimedia Commons",
        "api.openai.com": "OpenAI",
    }.get(hostname or "", "Le service externe")
    try:
        details = response.json().get("error", {}).get("details", [])
    except (ValueError, AttributeError):
        details = []
    daily = False
    limit = None
    retry_after = None
    header = response.headers.get("Retry-After", "")
    if header.isdecimal():
        retry_after = int(header)
    for detail in details:
        for violation in detail.get("violations", []):
            if "perday" in violation.get("quotaId", "").lower():
                daily = True
                limit = str(violation.get("quotaValue", ""))
        delay = str(detail.get("retryDelay", "")).rstrip("s")
        if delay.isdecimal() and retry_after is None:
            retry_after = int(delay)
    return ProviderRateLimited(provider, daily, retry_after, limit)


async def provider_request(
    method: str, url: str, *, retry_safe: bool = True, **kwargs
) -> httpx.Response:
    settings = get_settings()
    attempts = settings.http_retries if retry_safe else 1
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
        for attempt in range(attempts):
            try:
                response = await client.request(method, url, **kwargs)
                if response.status_code == 429:
                    # Do not repeat daily quota failures or rush temporary limits.
                    raise quota_error(response, url)
                response.raise_for_status()
                return response
            except (httpx.HTTPError, httpx.TimeoutException) as exc:
                retryable = not isinstance(
                    exc, httpx.HTTPStatusError
                ) or exc.response.status_code in (429, 500, 502, 503, 504)
                if not retryable or attempt + 1 == attempts:
                    status = (
                        f" (HTTP {exc.response.status_code})"
                        if isinstance(exc, httpx.HTTPStatusError)
                        else ""
                    )
                    raise ProviderUnavailable(
                        f"External request failed: {type(exc).__name__}{status}"
                    ) from None
                await asyncio.sleep(min(2**attempt, 8))
    raise ProviderUnavailable("External request failed")
