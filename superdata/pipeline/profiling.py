from __future__ import annotations

import pandas as pd


def build_profile(df: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    total = len(df)
    for column in df.columns:
        series = df[column]
        missing = int(series.isna().sum())
        row: dict[str, object] = {
            "Colonne": str(column),
            "Type": str(series.dtype),
            "Valeurs présentes": int(series.notna().sum()),
            "Manquantes": missing,
            "% manquant": round((missing / total * 100) if total else 0, 1),
            "Uniques": int(series.nunique(dropna=True)),
        }
        rows.append(row)
    return pd.DataFrame(rows)


def quality_score(df: pd.DataFrame) -> int:
    if df.empty or not len(df.columns):
        return 0
    cells = df.shape[0] * df.shape[1]
    completeness = 1 - (int(df.isna().sum().sum()) / cells if cells else 1)
    uniqueness = 1 - (int(df.duplicated().sum()) / len(df) if len(df) else 1)
    unnamed = sum(str(c).lower().startswith("unnamed") for c in df.columns)
    naming = 1 - unnamed / len(df.columns)
    return max(0, min(100, round(100 * (0.6 * completeness + 0.3 * uniqueness + 0.1 * naming))))

