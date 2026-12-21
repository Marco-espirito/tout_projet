import json
from pathlib import Path

from PIL import Image, ImageDraw

from app.core.errors import ProviderUnavailable
from app.video.graphics import font


def render_map(countries: list[str], geojson_path: Path, target: Path) -> Path:
    """Render supplied licensed boundaries, never invented geographic polygons."""
    if not geojson_path.is_file():
        raise ProviderUnavailable(
            "Install a licensed world GeoJSON in storage/maps/world.geojson"
        )
    data = json.loads(geojson_path.read_text(encoding="utf-8"))
    features = data.get("features", [])
    image = Image.new("RGB", (1080, 1920), "#0b1524")
    draw = ImageDraw.Draw(image)
    selected = set(countries)

    def point(coordinate):
        lon, lat = coordinate[:2]
        return (40 + (lon + 180) / 360 * 1000, 600 + (90 - lat) / 180 * 700)

    for feature in features:
        geometry = feature.get("geometry") or {}
        props = feature.get("properties") or {}
        iso = next(
            (
                props.get(key)
                for key in ("ISO_A2", "iso_a2", "ISO_A2_EH")
                if props.get(key) not in (None, "-99")
            ),
            None,
        )
        polygons = geometry.get("coordinates", [])
        if geometry.get("type") == "Polygon":
            polygons = [polygons]
        if geometry.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        for polygon in polygons:
            if polygon and len(polygon[0]) >= 3:
                draw.polygon(
                    [point(p) for p in polygon[0]],
                    fill="#30dfad" if iso in selected else "#23364c",
                    outline="#7694ae",
                )
    draw.text((70, 120), "REPÈRES GÉOGRAPHIQUES", font=font(44), fill="white")
    draw.text(
        (70, 1450), "Pays : " + ", ".join(countries), font=font(36), fill="#30dfad"
    )
    draw.text(
        (70, 1770),
        "Frontières indicatives · Source : GeoJSON configuré",
        font=font(24),
        fill="#bdcde0",
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target)
    return target
