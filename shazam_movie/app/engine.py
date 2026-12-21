import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from .fingerprint import sample_video


# Empreintes normalisées (moyenne 0, écart-type 1) : deux images identiques ont
# une distance quadratique moyenne proche de 0, deux images sans rapport tournent
# autour de 2. On ne retient donc un voisin comme vote que sous ce seuil.
MAX_MATCH_DISTANCE = 1.0

# Un extrait valide doit produire au moins ce nombre d'images temporellement
# cohérentes pour être considéré comme reconnu.
MIN_COHERENT_FRAMES = 3

# Tolérance (secondes) sur le décalage temporel entre extrait et référence.
OFFSET_TOLERANCE = 2.0


class MovieRecognizer:
    def __init__(self, index_dir: Path = Path("data/index")):
        self.index_dir = index_dir
        self.vectors = np.empty((0, 0), dtype=np.float32)
        self.entries: list[dict] = []
        self.meta_by_movie: dict[str, dict] = {}

    def load(self) -> None:
        vectors_path = self.index_dir / "vectors.npy"
        entries_path = self.index_dir / "entries.json"
        if not vectors_path.exists() or not entries_path.exists():
            raise FileNotFoundError("Index absent. Lance d'abord: python -m app.index_movies")
        self.vectors = np.load(vectors_path)
        self.entries = json.loads(entries_path.read_text(encoding="utf-8"))
        # Un titre par film, pour une recherche en O(1) indépendante de l'ordre.
        self.meta_by_movie = {}
        for entry in self.entries:
            self.meta_by_movie.setdefault(entry["movie_id"], {"title": entry["title"]})

    def recognize(self, clip: Path, sample_interval: float = 0.75) -> dict:
        if not self.entries:
            self.load()

        votes: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
        query_frames = 0
        for query_time, vector in sample_video(clip, sample_interval, limit=20):
            query_frames += 1
            distances = np.mean((self.vectors - vector) ** 2, axis=1)
            for idx in np.argsort(distances)[:3]:
                distance = float(distances[idx])
                if distance > MAX_MATCH_DISTANCE:
                    break  # argsort croissant : les suivants sont pires encore
                entry = self.entries[int(idx)]
                votes[entry["movie_id"]].append(
                    (query_time, float(entry["timestamp"]), distance)
                )

        if query_frames == 0:
            return {"matched": False, "reason": "Aucune image exploitable dans l'extrait"}
        if not votes:
            return {"matched": False, "reason": "Aucune correspondance sous le seuil de distance"}

        candidates = []
        for movie_id, matches in votes.items():
            # Les vraies correspondances s'accordent sur reference_time - query_time.
            offsets = np.array([ref - query for query, ref, _ in matches])
            median_offset = float(np.median(offsets))
            coherent = [
                m for m, offset in zip(matches, offsets)
                if abs(offset - median_offset) <= OFFSET_TOLERANCE
            ]
            if coherent:
                mean_distance = float(np.mean([m[2] for m in coherent]))
                candidates.append((len(coherent), -mean_distance, movie_id, median_offset))

        if not candidates:
            return {"matched": False, "reason": "Pas de correspondance temporellement cohérente"}

        count, negative_distance, movie_id, offset = max(candidates)
        mean_distance = -negative_distance

        # Confiance = force du consensus temporel x qualité visuelle des images.
        coverage = min(1.0, count / query_frames)
        quality = max(0.0, 1.0 - mean_distance / MAX_MATCH_DISTANCE)
        confidence = round(min(0.99, coverage * quality), 3)

        return {
            "matched": count >= MIN_COHERENT_FRAMES and confidence >= 0.25,
            "movie_id": movie_id,
            "title": self.meta_by_movie[movie_id]["title"],
            "timestamp_seconds": max(0.0, round(offset, 1)),
            "confidence": confidence,
            "coherent_frames": count,
            "query_frames": query_frames,
        }
