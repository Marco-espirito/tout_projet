import os
from datetime import datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from pydantic import HttpUrl

from app.core.errors import ProviderUnavailable
from app.core.http import provider_request
from app.scrapers.base import CollectedArticle, NewsCollector


class APICollector(NewsCollector):
    def __init__(self, url: str, config: dict, language: str):
        self.url, self.config, self.language = url, config, language

    async def fetch(self) -> list[CollectedArticle]:
        headers = {}
        variable = self.config.get("api_key_env")
        if variable:
            if not variable.startswith("GEOFLASH_SOURCE_"):
                raise ValueError(
                    "Source keys must use GEOFLASH_SOURCE_ environment variables"
                )
            key = os.environ.get(variable)
            if not key:
                raise ProviderUnavailable("Source API key is missing")
            headers["Authorization"] = "Bearer " + key
        response = await provider_request("GET", self.url, headers=headers)
        data = response.json()
        for part in self.config.get("items_path", "").split("."):
            if part:
                data = data[part]
        fields = self.config.get("fields", {})
        results = []
        for item in data[:200]:
            values = {
                key: item.get(fields.get(key, key))
                for key in (
                    "title",
                    "url",
                    "description",
                    "raw_content",
                    "author",
                    "external_id",
                    "image_url",
                )
            }
            published = item.get(fields.get("published_at", "published_at"))
            values["published_at"] = (
                datetime.fromisoformat(published.replace("Z", "+00:00"))
                if published
                else None
            )
            if values["published_at"] and values["published_at"].tzinfo is None:
                values["published_at"] = None
            values["language"] = (
                item.get(fields.get("language", "language")) or self.language
            )
            results.append(CollectedArticle(**values))
        return results


class HTMLCollector(NewsCollector):
    def __init__(self, url: str, config: dict, language: str):
        self.url, self.config, self.language = url, config, language

    def parse(self, html: str) -> list[CollectedArticle]:
        soup = BeautifulSoup(html, "html.parser")
        results = []
        for element in soup.select(self.config.get("item_selector", "article"))[:200]:
            title = element.select_one(self.config.get("title_selector", "h2"))
            link = element.select_one(self.config.get("link_selector", "a"))
            if title and link and link.get("href"):
                results.append(
                    CollectedArticle(
                        title=title.get_text(" ", strip=True),
                        url=HttpUrl(urljoin(self.url, str(link["href"]))),
                        raw_content=str(element),
                        language=self.language,
                    )
                )
        return results

    async def fetch(self) -> list[CollectedArticle]:
        if not self.config.get("scraping_authorized"):
            raise ProviderUnavailable(
                "HTML collection requires explicit source authorization"
            )
        response = await provider_request("GET", self.url)
        return self.parse(response.text)


class PlaywrightCollector(HTMLCollector):
    async def fetch(self) -> list[CollectedArticle]:
        if not self.config.get("scraping_authorized"):
            raise ProviderUnavailable(
                "Browser collection requires explicit source authorization"
            )
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            raise ProviderUnavailable(
                "Install playwright and its Chromium runtime for browser sources"
            ) from None
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            try:
                page = await browser.new_page()
                await page.goto(self.url, timeout=20000, wait_until="domcontentloaded")
                return self.parse(await page.content())
            finally:
                await browser.close()
