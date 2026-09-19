# Route Weather Planner

> Working title. Know what the weather will be **where you'll be, when you'll be there.**

Route Weather Planner is a full stack web application that forecasts weather along a trip. A user enters a start point, a destination, a departure time, and a travel mode. The app calculates where the traveler will be every 15 minutes along the route, looks up the forecast for each of those places at that time, and reports the **worst conditions expected from 15 minutes before to 15 minutes after** each arrival, so storms don't catch anyone by surprise.

- **Primary mode:** Driving (road trips)
- **Secondary mode:** Hiking (trail routes, with travel times calculated by our own slope-based pace model)

This is a software engineering course project. The repository currently contains the planning documents; implementation follows the roadmap below.

---

## Why this project exists

Standard forecasts answer "what will the weather be *here*?" Travelers need to know "what will the weather be at the pass I'll cross at 2:45 PM?" Answering that requires combining a route, travel-time estimates, and time-specific forecasts, which no single public service does. The main engineering challenge is **securing reliable, queryable data** and handling it honestly when it's missing or uncertain.

## How it works (in one diagram)

```mermaid
flowchart LR
    A[User enters A → B,<br/>departure time, mode] --> B[Get route<br/>openrouteservice]
    B --> C{Mode}
    C -->|Driving| D[Use route's<br/>drive durations]
    C -->|Hiking| E[Compute times with<br/>Tobler's hiking function]
    D --> F[Place a checkpoint<br/>every 15 min of travel]
    E --> F
    F --> G[Fetch 15-minute forecasts<br/>Open-Meteo / HRRR]
    G --> H[For each checkpoint, check<br/>ETA −15, ETA, ETA +15]
    H --> I[Report the worst<br/>+ NWS alerts on route]
    I --> J[Map + timeline<br/>for the user]
```

## Data sources

| Purpose | Source | Key? | Notes |
|---|---|---|---|
| Routes, drive times, elevation, geocoding | [openrouteservice](https://openrouteservice.org/) | Free key | Daily and per-minute quotas |
| 15-minute forecasts | [Open-Meteo](https://open-meteo.com/) (NOAA HRRR in North America) | None | Free for non-commercial use; attribution required |
| Official alerts, fallback hourly forecast | [National Weather Service API](https://www.weather.gov/documentation/services-web-api) | None | Requires a User-Agent header |

Details, limits, and fallbacks are in [`docs/data-sources.md`](docs/data-sources.md).

## Documentation map

| Document | What's in it |
|---|---|
| [`HANDOFF.md`](HANDOFF.md) | **Start here if you're new.** Current status, how the pieces fit, next steps, open questions |
| [`docs/requirements.md`](docs/requirements.md) | Scope, actors, functional and non-functional requirements |
| [`docs/user-stories.md`](docs/user-stories.md) | Epics, user stories, acceptance criteria |
| [`docs/design.md`](docs/design.md) | Architecture, algorithms, data model, API, UI, security, testing |
| [`docs/data-sources.md`](docs/data-sources.md) | Every external API, its limits, and how we use it |
| [`docs/decisions.md`](docs/decisions.md) | Architecture Decision Records (why we chose what we chose) |
| [`docs/roadmap.md`](docs/roadmap.md) | Milestones, cut line, risks |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Branching, commits, pull requests, definition of done |

## Tech stack

| Layer | Choice |
|---|---|
| Frontend | React + TypeScript (Vite), MapLibre GL, Recharts |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Pydantic |
| Background jobs | APScheduler (separate worker process) |
| Database | PostgreSQL + PostGIS |
| Testing | pytest, Vitest, Playwright |
| DevOps | Docker Compose, GitHub Actions |

## Repository layout

```
route-weather-planner/
├── README.md               ← you are here
├── HANDOFF.md              ← onboarding and project status
├── CONTRIBUTING.md         ← team workflow
├── .env.example            ← required environment variables
├── docs/                   ← all planning and design documents
├── backend/                ← FastAPI app, planning engine, provider adapters, jobs
├── frontend/               ← React app
├── spikes/                 ← throwaway API exploration scripts
└── .github/workflows/      ← CI pipeline
```

Each of `backend/` and `frontend/` has its own README describing its internal structure.

## Getting started

> The application code hasn't been written yet. These are the intended steps once the skeleton exists.

```bash
git clone <repo-url>
cd route-weather-planner
cp .env.example .env          # then add your openrouteservice key
docker compose up --build     # starts db, api, worker, frontend
```

- Frontend: http://localhost:5173
- API docs (auto-generated): http://localhost:8000/docs

## Project status

**Phase:** Planning complete → Feasibility spike next. See [`docs/roadmap.md`](docs/roadmap.md).

## Attribution and disclaimer

Routing © openrouteservice.org by HeiGIT. Map data © OpenStreetMap contributors. Weather data by Open-Meteo.com (CC BY 4.0) and the U.S. National Weather Service.

Forecasts and travel times are estimates. This app is not a substitute for official forecasts, warnings, or good judgment in the field.
