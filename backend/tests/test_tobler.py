import json
import math
from pathlib import Path

import pytest

from app.planning.geo import haversine_km
from app.planning.travel_time import tobler

FIXTURES = Path(__file__).parent / "fixtures"

# Approximate latitude change for 1 km; the model measures distance with haversine.
_LAT_1KM = 0.009009


def _flat_geometry(elevation: float = 100.0) -> list[tuple[float, float, float]]:
    """Build a roughly 1 km route at a constant elevation in meters."""
    return [(-107.0, 38.0, elevation), (-107.0, 38.0 + _LAT_1KM, elevation)]


def _sloped_geometry(elevation_delta_m: float) -> list[tuple[float, float, float]]:
    """Build a roughly 1 km route with the given elevation change in meters."""
    return [(-107.0, 38.0, 100.0), (-107.0, 38.0 + _LAT_1KM, 100.0 + elevation_delta_m)]


def test_fr11_flat_ground_is_about_5_kmh():
    cumulative_seconds = tobler.cumulative_times(_flat_geometry(), pace="average")

    # At roughly 5 km/h, a 1 km flat route takes about 720 seconds (design §4.2).
    assert cumulative_seconds[-1] == pytest.approx(720, rel=0.05)


def test_fr11_gentle_downhill_is_faster_than_flat():
    # The model's fastest speed is at a gentle downhill grade of about -5%.
    flat_duration_s = tobler.cumulative_times(_flat_geometry(), pace="average")[-1]
    downhill_duration_s = tobler.cumulative_times(_sloped_geometry(-50.0), pace="average")[-1]

    assert downhill_duration_s < flat_duration_s


def test_fr11_steep_terrain_hits_the_speed_floor():
    # Very steep terrain should still produce a finite, positive duration.
    cumulative_seconds = tobler.cumulative_times(_sloped_geometry(900.0), pace="average")  # About 90% grade.

    assert 0 < cumulative_seconds[-1] < 3600 * 5  # Less than five hours for this 1 km route.


def test_fr12_pace_factor_scales_time():
    fast_duration_s = tobler.cumulative_times(_flat_geometry(), pace="fast")[-1]
    average_duration_s = tobler.cumulative_times(_flat_geometry(), pace="average")[-1]
    slow_duration_s = tobler.cumulative_times(_flat_geometry(), pace="slow")[-1]

    assert fast_duration_s < average_duration_s < slow_duration_s


def test_missing_elevation_is_treated_as_flat_not_a_crash():
    # With no known elevations, use the flat-ground estimate (US-11).
    geometry = [(-107.0, 38.0, None), (-107.0, 38.0 + _LAT_1KM, None)]

    cumulative_seconds = tobler.cumulative_times(geometry, pace="average")

    assert cumulative_seconds[-1] == pytest.approx(720, rel=0.05)


def test_smoothing_fills_missing_elevations_and_clips_neighborhoods_at_route_ends():
    # Zero is a known elevation; each end averages only the neighbors available there.
    elevations_m = [0.0, None, 10.0, None, 20.0]

    smoothed_elevations = tobler._smooth_elevations(elevations_m)

    assert smoothed_elevations == [5.0, 5.0, 10.0, 15.0, 15.0]


def test_smoothing_keeps_a_neighborhood_with_no_known_elevations_unknown():
    elevations_m = [None, None, None, None, None]

    assert tobler._smooth_elevations(elevations_m) == [None, None, None, None, None]


def test_short_routes_keep_their_elevations_without_smoothing():
    elevations_m = [0.0, None, 10.0]

    smoothed_elevations = tobler._smooth_elevations(elevations_m)

    assert smoothed_elevations == elevations_m
    assert smoothed_elevations is not elevations_m


def test_cumulative_times_starts_at_zero_and_never_decreases():
    cumulative_seconds = tobler.cumulative_times(_sloped_geometry(20.0), pace="average")

    assert cumulative_seconds[0] == 0.0
    assert all(later >= earlier for earlier, later in zip(cumulative_seconds, cumulative_seconds[1:]))


def _dense_climbing_geometry(
    n_segments: int, total_distance_km: float, total_climb_m: float
) -> list[tuple[float, float, float]]:
    """Build the same straight climb at a chosen sampling density.

    Args:
        n_segments: Number of equal-length segments, producing one more point.
        total_distance_km: Approximate horizontal length of the route in km.
        total_climb_m: Elevation gain spread evenly over the route, in meters.

    Returns:
        (Longitude, latitude, elevation_m) points starting at 100 m elevation.
    """
    geometry = []
    for point_index in range(n_segments + 1):
        fraction = point_index / n_segments
        lat = 38.0 + _LAT_1KM * total_distance_km * fraction
        elevation = 100.0 + total_climb_m * fraction
        geometry.append((-107.0, lat, elevation))
    return geometry


def test_dense_short_segments_do_not_ignore_real_elevation_gain():
    # Compare the same climb with 8 m and 4 m segments; both must account for its slope.
    # Bug history: CODE_NOTES.md#hiking-slope-windows.
    coarse_duration_s = tobler.cumulative_times(_dense_climbing_geometry(50, 0.4, 80.0), pace="average")[-1]
    dense_duration_s = tobler.cumulative_times(_dense_climbing_geometry(100, 0.4, 80.0), pace="average")[-1]

    assert dense_duration_s == pytest.approx(coarse_duration_s, rel=0.15)


def test_real_montrose_route_takes_a_plausible_time():
    # Check the recorded 3.05 km Montrose route from ADR-010.
    fixture = json.loads((FIXTURES / "ors_hiking_route.json").read_text())
    geometry = [tuple(point) for point in fixture["features"][0]["geometry"]["coordinates"]]

    cumulative_seconds = tobler.cumulative_times(geometry, pace="average")

    # This gentle route should take roughly 37 minutes at the flat-ground baseline.
    assert cumulative_seconds[-1] / 60 == pytest.approx(37, rel=0.25)


def _bearing_offset(lon: float, lat: float, distance_km: float, bearing_deg: float) -> tuple[float, float]:
    """Approximate a nearby coordinate along a compass bearing.

    Args:
        lon: Starting longitude in degrees.
        lat: Starting latitude in degrees.
        distance_km: Horizontal distance to move in km; intended for meter-scale fixtures.
        bearing_deg: Direction clockwise from north, in degrees (180 is south).

    Returns:
        The new (longitude, latitude) in degrees, using a local approximation.
    """
    latitude_radians = math.radians(lat)
    latitude_offset = (distance_km / 111.32) * math.cos(math.radians(bearing_deg))
    longitude_offset = (distance_km / (111.32 * math.cos(latitude_radians))) * math.sin(math.radians(bearing_deg))
    return lon + longitude_offset, lat + latitude_offset


def test_hairpin_bend_does_not_appear_artificially_steep():
    # Give both paths the same distance and climb; only the bend differs.
    start_lon, start_lat = -107.0, 38.0
    total_climb_m = 2.42
    segment_distance_km = 0.00303  # Each 3.03 m segment is below the 5 m threshold, forcing a merge.

    # Build two straight segments heading north.
    straight_mid_lon, straight_mid_lat = _bearing_offset(start_lon, start_lat, segment_distance_km, bearing_deg=0)
    straight_end_lon, straight_end_lat = _bearing_offset(
        straight_mid_lon, straight_mid_lat, segment_distance_km, bearing_deg=0
    )
    straight_geometry = [
        (start_lon, start_lat, 100.0),
        (straight_mid_lon, straight_mid_lat, 100.0 + total_climb_m / 2),
        (straight_end_lon, straight_end_lat, 100.0 + total_climb_m),
    ]

    # Turn 150 degrees so the endpoints stay distinct; a full reversal tested the wrong guard.
    # Explanation: CODE_NOTES.md#why-the-hairpin-regression-uses-a-150-degree-turn.
    hairpin_mid_lon, hairpin_mid_lat = _bearing_offset(start_lon, start_lat, segment_distance_km, bearing_deg=0)
    hairpin_end_lon, hairpin_end_lat = _bearing_offset(
        hairpin_mid_lon, hairpin_mid_lat, segment_distance_km, bearing_deg=150
    )
    hairpin_geometry = [
        (start_lon, start_lat, 100.0),
        (hairpin_mid_lon, hairpin_mid_lat, 100.0 + total_climb_m / 2),
        (hairpin_end_lon, hairpin_end_lat, 100.0 + total_climb_m),
    ]

    # Verify the approximate coordinates form a bend with a small, nonzero endpoint distance.
    path_distance_km = haversine_km(start_lon, start_lat, hairpin_mid_lon, hairpin_mid_lat) + haversine_km(
        hairpin_mid_lon, hairpin_mid_lat, hairpin_end_lon, hairpin_end_lat
    )
    endpoint_distance_km = haversine_km(start_lon, start_lat, hairpin_end_lon, hairpin_end_lat)
    assert 0.0005 < endpoint_distance_km < path_distance_km * 0.5

    straight_duration_s = tobler.cumulative_times(straight_geometry, pace="average")[-1]
    hairpin_duration_s = tobler.cumulative_times(hairpin_geometry, pace="average")[-1]

    # Matching path distance and climb should give similar times despite the bend.
    assert hairpin_duration_s == pytest.approx(straight_duration_s, rel=0.1)
