"""Calculate horizontal distances for both driving and hiking routes."""

import math

_EARTH_RADIUS_KM = 6371.0


def haversine_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Calculate the surface distance between two coordinates on a sphere.

    Args:
        lon1: Starting longitude in degrees.
        lat1: Starting latitude in degrees.
        lon2: Ending longitude in degrees.
        lat2: Ending latitude in degrees.

    Returns:
        Great-circle distance in kilometers, using the modeled Earth radius.
    """
    # Convert latitude and coordinate differences to radians for trigonometry.
    start_lat_radians, end_lat_radians = math.radians(lat1), math.radians(lat2)
    latitude_delta_radians = math.radians(lat2 - lat1)
    longitude_delta_radians = math.radians(lon2 - lon1)

    # The haversine formula finds the central angle; radius converts it to distance.
    haversine_term = (
        math.sin(latitude_delta_radians / 2) ** 2
        + math.cos(start_lat_radians) * math.cos(end_lat_radians) * math.sin(longitude_delta_radians / 2) ** 2
    )
    return 2 * _EARTH_RADIUS_KM * math.asin(math.sqrt(haversine_term))


def cumulative_distances_m(geometry: list[tuple[float, float, float | None]]) -> list[float]:
    """Accumulate horizontal distance along the route.

    Args:
        geometry: (Longitude, latitude, elevation_m) points in travel order.
            Coordinates are degrees; elevation is ignored.

    Returns:
        Cumulative meters at each point, starting at 0.0. A single point
        returns [0.0]; empty input also returns the initial [0.0].
    """
    # Sum adjacent point distances, converting kilometers to meters once per segment.
    cumulative_meters = [0.0]
    for point_index in range(1, len(geometry)):
        segment_distance_km = haversine_km(
            geometry[point_index - 1][0], geometry[point_index - 1][1],
            geometry[point_index][0], geometry[point_index][1],
        )
        cumulative_meters.append(cumulative_meters[-1] + segment_distance_km * 1000)
    return cumulative_meters
