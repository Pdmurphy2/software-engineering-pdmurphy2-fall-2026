"""Shared geospatial math for the planning pipeline."""

import math

_EARTH_RADIUS_KM = 6371.0


def haversine_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Great-circle distance between two lon/lat points, in km."""
    lat1_r, lat2_r = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1_r) * math.cos(lat2_r) * math.sin(dlon / 2) ** 2
    return 2 * _EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def cumulative_distances_m(geometry: list[tuple[float, float, float | None]]) -> list[float]:
    """Distance in meters at each point in `geometry`; result[0] is 0.0.

    Pure geometry — same for driving and hiking, so it isn't inside either
    travel-time model. Checkpoints need this alongside cumulative time.
    """
    distances = [0.0]
    for i in range(1, len(geometry)):
        step_km = haversine_km(geometry[i - 1][0], geometry[i - 1][1], geometry[i][0], geometry[i][1])
        distances.append(distances[-1] + step_km * 1000)
    return distances
