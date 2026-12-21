"""Connecteur d'exemple : données factices pour démarrer hors ligne.

Permet de voir l'interface fonctionner immédiatement, sans compte d'affiliation
ni flux configuré. À désactiver en production (il s'active seulement quand aucune
autre source réelle n'est branchée)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..config import AWIN_API_TOKEN, DEALABS_RSS_FEEDS, ENABLE_SCRAPER
from .base import Connector, RawPromo

_now = datetime.now(timezone.utc)


class SampleConnector(Connector):
    name = "sample"

    def __init__(self) -> None:
        # Actif seulement si aucune source réelle n'est configurée.
        has_real_source = bool(AWIN_API_TOKEN) or bool(DEALABS_RSS_FEEDS) or ENABLE_SCRAPER
        self.enabled = not has_real_source

    def fetch(self) -> list[RawPromo]:
        return [
            RawPromo(
                merchant="notino",
                title="Notino : -20% dès 49€ d'achat",
                code="BEAUTE20",
                discount="-20%",
                description="Exemple de code promo. Remplace par une vraie source (affiliation/RSS).",
                source=self.name,
                source_url="https://www.notino.fr/",
                valid_until=_now + timedelta(days=7),
                verified=False,
            ),
            RawPromo(
                merchant="nocibe",
                title="Nocibé : livraison offerte sans minimum",
                code="LIVRAISON",
                discount="livraison offerte",
                description="Exemple de deal.",
                source=self.name,
                source_url="https://www.nocibe.fr/",
                valid_until=_now + timedelta(days=3),
                verified=False,
            ),
            RawPromo(
                merchant="primor",
                title="Primor : -15% sur les parfums",
                code="PARFUM15",
                discount="-15%",
                description="Exemple de code promo.",
                source=self.name,
                source_url="https://www.primor.eu/",
                valid_until=_now + timedelta(days=14),
                verified=False,
            ),
        ]
