import pytest

from app.repositories.articles import store_article
from app.scrapers.base import CollectedArticle


def test_empty_lists_and_health(client):
    for path in ("/news", "/events", "/sources", "/api/news", "/api/events"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/health/ready").status_code == 200


def test_news_events_and_source_metadata(client, db, source):
    for i in range(3):
        store_article(
            db,
            source.id,
            CollectedArticle(title=f"News {i}", url=f"https://example.org/{i}"),
        )
    db.commit()
    page = client.get("/news?limit=1&offset=1").json()
    assert page["total"] == 3
    assert len(page["items"]) == 1
    assert page["items"][0]["title"] == "News 1"
    assert client.get("/news?source_id=999").json()["total"] == 0
    event = client.get("/events?status=detected").json()["items"][0]
    assert event["confidence_score"] is None
    detail = client.get(f"/events/{event['id']}").json()
    assert len(detail["articles"]) == 1
    assert client.get("/events?status=verified").json()["total"] == 0
    assert client.get("/sources").json()["items"][0]["name"] == "Test feed"
    assert client.get("/events/999").status_code == 404


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1", "limit=abc"])
def test_pagination_validation(client, query):
    assert client.get(f"/news?{query}").status_code == 422
    assert client.get(f"/events?{query}").status_code == 422


def test_event_status_validation(client):
    assert client.get("/events?status=invented").status_code == 422
