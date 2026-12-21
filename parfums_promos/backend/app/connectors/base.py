"""Interface commune à tous les connecteurs de sources."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from ..config import MERCHANTS


@dataclass
class RawPromo:
    """Résultat brut normalisé retourné par un connecteur."""

    merchant: str
    title: str
    source: str
    source_url: str = ""
    code: Optional[str] = None
    description: str = ""
    discount: Optional[str] = None
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    verified: bool = False
    temperature: Optional[int] = None
    merchant_label: str = ""

    def __post_init__(self) -> None:
        if not self.merchant_label:
            self.merchant_label = MERCHANTS.get(self.merchant, {}).get("label", self.merchant.title())


class Connector:
    """Un connecteur transforme une source externe en liste de RawPromo.

    Sous-classer et implémenter `fetch()`. La propriété `enabled` décide si le
    connecteur tourne (selon la config / les identifiants disponibles).
    """

    name: str = "base"
    enabled: bool = False

    def fetch(self) -> list[RawPromo]:  # pragma: no cover - interface
        raise NotImplementedError


def detect_merchant(text: str) -> Optional[str]:
    """Devine le marchand interne à partir d'un texte libre (titre, URL)."""
    low = (text or "").lower()
    for key, meta in MERCHANTS.items():
        for alias in meta.get("aliases", []):
            if alias in low:
                return key
        if meta.get("domain", "") and meta["domain"] in low:
            return key
    return None
