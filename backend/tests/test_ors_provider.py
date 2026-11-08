import json
from pathlib import Path

import httpx
import pytest

from app.providers import ors

FIXTURES = Path(__file__).parent / "fixtures"


def _load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def test_fr10_hiking_route_includes_elevation(monkeypatch):
    fixture = _load_fixture("ors_hiking_route.json")
    monkeypatch.setattr(ors.httpx, "post", lambda *a, **k: httpx.Response(200, json=fixture))

    route = ors.get_route(origin=(-107.882607, 38.483141), destination=(-107.879, 38.464696), mode="hiking")

    assert route.distance_m == pytest.approx(3055.2)
    assert route.geometry[0][2] is not None  # elevation present


def test_fr8_driving_route_includes_steps_for_the_time_model(monkeypatch):
    fixture = _load_fixture("ors_driving_route.json")
    monkeypatch.setattr(ors.httpx, "post", lambda *a, **k: httpx.Response(200, json=fixture))

    route = ors.get_route(origin=(-107.8762, 38.4783), destination=(-107.7563, 38.1567), mode="driving")

    assert route.distance_m == pytest.approx(43761.3)
    assert len(route.steps) == 13
    assert route.geometry[0][2] is None  # no elevation requested for driving


@pytest.mark.parametrize("mode, profile", [("driving", "driving-car"), ("hiking", "foot-hiking")])
def test_routes_use_the_current_heigit_endpoint(monkeypatch, mode, profile):
    fixture = _load_fixture("ors_driving_route.json" if mode == "driving" else "ors_hiking_route.json")
    requested_calls = []

    def capture_post(url, **kwargs):
        requested_calls.append((url, kwargs))
        return httpx.Response(200, json=fixture)

    monkeypatch.setattr(ors.settings, "ors_api_key", "example-api-key")
    monkeypatch.setattr(ors.httpx, "post", capture_post)

    ors.get_route(origin=(-107.0, 38.0), destination=(-107.1, 38.1), mode=mode)

    expected_body = {"coordinates": [[-107.0, 38.0], [-107.1, 38.1]]}
    if mode == "hiking":
        expected_body["elevation"] = True

    assert requested_calls == [
        (
            f"https://api.heigit.org/openrouteservice/v2/directions/{profile}/geojson",
            {"json": expected_body, "headers": {"Authorization": "example-api-key"}, "timeout": 10.0},
        )
    ]


def test_route_not_found_raises_instead_of_a_generic_error(monkeypatch):
    # design.md §3 failure policy: routing failure is a real error, not a
    # partial result — this is what makes that possible upstream
    fixture = _load_fixture("ors_route_not_found.json")
    monkeypatch.setattr(ors.httpx, "post", lambda *a, **k: httpx.Response(404, json=fixture))

    with pytest.raises(ors.RouteNotFoundError) as error:
        ors.get_route(origin=(-107.807, 38.036), destination=(-107.807, 37.9925), mode="hiking")

    assert str(error.value) == fixture["error"]["message"]


def test_fr54_retries_transient_errors_then_succeeds(monkeypatch):
    fixture = _load_fixture("ors_hiking_route.json")
    responses = iter([httpx.Response(503), httpx.Response(503), httpx.Response(200, json=fixture)])
    monkeypatch.setattr(ors.httpx, "post", lambda *a, **k: next(responses))
    # retry.py owns the sleep call now (shared with Open-Meteo) -- patch where it's actually used.
    monkeypatch.setattr("app.providers.retry.time.sleep", lambda seconds: None)

    route = ors.get_route(origin=(-107.882607, 38.483141), destination=(-107.879, 38.464696), mode="hiking")

    assert route.distance_m == pytest.approx(3055.2)


def test_fr54_gives_up_after_max_retries(monkeypatch):
    monkeypatch.setattr(ors.httpx, "post", lambda *a, **k: httpx.Response(503))
    monkeypatch.setattr("app.providers.retry.time.sleep", lambda seconds: None)

    with pytest.raises(ors.ProviderError):
        ors.get_route(origin=(-107.882607, 38.483141), destination=(-107.879, 38.464696), mode="hiking")


def test_fr1_geocode_returns_real_places_with_label_lat_lon(monkeypatch):
    fixture = _load_fixture("ors_geocode_ouray.json")
    monkeypatch.setattr(ors.httpx, "get", lambda *a, **k: httpx.Response(200, json=fixture))

    places = ors.geocode("Ouray, CO")

    assert len(places) == 2
    assert places[0].label == "Ouray County, CO, USA"
    assert places[0].lon == pytest.approx(-107.73885)
    assert places[0].lat == pytest.approx(38.163472)


def test_geocode_uses_the_current_heigit_endpoint(monkeypatch):
    requested_calls = []

    def capture_get(url, **kwargs):
        requested_calls.append((url, kwargs))
        return httpx.Response(200, json=_load_fixture("ors_geocode_ouray.json"))

    monkeypatch.setattr(ors.settings, "ors_api_key", "example-api-key")
    monkeypatch.setattr(ors.httpx, "get", capture_get)

    ors.geocode("Ouray, CO")

    assert requested_calls == [
        (
            "https://api.heigit.org/pelias/v1/search",
            {
                "params": {
                    "api_key": "example-api-key",
                    "text": "Ouray, CO",
                    "boundary.country": "US",
                    "size": 5,
                },
                "timeout": 10.0,
            },
        )
    ]


def test_geocode_returns_an_empty_list_when_ors_finds_no_matches(monkeypatch):
    # ORS returns 200 with an empty features array for "no results" -- not
    # a 404. A real, recorded response, not an assumption about the shape.
    fixture = _load_fixture("ors_geocode_no_results.json")
    monkeypatch.setattr(ors.httpx, "get", lambda *a, **k: httpx.Response(200, json=fixture))

    assert ors.geocode("zzznonsensequeryxyz123") == []
