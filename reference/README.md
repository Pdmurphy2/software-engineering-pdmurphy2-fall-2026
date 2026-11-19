# Route Weather Planner

This is the existing app, preserved for reference during the rebuild. Run its commands from this
directory (`cd reference` from the repository root). New implementation work belongs in
[`../rebuild/`](../rebuild/); the shared working agreement is [`../AGENTS.md`](../AGENTS.md).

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
| [`docs/build-history.md`](docs/build-history.md) | Chunk-by-chunk record of what was built, the decisions made, and how each piece was verified |
| [`AGENTS.md`](../AGENTS.md) | How this project's solo Pat+Claude workflow works |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Definition of done, toolchain |
| [`CODE_NOTES.md`](CODE_NOTES.md) | Longer explanations of difficult code, organized by topic and linked from source comments |
| [`NOTES.md`](NOTES.md) | Dated development journal: discoveries, gotchas, and the record of each work chunk |
| [`docs/archive/HANDOFF.md`](docs/archive/HANDOFF.md) | Original project pitch/background — status sections superseded, see the note at its top |

### Mapping to the course field guide

The [course field guide](https://wmacevoy.github.io/software-engineering-wmacevoy-fall-2026/software-engineering-field-guide.html)
names a few core documents. Here is where each one lives in this repository:

| Field guide document | Purpose | In this repository |
|---|---|---|
| REQUIREMENTS | What must be observably true | [`docs/requirements.md`](docs/requirements.md) (FR/NFR IDs that tests are named after) |
| DESIGN | How the system meets the requirements | [`docs/design.md`](docs/design.md), with decisions in [`docs/decisions.md`](docs/decisions.md) |
| QUEUE | What is being worked on and what remains | [`CLAUDE.md`](CLAUDE.md)'s Current build, plus the built/cut lists in [requirements §1.4a](docs/requirements.md#14a-this-weeks-build-v1-slice) |
| FINDINGS | What was learned the expensive way | [`NOTES.md`](NOTES.md) (dated journal), [`CODE_NOTES.md`](CODE_NOTES.md) (by code topic), and [`docs/build-history.md`](docs/build-history.md) |
| AGENTS | Working agreement for AI-assisted work | [`AGENTS.md`](../AGENTS.md) |
| CONTRIBUTING | How a change is accepted | [`CONTRIBUTING.md`](CONTRIBUTING.md) |

## Tech stack

This table describes the running build. `docs/design.md` describes the larger planned system.

| Layer | Choice |
|---|---|
| Frontend | React + TypeScript (Vite), Leaflet with OpenStreetMap tiles |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Pydantic |
| Database | Plain PostgreSQL, with Alembic migrations |
| Testing | pytest; Vitest, React Testing Library, and jsdom |
| Development | Docker Compose for the database and API; local Vite server for the frontend |

## Reference app layout

```
reference/
├── README.md               ← you are here
├── CLAUDE.md               ← start here: current status, kept accurate chunk to chunk
├── REPO_STRUCTURE.md       ← study map of the current folders and files
├── CONTRIBUTING.md         ← definition of done, toolchain
├── CODE_NOTES.md           ← topic-based explanations linked from code comments
├── NOTES.md                ← running log of discoveries and gotchas
├── .env.example            ← required environment variables
├── docker-compose.yml      ← PostgreSQL + FastAPI containers
├── Makefile                ← command shortcuts (make help)
├── docs/                   ← requirements, design, decisions, build history (archive/ holds HANDOFF.md)
├── backend/                ← FastAPI app, planning engine, provider adapters, tests
└── frontend/               ← React app
```

The shared `AGENTS.md` and `.gitignore` stay at the repository root, one directory above this app.

For a file-by-file tour of the implemented code, see [`REPO_STRUCTURE.md`](REPO_STRUCTURE.md). For current status and run commands, see [`CLAUDE.md`](CLAUDE.md).

## Getting started

Follow [Run and test](CLAUDE.md#run-and-test) for the current setup, commands, and checks. The
frontend runs at `http://localhost:5173`; FastAPI's interactive docs are at
`http://localhost:8000/docs`. The [code tour](REPO_STRUCTURE.md) shows where each part runs.

## Project status

**The current slice supports driving and hiking plans** — real routing, travel time, checkpoints,
cached forecasts, and severity scoring through the running API. The React frontend has a planning
view (map beside the route form or a curated trail catalog) and a results view (map, summary,
selectable checkpoints, and the full timeline behind Show details), including drive-plus-hike
results and header account controls.
See [`CLAUDE.md`](CLAUDE.md) for what's actually built and [`docs/roadmap.md`](docs/roadmap.md)
for the milestones this was planned against.

## Attribution and disclaimer

Routing © openrouteservice.org by HeiGIT. Map data © OpenStreetMap contributors. Weather data by Open-Meteo.com (CC BY 4.0).

Forecasts and travel times are estimates. This app is not a substitute for official forecasts, warnings, or good judgment in the field.
