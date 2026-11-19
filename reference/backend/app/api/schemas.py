"""Request/response models for POST /api/v1/trips/plan (docs/design.md §7.1)."""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Point(BaseModel):
    """A latitude/longitude coordinate, range-checked to reject nonsense values."""

    # Geographic ranges reject out-of-range and non-finite coordinates; zero is valid.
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
        """Attach UTC to an offset-free timestamp; preserve an explicitly supplied offset.

        Background: CODE_NOTES.md#why-a-naive-eta-is-normalized-instead-of-rejected.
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
    """Application error payload placed inside FastAPI's "detail" field.

    Request-validation errors use FastAPI's separate 422 response format.
    """

    error: ErrorDetail
