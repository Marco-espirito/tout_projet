from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.provider import ai_provider
from app.audio.providers import tts_provider
from app.core.config import get_settings
from app.core.errors import EditorialError
from app.core.media_access import approved_media_url
from app.models import (
    AppSetting,
    Channel,
    MediaAsset,
    NewsEvent,
    Notification,
    Publication,
    Script,
    Video,
)
from app.publication.providers import InstagramPublisher, publisher
from app.repositories.required import required
from app.services.analysis import analyze_event, event_dossier
from app.services.channels import access_credentials
from app.services.clustering import cluster_event
from app.video.render import content_digest, render_video, safe_media, storage_root


def editorial_settings(db: Session, org_id: int | None) -> dict:
    row = db.get(AppSetting, (org_id, "editorial")) if org_id else None
    return row.value if row else {}


async def run_analysis(db: Session, event_id: int) -> NewsEvent:
    event = required(db, NewsEvent, event_id)
    if event is None:
        raise EditorialError("Event does not exist")
    if event.status == "merged":
        event = required(db, NewsEvent, event.merged_into_id)
    settings = editorial_settings(db, event.organization_id)
    provider = ai_provider()
    event = await cluster_event(db, event, provider, settings.get("semantic_threshold"))
    await analyze_event(db, event, provider, settings.get("prompts"), settings)
    db.commit()
    return event


async def run_render(db: Session, video_id: int) -> Video:
    video = required(db, Video, video_id)
    if video is None or video.status != "queued":
        raise EditorialError("Video is not queued")
    video.status = "rendering"
    db.commit()
    try:
        script = required(db, Script, video.script_id)
        event = required(db, NewsEvent, video.event_id)
        settings = editorial_settings(db, event.organization_id)
        directory = storage_root() / "videos" / str(video.id)
        directory.mkdir(parents=True, exist_ok=True)
        audio = await tts_provider(settings.get("tts_provider")).generate(
            script.full_script, directory / "voice.mp3"
        )
        dossier = event_dossier(db, event)
        sources = ", ".join(sorted({a["publisher"] for a in dossier["articles"]}))
        if get_settings().auto_visuals and not db.scalar(
            select(MediaAsset.id).where(
                MediaAsset.event_id == event.id,
                MediaAsset.type.in_(["image", "map", "flag", "screenshot", "video"]),
            )
        ):
            from app.services.visuals import collect_event_visuals

            await collect_event_visuals(db, event)
        assets = list(
            db.scalars(
                select(MediaAsset).where(
                    MediaAsset.event_id == event.id,
                    MediaAsset.type.in_(
                        ["image", "map", "flag", "screenshot", "video", "audio"]
                    ),
                )
            )
        )
        usable_assets = [a for a in assets if a.license and a.attribution]
        stills = [a for a in usable_assets if a.type not in ("video", "audio")][:2]
        archives = [a for a in usable_assets if a.type == "video"][:2]
        music = next((a for a in usable_assets if a.type == "audio"), None)
        usable_assets = stills + archives + ([music] if music else [])
        paths = [safe_media(asset.local_path) for asset in stills]
        if usable_assets:
            credits = "\n".join(
                " / ".join(
                    (asset.attribution, asset.license, asset.source_url or asset.source)
                )
                for asset in usable_assets
            )
            (directory / "credits.txt").write_text(credits, encoding="utf-8")
            # The publication caption remains part of the human-approved digest.
            updated_caption = (
                script.caption.split("\nVisuels : ")[0] + "\nVisuels : " + credits
            )
            if script.caption != updated_caption:
                # Preserve script versions used by already reviewed videos.
                fields = {
                    c.name: getattr(script, c.name)
                    for c in Script.__table__.columns
                    if c.name not in ("id", "created_at", "version")
                }
                from sqlalchemy import func

                version = (
                    db.scalar(
                        select(func.max(Script.version)).where(
                            Script.event_id == event.id
                        )
                    )
                    or 0
                ) + 1
                script = Script(**fields, version=version)
                script.caption = updated_caption
                db.add(script)
                db.flush()
                video.script_id = script.id
            sources += " · Visuels : " + "; ".join(
                f"{a.attribution[:80]} ({a.license})" for a in usable_assets
            )
        output, thumbnail, duration = render_video(
            script,
            audio,
            directory,
            sources,
            paths,
            safe_media(music.local_path) if music else None,
            [safe_media(asset.local_path) for asset in archives],
        )
        video.video_path = str(output.relative_to(storage_root()))
        video.thumbnail_path = str(thumbnail.relative_to(storage_root()))
        video.audio_path = str(audio.relative_to(storage_root()))
        video.duration = duration
        video.content_digest = content_digest(output, script)
        video.status = "ready"
        event.status = "video_ready"
        if event.organization_id:
            db.add(
                Notification(
                    organization_id=event.organization_id,
                    event_id=event.id,
                    message="Nouvelle vidéo prête à être vérifiée : " + script.title,
                )
            )
        db.commit()
    except Exception as exc:
        db.rollback()
        video = required(db, Video, video_id)
        video.status = "failed"
        video.error_code = type(exc).__name__
        db.commit()
        raise
    return video


def validate_approval(video: Video, script: Script) -> None:
    if video.status != "approved" or not video.approved_by or not video.video_path:
        raise EditorialError("Human approval is required before publication")
    if (
        content_digest(safe_media(video.video_path or ""), script)
        != video.approved_digest
    ):
        raise EditorialError(
            "Approved content has changed; regenerate and review again"
        )


async def run_publish(db: Session, publication_id: int) -> Publication:
    publication = db.scalar(
        select(Publication).where(Publication.id == publication_id).with_for_update()
    )
    if publication is None or publication.status != "queued":
        raise EditorialError("Publication is not queued")
    video = required(db, Video, publication.video_id)
    script = required(db, Script, video.script_id)
    channel = required(db, Channel, publication.channel_id)
    try:
        validate_approval(video, script)
        credentials = await access_credentials(db, channel)
        provider = publisher(channel.platform, credentials)
        if channel.platform == "instagram":
            publication.metadata_json = {
                **publication.metadata_json,
                "public_video_url": approved_media_url(video),
            }
    except Exception as exc:
        publication.status = "failed"
        publication.error_code = type(exc).__name__
        db.commit()
        raise
    publication.status = "sending"
    db.commit()

    assert publication is not None

    active_publication: Publication = publication

    def checkpoint(remote_id: str) -> None:
        active_publication.publication_id = remote_id
        active_publication.status = "processing"
        db.commit()

    try:
        result = await provider.publish(
            safe_media(video.video_path or ""),
            {
                **publication.metadata_json,
                "duration": video.duration,
                "title": script.title,
                "caption": script.caption + "\n" + " ".join(script.hashtags),
                "hashtags": script.hashtags,
            },
            checkpoint,
        )
        publication.status = result["status"]
        publication.publication_id = result["publication_id"]
        publication.url = result.get("url")
        if publication.status == "published":
            publication.published_at = datetime.now(UTC)
        db.commit()
    except Exception as exc:
        db.rollback()
        publication = required(db, Publication, publication_id)
        # Never automatically retry a potentially successful external mutation.
        publication.status = "unknown"
        publication.error_code = type(exc).__name__
        db.commit()
        raise
    return publication


async def sync_publication(db: Session, publication: Publication) -> Publication:
    if not publication.publication_id:
        raise EditorialError(
            "No remote identifier; reconcile with the platform before retrying"
        )
    channel = required(db, Channel, publication.channel_id)
    provider = publisher(
        channel.platform,
        await access_credentials(db, channel),
    )
    result = await provider.status(publication.publication_id)
    if isinstance(provider, InstagramPublisher) and result.get("ready_to_publish"):
        video = required(db, Video, publication.video_id)
        validate_approval(video, required(db, Script, video.script_id))
        result = await provider.finish(publication.publication_id)
        publication.publication_id = result["publication_id"]
    publication.status = result["status"]
    publication.error_code = result.get("error_code")
    publication.metadata_json = {**publication.metadata_json, **result}
    if publication.status == "published":
        publication.published_at = publication.published_at or datetime.now(UTC)
        event = required(
            db, NewsEvent, required(db, Video, publication.video_id).event_id
        )
        event.status = "published"
    db.commit()
    return publication
