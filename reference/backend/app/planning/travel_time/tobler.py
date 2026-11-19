"""Estimate hiking time from route geometry, elevation, and walking pace.

Uses Tobler's slope-based speed formula (docs/design.md §4.2, ADR-004).
Background and regression examples: CODE_NOTES.md#hiking-slope-windows.
"""

import math

from app.planning.geo import haversine_km

_PACE_FACTORS = {"slow": 0.8, "average": 1.0, "fast": 1.2}

_MIN_SPEED_KMH = 0.5  # Keep estimates finite even on very steep terrain.
_SLOPE_CLAMP = 1.0  # Limit the modeled grade to ±100% (±45 degrees).
_MIN_SEGMENT_M = 5.0  # Group shorter segments to reduce elevation-noise effects on slope.
_SMOOTHING_WINDOW = 5  # Number of points in the centered elevation average.


def cumulative_times(geometry: list[tuple[float, float, float | None]], pace: str = "average") -> list[float]:
    """Estimate elapsed hiking seconds at each route point.

    Missing elevations may be filled by smoothing nearby known values.
    A slope window with a missing endpoint after smoothing is treated as flat.

    Args:
        geometry: Route points as (longitude, latitude, elevation_m) in travel
            order. Coordinates are degrees; missing elevations are None.
        pace: Walking pace: "slow", "average" (the default), or "fast".

    Returns:
        One cumulative time in seconds per input point, starting at 0.0.
        An empty route returns []; a single point returns [0.0].

    Raises:
        KeyError: The route has at least two points and pace is unsupported.
    """
    # A route with no segments has no elapsed travel time.
    if len(geometry) < 2:
        return [0.0] * len(geometry)

    # Select the pace adjustment and smooth elevation before measuring slopes.
    pace_factor = _PACE_FACTORS[pace]
    elevations_m = [point[2] for point in geometry]
    smoothed_elevations_m = _smooth_elevations(elevations_m)

    # Each segment is identified by its ending point; the first ends at index 1.
    cumulative_seconds = [0.0]
    segment_end_index = 1
    while segment_end_index < len(geometry):
        # Group segments until the walked distance reaches 5 m or the route ends.
        # Sum their lengths so a bend cannot make the slope look artificially steep.
        window_start_index = segment_end_index - 1
        window_end_index = segment_end_index
        previous_lon, previous_lat, _ = geometry[window_start_index]
        window_distance_km = 0.0
        segment_lengths_km: list[float] = []
        while True:
            current_lon, current_lat, _ = geometry[window_end_index]
            segment_distance_km = haversine_km(previous_lon, previous_lat, current_lon, current_lat)
            window_distance_km += segment_distance_km
            segment_lengths_km.append(segment_distance_km)
            window_distance_m = window_distance_km * 1000
            if window_distance_m >= _MIN_SEGMENT_M or window_end_index == len(geometry) - 1:
                break
            previous_lon, previous_lat = current_lon, current_lat
            window_end_index += 1

        # Measure grade across the window, using meters for both rise and run.
        start_elevation_m = smoothed_elevations_m[window_start_index]
        end_elevation_m = smoothed_elevations_m[window_end_index]
        missing_endpoint_elevation = start_elevation_m is None or end_elevation_m is None
        if missing_endpoint_elevation or window_distance_m == 0:
            slope = 0.0  # Missing endpoint elevation or zero distance: treat as flat (US-11).
        else:
            elevation_change_m = end_elevation_m - start_elevation_m
            slope = elevation_change_m / window_distance_m
            slope = max(-_SLOPE_CLAMP, min(_SLOPE_CLAMP, slope))

        # Convert grade to speed, adjusted for pace and bounded by the speed floor.
        # The +0.05 offset puts the model's fastest speed at a gentle downhill grade.
        speed_kmh = 6 * math.exp(-3.5 * abs(slope + 0.05)) * pace_factor
        speed_kmh = max(speed_kmh, _MIN_SPEED_KMH)

        # Share the window's speed while keeping one time per route point.
        # Checkpoint interpolation depends on this alignment with the geometry.
        for segment_distance_km in segment_lengths_km:
            segment_duration_hours = segment_distance_km / speed_kmh
            segment_duration_s = segment_duration_hours * 3600
            cumulative_seconds.append(cumulative_seconds[-1] + segment_duration_s)

        segment_end_index = window_end_index + 1

    return cumulative_seconds


def _smooth_elevations(elevations: list[float | None]) -> list[float | None]:
    """Average nearby elevations to reduce noise before measuring slope.

    Args:
        elevations: Elevations in meters, in travel order; None means missing.

    Returns:
        A new list of the same length, averaging known values in each centered
        five-point neighborhood, clipped at the route ends. A neighborhood
        with no known values stays None. Lists shorter than five are copied
        without averaging to preserve elevation changes on short routes.
    """
    # Avoid averaging most of a short route together and erasing its climb.
    point_count = len(elevations)
    if point_count < _SMOOTHING_WINDOW:
        return list(elevations)

    # Average each point's known neighbors; missing values do not count as zero.
    half_window_size = _SMOOTHING_WINDOW // 2
    smoothed_elevations = []
    for point_index in range(point_count):
        # Clip the centered neighborhood to the route; the slice's end index is exclusive.
        neighborhood_start_index = max(0, point_index - half_window_size)
        neighborhood_end_index = min(point_count, point_index + half_window_size + 1)
        neighborhood_elevations = elevations[neighborhood_start_index:neighborhood_end_index]

        # Keep actual elevations, including zero; None means the value is missing.
        known_elevations = []
        for elevation_m in neighborhood_elevations:
            if elevation_m is not None:
                known_elevations.append(elevation_m)

        if known_elevations:
            average_elevation_m = sum(known_elevations) / len(known_elevations)
            smoothed_elevations.append(average_elevation_m)
        else:
            smoothed_elevations.append(None)
    return smoothed_elevations
