# Repository Structure

This map describes the preserved app inside `reference/`. Paths below use that folder as the
project root; shared working instructions and ignore rules remain one directory above it.

A study map of the code that is **implemented now**. Read this when you want to answer “where does that happen?” or trace a request through the project. [CLAUDE.md](CLAUDE.md) is the current-status and run-command source of truth; [docs/design.md](docs/design.md) also describes features planned for a larger version that are not built here.

## The whole app in one pass

The browser runs the React frontend. It sends HTTP requests to the FastAPI backend. FastAPI uses Pydantic models to check request data, calls a route handler, and sends a response. The handler calls planning, database, or provider code as needed. PostgreSQL stores accounts, trails, and cached forecasts.

For a trigger-by-trigger trace of the implemented UI and API actions, see the
[event walkthrough](CODE_NOTES.md#event-walkthrough), including state changes, requests, persistence,
and failure behavior.

**Planning a trip:**

1. [App.tsx](frontend/src/App.tsx) collects the form values; [planTrip.ts](frontend/src/api/planTrip.ts) sends `POST /api/v1/trips/plan`.
2. [api/trips.py](backend/app/api/trips.py) receives a validated `PlanRequest` from [api/schemas.py](backend/app/api/schemas.py) and calls [trip_planner.plan()](backend/app/planning/trip_planner.py).
3. [providers/ors.py](backend/app/providers/ors.py) asks OpenRouteService for a driving or hiking path. ORS/GeoJSON route points are `(longitude, latitude, elevation)`.
4. [planning/geo.py](backend/app/planning/geo.py) measures distance along that path. [driving.py](backend/app/planning/travel_time/driving.py) distributes ORS driving durations across route points; [tobler.py](backend/app/planning/travel_time/tobler.py) estimates hiking times from slope and pace.
5. [planning/checkpoints.py](backend/app/planning/checkpoints.py) places checkpoints at departure, regular 15-minute travel-time offsets, and arrival. It removes a checkpoint less than two minutes before arrival, so trips under two minutes have only an arrival checkpoint. It interpolates a position between route points when a target time falls between them.
6. [weather/forecast_service.py](backend/app/weather/forecast_service.py) reuses cached forecasts or calls [providers/open_meteo.py](backend/app/providers/open_meteo.py). Weather coordinates are passed as `(latitude, longitude)`.
7. [weather/window.py](backend/app/weather/window.py) examines the forecast slots before, at, and after the rounded checkpoint ETA. [weather/severity.py](backend/app/weather/severity.py) scores each usable slot; the worst becomes the checkpoint result. Missing usable weather is **Unknown**, never Clear.
8. The API returns route, summary, and checkpoint data. [App.tsx](frontend/src/App.tsx) stores the result; [TripResults.tsx](frontend/src/components/TripResults.tsx) shows a map, summary, and linked checkpoint list, with the full timeline behind Show details. [MapView.tsx](frontend/src/components/MapView.tsx) draws both the planning and results maps.

**Registering an account:** [AuthBar.tsx](frontend/src/components/AuthBar.tsx) calls [api/auth.ts](frontend/src/api/auth.ts); FastAPI matches the route in [api/auth.py](backend/app/api/auth.py). The `request: RegisterRequest` annotation tells FastAPI to validate JSON with the Pydantic class in [auth_schemas.py](backend/app/api/auth_schemas.py) before calling `register()`. The handler creates a SQLAlchemy `User`, the database session commits successful work, and `UserOut` defines the public ID/email response. Login cookies are sent with that response.

**Four distinctions to remember:**

| Term | Meaning here |
|---|---|
| Route decorator and handler | `@router.post(...)` selects a function for an HTTP method and URL; the function does the request's work. |
| Pydantic schema | Checks/describes HTTP data. A `BaseModel` can be an input, an output, or a nested piece of either. |
| SQLAlchemy model and Alembic migration | A model represents a database table/row in running Python code; a migration creates or changes the actual PostgreSQL table. |
| TypeScript interface | Describes expected frontend data while developing/type-checking; it does not validate server JSON at runtime. |

## Reference project root (`reference/`)

| File | Purpose |
|---|---|
| [README.md](README.md) | Project introduction, running stack, and getting-started summary. |
| [REPO_STRUCTURE.md](REPO_STRUCTURE.md) | This file: a map of the implemented code and where to read next. |
| [CLAUDE.md](CLAUDE.md) | Current build status, repository mechanics, and detailed run/test commands. |
| [AGENTS.md](../AGENTS.md) | Pat and the agent's working agreement, including the readability standard. |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Development, testing, documentation, and review workflow. |
| [CODE_NOTES.md](CODE_NOTES.md) | Longer topic-based explanations and worked examples for difficult code. |
| [NOTES.md](NOTES.md) | Chronological journal of discoveries, gotchas, and work chunks. |
| [docker-compose.yml](docker-compose.yml) | Starts PostgreSQL (`db`) and the FastAPI server (`api`); the frontend runs locally with Vite. |
| [Makefile](Makefile) | Shortcuts for common Docker, frontend, database, and test commands; `make help` lists them. |
| [.env.example](.env.example) | Names and sample values for local environment variables; copy it to the ignored `.env` and supply the ORS key. |
| [.gitignore](../.gitignore) | Keeps local secrets, dependencies, caches, and build output out of Git. |

The local `.env`, `frontend/node_modules/`, and `frontend/dist/` are local or generated files, not source files to study or commit.

## `backend/`: Python server and tests

[backend/Dockerfile](backend/Dockerfile) builds the Python API image. [backend/.dockerignore](backend/.dockerignore) leaves Python caches and local environments out of that build. [backend/requirements.txt](backend/requirements.txt) pins its Python libraries. [backend/alembic.ini](backend/alembic.ini) points Alembic at its migration scripts and configures logging.

### `backend/alembic/`: database history

Migrations run in revision order. `upgrade()` applies a change; `downgrade()` reverses it. They describe what PostgreSQL should contain; [db/models.py](backend/app/db/models.py) describes how running Python code works with those tables.

| File | Purpose |
|---|---|
| [env.py](backend/alembic/env.py) | Connects Alembic to the app's database URL and SQLAlchemy model metadata; runs migrations online or renders SQL offline. |
| [script.py.mako](backend/alembic/script.py.mako) | Template Alembic uses when generating a new migration file. |
| [0001_initial.py](backend/alembic/versions/0001_initial.py) | Empty starting revision proving the migration toolchain works. |
| [0002_forecast_cache.py](backend/alembic/versions/0002_forecast_cache.py) | Creates the forecast cache table. |
| [0003_users.py](backend/alembic/versions/0003_users.py) | Creates the users table for registration and login. |
| [0004_trails.py](backend/alembic/versions/0004_trails.py) | Creates trail, rating, and favorite tables and seeds the curated trail catalog. |

### `backend/app/`: running application code

[main.py](backend/app/main.py) creates the FastAPI app, configures browser access, and registers the API routers under `/api/v1`. [app/__init__.py](backend/app/__init__.py) and the other empty `__init__.py` files below mark Python packages.

#### `backend/app/api/`: HTTP boundary

| File | Purpose |
|---|---|
| [auth.py](backend/app/api/auth.py) | Handlers for registration, login, logout, and current-user requests. |
| [auth_schemas.py](backend/app/api/auth_schemas.py) | Pydantic request models for registration/login and public `UserOut` response. |
| [deps.py](backend/app/api/deps.py) | Reusable route dependencies that find the signed-in user and check CSRF tokens. |
| [geocode.py](backend/app/api/geocode.py) | Place-search endpoint; calls ORS geocoding. |
| [health.py](backend/app/api/health.py) | Health endpoint that executes a simple database query. |
| [schemas.py](backend/app/api/schemas.py) | Pydantic trip request, response, point, checkpoint, and error shapes. |
| [trails.py](backend/app/api/trails.py) | Trail catalog, rating, and favorite endpoints; also defines their local request/response models. |
| [trips.py](backend/app/api/trips.py) | Trip-planning endpoint; passes validated inputs to the planner and converts results/errors to HTTP responses. |
| [__init__.py](backend/app/api/__init__.py) | Package marker. |

#### `backend/app/core/`: shared settings and security

| File | Purpose |
|---|---|
| [config.py](backend/app/core/config.py) | Loads runtime settings such as database URL, ORS key, and JWT secret from the environment or local `.env`. Its Pydantic `BaseSettings` is for configuration, not an HTTP request. |
| [security.py](backend/app/core/security.py) | Hashes/checks passwords and creates/reads session and CSRF tokens. |
| [__init__.py](backend/app/core/__init__.py) | Package marker. |

#### `backend/app/db/`: PostgreSQL access

| File | Purpose |
|---|---|
| [models.py](backend/app/db/models.py) | SQLAlchemy `User`, `ForecastCache`, `Trail`, `TrailRating`, and `TrailFavorite` table models. |
| [session.py](backend/app/db/session.py) | Database engine and per-request session; commits success, rolls back errors, and closes the session. `flush()` sends pending SQL inside the still-uncommitted transaction. |
| [__init__.py](backend/app/db/__init__.py) | Package marker. |

#### `backend/app/planning/`: route and travel calculations

| File | Purpose |
|---|---|
| [trip_planner.py](backend/app/planning/trip_planner.py) | Coordinates routing, trip limits, time models, checkpoints, forecasts, and the final trip summary. |
| [geo.py](backend/app/planning/geo.py) | Haversine distance between neighboring points and cumulative distance along the route; does not choose the road or trail. |
| [checkpoints.py](backend/app/planning/checkpoints.py) | Chooses checkpoint times, finds their surrounding route points, interpolates positions, and calculates ETAs. |
| [travel_time/driving.py](backend/app/planning/travel_time/driving.py) | Shares each ORS driving step's duration among its route segments in proportion to distance. |
| [travel_time/tobler.py](backend/app/planning/travel_time/tobler.py) | Estimates hiking speed/time from smoothed elevation, walked distance, slope, and selected pace. |
| [__init__.py](backend/app/planning/__init__.py), [travel_time/__init__.py](backend/app/planning/travel_time/__init__.py) | Package markers. |

A route point here is `(lon, lat, elevation_m)`. For either travel mode, the time model produces elapsed seconds at every route point. The same checkpoint generator then uses those times. For a 15-minute target between route points reached at 12 and 20 minutes, its progress between them is `(15 - 12) / (20 - 12) = 3/8`.

#### `backend/app/providers/`: outside HTTP services

| File | Purpose |
|---|---|
| [ors.py](backend/app/providers/ors.py) | Requests routes and place searches through HeiGIT's current OpenRouteService/Pelias paths; parses their responses into route/place objects. |
| [open_meteo.py](backend/app/providers/open_meteo.py) | Requests batches of 15-minute forecast series from Open-Meteo. |
| [retry.py](backend/app/providers/retry.py) | Retries temporary transport/status failures for both providers, then raises `ProviderError` if attempts are exhausted. |
| [__init__.py](backend/app/providers/__init__.py) | Package marker. |

#### `backend/app/weather/`: turn forecasts into checkpoint conditions

| File | Purpose |
|---|---|
| [forecast_service.py](backend/app/weather/forecast_service.py) | Shares forecasts between nearby checkpoint cells, reads/writes the PostgreSQL cache, and fetches missing cells in one Open-Meteo batch. |
| [window.py](backend/app/weather/window.py) | Evaluates three forecast slots around a rounded checkpoint ETA and chooses the worst usable result. |
| [severity.py](backend/app/weather/severity.py) | Scores one slot from weather codes and mode-specific wind, visibility, precipitation, and temperature rules (0–4). |
| [__init__.py](backend/app/weather/__init__.py) | Package marker. |

### `backend/tests/`: pytest checks

Pytest discovers files named `test_*.py` and functions named `test_*`. Read a test as **set up known inputs → run code → assert the expected result**. `FR-...` names point back to requirements. Provider calls are replaced with controlled replies; some database/API tests use a real PostgreSQL session and roll their changes back.

| File | What it protects |
|---|---|
| [conftest.py](backend/tests/conftest.py) | Shared database-session fixture that rolls back test changes. |
| [factories.py](backend/tests/factories.py) | Reusable route, forecast, and departure-time test data builders. |
| [test_auth_api.py](backend/tests/test_auth_api.py) | Register/login/logout/current-user behavior, password hashing, cookies, and errors. |
| [test_checkpoints.py](backend/tests/test_checkpoints.py) | Regular/final checkpoint times, interpolation, and ETAs. |
| [test_driving.py](backend/tests/test_driving.py) | Distribution of ORS driving time along route points. |
| [test_forecast_service.py](backend/tests/test_forecast_service.py) | Forecast cache hits, expiry, shared cells, and provider failure handling. |
| [test_geocode_api.py](backend/tests/test_geocode_api.py) | Place-search endpoint responses and validation. |
| [test_health.py](backend/tests/test_health.py) | API startup and database connectivity. |
| [test_open_meteo_provider.py](backend/tests/test_open_meteo_provider.py) | Batched/single forecast response parsing and retries. |
| [test_ors_provider.py](backend/tests/test_ors_provider.py) | Route/geocode response parsing, elevation/steps, and retries. |
| [test_retry.py](backend/tests/test_retry.py) | Shared retry behavior for timeouts, connection errors, and retryable statuses. |
| [test_severity.py](backend/tests/test_severity.py) | Weather severity rules and mode differences. |
| [test_tobler.py](backend/tests/test_tobler.py) | Hiking slope, pace, speed floor, and noisy/hairpin geometry cases. |
| [test_trails_api.py](backend/tests/test_trails_api.py) | Trail browse/search/rate/favorite behavior and authentication checks. |
| [test_trip_planner.py](backend/tests/test_trip_planner.py) | Trip pipeline, mode behavior, limits, out-and-back routes, and unknown weather. |
| [test_trips_api.py](backend/tests/test_trips_api.py) | Trip HTTP responses, input validation, coordinate order, and degraded weather. |
| [test_window.py](backend/tests/test_window.py) | Forecast slot selection, worst conditions, missing data, and data quality. |

`backend/tests/fixtures/` holds saved provider replies, so tests do not need live provider requests. [README.md](backend/tests/fixtures/README.md) explains their provenance.

| Fixture file | Example reply |
|---|---|
| [open_meteo_batch.json](backend/tests/fixtures/open_meteo_batch.json) | Weather for multiple requested locations. |
| [open_meteo_single.json](backend/tests/fixtures/open_meteo_single.json) | Weather for one location. |
| [ors_driving_route.json](backend/tests/fixtures/ors_driving_route.json) | ORS driving route. |
| [ors_hiking_route.json](backend/tests/fixtures/ors_hiking_route.json) | ORS hiking route with elevation. |
| [ors_geocode_ouray.json](backend/tests/fixtures/ors_geocode_ouray.json) | ORS place-search matches. |
| [ors_geocode_no_results.json](backend/tests/fixtures/ors_geocode_no_results.json) | ORS place search with no matches. |
| [ors_route_not_found.json](backend/tests/fixtures/ors_route_not_found.json) | ORS route-not-found error. |

## `frontend/`: browser application

The frontend uses React 19, TypeScript, Vite, and Leaflet. Vite serves it locally with `npm run dev`; the frontend is outside Docker in this build. React **state** holds values that change (form text, loading, results); **props** pass data/callbacks to child components; **effects** coordinate outside work such as fetching data or managing the Leaflet map.

| File | Purpose |
|---|---|
| [package.json](frontend/package.json) | Libraries and `dev`, `build`, `lint`, and `test` scripts. |
| [package-lock.json](frontend/package-lock.json) | Locked npm dependency versions for repeatable installs. |
| [.gitignore](frontend/.gitignore) | Ignores frontend dependencies, build output, logs, and editor files. |
| [.oxlintrc.json](frontend/.oxlintrc.json) | React/TypeScript lint rules used by `npm run lint`. |
| [index.html](frontend/index.html) | Browser page with the `root` element and `main.tsx` entry script. |
| [vite.config.ts](frontend/vite.config.ts) | Vite React plugin and Vitest/jsdom test setup. |
| [tsconfig.json](frontend/tsconfig.json) | Top-level TypeScript project references. |
| [tsconfig.app.json](frontend/tsconfig.app.json) | TypeScript settings for `src/` and browser code. |
| [tsconfig.node.json](frontend/tsconfig.node.json) | TypeScript settings for the Vite config running under Node. |
| [README.md](frontend/README.md) | Frontend setup, code-reading entry point, and npm checks. |
| [public/favicon.svg](frontend/public/favicon.svg) | Browser-tab icon. |

### `frontend/src/`: React entry, screen, and styles

| File | Purpose |
|---|---|
| [main.tsx](frontend/src/main.tsx) | Mounts `App` into the HTML root inside React `StrictMode`. |
| [App.tsx](frontend/src/App.tsx) | Owns trip form, planning requests, and result state; submits one plan or a drive followed by a hike. |
| [App.test.tsx](frontend/src/App.test.tsx) | Checks planning request races, catalog state across views, and drive-plus-hike results. |
| [App.css](frontend/src/App.css) | App-specific layout and component styling. |
| [index.css](frontend/src/index.css) | Global page styles. |
| [setupTests.ts](frontend/src/setupTests.ts) | Adds DOM-specific assertions to Vitest tests. |

### `frontend/src/api/`: calls to the backend and TypeScript shapes

| File | Purpose |
|---|---|
| [planTrip.ts](frontend/src/api/planTrip.ts) | Sends a planning `POST`, reads its JSON response, and translates HTTP errors. |
| [types.ts](frontend/src/api/types.ts) | TypeScript trip request/response shapes maintained alongside backend Pydantic schemas. |
| [geocode.ts](frontend/src/api/geocode.ts) | Sends place-search requests. |
| [auth.ts](frontend/src/api/auth.ts) | Register/login/logout/current-user requests; includes browser cookies when needed. |
| [authTypes.ts](frontend/src/api/authTypes.ts) | Public user identity type expected from auth endpoints. |
| [trails.ts](frontend/src/api/trails.ts) | Trail list, favorites, rating, and favorite requests and data shapes. |
| [readApiError.ts](frontend/src/api/readApiError.ts) | Reads shared application error fields with HTTP-status fallbacks; clients retain their named error classes. |
| [errors.test.ts](frontend/src/api/errors.test.ts) | Checks the real auth/trail/planning clients with mocked HTTP failures, including named errors, fallback messages, and signed-out session lookup. |

### `frontend/src/components/`: reusable screen pieces

| File | Purpose |
|---|---|
| [AuthBar.tsx](frontend/src/components/AuthBar.tsx) | Header account disclosure with registration/login or signed-in identity/logout controls. |
| [AuthBar.test.tsx](frontend/src/components/AuthBar.test.tsx) | Account disclosure open/close, login and registration from one form, the 8-character registration minimum, and logout. |
| [CoordinateInputs.tsx](frontend/src/components/CoordinateInputs.tsx) | Shared Lat/Lon text fields for the three trip locations; reports edits and focus/blur events to App, which owns their state and behavior. |
| [MapView.tsx](frontend/src/components/MapView.tsx) | Leaflet map, route line, checkpoints, endpoint markers, and map-click coordinate picking. Leaflet uses `[lat, lon]`, so route GeoJSON `[lon, lat]` is swapped for display. |
| [MapView.test.tsx](frontend/src/components/MapView.test.tsx) | Mocked Leaflet checks for endpoint fits, route fits, and checkpoint selection. |
| [PlaceSearch.tsx](frontend/src/components/PlaceSearch.tsx) | Debounced place suggestions; reports a selected place to its parent. |
| [PlaceSearch.test.tsx](frontend/src/components/PlaceSearch.test.tsx) | Place selection and stale-search-response tests. |
| [StarRating.tsx](frontend/src/components/StarRating.tsx) | Displays/selects a trail's star rating. |
| [TrailCatalog.tsx](frontend/src/components/TrailCatalog.tsx) | Browses trails and manages account-specific ratings/favorites; selecting a trail fills the trip form. |
| [TrailCatalog.test.tsx](frontend/src/components/TrailCatalog.test.tsx) | Checks rating/favorite behavior when account or request timing changes. |
| [TripResults.tsx](frontend/src/components/TripResults.tsx) | Displays a selected leg's map, summary, and checkpoint list, with the full timeline behind Show details; drive-plus-hike results can switch legs. |
| [TripResults.test.tsx](frontend/src/components/TripResults.test.tsx) | Checkpoint list/map selection, Show details, and switching between drive and hike legs. |

### `frontend/src/lib/`: display helpers

| File | Purpose |
|---|---|
| [cookies.ts](frontend/src/lib/cookies.ts) | Reads the browser-visible CSRF cookie; JavaScript cannot read the HttpOnly session cookie. |
| [datetime.ts](frontend/src/lib/datetime.ts) | Formats durations and local display times. |
| [severity.ts](frontend/src/lib/severity.ts) | Weather labels and map/badge colors, including Unknown. |
| [units.ts](frontend/src/lib/units.ts) | Converts backend metric values to display units such as miles, feet, °F, and mph. |

## `docs/`: specification and design

These documents explain requirements and choices. Some describe the larger planned system; use `CLAUDE.md` and the code to check what has actually been built.

| File | Purpose |
|---|---|
| [requirements.md](docs/requirements.md) | Scope, requirement IDs, and built/deferred boundaries. |
| [user-stories.md](docs/user-stories.md) | User goals and acceptance criteria. |
| [design.md](docs/design.md) | Architecture, algorithms, data model, API, UI, and testing design. |
| [data-sources.md](docs/data-sources.md) | External data providers, limits, and feasibility findings. |
| [decisions.md](docs/decisions.md) | Architecture Decision Records: important choices, reasons, and alternatives. |
| [roadmap.md](docs/roadmap.md) | Original milestones and risks; its old status log is not the current build status. |
| [build-history.md](docs/build-history.md) | Chunk-by-chunk record of what was built, the decisions made, and how each piece was verified. |
| [archive/HANDOFF.md](docs/archive/HANDOFF.md) | Archived project pitch and planning snapshot; use `CLAUDE.md` for current status. |

## A practical reading order

1. Follow a planning request from `frontend/src/App.tsx` through `frontend/src/api/planTrip.ts` and `backend/app/api/trips.py` to `backend/app/planning/trip_planner.py`.
2. Follow the planner into `providers/`, `planning/travel_time/`, `planning/checkpoints.py`, and `weather/`; then return through `backend/app/api/trips.py` to `frontend/src/components/TripResults.tsx`.
3. Read one matching test per piece, beginning with `backend/tests/test_checkpoints.py` or `backend/tests/test_trips_api.py`.
4. Trace registration separately through `frontend/src/components/AuthBar.tsx` → `frontend/src/api/auth.ts` → `backend/app/api/auth.py` → `backend/app/db/`.
5. Use `CODE_NOTES.md` for worked examples and bug history, and `docs/decisions.md` when asked **why** a design choice was made.
