"""POST /api/v1/trips/plan (docs/design.md §7.1)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.schemas import (
    CheckpointOut,
    CheckpointWeatherOut,
    PlanRequest,
    PlanResponse,
    RouteOut,
    TripSummaryOut,
)
from app.db.session import get_db
from app.planning import trip_planner
from app.planning.trip_planner import RouteTooLongError, TripPlan
from app.providers.ors import RouteNotFoundError
from app.providers.retry import ProviderError

router = APIRouter()


@router.post("/trips/plan", response_model=PlanResponse)
def plan_trip(request: PlanRequest, db: Session = Depends(get_db)) -> PlanResponse:
    """Plan a trip and return its route, checkpoints, and weather (design §7.1).

    Translates trip_planner's exceptions to the documented HTTP error
    codes (design §7.5); trip_planner itself stays framework-agnostic.
    """
    try:
        trip = trip_planner.plan(
            # The request is user-facing (lat, lon); trip_planner and ORS
            # both expect (lon, lat) -- this swap is the one place that
            # translation happens.
            origin=(request.origin.lon, request.origin.lat),
            destination=(request.destination.lon, request.destination.lat),
            mode=request.mode,
            departure_at=request.departure_at,
            pace=request.options.pace,
            out_and_back=request.options.out_and_back,
            db=db,
        )
    except RouteNotFoundError as exc:
        raise HTTPException(
            status_code=400, detail={"error": {"code": "ROUTE_NOT_FOUND", "message": str(exc)}}
        ) from exc
    except RouteTooLongError as exc:
        raise HTTPException(
            status_code=400, detail={"error": {"code": "ROUTE_TOO_LONG", "message": str(exc)}}
        ) from exc
    except ProviderError as exc:
        # Covers both ORS and Open-Meteo -- they share this exception type
        # (app.providers.retry), and design §7.5 doesn't distinguish which
        # provider failed at the HTTP level.
        raise HTTPException(
            status_code=502, detail={"error": {"code": "PROVIDER_ERROR", "message": str(exc)}}
        ) from exc

    return _to_response(trip)


def _to_response(trip: TripPlan) -> PlanResponse:
    """Translate trip_planner's domain objects into the API's response schema."""
    return PlanResponse(
        mode=trip.mode,
        summary=TripSummaryOut(
            distance_m=trip.distance_m,
            duration_s=trip.duration_s,
            departure_at=trip.departure_at,
            arrival_at=trip.arrival_at,
            worst_severity=trip.worst_severity,
            worst_checkpoint_seq=trip.worst_checkpoint_seq,
            unknown_checkpoints=trip.unknown_checkpoints,
        ),
        route=RouteOut(coordinates=[[lon, lat] for lon, lat, _elevation in trip.geometry]),
        checkpoints=[
            CheckpointOut(
                seq=cp.seq,
                lat=cp.lat,
                lon=cp.lon,
                elevation_m=cp.elevation_m,
                eta=cp.eta,
                cumulative_distance_m=cp.cumulative_distance_m,
                weather=CheckpointWeatherOut(
                    severity=cp.weather.severity,
                    weather_code=cp.weather.weather_code,
                    worst_slot_at=cp.weather.worst_slot_at,
                    temperature_c=cp.weather.temperature_c,
                    precip_rate_mm_h=cp.weather.precip_rate_mm_h,
                    wind_gust_kmh=cp.weather.wind_gust_kmh,
                    partial_data=cp.weather.partial_data,
                    data_quality=cp.weather.data_quality,
                    forecast_fetched_at=cp.weather.forecast_fetched_at,
                ),
            )
            for cp in trip.checkpoints
        ],
    )
