# Repository Guide

What this project is, what's actually built, and how to run it. Update this file in the same commit
as any change that makes part of it untrue — see `AGENTS.md` for why that matters here.

## What this is

Route Weather Planner: enter a route and a departure time, get the worst forecasted weather in the
15-minutes-before/15-minutes-after window around each 15-minute checkpoint along the way. Full
problem statement: `docs/requirements.md`. Full (larger-than-this-week) architecture:
`docs/design.md`. Working agreement for how Pat and Claude collaborate here: `AGENTS.md`.

## Status

Chunk 1 done: FastAPI + Postgres + Alembic skeleton, verified end to end (build → migrate → test →
real HTTP response from outside Docker). No domain logic yet — no routing, travel time, checkpoints,
or weather. This section gets rewritten as real pieces land; treat anything below as current only for
what's actually landed, not the eventual full build.

## Stack (this week's slice)

- Backend: Python 3.12, FastAPI, pytest, SQLAlchemy + Alembic migrations. Both travel modes are
  built — driving and hiking — behind a `TravelTimeModel` interface (Strategy pattern, justified now
  that there are two real implementations; see ADR-015).
- Database: PostgreSQL (plain, no PostGIS — nothing this week needs a spatial extension; the one
  thing that wanted it, NWS alert-area matching, is cut). Runs in Docker.
- Frontend: React + TypeScript (Vite), plain `fetch`, Leaflet + OpenStreetMap raster tiles (no
  signup, no paid tile provider — confirmed with Pat, differs from the original MapLibre choice in
  `docs/design.md` §9). Runs locally, not in Docker, for fast reload during the build.
- No auth, notifications, admin panel, or worker process this week. `docs/design.md` still specifies
  them for the full version; they're not built.

## Running it

```sh
docker compose up -d db                          # database only
docker compose run --rm api python -m alembic upgrade head   # apply migrations
docker compose up -d --build                      # postgres + api, http://localhost:8000/docs

cd frontend && npm run dev                        # http://localhost:5173, separate terminal (once it exists)
```

Running tests:

```sh
docker compose run --rm api python -m pytest -v
```

**Always `python -m alembic` / `python -m pytest`, never the bare `alembic` / `pytest` commands.**
The `-m` form adds the working directory to Python's import path; without it, `from app...` imports
inside `alembic/env.py` and the test files fail with `ModuleNotFoundError: No module named 'app'`.
Hit this for real building chunk 1 — see `NOTES.md`.

## Where things live

- `docs/` — requirements, design, data sources, ADRs, roadmap, user stories (full-scope spec)
- `backend/` — FastAPI app, Alembic migrations, tests (see `app/main.py` for the entry point)
- `frontend/` — React app (not yet created)
- `AGENTS.md` — how Claude should work in this repo
- `CONTRIBUTING.md` — solo workflow and definition of done
- `NOTES.md` — running, informal log of discoveries and gotchas, updated as we go (not the same as
  the ADRs in `docs/decisions.md` — see that file's own header for the distinction)

## Secrets

`ORS_API_KEY` (openrouteservice, free signup) goes in a local `.env`, never committed. See
`.env.example` once it exists.
