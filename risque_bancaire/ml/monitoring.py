from __future__ import annotations

from math import log


MONITORED_FEATURES = {
    "amount_ratio": ("Montant / moyenne client", [0, 1, 2, 5, 10, float("inf")]),
    "transactions_10m": ("Transactions en 10 minutes", [0, 1, 3, 5, 10, float("inf")]),
    "distance_from_home_km": ("Distance du domicile", [0, 50, 250, 1000, 5000, float("inf")]),
    "merchant_risk": ("Risque commerçant", [0, .2, .4, .6, .8, 1.01]),
}


def _bucket_counts(values: list[float], boundaries: list[float]) -> list[int]:
    counts = [0] * (len(boundaries) - 1)
    for value in values:
        for index, (lower, upper) in enumerate(zip(boundaries, boundaries[1:])):
            if lower <= value < upper:
                counts[index] += 1
                break
    return counts


def population_stability_index(reference: list[float], current: list[float], boundaries: list[float]) -> float | None:
    if not reference or not current:
        return None
    reference_counts = _bucket_counts(reference, boundaries)
    current_counts = _bucket_counts(current, boundaries)
    epsilon = 1e-4
    total_reference, total_current = len(reference), len(current)
    psi = 0.0
    for ref_count, cur_count in zip(reference_counts, current_counts):
        ref_share = max(ref_count / total_reference, epsilon)
        cur_share = max(cur_count / total_current, epsilon)
        psi += (cur_share - ref_share) * log(cur_share / ref_share)
    return round(psi, 4)


def drift_status(psi: float | None) -> str:
    if psi is None:
        return "insufficient_data"
    if psi >= .25:
        return "drift"
    if psi >= .10:
        return "watch"
    return "stable"


def feature_value(transaction, name: str) -> float:
    if name == "amount_ratio":
        return float(transaction.amount) / max(float(transaction.customer_average), 1.0)
    return float(getattr(transaction, name))


def operational_performance(rows: list, alert_threshold: int = 60, minimum_labels: int = 30) -> dict:
    reviewed = [row for row in rows if row.decision in {"fraud", "legitimate"}]
    tp = sum(row.score >= alert_threshold and row.decision == "fraud" for row in reviewed)
    fp = sum(row.score >= alert_threshold and row.decision == "legitimate" for row in reviewed)
    fn = sum(row.score < alert_threshold and row.decision == "fraud" for row in reviewed)
    tn = sum(row.score < alert_threshold and row.decision == "legitimate" for row in reviewed)
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    return {
        "reviewed_cases": len(reviewed), "minimum_required": minimum_labels,
        "reliable": len(reviewed) >= minimum_labels,
        "precision": round(precision, 4) if precision is not None else None,
        "recall": round(recall, 4) if recall is not None else None,
        "confusion_matrix": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "message": "Volume suffisant pour interpréter la tendance." if len(reviewed) >= minimum_labels else f"Encore {minimum_labels - len(reviewed)} décisions analystes nécessaires.",
    }


def build_monitoring_report(rows: list, alert_threshold: int = 60) -> dict:
    ordered = sorted(rows, key=lambda row: row.occurred_at)
    midpoint = max(1, len(ordered) // 2)
    reference, current = ordered[:midpoint], ordered[midpoint:]
    variables = []
    for name, (label, boundaries) in MONITORED_FEATURES.items():
        psi = population_stability_index(
            [feature_value(row, name) for row in reference],
            [feature_value(row, name) for row in current], boundaries,
        )
        variables.append({"feature": name, "label": label, "psi": psi, "status": drift_status(psi)})
    score_psi = population_stability_index(
        [float(row.score) for row in reference], [float(row.score) for row in current],
        [0, 20, 40, 60, 80, 101],
    )
    reference_alert_rate = sum(row.score >= alert_threshold for row in reference) / len(reference) if reference else None
    current_alert_rate = sum(row.score >= alert_threshold for row in current) / len(current) if current else None
    maximum_psi = max((item["psi"] or 0 for item in variables), default=0)
    overall = drift_status(max(maximum_psi, score_psi or 0))
    performance = operational_performance(ordered, alert_threshold)
    alerts = []
    if score_psi is not None and score_psi >= .25:
        alerts.append({"code": "score_drift", "severity": "critical", "message": f"PSI des scores à {score_psi:.3f} (seuil 0,250)."})
    for item in variables:
        if item["status"] == "drift":
            alerts.append({"code": f"feature_drift:{item['feature']}", "severity": "critical", "message": f"Dérive de {item['label']} : PSI {item['psi']:.3f}."})
        elif item["status"] == "watch":
            alerts.append({"code": f"feature_watch:{item['feature']}", "severity": "warning", "message": f"{item['label']} à surveiller : PSI {item['psi']:.3f}."})
    alert_change = (current_alert_rate - reference_alert_rate) * 100 if reference_alert_rate is not None and current_alert_rate is not None else None
    if alert_change is not None and abs(alert_change) >= 10:
        alerts.append({"code": "alert_rate_change", "severity": "warning", "message": f"Le taux d’alertes varie de {alert_change:+.1f} points."})
    if performance["reliable"] and performance["recall"] is not None and performance["recall"] < .50:
        alerts.append({"code": "recall_degradation", "severity": "critical", "message": f"Rappel opérationnel à {performance['recall']:.1%} (seuil 50 %)."})
    if performance["reliable"] and performance["precision"] is not None and performance["precision"] < .20:
        alerts.append({"code": "precision_degradation", "severity": "warning", "message": f"Précision opérationnelle à {performance['precision']:.1%} (seuil 20 %)."})
    return {
        "status": overall, "sample_size": len(ordered), "reference_size": len(reference), "current_size": len(current),
        "split_strategy": "moitié ancienne contre moitié récente",
        "data_drift": variables, "score_drift": {"psi": score_psi, "status": drift_status(score_psi)},
        "alert_rate": {
            "threshold": alert_threshold,
            "reference": round(reference_alert_rate, 4) if reference_alert_rate is not None else None,
            "current": round(current_alert_rate, 4) if current_alert_rate is not None else None,
            "change_points": round(alert_change, 1) if alert_change is not None else None,
        },
        "operational_performance": performance, "alerts": alerts,
        "warning": "Un signal de dérive déclenche une investigation ; il ne prouve pas une dégradation causale du modèle.",
    }
