"""Turn place names or addresses into coordinates using openrouteservice's search service"""

import math
import os

from fastapi import HTTPException
import httpx


def search_places(query: str) -> list[dict]:
    """Look up a short list of US places for the user to choose from

    Args:
        query: Place name or address, already trimmed and checked by the endpoint

    Returns:
        Up to five provider matches in their original order, each with a display
        label and named lat/lon fields in degrees
        An empty list means the provider found no matches

    Raises:
        HTTPException: 503 if ORS_API_KEY is missing, or 502 if the search service
            cannot be reached, rejects the request, or returns unreadable places
    """
    # Reuse the routing key, keeping it on the backend
    api_key = os.environ.get("ORS_API_KEY", "")
    if not api_key:
        raise HTTPException(status_code=503, detail="The place search service is not configured")

    # This service accepts its key as a query parameter rather than a routing header
    params = {"api_key": api_key, "text": query, "boundary.country": "USA", "size": 5}
    try:
        response = httpx.get("https://api.heigit.org/pelias/v1/search", params=params, timeout=10.0)
    except httpx.RequestError as error:
        raise HTTPException(status_code=502, detail="Could not reach the place search service") from error

    if not response.is_success:
        raise HTTPException(status_code=502, detail="The place search service could not complete the request")

    # Translate GeoJSON's longitude-first pairs into named fields for the form
    try:
        features = response.json()["features"]
        if not isinstance(features, list):
            raise ValueError("Expected a list of places")

        places = []
        for feature in features[:5]:
            geometry = feature["geometry"]
            coordinates = geometry["coordinates"]
            label = feature["properties"]["label"]
            if geometry["type"] != "Point" or not isinstance(coordinates, list) or len(coordinates) != 2:
                raise ValueError("Expected a longitude and latitude")

            lon, lat = coordinates
            if any(type(value) not in (int, float) or not math.isfinite(value) for value in coordinates):
                raise ValueError("Expected finite numeric coordinates")
            if not -180 <= lon <= 180 or not -90 <= lat <= 90:
                raise ValueError("Expected coordinates within geographic bounds")
            if not isinstance(label, str) or not label.strip():
                raise ValueError("Expected a place label")

            places.append({"label": label, "lat": lat, "lon": lon})
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise HTTPException(status_code=502, detail="The place search service returned unreadable places") from error

    return places
