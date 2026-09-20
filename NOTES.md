# Notes

A running, informal log of discoveries, gotchas, and small in-the-moment choices — kept
contemporaneously, as they happen, rather than reconstructed later. This is not `docs/decisions.md`:

| | `docs/decisions.md` | `NOTES.md` (this file) |
|---|---|---|
| What goes here | Load-bearing engineering decisions, with alternatives considered | Everything else worth remembering |
| Format | ADR template, formal | Dated bullets, informal |
| Edited after the fact? | No — new ADR supersedes an old one | Yes, it's a journal |

If something here turns out to matter for *why the system is built the way it is*, it graduates to
an ADR. Most of it won't, and that's fine — it's here so it doesn't have to be re-discovered later,
and it doubles as raw material for interview prep (Pat can be asked "what surprised you during this
build," and the honest answer is probably in here).

---

## 2026-09-18

- Repo reorg: the six spec docs were flat at root but every cross-link in `README.md`/`HANDOFF.md`
  already pointed at `docs/...`. Moving them into `docs/` fixed every link with zero edits — the
  bug was already there, just latent because nobody had clicked through.
- `route-weather-planner.zip` turned out to be byte-identical (diffed, confirmed) to the docs already
  at root, just in the intended folder layout. Used it as the reference for where things should live,
  then deleted it — no information lost.
- Open-Meteo spike: no key needed, hit `minutely_15` directly for a Colorado coordinate. Caught a
  real 0.1mm precipitation blip at one 15-minute slot with dry/clear readings immediately before and
  after — the exact scenario this whole project exists to catch. Also found no null values out to 7
  days, which broke the original plan to detect the native-vs-interpolated horizon via nulls (see
  ADR-009).

## 2026-09-19

- Pat's `.env` had `ors_key = <value>` — lowercase, spaces around `=`. Breaks plain `bash source`
  (which parses it as a command invocation, not an assignment) even though some parsers tolerate the
  spaces. Normalized to `ORS_API_KEY=<value>` in place; never printed the actual key value anywhere,
  just checked variable names with `cut -d'=' -f1 .env`.
- ORS's geocoder (Pelias/whosonfirst) doesn't index trail or park names — "Montrose Riverway Trail
  North Trailhead" and "Blue Lakes Trailhead" both fell back to city/street matches instead of a real
  POI hit. Addresses work fine. This is exactly why FR-2 (set point by clicking the map) is worth
  keeping in this week's build — it's the real fallback for "the geocoder doesn't know this place."
- Discovered ORS's `round_trip` directions option (start point + target loop distance, no destination
  coordinate required) after a guessed destination coordinate for Blue Lakes Trail missed the
  routable network by more than 350m. Straight-line distance/bearing guesses don't reliably land on
  winding mountain trails — `round_trip` sidesteps needing a real endpoint at all. Worth remembering
  for any future "I know roughly where, not exactly where" routing need.
- Open-Meteo returns metric by default (`wind_gusts_10m` came back in km/h in the raw response) but
  `docs/design.md` §5.2's severity thresholds are all written in mph/°F/inches. Not a new decision —
  the design already says convert once at the boundary, keep everything internal in SI — just an
  easy trap to fall into mid-chunk and mistake for a severity-logic bug when it's actually a units bug.
- Tried to clean up an old, unrelated `seismic-*`/`full-stack-*` Docker project on Pat's machine
  (three containers, one bound to port 5432 which would've collided with this project's `db` service
  anyway). The harness blocked the deletion even with Pat's go-ahead in chat — container removal
  needs Pat to run it himself or grant a standing permission rule, conversational consent isn't
  enough. Pat ran it himself; no lasting issue, just a thing to expect again for any future
  irreversible action.
- Scope correction: driving is required, not just hiking — the professor assigns an arbitrary
  Colorado trail live, and the realistic scenario includes the drive there. ADR-013 (hiking-only)
  superseded by ADR-015 (both modes). Good reminder that a scope call made from a guess about intent
  should get checked against the actual person before it hardens into three ADRs of reasoning.
- ADR-015's open question resolved: Pat wants the drive and the hike planned as two separate trips
  (not chained). The "one combined timeline summary" he also wants doesn't need a schema change —
  the drive's arrival becomes the hike's departure time, so both trips' checkpoints already line up
  chronologically; the frontend just concatenates two already-fetched trip results and takes the max
  severity. No `linked_trip_id` column, no new FR, no new ADR — this is display composition, not a
  data model question.
- No `pip` on this machine at all (not even `python3 -m pip`), and `python3 -m venv` fails too
  (needs `python3.12-venv`, needs sudo, no passwordless sudo here). Built and tested everything
  inside Docker instead of a local venv — works fine, just means the fast local-iteration loop isn't
  available unless Pat runs the apt install himself.
- `alembic` and `pytest` invoked as bare console-script commands don't add the working directory to
  Python's import path; `from app...` imports then fail with `ModuleNotFoundError`. `python -m alembic`
  / `python -m pytest` fixes it (the `-m` flag is what adds cwd to `sys.path`). Hit this for real on
  the first migration run — see `CLAUDE.md`'s Running It section, now corrected.
- Docker Desktop hung mid-session (buildx driver errors, then port-forwarding timeouts, then wouldn't
  start at all) and needed a Task Manager kill + relaunch, which triggered an auto-update that fixed
  it. Total detour: a while. Nothing about our code caused it or was lost — everything was already
  written and saved before Docker even entered the picture. Lesson for future sessions: if Docker
  starts throwing daemon-connection errors on a command that worked moments before, it's the
  environment, not the compose file — stop retrying the same command and check `docker info` /
  suggest a Desktop restart instead of iterating.

## 2026-09-19 (cont'd) — chunk 2, ORS adapter

- `httpx.Response(200, ...)` built by hand (as in a test mock) has no `request` attached, and calling
  `.raise_for_status()` on it raises `RuntimeError` regardless of status code — even on a real 200.
  Fixed by checking `response.status_code >= 400` explicitly in `app/providers/ors.py` instead of
  relying on `raise_for_status()`. Also just more self-contained: doesn't depend on httpx's internal
  bookkeeping to know whether a response was an error.
- requirements.txt is now pinned to exact versions (professor wants pins) — verified by rebuilding
  the image after pinning, not just asserting it.

## 2026-09-19 (cont'd) — chunk 3, Tobler

- Real bug, not a test artifact: the 5-point centered elevation-smoothing window, applied to a
  2-point synthetic test route, averaged *both* points together (window covers the whole route when
  the route is shorter than the window), silently erasing the elevation difference between them.
  `test_fr11_gentle_downhill_is_faster_than_flat` caught it — downhill and flat came out numerically
  identical. Fixed by skipping smoothing entirely when the route has fewer points than the window
  (`app/planning/travel_time/tobler.py::_smooth_elevations`). The real Montrose fixture (132 points)
  was never affected — this only bites short routes, which is exactly why a synthetic 2-point test
  caught it and the real-route test didn't.
- Real Montrose Riverway segment (3.05 km, ADR-010) computes to 36.8 minutes at average pace — lines
  up with the ~5 km/h flat-ground baseline, as expected for that trail's gentle terrain.

## 2026-09-19 (cont'd) — chunk 3b, driving

- Corrected something I said last chunk: I'd planned to introduce the `TravelTimeModel` interface
  now that both Tobler and a driving model exist. On reflection that's still premature — nothing
  calls either one polymorphically yet, that only happens at the `/api/plan` endpoint (chunk 7).
  Building the interface now, before a real caller needs it, is exactly the speculative structure
  `AGENTS.md` says not to build. Deferred to chunk 7 for real this time.
- What *was* worth extracting now: `haversine_km`, needed by both Tobler and driving. Moved to
  `app/planning/geo.py`. Real "second usage appears, now extract" moment, not a guess.
- All 4 driving tests passed on the first run — no bugs caught this time. Simpler algorithm
  (proportional distribution, no smoothing/clamping/exponentials) and edge cases were reasoned
  through up front rather than discovered by a failing test.

## 2026-09-20 — new session, chunk 4 (checkpoints)

- Found `CLAUDE.md`'s Status/Stack sections were stale — still said "no domain logic yet" and
  claimed a `TravelTimeModel` interface existed, neither true after chunks 2/3/3b. I'd been updating
  NOTES.md and memory every chunk but forgot the one file whose whole job is staying current.
  Corrected at the start of this session, before writing any new code. Lesson: treat CLAUDE.md's
  Status section as part of "done" for a chunk, not a separate cleanup task to remember later.
- Chunk 4 (checkpoint generator) — all 6 new tests passed first try, including the exact predicted
  checkpoint offsets on the real Montrose route ([0, 15, 30, 37] min) computed *before* running
  anything. `bisect.bisect_right` on `cumulative_times` for the bracketing-vertex search relies
  directly on the "never decreases" invariant chunks 3 and 3b already have tests for — nice concrete
  payoff from that earlier property test, not just a nice-to-have.
- Full suite: 23 passed (17 before + 6 new).

## 2026-09-20 (cont'd) — chunk 5a, Open-Meteo adapter

- Real, important finding from a batched request (2 distinct cells, ~2.2km apart): Open-Meteo
  reports the *same* `latitude`/`longitude` in both response entries, even though the underlying
  data clearly differs (elevation 1766m vs 1781m). This means the response's own coordinates cannot
  be used to match a result back to the cell that was requested — only response array **order**
  (matching request order) is reliable. Designed `get_forecasts` around that from the start rather
  than discovering it as a bug later.
- `lightning_potential` came back `null` in all 192 slots checked (2 days × 96, one location) —
  resolves the "not yet checked" item left open in ADR-009. Whatever uses it in chunk 6 needs to
  treat null as "no signal," not an error — it may just rarely/never populate in this model.
- Extracted `app/providers/retry.py` (`ProviderError` + `request_with_retry`) out of `ors.py` once
  Open-Meteo needed the identical retry-with-backoff shape — the second real usage, not a guess.
  `ors.py`'s own tests needed one small fix: two tests patched `ors.time.sleep` to skip real waiting
  during the retry test; after the extraction the sleep call lives in `app.providers.retry`, so the
  patch target moved with it (`app.providers.retry.time.sleep`). Everything else about `ors.py`'s
  public behavior is unchanged.
- Full suite: 29 passed (23 before + 6 new), including the ORS refactor's own tests re-passing.

## 2026-09-20 (cont'd) — chunk 5b, forecast cache

- First real database table (`forecast_cache`, migration `0002`) — chunk 1's baseline migration was
  deliberately empty until something needed to persist data; this is that something. Applied for
  real against the running Postgres before trusting it (`alembic upgrade head`, watched it succeed).
- Real bug, caught by exactly one of four tests: `_store_in_cache` merged rows into the session but
  never flushed. `SessionLocal` has `autoflush=False` (chunk 1), so a *second* call to
  `get_forecasts` on the same session didn't see what the first call had just written — it re-fetched
  from Open-Meteo instead of hitting the cache. The other three tests didn't catch it because none of
  them read-after-write across two separate calls on one persistent session; the cache-hit test did,
  by design, and it was right to fail. Fixed with an explicit `db.flush()` at the end of
  `_store_in_cache` — pushes writes to the DB without committing, so the caller still owns the
  transaction boundary, but same-session reads now see same-session writes.
- Full suite: 33 passed (29 before + 4 new).

## 2026-09-20 (cont'd) — chunk 6a, severity rules

- Thresholds kept in their original imperial numbers from design.md §5.2 (`_mph_to_kmh(35)`, not
  `56.33`), converted once at import time — the forecast data itself is metric, but this way the code
  stays checkable against the spec table at a glance instead of hiding a conversion behind a decimal
  nobody can verify without redoing the math.
- Explicitly did not implement the lightning-potential rule. Design.md says "tune in spike" for its
  threshold; the chunk 5 spike found it null in all 192 slots tested, so there's nothing to tune
  against. Noted in the module docstring, not silently dropped.
- All 9 new tests passed first try. Full suite: 42 passed (33 before + 9 new).

## 2026-09-20 (cont'd) — chunk 6b, window evaluator

- **Correction to something explained wrong earlier**: when ADR-006 (nearest-15-minute rounding) was
  first discussed, I illustrated it with "if you're due at 2:52, we check 2:45, 3:00, and 3:15." That's
  wrong — 2:52 is 7 minutes from 2:45 and 8 minutes from 3:00, so nearest-rounding gives slot0 = 2:45,
  and the real window is 2:30/2:45/3:00. The *math* behind why nearest-rounding is safe (≥7.5 min
  margin from either window edge) was always correct — only the worked example was wrong, and it went
  uncaught until writing `_round_to_nearest_15` for real and building a test around the exact same
  example. `test_adr006_window_is_15_min_before_and_after_the_rounded_eta` is written to specifically
  distinguish the two possible windows (puts the test event at 2:30, which only the *correct* window
  would see), not just re-assert whatever the code happens to do.
- Real test-authoring bug (not a `window.py` bug): the fake-forecast test helper only covered ±2 hours
  around midnight, and the ADR-006 test picked 2:52 PM — outside that range, `ValueError`. Fixed by
  widening the helper's covered range; didn't need to touch any of the other tests since they all
  reference indices near the start of the array, which didn't move.
- First real end-to-end test across the whole pipeline: a real ORS route (chunk 2) → real Tobler time
  (chunk 3, prior tests) → a real Open-Meteo forecast (chunk 5) → window evaluation (chunk 6) all
  chained with zero synthetic data. Confirms the pieces actually fit together, not just individually.
- All 8 new tests passed (after the one test-helper fix above — `window.py` itself needed no changes).
  Full suite: 50 passed (42 before + 8 new).

## 2026-09-20 (cont'd) — chunk 7a, trip planner orchestration

- Revisited the `TravelTimeModel` interface question a third time, at the actual point I'd said it
  would land. Looked at driving's and Tobler's real signatures side by side —
  `driving.cumulative_times(geometry, steps)` vs `tobler.cumulative_times(geometry, pace)` — genuinely
  different second argument, not just a naming difference. A shared interface would mean each branch
  ignoring a parameter it doesn't use, which clarifies nothing. Final call: no interface, a plain
  two-branch dispatch in `trip_planner.plan()`. Said so plainly rather than building it anyway just
  because I'd said twice already that this was the chunk it would land in.
- Caught a real test-authoring bug *before* running anything, by checking the actual output of my own
  time-generation helper: `_times(start_offset_min=-4, ...)` doesn't land on the 15-minute grid
  `window.evaluate` expects (`-4` isn't a multiple of 15), which would have made every checkpoint in
  every test come back Unknown, not just the one test meant to exercise that path. Fixed by requiring
  offsets be multiples of 15 (with an assertion so future misuse fails loudly) before ever running the
  suite.
- Deliberately used fully synthetic routes/forecasts for these tests rather than real fixtures —
  chunk 6 already proved real data flows correctly end to end; this chunk tests *orchestration*
  (worst-checkpoint selection, mode dispatch, error propagation, out-and-back distance), which is
  clearer to verify with fully controlled inputs than by re-deriving real trail physics again.
- All 6 new tests passed on the first real run (after the pre-run fix above). Full suite: 56 passed.
- **Known gap to fix in chunk 7b**: `app/db/session.py`'s `get_db()` never commits. Fine so far because
  `tests/conftest.py`'s `db_session` fixture manages its own session directly and relies on rollback
  for isolation — but a real HTTP request goes through `get_db()`, and without a commit there, any
  forecast-cache rows written during a request would vanish the moment the session closes. Needs a
  commit-on-success (and rollback-on-exception) added to `get_db()` before the real endpoint is safe
  to call twice in a row and actually see a cache hit.

## 2026-09-20 (cont'd) — chunk 7b, the actual HTTP endpoint

- Fixed the `get_db()` gap flagged above: commit-on-success, rollback-on-exception. Standard
  FastAPI+SQLAlchemy dependency pattern, not novel — but it was a real, silent gap until now.
- Also implemented FR-7's hiking 50km limit in `trip_planner.plan()` (`RouteTooLongError`) — this had
  been marked "Built" in `requirements.md` §1.4a back when the V1 slice was scoped, but never actually
  written. Caught while wiring up error-to-HTTP-status mapping for chunk 7b, which needed to know
  every exception `plan()` could raise — a real doc/code mismatch, closed here rather than left open.
- Extracted `tests/factories.py` for route/forecast builders shared between `test_trip_planner.py` and
  the new `test_trips_api.py` — second real usage, same pattern as every other extraction this session.
- All 6 new endpoint tests passed on the first run. Full suite: 63 passed.
- **Verified against the real, running server, not just pytest** — rebuilt the image, brought up the
  full stack, and POSTed a real request for the actual Montrose Riverway trail against the live ORS
  and Open-Meteo APIs. Got back a real 4-checkpoint plan: elevation 1766–1777m (matches ADR-010's
  numbers), 36.8-minute total (matches chunk 3's Tobler figure on this exact trail), weather code 3
  (overcast) at every checkpoint that day, severity 0. Queried the database directly afterward and
  confirmed two real `forecast_cache` rows were written (cells `38.46,-107.88` and `38.48,-107.88`).
  Sent the identical request again and confirmed `fetched_at` on both rows was unchanged — the second
  request was actually served from cache, not re-fetched, end to end, for real, not just in a test
  with a mocked provider.
- This closes out the whole backend pipeline for the V1 slice: search/map point -> route -> travel
  time -> checkpoints -> forecasts (cached) -> severity -> a real JSON response. What's left: the
  frontend (nothing built yet) and the stretch items (NWS alerts/fallback, elevation profile, refresh
  — cut first if the week runs short, per requirements.md §1.4a).

## 2026-09-20 (cont'd) — chunk 8a, frontend scaffold

- No `node`/`npm` on this machine at all (same class of gap as the missing `pip` for the backend).
  Unlike that one, this had a clean fix without sudo: downloaded the official Node LTS tarball
  (v24.21.0) from nodejs.org, extracted it to `~/.local/node`, and symlinked `node`/`npm`/`npx` into
  `~/.local/bin`, which turned out to already be on PATH for every shell this session's tool spawns
  (confirmed by testing in a genuinely fresh command, not assumed). An earlier attempt to add a PATH
  export to `~/.zshrc` was unnecessary once that was confirmed and got cleaned back out — `.zshrc` is
  only sourced for interactive shells, not the non-interactive ones each tool call gets, so it
  wouldn't have helped here anyway (useful to know for next time before reaching for it).
- Scaffolded with `npm create vite@latest -- --template react-ts` (React 19, Vite 8), added `leaflet`
  + `@types/leaflet` for the map (next chunk). Removed Vite's demo boilerplate (hero image, logos,
  the marketing-page CSS) rather than building around it.
- Real gap caught and fixed *before* it could silently break anything: the backend had no CORS policy
  at all. `curl`/pytest never would have revealed this — only an actual browser enforces CORS — so it
  would have surfaced as a confusing, silent failure the first time a real browser tried to call the
  API. Added `CORSMiddleware` to `app/main.py` allowing `http://localhost:5173`, then explicitly
  verified the preflight (`OPTIONS`) that a real browser sends for a JSON POST — not just the POST
  itself — returns the right `access-control-allow-*` headers.
- Verified what I could without a real browser (no headless-browser tool available this session):
  TypeScript builds clean, the Vite dev server serves and transforms the actual source, and — the
  strongest check available — sent the exact request `planTrip()` constructs and confirmed the real
  response matches the hand-written TypeScript types field-for-field. What's **not** verified: that
  React actually mounts, the form responds to input, or anything renders correctly. Said so plainly to
  Pat rather than implying a browser-level check that didn't happen — he needs to open it himself and
  confirm before this counts as done.
- **Confirmed working by Pat in a real browser.** Screenshot: form renders, pre-filled defaults show,
  submit works, summary + timeline populate with real data. Distance (3.1 km) and duration (37 min)
  match chunk 3's Tobler figure on this trail; elevations (1766/1777/1774/1775 m) match earlier real
  API responses exactly. Temp/wind values differed slightly from the curl test earlier in this same
  session — expected, not a bug, forecasts are live data that updates over time. One cosmetic thing,
  not a bug: the page renders dark (black background, white text) purely because `index.css` declares
  `color-scheme: light dark` with no explicit body background/text color, so the browser fills in its
  own dark-mode defaults when the OS/browser prefers dark. Legible as-is; revisit only if it should
  look like something more deliberate later.
- **Backlog, explicitly deferred by Pat, not forgotten**: display units should be imperial (°F, mph,
  miles), not metric. Genuinely small when it happens — `design.md` already specifies "internal units
  are metric/SI; conversion to imperial happens in the frontend," so this is purely a display-layer
  change (a few conversion functions + formatting in `App.tsx`/`MapView.tsx`), zero backend changes.
  Not done now at Pat's own direction ("move on, polish later").

## 2026-09-20 (cont'd) — chunk 8b, the map

- Backend: exposed `TripPlan.geometry` (already computed inside `plan()`, previously discarded before
  returning) through a new `route: {type: "LineString", coordinates: [[lon, lat], ...]}` field on
  `PlanResponse` — no new computation, just not throwing away data already had. Lets the map draw the
  real route curve instead of straight lines between sparse checkpoints. New test confirms the first/
  last coordinate match origin/destination. 64 backend tests pass.
- Frontend: `MapView.tsx` (plain Leaflet, not react-leaflet — one map instance in a ref, simpler than
  a wrapper library and avoids react-leaflet's own React-version-compatibility lag), colored
  `circleMarker`s per checkpoint (sidesteps Leaflet's well-known "default marker icon path breaks
  under a bundler" issue entirely, since circleMarkers don't use icon images at all). Extracted
  `lib/severity.ts` (label + color) once the map needed the exact mapping the timeline already had —
  same "second real usage" trigger as every backend extraction this session.
- **A genuinely useful discovery**: the Vite dev server, left running with a browser tab open against
  it, surfaces real browser-side runtime errors (uncaught exceptions, React error boundaries firing)
  into its own log output — readable the same way any other command's output is, no headless-browser
  tool required. Caught a real crash this way: `MapView` assumed `route` would always be present
  (true for the TS type and for any fresh response), but the open tab still held an old result from
  before `route` existed on the backend, and hot-reloading the new map code into that stale state threw
  `Cannot read properties of undefined (reading 'coordinates')`. Almost certainly HMR-only (a fresh
  page load / fresh submission would never hit it), but added a cheap defensive guard anyway — dev-mode
  staleness during active iteration is a real, recurring case, not just a theoretical one. Confirmed
  via the same log that the very next HMR update produced no error.
- Worth remembering for the rest of this build: watching `vite-dev.log` after each frontend change is
  a real verification step now, not just "hope it's fine" — narrower than a full visual check, but
  genuinely better than nothing, and available without asking Pat every time.

## 2026-09-21 — real map, real local knowledge catches a real error

- Pat, who actually lives in Montrose, spotted from the live map that the demo trail wasn't the real
  Montrose Riverway Trail — recognized it from local knowledge and pulled up Google Maps to show the
  real trailhead location, well north of where we'd been testing all session. Checked it properly
  rather than taking either "side" on faith: cross-geocoded the same address ("1631 N Townsend Ave")
  through OSM's Nominatim, which is more reliable for exact addresses than ORS's built-in geocoder,
  and it resolved about 1.5 km north-northwest of what ADR-010 used. Routing from the corrected point
  immediately said "US 50," matching Pat's screenshot; the old point was near "US 550," a different
  road entirely — about as clean a confirmation as this gets. Recorded as ADR-016.
- The lesson isn't "the geocoder is unreliable, stop using it" — it's that a street-level geocoder
  fallback (ORS logged this as a `layer: street` match back in ADR-010, not `address`) is fine for
  "is there a walkable route near here" but not reliable enough to trust as *the* exact point for
  something address-specific, without a second source or local confirmation. Worth remembering next
  time a geocoded point matters for more than "somewhere in the right neighborhood."
- Corrected coordinate confirmed real and routable (foot-hiking, `round_trip`, real elevation) and
  paired with the existing Riverbottom Park destination: 4.3 km, still demo-sized.
- Folded in at Pat's request: `App.tsx`'s `DEFAULT_ORIGIN` now points at the corrected trailhead.
  Clean build, clean HMR reload (no new error in `vite-dev.log`).
- **Still not quite right** — Pat checked visually and it started on the highway again, not Tributary
  Street where the real trailhead sits (per his screenshot). ADR-016's address-level geocode was an
  improvement but still not precise enough for a specific trailhead location. Second correction: geocoded
  "Tributary Street" itself (Nominatim, picked the `highway=service` segment — an actual parking/access
  road) and cross-checked against a landmark visible in Pat's screenshot ("Trattoria Di Sofia") — both
  clustered together. This time verified two ways before trusting it: `round_trip` starts "Head east on
  Tributary Street" (matches the screenshot), and — the stronger signal — the real route to Riverbottom
  Park is almost entirely *unnamed* turns, the signature of an actual trail path, versus the previous
  point's route which stayed on named streets nearly the whole way. Recorded as ADR-017 (supersedes
  ADR-016). `DEFAULT_ORIGIN` updated again to (38.4884127, -107.8953666), 3.76 km to Riverbottom Park.
  Clean build, clean HMR. Two corrections to the same data point in one session — the lesson: geocoding
  an address answers "where's this address," not "where does this specific trail start." The route's
  own shape (named streets vs. unnamed path) turned out to be a better signal than the geocode itself.
- Even the corrected Montrose route only touches the real trail briefly (checked by intersecting the
  route's coordinates against the real trail's OSM geometry directly — points 81-92 out of 155, i.e.
  the middle, not the start or throughout) before returning to streets. Root cause isn't a coordinate
  problem anymore — it's that ORS's `foot-hiking` profile doesn't strongly prefer a `highway=cycleway`
  (foot=yes) over ordinary streets on this in-town stretch. A real limitation of a free routing engine
  on a street-adjacent trail, not fixable by picking a different point.
- Pat's call: default to a real backcountry trailhead instead (Blue Lakes), keep in-town trails
  supported but not the default. Validated the "does this generalize" question properly rather than
  assuming one trail proves it: queried OSM's Overpass API directly for real named trail geometry on
  4 more trails across 4 regions of Colorado (Blue Lakes/Sneffels, Hanging Lake/Glenwood Canyon,
  Maroon Bells/Aspen, Chautauqua-Royal Arch/Boulder), picked origin/destination points straight from
  that geometry (not estimated), and confirmed each route with ORS. All four came back 100% on named
  trail segments, zero streets — direct contrast with the in-town case. Recorded as ADR-018.
  `App.tsx` defaults now Blue Lakes Trail #201 (trailhead -> ~1/3 toward the lakes), `out_and_back`
  defaulting on. Clean build.
- Pat asked to extend the default all the way to Lower Blue Lake. Routing to the literal end of the
  OSM way overshot it badly (3731m / 7.65km one-way — likely the upper lakes or the pass, since one
  OSM way covers the whole trail system, not just to the lower lake). Found the real point by reading
  the route's own elevation profile instead of guessing further: a lake is a flat basin, so it shows
  up as a plateau in elevation, not a point on a slope. Found one at ~3360m / ~4.9km in — landed on
  3.09 miles one-way, matching the commonly-published "~3 miles to Lower Blue Lake" closely. Recorded
  as ADR-019. `DEFAULT_DESTINATION` now (38.002885, -107.816312). Clean build, clean HMR.
- Pat's screenshot showed the checkpoint sitting at the river crossing just short of the lake — asked
  for a final nudge. Queried OSM directly for the real "Lower Blue Lake" water polygon (86-point
  shoreline) and checked every route point against every shoreline point, not just one landmark.
  Closest approach: 99m — the trail crosses the outlet river and doesn't hug the shore any closer than
  that anywhere nearby. That's a real property of the mapped trail, not an early-stopped search.
  Recorded as ADR-020. `DEFAULT_DESTINATION` now (38.002891, -107.815990), 3.11mi one-way. Clean build.
- Imperial units: `src/lib/units.ts` (feet, miles, °F, mph — matches design.md's original "convert at
  the frontend" architecture), wired into the summary and timeline in `App.tsx`. Zero backend changes,
  as expected — the conversion boundary was already exactly where design.md said it would be.
- In-town trail disclaimer: a plain-language hint shown in the UI itself (not just docs) when hiking
  mode is selected, explaining that backcountry trails route cleanly but in-town trails may partly
  follow nearby streets — the plain-English version of ADR-017/018's finding, for anyone actually
  using the app, not just reading the ADRs.
- End-of-session check: full backend suite (64 tests) still passes; frontend build and dev-server log
  both clean after all three changes.
- Quick follow-up: duration now "Xh Ymin" and arrival/ETA now time-only ("H:MM AM/PM"), not a full
  date-timestamp. New `lib/datetime.ts`, and the timeline's ETA column was quietly duplicating the
  same formatting logic the summary now needs too -- extracted `formatTime` once both needed it.
  Lake nudge from earlier is real but small (112m -> 99m from shore, ~13m shift) -- easy to not
  notice in a screenshot at that zoom, not a sign it didn't apply.

## 2026-09-21 -- chunk 9a, auth (register/login/logout)

- Next-phase kickoff: Pat confirmed the evening before that identity/auth is a real requirement, not
  optional -- un-cutting FR-38 from `requirements.md` §1.4a. Started here rather than trail
  search/ratings/favorites because those need a real `user_id` to hang off of.
- Built to design.md §10 as already specified, not redesigned: Argon2id password hashing
  (`argon2-cffi`), signed JWT session token (`pyjwt`, 7-day expiry) in an HttpOnly/Secure/SameSite=Lax
  cookie. `POST /auth/register` (201, auto-logs-in -- one less step for the demo), `POST /auth/login`
  (200), `POST /auth/logout` (204, clears the cookie).
- `users` table kept intentionally smaller than design.md's full USERS entity: just
  id/email/password_hash/created_at. `role` and `is_active` are in the full design but nothing in
  this build reads them (no admin panel, no deactivation flow) -- add them when a real feature needs
  them, same "extract/add on real need" discipline as the rest of this project.
- CSRF token (design.md §10's second layer, on top of SameSite) deliberately not built yet -- there's
  no protected mutating route for it to guard yet, so enforcing it now would be untested dead code.
  Landing it alongside the first real protected route (trail rating/favorite, next chunk) instead.
- `allow_credentials=True` added to CORS -- without it the session cookie silently doesn't survive
  the 5173->8000 cross-origin hop in a real browser (no error either side, just quietly absent).
  Caught by reasoning about it up front, not by hitting it live, since there's no frontend auth UI
  yet to actually trigger the failure.
- Docker Desktop had been fully closed at the start of this session (not just a WSL-integration
  hiccup this time -- `wsl -l -v` showed the `docker-desktop` distro itself Stopped). Relaunched it
  from WSL (`powershell.exe -Command "Start-Process ..."`) and polled `docker info` until ready rather
  than retrying compose commands blind -- same lesson as the chunk-1 Docker hang: check the
  environment, don't hammer the command.
- Verified for real, not just pytest: full suite is 71/71 (64 + 7 new `test_fr38_*` cases) against
  the actual Postgres container; then hit the live server directly with curl -- register returns a
  real Set-Cookie with HttpOnly/Secure/SameSite=lax, duplicate email correctly 409s, wrong password
  and unknown email both 401 with the same `INVALID_CREDENTIALS` code (doesn't leak which one),
  logout's Set-Cookie actually expires the cookie (`Max-Age=0`), and `psql` against the live db
  confirms a real `$argon2id$...` hash landed in `users.password_hash`, not the raw password. Test
  row deleted after confirming.
- `docs/requirements.md` §1.4a: FR-38 moved from Cut to Built. FR-39-41 (save/rename/delete trips,
  preferences, account deletion) stay cut for now -- not asked for, and "save a trip" doesn't exist
  as a concept yet independent of this chunk.
- A second-opinion pass before calling this chunk done caught three real problems the first
  pytest-green + live-curl pass had missed:
  1. `test_fr38_logout_clears_the_session_cookie` was vacuous -- it asserted on `response.cookies`,
     which only reflects Set-Cookie headers on *that* response, so it would pass even if `logout`
     did nothing at all. Confirmed by literally gutting the endpoint (`pass`) and watching the test
     go red -- it didn't, at first, with the old assertion; does now, with the fixed one (checks the
     client's cookie jar plus the `Max-Age=0` header directly).
  2. `logout`'s `delete_cookie` wasn't passing `secure=`/`httponly=`/`samesite=`, so its Set-Cookie
     didn't match the attributes the cookie was originally set with -- some browsers refuse to let a
     non-Secure Set-Cookie overwrite a Secure one. Fixed to match; confirmed live (`curl` now shows
     `HttpOnly; Max-Age=0; ...; Secure` on the logout response, not a bare deletion).
  3. `docker-compose.yml`'s `api` service never forwarded `JWT_SECRET`, so CLAUDE.md's claim ("a real
     value goes in `.env`") was false -- the containerized API could only ever use the hardcoded
     placeholder. Added `JWT_SECRET: ${JWT_SECRET:-...}` to the compose file's `environment:` block,
     matching how `ORS_API_KEY` already works.
  Also fixed on the same pass, non-blocking but cheap and correct: emails weren't normalized, so
  `Pat@x.com` and `pat@x.com` would've registered as two different accounts -- added a
  `field_validator` lowercasing email in both `RegisterRequest`/`LoginRequest`. Confirmed live with a
  mixed-case register + different-case login.
  After all four fixes: watched three of the seven tests fail red for real (logout, the password-hash
  check, and the duplicate-email 409 -- broke each on purpose, ran just that test, confirmed the
  failure, reverted), not just trusted that green meant correct. Full suite back to 71/71, re-verified
  live against the rebuilt containers.
