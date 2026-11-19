# System Design

**Related:** [Requirements](requirements.md) · [User Stories](user-stories.md) · [Data Sources](data-sources.md) · [Decisions](decisions.md)

> **Full design, with a smaller running build.** This document preserves the course's larger
> architecture. The current app has driving and hiking planning, place search, a map and timeline,
> registration/login/logout, and the trail catalog. It uses plain PostgreSQL and no worker.
> Saved trips, preferences, account deletion, notifications, admin tools, NWS alerts, and hourly
> fallback remain planned. See [requirements §1.4a](requirements.md#14a-this-weeks-build-v1-slice)
> for the exact boundary and [REPO_STRUCTURE.md](../REPO_STRUCTURE.md) for the code that runs today.

---

## 1. Architecture Overview

The full design has four runtime components sharing one PostgreSQL/PostGIS database:

| Component | Responsibility |
|---|---|
| **Frontend** (React) | Trip form, map, timeline, elevation profile, account and admin pages |
| **API** (FastAPI) | Authentication, trip planning pipeline, saved trips, admin endpoints |
| **Worker** (APScheduler) | NWS alert sync, saved-trip re-checks, notifications, cleanup |
| **Database** (PostgreSQL + PostGIS) | Users, trips, checkpoints, caches, alerts, provider usage, settings |

Trip planning runs **on request** inside the API (not pre-ingested), because routes are user-specific. Expensive or shared data (forecasts, alerts, NWS grid lookups) is cached in the database.

```mermaid
flowchart LR
    subgraph Browser
        UI[React App<br/>MapLibre · Recharts]
    end

    subgraph Backend
        API[FastAPI<br/>REST API]
        PLAN[Planning Engine<br/>checkpoints · travel time]
        WX[Weather Engine<br/>windows · severity]
        WORKER[Worker<br/>APScheduler]
    end

    DB[(PostgreSQL + PostGIS)]

    subgraph Providers
        ORS[openrouteservice<br/>routes · elevation · geocode]
        OM[Open-Meteo<br/>15-min forecasts]
        NWS[NWS API<br/>alerts · hourly fallback]
    end

    MAIL[Email Service]

    UI -->|HTTPS JSON| API
    API --> PLAN
    API --> WX
    PLAN --> ORS
    WX --> OM
    WX -.fallback.-> NWS
    API --> DB
    WX --> DB
    WORKER --> NWS
    WORKER --> WX
    WORKER --> DB
    WORKER --> MAIL
```

---

## 2. Backend Module Structure

This diagram shows the full design. The current Python code uses direct functions and module calls
for its routing, travel-time, weather, and retry logic; see the implemented-code tour linked above.

```mermaid
classDiagram
    direction LR

    class RoutingProvider {
        <<interface>>
        +route(points, mode, options) Route
        +geocode(query) List~Place~
    }
    class ForecastProvider {
        <<interface>>
        +forecast(cells, start, end) SeriesByCell
    }
    class AlertProvider {
        <<interface>>
        +active_alerts() List~Alert~
        +zone_geometry(zone_id) Geometry
    }
    class ORSAdapter
    class OpenMeteoAdapter
    class NWSForecastAdapter
    class NWSAlertAdapter

    RoutingProvider <|.. ORSAdapter
    ForecastProvider <|.. OpenMeteoAdapter
    ForecastProvider <|.. NWSForecastAdapter
    AlertProvider <|.. NWSAlertAdapter

    class TravelTimeModel {
        <<interface>>
        +cumulative_times(route, options) List~float~
    }
    class DrivingTimeModel
    class ToblerHikingModel

    TravelTimeModel <|.. DrivingTimeModel
    TravelTimeModel <|.. ToblerHikingModel

    class TripPlanner {
        +plan(request) TripPlan
    }
    class CheckpointGenerator {
        +generate(route, times, interval) List~Checkpoint~
    }
    class ForecastService {
        -cache
        -primary: ForecastProvider
        -fallback: ForecastProvider
        +series_for(checkpoints) Dict
    }
    class WindowEvaluator {
        +evaluate(checkpoint, series) WindowResult
    }
    class SeverityRules {
        +score(slot, mode) int
    }
    class AlertMatcher {
        +match(checkpoints) Dict
    }
    class ProviderGuard {
        +call(provider, fn) Result
        -retry_with_backoff()
        -record_usage()
        -enforce_quota()
    }

    TripPlanner --> RoutingProvider
    TripPlanner --> TravelTimeModel
    TripPlanner --> CheckpointGenerator
    TripPlanner --> ForecastService
    TripPlanner --> WindowEvaluator
    TripPlanner --> AlertMatcher
    WindowEvaluator --> SeverityRules
    ForecastService --> ForecastProvider
    ORSAdapter ..> ProviderGuard
    OpenMeteoAdapter ..> ProviderGuard
    NWSForecastAdapter ..> ProviderGuard
    NWSAlertAdapter ..> ProviderGuard
```

**Patterns used**
- **Adapter:** each external API sits behind an interface, so providers can be replaced or mocked (NFR-16).
- **Strategy:** `TravelTimeModel` selects driving or hiking time calculation at runtime. (The running
  build uses a plain mode branch in `trip_planner.plan()` instead, because the two models take
  different inputs — see ADR-023.)
- **Chain of responsibility / fallback:** `ForecastService` tries the primary provider, then the fallback.
- **Decorator-style guard:** `ProviderGuard` wraps every outbound call with retries, timeouts, usage tracking, and quota enforcement.

---

## 3. Trip Planning Pipeline

```mermaid
sequenceDiagram
    actor U as User
    participant FE as Frontend
    participant API as API
    participant P as TripPlanner
    participant ORS as openrouteservice
    participant F as ForecastService
    participant C as Forecast Cache (DB)
    participant OM as Open-Meteo
    participant N as NWS (fallback)
    participant A as AlertMatcher (DB)

    U->>FE: Enter A, B, departure, mode
    FE->>API: POST /api/v1/trips/plan
    API->>API: Validate input, rate limit, quota check
    API->>P: plan(request)
    P->>ORS: Directions (profile, elevation for hiking)
    ORS-->>P: Geometry, steps, durations, elevation
    P->>P: TravelTimeModel → cumulative times
    P->>P: CheckpointGenerator → checkpoints
    P->>F: series_for(checkpoints)
    F->>C: Look up cached cells
    alt Cache miss
        F->>OM: One batched request for missing cells
        alt Open-Meteo fails
            F->>N: Hourly forecast per missing cell
        end
        F->>C: Store series (TTL 60 min)
    end
    F-->>P: Series per checkpoint
    P->>P: WindowEvaluator → worst slot per checkpoint
    P->>A: Match active alerts to checkpoints
    A-->>P: Alerts per checkpoint
    P->>P: Build summary, store trip
    P-->>API: TripPlan
    API-->>FE: 200 JSON
    FE-->>U: Map, timeline, summary
```

**Failure policy**

| Failure | Behavior |
|---|---|
| Geocoding fails | Ask the user to pick a point on the map instead |
| Routing fails | Return an error; no partial results (route is required) |
| Primary forecast fails | Use NWS hourly fallback; label checkpoints accordingly |
| Both forecast sources fail | Return route and checkpoints with severity "Unknown" and a banner |
| Alert data is stale (> 15 min) | Show results with a "Alerts may be out of date" banner |
| Routing quota ≥ 95% | Refuse new plans with HTTP 503; cached trips remain viewable |

---

## 4. Algorithms

### 4.1 Driving Travel Time

openrouteservice returns route **steps**, each with a `distance`, `duration`, and `way_points` index range into the route geometry.

1. For each step, compute the geodesic length of each geometry segment within its index range.
2. Distribute the step's duration across its segments in proportion to segment length.
3. Accumulate to get a travel time at every geometry vertex.
4. Add stop durations at waypoints (FR-16, Could).

This keeps ORS's speed modeling (road types, speed limits) while giving time resolution at every vertex.

### 4.2 Hiking Travel Time (Tobler's Hiking Function)

For each segment between consecutive 3D route points:

```
horizontal_km = haversine(p1, p2)
slope         = (elev2 − elev1) / (horizontal_km × 1000)
speed_kmh     = 6 × exp(−3.5 × |slope + 0.05|) × pace_factor
speed_kmh     = max(speed_kmh, 0.5)                        # floor for very steep terrain
segment_hours = horizontal_km / speed_kmh
```

| Setting | Value |
|---|---|
| Pace factors | Slow 0.8 · Average 1.0 · Fast 1.2 |
| Rest time | 0–20 minutes per hour of moving time (default 0), added proportionally |
| Elevation smoothing | Moving average over a 5-point window before computing slopes, to reduce DEM noise |
| Slope clamp | Slopes limited to ±1.0 (45°) |
| Minimum segment length | Segments shorter than 5 m are merged with the next segment |
| Missing elevation | Treat as flat and show a warning (US-11) |

On flat ground this gives about 5.0 km/h (≈ 3.1 mph), with the fastest speed on a gentle downhill of about 5%.

**GPX uploads (FR-14):** parse the first track, merge its segments, and use track elevations when present. If elevations are missing, fill them from the Open-Meteo Elevation API.
**Out-and-back (FR-15):** append the reversed geometry to the route before computing times.

### 4.3 Checkpoint Generation

```
targets = [0, I, 2I, 3I, ...] while target < total_time, then total_time
for each target t:
    find vertex index k where cumulative_time[k] ≤ t ≤ cumulative_time[k+1]
    fraction = (t − time[k]) / (time[k+1] − time[k])
    location = interpolate(vertex[k], vertex[k+1], fraction)
    elevation = interpolate(elev[k], elev[k+1], fraction)       # hiking
    eta = departure + t
```

- `I` is the checkpoint interval (default 15 minutes).
- If the final target is within 2 minutes of the previous checkpoint, the previous checkpoint is replaced by the destination to avoid near-duplicates.
- Maximum 48 checkpoints for driving (12 hours) and a matching limit for hiking.

### 4.4 Forecast Retrieval and Caching

**Cells:** checkpoint coordinates are snapped to a 0.02° grid (≈ 2 km), a little finer than typical model grid spacing, so nearby checkpoints share one forecast series.

**Cache key:** `(cell_lat, cell_lon, source)` → series covering the next 7 days, `expires_at = fetched_at + 60 min` (HRRR updates hourly).

**Request strategy**
1. Collect unique cells for the trip.
2. Load unexpired cache entries.
3. Request all missing cells from Open-Meteo in one batched call (multiple coordinates per request; confirm batch size during the feasibility spike).
4. Variables requested at 15-minute resolution: `weather_code`, `temperature_2m`, `precipitation`, `wind_gusts_10m`, `wind_speed_10m`, `visibility`, `lightning_potential` (confirm which are native vs. interpolated during the spike).
5. All times requested in UTC.

**Data quality labeling**

| Label | Rule |
|---|---|
| `NATIVE_15` | Slot time within the native 15-minute horizon (setting, default 48 h) and values are non-null |
| `INTERPOLATED` | Slot time beyond the native horizon; values come from hourly model output |
| `HOURLY_FALLBACK` | Values came from NWS hourly forecast (nearest hour used for each slot) |
| `UNAVAILABLE` | No usable values |

> **Spike task:** determine whether requesting the HRRR model explicitly returns nulls beyond its horizon. If so, use that to set `NATIVE_15` precisely instead of relying on the horizon setting.

**Precipitation note:** 15-minute precipitation is a sum over the preceding 15 minutes. It is converted to an hourly-equivalent rate (× 4) before applying intensity thresholds.

### 4.5 Weather Window Evaluation

```
slot0  = round_to_nearest_15(eta)
window = [slot0 − 15 min, slot0, slot0 + 15 min]

for each slot in window:
    if values missing → severity = UNKNOWN
    else severity = SeverityRules.score(slot, mode)

known = slots with severity ≠ UNKNOWN
if known is empty → result = UNKNOWN / UNAVAILABLE
else worst = max(known, key = (severity, precip_rate, wind_gust))

if any slot is UNKNOWN and worst.severity < 2:
    flag result as "partial data"
```

Active NWS alerts matched to the checkpoint raise the checkpoint severity to the alert's mapped level if that is higher (§5.2).

**Trip summary:** the checkpoint with the maximum severity (ties broken by earliest ETA), plus counts of checkpoints at each severity and any `UNKNOWN` checkpoints.

### 4.6 NWS Alert Matching

The worker syncs all active NWS alerts every 5 minutes (FR-52).

1. Alerts with polygon geometry are stored directly.
2. Alerts without geometry list `affectedZones`; zone geometries are fetched once and cached (`nws_zones`), and the alert's area is the union of its zones.
3. At plan time, a PostGIS query finds alerts whose area contains a checkpoint **and** whose `effective ≤ ETA ≤ ends` (or `expires` when `ends` is null).

### 4.7 Saved-Trip Re-check

Runs hourly for saved trips with notifications on and departure within 48 hours.

1. Reuse stored route and checkpoints (no new routing request).
2. Recompute window results with fresh forecasts and alerts.
3. For each checkpoint, compare new severity with the last stored severity.
4. Notify if any checkpoint increased **and** now meets the user's threshold, subject to the cooldown (FR-45).
5. Store new results and the evaluation timestamp.

If the departure time has already passed, the trip is skipped.

---

## 5. Severity Model

### 5.1 Levels

| Level | Name | Meaning | UI color / icon |
|---|---|---|---|
| — | Unknown | No usable data | Gray / question mark |
| 0 | Clear | No notable weather | Green / check |
| 1 | Light | Minor impact | Blue / info |
| 2 | Moderate | Slower travel or discomfort | Yellow / caution |
| 3 | Severe | Hazardous; consider changing plans | Orange / warning |
| 4 | Dangerous | Serious risk (e.g., thunderstorms, warnings) | Red / stop |

### 5.2 Default Rules (stored in `severity_rules`, editable by admins)

A slot's severity is the **maximum** of all matching rules.

**Weather code (WMO) rules — both modes**

| WMO codes | Condition | Severity |
|---|---|---|
| 0–3 | Clear to overcast | 0 |
| 45, 48 | Fog | 1 (driving: 2) |
| 51, 53, 61, 80 | Drizzle, light rain, light showers | 1 |
| 71, 77, 85 | Light snow, snow grains, light snow showers | 2 |
| 55, 63, 81 | Heavy drizzle, moderate rain, moderate showers | 2 |
| 65, 82 | Heavy rain, violent showers | 3 |
| 73, 75, 86 | Moderate to heavy snow | 3 |
| 56, 57, 66, 67 | Freezing drizzle or rain | 3 (driving: 4) |
| 95, 96, 99 | Thunderstorm (with or without hail) | 4 |

**Threshold rules**

| Measure | Driving | Hiking |
|---|---|---|
| Wind gust → 2 | ≥ 35 mph | ≥ 25 mph |
| Wind gust → 3 | ≥ 50 mph | ≥ 40 mph |
| Wind gust → 4 | ≥ 65 mph | ≥ 55 mph |
| Precip rate → 3 | ≥ 0.3 in/h | ≥ 0.3 in/h |
| Visibility → 2 | < 1 mi | — |
| Visibility → 3 | < 0.25 mi | < 0.1 mi |
| Temperature → 2 | ≤ 0 °F or ≥ 105 °F | ≤ 20 °F or ≥ 90 °F |
| Temperature → 3 | — | ≤ 0 °F or ≥ 100 °F |
| Lightning potential → 3 | Above admin-set threshold (tune in spike) | Same |

**NWS alert rules**

| Alert type | Severity |
|---|---|
| Any *Warning* | 4 |
| Any *Watch* | 3 |
| Any *Advisory* | 2 |
| Other statements | 1 |

> These thresholds are reasonable starting points, not validated standards. The team should review them after the feasibility spike and document changes in [decisions.md](decisions.md).

---

## 6. Data Model

```mermaid
erDiagram
    USERS ||--o{ TRIPS : owns
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--|| USER_PREFERENCES : has
    TRIPS ||--o{ CHECKPOINTS : contains
    CHECKPOINTS ||--o| CHECKPOINT_WEATHER : "evaluated as"
    CHECKPOINTS ||--o{ CHECKPOINT_ALERTS : "affected by"
    NWS_ALERTS ||--o{ CHECKPOINT_ALERTS : "applies to"
    TRIPS ||--o{ NOTIFICATIONS : "subject of"
    PROVIDERS ||--o{ PROVIDER_USAGE : tracks
    PROVIDERS ||--o{ PROVIDER_CALL_LOG : logs
    USERS ||--o{ TRAIL_RATINGS : rates
    USERS ||--o{ TRAIL_FAVORITES : favorites
    TRAILS ||--o{ TRAIL_RATINGS : "rated by"
    TRAILS ||--o{ TRAIL_FAVORITES : "favorited by"

    USERS {
        uuid id PK
        text email UK
        text password_hash
        text role "user | admin"
        bool is_active
        timestamptz created_at
    }
    USER_PREFERENCES {
        uuid user_id PK,FK
        text default_mode
        text default_pace
        text units "imperial | metric"
        text timezone
        int notify_threshold "default 2"
    }
    TRIPS {
        uuid id PK
        uuid user_id FK "null for anonymous"
        text name
        text mode "driving | hiking"
        jsonb request "origin, destination, waypoints, options"
        timestamptz departure_at
        geometry route_geom "LineStringZ, 4326"
        float distance_m
        float duration_s
        timestamptz arrival_at
        int worst_severity
        timestamptz evaluated_at
        bool is_saved
        bool notifications_on
        text share_token UK
        timestamptz expires_at
        timestamptz last_notified_at
        timestamptz created_at
    }
    CHECKPOINTS {
        uuid id PK
        uuid trip_id FK
        int seq
        geometry location "PointZ, 4326"
        float elevation_m
        float cumulative_distance_m
        float offset_s
        timestamptz eta
        text cell_key
    }
    CHECKPOINT_WEATHER {
        uuid checkpoint_id PK,FK
        int severity "null = unknown"
        text condition
        int weather_code
        timestamptz worst_slot_at
        float temperature_c
        float precip_mm_per_h
        float wind_gust_ms
        float visibility_m
        text data_quality
        bool partial_data
        jsonb window_slots
        timestamptz forecast_fetched_at
    }
    FORECAST_CACHE {
        text cell_key PK
        text source PK
        jsonb series
        timestamptz fetched_at
        timestamptz expires_at
    }
    NWS_ALERTS {
        text id PK
        text event
        text severity
        text headline
        geometry area "MultiPolygon"
        timestamptz effective
        timestamptz ends
        timestamptz expires
        timestamptz synced_at
    }
    NWS_ZONES {
        text zone_id PK
        geometry area
        timestamptz fetched_at
    }
    NWS_POINTS {
        text cell_key PK
        text grid_id
        int grid_x
        int grid_y
        text forecast_hourly_url
    }
    CHECKPOINT_ALERTS {
        uuid checkpoint_id PK,FK
        text alert_id PK,FK
    }
    NOTIFICATIONS {
        uuid id PK
        uuid user_id FK
        uuid trip_id FK
        text message
        int severity
        bool emailed
        bool is_read
        timestamptz created_at
    }
    SEVERITY_RULES {
        uuid id PK
        text mode "driving | hiking | both"
        text measure
        text operator
        text value
        int severity
        bool is_active
    }
    APP_SETTINGS {
        text key PK
        jsonb value
    }
    PROVIDERS {
        text name PK
        int daily_limit
        int minute_limit
        bool is_enabled
    }
    PROVIDER_USAGE {
        text provider PK,FK
        date day PK
        int requests
        int errors
    }
    PROVIDER_CALL_LOG {
        bigint id PK
        text provider FK
        text endpoint
        int status
        int latency_ms
        text error
        timestamptz called_at
    }
    JOB_RUNS {
        uuid id PK
        text job_name
        timestamptz started_at
        timestamptz finished_at
        text status
        int items_processed
        text error
    }
    TRAILS {
        uuid id PK
        text name
        text region
        float trailhead_lat
        float trailhead_lon
        float destination_lat
        float destination_lon
        float distance_m
        float elevation_gain_m
        timestamptz created_at
    }
    TRAIL_RATINGS {
        uuid trail_id PK,FK
        uuid user_id PK,FK
        int stars "1-5"
        timestamptz created_at
    }
    TRAIL_FAVORITES {
        uuid user_id PK,FK
        uuid trail_id PK,FK
        timestamptz created_at
    }
```

**Notes**
- Internal units are metric/SI; conversion to imperial happens in the frontend.
- GiST indexes on `trips.route_geom`, `checkpoints.location`, `nws_alerts.area`, `nws_zones.area`.
- B-tree indexes on `checkpoints(trip_id, seq)`, `trips(user_id, departure_at)`, `forecast_cache(expires_at)`, `trips(expires_at)`.
- `provider_call_log` rows older than 14 days are purged nightly.
- Migrations are managed with Alembic.
- `TRAILS`/`TRAIL_RATINGS`/`TRAIL_FAVORITES` are next-phase (§3.11, ADR-021), not part of the original
  Version 1 design — a small, curated, DB-seeded catalog, not a live external search. `distance_m`/
  `elevation_gain_m` are static physical properties of the trail; estimated hiking *time* stays
  dynamic (depends on pace/date) and is computed by the existing planner from `trailhead`/
  `destination`, not stored here. Average rating is computed on read (`AVG(stars)` grouped by
  `trail_id`), not denormalized onto `TRAILS` — the dataset is small enough that a cached column
  would only add a sync-bug risk for no real benefit.

---

## 7. REST API

Base path: `/api/v1`. Current responses are JSON; the planned GPX upload uses multipart.
OpenAPI docs are served at `/docs`.

### 7.1 Planning (public)

The current build exposes place search and trip planning. The other endpoints in this table belong
to the full design and are not implemented yet.

| Method | Path | Purpose | Stories | Build |
|---|---|---|---|---|
| GET | `/geocode?q=` | Search places | US-1 | Built |
| POST | `/trips/plan` | Plan a trip | US-3–US-27 | Built |
| POST | `/trips/plan/gpx` | Plan a hiking trip from an uploaded GPX file (multipart) | US-14 | Planned |
| GET | `/trips/{id}` | Get a trip (owner or share token) | US-26, US-30 | Planned |
| POST | `/trips/{id}/refresh` | Re-evaluate weather (no new route) | US-29 | Planned |
| GET | `/trips/shared/{token}` | View a shared trip | US-30 | Planned |

The following JSON matches the built `POST /api/v1/trips/plan` request and response models in
`backend/app/api/schemas.py`. The timestamp is illustrative; use a near-future time when trying the
live endpoint because the forecast service cannot provide past forecasts.

**Example request body**
```json
{
  "mode": "driving",
  "origin": { "lat": 39.5505, "lon": -107.3248, "label": "Glenwood Springs, CO" },
  "destination": { "lat": 39.7392, "lon": -104.9903, "label": "Denver, CO" },
  "departure_at": "2026-09-18T14:00:00Z",
  "options": { "pace": "average", "out_and_back": false }
}
```

**Example response (route points and checkpoints shortened)**
```json
{
  "mode": "driving",
  "summary": {
    "distance_m": 253000,
    "duration_s": 9600,
    "departure_at": "2026-09-18T14:00:00Z",
    "arrival_at": "2026-09-18T16:40:00Z",
    "worst_severity": 4,
    "worst_checkpoint_seq": 10,
    "unknown_checkpoints": 0
  },
  "route": {
    "type": "LineString",
    "coordinates": [[-107.3248, 39.5505], [-104.9903, 39.7392]]
  },
  "checkpoints": [
    {
      "seq": 10,
      "lat": 39.68,
      "lon": -105.93,
      "elevation_m": 3401,
      "eta": "2026-09-18T16:30:00Z",
      "cumulative_distance_m": 244000,
      "weather": {
        "severity": 4,
        "weather_code": 95,
        "worst_slot_at": "2026-09-18T16:45:00Z",
        "temperature_c": 8.1,
        "precip_rate_mm_h": 6.4,
        "wind_gust_kmh": 64.4,
        "partial_data": false,
        "data_quality": "NATIVE_15",
        "forecast_fetched_at": "2026-09-18T13:02:11Z"
      }
    }
  ]
}
```

A real response includes all route coordinates and checkpoints. `severity: null` means the
checkpoint's weather is Unknown; it does not mean Clear.

### 7.2 Auth and Account

Registration, login, logout, and current-user lookup are built. Preferences and account deletion
remain planned.

| Method | Path | Purpose | Stories |
|---|---|---|---|
| POST | `/auth/register` | Create account | US-32 |
| POST | `/auth/login` | Log in (sets HTTP-only cookie) | US-33 |
| POST | `/auth/logout` | Log out (requires session and CSRF token) | US-33 |
| GET | `/auth/me` | Return the current account | US-33 |
| GET / PUT | `/me/preferences` | Read or update defaults | US-35, US-38 |
| DELETE | `/me` | Delete account and data | US-36 |

### 7.3 Saved Trips and Notifications

These endpoints are planned; saved trips and notifications are not in the running build.

| Method | Path | Purpose | Stories |
|---|---|---|---|
| GET | `/me/trips` | List saved trips | US-34 |
| POST | `/me/trips/{id}/save` | Save a planned trip | US-34 |
| PATCH | `/me/trips/{id}` | Rename, toggle notifications | US-34, US-40 |
| DELETE | `/me/trips/{id}` | Delete trip | US-34 |
| GET | `/me/notifications` | List notifications | US-37 |
| PATCH | `/me/notifications/{id}` | Mark read | US-37 |

### 7.4 Admin (admin role required)

These endpoints are planned; the running build has no admin panel.

| Method | Path | Purpose | Stories |
|---|---|---|---|
| GET | `/admin/providers` | Health, usage, recent errors | US-41 |
| PATCH | `/admin/providers/{name}` | Enable/disable, adjust limits | US-41 |
| GET | `/admin/jobs` | Job run history | US-42 |
| POST | `/admin/jobs/{name}/run` | Trigger a job | US-42 |
| GET / POST / PUT / DELETE | `/admin/severity-rules[/{id}]` | Manage rules | US-43 |
| GET / PATCH / DELETE | `/admin/users[/{id}]` | Manage users | US-44 |
| GET / PUT | `/admin/settings` | Manage settings | US-45 |

### 7.5 Errors

The built planning endpoint puts application errors in FastAPI's `detail` field:
```json
{ "detail": { "error": { "code": "ROUTE_NOT_FOUND", "message": "No route found between these points." } } }
```

For that endpoint, `ROUTE_NOT_FOUND` and `ROUTE_TOO_LONG` return HTTP 400, `PROVIDER_ERROR`
returns HTTP 502, and invalid request bodies use FastAPI's separate HTTP 422 validation format.
The table below lists the wider full-system error design; it is not a list of implemented error
responses.

| HTTP | Codes |
|---|---|
| 400 | `VALIDATION_ERROR`, `OUT_OF_COVERAGE`, `ROUTE_TOO_LONG`, `DEPARTURE_OUT_OF_RANGE`, `INVALID_GPX` |
| 401 / 403 | `UNAUTHENTICATED`, `FORBIDDEN` |
| 404 | `NOT_FOUND`, `ROUTE_NOT_FOUND` |
| 429 | `RATE_LIMITED` |
| 502 | `PROVIDER_ERROR` |
| 503 | `QUOTA_PROTECTED`, `PROVIDER_UNAVAILABLE` |

### 7.6 Trails (built extension)

Not part of the original design; added per §3.11/ADR-021 and built in the current slice.
`POST`/`DELETE` routes require both a
session (`get_current_user`) and a matching CSRF header (`require_csrf`), reused as-is from chunks
9a–9c — no new auth mechanism for this.

| Method | Path | Purpose | Stories |
|---|---|---|---|
| GET | `/trails?q=` | List/search the catalog by name | US-55, US-56 |
| GET | `/trails/{id}` | Trail detail: distance, elevation gain, average rating, rating count | US-56, US-58 |
| POST | `/trails/{id}/rating` | Rate (or re-rate) the trail 1–5 stars | US-58 |
| DELETE | `/trails/{id}/rating` | Remove the caller's own rating | US-58 |
| POST | `/trails/{id}/favorite` | Favorite the trail | US-59 |
| DELETE | `/trails/{id}/favorite` | Unfavorite the trail | US-60 |
| GET | `/me/favorites` | List the caller's favorited trails | US-61 |

Planning a trip from a catalog trail doesn't need a new endpoint (US-57) — the frontend just pre-fills
the existing trip form with the trail's `trailhead`/`destination` and submits to `POST /trips/plan`
exactly as if they'd been typed or clicked in directly.

---

## 8. Background Jobs

No worker runs in the current build. These jobs belong to the full design.

| Job | Schedule | Description | Req |
|---|---|---|---|
| `sync_nws_alerts` | Every 5 min | Fetch active alerts, resolve zone geometries, replace alert set | FR-52 |
| `recheck_saved_trips` | Hourly | Re-evaluate saved trips departing within 48 h; send notifications | FR-42–45 |
| `send_notification_emails` | Every minute | Deliver queued emails with retries | FR-44 |
| `purge_expired` | Nightly | Delete expired unsaved trips, expired cache rows, old call logs | FR-57 |
| `reset_usage_counters` | Daily | Roll provider usage counters | FR-55 |

Every run writes a `job_runs` row. Jobs are idempotent and safe to re-run.

---

## 9. Frontend Design

The pages and component structure below describe the full design. The current React app is one
page without client-side routes: a planning view (map beside the route form or trail catalog) and,
after a plan completes, a results view (map, summary, selectable checkpoints, full timeline behind
Show details). Account controls sit in the header. See [REPO_STRUCTURE.md](../REPO_STRUCTURE.md)
for its actual files.

### 9.1 Pages

| Route | Page | Contents |
|---|---|---|
| `/` | Planner | Trip form (search or map click, mode toggle, departure picker, hiking options, GPX upload), map |
| `/trips/:id` | Trip Results | Summary card, map with severity-colored checkpoints and alert areas, timeline, elevation profile (hiking), refresh, save, share |
| `/s/:token` | Shared Trip | Read-only results |
| `/me/trips` | My Trips | Saved trips with departure, worst severity, notification toggle |
| `/me/notifications` | Notifications | List with read/unread |
| `/me/settings` | Settings | Defaults, units, time zone, threshold, delete account |
| `/login`, `/register` | Auth | Forms |
| `/admin/*` | Admin | Providers, jobs, severity rules, users, settings |

### 9.2 Results Layout (desktop)

```
┌───────────────────────────────────────────────────────────────┐
│ Summary: 253 km · 2 h 40 min · Arrive 10:40 AM                │
│ ⛔ Worst: Thunderstorm at 10:45 AM near checkpoint 10  [Refresh] │
├──────────────────────────────┬────────────────────────────────┤
│                              │ Timeline                       │
│          MAP                 │ 08:00 ✅ Clear   62°F          │
│  route line + colored        │ 08:15 ✅ Clear   63°F          │
│  checkpoint markers +        │  ...                           │
│  alert polygons              │ 10:30 ⛔ Thunderstorm 46°F      │
│                              │      gusts 40 mph · 15-min fcst │
├──────────────────────────────┴────────────────────────────────┤
│ Elevation profile (hiking only) with checkpoint markers       │
└───────────────────────────────────────────────────────────────┘
```

On mobile, the summary stays on top, and the map and timeline become tabs.

### 9.3 Frontend Structure

| Folder | Purpose |
|---|---|
| `src/api/` | Typed API client (generated from OpenAPI) |
| `src/components/` | Reusable UI (SeverityBadge, CheckpointRow, TripForm, MapView) |
| `src/pages/` | Route-level pages |
| `src/hooks/` | Data fetching and state (TanStack Query) |
| `src/lib/` | Unit conversion, time formatting, severity display helpers |

Map tiles come from a tile provider with a free tier chosen during the spike. OpenStreetMap's own tile servers are not used for application traffic, per their usage policy. (The current development build does use Leaflet with OpenStreetMap's standard raster tiles, confirmed with Pat on 2026-09-19; see CLAUDE.md's Stack section. Given OSM's tile usage policy, a public deployment would need a different provider.)

---

## 10. Security and Privacy

| Concern | Approach |
|---|---|
| Passwords | Argon2id hashing |
| Sessions | Signed JWT in HTTP-only, Secure, SameSite=Lax cookies; 7-day expiry |
| CSRF | SameSite cookies plus a CSRF token header on state-changing requests |
| Authorization | Role checks on admin routes; ownership checks on trips |
| Input validation | Pydantic schemas; GPX size limit 5 MB and point limit 20,000 |
| Rate limiting | Per-IP and per-user limits on `/trips/plan` and auth endpoints |
| Secrets | Environment variables only; `.env` git-ignored |
| Share links | Random 128-bit tokens; expire with the trip |
| Outbound identity | NWS requests send a User-Agent identifying the app and a contact email |
| Data retention | Unsaved trips deleted after 7 days; account deletion cascades |

---

## 11. Deployment and Environments

| Environment | Purpose | Setup |
|---|---|---|
| Local | Development | `docker compose up` (db, api, worker, frontend) |
| CI | Automated checks | GitHub Actions: lint, type check, unit + integration tests, build |
| Staging/Demo | Class demo | Hosted containers + managed PostgreSQL with PostGIS; worker must run continuously |

Configuration is read from environment variables (see `.env.example`). Health endpoint: `GET /api/v1/health` reports database and provider status.

---

## 12. Testing Strategy

| Level | What | Tools |
|---|---|---|
| Unit | Tobler model, driving time distribution, checkpoint interpolation, window rounding, severity rules, tie-breaking, unit conversion | pytest, Vitest |
| Property-based | ETAs strictly increase; checkpoint spacing equals interval; checkpoints lie on the route | Hypothesis |
| Integration | API endpoints with a PostGIS test database; adapters against recorded provider responses | pytest, Docker |
| Contract | Weekly live calls confirm provider responses still match expected schemas | pytest (scheduled CI) |
| End-to-end | Plan driving trip, plan hiking trip with GPX, save trip, receive notification | Playwright |
| Non-functional | Plan latency (NFR-1), accessibility (NFR-14) | Locust or k6, axe |

Recorded provider fixtures live in `backend/tests/fixtures/` and include failure cases (timeouts, 429s, null forecast values).

---

## 13. Traceability

| Requirements | Stories | Components | Tests |
|---|---|---|---|
| FR-1 – FR-7 | US-1 – US-6 | TripForm, `/geocode`, request validation | Unit, E2E |
| FR-8 – FR-9, FR-16 | US-7 – US-9 | ORSAdapter, DrivingTimeModel | Unit, Integration |
| FR-10 – FR-15 | US-10 – US-15 | ORSAdapter, ToblerHikingModel, GPX parser | Unit, Property, E2E |
| FR-17 – FR-19 | US-16 | CheckpointGenerator | Unit, Property |
| FR-20 – FR-30 | US-17 – US-24 | ForecastService, WindowEvaluator, SeverityRules, AlertMatcher | Unit, Integration |
| FR-31 – FR-37 | US-25 – US-31 | Results page, MapView, Timeline | Component, E2E |
| FR-38 – FR-41 | US-32 – US-36 | Auth module, preferences | Integration, E2E |
| FR-42 – FR-46 | US-37 – US-40 | `recheck_saved_trips`, notifications | Unit, Integration |
| FR-47 – FR-51 | US-41 – US-45 | Admin API, ProviderGuard, job runs | Integration |
| FR-52 – FR-57 | US-46 – US-51 | Worker jobs, caches, ProviderGuard | Unit, Integration |
