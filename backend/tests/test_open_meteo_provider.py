import json
from datetime import timedelta
from pathlib import Path

import httpx
import pytest

from app.providers import open_meteo

FIXTURES = Path(__file__).parent / "fixtures"


def _load_fixture(name: str) -> dict | list:
    return json.loads((FIXTURES / name).read_text())


def test_batched_request_matches_forecasts_to_cells_by_position(monkeypatch):
    # the real recorded response: two distinct cells, but Open-Meteo
    # reports the SAME lat/lon for both (see NOTES.md) — elevation is the
    # only thing in the raw response that actually distinguishes them
    fixture = _load_fixture("open_meteo_batch.json")
    monkeypatch.setattr(open_meteo.httpx, "get", lambda *a, **k: httpx.Response(200, json=fixture))

    forecasts = open_meteo.get_forecasts([(38.48, -107.88), (38.46, -107.87)])

    assert len(forecasts) == 2
    assert forecasts[0].lat == 38.48 and forecasts[0].lon == -107.88
    assert forecasts[1].lat == 38.46 and forecasts[1].lon == -107.87
    # the real signal that these came from different response entries
    assert forecasts[0].elevation_m != forecasts[1].elevation_m


def test_single_location_response_is_normalized_to_a_list(monkeypatch):
    # Open-Meteo returns a bare object (not a list) for exactly one
    # location; get_forecasts should still hand back a one-item list
    fixture = _load_fixture("open_meteo_single.json")
    monkeypatch.setattr(open_meteo.httpx, "get", lambda *a, **k: httpx.Response(200, json=fixture))

    forecasts = open_meteo.get_forecasts([(38.48, -107.88)])

    assert len(forecasts) == 1


def test_batch_request_sends_ordered_coordinates_with_utc_and_a_15_second_timeout(monkeypatch):
    fixture = _load_fixture("open_meteo_batch.json")
    captured = {}

    def capture_request(url, *, params, timeout):
        captured.update(url=url, params=params, timeout=timeout)
        return httpx.Response(200, json=fixture)

    monkeypatch.setattr(open_meteo.httpx, "get", capture_request)

    open_meteo.get_forecasts([(38.48, -107.88), (38.46, -107.87)])

    assert captured["url"] == "https://api.open-meteo.com/v1/forecast"
    assert captured["params"]["latitude"] == "38.48,38.46"
    assert captured["params"]["longitude"] == "-107.88,-107.87"
    assert captured["params"]["timezone"] == "UTC"
    assert captured["timeout"] == 15.0


def test_series_includes_all_requested_variables(monkeypatch):
    fixture = _load_fixture("open_meteo_single.json")
    captured = {}

    def capture_request(*args, **kwargs):
        captured.update(kwargs["params"])
        return httpx.Response(200, json=fixture)

    monkeypatch.setattr(open_meteo.httpx, "get", capture_request)

    forecast = open_meteo.get_forecasts([(38.48, -107.88)])[0]

    expected = {
        "weather_code",
        "temperature_2m",
        "precipitation",
        "wind_speed_10m",
        "wind_gusts_10m",
        "visibility",
        "lightning_potential",
    }
    assert expected == set(forecast.series.keys())
    assert expected == set(captured["minutely_15"].split(","))
    assert len(forecast.times) == len(forecast.series["temperature_2m"])  # every series aligns with times
    assert forecast.times[0].utcoffset() == timedelta(0)


def test_empty_cells_returns_empty_list_without_a_request(monkeypatch):
    def _fail_if_called(*args, **kwargs):
        raise AssertionError("should not have made a request for zero cells")

    monkeypatch.setattr(open_meteo.httpx, "get", _fail_if_called)

    assert open_meteo.get_forecasts([]) == []


def test_fr54_retries_transient_errors_then_succeeds(monkeypatch):
    fixture = _load_fixture("open_meteo_single.json")
    responses = iter([httpx.Response(503), httpx.Response(503), httpx.Response(200, json=fixture)])
    monkeypatch.setattr(open_meteo.httpx, "get", lambda *a, **k: next(responses))
    monkeypatch.setattr("app.providers.retry.time.sleep", lambda seconds: None)

    forecasts = open_meteo.get_forecasts([(38.48, -107.88)])

    assert len(forecasts) == 1


def test_fr54_gives_up_after_max_retries(monkeypatch):
    monkeypatch.setattr(open_meteo.httpx, "get", lambda *a, **k: httpx.Response(503))
    monkeypatch.setattr("app.providers.retry.time.sleep", lambda seconds: None)

    with pytest.raises(open_meteo.ProviderError):
        open_meteo.get_forecasts([(38.48, -107.88)])


def test_forecast_days_requests_8_not_7(monkeypatch):
    # Pin the requested value so it can't silently regress back to 7.
    # Background: CODE_NOTES.md#forecast-coverage-window.
    fixture = _load_fixture("open_meteo_single.json")
    captured = {}

    def _fake_get(*args, **kwargs):
        captured.update(kwargs.get("params", {}))
        return httpx.Response(200, json=fixture)

    monkeypatch.setattr(open_meteo.httpx, "get", _fake_get)

    open_meteo.get_forecasts([(38.48, -107.88)])

    assert captured["forecast_days"] == 8
