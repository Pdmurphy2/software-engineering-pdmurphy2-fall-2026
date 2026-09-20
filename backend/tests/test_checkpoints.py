import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.planning import checkpoints
from app.planning.travel_time import tobler

FIXTURES = Path(__file__).parent / "fixtures"
_DEPARTURE = datetime(2026, 9, 20, 8, 0, tzinfo=timezone.utc)


def _straight_line_geometry(n_points: int) -> list[tuple[float, float, float | None]]:
    # evenly spaced points on a line -> easy to reason about interpolation
    return [(-107.0 + 0.01 * i, 38.0, 100.0) for i in range(n_points)]


def test_fr17_checkpoint_every_15_minutes():
    # 4 evenly-spaced points, 800s per segment -> 2400s total (40 min)
    geometry = _straight_line_geometry(4)
    cumulative_times = [0.0, 800.0, 1600.0, 2400.0]

    result = checkpoints.generate(geometry, cumulative_times, _DEPARTURE)

    offsets = [cp.offset_s for cp in result]
    assert offsets == [0, 900, 1800, 2400]  # every 15 min, plus the destination


def test_fr17_destination_always_included():
    geometry = _straight_line_geometry(3)
    cumulative_times = [0.0, 500.0, 1130.0]  # not a clean multiple of 15 min

    result = checkpoints.generate(geometry, cumulative_times, _DEPARTURE)

    last = result[-1]
    assert last.offset_s == 1130.0
    assert (last.lon, last.lat) == (geometry[-1][0], geometry[-1][1])


def test_near_duplicate_final_checkpoint_is_merged():
    # total time lands just 1 second past a 15-min mark -> the near-15-min
    # checkpoint and the destination would be redundant (design.md §4.3)
    geometry = _straight_line_geometry(3)
    cumulative_times = [0.0, 500.0, 901.0]

    result = checkpoints.generate(geometry, cumulative_times, _DEPARTURE)

    assert [cp.offset_s for cp in result] == [0, 901]  # not [0, 900, 901]


def test_fr18_interpolates_position_and_elevation_between_vertices():
    # two points, 1000s apart in time, elevation rising 100 -> 200
    geometry = [(-107.0, 38.0, 100.0), (-107.0, 38.01, 200.0)]
    cumulative_times = [0.0, 1000.0]

    result = checkpoints.generate(geometry, cumulative_times, _DEPARTURE, interval_s=500)

    midpoint = result[1]  # at t=500, halfway through
    assert midpoint.lon == pytest.approx(-107.0)
    assert midpoint.lat == pytest.approx(38.005)
    assert midpoint.elevation_m == pytest.approx(150.0)


def test_fr18_eta_is_departure_plus_offset():
    geometry = _straight_line_geometry(2)
    cumulative_times = [0.0, 600.0]

    result = checkpoints.generate(geometry, cumulative_times, _DEPARTURE)

    for cp in result:
        assert cp.eta == _DEPARTURE + timedelta(seconds=cp.offset_s)


def test_real_montrose_route_checkpoints_reach_the_real_destination():
    # end-to-end with real chunk 2 + chunk 3 output, not synthetic data
    fixture = json.loads((FIXTURES / "ors_hiking_route.json").read_text())
    geometry = [tuple(p) for p in fixture["features"][0]["geometry"]["coordinates"]]
    cumulative_times = tobler.cumulative_times(geometry, pace="average")

    result = checkpoints.generate(geometry, cumulative_times, _DEPARTURE)

    # ~37 min at average pace (chunk 3) -> 3 checkpoints: 0, 15, 30... but
    # 37 is within 2 min of nothing, so destination stays separate: 0, 15, 30, 37
    assert [round(cp.offset_s / 60) for cp in result] == [0, 15, 30, 37]
    last = result[-1]
    assert (last.lon, last.lat) == (geometry[-1][0], geometry[-1][1])
