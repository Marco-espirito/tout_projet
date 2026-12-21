import json
from datetime import UTC, datetime

import pytest

from app.core.errors import EditorialError
from app.services.media import approved_download
from app.services.performance import performance_breakdown
from app.video.maps import render_map


async def test_download_whitelist_and_private_network_guard(tmp_path, monkeypatch):
    with pytest.raises(EditorialError, match="whitelisted"):
        await approved_download("https://unapproved.example/a.png", tmp_path / "x", [])
    monkeypatch.setattr(
        "socket.getaddrinfo",
        lambda *args: [(None, None, None, None, ("127.0.0.1", 443))],
    )
    with pytest.raises(EditorialError, match="Private"):
        await approved_download(
            "https://approved.example/a.png", tmp_path / "x", ["approved.example"]
        )


def test_rankings_use_observed_samples_and_hide_small_groups():
    records = [
        {
            "hook": "A",
            "duration": 30,
            "category": "diplomacy",
            "published_at": datetime(2026, 9, 30, 10, tzinfo=UTC),
            "views": value,
        }
        for value in (100, 200, 300)
    ]
    result = performance_breakdown(records)
    assert result["hook"][0]["median_views"] == 200
    assert result["hour"][0]["value"] == "12"
    assert performance_breakdown(records[:1])["hook"][0]["median_views"] is None


def test_map_renders_supplied_boundaries(tmp_path):
    geojson = tmp_path / "fixture.geojson"
    # Artificial geometry belongs exclusively to this map unit test.
    geojson.write_text(
        json.dumps(
            {
                "features": [
                    {
                        "properties": {"ISO_A2": "FR"},
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]],
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    output = render_map(["FR"], geojson, tmp_path / "map.png")
    from PIL import Image

    with Image.open(output) as image:
        assert image.size == (1080, 1920)
