"""Request/response models for POST /api/v1/trips/plan (docs/design.md §7.1)."""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Point(BaseModel):
    # found via external audit: an unconstrained float let an out-of-range
    # or non-finite value (the frontend's Number("") == 0 bug fed one path
    # to this; a malformed direct API call could feed others) through as a
    # "valid" point instead of being rejected as the nonsense it is
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    label: str | None = None


class PlanOptions(BaseModel):
    pace: Literal["slow", "average", "fast"] = "average"
    out_and_back: bool = False


class PlanRequest(BaseModel):
    mode: Literal["driving", "hiking"]
    origin: Point
    destination: Point
    departure_at: datetime
    options: PlanOptions = PlanOptions()

    @field_validator("departure_at")
    @classmethod
    def _assume_utc_if_naive(cls, value: datetime) -> datetime:
        # a timestamp with no "Z"/offset (easy to send by hand via /docs,
        # or from a client that isn't careful) would otherwise silently
        # never match any forecast slot downstream -- datetime equality
        # doesn't raise for naive-vs-aware, it just always returns False
        # -- so every checkpoint would come back Unknown with no error at
        # all. The system is UTC internally throughout (NFR-18), so assume
        # UTC here rather than reject: correct for the common "forgot the
        # Z" case, not just loud about it.
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class RouteOut(BaseModel):
    # GeoJSON LineString shape (design.md §7.1's example response) --
    # coordinates are [lon, lat], GeoJSON's order, not [lat, lon]
    type: Literal["LineString"] = "LineString"
    coordinates: list[list[float]]


class CheckpointWeatherOut(BaseModel):
    severity: int | None  # None = Unknown (FR-56)
    weather_code: int | None
    worst_slot_at: datetime | None
    temperature_c: float | None
    precip_rate_mm_h: float | None
    wind_gust_kmh: float | None
    partial_data: bool
    data_quality: str  # FR-25: NATIVE_15 | INTERPOLATED | UNAVAILABLE
    forecast_fetched_at: datetime | None  # FR-28


class CheckpointOut(BaseModel):
    seq: int
    lat: float
    lon: float
    elevation_m: float | None
    eta: datetime
    cumulative_distance_m: float
    weather: CheckpointWeatherOut


class TripSummaryOut(BaseModel):
    distance_m: float
    duration_s: float
    departure_at: datetime
    arrival_at: datetime
    worst_severity: int | None
    worst_checkpoint_seq: int | None
    unknown_checkpoints: int


class PlanResponse(BaseModel):
    mode: str
    summary: TripSummaryOut
    route: RouteOut
    checkpoints: list[CheckpointOut]


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail
