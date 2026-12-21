from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ml.features import FEATURE_NAMES, generate_training_data
from ml.dataset import load_csv_dataset
from ml.evaluation import evaluate_probabilities, population_weights
from ml.paysim import PAYSIM_FEATURE_NAMES, load_paysim_full, load_paysim_splits

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"


def build_models() -> dict:
    return {
        "logistic_regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=1200, class_weight="balanced", random_state=42)),
        "random_forest": RandomForestClassifier(n_estimators=120, max_depth=12, min_samples_leaf=4, class_weight="balanced", n_jobs=1, random_state=42),
        "hist_gradient_boosting": HistGradientBoostingClassifier(max_iter=180, max_leaf_nodes=24, learning_rate=0.07, l2_regularization=1.0, random_state=42),
    }


def find_business_threshold(y_true: np.ndarray, probabilities: np.ndarray) -> tuple[float, float]:
    """Compatibilité publique; l'évaluation pondérée vit dans ml.evaluation."""
    return evaluate_probabilities(y_true, probabilities)["threshold"], evaluate_probabilities(y_true, probabilities)["business_cost"]


def evaluate(model, x_test, y_test, threshold: float | None = None, legitimate_sampling_rate: float = 1.0) -> dict:
    probabilities = model.predict_proba(x_test)[:, 1]
    return evaluate_probabilities(y_test, probabilities, threshold, legitimate_sampling_rate)


def credibility_analysis(model, x_train, y_train, x_validation, y_validation, x_final, y_final, feature_names, sampling_rate: float) -> dict:
    x_train, x_validation, x_final = map(np.asarray, (x_train, x_validation, x_final))
    groups = {
        "all_features": list(range(len(feature_names))),
        "transaction_only": list(range(min(11, len(feature_names)))),
        "without_balances": [index for index in range(len(feature_names)) if index not in {1, 2, 3}],
        "without_transaction_types": [index for index in range(len(feature_names)) if index not in {4, 5, 6, 7, 8}],
    }
    if len(feature_names) > 11:
        groups["behavioral_only"] = list(range(11, len(feature_names)))
    ablations = {}
    for group_name, indices in groups.items():
        candidate = clone(model)
        candidate.fit(x_train[:, indices], y_train)
        validation = evaluate(candidate, x_validation[:, indices], y_validation, legitimate_sampling_rate=sampling_rate)
        final = evaluate(candidate, x_final[:, indices], y_final, threshold=validation["threshold"], legitimate_sampling_rate=sampling_rate)
        ablations[group_name] = {"features": [feature_names[index] for index in indices], "validation": validation, "final_test": final}

    selected_threshold = ablations["all_features"]["validation"]["threshold"]
    probabilities = model.predict_proba(x_final)[:, 1]
    periods = []
    for number, indices in enumerate(np.array_split(np.arange(len(y_final)), 4), start=1):
        labels = np.asarray(y_final)[indices]
        if len(set(labels.tolist())) < 2:
            periods.append({"period": number, "rows": len(indices), "status": "single_class"})
        else:
            periods.append({"period": number, "rows": len(indices), "frauds": int(labels.sum()), "metrics": evaluate_probabilities(labels, probabilities[indices], selected_threshold, sampling_rate)})

    weights = population_weights(y_final, sampling_rate)
    separation = []
    for index, name in enumerate(feature_names):
        direct = average_precision_score(y_final, x_final[:, index], sample_weight=weights)
        inverse = average_precision_score(y_final, -x_final[:, index], sample_weight=weights)
        separation.append({"feature": name, "single_feature_pr_auc": round(float(max(direct, inverse)), 6)})
    separation.sort(key=lambda row: row["single_feature_pr_auc"], reverse=True)

    rng = np.random.default_rng(42)
    baseline = average_precision_score(y_final, probabilities, sample_weight=weights)
    importance_rows = []
    for index, name in enumerate(feature_names):
        drops = []
        for _ in range(3):
            permuted = x_final.copy()
            permuted[:, index] = rng.permutation(permuted[:, index])
            score = average_precision_score(y_final, model.predict_proba(permuted)[:, 1], sample_weight=weights)
            drops.append(baseline - score)
        importance_rows.append({"feature": name, "mean": round(float(np.mean(drops)), 6), "std": round(float(np.std(drops)), 6)})
    ranked_importance = sorted(importance_rows, key=lambda row: row["mean"], reverse=True)
    return {
        "methodology": {"threshold_policy": "selected_on_validation_and_frozen_for_final_test", "temporal_blocks": 4, "population_weighting": {"legitimate_weight": 1 / sampling_rate, "fraud_weight": 1.0}, "identity_columns_excluded": ["nameOrig", "nameDest", "transaction_id"], "post_transaction_balances_excluded": ["newbalanceOrig", "newbalanceDest"]},
        "ablation_studies": ablations,
        "behavioral_feature_comparison": {"before": ablations["transaction_only"]["final_test"], "after": ablations["all_features"]["final_test"]},
        "temporal_periods": periods,
        "permutation_importance_population_corrected": ranked_importance,
        "single_feature_separation_audit": separation,
    }


def train(csv_path: str | None = None, paysim_dir: str | None = None, paysim_full: str | None = None, legitimate_rate: float = 0.02) -> dict:
    source_metadata = None
    evaluation_sampling_rate = 1.0
    if paysim_full:
        dataset_scope = "paysim_full"
        splits, source_metadata = load_paysim_full(paysim_full, legitimate_rate=legitimate_rate)
        x_train, y_train = splits["train"]
        x_test, y_test = splits["val"]
        final_x, final_y = splits["test"]
        feature_names, dataset_kind = PAYSIM_FEATURE_NAMES, "paysim"
        dataset_size = sum(len(values[1]) for values in splits.values())
        all_labels = [label for values in splits.values() for label in values[1]]
        source = str(Path(paysim_full).resolve())
        evaluation_sampling_rate = legitimate_rate
    elif paysim_dir:
        dataset_scope = "paysim_mini"
        splits = load_paysim_splits(paysim_dir)
        chronological_x, chronological_y = splits["train"]
        cutoff = int(len(chronological_y) * 0.8)
        x_train, y_train = chronological_x[:cutoff], chronological_y[:cutoff]
        x_test, y_test = chronological_x[cutoff:], chronological_y[cutoff:]
        final_x, final_y = splits["val"]
        feature_names, dataset_kind = PAYSIM_FEATURE_NAMES, "paysim"
        dataset_size = sum(len(values[1]) for values in splits.values())
        all_labels = [label for values in splits.values() for label in values[1]]
        source = str(Path(paysim_dir).resolve())
    else:
        dataset_scope = "custom_csv" if csv_path else "synthetic_demo"
        features, labels = load_csv_dataset(csv_path) if csv_path else generate_training_data()
        x_train, x_test, y_train, y_test = train_test_split(features, labels, test_size=0.25, random_state=42, stratify=labels)
        final_x, final_y = x_test, y_test
        feature_names, dataset_kind = FEATURE_NAMES, "card"
        dataset_size, all_labels = len(labels), labels
        source = str(Path(csv_path).resolve()) if csv_path else "synthetic_demo"
    benchmark_models = build_models()
    benchmark_results = {}
    for name, model in benchmark_models.items():
        model.fit(x_train, y_train)
        benchmark_results[name] = evaluate(model, x_test, y_test, legitimate_sampling_rate=evaluation_sampling_rate)
    benchmark_best_name = max(benchmark_results, key=lambda name: (benchmark_results[name]["population_corrected"]["pr_auc"], benchmark_results[name]["population_corrected"]["recall"], -benchmark_results[name]["business_cost"]))
    version = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    benchmark_final = evaluate(benchmark_models[benchmark_best_name], final_x, final_y, threshold=benchmark_results[benchmark_best_name]["threshold"], legitimate_sampling_rate=evaluation_sampling_rate)

    conservative_indices = [index for index, name in enumerate(feature_names) if name not in {"log_origin_balance", "log_destination_balance", "origin_balance_ratio"}]
    conservative_names = [feature_names[index] for index in conservative_indices]
    train_array, validation_array, final_array = map(np.asarray, (x_train, x_test, final_x))
    active_models, active_results = build_models(), {}
    for name, model in active_models.items():
        model.fit(train_array[:, conservative_indices], y_train)
        active_results[name] = evaluate(model, validation_array[:, conservative_indices], y_test, legitimate_sampling_rate=evaluation_sampling_rate)
    best_name = max(active_results, key=lambda name: (active_results[name]["population_corrected"]["pr_auc"], active_results[name]["population_corrected"]["recall"], -active_results[name]["business_cost"]))
    final_test = evaluate(active_models[best_name], final_array[:, conservative_indices], final_y, threshold=active_results[best_name]["threshold"], legitimate_sampling_rate=evaluation_sampling_rate)

    credibility = credibility_analysis(benchmark_models[benchmark_best_name], x_train, y_train, x_test, y_test, final_x, final_y, feature_names, evaluation_sampling_rate)
    active_probabilities = active_models[best_name].predict_proba(final_array[:, conservative_indices])[:, 1]
    benchmark_probabilities = benchmark_models[benchmark_best_name].predict_proba(final_array)[:, 1]
    active_alerts = active_probabilities >= active_results[best_name]["threshold"]
    benchmark_alerts = benchmark_probabilities >= benchmark_results[benchmark_best_name]["threshold"]
    alert_comparison = {
        "evaluated_rows": len(final_y),
        "active_alerts": int(active_alerts.sum()),
        "benchmark_alerts": int(benchmark_alerts.sum()),
        "both_alert": int(np.logical_and(active_alerts, benchmark_alerts).sum()),
        "active_only": int(np.logical_and(active_alerts, ~benchmark_alerts).sum()),
        "benchmark_only": int(np.logical_and(~active_alerts, benchmark_alerts).sum()),
        "both_clear": int(np.logical_and(~active_alerts, ~benchmark_alerts).sum()),
    }
    artifact = {"model": active_models[best_name], "model_name": best_name, "version": version, "threshold": active_results[best_name]["threshold"], "feature_names": conservative_names, "feature_indices": conservative_indices, "dataset_kind": dataset_kind, "deployment_status": "conservative_active"}
    benchmark_artifact = {"model": benchmark_models[benchmark_best_name], "model_name": benchmark_best_name, "version": version, "threshold": benchmark_results[benchmark_best_name]["threshold"], "feature_names": feature_names, "feature_indices": list(range(len(feature_names))), "dataset_kind": dataset_kind, "deployment_status": "experimental_non_deployable"}
    report = {"selected_model": best_name, "model_version": version, "model_status": "conservative_active", "excluded_features": ["log_origin_balance", "log_destination_balance", "origin_balance_ratio"], "dataset_kind": dataset_kind, "dataset_scope": dataset_scope, "dataset_source": source, "dataset_size": dataset_size, "fraud_rate": round(sum(all_labels) / len(all_labels), 4), "selection_metric": "population_corrected.pr_auc", "false_negative_cost": 20, "models": active_results, "final_test": final_test, "benchmark_experimental": {"selected_model": benchmark_best_name, "status": "non_deployable_paysim_benchmark", "models": benchmark_results, "final_test": benchmark_final}, "alert_comparison": alert_comparison, "source_metadata": source_metadata, "credibility_analysis": credibility}
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, ARTIFACTS_DIR / "model.joblib")
    joblib.dump(benchmark_artifact, ARTIFACTS_DIR / "benchmark_model.joblib")
    (ARTIFACTS_DIR / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    reports_dir = ARTIFACTS_DIR / "reports"
    reports_dir.mkdir(exist_ok=True)
    (reports_dir / f"{dataset_scope}-latest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (reports_dir / f"{dataset_scope}-{version}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Entraîner et comparer les modèles Sentinel")
    parser.add_argument("--csv", help="CSV contenant les huit variables et la colonne is_fraud")
    parser.add_argument("--paysim-dir", help="Dossier contenant transactions.csv, train.csv, val.csv et test.csv")
    parser.add_argument("--paysim-full", help="CSV PaySim complet au format original")
    parser.add_argument("--legitimate-rate", type=float, default=0.02, help="Part des opérations légitimes conservée (défaut : 0.02)")
    arguments = parser.parse_args()
    if sum(bool(value) for value in (arguments.csv, arguments.paysim_dir, arguments.paysim_full)) > 1:
        parser.error("Utilisez une seule source de données")
    summary = train(arguments.csv, arguments.paysim_dir, arguments.paysim_full, arguments.legitimate_rate)
    selected = summary["selected_model"]
    print(json.dumps({"selected_model": selected, **summary["models"][selected]}, indent=2))
