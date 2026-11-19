"""Distribute provider driving durations across route points by distance.

Keeps the provider's driving estimates (docs/design.md §4.1, ADR-002/003).
Examples: CODE_NOTES.md#driving-durations-and-distances.
"""

from app.planning.geo import haversine_km
from app.providers.ors import Step


def cumulative_times(
    geometry: list[tuple[float, float, float | None]], steps: list[Step]
) -> list[float]:
    """Calculate elapsed driving seconds at each route point.

    Args:
        geometry: Route points as (longitude, latitude, elevation_m), in
            travel order. Coordinates are degrees; elevation is ignored.
        steps: Provider instructions in travel order, with durations in
            seconds and way_points indexing into this same geometry.

    Returns:
        Cumulative seconds aligned with the route points, starting at 0.0.
        Each step's duration is shared by its segments in proportion to
        their horizontal lengths. Empty geometry with no steps returns [].
    """
    # Start every route point at zero; each step fills its covered points.
    cumulative_seconds = [0.0] * len(geometry)

    for step in steps:
        # Measure each neighboring pair between the step's starting and ending points.
        start_index, end_index = step.way_points
        segment_lengths_km = []
        for point_index in range(start_index, end_index):
            segment_start_point = geometry[point_index]
            segment_end_point = geometry[point_index + 1]
            # Geometry stores longitude first; horizontal distance ignores elevation.
            segment_length_km = haversine_km(
                segment_start_point[0], segment_start_point[1],
                segment_end_point[0], segment_end_point[1],
            )
            segment_lengths_km.append(segment_length_km)
        step_distance_km = sum(segment_lengths_km)

        # Continue from the step's start time and add each segment's share.
        elapsed_seconds = cumulative_seconds[start_index]
        for segment_offset, segment_length_km in enumerate(segment_lengths_km):
            # Share time by length. A zero-length step gives all its time to the first segment.
            if step_distance_km > 0:
                duration_fraction = segment_length_km / step_distance_km
            elif segment_offset == 0:
                duration_fraction = 1.0
            else:
                duration_fraction = 0.0

            # Record the elapsed time at this segment's ending route point.
            segment_duration_s = step.duration_s * duration_fraction
            elapsed_seconds += segment_duration_s
            segment_end_index = start_index + 1 + segment_offset
            cumulative_seconds[segment_end_index] = elapsed_seconds

    return cumulative_seconds
