import json
from pathlib import Path

import pytest

from app.planning.travel_time import driving
from app.providers import ors

FIXTURES = Path(__file__).parent / "fixtures"


def test_fr9_distributes_step_duration_proportionally_by_length():
    # At the equator, the second segment is twice as long as the first.
    geometry = [(0.0, 0.0, None), (0.01, 0.0, None), (0.03, 0.0, None)]
    steps = [ors.Step(distance_m=1000.0, duration_s=300.0, way_points=(0, 2))]

    cumulative_seconds = driving.cumulative_times(geometry, steps)

    first_segment_duration_s = cumulative_seconds[1] - cumulative_seconds[0]
    second_segment_duration_s = cumulative_seconds[2] - cumulative_seconds[1]
    assert second_segment_duration_s == pytest.approx(2 * first_segment_duration_s, rel=0.02)
    assert cumulative_seconds[2] == pytest.approx(300.0)  # Preserve the full step duration.


def test_fr9_total_time_matches_ors_on_the_real_fixture():
    # Distributing the recorded route's steps must preserve the provider's total time.
    fixture = json.loads((FIXTURES / "ors_driving_route.json").read_text())
    route = ors._parse_route(fixture)

    cumulative_seconds = driving.cumulative_times(route.geometry, route.steps)

    assert cumulative_seconds[-1] == pytest.approx(route.duration_s, rel=0.01)


def test_cumulative_times_starts_at_zero_and_never_decreases():
    geometry = [(0.0, 0.0, None), (0.01, 0.0, None), (0.02, 0.0, None)]
    steps = [ors.Step(distance_m=2000.0, duration_s=100.0, way_points=(0, 2))]

    cumulative_seconds = driving.cumulative_times(geometry, steps)

    assert cumulative_seconds[0] == 0.0
    assert all(later >= earlier for earlier, later in zip(cumulative_seconds, cumulative_seconds[1:]))


def test_zero_length_step_does_not_crash():
    # A step can have elapsed time despite coincident points; avoid division by zero.
    geometry = [(0.0, 0.0, None), (0.0, 0.0, None)]
    steps = [ors.Step(distance_m=0.0, duration_s=5.0, way_points=(0, 1))]

    cumulative_seconds = driving.cumulative_times(geometry, steps)

    assert cumulative_seconds[-1] == pytest.approx(5.0)


def test_zero_length_step_with_multiple_segments_counts_duration_only_once():
    # Three coincident points form two segments; only the first receives the step's time.
    geometry = [(0.0, 0.0, None), (0.0, 0.0, None), (0.0, 0.0, None)]
    steps = [ors.Step(distance_m=0.0, duration_s=5.0, way_points=(0, 2))]

    cumulative_seconds = driving.cumulative_times(geometry, steps)

    assert cumulative_seconds == pytest.approx([0.0, 5.0, 5.0])
