"""Measure horizontal distances between route points"""

import math


def horizontal_distance_m(start: list[float], end: list[float]) -> float:
    """Estimate the surface distance between two locations on a spherical Earth

    Args:
        start: Longitude then latitude in degrees, with optional elevation ignored
        end: Longitude then latitude in degrees, with optional elevation ignored
            Both points must contain valid numeric geographic coordinates

    Returns:
        Horizontal distance in meters, excluding the effect of elevation

    Raises:
        IndexError: If either point is missing longitude or latitude
    """
    # Trigonometry uses radians rather than the degrees supplied by the provider
    start_latitude = math.radians(start[1])
    end_latitude = math.radians(end[1])
    latitude_change = math.radians(end[1] - start[1])
    longitude_change = math.radians(end[0] - start[0])

    # Haversine measures an angle at Earth's center from the two surface locations
    latitude_term = math.sin(latitude_change / 2) ** 2
    longitude_term = math.cos(start_latitude) * math.cos(end_latitude) * math.sin(longitude_change / 2) ** 2
    haversine_term = latitude_term + longitude_term

    # Rounding near opposite points can otherwise put the square root above one
    haversine_term = min(1.0, max(0.0, haversine_term))
    central_angle = 2 * math.asin(math.sqrt(haversine_term))

    # Use Earth's approximate mean radius in meters to turn the angle into distance
    earth_radius_m = 6_371_000
    return earth_radius_m * central_angle
