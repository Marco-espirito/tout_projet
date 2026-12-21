from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from ml.monitoring import build_monitoring_report, operational_performance, population_stability_index


def row(index, score=20, decision="review", amount=100):
    return SimpleNamespace(
        occurred_at=datetime.now(timezone.utc) + timedelta(minutes=index), score=score,
        decision=decision, amount=amount, customer_average=100,
        transactions_10m=1, distance_from_home_km=20, merchant_risk=.2,
    )


def test_psi_detects_distribution_change():
    assert population_stability_index([1] * 20, [1] * 20, [0, 2, 10]) == 0
    assert population_stability_index([1] * 20, [8] * 20, [0, 2, 10]) > .25


def test_monitoring_report_tracks_score_and_alert_rate_drift():
    rows = [row(i, 10, amount=100) for i in range(20)] + [row(i + 20, 90, amount=1000) for i in range(20)]
    report = build_monitoring_report(rows)
    assert report["status"] == "drift"
    assert report["alert_rate"]["reference"] == 0
    assert report["alert_rate"]["current"] == 1
    assert {item["code"] for item in report["alerts"]} >= {"score_drift", "alert_rate_change"}


def test_operational_metrics_wait_for_enough_analyst_labels():
    rows = [row(i, 80, "fraud") for i in range(4)] + [row(10, 80, "legitimate")]
    result = operational_performance(rows)
    assert result["precision"] == .8
    assert result["reliable"] is False
    assert result["reviewed_cases"] == 5
