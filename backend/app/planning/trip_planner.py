"""Orchestrates the full planning pipeline: route -> travel time ->
checkpoints -> forecasts -> severity (docs/design.md §3, "TripPlanner").

Framework-agnostic on purpose — no FastAPI or HTTP concepts here, so this
is testable by calling a function, and the API layer (chunk 7b) stays a
thin translation from HTTP to this and back.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.planning import checkpoints as checkpoint_gen
from app.planning.geo import cumulative_distances_m
from app.planning.travel_time import driving, tobler
from app.providers import ors
from app.weather import forecast_service, window

_MAX_HIKING_DISTANCE_M = 50_000  # FR-7: hiking routes longer than 50km are rejected
_MAX_DRIVING_DURATION_S = 12 * 60 * 60  # FR-7: driving routes longer than 12 hours are rejected


class RouteTooLongError(Exception):
    """The route exceeds this mode's distance/duration limit (FR-7)."""


@dataclass
class PlannedCheckpoint:
    seq: int
    lat: float
    lon: float
    elevation_m: float | None
    eta: datetime
    cumulative_distance_m: float
    weather: window.WindowResult


@dataclass
class TripPlan:
    mode: str
    # (lon, lat, elevation_or_None) per point, in travel order -- the
    # same geometry the checkpoints were generated from (including the
    # out-and-back extension, if any). Was already computed internally;
    # exposing it costs nothing and is what lets the map (chunk 8b) draw
    # an accurate route line instead of straight lines between checkpoints.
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
    """origin/destination are (lon, lat) — ORS's convention, since this
    calls ors.get_route directly; the API layer is responsible for
    translating a user-facing (lat, lon) request into this order.

    Can raise ors.RouteNotFoundError, RouteTooLongError, or a provider
    ProviderError — this function doesn't catch them. Mapping those to HTTP responses is the
    API layer's job (chunk 7b), not this one's.
    """
    route = ors.get_route(origin=origin, destination=destination, mode=mode)

    geometry = route.geometry
    if mode == "hiking" and out_and_back:
        # append the reversed route, minus the duplicate turnaround point
        # (design.md §4.2's out-and-back approach — FR-15, hiking only)
        geometry = geometry + list(reversed(geometry))[1:]

    total_distance_m = cumulative_distances_m(geometry)[-1]
    if mode == "hiking" and total_distance_m > _MAX_HIKING_DISTANCE_M:
        # bail before spending any travel-time/checkpoint/forecast work on
        # a trip we're going to reject anyway
        raise RouteTooLongError(f"hiking route is {total_distance_m / 1000:.1f} km, over the 50 km limit")

    # the two travel-time models take genuinely different inputs (driving
    # needs ORS's steps; hiking needs a pace and the possibly out-and-back
    # -extended geometry) — see NOTES.md for why that means no shared
    # interface, just a plain dispatch
    if mode == "driving":
        cumulative_times = driving.cumulative_times(route.geometry, route.steps)
        if cumulative_times[-1] > _MAX_DRIVING_DURATION_S:
            # driving's limit is on duration, not distance (FR-7), so
            # unlike hiking's check above it can't happen until the
            # travel-time model has actually run -- still bails before
            # checkpoint generation/forecast fetching, the expensive part
            hours = cumulative_times[-1] / 3600
            raise RouteTooLongError(f"driving route is {hours:.1f} hours, over the 12-hour limit")
    else:
        cumulative_times = tobler.cumulative_times(geometry, pace=pace)

    checkpoints = checkpoint_gen.generate(geometry, cumulative_times, departure_at)

    coords = [(cp.lat, cp.lon) for cp in checkpoints]
    forecasts_by_coord = forecast_service.get_forecasts(coords, db)

    planned: list[PlannedCheckpoint] = []
    worst_severity: int | None = None
    worst_checkpoint_seq: int | None = None
    unknown_checkpoints = 0

    for cp in checkpoints:
        result = window.evaluate(cp.eta, forecasts_by_coord[(cp.lat, cp.lon)], mode=mode)
        if result.severity is None:
            unknown_checkpoints += 1
        elif worst_severity is None or result.severity > worst_severity:
            worst_severity = result.severity
            worst_checkpoint_seq = cp.seq

        planned.append(
            PlannedCheckpoint(
                seq=cp.seq,
                lat=cp.lat,
                lon=cp.lon,
                elevation_m=cp.elevation_m,
                eta=cp.eta,
                cumulative_distance_m=cp.cumulative_distance_m,
                weather=result,
            )
        )

    total_duration_s = cumulative_times[-1]

    return TripPlan(
        mode=mode,
        geometry=geometry,
        distance_m=total_distance_m,
        duration_s=total_duration_s,
        departure_at=departure_at,
        arrival_at=departure_at + timedelta(seconds=total_duration_s),
        checkpoints=planned,
        worst_severity=worst_severity,
        worst_checkpoint_seq=worst_checkpoint_seq,
        unknown_checkpoints=unknown_checkpoints,
    )
