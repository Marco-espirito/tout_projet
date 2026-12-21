import httpx
import pytest

from app.core.errors import EditorialError
from app.models import Channel, NewsEvent, Publication, Script, Subscription, Video
from app.publication.providers import TikTokPublisher, XPublisher
from app.services.jobs import run_publish
from app.services.quotas import check_video_quota


async def test_preflight_failure_records_failed_without_remote_request(db, monkeypatch):
    event = NewsEvent(title="Test fixture", organization_id=1)
    channel = Channel(organization_id=1, name="Test", platform="tiktok")
    db.add_all([event, channel])
    db.flush()
    script = Script(
        event_id=event.id,
        hook="Test",
        introduction="Test",
        body="Test",
        conclusion="Test",
        full_script="Test",
        hooks=[],
        scenes=[],
        title="Test",
        caption="Test",
        hashtags=[],
        duration_target=30,
        language="fr",
    )
    db.add(script)
    db.flush()
    video = Video(event_id=event.id, script_id=script.id, status="ready")
    db.add(video)
    db.flush()
    publication = Publication(
        video_id=video.id, channel_id=channel.id, platform="tiktok"
    )
    db.add(publication)
    db.commit()
    with pytest.raises(EditorialError, match="Human approval"):
        await run_publish(db, publication.id)
    assert publication.status == "failed" and publication.publication_id is None


def test_quota_and_country_settings_reject_invalid_values(db, client):
    subscription = db.get(Subscription, 1)
    subscription.monthly_video_limit = 0
    db.commit()
    with pytest.raises(EditorialError, match="quota"):
        check_video_quota(db, 1)
    assert client.put("/api/settings", json={"countries": ["ZZ"]}).status_code == 422
    assert (
        client.put("/api/settings", json={"categories": ["fake_category"]}).status_code
        == 422
    )
    assert (
        client.patch(
            "/api/users/1", json={"active": False, "role": "admin"}
        ).status_code
        == 422
    )


async def test_caption_is_never_silently_truncated(tmp_path, monkeypatch):
    async def creator(self):
        return {
            "privacy_level_options": ["SELF_ONLY"],
            "max_video_post_duration_sec": 90,
        }

    monkeypatch.setattr(TikTokPublisher, "creator", creator)
    with pytest.raises(EditorialError, match="2200"):
        await TikTokPublisher({"access_token": "fixture"}).publish(
            tmp_path / "unused",
            {"caption": "x" * 2201, "privacy_level": "SELF_ONLY"},
            lambda value: None,
        )


async def test_x_chunked_upload_and_checkpoint_before_transfer(tmp_path, monkeypatch):
    video = tmp_path / "fixture.mp4"
    video.write_bytes(b"test-fixture")
    checkpoints = []
    calls = []

    async def request(method, url, **kwargs):
        calls.append(url)
        if url.endswith("/initialize"):
            assert kwargs["json"]["total_bytes"] == 12
            return httpx.Response(200, json={"data": {"id": "media-fixture"}})
        assert checkpoints[0] == "media:media-fixture"
        if url.endswith("/append"):
            assert kwargs["data"]["segment_index"] == "0"
            assert kwargs["files"]["media"][1] == b"test-fixture"
            return httpx.Response(204)
        if url.endswith("/finalize"):
            return httpx.Response(
                200, json={"data": {"processing_info": {"state": "succeeded"}}}
            )
        assert url.endswith("/tweets") and kwargs["json"]["media"]["media_ids"] == [
            "media-fixture"
        ]
        return httpx.Response(201, json={"data": {"id": "post-fixture"}})

    monkeypatch.setattr("app.publication.providers.provider_request", request)
    result = await XPublisher({"access_token": "fixture"}).publish(
        video, {"caption": "Test"}, checkpoints.append
    )
    assert (
        result["status"] == "published"
        and checkpoints[-1] == "post-fixture"
        and len(calls) == 4
    )
