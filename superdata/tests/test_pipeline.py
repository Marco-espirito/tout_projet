import pandas as pd

from pipeline.cleaning import CleaningOptions, clean_dataframe
from pipeline.profiling import build_profile, quality_score


def test_clean_dataframe_normalizes_and_deduplicates():
    source = pd.DataFrame(
        {
            " Prénom Client ": [" Alice ", " Alice ", "Bob"],
            "Montant (€)": ["10,5", "10,5", None],
        }
    )
    cleaned, log = clean_dataframe(source, CleaningOptions())
    assert list(cleaned.columns) == ["prenom_client", "montant"]
    assert len(cleaned) == 2
    assert cleaned.loc[0, "prenom_client"] == "Alice"
    assert pd.api.types.is_numeric_dtype(cleaned["montant"])
    assert any(item["Étape"] == "Doublons" for item in log)


def test_profile_and_score():
    source = pd.DataFrame({"a": [1, None], "b": ["x", "x"]})
    profile = build_profile(source)
    assert profile.loc[0, "Manquantes"] == 1
    assert 0 <= quality_score(source) <= 100

