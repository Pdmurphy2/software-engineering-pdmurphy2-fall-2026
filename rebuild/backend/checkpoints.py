"""Place departure, fifteen-minute, and arrival checkpoints along a timed route"""

from datetime import datetime, timedelta
import math

from backend.distance import horizontal_distance_m


_CHECKPOINT_INTERVAL_SECONDS = 15 * 60  # Fifteen minutes, expressed in seconds


def generate_checkpoints(coordinates: list[list[float]], elapsed_seconds: list[float], departure_at: datetime) -> list[dict]:
    """Find route positions and estimated arrivals at fifteen-minute intervals

    Args:
        coordinates: At least two validated longitude-first points in degrees,
            optionally followed by elevation in meters
        elapsed_seconds: Non-decreasing elapsed seconds at each route point,
            starting at zero, with exactly one value per point
        departure_at: Timezone-aware departure timestamp, supplied in UTC

    Returns:
        Ordered checkpoints with seq (zero-based index), lat/lon (degrees),
        elevation_m (None if either surrounding point lacks it), offset_s
        (seconds after departure), eta (timestamp), and cumulative_distance_m
        Distances are measured along the geometry and may differ slightly from
        provider summary distance because of rounding and Earth approximations
        Both endpoints are kept, even for a zero-duration route

    Raises:
        ValueError: If times are misaligned, non-finite, decreasing, or do not
            start at zero
    """
    # Require at least two route points and one elapsed time for each point
    if len(coordinates) < 2 or len(elapsed_seconds) != len(coordinates):
        raise ValueError("Each route point needs an elapsed time")

    # Check that elapsed times start at zero, are finite, and never go backward
    if elapsed_seconds[0] != 0:
        raise ValueError("Route timing must start at zero")
    previous_elapsed_s = 0.0
    for point_elapsed_s in elapsed_seconds:
        if not math.isfinite(point_elapsed_s) or point_elapsed_s < previous_elapsed_s:
            raise ValueError("Route timing must be finite and nondecreasing")
        previous_elapsed_s = point_elapsed_s

    # Keep the distance traveled at every point alongside its elapsed time
    cumulative_distances_m = [0.0]
    for point_index in range(1, len(coordinates)):
        segment_distance_m = horizontal_distance_m(coordinates[point_index - 1], coordinates[point_index])
        cumulative_distances_m.append(cumulative_distances_m[-1] + segment_distance_m)

    # Start at departure and add every fifteen-minute mark before arrival
    total_duration_s = elapsed_seconds[-1]
    checkpoint_offsets_s = [0.0]
    next_checkpoint_offset_s = _CHECKPOINT_INTERVAL_SECONDS
    while next_checkpoint_offset_s < total_duration_s:
        checkpoint_offsets_s.append(next_checkpoint_offset_s)
        next_checkpoint_offset_s += _CHECKPOINT_INTERVAL_SECONDS
    # Add the exact arrival separately so it still appears when it falls between marks
    checkpoint_offsets_s.append(total_duration_s)

    # Place the checkpoints in time order and keep track of the current route segment
    checkpoints = []
    segment_start_index = 0
    for checkpoint_index, checkpoint_offset_s in enumerate(checkpoint_offsets_s):
        # Keep exact endpoints even if several points share the same travel time
        if checkpoint_index == 0:
            start_point_index = end_point_index = 0
            segment_progress = 0.0
        elif checkpoint_index == len(checkpoint_offsets_s) - 1:
            start_point_index = end_point_index = len(coordinates) - 1
            segment_progress = 0.0
        else:
            # Find the segment containing this checkpoint time, keeping a point ahead of us
            while (segment_start_index < len(coordinates) - 2 and elapsed_seconds[segment_start_index + 1] <= checkpoint_offset_s):
                segment_start_index += 1
            start_point_index = segment_start_index
            end_point_index = start_point_index + 1

            # Divide the time into this segment by its full duration to get a fraction
            # At minute 15 on a segment from minute 12 to 20, that is (15 - 12) / (20 - 12) = 3/8
            segment_start_time_s = elapsed_seconds[start_point_index]
            segment_duration_s = elapsed_seconds[end_point_index] - segment_start_time_s
            elapsed_in_segment_s = checkpoint_offset_s - segment_start_time_s
            segment_progress = elapsed_in_segment_s / segment_duration_s

        # Use that fraction to place the checkpoint between the two route points
        segment_start_point = coordinates[start_point_index]
        segment_end_point = coordinates[end_point_index]
        longitude = interpolate_longitude(segment_start_point[0], segment_end_point[0], segment_progress)
        latitude_change = segment_end_point[1] - segment_start_point[1]
        latitude = segment_start_point[1] + latitude_change * segment_progress

        # Add the distance traveled within this segment to the distance traveled before it
        distance_at_start_m = cumulative_distances_m[start_point_index]
        distance_at_end_m = cumulative_distances_m[end_point_index]
        segment_distance_m = distance_at_end_m - distance_at_start_m
        checkpoint_distance_m = distance_at_start_m + segment_distance_m * segment_progress

        # Estimate elevation in meters only when both route points have an elevation
        elevation_m = None
        if len(segment_start_point) > 2 and len(segment_end_point) > 2:
            elevation_change_m = segment_end_point[2] - segment_start_point[2]
            elevation_m = segment_start_point[2] + elevation_change_m * segment_progress

        # Save the checkpoint with an ETA of departure plus the elapsed seconds
        checkpoints.append({
            "seq": checkpoint_index,  # The API uses zero-based checkpoint numbers
            "lat": latitude,
            "lon": longitude,
            "elevation_m": elevation_m,
            "cumulative_distance_m": checkpoint_distance_m,
            "offset_s": checkpoint_offset_s,
            "eta": departure_at + timedelta(seconds=checkpoint_offset_s),
        })

    return checkpoints


def interpolate_longitude(start: float, end: float, progress: float) -> float:
    """Interpolate longitude in degrees, crossing the date line by the shorter path"""
    # Adjust the longitude change to take the shorter path across the date line
    longitude_change = end - start
    if longitude_change > 180:
        longitude_change -= 360
    elif longitude_change < -180:
        longitude_change += 360

    # Move along the segment and wrap the result back into -180 through 180 degrees
    longitude = start + longitude_change * progress
    if longitude > 180:
        longitude -= 360
    elif longitude < -180:
        longitude += 360
    return longitude
