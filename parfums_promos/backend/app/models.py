"""Modèle de données des codes promo / deals."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PromoCode(SQLModel, table=True):
    """Un code promo ou un deal collecté depuis une source."""

    id: Optional[int] = Field(default=None, primary_key=True)

    # Empreinte unique pour éviter les doublons entre collectes.
    fingerprint: str = Field(index=True, unique=True)

    merchant: str = Field(index=True)          # clé interne (notino, nocibe...)
    merchant_label: str = ""                    # nom affichable
    title: str = ""
    code: Optional[str] = None                  # None si c'est juste un deal/lien
    description: str = ""
    discount: Optional[str] = None              # "-20%", "10€", "livraison offerte"

    source: str = Field(index=True)            # dealabs, awin, scraper...
    source_url: str = ""

    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None

    verified: bool = False                      # code confirmé (affiliation) vs. deal communautaire
    temperature: Optional[int] = None           # "chaleur" Dealabs, pour le tri

    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)

    @staticmethod
    def make_fingerprint(merchant: str, code: Optional[str], source_url: str, title: str) -> str:
        """Empreinte stable : un même code/merchant ou un même lien ne réapparaît pas."""
        basis = f"{merchant}|{(code or '').upper()}|{source_url or title}".strip().lower()
        return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:32]
