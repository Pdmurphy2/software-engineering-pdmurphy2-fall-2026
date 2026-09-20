from datetime import UTC, datetime, timedelta

from app.db.models import ForecastCache
from app.providers import open_meteo
from app.weather import forecast_service


def _fake_forecast(lat: float, lon: float) -> open_meteo.Forecast:
    return open_meteo.Forecast(
        lat=lat,
        lon=lon,
        elevation_m=1000.0,
        times=[datetime(2026, 9, 20, 8, 0, tzinfo=UTC)],
        series={"temperature_2m": [20.0]},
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
