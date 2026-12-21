"""Read-only network smoke test; does not persist articles or print their content."""

import asyncio
import json
from pathlib import Path

from app.core.config import get_settings
from app.scrapers.rss import RSSCollector


async def main() -> None:
    sources = json.loads(Path("sources.example.json").read_text(encoding="utf-8"))
    for source in sources:
        try:
            entries = await RSSCollector(
                source["rss_url"], get_settings(), source["language"]
            ).fetch()
            print(f"{source['name']}: OK ({len(entries)} entries)")
        except Exception as exc:
            print(f"{source['name']}: FAILED ({type(exc).__name__})")


if __name__ == "__main__":
    asyncio.run(main())
