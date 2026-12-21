from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.errors import ProviderUnavailable
from app.models import Analytics, Channel, Publication
from app.publication.providers import TikTokPublisher, publisher
from app.repositories.required import required
from app.services.channels import access_credentials


async def refresh_publication_metrics(
    db: Session, publication: Publication
) -> Analytics:
    channel = required(db, Channel, publication.channel_id)
    provider = publisher(channel.platform, await access_credentials(db, channel))
    post_ids = publication.metadata_json.get("post_ids", [])
    if (
        publication.status != "published"
        or not isinstance(provider, TikTokPublisher)
        or not post_ids
    ):
        raise ProviderUnavailable(
            "Analytics unavailable for this platform or private post"
        )
    result = await provider.analytics(str(post_ids[0]))
    item = db.get(Analytics, publication.id) or Analytics(publication_id=publication.id)
    publication.url = result.pop("url", None) or publication.url
    for key, value in result.items():
        setattr(item, key, value)
    item.fetched_at = datetime.now(UTC)
    db.add(item)
    db.commit()
    return item
