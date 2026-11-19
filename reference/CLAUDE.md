# Repository Guide

This guide describes the preserved app in `reference/`. Paths and commands below are relative to
that directory. The rebuild's status is in [the root workspace guide](../CLAUDE.md), and the shared
working agreement is [AGENTS.md](../AGENTS.md).

What this project is, what's actually built, and how to run it. Update this file in the same commit
as any change that makes part of it untrue — see `../AGENTS.md` for why that matters here.

## What this is

Route Weather Planner: enter a route and a departure time, get the worst forecasted weather in the
15-minutes-before/15-minutes-after window around each 15-minute checkpoint along the way. Full
problem statement: `docs/requirements.md`. Full (larger-than-this-week) architecture:
`docs/design.md`. Working agreement for how Pat and Claude collaborate here: `../AGENTS.md`.

## Current build

The running app plans driving and hiking trips with routes from openrouteservice, 15-minute
checkpoints, cached Open-Meteo forecasts, and severity scores. The planning view puts a map beside
the route form or trail catalog. A completed plan opens a results view with a map, summary, and
selectable checkpoints; the full weather timeline opens with Show details. The frontend can plan a
drive followed by a hike by making two planning requests and switching between their results.
Place search, map picking, registration/login/logout, and a five-trail catalog with ratings and
favorites are built.
Routing and place search use HeiGIT's current `api.heigit.org` service paths.
See [REPO_STRUCTURE.md](REPO_STRUCTURE.md) to trace the code and
[docs/requirements.md §1.4a](docs/requirements.md#14a-this-weeks-build-v1-slice) for requirement IDs.

The larger [design](docs/design.md) also specifies saved trips, notifications, administration,
NWS alerts and fallback, and background jobs. Those are not in the running build. FR-4's seven-day
departure limit and NFR-11 rate limiting are also not enforced; the requirements file records
these gaps. Concurrent duplicate requests can collide in the database; that is a documented,
accepted gap (ADR-022). The current build uses plain PostgreSQL, not PostGIS.

The readability drafts are ready for Pat's review and guided walkthrough. Use the
[event walkthrough](CODE_NOTES.md#event-walkthrough) to trace every implemented user action, then start with
[a rating from click to database](CODE_NOTES.md#follow-a-rating-from-click-to-database) and follow
the remaining [interview study order](CODE_NOTES.md#interview-study-order).
Initial session-lookup failures display a message while public trip planning remains available.

## Run and test

From `reference/`, copy [.env.example](.env.example) to `.env` if needed and set `ORS_API_KEY`.
Docker Compose runs PostgreSQL and FastAPI; Node/npm runs the frontend locally.

```sh
cp .env.example .env
docker compose up -d db
docker compose run --rm api python -m alembic upgrade head
docker compose up -d --build
cd frontend && npm ci && npm run dev
```

Open the app at `http://localhost:5173` or FastAPI's interactive docs at
`http://localhost:8000/docs`. Run these checks from `reference/`:

```sh
docker compose run --rm api python -m pytest -v
cd frontend
npm test
npm run lint
npm run build
```

Use `python -m alembic` and `python -m pytest` inside the API container: this makes `app` imports
available to Alembic and the tests. [Makefile](Makefile) provides shortcuts (`make help`).
Database-backed tests roll back their own writes but still see existing rows. The catalog tests
expect no saved ratings, so use a separate migrated PostgreSQL test database via `DATABASE_URL`
when the development database contains application data. See the 2026-10-29 backend-readability
entry in [NOTES.md](NOTES.md#2026-10-29--start-the-backend-readability-pass-with-trip-planning).
The [manual API example](#try-the-api-manually) uses a fresh forecast date.

## Build history

The chunk-by-chunk record of decisions and verification is in
[docs/build-history.md](docs/build-history.md). Add an entry there for each finished chunk, in the
same pass as updating Current build above.

## Stack (this week's slice)

- Backend: Python 3.12, FastAPI, pytest, SQLAlchemy + Alembic migrations. Both travel modes exist as
  separate functions named `cumulative_times(...)`, not classes behind a
  `TravelTimeModel` interface. Revisited this three times over the course of the build and landed on:
  no interface, ever, for this project — `driving.cumulative_times(geometry, steps)` and
  `tobler.cumulative_times(geometry, pace)` take genuinely different arguments, so a shared interface
  would just be two branches wearing a costume. `app/planning/trip_planner.py::plan()` has a plain
  mode dispatch instead. Auth (chunk 9a) adds `argon2-cffi` (password hashing) and `pyjwt` (session
  tokens), per design.md §10.
- Database: PostgreSQL (plain, no PostGIS — nothing this week needs a spatial extension; the one
  thing that wanted it, NWS alert-area matching, is cut). Runs in Docker.
- Frontend: React 19 + TypeScript (Vite 8), plain `fetch` (`src/api/planTrip.ts`), Leaflet +
  OpenStreetMap raster tiles (no signup, no paid tile provider — confirmed with Pat, differs from the
  original MapLibre choice in `docs/design.md` §9). `App.tsx` shows the planning map and owns the form
  values; `CoordinateInputs.tsx` shares the repeated Lat/Lon fields. `TripResults.tsx` shows the results map. Runs
  locally via `npm run dev`, not in Docker, for fast reload. This machine had no `node`/`npm` at all;
  a portable Node install (no sudo) is at `~/.local/node`, symlinked into `~/.local/bin` — see
  NOTES.md if that ever needs redoing on a fresh machine.
- Auth (register/login/logout, chunk 9a) is built. Notifications, admin panel, and a worker process
  are not — `docs/design.md` still specifies them for the full version.
- Frontend testing (chunk 14i): Vitest + React Testing Library + jsdom, added after four rounds of an
  external audit finding the same bug class (unguarded async requests/effects) that had zero automated
  coverage. It started as regression tests for those races and now also covers the account
  disclosure, results view, catalog state, and API-client error responses — still not a test-everything pass. jsdom has no real
  layout engine and can't meaningfully render Leaflet, so
  `MapView` is stubbed out in tests that don't need Leaflet; its camera requests and checkpoint
  marker events have focused mocked-Leaflet tests. Visual/CSS correctness and real map interaction
  still need a browser.

## Try the API manually

Try the real endpoint once the stack is up. `departure_at` must be a real near-future UTC timestamp —
Open-Meteo's forecast coverage doesn't reach into the past, so a stale hardcoded date here returns
every checkpoint as Unknown (not a bug, just an expired example; see
`CODE_NOTES.md#forecast-coverage-window`). Swap in tomorrow's date, or generate one:
`date -u -d '+1 day' +%Y-%m-%dT%H:%M:%SZ`.

```sh
curl -X POST http://localhost:8000/api/v1/trips/plan \
  -H "Content-Type: application/json" \
  -d "{\"mode\":\"hiking\",\"origin\":{\"lat\":38.483141,\"lon\":-107.882607},
       \"destination\":{\"lat\":38.464696,\"lon\":-107.879},
       \"departure_at\":\"$(date -u -d '+1 day' +%Y-%m-%dT%H:%M:%SZ)\",\"options\":{\"pace\":\"average\"}}"
```

or open `http://localhost:8000/docs` for the interactive OpenAPI UI.

## Where things live

- `docs/` — requirements, design, data sources, ADRs, roadmap, user stories (full-scope spec),
  `build-history.md` (chunk-by-chunk record), and `archive/` (the original handoff)
- `backend/` — FastAPI app, Alembic migrations, tests (see `app/main.py` for the entry point)
- `frontend/` — React app (`src/App.tsx` owns the form and requests,
  `src/components/TripResults.tsx` displays results, `src/api/` holds HTTP clients)
- `../AGENTS.md` — how Claude should work in this repo
- `CONTRIBUTING.md` — solo workflow and definition of done
- `CODE_NOTES.md` — explanations organized by code topic, linked from source comments
- `NOTES.md` — running, informal log of discoveries and gotchas, updated as we go (not the same as
  the ADRs in `docs/decisions.md` — see that file's own header for the distinction)

## Secrets

`ORS_API_KEY` (openrouteservice, free signup) goes in a local `.env`, never committed. See
`.env.example`.

`JWT_SECRET` signs session tokens (`app/core/security.py`). Falls back to an insecure placeholder
(`app/core/config.py`) if unset — fine for this single-dev course project, but the same rule applies:
a real value goes in `.env`, never committed, never hardcoded elsewhere.
