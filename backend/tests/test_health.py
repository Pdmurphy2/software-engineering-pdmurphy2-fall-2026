from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_reports_ok_when_database_is_reachable():
    # Not tied to a specific FR-ID: this proves the skeleton (app boots, DB
    # connection works), not a user-facing requirement.
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
