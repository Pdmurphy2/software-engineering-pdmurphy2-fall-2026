"""Receive browser requests and return the backend's responses"""

from fastapi import FastAPI, HTTPException, Query

from backend.checkpoints import generate_checkpoints
from backend.hiking import cumulative_hiking_times
from backend.place_search import search_places
from backend.routing import get_route
from backend.schemas import Trail, TripRequest
from backend.severity import rate_checkpoints
from backend.trails import find_trails
from backend.weather import attach_weather

app = FastAPI()


@app.get("/health")
def health_check():
    return "hi"


@app.get("/what")
def what():
    return "It worked?"


@app.get("/api/places/search")
def find_places(q: str = Query(min_length=2, max_length=200)):
    """Search for place names or addresses without exposing the provider key

    Args:
        q: Search text, from 2 through 200 characters with surrounding spaces removed

    Returns:
        Up to five US matches with label, lat, and lon, or an empty list for no matches

    Raises:
        HTTPException: 422 for a query shorter than two trimmed characters,
            503 for missing configuration, or 502 for a provider failure
    """
    query = q.strip()
    if len(query) < 2:
        raise HTTPException(status_code=422, detail="Enter at least two characters to search")
    return search_places(query)


@app.get("/api/trails", response_model=list[Trail])
def list_trails(q: str = Query(default="", max_length=100)):
    """Return catalog trails with an optional name search

    Args:
        q: Case-insensitive name text up to 100 characters; blank returns every trail

    Returns:
        Trails sorted by name, with one-way catalog meters and named endpoints in degrees
        No matching trails returns an empty list

    Raises:
        HTTPException: 503 if the catalog is not configured or the database query fails
    """
    return find_trails(q)


@app.post("/api/trips/plan")
def receive_trip(trip: TripRequest):
    """Fetch a route after the submitted trip passes the input checks

    Args:
        trip: Validated origin and destination in degrees, driving or hiking mode,
            and a departure timestamp in UTC

    Returns:
        A confirmation message, accepted inputs under 'trip', and path and totals
        under 'route' with meters for distance and seconds for duration
        Driving uses provider time and hiking uses an average-pace Tobler estimate
        'checkpoints' contains departure, fifteen-minute, and arrival positions
        with UTC ETAs, elapsed seconds, cumulative meters, and optional elevation
        Each checkpoint includes three weather readings around its rounded ETA
        Weather failures leave unavailable data while preserving the route
        'weather_summary' identifies the worst known rating and counts incomplete data

    Raises:
        HTTPException: 400 if no route is found, 503 if routing is not configured,
            or 502 if the routing provider fails or returns an unreadable route
    """
    # FastAPI checks TripRequest before calling this function
    route = get_route(trip)

    # pop retrieves the internal timeline and removes that field from the route response
    elapsed_seconds = route.pop("elapsed_seconds")

    # Hiking uses our distance-and-slope model instead of the provider's walking time
    if trip.mode == "hiking":
        elapsed_seconds = cumulative_hiking_times(route["coordinates"])
        route["duration_s"] = elapsed_seconds[-1]

    # Both modes now supply a time for every point, so checkpoint placement is shared
    checkpoints = generate_checkpoints(route["coordinates"], elapsed_seconds, trip.departure_at)

    # Add forecast windows to the existing checkpoint dictionaries
    attach_weather(checkpoints)

    # Rate each reading, select checkpoint worsts, and summarize known and unknown results
    weather_summary = rate_checkpoints(checkpoints, trip.mode)

    return {
        "message": "Route found",
        "trip": trip,
        "route": route,
        "checkpoints": checkpoints,
        "weather_summary": weather_summary,
    }
