from __future__ import annotations

import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, confusion_matrix, f1_score, precision_recall_curve, precision_score, recall_score, roc_auc_score


def population_weights(labels, legitimate_sampling_rate: float) -> np.ndarray:
    labels = np.asarray(labels, dtype=int)
    return np.where(labels == 0, 1.0 / legitimate_sampling_rate, 1.0)


def find_business_threshold(labels, probabilities, weights=None) -> tuple[float, float]:
    best_threshold, best_cost = 0.5, float("inf")
    for threshold in np.linspace(0.01, 0.90, 179):
        tn, fp, fn, tp = confusion_matrix(labels, np.asarray(probabilities) >= threshold, labels=[0, 1], sample_weight=weights).ravel()
        cost = float(fp + 20 * fn)
        if cost < best_cost:
            best_threshold, best_cost = float(threshold), cost
    return round(best_threshold, 3), round(best_cost, 2)


def calibration(labels, probabilities, weights) -> dict:
    labels, probabilities, weights = map(np.asarray, (labels, probabilities, weights))
    bins, rows, ece = np.linspace(0, 1, 11), [], 0.0
    total_weight = weights.sum()
    for lower, upper in zip(bins[:-1], bins[1:]):
        mask = (probabilities >= lower) & (probabilities < upper if upper < 1 else probabilities <= upper)
        if not mask.any():
            continue
        bin_weight = weights[mask].sum()
        mean_probability = np.average(probabilities[mask], weights=weights[mask])
        observed_rate = np.average(labels[mask], weights=weights[mask])
        ece += bin_weight / total_weight * abs(mean_probability - observed_rate)
        rows.append({"lower": round(float(lower), 2), "upper": round(float(upper), 2), "count": int(mask.sum()), "mean_probability": round(float(mean_probability), 6), "observed_rate": round(float(observed_rate), 6)})
    return {"brier_score": round(float(brier_score_loss(labels, probabilities, sample_weight=weights)), 6), "expected_calibration_error": round(float(ece), 6), "bins": rows}


def pr_curve(labels, probabilities, weights, max_points: int = 101) -> list[dict]:
    precision, recall, thresholds = precision_recall_curve(labels, probabilities, sample_weight=weights)
    threshold_values = np.append(thresholds, 1.0)
    indices = np.unique(np.linspace(0, len(precision) - 1, min(max_points, len(precision)), dtype=int))
    return [{"recall": round(float(recall[index]), 6), "precision": round(float(precision[index]), 6), "threshold": round(float(threshold_values[index]), 6)} for index in indices]


def evaluate_probabilities(labels, probabilities, threshold: float | None = None, legitimate_sampling_rate: float = 1.0) -> dict:
    labels, probabilities = np.asarray(labels, dtype=int), np.asarray(probabilities, dtype=float)
    weights = population_weights(labels, legitimate_sampling_rate)
    if threshold is None:
        threshold, cost = find_business_threshold(labels, probabilities, weights)
    else:
        _, fp, fn, _ = confusion_matrix(labels, probabilities >= threshold, labels=[0, 1], sample_weight=weights).ravel()
        cost = round(float(fp + 20 * fn), 2)
    predictions = probabilities >= threshold

    def metrics(sample_weights=None) -> dict:
        tn, fp, fn, tp = confusion_matrix(labels, predictions, labels=[0, 1], sample_weight=sample_weights).ravel()
        return {
            "pr_auc": round(float(average_precision_score(labels, probabilities, sample_weight=sample_weights)), 6),
            "roc_auc": round(float(roc_auc_score(labels, probabilities, sample_weight=sample_weights)), 6),
            "precision": round(float(precision_score(labels, predictions, sample_weight=sample_weights, zero_division=0)), 6),
            "recall": round(float(recall_score(labels, predictions, sample_weight=sample_weights, zero_division=0)), 6),
            "f1": round(float(f1_score(labels, predictions, sample_weight=sample_weights, zero_division=0)), 6),
            "confusion_matrix": {"tn": round(float(tn), 2), "fp": round(float(fp), 2), "fn": round(float(fn), 2), "tp": round(float(tp), 2)},
        }

    sampled = metrics()
    corrected = metrics(weights)
    return {**sampled, "threshold": threshold, "business_cost": cost, "sampled": sampled, "population_corrected": corrected, "calibration": calibration(labels, probabilities, weights), "precision_recall_curve": pr_curve(labels, probabilities, weights)}
