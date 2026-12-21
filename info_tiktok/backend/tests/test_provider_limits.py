import httpx
import pytest

from app.core import http
from app.core.errors import ProviderRateLimited
from app.models import NewsEvent

DAILY_QUOTA = "GenerateRequestsPerDayPerProjectPerModel-FreeTier"

async def test_daily_google_quota_is_not_retried_or_leaked(monkeypatch):
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(
            429,
            json={
                "error": {
                    "message": "private-provider-body-and-secret",
                    "details": [
                        {
                            "violations": [
                                {
                                "quotaId": DAILY_QUOTA,
                                    "quotaValue": "20",
                                }
                            ]
                        },
                        {"retryDelay": "2s"},
                    ],
                }
            },
        )

    original = httpx.AsyncClient
    monkeypatch.setattr(
        http.httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(respond), **kwargs),
    )
    with pytest.raises(ProviderRateLimited) as caught:
        await http.provider_request(
            "POST",
            "https://generativelanguage.googleapis.com/v1beta/models/test:generateContent",
        )
    assert len(requests) == 1
    assert caught.value.daily and caught.value.retry_after is None
    assert "20 requêtes" in str(caught.value)
    assert "private-provider-body" not in str(caught.value)


def test_temporary_limit_preserves_retry_after():
    error = http.quota_error(
        httpx.Response(429, headers={"Retry-After": "37"}, text="not-json"),
        "https://commons.wikimedia.org/w/api.php",
    )
    assert error.provider == "Wikimedia Commons"
    assert not error.daily and error.retry_after == 37


def test_api_reports_quota_to_user(client, db, monkeypatch):
    event = NewsEvent(title="Test", organization_id=1)
    db.add(event)
    db.commit()

    async def limited(*args, **kwargs):
        raise ProviderRateLimited("Gemini", daily=True, limit="20")

    monkeypatch.setattr("app.api.platform.generate_script", limited)
    response = client.post(
        f"/api/events/{event.id}/generate-script",
        json={"duration": 30, "language": "fr"},
    )
    assert response.status_code == 429
    assert response.json()["code"] == "provider_daily_quota"
    assert "Quota quotidien Gemini atteint" in response.json()["detail"]
    assert "Retry-After" not in response.headers
