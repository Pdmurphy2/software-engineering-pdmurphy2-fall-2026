"""openrouteservice adapter: two points + a mode in, a Route out.

Only provider that does routing (data-sources.md: "no routing fallback in
Version 1"), so this is a plain module, not an interface with one
implementation — see AGENTS.md's rule against that.
"""

from dataclasses import dataclass

import httpx

from app.core.config import settings
from app.providers.retry import ProviderError, request_with_retry

ORS_BASE_URL = "https://api.openrouteservice.org"

# ORS's profile name per travel mode
_PROFILE_BY_MODE = {
    "driving": "driving-car",
    "hiking": "foot-hiking",
}


class RouteNotFoundError(Exception):
    """ORS couldn't find a route between these points."""


@dataclass
class Step:
    distance_m: float
    duration_s: float
    way_points: tuple[int, int]  # start/end index into Route.geometry


@dataclass
class Route:
    # (lon, lat, elevation_m) per point — lon-first to match ORS/GeoJSON,
    # not the (lat, lon) order people usually say out loud. elevation_m is
    # None unless we asked for it (hiking only).
    geometry: list[tuple[float, float, float | None]]
    distance_m: float
    duration_s: float
    # turn-by-turn steps; only used by the driving time model (design.md
    # §4.1) to distribute duration across geometry segments. Hiking gets
    # its own time from geometry + elevation instead (ADR-004) and ignores
    # this even though ORS returns it for hiking too.
    steps: list[Step]


@dataclass
class Place:
    label: str  # human-readable, e.g. "Ouray, CO, USA" -- shown directly in the search dropdown
    lat: float
    lon: float


def geocode(query: str) -> list[Place]:
    """Place/address search (FR-1) -- a different ORS endpoint from routing,
    with its own auth style (api_key as a query param, not the Authorization
    header) and its own response shape (GeoJSON FeatureCollection, features
    possibly empty -- ORS returns 200 with no results, not a 404)."""
    data = _get_with_retry(
        f"{ORS_BASE_URL}/geocode/search",
        params={"api_key": settings.ors_api_key, "text": query, "boundary.country": "US", "size": 5},
    )
    return [
        Place(
            label=feature["properties"]["label"],
            lon=feature["geometry"]["coordinates"][0],
            lat=feature["geometry"]["coordinates"][1],
        )
        for feature in data["features"]
    ]


def get_route(origin: tuple[float, float], destination: tuple[float, float], mode: str) -> Route:
    """origin/destination are (lon, lat). mode is "driving" or "hiking"."""
    profile = _PROFILE_BY_MODE[mode]
    body: dict = {"coordinates": [list(origin), list(destination)]}
    if mode == "hiking":
        # elevation feeds the Tobler hiking-time model; driving doesn't need it
        body["elevation"] = True

    data = _post_with_retry(f"{ORS_BASE_URL}/v2/directions/{profile}/geojson", body)
    return _parse_route(data)


def _post_with_retry(url: str, body: dict) -> dict:
    # FR-54, shared with Open-Meteo: retry transient failures with backoff
    response = request_with_retry(
        lambda: httpx.post(url, json=body, headers={"Authorization": settings.ors_api_key}, timeout=10.0)
    )

    if response.status_code == 404:
        raise RouteNotFoundError(response.json()["error"]["message"])

    if response.status_code >= 400:
        # unexpected, non-retryable error (bad request, auth, ...) —
        # not something to retry past
        raise ProviderError(f"ORS returned {response.status_code}")

    return response.json()


def _get_with_retry(url: str, params: dict) -> dict:
    response = request_with_retry(lambda: httpx.get(url, params=params, timeout=10.0))

    if response.status_code >= 400:
        raise ProviderError(f"ORS returned {response.status_code}")

    return response.json()


def _parse_route(data: dict) -> Route:
    feature = data["features"][0]
    segment = feature["properties"]["segments"][0]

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
