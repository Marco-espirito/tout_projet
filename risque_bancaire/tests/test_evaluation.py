import numpy as np

from ml.evaluation import evaluate_probabilities, population_weights


def test_population_weights_restore_legitimate_distribution():
    weights = population_weights([0, 0, 1], legitimate_sampling_rate=0.1)
    assert weights.tolist() == [10.0, 10.0, 1.0]


def test_population_corrected_precision_is_lower_on_enriched_sample():
    report = evaluate_probabilities([0, 0, 1, 1], [0.8, 0.1, 0.9, 0.7], threshold=0.5, legitimate_sampling_rate=0.1)
    assert report["population_corrected"]["precision"] < report["sampled"]["precision"]
    assert report["precision_recall_curve"]
    assert report["calibration"]["brier_score"] >= 0


def test_fixed_threshold_is_not_optimized_on_final_test():
    report = evaluate_probabilities(np.array([0, 0, 1, 1]), np.array([0.2, 0.4, 0.6, 0.8]), threshold=0.75)
    assert report["threshold"] == 0.75
    assert report["recall"] == 0.5
