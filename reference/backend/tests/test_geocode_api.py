import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.providers import ors
from app.providers.retry import ProviderError

client = TestClient(app)  # no DB involved, doesn't need the db_session-backed fixture


def test_fr1_geocode_endpoint_returns_places(monkeypatch):
    monkeypatch.setattr(
        ors, "geocode", lambda query: [ors.Place(label="Ouray, CO, USA", lat=38.021273, lon=-107.669401)]
    )

    response = client.get("/api/v1/geocode", params={"q": "Ouray"})

    assert response.status_code == 200
    assert response.json() == [{"label": "Ouray, CO, USA", "lat": 38.021273, "lon": -107.669401}]


def test_geocode_endpoint_returns_an_empty_list_for_no_matches(monkeypatch):
    monkeypatch.setattr(ors, "geocode", lambda query: [])

    response = client.get("/api/v1/geocode", params={"q": "zzznonsensequeryxyz123"})

    assert response.status_code == 200
    assert response.json() == []


def test_geocode_query_too_short_is_rejected_before_touching_ors(monkeypatch):
    called = []
    monkeypatch.setattr(ors, "geocode", lambda query: called.append(query))

    response = client.get("/api/v1/geocode", params={"q": "a"})

    assert response.status_code == 422  # Pydantic validation (min_length=2), not a 500 or a provider call
    assert called == []


def test_geocode_provider_error_returns_502(monkeypatch):
    def raise_provider_error(query):
        raise ProviderError("ORS returned 503")

    monkeypatch.setattr(ors, "geocode", raise_provider_error)

    response = client.get("/api/v1/geocode", params={"q": "Ouray"})

    assert response.status_code == 502
    assert response.json()["detail"]["error"]["code"] == "PROVIDER_ERROR"
