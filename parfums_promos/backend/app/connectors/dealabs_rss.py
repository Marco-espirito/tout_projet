"""Connecteur Dealabs via flux RSS.

Dealabs (groupe Pepper) expose des flux RSS publics. On filtre les entrées qui
concernent nos marchands de parfumerie et on tente d'extraire un code promo du
titre/description.

⚠️ Respecte les CGU de Dealabs : usage raisonnable, faible fréquence. Renseigne
les flux dans DEALABS_RSS_FEEDS (ex : une recherche `?q=notino&rss=1`).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

import feedparser

from ..config import DEALABS_RSS_FEEDS
from .base import Connector, RawPromo, detect_merchant

# Un code promo ressemble souvent à un token en MAJUSCULES/chiffres de 4 à 20 car.
_CODE_RE = re.compile(r"\b(?:code|coupon)\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-]{3,19})\b", re.IGNORECASE)
_DISCOUNT_RE = re.compile(r"(-?\s?\d{1,3}\s?%|\d{1,4}\s?€|livraison\s+(?:gratuite|offerte))", re.IGNORECASE)


class DealabsRSSConnector(Connector):
    name = "dealabs"

    def __init__(self) -> None:
        self.feeds = DEALABS_RSS_FEEDS
        self.enabled = bool(self.feeds)

    def fetch(self) -> list[RawPromo]:
        results: list[RawPromo] = []
        for feed_url in self.feeds:
            try:
                parsed = feedparser.parse(feed_url)
            except Exception:
                continue
            for entry in parsed.entries:
                promo = self._to_promo(entry)
                if promo:
                    results.append(promo)
        return results

    def _to_promo(self, entry) -> RawPromo | None:
        title = getattr(entry, "title", "") or ""
        summary = getattr(entry, "summary", "") or ""
        link = getattr(entry, "link", "") or ""

        merchant = detect_merchant(f"{title} {summary} {link}")
        if not merchant:
            return None

        code = None
        m = _CODE_RE.search(f"{title} {summary}")
        if m:
            code = m.group(1).upper()

        discount = None
        d = _DISCOUNT_RE.search(f"{title} {summary}")
        if d:
            discount = d.group(1).strip()

        published = None
        if getattr(entry, "published_parsed", None):
            published = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)

        return RawPromo(
            merchant=merchant,
            title=title[:300],
            description=re.sub(r"<[^>]+>", "", summary)[:600],
            code=code,
            discount=discount,
            source=self.name,
            source_url=link,
            valid_from=published,
            verified=False,  # deal communautaire, pas garanti
        )
