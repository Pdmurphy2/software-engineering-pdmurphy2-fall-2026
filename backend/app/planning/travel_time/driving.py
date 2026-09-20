"""Driving travel time: distribute ORS's own step durations across their
geometry segments by length (docs/design.md §4.1).

Unlike hiking, ORS's driving duration IS trusted (ADR-002/ADR-003) — it
already accounts for road type and speed limits. This just fills in a
time at every geometry vertex, not only at the start of each step, so
checkpoints (next chunk) can be placed anywhere along the route, not only
at step boundaries.
"""

from app.planning.geo import haversine_km
from app.providers.ors import Step


def cumulative_times(
    geometry: list[tuple[float, float, float | None]], steps: list[Step]
) -> list[float]:
    """Seconds elapsed at each point in `geometry`; result[0] is always 0.0.

    geometry/steps: from a driving Route (app.providers.ors) — steps'
    way_points index into this same geometry.
    """
    cumulative_seconds = [0.0] * len(geometry)

    for step in steps:
        start, end = step.way_points
        segment_lengths = [
            haversine_km(geometry[i][0], geometry[i][1], geometry[i + 1][0], geometry[i + 1][1])
            for i in range(start, end)
        ]
        total_length = sum(segment_lengths)

        elapsed = cumulative_seconds[start]
        for i, length in enumerate(segment_lengths):
            # a zero-length step (e.g. "continue" with no distance) would
            # otherwise divide by zero — put its whole duration on the
            # first segment instead
            share = (length / total_length) if total_length > 0 else float(i == 0)
            elapsed += step.duration_s * share
            cumulative_seconds[start + 1 + i] = elapsed

    return cumulative_seconds
