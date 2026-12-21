"""Connecteur affiliation Awin (Advertiser Promotions API).

C'est la source la plus fiable et la plus légale : les marchands (Notino,
Nocibé...) publient leurs codes promo officiels via leur programme d'affiliation.

Prérequis : un compte éditeur Awin validé + un token API.
Doc : https://wiki.awin.com/index.php/Advertiser_Promotions_API

Tant qu'AWIN_API_TOKEN / AWIN_PUBLISHER_ID ne sont pas renseignés, le connecteur
reste inactif (enabled = False) et n'appelle rien.
"""
from __future__ import annotations

from datetime import datetime

import httpx

from ..config import AWIN_API_TOKEN, AWIN_PUBLISHER_ID
from .base import Connector, RawPromo, detect_merchant

_BASE_URL = "https://api.awin.com"


class AwinConnector(Connector):
    name = "awin"

    def __init__(self) -> None:
        self.token = AWIN_API_TOKEN
        self.publisher_id = AWIN_PUBLISHER_ID
        self.enabled = bool(self.token and self.publisher_id)

    def fetch(self) -> list[RawPromo]:
        url = f"{_BASE_URL}/publishers/{self.publisher_id}/promotions/"
        headers = {"Authorization": f"Bearer {self.token}"}
        # L'API attend un POST avec des filtres ; ici on récupère les promotions
        # actives. Adapte le body selon tes advertisers approuvés.
        body = {"filters": {"exclusive": False, "type": "promotion", "status": "active"}}
        results: list[RawPromo] = []
        try:
            resp = httpx.post(url, headers=headers, json=body, timeout=30)
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            return results

        for item in data.get("data", []):
            promo = self._to_promo(item)
            if promo:
                results.append(promo)
        return results

    def _to_promo(self, item: dict) -> RawPromo | None:
        advertiser = item.get("advertiser", {}).get("name", "") or ""
        title = item.get("title", "") or ""
        merchant = detect_merchant(f"{advertiser} {title}")
        if not merchant:
            return None

        def _parse(dt: str | None) -> datetime | None:
            if not dt:
                return None
            try:
                return datetime.fromisoformat(dt.replace("Z", "+00:00"))
            except ValueError:
                return None

        voucher = item.get("voucher", {}) or {}
        return RawPromo(
            merchant=merchant,
            title=title[:300],
            description=(item.get("description") or "")[:600],
            code=voucher.get("code"),
            discount=item.get("terms") or None,
            source=self.name,
            source_url=item.get("urlTracking", "") or item.get("url", ""),
            valid_from=_parse(item.get("startDate")),
            valid_until=_parse(item.get("endDate")),
            verified=True,  # code officiel via affiliation
        )
