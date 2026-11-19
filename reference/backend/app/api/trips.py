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
    """Plan a trip and translate domain failures into HTTP errors.

    Args:
        request: Validated endpoints, mode, departure, and hiking options.
        db: Request session used by the forecast cache; get_db owns the transaction.

    Returns:
        Route geometry, trip summary, and checkpoint weather in the API schema.

    Raises:
        HTTPException: 400 when routing finds no path or the trip exceeds its
            limit; 502 for an unhandled provider failure.
    """
    try:
        trip = trip_planner.plan(
            # Build longitude-first tuples for the planner and routing provider.
            origin=(request.origin.lon, request.origin.lat),
            destination=(request.destination.lon, request.destination.lat),
            mode=request.mode,
            departure_at=request.departure_at,
            pace=request.options.pace,
            out_and_back=request.options.out_and_back,
            db=db,
        )
    except RouteNotFoundError as exc:
        raise HTTPException(status_code=400, detail={"error": {"code": "ROUTE_NOT_FOUND", "message": str(exc)}}) from exc
    except RouteTooLongError as exc:
        raise HTTPException(status_code=400, detail={"error": {"code": "ROUTE_TOO_LONG", "message": str(exc)}}) from exc
    except ProviderError as exc:
        # Routing failures reach here; handled weather failures become Unknown checkpoints.
        raise HTTPException(status_code=502, detail={"error": {"code": "PROVIDER_ERROR", "message": str(exc)}}) from exc

    return _to_response(trip)


def _to_response(trip: TripPlan) -> PlanResponse:
    """Build API response models from the planner's completed trip.

    Args:
        trip: Completed geometry, summary, and checkpoint weather. Longitude/latitude
            are degrees, elevations/distances are meters, and durations are seconds.

    Returns:
        Response models with 2D longitude-first route coordinates and checkpoint
        details. Missing weather measurements stay None, serialized as JSON null.
    """
    # Copy the trip totals into the summary expected by the frontend.
    summary = TripSummaryOut(
        distance_m=trip.distance_m,
        duration_s=trip.duration_s,
        departure_at=trip.departure_at,
        arrival_at=trip.arrival_at,
        worst_severity=trip.worst_severity,
        worst_checkpoint_seq=trip.worst_checkpoint_seq,
        unknown_checkpoints=trip.unknown_checkpoints,
    )

    # Map geometry uses 2D pairs; checkpoint responses carry their own elevations.
    route_coordinates = []
    for longitude, latitude, _elevation_m in trip.geometry:
        route_coordinates.append([longitude, latitude])
    route = RouteOut(coordinates=route_coordinates)

    # Copy weather as-is: None means unknown, while zero can be a real measurement.
    checkpoints = []
    for checkpoint in trip.checkpoints:
        weather = CheckpointWeatherOut(
            severity=checkpoint.weather.severity,
            weather_code=checkpoint.weather.weather_code,
            worst_slot_at=checkpoint.weather.worst_slot_at,
            temperature_c=checkpoint.weather.temperature_c,
            precip_rate_mm_h=checkpoint.weather.precip_rate_mm_h,
            wind_gust_kmh=checkpoint.weather.wind_gust_kmh,
            partial_data=checkpoint.weather.partial_data,
            data_quality=checkpoint.weather.data_quality,
            forecast_fetched_at=checkpoint.weather.forecast_fetched_at,
        )
        checkpoint_response = CheckpointOut(
            seq=checkpoint.seq,
            lat=checkpoint.lat,
            lon=checkpoint.lon,
            elevation_m=checkpoint.elevation_m,
            eta=checkpoint.eta,
            cumulative_distance_m=checkpoint.cumulative_distance_m,
            weather=weather,
        )
        checkpoints.append(checkpoint_response)

    return PlanResponse(mode=trip.mode, summary=summary, route=route, checkpoints=checkpoints)
