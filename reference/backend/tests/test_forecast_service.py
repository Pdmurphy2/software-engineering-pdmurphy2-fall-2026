from datetime import UTC, datetime, timedelta

from app.db.models import ForecastCache
from app.providers import open_meteo
from app.providers.retry import ProviderError
from app.weather import forecast_service


def _fake_forecast(lat: float, lon: float) -> open_meteo.Forecast:
    """Build a minimal serializable forecast for cache tests; it is not a full scoring fixture."""
    return open_meteo.Forecast(
        lat=lat,
        lon=lon,
        elevation_m=1000.0,
        times=[datetime(2026, 9, 20, 8, 0, tzinfo=UTC)],
        series={"temperature_2m": [20.0]},
        fetched_at=datetime.now(UTC),
    )


def test_fr53_second_call_for_the_same_cell_hits_the_cache(monkeypatch, db_session):
    provider_calls = []
    monkeypatch.setattr(
        forecast_service.open_meteo,
        "get_forecasts",
        lambda cells: provider_calls.append(cells) or [_fake_forecast(*cell) for cell in cells],
    )

    forecast_service.get_forecasts([(39.5, -106.0)], db_session)
    forecast_service.get_forecasts([(39.5, -106.0)], db_session)

    assert len(provider_calls) == 1  # the second call was served from cache, not fetched again


def test_nearby_checkpoints_share_one_cell_and_one_fetch(monkeypatch, db_session):
    provider_calls = []
    monkeypatch.setattr(
        forecast_service.open_meteo,
        "get_forecasts",
        lambda cells: provider_calls.append(cells) or [_fake_forecast(*cell) for cell in cells],
    )

    # ~0.4km apart, well inside one 0.02deg (~2km) cell
    result = forecast_service.get_forecasts([(39.500, -106.000), (39.503, -106.002)], db_session)

    assert len(provider_calls) == 1
    assert len(provider_calls[0]) == 1  # one cell requested, not two
    assert len(result) == 2  # but every input coordinate still gets its own entry


def test_expired_cache_entry_is_not_trusted(monkeypatch, db_session):
    expired_row = ForecastCache(
        cell_key="39.50,-106.00",
        source="open-meteo",
        series={"elevation_m": 1000.0, "time": ["2026-09-20T08:00:00+00:00"], "temperature_2m": [20.0]},
        fetched_at=datetime.now(UTC) - timedelta(hours=2),
        expires_at=datetime.now(UTC) - timedelta(hours=1),  # already expired
    )
    db_session.merge(expired_row)
    db_session.flush()  # make it visible to the query below, without committing

    provider_calls = []
    monkeypatch.setattr(
        forecast_service.open_meteo,
        "get_forecasts",
        lambda cells: provider_calls.append(cells) or [_fake_forecast(*cell) for cell in cells],
    )

    forecast_service.get_forecasts([(39.5, -106.0)], db_session)

    assert len(provider_calls) == 1  # expired row wasn't trusted; refetched instead


def test_every_input_coordinate_gets_a_result_even_when_cells_collide(monkeypatch, db_session):
    monkeypatch.setattr(
        forecast_service.open_meteo, "get_forecasts", lambda cells: [_fake_forecast(*cell) for cell in cells]
    )

    checkpoint_coords = [(39.500, -106.000), (39.501, -106.001), (39.700, -106.500)]
    result = forecast_service.get_forecasts(checkpoint_coords, db_session)

    assert set(result.keys()) == set(checkpoint_coords)


def test_distinct_cells_share_one_batch_and_keep_their_forecasts_matched(monkeypatch, db_session):
    provider_calls = []

    def fetch_forecasts(cells):
        provider_calls.append(cells)
        return [_fake_forecast(*cell) for cell in cells]

    monkeypatch.setattr(forecast_service.open_meteo, "get_forecasts", fetch_forecasts)
    checkpoint_coords = [(40.0, -105.0), (39.5, -106.0), (40.0, -105.0)]

    result = forecast_service.get_forecasts(checkpoint_coords, db_session)

    assert len(provider_calls) == 1
    assert sorted(provider_calls[0]) == [(39.5, -106.0), (40.0, -105.0)]
    assert set(result) == set(checkpoint_coords)
    for coordinate in set(checkpoint_coords):
        forecast = result[coordinate]
        assert forecast is not None
        assert (forecast.lat, forecast.lon) == coordinate


def test_a_cache_hit_preserves_forecast_times_elevation_and_variable_arrays(monkeypatch, db_session):
    coordinate = (39.5, -106.0)
    source_forecast = _fake_forecast(*coordinate)
    source_forecast.series["temperature_2m"] = [None]
    source_forecast.series["wind_gusts_10m"] = [0.0]
    provider_calls = []

    def fetch_forecasts(cells):
        provider_calls.append(cells)
        return [source_forecast]

    monkeypatch.setattr(forecast_service.open_meteo, "get_forecasts", fetch_forecasts)

    forecast_service.get_forecasts([coordinate], db_session)
    cached_forecast = forecast_service.get_forecasts([coordinate], db_session)[coordinate]

    assert len(provider_calls) == 1
    assert cached_forecast is not None
    assert cached_forecast.times == source_forecast.times
    assert cached_forecast.elevation_m == source_forecast.elevation_m
    assert cached_forecast.series == source_forecast.series


def test_fr28_a_cache_hit_reports_the_original_fetch_time_not_now(db_session):
    # An older, still-valid row must retain its timestamp when read from cache (FR-28).
    # Background: CODE_NOTES.md#forecast-caching.
    original_fetched_at = datetime.now(UTC) - timedelta(minutes=20)
    cached_row = ForecastCache(
        cell_key="39.50,-106.00",
        source="open-meteo",
        series={"elevation_m": 1000.0, "time": ["2026-09-20T08:00:00+00:00"], "temperature_2m": [20.0]},
        fetched_at=original_fetched_at,
        expires_at=datetime.now(UTC) + timedelta(minutes=40),  # still valid -- a real cache hit
    )
    db_session.merge(cached_row)
    db_session.flush()

    result = forecast_service.get_forecasts([(39.5, -106.0)], db_session)

    assert result[(39.5, -106.0)].fetched_at == original_fetched_at  # not a fresh "now"


def test_provider_failure_degrades_to_none_instead_of_raising(monkeypatch, db_session):
    # NFR-4: a weather-provider outage degrades the affected checkpoints
    # to Unknown rather than failing the whole trip
    def failing_fetch(cells):
        raise ProviderError("Open-Meteo returned 503")

    monkeypatch.setattr(forecast_service.open_meteo, "get_forecasts", failing_fetch)

    result = forecast_service.get_forecasts([(39.5, -106.0)], db_session)

    assert result == {(39.5, -106.0): None}


def test_provider_failure_does_not_affect_already_cached_cells(monkeypatch, db_session):
    monkeypatch.setattr(
        forecast_service.open_meteo, "get_forecasts", lambda cells: [_fake_forecast(*cell) for cell in cells]
    )
    forecast_service.get_forecasts([(39.5, -106.0)], db_session)  # warms the cache for this one cell

    def failing_fetch(cells):
        raise ProviderError("Open-Meteo returned 503")

    monkeypatch.setattr(forecast_service.open_meteo, "get_forecasts", failing_fetch)
    result = forecast_service.get_forecasts([(39.5, -106.0), (40.0, -105.0)], db_session)

    assert result[(39.5, -106.0)] is not None  # served from cache -- unaffected by the outage
    assert result[(40.0, -105.0)] is None  # this one needed a live fetch, which failed
