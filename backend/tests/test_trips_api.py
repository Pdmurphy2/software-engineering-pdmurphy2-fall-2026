import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.main import app
from app.planning import trip_planner
from app.providers import ors
from app.providers.ors import RouteNotFoundError
from app.providers.retry import ProviderError
from app.weather import forecast_service
from tests.factories import DEPARTURE, clear_forecast, long_hiking_route


@pytest.fixture
def client(db_session):
    # override the app's real get_db with the test's rollback-based
    # session, so requests through this client don't actually commit —
    # same isolation guarantee as every other DB-touching test
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def _plan_request(mode: str = "hiking", out_and_back: bool = False) -> dict:
    return {
        "mode": mode,
        "origin": {"lat": 38.0, "lon": -107.0},
        "destination": {"lat": 38.05, "lon": -107.0},
        "departure_at": DEPARTURE.isoformat(),
        "options": {"pace": "average", "out_and_back": out_and_back},
    }


def _mock_clear(monkeypatch):
    monkeypatch.setattr(trip_planner.ors, "get_route", lambda **kwargs: long_hiking_route())
    monkeypatch.setattr(
        forecast_service.open_meteo, "get_forecasts", lambda cells: [clear_forecast(*c) for c in cells]
    )


def test_plan_trip_returns_200_with_a_full_response(monkeypatch, client):
    _mock_clear(monkeypatch)

    response = client.post("/api/v1/trips/plan", json=_plan_request())

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "hiking"
    assert body["summary"]["worst_severity"] == 0
    assert len(body["checkpoints"]) >= 3


def test_route_geometry_matches_origin_and_destination(monkeypatch, client):
    _mock_clear(monkeypatch)

    response = client.post("/api/v1/trips/plan", json=_plan_request())

    body = response.json()
    assert body["route"]["type"] == "LineString"
    first_point, last_point = body["route"]["coordinates"][0], body["route"]["coordinates"][-1]
    # coordinates are [lon, lat] (GeoJSON order) -- the request's origin
    # was (lat 38.0, lon -107.0)
    assert first_point == [-107.0, 38.0]
    assert last_point == [-107.0, 38.05]


def test_origin_lat_lon_is_translated_to_lon_lat_for_the_route_call(monkeypatch, client):
    # the request is user-facing (lat, lon); trip_planner/ORS expect
    # (lon, lat) -- catch a regression on that swap directly, not just by
    # the trip happening to come out right
    captured = {}

    def capture_route(origin, destination, mode):
        captured["origin"] = origin
        captured["destination"] = destination
        return long_hiking_route()

    monkeypatch.setattr(trip_planner.ors, "get_route", capture_route)
    monkeypatch.setattr(
        forecast_service.open_meteo, "get_forecasts", lambda cells: [clear_forecast(*c) for c in cells]
    )

    client.post("/api/v1/trips/plan", json=_plan_request())

    assert captured["origin"] == (-107.0, 38.0)  # (lon, lat), not the request's (lat, lon)


def test_route_not_found_returns_400_with_the_documented_error_code(monkeypatch, client):
    def raise_not_found(**kwargs):
        raise RouteNotFoundError("no route between these points")

    monkeypatch.setattr(trip_planner.ors, "get_route", raise_not_found)

    response = client.post("/api/v1/trips/plan", json=_plan_request())

    assert response.status_code == 400
    assert response.json()["detail"]["error"]["code"] == "ROUTE_NOT_FOUND"


def test_route_too_long_returns_400(monkeypatch, client):
    too_long = ors.Route(
        geometry=[(-107.0, 38.0, 100.0), (-107.0, 39.0, 100.0)], distance_m=0.0, duration_s=0.0, steps=[]
    )
    monkeypatch.setattr(trip_planner.ors, "get_route", lambda **kwargs: too_long)

    response = client.post("/api/v1/trips/plan", json=_plan_request())

    assert response.status_code == 400
    assert response.json()["detail"]["error"]["code"] == "ROUTE_TOO_LONG"


def test_out_of_range_latitude_is_rejected(client):
    # found via external audit: an unconstrained lat/lon let the
    # frontend's Number("") == 0 bug (a cleared field silently becoming a
    # real point at 0,0) through as "valid" -- now rejected at the
    # boundary regardless of what produced the bad value
    bad_request = _plan_request()
    bad_request["origin"] = {"lat": 200.0, "lon": -107.0}

    response = client.post("/api/v1/trips/plan", json=bad_request)

    assert response.status_code == 422


def test_out_of_range_longitude_is_rejected(client):
    bad_request = _plan_request()
    bad_request["origin"] = {"lat": 38.0, "lon": 200.0}

    response = client.post("/api/v1/trips/plan", json=bad_request)

    assert response.status_code == 422


def test_invalid_mode_is_rejected_before_touching_any_provider(client):
    bad_request = _plan_request()
    bad_request["mode"] = "flying"

    response = client.post("/api/v1/trips/plan", json=bad_request)

    assert response.status_code == 422  # Pydantic validation, not a 500 or a provider call


def test_departure_at_without_a_timezone_offset_is_assumed_utc(monkeypatch, client):
    # found via external audit, reproduced directly: datetime equality
    # never raises for naive-vs-aware, it just always returns False -- a
    # naive departure_at would make window.evaluate's forecast.times.index
    # lookup miss every slot, silently turning a real "Dangerous" forecast
    # into "Unknown" with no error at all. Same mocked forecast, same
    # clock time, only the presence of the "+00:00" offset differs.
    monkeypatch.setattr(trip_planner.ors, "get_route", lambda **kwargs: long_hiking_route())
    monkeypatch.setattr(
        forecast_service.open_meteo,
        "get_forecasts",
        lambda cells: [clear_forecast(*c, weather_code=95) for c in cells],  # 95 = thunderstorm, severity 4
    )

    request = _plan_request()
    request["departure_at"] = DEPARTURE.replace(tzinfo=None).isoformat()  # no "+00:00" / "Z"

    response = client.post("/api/v1/trips/plan", json=request)

    assert response.status_code == 200
    assert response.json()["summary"]["worst_severity"] == 4  # not None/Unknown


def test_nfr4_weather_provider_outage_still_returns_the_route_not_a_502(monkeypatch, client):
    # NFR-4: "failure of one provider degrades results ... rather than
    # failing the whole request, except for routing, which is required."
    # A successfully-computed route shouldn't be thrown away just because
    # the weather provider is down.
    monkeypatch.setattr(trip_planner.ors, "get_route", lambda **kwargs: long_hiking_route())

    def failing_fetch(cells):
        raise ProviderError("Open-Meteo returned 503")

    monkeypatch.setattr(forecast_service.open_meteo, "get_forecasts", failing_fetch)

    response = client.post("/api/v1/trips/plan", json=_plan_request())

    assert response.status_code == 200
    body = response.json()
    assert body["route"]["coordinates"]  # the route survived the weather outage
    assert len(body["checkpoints"]) > 0
    assert body["summary"]["worst_severity"] is None  # Unknown, never a guessed Clear (FR-56)
    assert body["summary"]["unknown_checkpoints"] == len(body["checkpoints"])
    assert all(cp["weather"]["data_quality"] == "UNAVAILABLE" for cp in body["checkpoints"])


def test_repeated_plan_request_reuses_the_cached_forecast(monkeypatch, client):
    monkeypatch.setattr(trip_planner.ors, "get_route", lambda **kwargs: long_hiking_route())
    calls = []
    monkeypatch.setattr(
        forecast_service.open_meteo,
        "get_forecasts",
        lambda cells: calls.append(cells) or [clear_forecast(*c) for c in cells],
    )

    client.post("/api/v1/trips/plan", json=_plan_request())
    client.post("/api/v1/trips/plan", json=_plan_request())

    assert len(calls) == 1  # second request's checkpoints landed in the same cells, served from cache
