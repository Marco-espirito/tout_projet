from datetime import UTC, datetime
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.provider import ai_configured, ai_provider
from app.api.auth import DB, ActiveUser, Admin
from app.core.errors import EditorialError, ProviderUnavailable
from app.core.media_access import validate_media_ticket
from app.core.security import encrypt_credentials, password_hasher
from app.models import (
    Analytics,
    AppSetting,
    Article,
    Channel,
    Entity,
    EventEntity,
    MediaAsset,
    NewsEvent,
    Notification,
    Publication,
    Script,
    Source,
    Subscription,
    User,
    Video,
)
from app.publication.providers import TikTokPublisher, publisher
from app.repositories.required import required
from app.schemas.platform import (
    AssetRequest,
    ChannelCreate,
    ChannelCredentials,
    EditorialSettings,
    GenerateRequest,
    MapRequest,
    PublishRequest,
    ScriptEdit,
    SourceCreate,
    SourcePatch,
    SubscriptionEdit,
    UserCreate,
    UserPatch,
    VideoRequest,
)
from app.services.channels import access_credentials
from app.services.jobs import editorial_settings, sync_publication, validate_approval
from app.services.media import approved_download
from app.services.performance import performance_breakdown
from app.services.quotas import check_video_quota
from app.services.scripts import generate_script
from app.video.maps import render_map
from app.video.render import content_digest, safe_media, storage_root

router = APIRouter()


@router.post("/events/{event_id}/visuals", status_code=201)
async def licensed_visuals(event_id: int, db: DB, user: ActiveUser):
    event = owned_event(db, event_id, user)
    from app.services.visuals import collect_licensed_visuals

    assets = await collect_licensed_visuals(db, event_id, event.title)
    db.commit()
    return [row(asset) for asset in assets]


def row(model) -> dict:
    hidden = {"password_hash", "encrypted_credentials", "embedding"}
    return {
        column.name: getattr(model, column.name)
        for column in model.__table__.columns
        if column.name not in hidden
    }


def owned_event(db: Session, event_id: int, user: User) -> NewsEvent:
    event = db.get(NewsEvent, event_id)
    if not event or event.organization_id != user.organization_id:
        raise HTTPException(404, "Event not found")
    return event


def owned_video(db: Session, video_id: int, user: User) -> Video:
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(404, "Video not found")
    owned_event(db, video.event_id, user)
    return video


def queue(task, *args):
    try:
        return task.delay(*args).id
    except Exception:
        raise ProviderUnavailable("Task broker unavailable") from None


@router.get("/dashboard")
def dashboard(db: DB, user: ActiveUser):
    org = user.organization_id
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        "news_today": db.scalar(
            select(func.count())
            .select_from(Article)
            .where(Article.organization_id == org, Article.collected_at >= today)
        ),
        "active_events": db.scalar(
            select(func.count())
            .select_from(NewsEvent)
            .where(
                NewsEvent.organization_id == org,
                NewsEvent.status.not_in(["rejected", "merged", "published"]),
            )
        ),
        "breaking": db.scalar(
            select(func.count())
            .select_from(NewsEvent)
            .where(NewsEvent.organization_id == org, NewsEvent.breaking.is_(True))
        ),
        "videos": db.scalar(
            select(func.count())
            .select_from(Video)
            .join(NewsEvent)
            .where(NewsEvent.organization_id == org)
        ),
        "published": db.scalar(
            select(func.count())
            .select_from(Publication)
            .join(Video)
            .join(NewsEvent)
            .where(NewsEvent.organization_id == org, Publication.status == "published")
        ),
    }


@router.post("/sources", status_code=201)
def create_source(payload: SourceCreate, db: DB, user: Admin):
    source = Source(
        **payload.model_dump(mode="json"), organization_id=user.organization_id
    )
    db.add(source)
    db.commit()
    return row(source)


@router.patch("/sources/{source_id}")
def update_source(source_id: int, payload: SourcePatch, db: DB, user: Admin):
    source = db.get(Source, source_id)
    if not source or source.organization_id != user.organization_id:
        raise HTTPException(404, "Source not found")
    for key, value in payload.model_dump(mode="json", exclude_unset=True).items():
        if value is None and key == "active":
            raise HTTPException(422, "active cannot be null")
        setattr(source, key, value)
    db.commit()
    return row(source)


@router.post("/collect", status_code=202)
def trigger_collection(user: Admin):
    from app.workers.tasks import collect_news_task

    return {"task_id": queue(collect_news_task, user.organization_id)}


@router.post("/events/{event_id}/analyze", status_code=202)
def request_analysis(event_id: int, db: DB, user: ActiveUser):
    owned_event(db, event_id, user)
    if not ai_configured():
        raise ProviderUnavailable("The selected AI provider is not configured")
    from app.workers.pipeline import analyze_task

    return {"task_id": queue(analyze_task, event_id)}


@router.post("/events/{event_id}/generate-script", status_code=201)
async def request_script(
    event_id: int, payload: GenerateRequest, db: DB, user: ActiveUser
):
    event = owned_event(db, event_id, user)
    script = await generate_script(
        db,
        event,
        payload.duration,
        payload.language,
        ai_provider(),
        editorial_settings(db, user.organization_id).get("prompts"),
    )
    db.commit()
    return row(script)


@router.get("/events/{event_id}/scripts")
def scripts(event_id: int, db: DB, user: ActiveUser):
    owned_event(db, event_id, user)
    return [
        row(script)
        for script in db.scalars(
            select(Script).where(Script.event_id == event_id).order_by(Script.id.desc())
        )
    ]


@router.patch("/scripts/{script_id}", status_code=201)
def edit_script(script_id: int, payload: ScriptEdit, db: DB, user: ActiveUser):
    original = db.get(Script, script_id)
    if not original:
        raise HTTPException(404, "Script not found")
    owned_event(db, original.event_id, user)
    values = row(original)
    for key in ("id", "created_at"):
        values.pop(key)
    values.update(payload.model_dump())
    values["version"] = (
        db.scalar(
            select(func.max(Script.version)).where(Script.event_id == original.event_id)
        )
        or 0
    ) + 1
    values["hooks"] = [payload.hook, *original.hooks[1:]]
    edited = Script(**values)
    db.add(edited)
    db.commit()
    # Existing videos keep their immutable script snapshot and approval.
    return row(edited)


@router.post("/events/{event_id}/generate-video", status_code=202)
async def request_video(event_id: int, payload: VideoRequest, db: DB, user: ActiveUser):
    event = owned_event(db, event_id, user)
    check_video_quota(db, user.organization_id)
    script = (
        db.get(Script, payload.script_id)
        if payload.script_id
        else await generate_script(
            db,
            event,
            payload.duration,
            payload.language,
            ai_provider(),
            editorial_settings(db, user.organization_id).get("prompts"),
        )
    )
    if not script or script.event_id != event_id:
        raise HTTPException(422, "Script does not belong to this event")
    video = Video(event_id=event_id, script_id=script.id)
    db.add(video)
    db.commit()
    from app.workers.pipeline import render_task

    try:
        task_id = queue(render_task, video.id)
    except ProviderUnavailable:
        video.status = "failed"
        video.error_code = "BrokerUnavailable"
        db.commit()
        raise
    return {"video": row(video), "task_id": task_id}


@router.get("/videos")
def videos(
    db: DB,
    user: ActiveUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    query = (
        select(Video)
        .join(NewsEvent)
        .where(NewsEvent.organization_id == user.organization_id)
    )
    return {
        "items": [
            row(v)
            for v in db.scalars(
                query.order_by(Video.id.desc()).limit(limit).offset(offset)
            )
        ],
        "total": db.scalar(select(func.count()).select_from(query.subquery())),
        "limit": limit,
        "offset": offset,
    }


@router.get("/videos/{video_id}")
def video_detail(video_id: int, db: DB, user: ActiveUser):
    video = owned_video(db, video_id, user)
    return {
        **row(video),
        "script": row(required(db, Script, video.script_id)),
        "event": row(owned_event(db, video.event_id, user)),
    }


@router.get("/videos/{video_id}/file")
def video_file(video_id: int, db: DB, user: ActiveUser, kind: str = "video"):
    video = owned_video(db, video_id, user)
    path = {
        "video": video.video_path,
        "thumbnail": video.thumbnail_path,
        "audio": video.audio_path,
    }.get(kind)
    if not path or not safe_media(path).is_file():
        raise HTTPException(404, "Media unavailable")
    return FileResponse(safe_media(path))


@router.get("/videos/{video_id}/share")
def shared_approved_video(video_id: int, ticket: str, db: DB):
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(404, "Video not found")
    validate_media_ticket(video, ticket)
    validate_approval(video, required(db, Script, video.script_id))
    return FileResponse(
        safe_media(video.video_path or ""),
        media_type="video/mp4",
        headers={"Cache-Control": "private, no-store"},
    )


@router.post("/videos/{video_id}/approve")
def approve(video_id: int, db: DB, user: ActiveUser):
    video = owned_video(db, video_id, user)
    if video.status != "ready" or not video.video_path:
        raise EditorialError("Only a ready video can be approved")
    video.approved_digest = content_digest(
        safe_media(video.video_path), required(db, Script, video.script_id)
    )
    video.approved_by = user.id
    video.approved_at = datetime.now(UTC)
    video.status = "approved"
    db.commit()
    return row(video)


@router.post("/videos/{video_id}/reject")
def reject(video_id: int, db: DB, user: ActiveUser):
    video = owned_video(db, video_id, user)
    if db.scalar(
        select(Publication.id).where(
            Publication.video_id == video.id,
            Publication.status.in_(["sending", "processing", "unknown"]),
        )
    ):
        raise EditorialError("Reconcile the in-progress publication before rejecting")
    video.status = "rejected"
    video.approved_by = None
    video.approved_digest = None
    db.commit()
    return row(video)


@router.post("/videos/{video_id}/publish", status_code=202)
def publish_video(video_id: int, payload: PublishRequest, db: DB, user: ActiveUser):
    video = owned_video(db, video_id, user)
    validate_approval(video, required(db, Script, video.script_id))
    channel = db.get(Channel, payload.channel_id)
    if (
        not channel
        or channel.organization_id != user.organization_id
        or not channel.encrypted_credentials
    ):
        raise EditorialError("Connect a channel first")
    # Lock the video to serialize concurrent publish requests in PostgreSQL.
    db.scalar(select(Video).where(Video.id == video.id).with_for_update())
    if db.scalar(
        select(Publication.id).where(
            Publication.video_id == video.id,
            Publication.channel_id == channel.id,
            Publication.status != "failed",
        )
    ):
        raise HTTPException(409, "Publication already exists; synchronize its status")
    publication = Publication(
        video_id=video.id,
        channel_id=channel.id,
        platform=channel.platform,
        metadata_json=payload.model_dump(mode="json"),
    )
    db.add(publication)
    db.commit()
    from app.workers.pipeline import publish_task

    try:
        task_id = queue(publish_task, publication.id)
    except ProviderUnavailable:
        publication.status = "failed"
        publication.error_code = "BrokerUnavailable"
        db.commit()
        raise
    return {"publication": row(publication), "task_id": task_id}


@router.get("/publications")
def publications(db: DB, user: ActiveUser):
    query = (
        select(Publication)
        .join(Video)
        .join(NewsEvent)
        .where(NewsEvent.organization_id == user.organization_id)
        .order_by(Publication.id.desc())
        .limit(100)
    )
    return [row(publication) for publication in db.scalars(query)]


@router.post("/publications/{publication_id}/sync")
async def sync(publication_id: int, db: DB, user: ActiveUser):
    publication = db.get(Publication, publication_id)
    if not publication:
        raise HTTPException(404, "Publication not found")
    owned_video(db, publication.video_id, user)
    return row(await sync_publication(db, publication))


@router.get("/video/{video_id}/analytics")
@router.get("/videos/{video_id}/analytics")
def video_analytics(video_id: int, db: DB, user: ActiveUser):
    owned_video(db, video_id, user)
    return [
        row(item)
        for item in db.scalars(
            select(Analytics).join(Publication).where(Publication.video_id == video_id)
        )
    ]


@router.post("/publications/{publication_id}/analytics")
async def refresh_analytics(publication_id: int, db: DB, user: ActiveUser):
    publication = db.get(Publication, publication_id)
    if not publication:
        raise HTTPException(404, "Publication not found")
    owned_video(db, publication.video_id, user)
    from app.services.metrics import refresh_publication_metrics

    return row(await refresh_publication_metrics(db, publication))


@router.get("/analytics")
def analytics(db: DB, user: ActiveUser):
    rows = db.execute(
        select(Analytics, Script, NewsEvent, Publication)
        .join(Publication, Publication.id == Analytics.publication_id)
        .join(Video, Video.id == Publication.video_id)
        .join(Script, Script.id == Video.script_id)
        .join(NewsEvent, NewsEvent.id == Video.event_id)
        .where(NewsEvent.organization_id == user.organization_id)
    ).all()
    records = [
        {
            **row(metric),
            "hook": script.hook,
            "duration": script.duration_target,
            "category": event.category,
            "published_at": publication.published_at,
        }
        for metric, script, event, publication in rows
    ]
    return {
        "records": records,
        "breakdown": performance_breakdown(records),
        "samples": len(records),
        "note": "Observed results only; no causal ranking without sufficient samples.",
    }


@router.get("/settings")
def settings(db: DB, user: Admin):
    from app.core.config import get_settings

    config = get_settings()
    return {
        "editorial": editorial_settings(db, user.organization_id),
        "providers": {
            "openai_configured": bool(config.openai_api_key),
            "gemini_configured": bool(config.gemini_api_key),
            "ai_provider": config.ai_provider,
            "ai_configured": ai_configured(),
            "tts_provider": config.tts_provider,
            "tiktok_configured": bool(
                config.tiktok_client_id and config.tiktok_client_secret
            ),
            "media_whitelist": config.allowed_media_hosts,
        },
    }


@router.put("/settings")
def update_settings(payload: EditorialSettings, db: DB, user: Admin):
    if payload.confidence_uncertain >= payload.confidence_verified:
        raise HTTPException(422, "Uncertain threshold must be below verified threshold")
    allowed = {
        "classify_news",
        "summarize_event",
        "fact_check_event",
        "generate_tiktok_script",
        "generate_visual_plan",
    }
    if set(payload.prompts) - allowed:
        raise HTTPException(422, "Unknown prompt name")
    item = db.get(AppSetting, (user.organization_id, "editorial")) or AppSetting(
        organization_id=user.organization_id, key="editorial"
    )
    item.value = payload.model_dump()
    db.add(item)
    db.commit()
    return item.value


@router.get("/channels")
def channels(db: DB, user: ActiveUser):
    return [
        {**row(channel), "connected": bool(channel.encrypted_credentials)}
        for channel in db.scalars(
            select(Channel).where(Channel.organization_id == user.organization_id)
        )
    ]


@router.post("/channels", status_code=201)
def create_channel(payload: ChannelCreate, db: DB, user: Admin):
    channel = Channel(**payload.model_dump(), organization_id=user.organization_id)
    db.add(channel)
    db.commit()
    return row(channel)


@router.put("/channels/{channel_id}/credentials")
def channel_credentials(
    channel_id: int, payload: ChannelCredentials, db: DB, user: Admin
):
    channel = db.get(Channel, channel_id)
    if not channel or channel.organization_id != user.organization_id:
        raise HTTPException(404, "Channel not found")
    channel.encrypted_credentials = encrypt_credentials(
        payload.model_dump_json(exclude_none=True)
    )
    channel.account_id = payload.account_id
    db.commit()
    return {"connected": True}


@router.get("/channels/{channel_id}/creator")
async def creator(channel_id: int, db: DB, user: ActiveUser):
    channel = db.get(Channel, channel_id)
    if (
        not channel
        or channel.organization_id != user.organization_id
        or not channel.encrypted_credentials
    ):
        raise HTTPException(404, "Connected channel not found")
    provider = publisher(
        channel.platform,
        await access_credentials(db, channel),
    )
    if not isinstance(provider, TikTokPublisher):
        return {
            "privacy_level_options": (
                ["private", "unlisted", "public"]
                if channel.platform == "youtube"
                else ["PUBLIC"]
            )
        }
    return await provider.creator()


@router.get("/notifications")
def notifications(db: DB, user: ActiveUser):
    return [
        row(item)
        for item in db.scalars(
            select(Notification)
            .where(Notification.organization_id == user.organization_id)
            .order_by(Notification.id.desc())
            .limit(100)
        )
    ]


@router.post("/notifications/{notification_id}/read")
def read_notification(notification_id: int, db: DB, user: ActiveUser):
    item = db.get(Notification, notification_id)
    if not item or item.organization_id != user.organization_id:
        raise HTTPException(404, "Notification not found")
    item.read = True
    db.commit()
    return row(item)


@router.get("/events/{event_id}/entities")
def entities(event_id: int, db: DB, user: ActiveUser):
    owned_event(db, event_id, user)
    return [
        row(entity)
        for entity in db.scalars(
            select(Entity).join(EventEntity).where(EventEntity.event_id == event_id)
        )
    ]


@router.get("/events/{event_id}/assets")
def assets(event_id: int, db: DB, user: ActiveUser):
    owned_event(db, event_id, user)
    return [
        row(asset)
        for asset in db.scalars(
            select(MediaAsset).where(MediaAsset.event_id == event_id)
        )
    ]


@router.post("/events/{event_id}/assets", status_code=201)
async def download_asset(event_id: int, payload: AssetRequest, db: DB, user: Admin):
    owned_event(db, event_id, user)
    target = storage_root() / "images" / f"{uuid4().hex}.asset"
    await approved_download(str(payload.url), target)
    if payload.type not in ("video", "audio"):
        from PIL import Image

        try:
            with Image.open(target) as image:
                image.verify()
        except Exception:
            target.unlink(missing_ok=True)
            raise EditorialError("Downloaded asset is not a valid image") from None
    asset = MediaAsset(
        event_id=event_id,
        type=payload.type,
        source="licensed-source",
        source_url=str(payload.url),
        local_path=str(target.relative_to(storage_root())),
        license=payload.license,
        attribution=payload.attribution,
    )
    db.add(asset)
    db.commit()
    return row(asset)


@router.post("/events/{event_id}/map", status_code=201)
def create_map(event_id: int, payload: MapRequest, db: DB, user: ActiveUser):
    owned_event(db, event_id, user)
    target = storage_root() / "images" / f"{uuid4().hex}.png"
    render_map(payload.countries, storage_root() / "maps" / "world.geojson", target)
    asset = MediaAsset(
        event_id=event_id,
        type="map",
        source="Natural Earth",
        source_url="https://www.naturalearthdata.com/",
        local_path=str(target.relative_to(storage_root())),
        license="public-domain",
        attribution="Natural Earth · frontières indicatives",
    )
    db.add(asset)
    db.commit()
    return row(asset)


@router.get("/users")
def users(db: DB, user: Admin):
    return [
        row(item)
        for item in db.scalars(
            select(User).where(User.organization_id == user.organization_id)
        )
    ]


@router.post("/users", status_code=201)
def create_user(payload: UserCreate, db: DB, user: Admin):
    item = User(
        email=payload.email.casefold(),
        password_hash=password_hasher.hash(payload.password),
        role=payload.role,
        organization_id=user.organization_id,
    )
    db.add(item)
    db.commit()
    return row(item)


@router.get("/subscription")
def subscription(db: DB, user: ActiveUser):
    item = db.get(Subscription, user.organization_id)
    return row(item) if item else {"plan": "unconfigured"}


@router.patch("/users/{user_id}")
def update_user(user_id: int, payload: UserPatch, db: DB, user: Admin):
    item = db.get(User, user_id)
    if not item or item.organization_id != user.organization_id:
        raise HTTPException(404, "User not found")
    if user_id == user.id and (not payload.active or payload.role != "admin"):
        raise EditorialError("Use another administrator to change your own access")
    item.active = payload.active
    item.role = payload.role
    db.commit()
    return row(item)


@router.put("/subscription")
def configure_subscription(payload: SubscriptionEdit, db: DB, user: Admin):
    item = db.get(Subscription, user.organization_id) or Subscription(
        organization_id=user.organization_id
    )
    for key, value in payload.model_dump().items():
        setattr(item, key, value)
    db.add(item)
    db.commit()
    return row(item)
