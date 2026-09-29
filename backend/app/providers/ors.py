"""Request driving/hiking routes and US place-search results from openrouteservice."""

from dataclasses import dataclass

import httpx

from app.core.config import settings
from app.providers.retry import ProviderError, request_with_retry

# HeiGIT hosts routing and geocoding under different service paths.
HEIGIT_BASE_URL = "https://api.heigit.org"

# ORS's profile name per travel mode.
_PROFILE_BY_MODE = {
    "driving": "driving-car",
    "hiking": "foot-hiking",
}


class RouteNotFoundError(Exception):
    """ORS couldn't find a route between these points."""


@dataclass
class Step:
    """One turn-by-turn driving instruction spanning a range of route points."""

    distance_m: float
    duration_s: float
    way_points: tuple[int, int]  # Start and end index into Route.geometry.


@dataclass
class Route:
    """A routed path with turn-by-turn steps, in the provider's own units.

    Attributes:
        geometry: (Longitude, latitude, elevation_m) points in travel
            order, matching ORS/GeoJSON's longitude-first convention, not
            the (latitude, longitude) order people usually say aloud.
            elevation_m is None unless elevation was requested (hiking only).
        distance_m: Total route distance in meters.
        duration_s: Total route duration in seconds, as reported by ORS.
        steps: Turn-by-turn instructions. Only the driving time model uses
            these, to distribute duration across geometry segments (design
            §4.1). Hiking gets its own time from geometry and elevation
            instead (ADR-004) and ignores steps even though ORS returns
            them for hiking too.
    """

    geometry: list[tuple[float, float, float | None]]
    distance_m: float
    duration_s: float
    steps: list[Step]


@dataclass
class Place:
    """One geocoding search result."""

    label: str  # Human-readable name, e.g. "Ouray, CO, USA" -- shown directly in the search dropdown.
    lat: float
    lon: float


def geocode(query: str) -> list[Place]:
    """Search for places or addresses matching the query (FR-1).

    Uses a different ORS endpoint from routing, with its own auth style
    (api_key as a query parameter, not an Authorization header) and its
    own "no results" shape (200 with an empty feature list, not a 404).

    Args:
        query: Free-text place or address search string.

    Returns:
        Up to 5 US places in provider order. Empty if nothing matched.

    Raises:
        ProviderError: Retries were exhausted or ORS returned an error status.
    """
    # Request a small US-only result list; geocoding uses query-parameter authentication.
    data = _get_with_retry(
        f"{HEIGIT_BASE_URL}/pelias/v1/search",
        params={"api_key": settings.ors_api_key, "text": query, "boundary.country": "US", "size": 5},
    )
    # Translate GeoJSON longitude-first coordinates into named fields.
    return [
        Place(
            label=feature["properties"]["label"],
            lon=feature["geometry"]["coordinates"][0],
            lat=feature["geometry"]["coordinates"][1],
        )
        for feature in data["features"]
    ]


def get_route(origin: tuple[float, float], destination: tuple[float, float], mode: str) -> Route:
    """Request a route between two points for the given travel mode.

    Args:
        origin: Starting (longitude, latitude) in degrees.
        destination: Ending (longitude, latitude) in degrees.
        mode: Travel mode, either "driving" or "hiking".

    Returns:
        The routed path, its distance and duration, and turn-by-turn steps.

    Raises:
        RouteNotFoundError: The provider could not find a route between
            the points.
        ProviderError: Retries were exhausted or ORS returned an error status.
    """
    # Select the routing profile and request elevation only for the hiking model.
    profile = _PROFILE_BY_MODE[mode]
    body: dict = {"coordinates": [list(origin), list(destination)]}
    if mode == "hiking":
        # Elevation feeds the Tobler hiking-time model; driving doesn't need it.
        body["elevation"] = True

    data = _post_with_retry(f"{HEIGIT_BASE_URL}/openrouteservice/v2/directions/{profile}/geojson", body)
    return _parse_route(data)


def _post_with_retry(url: str, body: dict) -> dict:
    """POST with retry (FR-54); raise on a route-not-found or error status."""
    response = request_with_retry(
        lambda: httpx.post(url, json=body, headers={"Authorization": settings.ors_api_key}, timeout=10.0)
    )

    if response.status_code == 404:
        raise RouteNotFoundError(response.json()["error"]["message"])

    if response.status_code >= 400:
        # An unexpected, non-retryable error (bad request, auth, ...) -- not something to retry past.
        raise ProviderError(f"ORS returned {response.status_code}")

    return response.json()


def _get_with_retry(url: str, params: dict) -> dict:
    """GET with retry (FR-54); raise on an error status."""
    response = request_with_retry(lambda: httpx.get(url, params=params, timeout=10.0))

    if response.status_code >= 400:
        raise ProviderError(f"ORS returned {response.status_code}")

    return response.json()


def _parse_route(data: dict) -> Route:
    """Parse ORS's GeoJSON directions response into a Route."""
    feature = data["features"][0]
    segment = feature["properties"]["segments"][0]

    # Elevation is a third coordinate value, present only when requested.
    geometry = [
        (point[0], point[1], point[2] if len(point) > 2 else None)
        for point in feature["geometry"]["coordinates"]
    ]
    steps = [
        Step(distance_m=step["distance"], duration_s=step["duration"], way_points=tuple(step["way_points"]))
        for step in segment["steps"]
    ]

    return Route(
        geometry=geometry,
        distance_m=segment["distance"],
        duration_s=segment["duration"],
        steps=steps,
    )
