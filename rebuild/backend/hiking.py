"""Estimate hiking time from route distance and slope using Tobler's function"""

import math

from backend.distance import horizontal_distance_m


# Modeling choices from the reference build, with their units kept in the names
_MIN_SLOPE_WINDOW_M = 5.0       # Group short segments before measuring grade
_ELEVATION_WINDOW_POINTS = 5   # Average this point and up to two neighbors on either side
_MAX_ABSOLUTE_GRADE = 1.0      # Limit grade to -100% through +100%
_MIN_SPEED_KMH = 0.5           # Bound travel time on very steep terrain


def cumulative_hiking_times(coordinates: list[list[float]]) -> list[float]:
    """Calculate elapsed hiking seconds at each route point using an average pace

    Args:
        coordinates: Validated route points in travel order, each containing
            longitude and latitude in degrees followed by elevation in meters
            All three values must be present and finite, as checked by routing

    Returns:
        One elapsed time in seconds per input point, beginning at zero
        Empty input returns an empty list and a single point returns [0.0]
        These are walking estimates without rest stops or pace adjustments

    Raises:
        IndexError: If a point is missing a required coordinate or elevation
    """
    # A route without a segment has no walking time
    if len(coordinates) < 2:
        return [0.0] * len(coordinates)

    # Average nearby elevations so small measurement fluctuations have less effect
    elevations_m = [point[2] for point in coordinates]
    smoothed_elevations_m = smooth_elevations(elevations_m)

    elapsed_seconds = [0.0]
    next_segment_end_index = 1
    while next_segment_end_index < len(coordinates):
        window_start_index = next_segment_end_index - 1
        window_end_index = next_segment_end_index
        window_distance_m = 0.0
        segment_distances_m = []

        # Group short segments until we have at least 5 m, or reach the route's end
        # Add the walked distances so a bend is not mistaken for a steep shortcut
        while True:
            segment_start_point = coordinates[window_end_index - 1]
            segment_end_point = coordinates[window_end_index]
            segment_distance_m = horizontal_distance_m(segment_start_point, segment_end_point)
            segment_distances_m.append(segment_distance_m)
            window_distance_m += segment_distance_m

            if window_distance_m >= _MIN_SLOPE_WINDOW_M or window_end_index == len(coordinates) - 1:
                break
            window_end_index += 1

        # Grade is elevation change divided by horizontal distance, both in meters
        elevation_change_m = smoothed_elevations_m[window_end_index] - smoothed_elevations_m[window_start_index]
        slope = 0.0
        if window_distance_m > 0:
            slope = elevation_change_m / window_distance_m
        slope = max(-_MAX_ABSOLUTE_GRADE, min(_MAX_ABSOLUTE_GRADE, slope))

        # Tobler returns km/h, with the fastest speed at a gentle downhill grade
        # Peak speed is 6 km/h at slope -0.05; 3.5 controls how fast it falls away
        difference_from_best_slope = abs(slope + 0.05)
        speed_kmh = 6 * math.exp(-3.5 * difference_from_best_slope)
        speed_kmh = max(_MIN_SPEED_KMH, speed_kmh)

        # Keep one elapsed time per route point, even when segments share a speed
        for segment_distance_m in segment_distances_m:
            segment_distance_km = segment_distance_m / 1000
            segment_hours = segment_distance_km / speed_kmh
            segment_seconds = segment_hours * 3600
            elapsed_seconds.append(elapsed_seconds[-1] + segment_seconds)

        next_segment_end_index = window_end_index + 1

    return elapsed_seconds


def smooth_elevations(elevations_m: list[float]) -> list[float]:
    """Average each elevation with up to two neighboring points on either side

    Args:
        elevations_m: Finite elevations in meters, in route order

    Returns:
        A new list with one averaged elevation per input point
        Routes with fewer than five points are copied without smoothing, so
        averaging does not erase the climb on a short route
    """
    if len(elevations_m) < _ELEVATION_WINDOW_POINTS:
        return list(elevations_m)

    # At either end, average only the neighbors that actually exist
    smoothed = []
    neighbors_per_side = _ELEVATION_WINDOW_POINTS // 2
    for point_index in range(len(elevations_m)):
        neighborhood_start_index = max(0, point_index - neighbors_per_side)
        neighborhood_end_index = min(len(elevations_m), point_index + neighbors_per_side + 1)
        # Python slices include the start index and stop before the end index
        neighbors = elevations_m[neighborhood_start_index:neighborhood_end_index]
        smoothed.append(sum(neighbors) / len(neighbors))
    return smoothed
