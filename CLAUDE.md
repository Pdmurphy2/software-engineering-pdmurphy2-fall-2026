# Workspace guide

Route Weather Planner estimates when travelers will reach points along a drive or hike and
shows the weather forecast around those times. The active app is in [`rebuild/`](rebuild/README.md).
Read [`AGENTS.md`](AGENTS.md) for the working agreement before changing the project.

## Current state

- **Frontend:** React with plain JavaScript, Vite, and Leaflet. Trip inputs, results, and selection
  state live in the browser.
- **Backend:** FastAPI with Pydantic validation, HTTPX for provider requests, and Psycopg for the
  PostgreSQL trail catalog. Routing and weather are requested when a trip is planned.
- **Modes:** Driving, Hiking, and Drive + hike. The combined planner makes two requests, using
  the drive’s last checkpoint ETA as the hike’s departure.
- **Persistence:** The PostgreSQL volume retains the curated catalog. The browser holds the
  current plan. The [run guide](rebuild/README.md#scope-and-limits) spells out current limits
  and the [roadmap](rebuild/FUTURE_FEATURES.md) tracks proposed features.

## Run and test

Run these commands from `rebuild/`. Follow the [first-time setup](rebuild/README.md#run-the-backend)
to install frontend dependencies and provide the openrouteservice key.

| Command | What it does |
| --- | --- |
| `make up` | Builds and starts FastAPI and PostgreSQL with Docker Compose |
| `make frontend` | Starts local Vite, which forwards API requests to port 8000 |
| `make test` | Runs Python checks in a temporary API container and enables the isolated PostgreSQL checks |
| `make down` | Stops and removes the Compose containers and keeps the database volume |

From `rebuild/frontend/`, `npm test` checks the planning requests and `npx vite build` checks the
production build. See the [test guide](rebuild/README.md#tests) for coverage and a browser check.
The [catalog maintenance instructions](rebuild/README.md#catalog-maintenance) explain how to
reapply the seed to an existing database.

## Where to change things

| Area | Entry points |
| --- | --- |
| Planner and results | [`TripForm.jsx`](rebuild/frontend/src/TripForm.jsx), [`App.jsx`](rebuild/frontend/src/App.jsx), and [`TripResults.jsx`](rebuild/frontend/src/TripResults.jsx) |
| Browser trip request | [`planTrip.js`](rebuild/frontend/src/planTrip.js), including the Drive + hike handoff and result combination |
| API and validation | [`main.py`](rebuild/backend/main.py) for handlers and [`schemas.py`](rebuild/backend/schemas.py) for trip input rules |
| Route and forecast calculations | [`routing.py`](rebuild/backend/routing.py), [`driving.py`](rebuild/backend/driving.py), [`hiking.py`](rebuild/backend/hiking.py), [`checkpoints.py`](rebuild/backend/checkpoints.py), [`weather.py`](rebuild/backend/weather.py), and [`severity.py`](rebuild/backend/severity.py) |
| Place search and catalog | [`place_search.py`](rebuild/backend/place_search.py), [`trails.py`](rebuild/backend/trails.py), and the [catalog seed](rebuild/backend/sql/001_trails.sql) |

Keep changes small enough to review against an observable behavior. Start with the
[current requirements and checks](rebuild/README.md#requirements-and-checks), then consult the
[reference specification](reference/docs/requirements.md) and
[architecture decisions](reference/docs/decisions.md) for background. Use the
[development journal](NOTES.md) for the record of changes, findings, and verification.
Pat reviews diffs and runs Git staging and commits. Git history and shared rules live at the
repository root.

## Using the reference app

[`reference/`](reference/README.md) preserves the earlier implementation, with its own
[run and test instructions](reference/CLAUDE.md#run-and-test) and
[development journal](reference/NOTES.md). Its Compose project is `soft-eng`, separate from the
active app’s `route-weather-rebuild` project. Use the command paths documented for the version
you intend to run.
