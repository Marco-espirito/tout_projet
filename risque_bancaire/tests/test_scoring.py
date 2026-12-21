from app.scoring import score_transaction
from ml.predict import explain_active_prediction, hybrid_score_transaction, load_artifact


def test_suspicious_transaction_scores_higher_than_normal_transaction():
    base = {
        "amount": 50,
        "customer_average": 80,
        "transactions_10m": 1,
        "new_device": False,
        "foreign_country": False,
        "distance_from_home_km": 12,
        "merchant_risk": 0.1,
        "hour": 14,
        "card_present": True,
    }
    suspicious = {
        **base,
        "amount": 1600,
        "transactions_10m": 8,
        "new_device": True,
        "foreign_country": True,
        "distance_from_home_km": 3200,
        "merchant_risk": 0.91,
        "hour": 2,
        "card_present": False,
    }
    normal_score, normal_level, _ = score_transaction(base)
    fraud_score, fraud_level, signals = score_transaction(suspicious)
    assert normal_score < 35
    assert normal_level == "low"
    assert fraud_score >= 80
    assert fraud_level == "critical"
    assert len(signals) >= 6


def test_score_is_bounded():
    score, _, _ = score_transaction({"amount": 0, "customer_average": 1})
    assert 0 <= score <= 100


def test_active_conservative_model_uses_explicit_feature_indices():
    artifact = load_artifact()
    if artifact and artifact.get("dataset_kind") == "paysim":
        assert artifact["deployment_status"] == "conservative_active"
        assert len(artifact["feature_indices"]) == len(artifact["feature_names"])
        assert not {"log_origin_balance", "log_destination_balance", "origin_balance_ratio"}.intersection(artifact["feature_names"])
        score, level, signals = hybrid_score_transaction({"step": 12, "trans_type": "PAYMENT", "amount": 80, "old_balance_orig": 500, "old_balance_dest": 1000, "customer_average": 100})
        assert 1 <= score <= 99
        assert level in {"low", "medium", "high", "critical"}
        assert signals[0]["code"] == "ml_probability"


def test_local_explanation_has_ranked_business_contributors():
    if load_artifact() is None:
        return
    explanation = explain_active_prediction({
        "step": 2, "trans_type": "TRANSFER", "amount": 4000,
        "old_balance_orig": 5000, "old_balance_dest": 100,
    })
    assert explanation["available"] is True
    assert explanation["method"] == "one_feature_neutralization"
    assert 0 <= explanation["probability"] <= 1
    assert 1 <= len(explanation["contributors"]) <= 5
    assert all("label" in item and "delta_points" in item for item in explanation["contributors"])
    assert "causalité" in explanation["warning"]
