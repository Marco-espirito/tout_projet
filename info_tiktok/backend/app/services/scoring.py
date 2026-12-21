from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass
class SourceSignal:
    group: str
    reliability: int | None
    official: bool = False


def independent_sources(signals: list[SourceSignal]) -> list[SourceSignal]:
    grouped: dict[str, SourceSignal] = {}
    for signal in signals:
        if signal.group not in grouped or (signal.reliability or 0) > (
            grouped[signal.group].reliability or 0
        ):
            grouped[signal.group] = signal
    return list(grouped.values())


def calculate_confidence_score(
    signals: list[SourceSignal], confirmed: int, disputed: int
) -> int:
    unique = independent_sources(signals)
    if not unique or not confirmed:
        return 0
    quality = sum(item.reliability or 0 for item in unique) / len(unique)
    concordance = confirmed / max(1, confirmed + disputed)
    # Unrated publishers contribute no assumed reliability.
    score = (
        quality * 0.55
        + min(len(unique), 5) * 8
        + concordance * 5
        + (5 if any(item.official for item in unique) else 0)
    )
    return min(100, max(0, round(score * concordance)))


def calculate_importance_score(
    signals: list[SourceSignal], impact: int, published_at: datetime | None
) -> int:
    unique = independent_sources(signals)
    recency = 0.0
    if published_at:
        published_at = (
            published_at.replace(tzinfo=UTC)
            if published_at.tzinfo is None
            else published_at
        )
        hours = max(0, (datetime.now(UTC) - published_at).total_seconds() / 3600)
        recency = max(0, 15 - hours / 2)
    quality = sum(item.reliability or 0 for item in unique) / max(1, len(unique))
    return min(
        100,
        max(0, round(min(len(unique), 5) * 5 + quality * 0.2 + impact * 0.4 + recency)),
    )
