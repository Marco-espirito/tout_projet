"""Registre des connecteurs de sources de codes promo."""
from __future__ import annotations

from .base import Connector
from .dealabs_rss import DealabsRSSConnector
from .awin import AwinConnector
from .scraper import ScraperConnector
from .sample import SampleConnector


def get_active_connectors() -> list[Connector]:
    """Retourne les connecteurs activés selon la configuration courante."""
    connectors: list[Connector] = [
        AwinConnector(),        # no-op tant que les identifiants ne sont pas remplis
        DealabsRSSConnector(),  # no-op tant qu'aucun flux n'est configuré
        ScraperConnector(),     # no-op tant qu'ENABLE_SCRAPER n'est pas true
        SampleConnector(),      # données d'exemple pour démarrer hors ligne
    ]
    return [c for c in connectors if c.enabled]


__all__ = ["Connector", "get_active_connectors"]
