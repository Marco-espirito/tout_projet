"""Connecteur de scraping direct (Playwright), en dernier recours.

⚠️ À utiliser avec précaution : plusieurs marchands interdisent le scraping dans
leurs CGU et déploient des anti-bots (Cloudflare, DataDome). Ce connecteur est
désactivé par défaut (ENABLE_SCRAPER=false) et sert de squelette à adapter par
site. Respecte robots.txt, mets une fréquence basse et un User-Agent honnête.

Playwright est optionnel : si le paquet n'est pas installé, le connecteur se
désactive proprement.
"""
from __future__ import annotations

from ..config import ENABLE_SCRAPER
from .base import Connector, RawPromo

try:  # import optionnel
    from playwright.sync_api import sync_playwright  # noqa: F401
    _PLAYWRIGHT_OK = True
except Exception:
    _PLAYWRIGHT_OK = False


# Cibles à renseigner par site. `selector` = sélecteur CSS des blocs de codes.
# À CALIBRER pour chaque marchand après inspection de la page.
TARGETS: list[dict] = [
    # {
    #     "merchant": "notino",
    #     "url": "https://www.notino.fr/...",
    #     "selector": ".promo-card",
    #     "code_selector": ".promo-code",
    #     "title_selector": ".promo-title",
    # },
]


class ScraperConnector(Connector):
    name = "scraper"

    def __init__(self) -> None:
        self.enabled = ENABLE_SCRAPER and _PLAYWRIGHT_OK and bool(TARGETS)

    def fetch(self) -> list[RawPromo]:
        if not self.enabled:
            return []
        from playwright.sync_api import sync_playwright

        results: list[RawPromo] = []
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
                ),
                locale="fr-FR",
            )
            page = context.new_page()
            for target in TARGETS:
                try:
                    results.extend(self._scrape_target(page, target))
                except Exception:
                    continue
            browser.close()
        return results

    def _scrape_target(self, page, target: dict) -> list[RawPromo]:
        page.goto(target["url"], wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(1500)
        cards = page.query_selector_all(target["selector"])
        out: list[RawPromo] = []
        for card in cards:
            def _text(sel: str) -> str:
                if not sel:
                    return ""
                el = card.query_selector(sel)
                return (el.inner_text().strip() if el else "")

            title = _text(target.get("title_selector", "")) or card.inner_text()[:120]
            code = _text(target.get("code_selector", "")) or None
            out.append(
                RawPromo(
                    merchant=target["merchant"],
                    title=title,
                    code=code,
                    source=self.name,
                    source_url=target["url"],
                    verified=False,
                )
            )
        return out
