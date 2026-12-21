"""Orchestration : lance les connecteurs, déduplique, met à jour la base."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlmodel import select

from .connectors import get_active_connectors
from .connectors.base import RawPromo
from .db import session_scope
from .models import PromoCode


def _upsert(session, raw: RawPromo) -> bool:
    """Insère ou met à jour un code promo. Retourne True si nouveau."""
    fp = PromoCode.make_fingerprint(raw.merchant, raw.code, raw.source_url, raw.title)
    existing = session.exec(select(PromoCode).where(PromoCode.fingerprint == fp)).first()

    if existing:
        existing.title = raw.title or existing.title
        existing.description = raw.description or existing.description
        existing.discount = raw.discount or existing.discount
        existing.valid_until = raw.valid_until or existing.valid_until
        existing.verified = existing.verified or raw.verified
        existing.temperature = raw.temperature if raw.temperature is not None else existing.temperature
        existing.updated_at = datetime.now(timezone.utc)
        session.add(existing)
        return False

    session.add(
        PromoCode(
            fingerprint=fp,
            merchant=raw.merchant,
            merchant_label=raw.merchant_label,
            title=raw.title,
            code=raw.code,
            description=raw.description,
            discount=raw.discount,
            source=raw.source,
            source_url=raw.source_url,
            valid_from=raw.valid_from,
            valid_until=raw.valid_until,
            verified=raw.verified,
            temperature=raw.temperature,
        )
    )
    return True


def run_ingestion() -> dict:
    """Collecte toutes les sources actives et met à jour la base."""
    connectors = get_active_connectors()
    stats = {"sources": [], "fetched": 0, "new": 0, "updated": 0, "errors": []}

    for connector in connectors:
        try:
            raws = connector.fetch()
        except Exception as exc:  # une source qui échoue ne bloque pas les autres
            stats["errors"].append(f"{connector.name}: {exc}")
            continue

        stats["sources"].append({"name": connector.name, "count": len(raws)})
        stats["fetched"] += len(raws)

        with session_scope() as session:
            for raw in raws:
                if _upsert(session, raw):
                    stats["new"] += 1
                else:
                    stats["updated"] += 1

    stats["ran_at"] = datetime.now(timezone.utc).isoformat()
    return stats
