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

## ADR-013: Single-leg hiking trips only; no drive-to-trailhead chaining this week
- **Status:** Superseded by ADR-015
- **Date:** 2026-09-19

### Context
Pat raised a real scenario he thinks the instructor may have in mind: drive from A to B (trailhead),
hike B to C and back to B, drive B to A home. That's a genuine, common real-world hiking day, and a
fair reading of why the instructor cares about weather-along-a-route at all — the whole day is
exposed, not just the hike.

Building it literally — one trip spanning drive/hike/hike/drive legs — is a bigger feature than
anything currently specified: a trip becomes an ordered list of legs, each with its own mode, each
needing its own checkpoint generation and window evaluation, stitched into one combined result. It
also reintroduces driving mode, which ADR-010 just cut for the week.

### Decision
Keep trips single-leg. The hiking trip we build starts and ends at the trailhead — which already
covers the actual hike, the part of the day with the most weather and timing uncertainty over hours
in exposed terrain. The drive to get there is short, its forecast is comparatively stable, and it's
reasonably left to whatever the driver normally checks before leaving. FR-15 (out-and-back) is
promoted from cut to **built** this week specifically because it's the part of Pat's scenario that
*is* in scope — hike out to a point, hike back — and it's cheap (§4.2: append the reversed geometry).

The full chained scenario goes in `docs/requirements.md` §1.4's Future candidates, not silently
dropped. `TravelTimeModel` stays a plain Tobler module, not an interface, per `AGENTS.md`'s rule
against building an interface for an implementation that doesn't exist yet — if driving and leg-
chaining get built later, the interface gets extracted then.

### Consequences
- If asked directly about the drive-to-trailhead piece, the honest answer is "scoped out on purpose,
  here's why, and here's how the design would extend" (an ordered list of legs reusing the same
  checkpoint/window/severity pipeline per leg) — a design-thinking answer, not a gap.
- Out-and-back needs to land in chunk 2 or 3 (route/travel-time), not bolted on later.

---

## ADR-014: No exhaustive trail-coverage check; rely on two spikes plus graceful failure
- **Status:** Accepted
- **Date:** 2026-09-19

### Context
Pat asked whether to verify OSM/ORS coverage across "most" Colorado trails before committing to
hiking. There's no bounded way to check that — no authoritative list of "all Colorado trails" to
test against, and a large batch of exploratory ORS calls spends both time and a chunk of the daily
quota checking something without a clear pass/fail line.

### Decision
Don't attempt broad coverage verification. Rely on the two spikes already done (ADR-010, ADR-012:
one flat trail, one steep alpine trail, both real OSM data) plus the fact that we control which
trail(s) get demoed — the interview is "walk through code that works," not "type in an arbitrary
trail live." The actual robustness need is graceful failure when a route genuinely isn't found (the
`docs/design.md` §3 failure policy already specifies this: return an error, no partial results), not
pre-validated coverage. Build that error path as part of the ORS adapter chunk instead of spending
time on more spot checks.

### Consequences
- Two named, pre-verified demo trails (Montrose Riverway, Blue Lakes) are the ones to actually use
  for any walkthrough or recording.
- If a random trail fails during a live demo, the failure needs to look intentional (a clear
  `ROUTE_NOT_FOUND` message per `docs/design.md` §7.5), not like a crash — that's the real mitigation,
  and it was already specified, just needs to actually get built and tested.

---

## ADR-015: Build driving alongside hiking; supersedes ADR-013
- **Status:** Accepted; its `TravelTimeModel` paragraph is superseded by ADR-023
- **Date:** 2026-09-19

### Context
Pat corrected ADR-013: the professor will assign an arbitrary Colorado trail live, and the real
scenario needs the drive to the trailhead planned too, not just the hike. Driving is not optional
scope — it's required.

### Decision
Build both modes this week. FR-3 (mode choice), FR-8, FR-9 (driving route and duration) move from
cut to built. Driving needs a `DrivingTimeModel`: distribute each ORS step's `duration` across its
geometry segments proportionally by length (design.md §4.1) — no elevation needed, and the Montrose
spike already confirmed ORS returns `steps` with `distance`/`duration`/`way_points` in the shape that
needs. With two real implementations now (Tobler, driving), `TravelTimeModel` as an interface is
justified per `AGENTS.md`'s own rule, not speculative — it wasn't when ADR-013 said to skip it.

Still open, not decided here: whether a drive and a hike are planned as two **separate** trips (mode
toggle, cheap, matches `docs/design.md` as written) or **chained** into one trip with a combined
timeline (new ordered-legs data model). Asked Pat directly rather than picking.

### Consequences
- `docs/requirements.md` §1.4a: FR-3, FR-8, FR-9 move to Built.
- Since the professor is expected to test an arbitrary live trail lookup, `ROUTE_NOT_FOUND` handling
  and the map-click fallback (FR-2, for when the geocoder can't find a trail by name) are load-bearing
  for the actual demo now, not a defensive nice-to-have — ADR-014's decision doesn't change, but the
  reason it matters got more concrete.

---

## ADR-016: Correction to ADR-010's trailhead coordinates
- **Status:** Superseded by ADR-017
- **Date:** 2026-09-21

### Context
Pat, who lives in Montrose, recognized the demo trail on the live map didn't match the real Montrose
Riverway Trail North Trailhead he knows locally — the route was following North Townsend Ave/US 550
south of downtown, not the actual trail. He located the real trailhead on Google Maps, north of
downtown near US 50.

ADR-010 geocoded "1631 N Townsend Ave" through ORS's own geocoder, which fell back to a street-level
match (not address-level) at (38.483141, -107.882607) — confirmed real and routable at the time, but
never actually the trailhead. Cross-checked the same address against OpenStreetMap's Nominatim
geocoder, which resolves it to (38.4936, -107.8939), about 1.5 km north-northwest. Routing from that
corrected point immediately returns "Head southeast on North Townsend Avenue, **US 50**" — matching
Pat's screenshot exactly (the wrong point was near US *550*, a different road).

### Decision
The real trailhead is (38.4936, -107.8939). Confirmed routable (foot-hiking, real elevation, ORS
`round_trip`) and paired with the existing Riverbottom Park destination: 4.3 km, in range for a demo.
Not yet changed in the frontend's default coordinates — Pat is deciding whether to switch now or
alongside other polish.

### Consequences
- ORS's Pelias geocoder is demonstrably less reliable for exact street addresses than OSM's own
  Nominatim in this area; worth cross-checking geocoded points against a second source before trusting
  them as "the" location for anything address-specific, not just routable-at-all.
- The original demo trail (old coordinates) is still a real, walkable route — just not signed as this
  particular trail. Not a bug in any code; a wrong assumption about a specific data point.

---

## ADR-017: Second correction — the real trailhead is on Tributary Street, not the highway
- **Status:** Accepted
- **Date:** 2026-09-21

### Context
ADR-016's fix (an address-level geocode of "1631 N Townsend Ave") was an improvement — it moved off
the wrong road — but still wasn't right. Pat's screenshots showed the real trailhead pin sitting on
Tributary Street itself, by the river parking area, not out on the highway a block away. Address
geocoding gets you *a* point associated with an address; it doesn't know where a specific trailhead
parking area actually is relative to that address.

Geocoded "Tributary Street, Montrose, CO" directly via Nominatim (two segments returned; used the one
tagged `highway=service`, i.e. an actual parking/access road, at 38.4884127, -107.8953666), and
cross-checked against a nearby named landmark visible in Pat's screenshot ("Trattoria Di Sofia",
38.4880477, -107.8947198) — both cluster in the same spot, consistent with each other.

Tested it two ways before trusting it: a `round_trip` from the point starts "Head east on Tributary
Street" (matches the screenshot exactly), and a real route to Riverbottom Park is a long chain of
*unnamed* turns (`name: "-"` on nearly every step) — the signature of an actual unnamed trail path,
not named city streets. The previous (ADR-016) route stayed on named streets almost the whole way.
That contrast, not just the starting point matching, is what makes this one trustworthy.

### Decision
Trailhead is (38.4884127, -107.8953666). `frontend/src/App.tsx`'s `DEFAULT_ORIGIN` updated to match.
Distance to Riverbottom Park: 3.76 km, back in the original demo's size range.

### Consequences
- Two corrections to the same data point in one session is a real lesson, not just noise: geocoding
  an *address* answers "where is this address," not "where does this specific trail actually start."
  For a named trailhead, the reliable signal was the *shape of the route* (named streets vs. an
  unnamed path) plus a local human confirming it against what's really there — not a geocoder result
  on its own, however precise-looking the coordinates are.
- ADR-016 is superseded, not deleted — its own reasoning was sound given what was checked at the time;
  it just wasn't checked enough.

---

## ADR-018: Backcountry trailhead, not an in-town trail, is the default; validated across 4 real trails
- **Status:** Accepted
- **Date:** 2026-09-21

### Context
ADR-017's Montrose fix was geographically correct but routes imperfectly: the real trail runs parallel
to streets for a stretch, and ORS's `foot-hiking` profile doesn't strongly prefer it over the road
network there — a real limitation of a free, general-purpose routing engine on an in-town, street-
adjacent trail, not a bug in this app. Pat asked to (a) default to real backcountry trails instead,
keeping the in-town case as a documented, disclaimed possibility rather than the default, and (b)
confirm this actually generalizes beyond one lucky trail.

Method, learned from the Montrose debugging: don't trust a geocoded guess. Query OSM's Overpass API
directly for real, named trail geometry, pick origin/destination points taken *from that geometry*
(not estimated), then confirm with ORS that the resulting route stays on the named trail.

Tested four real, named Colorado trails this way, in four different regions:

| Trail | Distance | Ascent | Route instructions |
|---|---|---|---|
| Blue Lakes Trail #201 (Sneffels Wilderness) | 3.88 km | 431 m | 100% "Blue Lakes Trail #201" |
| Hanging Lake Trail (Glenwood Canyon) | 1.44 km | 309 m | 100% "Hanging Lake Trail" |
| Maroon Lake → West Maroon Trail (Aspen) | 2.81 km | 221 m | 100% named trail segments (Maroon Lake Trail, Scenic Loop Trail, Maroon-Snowmass Trail, West Maroon Trail — real trail junctions, zero streets) |
| Chautauqua → Royal Arch Trail (Boulder) | 0.48 km | 69 m | 100% "Bluebell Road Trail" / "Royal Arch Trail" |

Every instruction on every one of these names an actual trail — never a street. Direct contrast with
ADR-017's Montrose route, which spent real distance on North Grand Avenue, North Maple Avenue, and
Riverbottom Drive.

### Decision
`frontend/src/App.tsx`'s default trip is now Blue Lakes Trail #201 (trailhead to a point ~1/3 of the
way toward the lakes), `out_and_back` defaulting to on. In-town trails like Montrose Riverway remain
fully supported and real — the app doesn't restrict what a user can enter — but aren't the one-click
default, since ORS's routing quality for them is genuinely inconsistent through no fault of the app.

### Consequences
- The hiking pipeline is now validated end-to-end (real route, real elevation, real checkpoints) on
  five real Colorado trails total across this project (Montrose Riverway, Blue Lakes, Hanging Lake,
  Maroon Bells, Chautauqua) — good evidence this generalizes, not a single lucky case.
- If an in-town or street-adjacent trail is ever demoed live, the honest caveat is: real, legal,
  possibly not the most direct/scenic path a local would take — worth saying once if it comes up,
  not hidden.

---

## ADR-019: Default hike extended to the real Lower Blue Lake
- **Status:** Accepted
- **Date:** 2026-09-21

### Context
ADR-018's default stopped about a third of the way in, short of an actual destination, so Pat asked to
extend it to Lower Blue Lake itself for a more complete demo. The single OSM way for "Blue Lakes Trail
#201" runs well past Lower Blue Lake (routing to its literal endpoint reaches 3731m / 7.65 km one way
— past Lower Blue Lake's published ~10,980 ft, likely near the upper lakes or the pass), so the actual
endpoint of the OSM way isn't the same as "the lake."

Found the real point by looking at the route's own elevation profile rather than guessing further
along the way: a lake sits in a flat basin, so it shows up as a plateau in elevation, not a point on a
slope. Found one at ~3360 m starting around 4.9 km in — close to Lower Blue Lake's published elevation
(~10,980 ft ≈ 3347 m). Routed to a point in the middle of that plateau: 3.09 miles, matching the
commonly-cited "roughly 3 miles to Lower Blue Lake" closely, still 100% on "Blue Lakes Trail #201."

### Decision
`DEFAULT_DESTINATION` is (38.002885, -107.816312) — 4.98 km / 527.8 m ascent one-way from the
trailhead, ~10 km / ~1hr40min round trip with `out_and_back` on.

### Consequences
- Distance and elevation are close matches to independently published figures for Lower Blue Lake, not
  just "a point on the right trail" — good grounds to actually call this the lake in a demo, not just
  a nearby stand-in.
- Confirms the general lesson again: when a specific real destination matters (not just "somewhere on
  the trail"), checking the *shape* of the data (an elevation plateau, a distance match) beats trusting
  a single coordinate at face value, the same pattern as ADR-016 through ADR-018.

---

## ADR-020: Final nudge — closest the real trail gets to Lower Blue Lake's mapped shoreline
- **Status:** Accepted
- **Date:** 2026-09-21

### Context
Pat's screenshot after ADR-019 showed the destination sitting right where the trail crosses the
outlet river, just short of the lake itself — asked for one more nudge to actually reach it. Rather
than guess a slightly different point, queried OSM directly for the real "Lower Blue Lake" water
polygon (`natural=water`, 86-point shoreline) and checked every point on the actual route geometry
against every point on that shoreline — not just the nearest single landmark, the full lake outline.

Closest approach found: 99 m, at one specific route point. The trail does not come closer than that
anywhere nearby — it crosses the river and continues along the far side without hugging the shore.
That's a property of the real, mapped trail, not a search that stopped early.

### Decision
`DEFAULT_DESTINATION` is (38.002891, -107.815990) — 3.11 mi one-way, same elevation profile as
ADR-019, still 100% on "Blue Lakes Trail #201." This is presented as "Lower Blue Lake" honestly: as
close as the real trail gets, not literally standing at the water's edge.

### Consequences
- Demonstrates the same verification pattern one more time, now checked against a real polygon instead
  of an inferred landmark — the strongest version of this check used across ADR-016 through ADR-020.
- If asked in an interview "does it reach the lake exactly," the honest answer is "within 99 meters,
  which is where the real trail actually stops hugging the shore" — a better answer than either a false
  "yes, exactly" or leaving the discrepancy unexplained.

---

## ADR-021: Trail catalog is a small curated, DB-seeded set of real trails — not live search
- **Status:** Accepted
- **Date:** 2026-09-21

### Context
Per the professor's "make it more IMDb-like" instruction (loose, not a literal spec — see NOTES.md's
2026-09-20/21 entries), Pat scoped this down to trail search + a simple rating + favorites, with auth
(chunks 9a–9c, the immediately preceding work) providing the `user_id` needed to attach
ratings/favorites to a real account.

The open architectural question: does "search for trails" mean live discovery against an external
source (query OSM's Overpass API at request time, the same technique already proven and reused
repeatedly this project for ADR-018/019/020's trail validation), or a small, pre-populated catalog the
app itself owns?

Arguments for live search: matches "any trail, anywhere" more completely; no seeding work.
Arguments for a curated catalog: this app already fully supports planning a trip to *any* arbitrary
point via free-form lat/lon entry or a map click (FR-2) — that already covers "an arbitrary trail the
professor assigns live," which was the whole reason driving+hiking both got built (ADR-015). The new
ask here is specifically the browse/rate/favorite *experience*, not trail discovery — those only make
sense against a stable, identified set of trails a rating or favorite can attach to. Live search would
also add a new runtime provider dependency (quota, retry, failure handling — the same ceremony every
other provider in this app already carries) for a feature that doesn't need to be exhaustive.

### Decision
Seed a small `trails` table with real, already-validated trails from this project's own history —
Blue Lakes Trail #201 (exact coordinates known, ADR-018/019/020), plus Montrose Riverway, Hanging
Lake, Maroon Lake→West Maroon, and Chautauqua→Royal Arch (named and distance/ascent-confirmed via
Overpass in ADR-018, but exact seed coordinates need re-querying — not saved anywhere durable from
that session's spike). No live external search at request time. Arbitrary trail entry via lat/lon or
map click remains fully supported and unaffected — this catalog is additive, not a replacement.

Two related choices Pat made the same session, while scoping this:
- **Ratings are 1–5 stars**, not thumbs up/down — closer to the actual IMDb reference, gives a real
  average to show per trail. Enforced as one rating per `(trail_id, user_id)`, upsert on re-rating —
  average computed on read, not denormalized (the dataset is tiny; nothing here needs a cached
  column and the sync-bug risk that comes with one).
- **No difficulty field for now** — wasn't part of the original ask, and a defensible difficulty
  rating per trail would need real research, not a guess. `elevation_gain_m` (already in the schema)
  is a reasonable rough proxy without inventing a new subjective field.

New schema (not yet built — this ADR records the scoping decision, see requirements.md §3.11,
design.md §6/§7.6 for the full spec): `trails` (id, name, region, trailhead/destination lat-lon,
distance_m, elevation_gain_m), `trail_ratings` (trail_id, user_id, stars, unique per pair),
`trail_favorites` (user_id, trail_id).

### Consequences
- No new provider adapter, no new quota/retry/failure-handling surface — the catalog endpoints are
  plain reads/writes against our own DB, reusing `get_current_user`/`require_csrf` from chunks 9a–9c
  as-is.
- Seeding is a one-time, human-supervised step (re-run the same Overpass technique from ADR-018 for
  the four trails whose exact coordinates weren't saved), not application code — if the catalog needs
  to grow later, that's more seeding, not a new feature.
- The catalog is deliberately not exhaustive. If asked in an interview why search doesn't find an
  arbitrary trail, the honest answer is: the free-form planner already handles any point on Earth: the
  catalog is specifically for the browse/rate/favorite experience layered on top, not trail discovery.

---

## ADR-022: Concurrent-request database races are a known, accepted gap — not fixed
- **Status:** Accepted
- **Date:** 2026-09-21

### Context
A read-only external audit (Codex) found that four write paths — `forecast_service`'s cache store,
trail rating, trail favoriting, and account registration — all do check-then-insert without any
protection against two overlapping requests both observing "doesn't exist yet" and both trying to
insert, one of them failing with an uncaught `IntegrityError` instead of the intended graceful
behavior (an upsert, or "already exists" as a normal outcome).

This is real, not a false positive — the pattern is present at all four sites, and a genuinely
concurrent pair of requests for the same key would trigger it. The fix is real too: either Postgres
`ON CONFLICT` handling or catching `IntegrityError` explicitly, at four separate call sites.

### Decision
Not fixed, for now. This is a solo course project with one real user at a time; the realistic way to
actually trigger this is a fast double-click on a button (a UI-level problem, arguably better solved
by disabling the button while a request is in flight, which several of these call sites already do —
`trails.py`'s favorite/rating buttons set `busyTrailId` during a request) rather than genuine
concurrent traffic from multiple users. Pat's call, made explicitly rather than left to silently
happen: "leave it for now... flag it so we come to it eventually."

### Consequences
- If this ever becomes a real problem (e.g. the app gets a second real concurrent user, or automated
  load testing), the fix is well-understood and scoped: `ON CONFLICT DO NOTHING`/`DO UPDATE` at the
  SQL level is the more robust fix (works regardless of what triggered the race), catching
  `IntegrityError` per call site is the more surgical one.
- This is a K4 in the field guide's sense — a chosen, named falsehood ("requests to the same key don't
  overlap"), not an unexamined one. Worth naming plainly if asked in an interview: real gap, real fix
  understood, deliberately not spent on for a project with one user at a time.

---

## ADR-023: No `TravelTimeModel` interface; plain mode dispatch in the planner
- **Status:** Accepted — supersedes ADR-015's `TravelTimeModel` paragraph only (the rest of ADR-015 stands)
- **Date:** 2026-09-20 (decided in chunk 7a; recorded as an ADR 2026-09-30)

### Context
ADR-015 said that, with driving and hiking both built, a `TravelTimeModel` interface was justified by
`AGENTS.md`'s two-real-implementations rule. When the planner was actually written (chunk 7a), the two
real functions were compared side by side: `driving.cumulative_times(geometry, steps)` and
`tobler.cumulative_times(geometry, pace)`. Their second arguments differ in meaning, not just in name.

### Decision
No interface. `trip_planner.plan()` branches on `mode` and calls the matching function. Both return
the same shape (elapsed seconds at each route point), which is all checkpoint generation needs.

### Alternatives considered
- A shared interface taking `(geometry, options)`: each implementation would ignore the option it
  doesn't use, which hides the real difference rather than clarifying it.

### Consequences
- `docs/design.md` §2 still shows `TravelTimeModel` as a Strategy for the full design; the running
  build uses the plain dispatch. If a third model with a matching input shape appears, revisit.
- Reasoning: [NOTES.md](../NOTES.md#planning-mode-dispatch); current explanation:
  [CODE_NOTES.md](../CODE_NOTES.md#trip-planning-order).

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
