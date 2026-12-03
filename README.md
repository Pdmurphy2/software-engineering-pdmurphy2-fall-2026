# Route Weather Planner

Route Weather Planner shows the weather you might encounter **where you expect to be, when you
expect to be there**. Plan a drive, a hike, or a drive followed by a hike, then inspect the forecast
at checkpoints along the route.

## What you can do

- Choose a departure and set locations by searching for a US place or address, placing pins on
  the map, or entering coordinates.
- Pick a curated Colorado trail to fill the hiking endpoints, or enter your own.
- Review an interactive route map with estimated arrival times at departure, every 15 minutes of
  travel, and arrival. Each checkpoint shows the worst known conditions around its ETA and lets
  you inspect the three readings behind that rating.

The active app is in [`rebuild/`](rebuild/README.md). The [reference implementation](reference/README.md)
preserves the earlier app and its specifications. The active app stores the trail catalog in
PostgreSQL and keeps trip results in React state until the page is refreshed. Accounts, trail ratings, and
favorites are available in the reference implementation. The [roadmap](rebuild/FUTURE_FEATURES.md)
lists proposed work.

## Run locally

You’ll need Docker with Compose, Node.js 22.12 or newer, and an openrouteservice API key.
On first setup, copy [`rebuild/.env.example`](rebuild/.env.example) to `rebuild/.env` and set
`ORS_API_KEY` there.

| From the repository root | What it starts |
| --- | --- |
| `cd rebuild && docker compose up --build` | FastAPI at [localhost:8000](http://localhost:8000/health) and the PostgreSQL catalog |
| In a second terminal: `cd rebuild/frontend && npm ci && npx vite` | The React app, usually at [localhost:5173](http://localhost:5173) |

The [run guide](rebuild/README.md#run-the-backend) has setup details, a sample trip, troubleshooting,
and [test commands](rebuild/README.md#tests).

## How it works

React collects the trip and sends it to FastAPI. The backend validates the request, gets a path
from openrouteservice, and estimates elapsed time along it. Driving uses provider step durations.
Hiking estimates speed from slope using Tobler’s hiking function. FastAPI places checkpoints on
that timeline, fetches forecasts from Open-Meteo, and rates the readings for the travel mode.
For Drive + hike, the frontend uses the drive’s exact arrival as the hike’s departure.
See the [implementation guide](rebuild/README.md#architecture) for the request flow.

## Engineering practices

The project draws on the course’s [Software Engineering Field Guide](https://wmacevoy.github.io/software-engineering-wmacevoy-fall-2026/software-engineering-field-guide.html)
([source text](https://github.com/wmacevoy/software-engineering-wmacevoy-fall-2026/blob/main/docs/software-engineering-reference.md)).
These are examples of how its practices show up in this codebase.

| Field guide practice | How this project applies it |
| --- | --- |
| **Requirements and scope** | Describe observable behavior and say what’s deferred. The [current requirements and checks](rebuild/README.md#requirements-and-checks) describe the rebuild. The [original specification](reference/docs/requirements.md) keeps the broader requirements and their IDs. |
| **Design and decisions** | Keep the request path easy to follow. The [architecture](rebuild/README.md#architecture) shows where network calls and calculations live. The [decision records](reference/docs/decisions.md) explain choices such as slope-based hiking time and reporting the worst reading in a forecast window. |
| **Testing and failure handling** | Check normal behavior and failures. A [weather failure test](rebuild/backend/tests/test_weather.py) checks that checkpoints survive an outage, and [catalog tests](rebuild/backend/tests/test_trails.py) isolate their writes in temporary PostgreSQL schemas. The [winter weather change](NOTES.md#2026-11-27--winter-precipitation-severity-for-hiking-fr-22) records a regression test failing before the rule changed. |
| **Queue** | The [roadmap](rebuild/FUTURE_FEATURES.md) records proposed work. The [run guide](rebuild/README.md#scope-and-limits) states the current scope. |
| **Findings** | The [development journal](NOTES.md) records decisions, test results, and discoveries, including the exact arrival handoff for Drive + hike. |
| **Review and ownership** | The [working agreement](AGENTS.md) calls for small changes, behavior checks, and owner review before commit. The [maintainer guide](CLAUDE.md) lists the local run and test commands. This solo project uses local review in place of the course example’s pull-request and CI process. |

## Data sources

Forecasts, ETAs, and severity ratings are estimates. Check official forecasts and warnings before
travel. Route and place data come from [openrouteservice and HeiGIT](https://openrouteservice.org/),
forecast data from [Open-Meteo](https://open-meteo.com/), and map tiles from
[OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
