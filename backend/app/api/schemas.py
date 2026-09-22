"""Request/response models for POST /api/v1/trips/plan (docs/design.md §7.1)."""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Point(BaseModel):
    """A latitude/longitude coordinate, range-checked to reject nonsense values."""

    # Range constraints close a real gap: an unconstrained float let an
    # out-of-range or non-finite value (e.g. the frontend's Number("")
    # bug, or a malformed direct API call) through as a "valid" point.
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    label: str | None = None


class PlanOptions(BaseModel):
    """Optional trip settings. pace applies only to hiking's travel-time model."""

    pace: Literal["slow", "average", "fast"] = "average"
    out_and_back: bool = False


class PlanRequest(BaseModel):
    """POST /trips/plan's request body -- mirrors trip_planner.plan()'s parameters."""

    mode: Literal["driving", "hiking"]
    origin: Point
    destination: Point
    departure_at: datetime
    options: PlanOptions = PlanOptions()

    @field_validator("departure_at")
    @classmethod
    def _assume_utc_if_naive(cls, value: datetime) -> datetime:
        """Treat a timestamp with no "Z"/offset as UTC instead of rejecting it.

        The system is UTC internally throughout (NFR-18); this corrects
        the common "forgot the Z" case rather than just being loud about
        it. Background:
        CODE_NOTES.md#why-a-naive-eta-is-normalized-instead-of-rejected.
        """
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class RouteOut(BaseModel):
    """A GeoJSON LineString (design §7.1) -- coordinates are [lon, lat], GeoJSON's order."""

    type: Literal["LineString"] = "LineString"
    coordinates: list[list[float]]


class CheckpointWeatherOut(BaseModel):
    """Mirrors app.weather.window.WindowResult -- see that class for field meanings."""

    severity: int | None  # None = Unknown (FR-56).
    weather_code: int | None
    worst_slot_at: datetime | None
    temperature_c: float | None
    precip_rate_mm_h: float | None
    wind_gust_kmh: float | None
    partial_data: bool
    data_quality: str  # FR-25: NATIVE_15 | INTERPOLATED | UNAVAILABLE.
    forecast_fetched_at: datetime | None  # FR-28.


class CheckpointOut(BaseModel):
    """Mirrors app.planning.trip_planner.PlannedCheckpoint -- see that class for field meanings."""

    seq: int
    lat: float
    lon: float
    elevation_m: float | None
    eta: datetime
    cumulative_distance_m: float
    weather: CheckpointWeatherOut


class TripSummaryOut(BaseModel):
    """Trip-level totals, mirroring the relevant fields of app.planning.trip_planner.TripPlan."""

    distance_m: float
    duration_s: float
    departure_at: datetime
    arrival_at: datetime
    worst_severity: int | None
    worst_checkpoint_seq: int | None
    unknown_checkpoints: int


class PlanResponse(BaseModel):
    """POST /trips/plan's response body (design §7.1)."""

    mode: str
    summary: TripSummaryOut
    route: RouteOut
    checkpoints: list[CheckpointOut]


class ErrorDetail(BaseModel):
    """A machine-readable error code plus a human-readable message (design §7.5)."""

    code: str
    message: str


class ErrorResponse(BaseModel):
    """The error response shape every endpoint uses (design §7.5)."""

    error: ErrorDetail
