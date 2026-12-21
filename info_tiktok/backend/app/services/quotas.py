from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import EditorialError
from app.models import NewsEvent, Subscription, Video


def check_video_quota(db: Session, organization_id: int) -> None:
    # Serialize quota reservations on PostgreSQL until the video row is committed.
    subscription = db.scalar(
        select(Subscription)
        .where(Subscription.organization_id == organization_id)
        .with_for_update()
    )
    if subscription is None:
        raise EditorialError("Organization has no configured video subscription")
    month = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    count = (
        db.scalar(
            select(func.count())
            .select_from(Video)
            .join(NewsEvent)
            .where(
                NewsEvent.organization_id == organization_id, Video.created_at >= month
            )
        )
        or 0
    )
    if not subscription.active or count >= subscription.monthly_video_limit:
        raise EditorialError("Monthly video quota reached")
