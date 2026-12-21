import httpx

from app.models import MediaAsset, NewsEvent
from app.services import visuals


def test_visual_query_keeps_specific_place_and_subject():
    event = NewsEvent(
        title="Une prison à Cibinong",
        country="ID",
        analysis={
            "classification": {
                "entities": [
                    {"name": "Cibinong", "type": "city"},
                    {"name": "Indonésie", "type": "country"},
                ]
            }
        },
    )
    assert visuals.visual_search_queries(event)[0] == "Cibinong prison"


async def test_collector_rejects_unlicensed_and_duplicate_visuals(
    db, monkeypatch, tmp_path
):
    event = NewsEvent(title="Test", organization_id=1)
    db.add(event)
    db.flush()
    db.add(
        MediaAsset(
            event_id=event.id,
            type="image",
            source="Commons",
            source_url="https://commons.wikimedia.org/wiki/File:existing.jpg",
            local_path="images/existing.jpg",
            license="CC BY 4.0",
            attribution="Author",
        )
    )
    db.flush()

    def page(name, license_name):
        return {
            "imageinfo": [
                {
                    "url": "https://upload.wikimedia.org/"
                    + name
                    + ".jpg?utm_source=commons",
                    "descriptionurl": "https://commons.wikimedia.org/wiki/File:"
                    + name
                    + ".jpg",
                    "extmetadata": {
                        "LicenseShortName": {"value": license_name},
                        "Artist": {"value": "Author"},
                    },
                }
            ]
        }

    async def request(*args, **kwargs):
        return httpx.Response(
            200,
            json={
                "query": {
                    "pages": {
                        "1": page("copyright", "All rights reserved"),
                        "2": page("existing", "CC BY 4.0"),
                        "3": page("new", "CC BY 4.0"),
                    }
                }
            },
        )

    downloads = []

    async def download(url, target, hosts):
        downloads.append(url)
        assert hosts == ["upload.wikimedia.org"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"test download")

    monkeypatch.setattr(visuals, "provider_request", request)
    monkeypatch.setattr(visuals, "approved_download", download)
    monkeypatch.setattr(visuals, "storage_root", lambda: tmp_path)
    assets = await visuals.collect_licensed_visuals(db, event.id, "test")
    assert downloads == ["https://upload.wikimedia.org/new.jpg?utm_source=commons"]
    assert len(assets) == 1 and assets[0].license == "CC BY 4.0"
