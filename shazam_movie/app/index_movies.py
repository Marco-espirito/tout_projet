import argparse
import json
from pathlib import Path

import numpy as np

from .fingerprint import sample_video


VIDEO_EXTENSIONS = {".mp4", ".mkv", ".avi", ".mov", ".webm"}


def build_index(source: Path, destination: Path, interval: float) -> None:
    vectors = []
    entries = []
    videos = sorted(p for p in source.iterdir() if p.suffix.lower() in VIDEO_EXTENSIONS)
    if not videos:
        raise SystemExit(f"Aucune vidéo trouvée dans {source}")

    for video in videos:
        print(f"Indexation de {video.name}...")
        movie_id = video.stem
        for timestamp, vector in sample_video(video, interval):
            vectors.append(vector)
            entries.append({"movie_id": movie_id, "title": video.stem, "timestamp": timestamp})

    destination.mkdir(parents=True, exist_ok=True)
    np.save(destination / "vectors.npy", np.asarray(vectors, dtype=np.float32))
    (destination / "entries.json").write_text(
        json.dumps(entries, ensure_ascii=False), encoding="utf-8"
    )
    print(f"{len(vectors)} empreintes créées pour {len(videos)} vidéo(s).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Indexe les films de référence")
    parser.add_argument("--source", type=Path, default=Path("data/movies"))
    parser.add_argument("--destination", type=Path, default=Path("data/index"))
    parser.add_argument("--interval", type=float, default=1.0)
    args = parser.parse_args()
    build_index(args.source, args.destination, args.interval)

