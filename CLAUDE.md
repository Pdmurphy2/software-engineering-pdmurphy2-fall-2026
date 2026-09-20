# Repository Guide

What this project is, what's actually built, and how to run it. Update this file in the same commit
as any change that makes part of it untrue — see `AGENTS.md` for why that matters here.

## What this is

Route Weather Planner: enter a route and a departure time, get the worst forecasted weather in the
15-minutes-before/15-minutes-after window around each 15-minute checkpoint along the way. Full
problem statement: `docs/requirements.md`. Full (larger-than-this-week) architecture:
`docs/design.md`. Working agreement for how Pat and Claude collaborate here: `AGENTS.md`.

## Status

**Backend V1 slice is functionally complete** (chunks 1–7b) — driving and hiking trips, real routing,
travel time, checkpoints, cached forecasts, severity scoring, all reachable through one real HTTP
endpoint. Verified against the actual running server hitting real ORS/Open-Meteo APIs, not just
pytest: a live request for the real Montrose Riverway trail returned a correct 4-checkpoint plan, and
a repeat request was confirmed served from the database cache (see NOTES.md for the full trace).

- Chunk 1: FastAPI + Postgres + Alembic skeleton.
- Chunk 2: ORS routing adapter (`app/providers/ors.py`) — driving + hiking, retry with backoff.
- Chunk 3/3b: travel-time models — `app/planning/travel_time/tobler.py` (hiking), `driving.py`
  (driving) — plain functions, no shared interface (see Stack note below).
- Chunk 4: checkpoint generator (`app/planning/checkpoints.py`).
- Chunk 5a/5b: Open-Meteo adapter + DB-backed forecast cache (`app/providers/open_meteo.py`,
  `app/weather/forecast_service.py`) — cell snapping, `forecast_cache` table (migration `0002`).
- Chunk 6a/6b: severity scoring + window evaluation (`app/weather/severity.py`, `window.py`).
- Chunk 7a/7b: trip planner orchestration + the real endpoint (`app/planning/trip_planner.py`,
  `app/api/trips.py`) — `POST /api/v1/trips/plan`. Also closed a real gap here: `get_db()` never
  committed (fixed — commit-on-success/rollback-on-exception), and FR-7's hiking 50km limit had been
  marked "Built" in requirements.md but was never actually implemented until this chunk.

- Chunk 8a: frontend scaffold (`frontend/`, Vite + React 19 + TypeScript) — a trip-planning form and
  results view (`src/App.tsx`) talking to the real backend via `src/api/planTrip.ts`. **Confirmed
  working in a real browser by Pat** (screenshot, 2026-09-20): form renders, submits, summary +
  timeline populate with real data matching earlier sessions' known-good numbers. Renders dark by
  default (browser dark-mode default from `color-scheme: light dark`, no explicit body colors set) —
  cosmetic, not a bug.
- Chunk 8b: Leaflet map (`src/components/MapView.tsx`) — real route line + severity-colored checkpoint
  markers. Backend also returns `route` (GeoJSON LineString) on `PlanResponse`, exposing geometry
  `plan()` already computed rather than adding new work. **Confirmed working by Pat in the browser**
  (screenshots, 2026-09-21) — route line, colored markers, popups all real.
  Also: Pat's local knowledge of Montrose caught that the demo trail wasn't the real Montrose Riverway
  Trail — took two geocoding corrections (ADR-016, then ADR-017) before the *location* was right, and
  even then the route only partly followed the real trail (ORS's `foot-hiking` profile doesn't
  strongly prefer an in-town trail over parallel streets — a real routing-engine limitation, not a bug
  here). Per Pat's call (ADR-018), the app now defaults to a real **backcountry** trailhead instead —
  Blue Lakes Trail #201 — and in-town trails stay fully supported but aren't the one-click default.
  Validated the same way on 4 more real Colorado trails (Hanging Lake, Maroon Bells, Chautauqua, plus
  Blue Lakes itself) using OSM's Overpass API directly for real trail geometry, not geocoded guesses —
  all 4 route 100% on named trail segments. **Confirmed by Pat** (looks correct, ends a bit short of
  the lake as expected — that destination was deliberately only ~1/3 in). Extended per Pat's request
  (ADR-019): destination is now Lower Blue Lake itself, found via the route's own elevation profile
  (a lake shows up as a flat plateau, not a point on a slope) rather than guessing further along the
  trail — lands on 3.09 mi one-way, matching Lower Blue Lake's commonly-published "~3 miles" closely.
  Nudged once more (ADR-020) after Pat spotted it stopping at the outlet river crossing: checked the
  route against OSM's actual Lower Blue Lake shoreline polygon (not a single landmark) and found the
  real closest approach is 99m — the trail doesn't hug the shore any closer than that near here.
  `App.tsx` defaults: Blue Lakes Trail #201 trailhead → Lower Blue Lake (38.002891, -107.815990),
  `out_and_back` on.
- Imperial units (`src/lib/units.ts`) and an in-town-trail hint shown in the UI when hiking is
  selected — both requested by Pat to close out this session. Zero backend changes for units (the
  conversion boundary was always meant to be the frontend, per design.md). 64 backend tests, clean
  frontend build, clean dev-server log — all confirmed at end of session.

- Chunk 9a: auth — `POST /api/v1/auth/register`, `/login`, `/logout` (`app/api/auth.py`), Argon2id
  password hashing + a signed JWT in an HttpOnly/Secure/SameSite=Lax cookie (`app/core/security.py`),
  `users` table (migration `0003`) — built to design.md §10 as already specified, not redesigned.
  FR-38 moves from Cut to Built. CSRF token issuance/enforcement (design.md §10's second layer) is
  deliberately deferred to the next chunk, alongside the first real protected mutating route — no
  point enforcing it against nothing yet. No frontend UI for this yet (register/login forms, an
  "as who" indicator) — backend-only so far. 71 backend tests (7 new), and independently verified
  against the live server with curl + a direct `psql` check that a real Argon2id hash landed in the
  db, not just pytest passing.

Not built: the stretch items (NWS alerts/fallback, elevation profile, refresh — cut first if the week
runs short, requirements.md §1.4a) and the imperial-units display conversion (backlogged, see NOTES.md
— genuinely small, deliberately deferred by Pat). Register/login/logout (FR-38) is now built (chunk
9a); saved trips, preferences, account deletion, notifications, admin panel, and a worker process are
still cut, see requirements.md §1.4a.

This section gets rewritten as real pieces land; treat anything below as current only for
what's actually landed. (2026-09-19: this section and the Stack note below had gone stale for two
chunks — said "no domain logic yet" after domain logic existed. Caught and fixed at the start of the
next session; the lesson is in NOTES.md. Updating this section is now part of finishing each chunk,
not a follow-up task.)

## Stack (this week's slice)

- Backend: Python 3.12, FastAPI, pytest, SQLAlchemy + Alembic migrations. Both travel modes exist as
  plain functions with matching signatures (`cumulative_times(...)`), not classes behind a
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
  original MapLibre choice in `docs/design.md` §9; map itself not wired up yet, chunk 8b). Runs
  locally via `npm run dev`, not in Docker, for fast reload. This machine had no `node`/`npm` at all;
  a portable Node install (no sudo) is at `~/.local/node`, symlinked into `~/.local/bin` — see
  NOTES.md if that ever needs redoing on a fresh machine.
- Auth (register/login/logout, chunk 9a) is built. Notifications, admin panel, and a worker process
  are not — `docs/design.md` still specifies them for the full version.

## Running it

```sh
docker compose up -d db                          # database only
docker compose run --rm api python -m alembic upgrade head   # apply migrations
docker compose up -d --build                      # postgres + api, http://localhost:8000/docs

cd frontend && npm run dev                        # http://localhost:5173, separate terminal
```

Running tests:

```sh
docker compose run --rm api python -m pytest -v
```

**Always `python -m alembic` / `python -m pytest`, never the bare `alembic` / `pytest` commands.**
The `-m` form adds the working directory to Python's import path; without it, `from app...` imports
inside `alembic/env.py` and the test files fail with `ModuleNotFoundError: No module named 'app'`.
Hit this for real building chunk 1 — see `NOTES.md`.

Try the real endpoint once the stack is up:

```sh
curl -X POST http://localhost:8000/api/v1/trips/plan \
  -H "Content-Type: application/json" \
  -d '{"mode":"hiking","origin":{"lat":38.483141,"lon":-107.882607},
       "destination":{"lat":38.464696,"lon":-107.879},
       "departure_at":"2026-09-21T14:00:00Z","options":{"pace":"average"}}'
```

or open `http://localhost:8000/docs` for the interactive OpenAPI UI.

## Where things live

- `docs/` — requirements, design, data sources, ADRs, roadmap, user stories (full-scope spec)
- `backend/` — FastAPI app, Alembic migrations, tests (see `app/main.py` for the entry point)
- `frontend/` — React app (`src/App.tsx` the form + results view, `src/api/` the typed client)
- `AGENTS.md` — how Claude should work in this repo
- `CONTRIBUTING.md` — solo workflow and definition of done
- `NOTES.md` — running, informal log of discoveries and gotchas, updated as we go (not the same as
  the ADRs in `docs/decisions.md` — see that file's own header for the distinction)

## Secrets

`ORS_API_KEY` (openrouteservice, free signup) goes in a local `.env`, never committed. See
`.env.example` once it exists.

`JWT_SECRET` signs session tokens (`app/core/security.py`). Falls back to an insecure placeholder
(`app/core/config.py`) if unset — fine for this single-dev course project, but the same rule applies:
a real value goes in `.env`, never committed, never hardcoded elsewhere.
