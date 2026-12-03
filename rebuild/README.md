# Route Weather Planner

Plan a drive, a hike, or a drive followed by a hike. The app estimates where you’ll be at each
checkpoint and shows the forecast around your expected arrival. For a project overview and the
course field guide mapping, see the [repository README](../README.md).

## Run the backend

Install Docker with Compose and have an openrouteservice API key available. If you use WSL, enable
Docker integration for your distribution. From `rebuild/`, copy `.env.example` to `.env` on your
first setup and set `ORS_API_KEY` in that local file. Compose passes the key to Python. Keep
`.env` out of Git.

```sh
docker compose up --build
```

Compose starts PostgreSQL, waits for its health check, and starts FastAPI. Open
[localhost:8000/health](http://localhost:8000/health) to check that the API responds, or
[localhost:8000/docs](http://localhost:8000/docs) for interactive API documentation. The API
reaches PostgreSQL by the Compose service name `db`. The database port stays inside the Compose
network.

## Run the frontend

With Node.js 22.12 or newer, run these from `rebuild/` in a second terminal:

```sh
cd frontend
npm ci
npx vite
```

Open the URL Vite prints, usually [localhost:5173](http://localhost:5173). After the first install,
`make frontend` from `rebuild/` is a shortcut. Stop the backend with `docker compose down` or
`make down` from `rebuild/`. The database volume preserves the catalog across stops.

## Plan a trip

1. Choose **Travel mode**. Driving and Hiking take a start and destination. Drive + hike also
   takes a trailhead marking where you switch to walking.
2. Set locations by searching for a US place or address, clicking the planner map, or entering
   coordinates. You can drag a pin to adjust it. Select a pin and use Delete or Backspace while
   the map has focus to remove it.
3. Enter a local departure within the next seven days. **In 15 minutes** fills the date and time
   based on your browser’s clock.
4. Click **Plan trip**. Select a numbered pin or its card on the results page to inspect the
   checkpoint. Expand **Details & forecast window** for its precise ETA, the forecast retrieval
   time, and the original readings. Pin color indicates selection. Weather severity appears
   in the cards.

Try a drive from Montrose to Ridgway with Start `38.4783, -107.8762` and Destination
`38.1567, -107.7563`. Coordinate examples are in latitude, longitude order.

### Choose a catalog trail

In Hiking or Drive + hike, open **Choose a trail (optional)**. The catalog has five curated
Colorado trails and shows recorded one-way distance and elevation gain. A trail fills the two
hiking endpoints, keeping your driving Start in Drive + hike. **Use custom locations** clears
the catalog choice and keeps those coordinates available for editing.

The catalog’s figures describe previously recorded routes. The planner requests a fresh path
between the selected endpoints. See the [seed provenance](../reference/CODE_NOTES.md#trail-seed-provenance)
for the origin of those records.

### Drive to a trail, then hike

The frontend first plans Start to Trailhead as a drive. It then plans Trailhead to Hike destination
using the drive’s exact arrival as the hike’s departure. Each leg has its own checkpoint schedule
and weather rules. Trailhead arrival and hike start both appear because their ratings can differ.
If a leg fails, the form identifies it in the error. A complete result requires both legs.

## Architecture

```mermaid
flowchart LR
    Browser["React planner and results"] -->|"Local /api requests through Vite"| API["FastAPI"]
    API -->|"Route and elevation"| ORS["openrouteservice"]
    API -->|"Place and address search"| Search["HeiGIT Pelias"]
    API -->|"Checkpoint forecasts"| Weather["Open-Meteo"]
    API -->|"Trail catalog"| DB["PostgreSQL"]
    Browser -->|"Map tiles through Leaflet"| OSM["OpenStreetMap"]
```

- [`TripForm.jsx`](frontend/src/TripForm.jsx) owns the coordinates shared by the form and input
  map. [`App.jsx`](frontend/src/App.jsx) handles submission and result state, and
  [`planTrip.js`](frontend/src/planTrip.js) converts inputs and sends the request. Vite proxies
  API calls to port 8000 during local development.
- [`backend/main.py`](backend/main.py) coordinates planning. Driving distributes provider step
  durations by distance along the route. Hiking uses smoothed elevations and horizontal
  distances to estimate speed with Tobler’s hiking function. Both produce elapsed seconds at
  each route point for [checkpoint placement](backend/checkpoints.py).
- [`weather.py`](backend/weather.py) requests one batch from Open-Meteo per leg. It rounds each
  checkpoint’s ETA to the nearest quarter hour for the forecast lookup, then selects readings
  at that time and 15 minutes on either side. The checkpoint’s actual ETA stays intact.
  [`severity.py`](backend/severity.py) rates each reading and chooses the worst known one.
- [`TripResults.jsx`](frontend/src/TripResults.jsx) shares the selected checkpoint between the
  route map and weather cards. The backend uses metric units and UTC timestamps. The frontend
  converts measurements for display and shows times in the browser’s local timezone.

## API

| Endpoint | Inputs and result |
| --- | --- |
| `POST /api/trips/plan` | Sends `origin` and `destination` objects with `lat` and `lon`, `mode` of `driving` or `hiking`, and a timezone-aware `departure_at`. Returns the route, checkpoints, and weather summary. Route geometry uses longitude, latitude, and applicable elevation in meters. |
| `GET /api/places/search?q=Montrose` | Searches a place or address with 2–200 characters. Returns up to five US matches with a label and coordinates. |
| `GET /api/trails` | Returns the catalog sorted by name. Optional `q` filters names on the server. The built-in picker loads the catalog, then filters it in the browser. |
| `GET /health` | Checks that the API is responding. |

FastAPI validates trip inputs before planning and returns `422` for invalid data. Routing reports
`400` when no route is found, `502` for provider failures or unreadable data, and `503` for
missing configuration. Weather failures preserve the route and mark the forecast unavailable.
Missing readings remain distinct from real zeros. The provider key stays on the API, and
the [catalog query](backend/trails.py) passes search text as a SQL parameter.

## Troubleshooting

- **The frontend cannot reach the API.** Open [localhost:8000/health](http://localhost:8000/health)
  directly and check the Docker Compose startup output.
- **Routing or place search says it is not configured.** Set `ORS_API_KEY` in `rebuild/.env`
  and run `docker compose up --build` again from `rebuild/`.
- **The catalog fails to load.** Check that the Compose database is running. To initialize an
  existing volume that lacks the seed rows, use [catalog maintenance](#catalog-maintenance).

## Tests

| From | Command | What it checks |
| --- | --- | --- |
| `rebuild/` | `make test` | Python unit and FastAPI integration tests in Docker, including the PostgreSQL catalog checks |
| `rebuild/frontend/` | `npm test` | Node tests for trip requests, the exact Drive + hike handoff, combined results, and error handling |
| `rebuild/frontend/` | `npx vite build` | Production compilation of the frontend |

### Check the backend

`make test` starts the database and runs the suite in a temporary API container. Routing and
weather tests use [recorded provider fixtures](backend/tests/fixtures/README.md) and simulated
failures, so they run without live provider calls or real provider credentials. The catalog tests
create and remove a temporary PostgreSQL schema for each test. Running Python’s suite directly
without `TEST_DATABASE_URL` skips the PostgreSQL tests.

### Requirements and checks

These examples show current behavior and the checks that support it. The linked sections in the
[reference specification](../reference/docs/requirements.md) give the original requirement context.

| Observable behavior | Implementation evidence |
| --- | --- |
| Include departure, every 15 minutes of travel, and arrival as checkpoints ([FR-17/18](../reference/docs/requirements.md#33-checkpoints)). Place an intermediate checkpoint within the segment containing its elapsed time. | [Schedule, ETA, and interpolation tests](backend/tests/test_checkpoints.py) |
| Use three forecast readings around the rounded ETA ([weather requirements](../reference/docs/requirements.md#34-weather-along-the-route)). Preserve the route and mark the weather unavailable if the provider fails. | [Forecast window and failure tests](backend/tests/test_weather.py) |
| Use the drive’s exact arrival timestamp as the hiking departure. Start the hike request only after the drive succeeds. | [Sequential planning and failure tests](frontend/tests/planTrip.test.js) |
| Return a searchable trail catalog with named hiking endpoints and recorded measurements ([FR-61–63](../reference/docs/requirements.md#311-trail-catalog-built-extension)). Reapplying the seed preserves existing entries and edits. | [Catalog and seed tests](backend/tests/test_trails.py) |

For a browser check, plan a trip, click a map marker to find its card, and return to the planner.
The form and input map should retain their values. Build and request tests cover compilation and
logic. The browser check covers the visible interactions.

## Scope and limits

- The routing provider returns one selected path. Driving times are estimates and do not model
  traffic at the selected departure. Hiking assumes an average pace and a one-way trip. Drive +
  hike assumes an immediate transfer and has no return leg.
- Trip results live in React state and clear on page refresh. PostgreSQL stores the catalog.
  Accounts, trail ratings and favorites, saved trips, official weather alerts, and alternative
  routes are outside the active app’s scope. The [roadmap](FUTURE_FEATURES.md) covers future work.
- Severity uses fixed project rules. Forecasts can be incomplete or unavailable, and some
  15-minute provider values may be interpolated. Check official forecasts and warnings before
  travel.

## Catalog maintenance

PostgreSQL runs [`001_trails.sql`](backend/sql/001_trails.sql) when it initializes an empty volume.
To add missing seed rows to an existing local database, run from `rebuild/`:

```sh
docker compose exec -T db psql -U routeweather -d routeweather < backend/sql/001_trails.sql
```

The seed creates the table if needed and inserts missing IDs. Existing edits are preserved.
Versioned schema migrations are planned as the database grows.
