"""Place checkpoints along a timed driving or hiking route (design §4.3).

Scheduling and interpolation examples: CODE_NOTES.md#checkpoint-placement.
"""

import bisect
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.planning.geo import cumulative_distances_m

_DEFAULT_INTERVAL_S = 15 * 60
_NEAR_DUPLICATE_S = 2 * 60  # Keep the destination when the preceding target is less than 2 minutes away.
_SAFETY_MAX_TARGETS = 500  # Limit loop iterations; trip limits are enforced by the planner.


@dataclass
class Checkpoint:
    """A route position with elapsed distance, travel time, and arrival time."""

    seq: int  # Zero-based position in the generated checkpoint list.
    lon: float
    lat: float
    elevation_m: float | None  # None if either surrounding route point lacks elevation.
    cumulative_distance_m: float
    offset_s: float  # Seconds since departure.
    eta: datetime  # Estimated arrival timestamp at this checkpoint.


def generate(
    geometry: list[tuple[float, float, float | None]],
    cumulative_times: list[float],
    departure_at: datetime,
    interval_s: int = _DEFAULT_INTERVAL_S,
) -> list[Checkpoint]:
    """Place checkpoints at regular travel-time intervals and the final time.

    Args:
        geometry: At least two (longitude, latitude, elevation_m) points in
            travel order. Coordinates are degrees; missing elevations are None.
        cumulative_times: Non-decreasing elapsed seconds, starting at zero,
            with one value for each point in geometry.
        departure_at: Departure timestamp; callers supply a UTC-aware value.
        interval_s: Positive spacing in seconds; defaults to 900 (15 minutes).

    Returns:
        Checkpoints in travel order with zero-based sequence numbers and ETAs.
        The final time is always included. A target less than two minutes
        before it is dropped, including the start on very short trips.
        A safety cap allows at most 500 interval targets before the final time.
    """
    # Pair cumulative distance with travel time, then choose checkpoint offsets.
    cumulative_meters = cumulative_distances_m(geometry)
    total_duration_s = cumulative_times[-1]
    target_offsets_s = _target_times(total_duration_s, interval_s)

    # Interpolate each target's position and add its offset to the departure time.
    checkpoints = []
    for sequence_number, offset_s in enumerate(target_offsets_s):
        lon, lat, elevation_m, cumulative_distance_m = _interpolate_at(
            offset_s, geometry, cumulative_times, cumulative_meters
        )
        checkpoint_eta = departure_at + timedelta(seconds=offset_s)
        checkpoints.append(
            Checkpoint(
                seq=sequence_number,
                lon=lon,
                lat=lat,
                elevation_m=elevation_m,
                cumulative_distance_m=cumulative_distance_m,
                offset_s=offset_s,
                eta=checkpoint_eta,
            )
        )
    return checkpoints


def _target_times(total_time_s: float, interval_s: int) -> list[float]:
    """Choose elapsed times for checkpoints, merging a near-duplicate final pair.

    Args:
        total_time_s: Nonnegative route duration in seconds.
        interval_s: Positive spacing between regular targets, in seconds.

    Returns:
        Elapsed seconds ending at total_time_s. Regular targets start at zero
        and stop at the safety cap; the penultimate target is removed when
        it is less than two minutes before the end.
    """
    # Add regular targets, then include the exact final time even after the cap.
    target_offsets_s = []
    offset_s = 0.0
    while offset_s < total_time_s and len(target_offsets_s) < _SAFETY_MAX_TARGETS:
        target_offsets_s.append(offset_s)
        offset_s += interval_s
    target_offsets_s.append(total_time_s)

    # Keep the final arrival instead of a nearly identical checkpoint just before it.
    if len(target_offsets_s) >= 2:
        final_gap_s = target_offsets_s[-1] - target_offsets_s[-2]
        if final_gap_s < _NEAR_DUPLICATE_S:
            del target_offsets_s[-2]

    return target_offsets_s


def _interpolate_at(
    offset_s: float,
    geometry: list[tuple[float, float, float | None]],
    cumulative_times: list[float],
    cumulative_meters: list[float],
) -> tuple[float, float, float | None, float]:
    """Interpolate route values at one elapsed travel time.

    Args:
        offset_s: Elapsed seconds between zero and the route's final time.
        geometry: At least two (longitude, latitude, elevation_m) route points.
        cumulative_times: Non-decreasing elapsed seconds aligned with geometry.
        cumulative_meters: Horizontal distances aligned with geometry.

    Returns:
        (Longitude, latitude, elevation_m, cumulative_distance_m). Coordinates
        are degrees; elevation is None if either surrounding value is missing.
    """
    # Binary search finds the last point at or before the target in the sorted times.
    segment_start_index = bisect.bisect_right(cumulative_times, offset_s) - 1

    # Keep a following point available, including when the target is the final arrival.
    last_segment_start_index = len(geometry) - 2
    if segment_start_index > last_segment_start_index:
        segment_start_index = last_segment_start_index
    if segment_start_index < 0:
        segment_start_index = 0
    segment_end_index = segment_start_index + 1

    # Measure this segment's start and duration before locating the target within it.
    segment_start_s = cumulative_times[segment_start_index]
    segment_end_s = cumulative_times[segment_end_index]
    segment_duration_s = segment_end_s - segment_start_s
    # Example in minutes: target 15 minus segment start 12 means 3 minutes into it.
    elapsed_in_segment_s = offset_s - segment_start_s
    # If it ends at minute 20, the full duration is 8 minutes, so progress is 3 / 8.
    if segment_duration_s > 0:
        segment_progress = elapsed_in_segment_s / segment_duration_s
    else:
        segment_progress = 0.0

    # Progress is 0 at this point and 1 at the next; equal times use this point.
    segment_start_point = geometry[segment_start_index]
    segment_end_point = geometry[segment_end_index]
    lon = _interpolate_linear(segment_start_point[0], segment_end_point[0], segment_progress)
    lat = _interpolate_linear(segment_start_point[1], segment_end_point[1], segment_progress)
    elevation_m = _interpolate_elevation(segment_start_point[2], segment_end_point[2], segment_progress)

    # Use the same progress fraction for the total distance traveled along the route.
    start_distance_m = cumulative_meters[segment_start_index]
    end_distance_m = cumulative_meters[segment_end_index]
    cumulative_distance_m = _interpolate_linear(start_distance_m, end_distance_m, segment_progress)

    return lon, lat, elevation_m, cumulative_distance_m


def _interpolate_linear(start: float, end: float, progress: float) -> float:
    """Return a value between start (progress 0) and end (progress 1)."""
    return start + (end - start) * progress


def _interpolate_elevation(start: float | None, end: float | None, progress: float) -> float | None:
    """Interpolate elevation in meters, returning None if either endpoint is missing."""
    if start is None or end is None:
        return None
    return _interpolate_linear(start, end, progress)
