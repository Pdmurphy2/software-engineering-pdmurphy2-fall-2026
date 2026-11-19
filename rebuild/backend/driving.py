"""Use provider instruction times to estimate elapsed driving time at route points"""

import math

from backend.geo import horizontal_distance_m


def cumulative_driving_times(coordinates: list[list[float]], steps: list[dict], total_duration_s: float) -> list[float]:
    """Share each driving instruction's duration across its covered route points

    Args:
        coordinates: Validated longitude-first points in travel order, in degrees
        steps: Provider instructions with duration in seconds and way_points holding
            start and end indices into coordinates, in contiguous travel order
        total_duration_s: Provider's finite nonnegative total route duration in seconds

    Returns:
        Elapsed seconds at every point, starting at zero and ending at the provider
        total, with instruction time shared in proportion to segment distance
        Small rounding differences between instruction times and the total are scaled
        Empty coordinates with no steps and zero duration return an empty list

    Raises:
        ValueError: If timing is invalid, instruction ranges do not cover the route,
            or positive duration cannot be assigned to any segment
    """
    if not math.isfinite(total_duration_s) or total_duration_s < 0:
        raise ValueError("Expected a finite nonnegative driving duration")
    if len(coordinates) < 2:
        if steps or total_duration_s > 0:
            raise ValueError("Driving time requires route segments")
        return [0.0] * len(coordinates)

    elapsed_seconds = [0.0] * len(coordinates)
    last_covered_point_index = 0
    for step in steps:
        # Provider instructions identify a starting and ending index in this path
        try:
            instruction_start_index, instruction_end_index = step["way_points"]
            instruction_duration_s = float(step["duration"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("Unreadable driving instruction") from error

        if not isinstance(instruction_start_index, int) or not isinstance(instruction_end_index, int):
            raise ValueError("Driving instruction indices must be integers")
        if (
            instruction_start_index != last_covered_point_index
            or instruction_end_index < instruction_start_index
            or instruction_end_index >= len(coordinates)
        ):
            raise ValueError("Driving instructions must cover the path in order")
        if not math.isfinite(instruction_duration_s) or instruction_duration_s < 0:
            raise ValueError("Expected a finite nonnegative instruction duration")
        if instruction_start_index == instruction_end_index and instruction_duration_s > 0:
            raise ValueError("Timed driving instructions must span route segments")

        # A longer segment receives a larger share of this instruction's time
        segment_distances_m = []
        for point_index in range(instruction_start_index, instruction_end_index):
            segment_distance_m = horizontal_distance_m(coordinates[point_index], coordinates[point_index + 1])
            segment_distances_m.append(segment_distance_m)
        instruction_distance_m = sum(segment_distances_m)

        elapsed_at_point_s = elapsed_seconds[instruction_start_index]
        for segment_offset, segment_distance_m in enumerate(segment_distances_m):
            if instruction_distance_m > 0:
                duration_fraction = segment_distance_m / instruction_distance_m
            elif segment_offset == 0:
                duration_fraction = 1.0  # Coincident points count this instruction's time once
            else:
                duration_fraction = 0.0
            elapsed_at_point_s += instruction_duration_s * duration_fraction
            segment_end_index = instruction_start_index + segment_offset + 1
            elapsed_seconds[segment_end_index] = elapsed_at_point_s
        last_covered_point_index = instruction_end_index

    if last_covered_point_index != len(coordinates) - 1:
        raise ValueError("Driving instructions do not reach the destination")

    # Provider instruction durations and summary totals can be rounded separately
    instruction_total_s = elapsed_seconds[-1]
    if not math.isfinite(instruction_total_s):
        raise ValueError("Invalid driving instruction total")
    if instruction_total_s == 0:
        if total_duration_s > 0:
            raise ValueError("Driving instructions contain no travel time")
        return elapsed_seconds

    duration_scale = total_duration_s / instruction_total_s
    elapsed_seconds = [point_elapsed_s * duration_scale for point_elapsed_s in elapsed_seconds]
    elapsed_seconds[-1] = total_duration_s
    return elapsed_seconds
