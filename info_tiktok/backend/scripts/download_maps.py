"""Download the public-domain Natural Earth boundaries from its official repository."""

import asyncio
import json

from app.core.http import provider_request
from app.video.render import storage_root


async def main():
    url = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_admin_0_countries.geojson"
    response = await provider_request("GET", url)
    data = response.json()
    if data.get("type") != "FeatureCollection":
        raise ValueError("Unexpected geographic dataset")
    root = storage_root() / "maps"
    root.mkdir(parents=True, exist_ok=True)
    (root / "world.geojson").write_text(json.dumps(data), encoding="utf-8")
    (root / "LICENSE.txt").write_text(
        "Natural Earth — public domain. https://www.naturalearthdata.com/about/terms-of-use/\n"
        + url,
        encoding="utf-8",
    )
    print(f"Installed {len(data['features'])} country features")


if __name__ == "__main__":
    asyncio.run(main())
