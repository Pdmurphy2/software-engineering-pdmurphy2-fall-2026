"""Plan routes, checkpoint arrival times, and weather conditions (design §3).

The API layer translates requests and errors to HTTP; this module returns data.
Pipeline decisions: CODE_NOTES.md#trip-planning-order.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.planning import checkpoints as checkpoint_gen
from app.planning.geo import cumulative_distances_m
from app.planning.travel_time import driving, tobler
from app.providers import ors
from app.weather import forecast_service, window

_MAX_HIKING_DISTANCE_M = 50_000  # FR-7: hiking routes longer than 50 km are rejected.
_MAX_DRIVING_DURATION_S = 12 * 60 * 60  # FR-7: driving routes longer than 12 hours are rejected.


class RouteTooLongError(Exception):
    """The route exceeds this mode's distance/duration limit (FR-7)."""


@dataclass
class PlannedCheckpoint:
    """A checkpoint's coordinates, estimated arrival, and evaluated weather."""

    seq: int  # Zero-based position in the trip's checkpoint list.
    lat: float
    lon: float
    elevation_m: float | None  # None when route elevation is unavailable.
    eta: datetime
    cumulative_distance_m: float
    weather: window.WindowResult


@dataclass
class TripPlan:
    """Route details and the weather summary for one driving or hiking trip.

    Attributes:
        geometry: (Longitude, latitude, elevation_m) points in travel order,
            including the return path for an out-and-back hike.
        worst_severity: Highest known severity, or None when all are unknown.
        worst_checkpoint_seq: First checkpoint with that severity, or None.
        unknown_checkpoints: Number of checkpoints without a known severity.
    """

    mode: str
    geometry: list[tuple[float, float, float | None]]
    distance_m: float
    duration_s: float
    departure_at: datetime
    arrival_at: datetime
    checkpoints: list[PlannedCheckpoint]
    worst_severity: int | None
    worst_checkpoint_seq: int | None
    unknown_checkpoints: int


def plan(
    origin: tuple[float, float],
    destination: tuple[float, float],
    mode: str,
    departure_at: datetime,
    pace: str,
    out_and_back: bool,
    db: Session,
) -> TripPlan:
    """Build a trip with checkpoint ETAs, weather, and the worst known severity.

    Fetches a route and reads or populates the forecast cache. The caller
    owns the database transaction; this function does not commit it.

    Args:
        origin: Starting (longitude, latitude) in degrees.
        destination: Ending (longitude, latitude) in degrees; the turnaround
            point for an out-and-back hike.
        mode: Travel mode, either "driving" or "hiking".
        departure_at: Departure timestamp; callers supply a UTC-aware value.
        pace: "slow", "average", or "fast"; used only for hiking.
        out_and_back: Whether to append the reversed hiking route. Ignored
            for driving.
        db: Open database session used to read and store cached forecasts.

    Returns:
        A TripPlan containing geometry, elapsed distance and time, checkpoint
        weather, and the first checkpoint with the highest known severity.
        Unavailable weather is counted as unknown and leaves the route usable.

    Raises:
        ors.RouteNotFoundError: The provider cannot route between the points.
        RouteTooLongError: Hiking distance exceeds 50 km, including a return
            leg, or driving time exceeds 12 hours.
        ors.ProviderError: The routing provider request fails.
        sqlalchemy.exc.SQLAlchemyError: A forecast-cache database operation fails.
    """
    # Fetch the route and add the return path for an out-and-back hike (FR-15).
    route = ors.get_route(origin=origin, destination=destination, mode=mode)

    geometry = route.geometry
    if mode == "hiking" and out_and_back:
        # Skip the first reversed point to avoid duplicating the turnaround.
        geometry = geometry + list(reversed(geometry))[1:]

    # Check hiking distance before calculating times or fetching forecasts (FR-7).
    total_distance_m = cumulative_distances_m(geometry)[-1]
    if mode == "hiking" and total_distance_m > _MAX_HIKING_DISTANCE_M:
        raise RouteTooLongError(f"hiking route is {total_distance_m / 1000:.1f} km, over the 50 km limit")

    # Driving uses provider step durations; hiking uses slope and the chosen pace.
    if mode == "driving":
        cumulative_seconds = driving.cumulative_times(route.geometry, route.steps)
        if cumulative_seconds[-1] > _MAX_DRIVING_DURATION_S:
            # Driving's limit needs the calculated duration, but still precedes forecasts.
            duration_hours = cumulative_seconds[-1] / 3600
            raise RouteTooLongError(f"driving route is {duration_hours:.1f} hours, over the 12-hour limit")
    else:
        cumulative_seconds = tobler.cumulative_times(geometry, pace=pace)

    # Place checkpoints using the selected model's times, then request their forecasts.
    route_checkpoints = checkpoint_gen.generate(geometry, cumulative_seconds, departure_at)

    checkpoint_coords = [(checkpoint.lat, checkpoint.lon) for checkpoint in route_checkpoints]
    forecasts_by_coord = forecast_service.get_forecasts(checkpoint_coords, db)  # Weather uses latitude first.

    # Track missing forecasts separately from the highest known severity.
    planned_checkpoints: list[PlannedCheckpoint] = []
    worst_severity: int | None = None
    worst_checkpoint_seq: int | None = None
    unknown_checkpoints = 0

    for checkpoint in route_checkpoints:
        # Evaluate weather near arrival; a tie keeps the first worst checkpoint.
        weather_result = window.evaluate(
            checkpoint.eta, forecasts_by_coord[(checkpoint.lat, checkpoint.lon)], mode=mode
        )
        if weather_result.severity is None:
            unknown_checkpoints += 1
        elif worst_severity is None or weather_result.severity > worst_severity:
            worst_severity = weather_result.severity
            worst_checkpoint_seq = checkpoint.seq

        # Attach the weather result to the checkpoint's position and arrival time.
        planned_checkpoints.append(
            PlannedCheckpoint(
                seq=checkpoint.seq,
                lat=checkpoint.lat,
                lon=checkpoint.lon,
                elevation_m=checkpoint.elevation_m,
                eta=checkpoint.eta,
                cumulative_distance_m=checkpoint.cumulative_distance_m,
                weather=weather_result,
            )
        )

    # Return the full geometry for the map together with the checkpoint summary.
    total_duration_s = cumulative_seconds[-1]

    return TripPlan(
        mode=mode,
        geometry=geometry,
        distance_m=total_distance_m,
        duration_s=total_duration_s,
        departure_at=departure_at,
        arrival_at=departure_at + timedelta(seconds=total_duration_s),
        checkpoints=planned_checkpoints,
        worst_severity=worst_severity,
        worst_checkpoint_seq=worst_checkpoint_seq,
        unknown_checkpoints=unknown_checkpoints,
    )
