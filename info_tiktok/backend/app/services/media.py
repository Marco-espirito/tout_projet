import asyncio
import ipaddress
import socket
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings
from app.core.errors import EditorialError


async def approved_download(
    url: str, target, allowed_hosts: list[str] | None = None
) -> None:
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.username
        or parsed.password
        or not parsed.hostname
    ):
        raise EditorialError("Media URL must use HTTPS without credentials")
    allowed = (
        allowed_hosts
        if allowed_hosts is not None
        else get_settings().allowed_media_hosts
    )
    if parsed.hostname not in allowed:
        raise EditorialError("Media source is not whitelisted")
    addresses = await asyncio.to_thread(socket.getaddrinfo, parsed.hostname, 443)
    if any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
        raise EditorialError("Private network downloads are forbidden")
    # Redirects are intentionally disabled to preserve the whitelist boundary.
    async with httpx.AsyncClient(
        timeout=20,
        follow_redirects=False,
        headers={"User-Agent": "GeoFlashAI/1.0 (local newsroom; licensed media)"},
    ) as client:
        async with client.stream("GET", url) as response:
            response.raise_for_status()
            size = 0
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with target.open("wb") as output:
                    async for chunk in response.aiter_bytes():
                        size += len(chunk)
                        if size > 30 * 1024 * 1024:
                            raise EditorialError("Media exceeds 30 MiB")
                        output.write(chunk)
            except Exception:
                target.unlink(missing_ok=True)
                raise
