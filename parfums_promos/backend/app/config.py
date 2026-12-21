"""Chargement de la configuration depuis l'environnement (.env)."""
from __future__ import annotations

import os
from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _list(name: str) -> list[str]:
    raw = os.getenv(name, "")
    return [item.strip() for item in raw.split(",") if item.strip()]


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./promos.db")
API_HOST = os.getenv("API_HOST", "127.0.0.1")
API_PORT = int(os.getenv("API_PORT", "8020"))
CORS_ORIGINS = _list("CORS_ORIGINS") or ["http://localhost:5175"]

REFRESH_INTERVAL_MINUTES = int(os.getenv("REFRESH_INTERVAL_MINUTES", "180"))

AWIN_API_TOKEN = os.getenv("AWIN_API_TOKEN", "")
AWIN_PUBLISHER_ID = os.getenv("AWIN_PUBLISHER_ID", "")

DEALABS_RSS_FEEDS = _list("DEALABS_RSS_FEEDS")

ENABLE_SCRAPER = _bool("ENABLE_SCRAPER", False)

# Marchands suivis. La clé sert d'identifiant interne ; les alias servent à
# reconnaître le marchand dans un titre/URL (RSS, deals, etc.).
MERCHANTS: dict[str, dict] = {
    "notino": {"label": "Notino", "aliases": ["notino"], "domain": "notino.fr"},
    "nocibe": {"label": "Nocibé", "aliases": ["nocibe", "nocibé"], "domain": "nocibe.fr"},
    "primor": {"label": "Primor", "aliases": ["primor"], "domain": "primor.eu"},
    "sephora": {"label": "Sephora", "aliases": ["sephora"], "domain": "sephora.fr"},
    "marionnaud": {"label": "Marionnaud", "aliases": ["marionnaud"], "domain": "marionnaud.fr"},
}
