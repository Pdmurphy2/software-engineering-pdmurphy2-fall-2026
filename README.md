# Route Weather Planner

> Working title. Know what the weather will be **where you'll be, when you'll be there.**

Route Weather Planner is a full stack web application that forecasts weather along a trip. A user enters a start point, a destination, a departure time, and a travel mode. The app calculates where the traveler will be every 15 minutes along the route, looks up the forecast for each of those places at that time, and reports the **worst conditions expected from 15 minutes before to 15 minutes after** each arrival, so storms don't catch anyone by surprise.

- **Modes:** Driving uses provider step durations; hiking calculates travel time from slope and a selected pace.

This is a software engineering course project. The full specification below is the target for the course's larger arc; see [`CLAUDE.md`](CLAUDE.md) for what's actually built in the current one-week solo slice.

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
    H --> I[Report the worst<br/>or Unknown when data is missing]
    I --> J[Map + timeline<br/>for the user]
```

## Data sources

| Purpose | Source | Key? | Notes |
|---|---|---|---|
| Routes, drive times, elevation, geocoding | [openrouteservice](https://openrouteservice.org/) | Free key | Daily and per-minute quotas |
| 15-minute forecasts | [Open-Meteo](https://open-meteo.com/) (NOAA HRRR in North America) | None | Free for non-commercial use; attribution required |
| Official alerts, fallback hourly forecast | [National Weather Service API](https://www.weather.gov/documentation/services-web-api) | None | Specified for the larger version; not connected in this build |

Details, limits, and fallbacks are in [`docs/data-sources.md`](docs/data-sources.md).

## Documentation map

| Document | What's in it |
|---|---|
| [`CLAUDE.md`](CLAUDE.md) | **Start here.** What's actually built, current status, how to run it — kept current chunk to chunk |
| [`REPO_STRUCTURE.md`](REPO_STRUCTURE.md) | Beginner map of each folder/file and the request flows through the implemented code |
| [`docs/requirements.md`](docs/requirements.md) | Scope, actors, functional and non-functional requirements |
| [`docs/user-stories.md`](docs/user-stories.md) | Epics, user stories, acceptance criteria |
| [`docs/design.md`](docs/design.md) | Architecture, algorithms, data model, API, UI, security, testing |
| [`docs/data-sources.md`](docs/data-sources.md) | Every external API, its limits, and how we use it |
| [`docs/decisions.md`](docs/decisions.md) | Architecture Decision Records (why we chose what we chose) |
| [`docs/roadmap.md`](docs/roadmap.md) | Milestones, cut line, risks (planning-time; `CLAUDE.md` is authoritative for actual status) |
| [`AGENTS.md`](AGENTS.md) | How this project's solo Pat+Claude workflow works |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Definition of done, toolchain |
| [`HANDOFF.md`](HANDOFF.md) | Original project pitch/background — status sections superseded, see the note at its top |

## Tech stack

This table describes the running build. `docs/design.md` describes the larger planned system.

| Layer | Choice |
|---|---|
| Frontend | React + TypeScript (Vite), Leaflet with OpenStreetMap tiles |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Pydantic |
| Database | Plain PostgreSQL, with Alembic migrations |
| Testing | pytest; Vitest, React Testing Library, and jsdom |
| Development | Docker Compose for the database and API; local Vite server for the frontend |

## Repository layout

```
route-weather-planner/
├── README.md               ← you are here
├── CLAUDE.md               ← start here: current status, kept accurate chunk to chunk
├── REPO_STRUCTURE.md       ← study map of the current folders and files
├── AGENTS.md               ← how the solo Pat+Claude workflow works
├── CONTRIBUTING.md         ← definition of done, toolchain
├── NOTES.md                ← running log of discoveries and gotchas
├── HANDOFF.md              ← original project pitch/background (status sections superseded)
├── .env.example            ← required environment variables
├── docs/                   ← all planning and design documents
├── backend/                ← FastAPI app, planning engine, provider adapters, tests
└── frontend/                ← React app
```

For a file-by-file tour of the implemented code, see [`REPO_STRUCTURE.md`](REPO_STRUCTURE.md). For current status and run commands, see [`CLAUDE.md`](CLAUDE.md).

## Getting started

```bash
git clone <repo-url>
cd route-weather-planner
cp .env.example .env                                          # then add your openrouteservice key
docker compose up -d db                                       # database only
docker compose run --rm api python -m alembic upgrade head    # apply migrations
docker compose up -d --build                                  # postgres + api

cd frontend && npm run dev                                     # separate terminal, not Dockerized
```

- Frontend: http://localhost:5173
- API docs (auto-generated): http://localhost:8000/docs

See [`CLAUDE.md`](CLAUDE.md) for the full current status and the exact commands to run tests.

## Project status

**The current slice supports driving and hiking plans** — real routing, travel time, checkpoints,
cached forecasts, and severity scoring through the running API. The React frontend has a form, map,
timeline, optional drive-plus-hike summary, account controls, and a curated trail catalog.
See [`CLAUDE.md`](CLAUDE.md) for what's actually built and [`docs/roadmap.md`](docs/roadmap.md)
for the milestones this was planned against.

## Attribution and disclaimer

Routing © openrouteservice.org by HeiGIT. Map data © OpenStreetMap contributors. Weather data by Open-Meteo.com (CC BY 4.0).

Forecasts and travel times are estimates. This app is not a substitute for official forecasts, warnings, or good judgment in the field.
