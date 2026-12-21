from __future__ import annotations

import csv
from pathlib import Path

from ml.features import FEATURE_NAMES

LABEL_COLUMN = "is_fraud"
REQUIRED_COLUMNS = [*FEATURE_NAMES, LABEL_COLUMN]


def load_csv_dataset(path: str | Path) -> tuple[list[list[float]], list[int]]:
    """Charge un CSV numérique et valide strictement son schéma."""
    csv_path = Path(path)
    if not csv_path.is_file():
        raise ValueError(f"Fichier CSV introuvable : {csv_path}")

    features: list[list[float]] = []
    labels: list[int] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        missing = [column for column in REQUIRED_COLUMNS if column not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"Colonnes manquantes : {', '.join(missing)}")

        for line_number, row in enumerate(reader, start=2):
            try:
                vector = [float(row[column]) for column in FEATURE_NAMES]
                label = int(row[LABEL_COLUMN])
            except (TypeError, ValueError) as error:
                raise ValueError(f"Valeur invalide à la ligne {line_number}") from error
            if label not in {0, 1}:
                raise ValueError(f"{LABEL_COLUMN} doit valoir 0 ou 1 à la ligne {line_number}")
            features.append(vector)
            labels.append(label)

    if len(features) < 100:
        raise ValueError("Le dataset doit contenir au moins 100 transactions")
    if len(set(labels)) != 2:
        raise ValueError("Le dataset doit contenir des transactions légitimes et frauduleuses")
    return features, labels

