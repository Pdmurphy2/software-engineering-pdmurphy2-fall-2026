# Architecture Decision Records (ADRs)

Each record explains a significant decision, the options considered, and the consequences. Add new records at the bottom; don't edit accepted ones. If a decision changes, add a new record that supersedes the old one.

**Template**
```
## ADR-NNN: Title
- Status: Proposed | Accepted | Superseded by ADR-XXX
- Date: YYYY-MM-DD
### Context
### Decision
### Alternatives considered
### Consequences
```

---

## ADR-001: Pivot from outdoor conditions dashboard to route weather planner
- **Status:** Accepted
- **Date:** 2026-09-15

### Context
The original concept was a Colorado outdoor conditions dashboard (river flows, snowpack, trails). After review, the course instructor asked for a route-based planner that estimates where a traveler will be over time and the weather at those points, including the worst conditions from 15 minutes before to 15 minutes after arrival.

### Decision
Build a route weather planner. Evaluate weather at time-based checkpoints and report the worst conditions in a ±15-minute window.

### Alternatives considered
- Keep the conditions dashboard (not aligned with instructor guidance).
- Hourly forecasts at route points only (misses short-lived storms).

### Consequences
- The core challenge becomes combining routing, travel-time estimation, and time-specific forecasts reliably.
- Earlier river/snow/trail data sources are dropped from Version 1.

---

## ADR-002: Driving is the primary mode; hiking is secondary
- **Status:** Accepted
- **Date:** 2026-09-15

### Context
The instructor questioned whether APIs can provide dependable hiking time estimates, whereas driving time estimates are mature.

### Decision
Driving is the primary mode and is built first. Hiking is a secondary mode that reuses the checkpoint and weather pipeline with a separate travel-time model.

### Consequences
- Early milestones deliver a complete driving product.
- Hiking can be reduced in scope without affecting the core.

---

## ADR-003: Use openrouteservice for routing, elevation, and geocoding
- **Status:** Accepted
- **Date:** 2026-09-15

### Context
We need driving and hiking routes, elevation along routes, and place search from one free, documented source.

### Decision
Use openrouteservice (`driving-car`, `foot-hiking`, `elevation=true`, geocoding).

### Alternatives considered
- Google or Mapbox: strong data, but billing setup and commercial terms.
- Self-hosted OSRM or Valhalla: no quotas, but significant setup and hosting effort.
- Public OSRM demo server: not intended for application traffic.

### Consequences
- One API key and one adapter cover all routing needs.
- Daily quota (2,000 directions) requires quota tracking and protection.
- Hiking route quality depends on OpenStreetMap; GPX upload mitigates gaps.

---

## ADR-004: Calculate hiking time with Tobler's hiking function
- **Status:** Accepted
- **Date:** 2026-09-15

### Context
Routing-provider hiking durations may not reflect slope well, and the instructor doubted their reliability.

### Decision
Ignore provider hiking durations. Compute segment speeds from slope with Tobler's hiking function, adjusted by a user pace factor and optional rest time.

### Alternatives considered
- Provider durations (opaque, not adjustable).
- Naismith's rule (simpler, but handles descents less realistically).
- Fixed walking speed (ignores terrain).

### Consequences
- Transparent, testable, and adjustable algorithm owned by the team.
- Requires elevation data and smoothing to avoid noisy slopes.
- Results remain estimates and are labeled as such.

---

## ADR-005: Use Open-Meteo 15-minute forecasts as the primary weather source
- **Status:** Accepted
- **Date:** 2026-09-15

### Context
The ±15-minute window needs sub-hourly forecasts. NWS forecasts are hourly.

### Decision
Use Open-Meteo `minutely_15` data (NOAA HRRR in North America) as the primary source. Use NWS hourly forecasts as a fallback and NWS for official alerts.

### Alternatives considered
- NWS only (hourly resolution).
- Commercial minute-level APIs (paid).

### Consequences
- Native 15-minute data is limited to roughly 48 hours; later trips are labeled as interpolated.
- Free use is limited to non-commercial projects and 10,000 calls/day; caching is required.
- No uptime guarantee, so the fallback is necessary.

---

## ADR-006: Report the worst slot in a three-slot window
- **Status:** Accepted
- **Date:** 2026-09-15

### Context
The instructor asked for the worst weather from 15 minutes before to 15 minutes after arrival.

### Decision
Round the ETA to the nearest 15-minute slot and evaluate that slot plus the slots 15 minutes before and after. Report the highest severity; break ties by precipitation, then wind gust. Missing data is "Unknown," never "Clear."

### Consequences
- Simple, explainable, and easy to test.
- Rounding means the effective window can be up to 7.5 minutes off-center; acceptable given forecast uncertainty.

---

## ADR-007: Plan trips on request with shared caching
- **Status:** Accepted
- **Date:** 2026-09-15

### Context
Routes are user-specific, so pre-ingesting data for all possible routes is impossible. Forecasts, however, are shared by nearby locations.

### Decision
Run the planning pipeline synchronously per request. Cache forecasts by ~2 km grid cells for 60 minutes. Sync NWS alerts in the background.

### Consequences
- Low API usage per trip and fast repeat plans.
- First plans in a new area are slower; NFR-1 sets a 5-second target.

---

## ADR-008: Technology stack
- **Status:** Accepted
- **Date:** 2026-09-15

### Decision
React + TypeScript, FastAPI (Python), PostgreSQL + PostGIS, APScheduler worker, Docker Compose, GitHub Actions.

### Rationale
- Python has strong geospatial and scientific libraries (Shapely, pyproj, gpxpy).
- FastAPI generates OpenAPI docs, which drive a typed frontend client.
- PostGIS handles alert-area intersection and spatial indexing.

### Consequences
- Team members need basic Python, TypeScript, SQL, and Docker skills.

---

## ADR-009: Detect forecast staleness from within-hour variance, not null values
- **Status:** Accepted
- **Date:** 2026-09-18

### Context
ADR-005 and §4.4 assumed the native 15-minute HRRR horizon (~48 h) could be detected because values
go null past it. Spike: requested `precipitation`, `weather_code`, `wind_gusts_10m`, `temperature_2m`
at `minutely_15` for a Colorado coordinate (39.19, -106.82), out to 7 days (`forecast_days=7`).

Findings:
- No null values anywhere in 288–672 returned slots, at 3 or 7 days out. The horizon isn't a hard
  cliff into nulls; Open-Meteo keeps returning numbers, just less time-differentiated ones.
- Sub-hourly variation is real and sometimes meaningful: in the first 48 hours the run caught a
  genuine short-lived precipitation blip (0.1 mm, weather code 51 "light drizzle") at one 15-minute
  slot with 0.0 mm and clear codes immediately before and after — exactly the kind of thing an
  hourly-only check would miss, which is the whole premise of this project.
- Wind gust varied within the hour in 70/72 hours in the 3-day run; weather code varied within the
  hour in 26/72. Neither variable settles into a clean, sustained flat-per-hour pattern at a
  consistent hour count across repeated queries, so a fixed "48 hours" cutoff would be a guess, not a
  measurement.

### Decision
Don't try to detect `NATIVE_15` vs `INTERPOLATED` from null-ness. Instead, treat the forecast as
`NATIVE_15` within a conservative fixed horizon (48 h, matching HRRR's documented range) and
`INTERPOLATED` beyond it, same label outcome as originally planned, just justified by the model's
documented horizon instead of an empirical null check that doesn't exist. Revisit if this becomes
load-bearing for something more precise than a UI label.

### Consequences
- One item off `docs/data-sources.md` §5's spike checklist without adding a detection mechanism that
  doesn't work.
- Confirms the core premise (short-lived weather is visible at 15-minute resolution and invisible at
  hourly resolution) with a real example, which is worth keeping as a concrete interview answer to
  "why does this project need 15-minute data at all."

---

## ADR-010: Hiking is the flagship mode for the one-week build; trail confirmed by spike
- **Status:** Accepted
- **Date:** 2026-09-19

### Context
ADR-002 made driving primary because the instructor doubted API hiking-time estimates — a reasonable
default when no one had checked. Pat's actual interest is hiking, and Tobler's function is the richer
thing to explain in an interview, so the real question was just: does OpenStreetMap, via ORS
`foot-hiking`, cover a trail Pat would actually want to demo?

Spike: Pat named the Uncompahgre River Trail (aka Montrose Riverway Trail), starting at the North
Trailhead near 1631 N Townsend Ave, Montrose, CO — a real local trail he can walk himself to sanity
check the output. Geocoded the trailhead (ORS geocode fell back to a street match, not a POI — trail
names generally aren't in the geocoder index, addresses are close enough) and requested a
`foot-hiking` route with `elevation=true` to a point ~2 km south at Riverbottom Park.

Result: HTTP 200, a real routed path (not a straight line) following actual streets and riverside
path, 3.05 km, 3D coordinates with elevation 1766–1783 m, ascent 29.3 m / descent 20.3 m. OSM has
this trail mapped and ORS routes it correctly.

### Decision
Build hiking as the flagship mode. Driving stays in `docs/design.md` as specified-but-not-built for
this week, same status as the other cut features — not abandoned, just not this week's slice.

### Consequences
- The full 7.1-mile trail (per Montrose Recreation District) gives roughly 8–9 checkpoints at a
  15-minute interval and average pace — a good-sized demo route, not so long it's unwieldy.
- Terrain on this particular trail is gentle (well under 1% average grade) — good for confirming nothing
  breaks on flat ground, but it won't show off Tobler's function's steep-slope behavior. Worth
  keeping a second, steeper trail in mind if the demo wants a more dramatic severity example.
- Confirms A-5 (`docs/requirements.md`) for at least this one trail; not a guarantee for every trail.

---

## ADR-011: Keep Docker and PostgreSQL in the one-week build
- **Status:** Accepted
- **Date:** 2026-09-19

### Context
The initial one-week scope-cut (this session, before this ADR) proposed dropping Docker and the
database entirely — no persistence needed yet, in-memory cache, run with `uvicorn`/`npm run dev`
directly. Pat corrected this: the course requires a database and Docker regardless of project size.

### Decision
Keep plain PostgreSQL (no PostGIS — nothing in this week's slice needs a spatial extension; alert-
area matching was PostGIS's one job here, and alerts are themselves cut, see `AGENTS.md`). Docker
Compose runs `db` and `api`; the frontend runs locally via `npm run dev` for fast reload and gets
containerized later if time allows. Backend uses SQLAlchemy models and Alembic migrations against a
small schema: trips, checkpoints, checkpoint weather, forecast cache — no users/accounts table, since
auth is cut.

### Consequences
- One more moving part to stand up in week one (a running Postgres container, a first migration)
  before any planning logic can be demoed end-to-end with persistence.
- Real migration history is itself a small, legitimate interview topic ("here's my first migration
  and why the schema looks like this"), so this isn't pure overhead.

---

## ADR-012: Second trail spike — Blue Lakes Trail confirms steep terrain routes too
- **Status:** Accepted
- **Date:** 2026-09-19

### Context
ADR-010's test trail (Montrose Riverway) is nearly flat — good for confirming the pipeline doesn't
break on gentle terrain, but it doesn't exercise Tobler's function's slope sensitivity. Pat named a
second trail to test: Blue Lakes Trail (#201) near Ridgway, CO, in the Mount Sneffels Wilderness — a
genuine alpine trail with real elevation gain.

The trailhead name itself didn't geocode (same pattern as ADR-010 — trail names generally aren't in
ORS's POI index), so the trailhead coordinate came from a web search (38.036, -107.807). A guessed
point 3 miles south (to approximate Lower Blue Lake, whose exact coordinates weren't published)
missed the routable network entirely — HTTP 404, "no routable point within 350m." Straight-line
offsets don't reliably land on winding mountain trails. Switched to ORS's `round_trip` option (start
point + target loop length, no destination coordinate needed) to test the local trail network without
guessing a second point.

Result: HTTP 200, a 14.8 km loop starting on "Blue Lakes Trailhead Road," elevation range 2867–3309 m
(a 442 m / ~1450 ft spread), 725 m of ascent and descent. Real alpine terrain, well within OSM's
mapped network.

### Decision
No decision change from ADR-010 — this confirms the same conclusion (hiking is viable, OSM coverage
is adequate for at least these two real trails) with a second, harder data point. Noting the
technique for next time: when a destination coordinate isn't known precisely, use `round_trip`
instead of guessing an endpoint offset.

### Consequences
- We now have one flat demo trail and one steep one; worth using Blue Lakes (or a segment of it) for
  the actual demo if we want severity/pace differences to be visible, and Montrose Riverway as the
  "boring case that still works" example.
- `round_trip` is a genuinely useful ORS feature to know about for any future case where only a
  start point and a rough distance are known.

---

## Pending decisions (to resolve during the feasibility spike)
- Open-Meteo batch size per request.
- ~~Whether HRRR-specific requests reveal the native horizon via null values.~~ Resolved: ADR-009 —
  they don't; horizon is a documented constant, not a detectable one.
- Which 15-minute variables are native. (Precipitation, weather_code, wind_gusts_10m, temperature_2m
  all vary at 15-minute resolution within the horizon per ADR-009's spike; `visibility` and
  `lightning_potential` not yet checked.)
- Lightning potential threshold.
- ~~Map tile provider.~~ Resolved: Leaflet + OSM raster, confirmed with Pat 2026-09-19.
- Email delivery provider. (Out of scope for the one-week build; notifications are cut, see
  `AGENTS.md`.)
