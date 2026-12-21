import logging
from urllib.parse import urlparse
from uuid import uuid4

import pycountry
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.http import provider_request
from app.models import MediaAsset, NewsEvent
from app.services.cleaning import clean_article
from app.services.media import approved_download
from app.video.render import storage_root


def visual_search_queries(event: NewsEvent) -> list[str]:
    classification = (event.analysis or {}).get("classification", {})
    places = [
        entity["name"]
        for entity in classification.get("entities", [])
        if entity.get("type") == "city" and entity.get("name")
    ]
    # Keep the specific subject when it is stated in the evidence title.
    subject = " prison" if "prison" in event.title.lower() else ""
    queries = [place + subject for place in places[:2]]
    if places and subject:
        queries.append(places[0])
    country = pycountry.countries.get(alpha_2=event.country) if event.country else None
    if country and not queries:
        queries.append(country.name)
    return list(dict.fromkeys(queries or [event.title]))[:3]


async def collect_event_visuals(db: Session, event: NewsEvent) -> list[MediaAsset]:
    assets = []
    for query in visual_search_queries(event):
        assets.extend(await collect_licensed_visuals(db, event.id, query))
        if assets:
            break
    return assets


async def collect_licensed_visuals(
    db: Session, event_id: int, query: str
) -> list[MediaAsset]:
    response = await provider_request(
        "GET",
        "https://commons.wikimedia.org/w/api.php",
        params={
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": query,
            "gsrnamespace": 6,
            "gsrlimit": 5,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
        },
        headers={"User-Agent": "GeoFlashAI/1.0 (licensed image collection)"},
    )
    assets = []
    known_urls = set(
        db.scalars(select(MediaAsset.source_url).where(MediaAsset.event_id == event_id))
    )
    for page in response.json().get("query", {}).get("pages", {}).values():
        info = page.get("imageinfo", [{}])[0]
        metadata = info.get("extmetadata", {})
        license_name = clean_article(
            metadata.get("LicenseShortName", {}).get("value", "")
        )
        if not (
            license_name in ("CC0", "Public domain")
            or license_name.startswith(("CC BY ", "CC BY-SA "))
        ):
            continue
        url = info.get("url", "")
        source_url = info.get("descriptionurl", url)
        if source_url in known_urls:
            continue
        if not urlparse(url).path.lower().endswith((".jpg", ".jpeg", ".png")):
            continue
        attribution = clean_article(metadata.get("Artist", {}).get("value", ""))
        if not attribution:
            continue
        target = storage_root() / "images" / (uuid4().hex + ".jpg")
        try:
            await approved_download(url, target, ["upload.wikimedia.org"])
        except Exception as exc:
            logging.getLogger(__name__).warning(
                "licensed_visual_download_failed",
                extra={"event_id": event_id, "error_type": type(exc).__name__},
            )
            continue
        asset = MediaAsset(
            event_id=event_id,
            type="image",
            source="Wikimedia Commons",
            source_url=source_url,
            local_path=str(target.relative_to(storage_root())),
            license=license_name,
            attribution=attribution,
        )
        db.add(asset)
        assets.append(asset)
        known_urls.add(source_url)
        if len(assets) >= 2:
            break
    db.flush()
    return assets
