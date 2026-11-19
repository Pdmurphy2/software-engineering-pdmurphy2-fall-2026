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
    JSON decoding and payload parsing failures propagate unchanged.

    Args:
        query: Free-text place or address search string.

    Returns:
        Up to 5 US places in provider order. Empty if nothing matched.

    Raises:
        ProviderError: Retries were exhausted or ORS returned an error status.
    """
    # Request a small US-only result list; geocoding uses query-parameter authentication.
    params = {
        "api_key": settings.ors_api_key,
        "text": query,
        "boundary.country": "US",
        "size": 5,
    }
    data = _get_with_retry(f"{HEIGIT_BASE_URL}/pelias/v1/search", params=params)

    # Translate GeoJSON longitude-first coordinates into named fields.
    places = []
    for feature in data["features"]:
        label = feature["properties"]["label"]
        coordinates = feature["geometry"]["coordinates"]
        place = Place(
            label=label,
            lon=coordinates[0],
            lat=coordinates[1],
        )
        places.append(place)
    return places


def get_route(origin: tuple[float, float], destination: tuple[float, float], mode: str) -> Route:
    """Request a route between two points for the given travel mode.

    JSON decoding and payload parsing failures propagate unchanged.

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
    request_body: dict = {"coordinates": [list(origin), list(destination)]}
    if mode == "hiking":
        # Elevation feeds the Tobler hiking-time model; driving doesn't need it.
        request_body["elevation"] = True

    route_url = f"{HEIGIT_BASE_URL}/openrouteservice/v2/directions/{profile}/geojson"
    response_data = _post_with_retry(route_url, request_body)
    return _parse_route(response_data)


def _post_with_retry(url: str, body: dict) -> dict:
    """POST a routing request and decode its successful response (FR-54).

    Args:
        url: Full routing endpoint for the selected travel profile.
        body: JSON request fields, including longitude-first coordinates.

    Returns:
        Decoded provider JSON. JSON/payload parsing errors propagate unchanged.

    Raises:
        RouteNotFoundError: ORS returned 404 with its route-error message.
        ProviderError: Retries were exhausted or another error status was returned.
    """
    # Each retry sends the same body, with the API key in the Authorization header.
    def send_request() -> httpx.Response:
        """Perform one routing request with a 10-second timeout."""
        return httpx.post(url, json=body, headers={"Authorization": settings.ors_api_key}, timeout=10.0)

    response = request_with_retry(send_request)

    # Routing distinguishes a missing route from other provider failures.
    if response.status_code == 404:
        raise RouteNotFoundError(response.json()["error"]["message"])

    if response.status_code >= 400:
        # An unexpected, non-retryable error (bad request, auth, ...) -- not something to retry past.
        raise ProviderError(f"ORS returned {response.status_code}")

    return response.json()


def _get_with_retry(url: str, params: dict) -> dict:
    """GET place-search results and decode the successful response (FR-54).

    Args:
        url: Full geocoding endpoint.
        params: Query parameters containing the API key, search text, and filters.

    Returns:
        Decoded provider JSON. JSON decoding errors propagate unchanged.

    Raises:
        ProviderError: Retries were exhausted or ORS returned an error status.
    """
    # The retry helper reruns the request; JSON parsing happens after it finishes.
    def send_request() -> httpx.Response:
        """Perform one place-search request with a 10-second timeout."""
        return httpx.get(url, params=params, timeout=10.0)

    response = request_with_retry(send_request)

    if response.status_code >= 400:
        raise ProviderError(f"ORS returned {response.status_code}")

    return response.json()


def _parse_route(data: dict) -> Route:
    """Read the first route feature and its first segment from ORS GeoJSON.

    Args:
        data: Decoded directions response, with longitude-first geometry and
            segment/step distances in meters and durations in seconds.

    Returns:
        A route with geometry triples and turn-by-turn steps. A point without a
        third coordinate gets None for elevation; coordinates stay longitude-first.

    Raises:
        KeyError: A required payload field is missing.
        IndexError: A required feature, segment, or longitude/latitude value is missing.
    """
    feature = data["features"][0]
    segment = feature["properties"]["segments"][0]

    # Keep longitude-first order and preserve elevation when a third value is present.
    geometry = []
    for point in feature["geometry"]["coordinates"]:
        longitude = point[0]
        latitude = point[1]
        elevation_m = None
        if len(point) > 2:
            elevation_m = point[2]
        geometry.append((longitude, latitude, elevation_m))

    # Step point indices refer to the geometry above, in the same travel order.
    steps = []
    for step_data in segment["steps"]:
        step = Step(
            distance_m=step_data["distance"],
            duration_s=step_data["duration"],
            way_points=tuple(step_data["way_points"]),
        )
        steps.append(step)

    return Route(
        geometry=geometry,
        distance_m=segment["distance"],
        duration_s=segment["duration"],
        steps=steps,
    )
