from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.errors import EditorialError
from app.core.media_access import approved_media_url
from app.core.security import current_user, token_for
from app.main import app
from app.models import NewsEvent, Organization, Script, User, Video
from app.repositories.articles import store_article
from app.scrapers.base import CollectedArticle
from app.services.jobs import validate_approval
from app.video.render import safe_media
from app.video.subtitles import generate_srt


def make_video(db, source, tmp_path, monkeypatch):
    monkeypatch.setenv("MEDIA_STORAGE_PATH", str(tmp_path))
    get_settings.cache_clear()
    store_article(
        db,
        source.id,
        CollectedArticle.model_validate(
            {"title": "Test", "url": "https://example.org/test"}
        ),
    )
    db.flush()
    event = db.scalar(select(NewsEvent))
    script = Script(
        event_id=event.id,
        hook="Test",
        hooks=["Test", "B", "C"],
        introduction="Test",
        body="Test",
        conclusion="Test",
        full_script="Test",
        scenes=[],
        title="Test",
        caption="Test",
        hashtags=[],
        duration_target=30,
        language="fr",
    )
    db.add(script)
    db.flush()
    # Test bytes only; never presented as a generated MP4.
    (tmp_path / "test.mp4").write_bytes(b"test-fixture")
    video = Video(
        event_id=event.id, script_id=script.id, video_path="test.mp4", status="ready"
    )
    db.add(video)
    db.commit()
    return video, script


def test_shared_video_is_bound_to_approval_and_media_only_ticket(
    client, db, source, tmp_path, monkeypatch
):
    monkeypatch.setenv("JWT_SECRET", "fixture-secret-" * 4)
    monkeypatch.setenv("PUBLIC_MEDIA_URL", "https://media.example.org/api")
    video, script = make_video(db, source, tmp_path, monkeypatch)
    client.post(f"/api/videos/{video.id}/approve")
    db.refresh(video)
    ticket = approved_media_url(video).split("ticket=")[1]
    response = client.get(f"/api/videos/{video.id}/share", params={"ticket": ticket})
    assert response.status_code == 200 and response.content == b"test-fixture"
    assert (
        client.get(
            f"/api/videos/{video.id}/share",
            params={"ticket": token_for(db.get(User, 1))},
        ).status_code
        == 401
    )
    (tmp_path / "test.mp4").write_bytes(b"changed")
    assert (
        client.get(
            f"/api/videos/{video.id}/share", params={"ticket": ticket}
        ).status_code
        == 422
    )
    get_settings.cache_clear()


def test_jwt_auth_and_expired_session(client, db, monkeypatch):
    app.dependency_overrides.pop(current_user)
    monkeypatch.setenv("JWT_SECRET", "test-secret-" * 5)
    get_settings.cache_clear()
    assert client.get("/api/events").status_code == 401
    token = token_for(db.get(User, 1))
    assert (
        client.get(
            "/api/events", headers={"Authorization": "Bearer " + token}
        ).status_code
        == 200
    )
    expired = jwt.encode(
        {
            "sub": "1",
            "iat": datetime.now(UTC) - timedelta(hours=2),
            "exp": datetime.now(UTC) - timedelta(hours=1),
            "iss": "geoflash",
            "aud": "geoflash-dashboard",
        },
        get_settings().jwt_secret,
        algorithm="HS256",
    )
    assert (
        client.get(
            "/api/events", headers={"Authorization": "Bearer " + expired}
        ).status_code
        == 401
    )
    get_settings.cache_clear()


def test_cross_tenant_access_and_admin_guard(client, db):
    db.add(Organization(id=2, name="Other"))
    db.flush()
    event = NewsEvent(title="Private", organization_id=2)
    db.add(event)
    db.commit()
    assert client.get(f"/api/events/{event.id}").status_code == 404
    assert client.get("/api/events").json()["total"] == 0
    db.get(User, 1).role = "editor"
    db.commit()
    assert (
        client.post(
            "/api/sources", json={"name": "No", "url": "https://example.org"}
        ).status_code
        == 403
    )


def test_exact_human_approval_and_edit_snapshot(
    client, db, source, tmp_path, monkeypatch
):
    video, script = make_video(db, source, tmp_path, monkeypatch)
    with pytest.raises(EditorialError, match="Human approval"):
        validate_approval(video, script)
    assert client.post(f"/api/videos/{video.id}/approve").status_code == 200
    db.refresh(video)
    validate_approval(video, script)
    response = client.patch(
        f"/api/scripts/{script.id}",
        json={
            "hook": "New",
            "full_script": "New text",
            "title": "New title",
            "caption": "New caption",
            "hashtags": ["#news"],
        },
    )
    assert response.status_code == 201 and response.json()["id"] != script.id
    db.refresh(video)
    db.refresh(script)
    assert video.script_id == script.id and script.full_script == "Test"
    script.caption = "Tampered"
    with pytest.raises(EditorialError, match="changed"):
        validate_approval(video, script)
    script.caption = "Test"
    (tmp_path / "test.mp4").write_bytes(b"changed")
    with pytest.raises(EditorialError, match="changed"):
        validate_approval(video, script)
    get_settings.cache_clear()


def test_path_boundary_and_subtitle_timing(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDIA_STORAGE_PATH", str(tmp_path))
    get_settings.cache_clear()
    with pytest.raises(ValueError, match="escapes"):
        safe_media("../outside.mp4")
    srt = generate_srt("one two three four five six seven eight", 10)
    assert (
        "00:00:00,000 --> 00:00:05,000" in srt
        and "00:00:05,000 --> 00:00:10,000" in srt
    )
    get_settings.cache_clear()


def test_settings_validation_and_secret_redaction(client):
    assert (
        client.put(
            "/api/settings",
            json={"confidence_uncertain": 80, "confidence_verified": 70},
        ).status_code
        == 422
    )
    assert (
        client.put("/api/settings", json={"semantic_threshold": 0.9}).status_code == 200
    )
    assert client.get("/api/settings").json()["editorial"]["semantic_threshold"] == 0.9
    assert "password_hash" not in client.get("/api/users").text
