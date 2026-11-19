import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.planning import checkpoints
from app.planning.travel_time import tobler

FIXTURES = Path(__file__).parent / "fixtures"
_DEPARTURE = datetime(2026, 9, 20, 8, 0, tzinfo=timezone.utc)


def _straight_line_geometry(n_points: int) -> list[tuple[float, float, float | None]]:
    """Build equally spaced points at 100 m elevation for predictable interpolation."""
    return [(-107.0 + 0.01 * point_index, 38.0, 100.0) for point_index in range(n_points)]


def test_fr17_checkpoint_every_15_minutes():
    # Three segments of 800 seconds give a 40-minute route.
    geometry = _straight_line_geometry(4)
    cumulative_seconds = [0.0, 800.0, 1600.0, 2400.0]

    generated_checkpoints = checkpoints.generate(geometry, cumulative_seconds, _DEPARTURE)

    offsets_s = [checkpoint.offset_s for checkpoint in generated_checkpoints]
    assert offsets_s == [0, 900, 1800, 2400]  # Every 15 minutes, plus the destination.


def test_fr17_destination_always_included():
    geometry = _straight_line_geometry(3)
    cumulative_seconds = [0.0, 500.0, 1130.0]  # Final time falls between 15-minute targets.

    generated_checkpoints = checkpoints.generate(geometry, cumulative_seconds, _DEPARTURE)

    destination_checkpoint = generated_checkpoints[-1]
    assert destination_checkpoint.offset_s == 1130.0
    assert (destination_checkpoint.lon, destination_checkpoint.lat) == (geometry[-1][0], geometry[-1][1])


def test_near_duplicate_final_checkpoint_is_merged():
    # Arrival is one second after a regular target; keep only arrival (design §4.3).
    geometry = _straight_line_geometry(3)
    cumulative_seconds = [0.0, 500.0, 901.0]

    generated_checkpoints = checkpoints.generate(geometry, cumulative_seconds, _DEPARTURE)

    assert [checkpoint.offset_s for checkpoint in generated_checkpoints] == [0, 901]


@pytest.mark.parametrize(
    ("duration_s", "expected_offsets_s"),
    [
        (119.0, [119.0]),  # The start also merges when it is less than two minutes before arrival.
        (120.0, [0.0, 120.0]),
        (1019.0, [0.0, 1019.0]),
        (1020.0, [0.0, 900.0, 1020.0]),
    ],
)
def test_final_checkpoint_merge_uses_a_strict_two_minute_gap(duration_s, expected_offsets_s):
    geometry = _straight_line_geometry(2)

    generated_checkpoints = checkpoints.generate(geometry, [0.0, duration_s], _DEPARTURE)

    assert [checkpoint.offset_s for checkpoint in generated_checkpoints] == expected_offsets_s


def test_zero_duration_segment_uses_its_start_values_without_dividing_by_zero():
    # Coincident points can carry different elevation samples despite having no elapsed time.
    geometry = [(-107.0, 38.0, 100.0), (-107.0, 38.0, 200.0)]

    generated_checkpoints = checkpoints.generate(geometry, [0.0, 0.0], _DEPARTURE)

    assert len(generated_checkpoints) == 1
    checkpoint = generated_checkpoints[0]
    assert checkpoint.offset_s == 0.0
    assert (checkpoint.lon, checkpoint.lat, checkpoint.elevation_m) == geometry[0]
    assert checkpoint.cumulative_distance_m == 0.0


def test_fr18_interpolates_position_and_elevation_between_vertices():
    # Travel takes 1000 seconds while elevation rises from 100 m to 200 m.
    geometry = [(-107.0, 38.0, 100.0), (-107.0, 38.01, 200.0)]
    cumulative_seconds = [0.0, 1000.0]

    generated_checkpoints = checkpoints.generate(geometry, cumulative_seconds, _DEPARTURE, interval_s=500)

    midpoint = generated_checkpoints[1]  # At 500 seconds, halfway through the segment.
    assert midpoint.lon == pytest.approx(-107.0)
    assert midpoint.lat == pytest.approx(38.005)
    assert midpoint.elevation_m == pytest.approx(150.0)


def test_fr18_eta_is_departure_plus_offset():
    geometry = _straight_line_geometry(2)
    cumulative_seconds = [0.0, 600.0]

    generated_checkpoints = checkpoints.generate(geometry, cumulative_seconds, _DEPARTURE)

    for checkpoint in generated_checkpoints:
        assert checkpoint.eta == _DEPARTURE + timedelta(seconds=checkpoint.offset_s)


def test_real_montrose_route_checkpoints_reach_the_real_destination():
    # Combine the recorded Montrose route with the real hiking-time model.
    fixture = json.loads((FIXTURES / "ors_hiking_route.json").read_text())
    geometry = [tuple(point) for point in fixture["features"][0]["geometry"]["coordinates"]]
    cumulative_seconds = tobler.cumulative_times(geometry, pace="average")

    generated_checkpoints = checkpoints.generate(geometry, cumulative_seconds, _DEPARTURE)

    # Arrival at about 37 minutes is far enough beyond 30 to keep both targets.
    assert [round(checkpoint.offset_s / 60) for checkpoint in generated_checkpoints] == [0, 15, 30, 37]
    destination_checkpoint = generated_checkpoints[-1]
    assert (destination_checkpoint.lon, destination_checkpoint.lat) == (geometry[-1][0], geometry[-1][1])
