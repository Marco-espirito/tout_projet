from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class CleaningOptions:
    normalize_columns: bool = True
    trim_text: bool = True
    empty_to_null: bool = True
    remove_duplicates: bool = True
    infer_types: bool = True
    missing_numeric: str = "Conserver"


def _normalize_name(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return text or "colonne"


def _deduplicate_names(names: list[str]) -> list[str]:
    counts: dict[str, int] = {}
    output: list[str] = []
    for name in names:
        counts[name] = counts.get(name, 0) + 1
        output.append(name if counts[name] == 1 else f"{name}_{counts[name]}")
    return output


def _infer_series(series: pd.Series) -> pd.Series:
    if not (pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series)):
        return series
    non_null = series.dropna()
    if non_null.empty:
        return series

    normalized = non_null.astype(str).str.replace(" ", "", regex=False).str.replace(",", ".", regex=False)
    numeric = pd.to_numeric(normalized, errors="coerce")
    if numeric.notna().mean() >= 0.9:
        converted = pd.to_numeric(
            series.astype("string").str.replace(" ", "", regex=False).str.replace(",", ".", regex=False),
            errors="coerce",
        )
        return converted

    # Évite de tester des libellés ordinaires comme dates. Il faut d'abord
    # reconnaître une forme typique (12/08/2026, 2026-08-12, etc.).
    date_candidates = non_null.astype(str).str.match(
        r"^\s*(?:\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4})(?:[ T].*)?\s*$"
    )
    if date_candidates.mean() >= 0.9:
        dates = pd.to_datetime(non_null, errors="coerce", dayfirst=True)
        if dates.notna().mean() >= 0.9:
            return pd.to_datetime(series, errors="coerce", dayfirst=True)
    return series


def clean_dataframe(df: pd.DataFrame, options: CleaningOptions) -> tuple[pd.DataFrame, list[dict[str, object]]]:
    cleaned = df.copy(deep=True)
    log: list[dict[str, object]] = []

    if options.normalize_columns:
        before = list(map(str, cleaned.columns))
        after = _deduplicate_names([_normalize_name(c) for c in cleaned.columns])
        cleaned.columns = after
        changed = sum(a != b for a, b in zip(before, after))
        log.append({"Étape": "Noms de colonnes", "Résultat": f"{changed} renommée(s)"})

    text_columns = cleaned.select_dtypes(include=["object", "string"]).columns
    if options.trim_text:
        for column in text_columns:
            cleaned[column] = cleaned[column].map(lambda value: value.strip() if isinstance(value, str) else value)
        log.append({"Étape": "Espaces superflus", "Résultat": f"{len(text_columns)} colonne(s) vérifiée(s)"})

    if options.empty_to_null:
        empty_count = 0
        for column in text_columns:
            mask = cleaned[column].astype("string").str.fullmatch(r"\s*|(?i:n/?a|none|null|nan)", na=False)
            empty_count += int(mask.sum())
            cleaned.loc[mask, column] = pd.NA
        log.append({"Étape": "Valeurs vides", "Résultat": f"{empty_count} convertie(s) en valeur manquante"})

    if options.infer_types:
        changed_types = 0
        for column in cleaned.columns:
            previous = str(cleaned[column].dtype)
            cleaned[column] = _infer_series(cleaned[column])
            changed_types += str(cleaned[column].dtype) != previous
        log.append({"Étape": "Types de données", "Résultat": f"{changed_types} type(s) amélioré(s)"})

    numeric_columns = cleaned.select_dtypes(include="number").columns
    missing_before = int(cleaned[numeric_columns].isna().sum().sum()) if len(numeric_columns) else 0
    if options.missing_numeric == "Médiane":
        for column in numeric_columns:
            cleaned[column] = cleaned[column].fillna(cleaned[column].median())
    elif options.missing_numeric == "Moyenne":
        for column in numeric_columns:
            cleaned[column] = cleaned[column].fillna(cleaned[column].mean())
    missing_after = int(cleaned[numeric_columns].isna().sum().sum()) if len(numeric_columns) else 0
    if options.missing_numeric != "Conserver":
        log.append({"Étape": "Valeurs numériques manquantes", "Résultat": f"{missing_before - missing_after} complétée(s)"})

    if options.remove_duplicates:
        duplicate_count = int(cleaned.duplicated().sum())
        cleaned = cleaned.drop_duplicates().reset_index(drop=True)
        log.append({"Étape": "Doublons", "Résultat": f"{duplicate_count} ligne(s) supprimée(s)"})

    return cleaned, log
