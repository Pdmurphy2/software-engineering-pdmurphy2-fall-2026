"""Request/response models for POST /api/v1/trips/plan (docs/design.md §7.1)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class Point(BaseModel):
    lat: float
    lon: float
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
