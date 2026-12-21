from collections import defaultdict
from statistics import median
from zoneinfo import ZoneInfo


def performance_breakdown(records: list[dict], minimum_samples: int = 3) -> dict:
    output = {}
    for dimension in ("hook", "duration", "category", "hour"):
        groups = defaultdict(list)
        for record in records:
            key = record.get(dimension)
            if dimension == "hour":
                timestamp = record.get("published_at")
                key = (
                    timestamp.astimezone(ZoneInfo("Europe/Paris")).hour
                    if timestamp and timestamp.tzinfo
                    else None
                )
            if key is not None and record.get("views") is not None:
                groups[str(key)].append(record["views"])
        output[dimension] = sorted(
            [
                {
                    "value": key,
                    "samples": len(values),
                    "median_views": (
                        median(values) if len(values) >= minimum_samples else None
                    ),
                }
                for key, values in groups.items()
            ],
            key=lambda item: item["median_views"] or 0,
            reverse=True,
        )
    return output
