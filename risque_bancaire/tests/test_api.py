from fastapi.testclient import TestClient

from app.database import SessionLocal, Transaction
from app.main import app


client = TestClient(app)


def login_headers(username: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


ANALYST_HEADERS = login_headers("analyste", "sentinel2026")
ADMIN_HEADERS = login_headers("admin", "admin2026")


def test_health_check_includes_database():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "reachable"}


def test_refresh_token_is_rotated_and_cannot_be_reused():
    login = client.post("/api/auth/login", json={"username": "analyste", "password": "sentinel2026"}).json()
    response = client.post("/api/auth/refresh", json={"refresh_token": login["refresh_token"]})
    assert response.status_code == 200
    assert response.json()["refresh_token"] != login["refresh_token"]
    assert client.post("/api/auth/refresh", json={"refresh_token": login["refresh_token"]}).status_code == 401


def test_login_attempts_are_rate_limited():
    statuses = [client.post("/api/auth/login", json={"username": "rate-limit-target", "password": "incorrect"}).status_code for _ in range(6)]
    assert statuses[:5] == [401] * 5
    assert statuses[5] == 429


def test_review_is_persisted_and_reflected_in_metrics():
    client.post("/api/reset", headers=ADMIN_HEADERS)
    transaction = client.get("/api/transactions", headers=ANALYST_HEADERS).json()["items"][0]

    response = client.patch(
        f"/api/transactions/{transaction['id']}/review",
        json={"decision": "fraud", "note": "Vérification de persistance"},
        headers=ANALYST_HEADERS,
    )
    assert response.status_code == 200

    with SessionLocal() as session:
        saved = session.get(Transaction, transaction["id"])
        assert saved is not None
        assert saved.decision == "fraud"
        assert saved.review_note == "Vérification de persistance"

    assert client.get("/api/metrics", headers=ANALYST_HEADERS).json()["reviewed"] == 1
    client.post("/api/reset", headers=ADMIN_HEADERS)


def test_unknown_transaction_returns_404():
    response = client.get("/api/transactions/TX-UNKNOWN", headers=ANALYST_HEADERS)
    assert response.status_code == 404


def test_model_metrics_are_exposed():
    response = client.get("/api/model/metrics", headers=ANALYST_HEADERS)
    assert response.status_code == 200
    payload = response.json()
    assert payload["selected_model"] in payload["models"]
    assert payload["selection_metric"] in {"pr_auc", "population_corrected.pr_auc"}


def test_customer_profile_aggregates_transaction_history():
    client.post("/api/reset", headers=ADMIN_HEADERS)
    transaction = client.get("/api/transactions", headers=ANALYST_HEADERS).json()["items"][0]
    response = client.get(f"/api/customers/{transaction['customer']}/profile", headers=ANALYST_HEADERS)
    assert response.status_code == 200
    profile = response.json()
    assert profile["transaction_count"] >= 2
    assert profile["average_amount"] > 0
    assert profile["countries"]


def test_unknown_customer_returns_404():
    assert client.get("/api/customers/Client%20UNKNOWN/profile", headers=ANALYST_HEADERS).status_code == 404


def test_authentication_and_roles_are_enforced():
    assert client.get("/api/transactions").status_code == 401
    assert client.post("/api/auth/login", json={"username": "analyste", "password": "incorrect"}).status_code == 401
    assert client.post("/api/reset", headers=ANALYST_HEADERS).status_code == 403
    assert client.get("/api/audit", headers=ANALYST_HEADERS).status_code == 403


def test_review_creates_an_audit_event():
    client.post("/api/reset", headers=ADMIN_HEADERS)
    transaction = client.get("/api/transactions", headers=ANALYST_HEADERS).json()["items"][0]
    client.patch(f"/api/transactions/{transaction['id']}/review", json={"decision": "legitimate", "note": "Contrôle terminé"}, headers=ANALYST_HEADERS)
    events = client.get("/api/audit", headers=ADMIN_HEADERS).json()["items"]
    assert any(event["action"] == "transaction.review" and event["username"] == "analyste" for event in events)


def test_case_can_be_assigned_prioritized_commented_and_closed():
    client.post("/api/reset", headers=ADMIN_HEADERS)
    transaction = client.get("/api/transactions", headers=ADMIN_HEADERS).json()["items"][0]
    response = client.patch(f"/api/transactions/{transaction['id']}/workflow", json={"assigned_to": "admin", "priority": "critical", "status": "in_progress"}, headers=ADMIN_HEADERS)
    assert response.status_code == 200
    assert response.json()["assigned_to"] == "admin"
    assert response.json()["case_status"] == "in_progress"
    assert response.json()["first_assigned_at"] is not None

    comment = client.post(f"/api/transactions/{transaction['id']}/comments", json={"body": "Appel du client en cours"}, headers=ADMIN_HEADERS)
    assert comment.status_code == 201
    details = client.get(f"/api/transactions/{transaction['id']}/case", headers=ADMIN_HEADERS).json()
    assert details["comments"][0]["body"] == "Appel du client en cours"
    assert any(event["event_type"] == "workflow.updated" for event in details["history"])

    client.patch(f"/api/transactions/{transaction['id']}/review", json={"decision": "fraud", "note": "Confirmée"}, headers=ADMIN_HEADERS)
    closed = client.get(f"/api/transactions/{transaction['id']}", headers=ADMIN_HEADERS).json()
    assert closed["case_status"] == "closed"
    assert closed["resolved_at"] is not None


def test_case_filters_and_operational_metrics_are_exposed():
    payload = client.get("/api/transactions?case_status=closed&assigned_to=admin&priority=critical", headers=ADMIN_HEADERS).json()
    assert payload["count"] >= 1
    metrics = client.get("/api/metrics", headers=ADMIN_HEADERS).json()
    assert {"unassigned_alerts", "average_assignment_minutes", "average_resolution_minutes", "overdue_cases", "confirmed_fraud_rate"}.issubset(metrics)


def test_invalid_case_transition_is_rejected():
    transaction = client.get("/api/transactions?case_status=closed", headers=ADMIN_HEADERS).json()["items"][0]
    response = client.patch(f"/api/transactions/{transaction['id']}/workflow", json={"status": "new"}, headers=ADMIN_HEADERS)
    assert response.status_code == 409
