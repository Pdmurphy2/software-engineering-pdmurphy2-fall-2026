"""Build reusable route and forecast data for planner and API tests."""

from datetime import UTC, datetime, timedelta

from app.providers import ors
from app.providers.open_meteo import Forecast

DEPARTURE = datetime(2026, 9, 20, 8, 0, tzinfo=UTC)


def forecast_times(start_offset_min: int = -60, end_offset_min: int = 1200) -> list[datetime]:
    """Build quarter-hour UTC slots relative to the fixed DEPARTURE.

    Args:
        start_offset_min: Inclusive first offset in minutes, a multiple of 15.
        end_offset_min: Exclusive end offset in minutes, a multiple of 15.

    Returns:
        Aligned timestamps, or an empty list when the range is empty.

    Raises:
        AssertionError: Either offset is not a multiple of 15.
    """
    # Keep slots on the same quarter-hour grid used by the evaluator.
    assert start_offset_min % 15 == 0 and end_offset_min % 15 == 0
    return [DEPARTURE + timedelta(minutes=offset_minutes) for offset_minutes in range(start_offset_min, end_offset_min, 15)]


def clear_forecast(lat: float, lon: float, weather_code: int = 0) -> Forecast:
    """Build mild weather for one latitude/longitude cell, with an optional weather-code override.

    Measurements span forecast_times(); fetched_at records creation time.
    """
    slot_times = forecast_times()
    slot_count = len(slot_times)
    return Forecast(
        lat=lat,
        lon=lon,
        elevation_m=2000.0,
        times=slot_times,
        series={
            "weather_code": [weather_code] * slot_count,
            "temperature_2m": [15.0] * slot_count,
            "precipitation": [0.0] * slot_count,
            "wind_gusts_10m": [10.0] * slot_count,
            "visibility": [20000.0] * slot_count,
        },
        fetched_at=datetime.now(UTC),
    )


def long_hiking_route() -> ors.Route:
    """Build a flat 5.5 km path long enough for several 15-minute checkpoints."""
    geometry = [(-107.0, 38.0, 100.0), (-107.0, 38.05, 100.0)]
    return ors.Route(geometry=geometry, distance_m=0.0, duration_s=0.0, steps=[])


def driving_route() -> ors.Route:
    """Build a three-point driving path with one 200-second provider step."""
    geometry = [(-107.0, 38.0, None), (-107.0, 38.01, None), (-107.0, 38.02, None)]
    steps = [ors.Step(distance_m=2000.0, duration_s=200.0, way_points=(0, 2))]
    return ors.Route(geometry=geometry, distance_m=2000.0, duration_s=200.0, steps=steps)
