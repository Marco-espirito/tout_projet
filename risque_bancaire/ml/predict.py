from functools import lru_cache
from pathlib import Path

import joblib

from app.scoring import score_transaction
from ml.features import transaction_to_features
from ml.paysim import paysim_row_to_features

MODEL_PATH = Path(__file__).resolve().parent / "artifacts" / "model.joblib"

FEATURE_LABELS = {
    "log_amount": "Montant de l’opération", "is_transfer": "Type : transfert",
    "is_cash_out": "Type : retrait", "is_payment": "Type : paiement",
    "is_debit": "Type : débit", "is_cash_in": "Type : dépôt",
    "hour_sin": "Horaire de l’opération", "hour_cos": "Horaire de l’opération",
    "history_count_log": "Ancienneté du profil client",
    "amount_to_history_mean": "Écart au montant habituel",
    "steps_since_previous_log": "Temps depuis l’opération précédente",
    "new_destination": "Nouveau bénéficiaire", "cash_out_share": "Part habituelle de retraits",
    "transfer_share": "Part habituelle de transferts", "velocity_same_hour": "Rafale sur la même heure",
    "velocity_24h": "Volume des dernières 24 h", "hour_pattern_deviation": "Écart aux horaires habituels",
    "transfer_then_cash_out": "Transfert suivi d’un retrait rapide",
}
NEUTRAL_VALUES = {
    "log_amount": 0.0, "is_transfer": 0.0, "is_cash_out": 0.0, "is_payment": 1.0,
    "is_debit": 0.0, "is_cash_in": 0.0, "hour_sin": 0.0, "hour_cos": -1.0,
    "history_count_log": 0.0, "amount_to_history_mean": 1.0, "steps_since_previous_log": 0.0,
    "new_destination": 0.0, "cash_out_share": 0.0, "transfer_share": 0.0,
    "velocity_same_hour": 0.0, "velocity_24h": 0.0, "hour_pattern_deviation": 0.0,
    "transfer_then_cash_out": 0.0,
}


@lru_cache(maxsize=1)
def load_artifact() -> dict | None:
    return joblib.load(MODEL_PATH) if MODEL_PATH.exists() else None


def explain_active_prediction(transaction: dict, top_k: int = 5) -> dict:
    """Mesure les variations locales du score, sans prétention causale."""
    artifact = load_artifact()
    if artifact is None:
        return {"available": False, "method": "unavailable", "contributors": []}
    raw_vector = paysim_row_to_features(transaction) if artifact.get("dataset_kind") == "paysim" else transaction_to_features(transaction)
    indices = artifact.get("feature_indices", list(range(len(raw_vector))))
    vector = [raw_vector[index] for index in indices]
    names = list(artifact["feature_names"])
    probability = float(artifact["model"].predict_proba([vector])[0, 1])
    contributions = []
    for index, name in enumerate(names):
        neutral = list(vector)
        neutral[index] = NEUTRAL_VALUES.get(name, 0.0)
        neutral_probability = float(artifact["model"].predict_proba([neutral])[0, 1])
        delta = probability - neutral_probability
        contributions.append({
            "feature": name, "label": FEATURE_LABELS.get(name, name.replace("_", " ").capitalize()),
            "value": round(float(vector[index]), 6),
            "direction": "increases" if delta >= 0 else "decreases",
            "delta_probability": round(delta, 6), "delta_points": round(delta * 100, 1),
        })
    contributions.sort(key=lambda item: abs(item["delta_probability"]), reverse=True)
    return {
        "available": True, "method": "one_feature_neutralization", "model_name": artifact["model_name"],
        "model_version": artifact["version"], "deployment_status": artifact.get("deployment_status", "unknown"),
        "probability": round(probability, 6), "threshold": round(float(artifact["threshold"]), 6),
        "contributors": contributions[:top_k],
        "warning": "Explication du comportement du modèle, sans preuve de causalité ni décision automatique.",
    }


def hybrid_score_transaction(transaction: dict) -> tuple[int, str, list[dict]]:
    rule_score, _, signals = score_transaction(transaction)
    artifact = load_artifact()
    if artifact is None:
        level = "critical" if rule_score >= 80 else "high" if rule_score >= 60 else "medium" if rule_score >= 35 else "low"
        return rule_score, level, signals
    vector = paysim_row_to_features(transaction) if artifact.get("dataset_kind") == "paysim" else transaction_to_features(transaction)
    indices = artifact.get("feature_indices", list(range(len(vector))))
    vector = [vector[index] for index in indices]
    probability = float(artifact["model"].predict_proba([vector])[0, 1])
    ml_score = round(probability * 100)
    final_score = max(1, min(99, round(0.65 * ml_score + 0.35 * rule_score)))
    level = "critical" if final_score >= 80 else "high" if final_score >= 60 else "medium" if final_score >= 35 else "low"
    model_signal = {"code": "ml_probability", "label": f"Modèle ML · {artifact['model_name']}", "contribution": ml_score, "detail": f"Probabilité {probability:.1%} · seuil {artifact['threshold']:.1%} · version {artifact['version']}"}
    return final_score, level, [model_signal, *signals]
