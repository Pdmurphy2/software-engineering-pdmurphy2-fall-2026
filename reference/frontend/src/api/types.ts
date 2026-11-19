/** Frontend request/response shapes, maintained alongside backend/app/api/schemas.py. */

export type Mode = "driving" | "hiking";
export type Pace = "slow" | "average" | "fast";

export interface Point {
  lat: number;
  lon: number;
  label?: string;
}

export interface PlanOptions {
  pace: Pace;
  out_and_back: boolean;
}

/** POST /trips/plan's request body -- mirrors backend/app/api/schemas.py's PlanRequest. */
export interface PlanRequest {
  mode: Mode;
  origin: Point;
  destination: Point;
  departure_at: string; // ISO 8601, UTC
  options: PlanOptions;
}

/** Mirrors backend/app/api/schemas.py's CheckpointWeatherOut -- see that class for field meanings. */
export interface CheckpointWeather {
  severity: number | null; // null = Unknown (FR-56), never treated as 0/Clear
  weather_code: number | null;
  worst_slot_at: string | null;
  temperature_c: number | null;
  precip_rate_mm_h: number | null;
  wind_gust_kmh: number | null;
  partial_data: boolean;
  data_quality: "NATIVE_15" | "INTERPOLATED" | "UNAVAILABLE"; // FR-25
  forecast_fetched_at: string | null; // FR-28
}

export interface Checkpoint {
  seq: number;
  lat: number;
  lon: number;
  elevation_m: number | null;
  eta: string;
  cumulative_distance_m: number;
  weather: CheckpointWeather;
}

export interface TripSummary {
  distance_m: number;
  duration_s: number;
  departure_at: string;
  arrival_at: string;
  worst_severity: number | null;
  worst_checkpoint_seq: number | null;
  unknown_checkpoints: number;
}

export interface Route {
  type: "LineString";
  coordinates: [number, number][]; // [lon, lat] pairs, GeoJSON order
}

/** POST /trips/plan's response body -- mirrors backend/app/api/schemas.py's PlanResponse. */
export interface PlanResponse {
  mode: Mode;
  summary: TripSummary;
  route: Route;
  checkpoints: Checkpoint[];
}
