"""Fetch driving or hiking routes from openrouteservice and report request failures"""

import math
import os

from fastapi import HTTPException
import httpx

from backend.driving import cumulative_driving_times
from backend.schemas import TripRequest


def get_route(trip: TripRequest) -> dict:
    """Request a real path between the validated trip's two locations

    Args:
        trip: Origin and destination in degrees and mode of driving or hiking
            Departure is not sent to the provider, so this is not a traffic forecast

    Returns:
        A dictionary with coordinates in longitude-first order, distance_m in meters,
        and duration_s in seconds for driving
        Hiking points include elevation in meters as their third value
        Hiking duration_s is None here, leaving main to calculate it from elevation
        elapsed_seconds contains driving times at route points, or None for hiking
        The endpoint removes this internal timeline before returning the route

    Raises:
        HTTPException: 503 if ORS_API_KEY is missing, 400 if no route is found,
            or 502 if the provider cannot be reached, rejects the request, or
            returns an unreadable route
    """
    # Read the key from the container's environment rather than putting it in code
    api_key = os.environ.get("ORS_API_KEY", "")
    if not api_key:
        raise HTTPException(status_code=503, detail="The routing service is not configured")

    # The provider uses its own names for our two travel modes
    profile = "driving-car"
    if trip.mode == "hiking":
        profile = "foot-hiking"

    # GeoJSON uses longitude first, even though our form shows latitude first
    request_body = {
        "coordinates": [
            [trip.origin.lon, trip.origin.lat],
            [trip.destination.lon, trip.destination.lat],
        ],
    }
    if trip.mode == "hiking":
        request_body["elevation"] = True

    # The key stays on the backend and travels in the provider request's header
    url = f"https://api.heigit.org/openrouteservice/v2/directions/{profile}/geojson"
    try:
        response = httpx.post(url, json=request_body, headers={"Authorization": api_key}, timeout=10.0)
    except httpx.RequestError as error:
        raise HTTPException(status_code=502, detail="Could not reach the routing service") from error

    # A missing route is different from a provider outage or rejected API key
    if response.status_code == 404:
        raise HTTPException(status_code=400, detail="No route was found between these locations")
    if not response.is_success:
        raise HTTPException(status_code=502, detail="The routing service could not complete the request")

    # Extract the first route and check that its path and totals are usable
    try:
        data = response.json()
        route_feature = data["features"][0]  # GeoJSON stores routes in a list
        geometry = route_feature["geometry"]
        coordinates = geometry["coordinates"]
        route_summary = route_feature["properties"]["summary"]
        distance_m = float(route_summary["distance"])

        if geometry["type"] != "LineString" or len(coordinates) < 2:
            raise ValueError("Expected a route with at least two points")
        if not math.isfinite(distance_m) or distance_m < 0:
            raise ValueError("Expected a nonnegative route distance")

        # Hiking needs a third value for elevation at every route point
        required_coordinate_count = 2  # Longitude and latitude
        if trip.mode == "hiking":
            required_coordinate_count = 3  # Longitude, latitude, and elevation
        for point in coordinates:
            if len(point) < required_coordinate_count or not all(math.isfinite(value) for value in point):
                raise ValueError("Expected complete numeric route coordinates")

        # Driving uses provider time; hiking will use distance and slope instead
        duration_s = None
        elapsed_seconds = None
        if trip.mode == "driving":
            duration_s = float(route_summary["duration"])
            if not math.isfinite(duration_s) or duration_s < 0:
                raise ValueError("Expected a nonnegative driving duration")
            steps = route_feature["properties"]["segments"][0]["steps"]
            elapsed_seconds = cumulative_driving_times(coordinates, steps, duration_s)
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise HTTPException(status_code=502, detail="The routing service returned an unreadable route") from error

    return {
        "coordinates": coordinates,
        "distance_m": distance_m,
        "duration_s": duration_s,
        "elapsed_seconds": elapsed_seconds,
    }
