import json
from pathlib import Path

import pytest

from app.planning.travel_time import driving
from app.providers import ors

FIXTURES = Path(__file__).parent / "fixtures"


def test_fr9_distributes_step_duration_proportionally_by_length():
    # A->B is half the length of B->C (same latitude; longitude spacing
    # alone controls the distance)
    geometry = [(0.0, 0.0, None), (0.01, 0.0, None), (0.03, 0.0, None)]
    steps = [ors.Step(distance_m=1000.0, duration_s=300.0, way_points=(0, 2))]

    times = driving.cumulative_times(geometry, steps)

    ab_time = times[1] - times[0]
    bc_time = times[2] - times[1]
    assert bc_time == pytest.approx(2 * ab_time, rel=0.02)
    assert times[2] == pytest.approx(300.0)  # the whole step's duration, fully accounted for


def test_fr9_total_time_matches_ors_on_the_real_fixture():
    # ORS's own reported duration is what we're distributing, not
    # recomputing — the total after distributing should come back out
    # exactly what went in
    fixture = json.loads((FIXTURES / "ors_driving_route.json").read_text())
    route = ors._parse_route(fixture)

    times = driving.cumulative_times(route.geometry, route.steps)

    assert times[-1] == pytest.approx(route.duration_s, rel=0.01)


def test_cumulative_times_starts_at_zero_and_never_decreases():
    geometry = [(0.0, 0.0, None), (0.01, 0.0, None), (0.02, 0.0, None)]
    steps = [ors.Step(distance_m=2000.0, duration_s=100.0, way_points=(0, 2))]

    times = driving.cumulative_times(geometry, steps)

    assert times[0] == 0.0
    assert all(b >= a for a, b in zip(times, times[1:]))


def test_zero_length_step_does_not_crash():
    # a "continue straight" instruction can carry distance 0 but nonzero
    # duration (e.g. waiting at a light) — shouldn't divide by zero
    geometry = [(0.0, 0.0, None), (0.0, 0.0, None)]
    steps = [ors.Step(distance_m=0.0, duration_s=5.0, way_points=(0, 1))]

    times = driving.cumulative_times(geometry, steps)

    assert times[-1] == pytest.approx(5.0)
