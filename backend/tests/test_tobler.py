import json
from pathlib import Path

import pytest

from app.planning.travel_time import tobler

FIXTURES = Path(__file__).parent / "fixtures"

# 1/111 degrees latitude is ~1 km — a real haversine distance, not a guess
_LAT_1KM = 0.009009


def _flat_geometry(elevation: float = 100.0) -> list[tuple[float, float, float]]:
    return [(-107.0, 38.0, elevation), (-107.0, 38.0 + _LAT_1KM, elevation)]


def _sloped_geometry(elevation_delta_m: float) -> list[tuple[float, float, float]]:
    return [(-107.0, 38.0, 100.0), (-107.0, 38.0 + _LAT_1KM, 100.0 + elevation_delta_m)]


def test_fr11_flat_ground_is_about_5_kmh():
    times = tobler.cumulative_times(_flat_geometry(), pace="average")

    # design.md §4.2: flat ground gives ~5.0 km/h -> ~1 km takes ~720s
    assert times[-1] == pytest.approx(720, rel=0.05)


def test_fr11_gentle_downhill_is_faster_than_flat():
    # Tobler's function peaks at a slight downhill (the +0.05 offset), not
    # on flat ground — this is the whole point of that offset existing
    flat_time = tobler.cumulative_times(_flat_geometry(), pace="average")[-1]
    downhill_time = tobler.cumulative_times(_sloped_geometry(-50.0), pace="average")[-1]  # ~-5% grade

    assert downhill_time < flat_time


def test_fr11_steep_terrain_hits_the_speed_floor():
    # near-vertical shouldn't blow up to zero speed / infinite time
    times = tobler.cumulative_times(_sloped_geometry(900.0), pace="average")  # ~90% grade

    assert 0 < times[-1] < 3600 * 5  # positive, and not "forever"


def test_fr12_pace_factor_scales_time():
    fast = tobler.cumulative_times(_flat_geometry(), pace="fast")[-1]
    average = tobler.cumulative_times(_flat_geometry(), pace="average")[-1]
    slow = tobler.cumulative_times(_flat_geometry(), pace="slow")[-1]

    assert fast < average < slow


def test_missing_elevation_is_treated_as_flat_not_a_crash():
    # US-11: absent elevation data shouldn't crash the calculation
    geometry = [(-107.0, 38.0, None), (-107.0, 38.0 + _LAT_1KM, None)]

    times = tobler.cumulative_times(geometry, pace="average")

    assert times[-1] == pytest.approx(720, rel=0.05)  # same as flat ground


def test_cumulative_times_starts_at_zero_and_never_decreases():
    times = tobler.cumulative_times(_sloped_geometry(20.0), pace="average")

    assert times[0] == 0.0
    assert all(b >= a for a, b in zip(times, times[1:]))


def test_real_montrose_route_takes_a_plausible_time():
    # sanity check against the actual recorded route from ADR-010 — the
    # real 3.05 km trail segment, not a synthetic example
    fixture = json.loads((FIXTURES / "ors_hiking_route.json").read_text())
    geometry = [tuple(point) for point in fixture["features"][0]["geometry"]["coordinates"]]

    times = tobler.cumulative_times(geometry, pace="average")

    # 3.05 km at the ~5 km/h flat-ground baseline is ~37 min; ADR-010 found
    # this trail is gentle terrain, so it should land in that neighborhood
    assert times[-1] / 60 == pytest.approx(37, rel=0.25)
