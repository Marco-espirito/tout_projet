import httpx
import pytest

from app.core.errors import EditorialError, ProviderUnavailable
from app.publication.providers import TikTokPublisher


async def test_tiktok_chunks_merge_trailing_bytes(tmp_path, monkeypatch):
    video = tmp_path / "sparse-test.mp4"
    total = 65 * 1024 * 1024 + 123
    with video.open("wb") as stream:
        stream.truncate(total)
    chunks = []
    checkpoints = []

    async def request(method, url, **kwargs):
        if "creator_info" in url:
            return httpx.Response(
                200,
                json={
                    "error": {"code": "ok"},
                    "data": {
                        "privacy_level_options": ["SELF_ONLY"],
                        "max_video_post_duration_sec": 90,
                    },
                },
            )
        if "video/init" in url:
            assert kwargs["json"]["source_info"]["total_chunk_count"] == 4
            return httpx.Response(
                200,
                json={
                    "error": {"code": "ok"},
                    "data": {
                        "publish_id": "fixture",
                        "upload_url": "https://upload.us.tiktokapis.com/video/",
                    },
                },
            )
        assert checkpoints == ["fixture"]
        chunks.append((len(kwargs["content"]), kwargs["headers"]["Content-Range"]))
        return httpx.Response(201 if len(chunks) == 4 else 206)

    monkeypatch.setattr("app.publication.providers.provider_request", request)
    await TikTokPublisher({"access_token": "fixture"}).publish(
        video, {"caption": "Test", "privacy_level": "SELF_ONLY"}, checkpoints.append
    )
    assert sum(length for length, _ in chunks) == total
    assert chunks[-1] == (
        17 * 1024 * 1024 + 123,
        f"bytes {48*1024*1024}-{total-1}/{total}",
    )


async def test_tiktok_upload_persists_remote_id_before_transfer(tmp_path, monkeypatch):
    video = tmp_path / "test.mp4"
    video.write_bytes(b"test-fixture")
    calls = []
    checkpoints = []

    async def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        if "creator_info" in url:
            return httpx.Response(
                200,
                json={
                    "error": {"code": "ok"},
                    "data": {
                        "privacy_level_options": ["SELF_ONLY"],
                        "max_video_post_duration_sec": 90,
                    },
                },
            )
        if "video/init" in url:
            assert kwargs["retry_safe"] is False
            return httpx.Response(
                200,
                json={
                    "error": {"code": "ok"},
                    "data": {
                        "publish_id": "fixture-id",
                        "upload_url": "https://open-upload.tiktokapis.com/upload/",
                    },
                },
            )
        assert checkpoints == ["fixture-id"]
        assert kwargs["retry_safe"] is False
        assert kwargs["headers"]["Content-Range"] == "bytes 0-11/12"
        return httpx.Response(201)

    monkeypatch.setattr("app.publication.providers.provider_request", request)
    provider = TikTokPublisher({"access_token": "test-token"})
    result = await provider.publish(
        video,
        {"caption": "Test", "privacy_level": "SELF_ONLY", "duration": 30},
        checkpoints.append,
    )
    assert result["status"] == "processing" and len(calls) == 3


async def test_tiktok_checks_visibility_and_rejects_application_errors(
    monkeypatch, tmp_path
):
    async def request(method, url, **kwargs):
        return httpx.Response(
            200,
            json={
                "error": {"code": "ok"},
                "data": {
                    "privacy_level_options": ["SELF_ONLY"],
                    "max_video_post_duration_sec": 90,
                },
            },
        )

    monkeypatch.setattr("app.publication.providers.provider_request", request)
    provider = TikTokPublisher({"access_token": "test-token"})
    with pytest.raises(EditorialError, match="privacy"):
        await provider.publish(
            tmp_path / "unused",
            {"privacy_level": "PUBLIC_TO_EVERYONE"},
            lambda value: None,
        )

    async def rejected(method, url, **kwargs):
        return httpx.Response(200, json={"error": {"code": "scope_not_authorized"}})

    monkeypatch.setattr("app.publication.providers.provider_request", rejected)
    with pytest.raises(ProviderUnavailable, match="rejected"):
        await provider.creator()


async def test_tiktok_async_completion_and_missing_private_metrics(monkeypatch):
    async def request(method, url, **kwargs):
        return httpx.Response(
            200,
            json={
                "error": {"code": "ok"},
                "data": {
                    "status": "PUBLISH_COMPLETE",
                    "publicaly_available_post_id": [],
                },
            },
        )

    monkeypatch.setattr("app.publication.providers.provider_request", request)
    result = await TikTokPublisher({"access_token": "test"}).status("fixture")
    assert result["status"] == "published" and result["post_ids"] == []
