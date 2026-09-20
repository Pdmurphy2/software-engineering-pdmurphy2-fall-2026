from datetime import UTC, datetime, timedelta

from app.db.models import ForecastCache
from app.providers import open_meteo
from app.providers.retry import ProviderError
from app.weather import forecast_service


def _fake_forecast(lat: float, lon: float) -> open_meteo.Forecast:
    return open_meteo.Forecast(
        lat=lat,
        lon=lon,
        elevation_m=1000.0,
        times=[datetime(2026, 9, 20, 8, 0, tzinfo=UTC)],
        series={"temperature_2m": [20.0]},
        fetched_at=datetime.now(UTC),
    )


def test_fr53_second_call_for_the_same_cell_hits_the_cache(monkeypatch, db_session):
    calls = []
    monkeypatch.setattr(
        forecast_service.open_meteo,
        "get_forecasts",
        lambda cells: calls.append(cells) or [_fake_forecast(*c) for c in cells],
    )

    forecast_service.get_forecasts([(39.5, -106.0)], db_session)
    forecast_service.get_forecasts([(39.5, -106.0)], db_session)

    assert len(calls) == 1  # the second call was served from cache, not fetched again


def test_nearby_checkpoints_share_one_cell_and_one_fetch(monkeypatch, db_session):
    calls = []
    monkeypatch.setattr(
        forecast_service.open_meteo,
        "get_forecasts",
        lambda cells: calls.append(cells) or [_fake_forecast(*c) for c in cells],
    )

    # ~0.4km apart, well inside one 0.02deg (~2km) cell
    result = forecast_service.get_forecasts([(39.500, -106.000), (39.503, -106.002)], db_session)

    assert len(calls) == 1
    assert len(calls[0]) == 1  # one cell requested, not two
    assert len(result) == 2  # but every input coordinate still gets its own entry


def test_expired_cache_entry_is_not_trusted(monkeypatch, db_session):
    stale = ForecastCache(
        cell_key="39.50,-106.00",
        source="open-meteo",
        series={"elevation_m": 1000.0, "time": ["2026-09-20T08:00:00+00:00"], "temperature_2m": [20.0]},
        fetched_at=datetime.now(UTC) - timedelta(hours=2),
        expires_at=datetime.now(UTC) - timedelta(hours=1),  # already expired
    )
    db_session.merge(stale)
    db_session.flush()  # make it visible to the query below, without committing

    calls = []
    monkeypatch.setattr(
        forecast_service.open_meteo,
        "get_forecasts",
        lambda cells: calls.append(cells) or [_fake_forecast(*c) for c in cells],
    )

    forecast_service.get_forecasts([(39.5, -106.0)], db_session)

    assert len(calls) == 1  # expired row wasn't trusted; refetched instead


def test_every_input_coordinate_gets_a_result_even_when_cells_collide(monkeypatch, db_session):
    monkeypatch.setattr(
        forecast_service.open_meteo, "get_forecasts", lambda cells: [_fake_forecast(*c) for c in cells]
    )

    coords = [(39.500, -106.000), (39.501, -106.001), (39.700, -106.500)]
    result = forecast_service.get_forecasts(coords, db_session)

    assert set(result.keys()) == set(coords)


def test_fr28_a_cache_hit_reports_the_original_fetch_time_not_now(db_session):
    # FR-28 is "the time the forecast was *retrieved*" -- a cache hit's
    # whole point is that it wasn't just retrieved. If _deserialize used
    # datetime.now() instead of the row's own fetched_at, every other test
    # here would still pass and this would be silently wrong on the common
    # path (once the cache is warm, most requests are cache hits).
    original_fetch = datetime.now(UTC) - timedelta(minutes=20)
    cached = ForecastCache(
        cell_key="39.50,-106.00",
        source="open-meteo",
        series={"elevation_m": 1000.0, "time": ["2026-09-20T08:00:00+00:00"], "temperature_2m": [20.0]},
        fetched_at=original_fetch,
        expires_at=datetime.now(UTC) + timedelta(minutes=40),  # still valid -- a real cache hit
    )
    db_session.merge(cached)
    db_session.flush()

    result = forecast_service.get_forecasts([(39.5, -106.0)], db_session)

    assert result[(39.5, -106.0)].fetched_at == original_fetch  # not a fresh "now"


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
        forecast_service.open_meteo, "get_forecasts", lambda cells: [_fake_forecast(*c) for c in cells]
    )
    forecast_service.get_forecasts([(39.5, -106.0)], db_session)  # warms the cache for this one cell

    def failing_fetch(cells):
        raise ProviderError("Open-Meteo returned 503")

    monkeypatch.setattr(forecast_service.open_meteo, "get_forecasts", failing_fetch)
    result = forecast_service.get_forecasts([(39.5, -106.0), (40.0, -105.0)], db_session)

    assert result[(39.5, -106.0)] is not None  # served from cache -- unaffected by the outage
    assert result[(40.0, -105.0)] is None  # this one needed a live fetch, which failed
