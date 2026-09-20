"""Shared test data builders — not fixtures (those live in conftest.py),
just plain functions imported directly where needed. Extracted here once
both test_trip_planner.py and test_trips_api.py needed the same routes
and forecasts.
"""

from datetime import UTC, datetime, timedelta

from app.providers import ors
from app.providers.open_meteo import Forecast

DEPARTURE = datetime(2026, 9, 20, 8, 0, tzinfo=UTC)


def forecast_times(start_offset_min: int = -60, end_offset_min: int = 1200) -> list[datetime]:
    # offsets must be multiples of 15 -- DEPARTURE sits exactly on a
    # 15-minute mark, and window.evaluate rounds ETAs to that same grid,
    # so a misaligned offset here would make every lookup miss
    assert start_offset_min % 15 == 0 and end_offset_min % 15 == 0
    return [DEPARTURE + timedelta(minutes=m) for m in range(start_offset_min, end_offset_min, 15)]


def clear_forecast(lat: float, lon: float, weather_code: int = 0) -> Forecast:
    times = forecast_times()
    n = len(times)
    return Forecast(
        lat=lat,
        lon=lon,
        elevation_m=2000.0,
        times=times,
        series={
            "weather_code": [weather_code] * n,
            "temperature_2m": [15.0] * n,
            "precipitation": [0.0] * n,
            "wind_gusts_10m": [10.0] * n,
            "visibility": [20000.0] * n,
        },
        fetched_at=datetime.now(UTC),
    )


def long_hiking_route() -> ors.Route:
    # ~5.5km, flat -- around an hour of hiking at Tobler's ~5km/h flat
    # baseline, enough distance for several 15-minute checkpoints
    geometry = [(-107.0, 38.0, 100.0), (-107.0, 38.05, 100.0)]
    return ors.Route(geometry=geometry, distance_m=0.0, duration_s=0.0, steps=[])


def driving_route() -> ors.Route:
    geometry = [(-107.0, 38.0, None), (-107.0, 38.01, None), (-107.0, 38.02, None)]
    steps = [ors.Step(distance_m=2000.0, duration_s=200.0, way_points=(0, 2))]
    return ors.Route(geometry=geometry, distance_m=2000.0, duration_s=200.0, steps=steps)
