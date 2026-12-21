from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pandas as pd


SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".parquet", ".json"}


def load_table(content: bytes, filename: str) -> pd.DataFrame:
    """Charge un tableau à partir de son contenu sans modifier le fichier source."""
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Format {extension or 'inconnu'} non pris en charge.")

    source = BytesIO(content)
    if extension == ".csv":
        # sep=None permet de reconnaître virgule, point-virgule et tabulation.
        return pd.read_csv(source, sep=None, engine="python", encoding_errors="replace")
    if extension in {".xlsx", ".xls"}:
        return pd.read_excel(source)
    if extension == ".parquet":
        return pd.read_parquet(source)
    return pd.read_json(source)

