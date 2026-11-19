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

<a id="planning-mode-dispatch"></a>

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

## 2026-09-21 (cont'd) -- chunk 9b/9c, finishing auth (CSRF, /me, frontend UI)

Pat: "since we're doing auth, we might as well continue until it's fully implemented."

- `app/api/deps.py` (new): `get_current_user` (reads the `session` cookie, decodes the JWT, loads the
  user; 401 if any step fails -- including a valid token for a since-deleted user, treated the same
  as no session at all) and `require_csrf` (double-submit cookie check: `X-CSRF-Token` header must
  match the `csrf_token` cookie). Split out of `auth.py` because it already has two real consumers
  (`GET /auth/me`, `POST /auth/logout`) -- not built ahead of need.
- `POST /auth/logout` now actually requires both: a real session (can't log out of nothing) and a
  matching CSRF header. This is deliberately the first protected+CSRF-checked mutating route --
  `require_csrf` finally has something real to guard, instead of being unenforced code (chunk 9a's
  stated reason for deferring it).
- `GET /auth/me` (new): returns the current user or 401. Exists specifically so the frontend can ask
  "is there already a session" on page load -- the JWT lives in an HttpOnly cookie, invisible to JS,
  so there's no other way to know after a refresh.
- Password minimum length: there wasn't one. `RegisterRequest.password: str` accepted `""` and it
  would hash and store successfully. Added `Field(min_length=8)` -- a baseline, not a real complexity
  policy (out of scope), but "any string including empty" wasn't defensible for a project explicitly
  demoing design.md §10's security model.
- Real bug caught by the new tests, not assumed: after wiring `get_current_user`/`require_csrf` into
  `logout` and `/me`, tests for both failed with 401 even for a user who'd just registered in the same
  test. Root cause: `TestClient`'s default host is `http://testserver`, and httpx's cookie jar (stdlib
  `http.cookiejar` underneath) won't resend a `Secure`-flagged cookie over a non-https connection --
  it stores it (shows up in `client.cookies`) but never attaches it to the next outgoing request.
  Didn't assume this was a real app bug or a test artifact -- checked against the actual running
  server first: `curl` round-tripping a Secure cookie through `-c`/`-b` against real
  `http://localhost:8000` works fine, because curl (like real browsers) specifically treats
  `localhost` as a trustworthy origin for this purpose, a carve-out `http.cookiejar` doesn't know
  about. Confirmed the exact mechanism with a 10-line throwaway FastAPI app before touching any real
  test file. Fix: `TestClient(app, base_url="https://testserver")` for the auth test client only --
  scheme becomes https, jar behaves normally, zero production code changed. 77/77 after the fix.
- Frontend: `src/api/auth.ts` (register/login/logout/me, all `credentials: "include"`),
  `src/lib/cookies.ts` (`getCookie`, reads the non-HttpOnly `csrf_token` cookie for the logout
  header), `src/components/AuthBar.tsx` (login/register form when signed out, "Signed in as {email}"
  + logout when signed in), wired into `App.tsx` with a `me()` check on mount. Account stays optional
  -- trip planning isn't gated behind login (`TRIPS.user_id` is nullable per design.md's schema).
- Clean TypeScript build (27 modules), clean `npm run dev` startup log. **Genuinely unverified**: the
  actual cross-origin cookie flow in a real browser (5173 -> 8000, relies on both CORS
  `allow_credentials` and every fetch call's `credentials: "include"`). `curl` can't catch a CORS
  failure at all (it doesn't enforce CORS), so backend-level curl verification, however thorough,
  doesn't substitute for this one. Flagged for Pat to check visually, same as every prior frontend
  chunk -- not claimed as done.
- Second-opinion pass caught what curl-level verification structurally can't see: never re-checked the
  CORS *preflight* since turning on `allow_credentials=True` in chunk 9a, and preflight handling
  genuinely differs for a credentialed config (Starlette requires echoing the literal origin, never
  `*`, once credentials are involved). Checked directly against the live server -- real `OPTIONS`
  requests for `/trips/plan`, `/auth/login`, `/auth/logout` (with `Access-Control-Request-Headers:
  x-csrf-token`), and `/auth/me`, all four returning the literal origin,
  `access-control-allow-credentials: true`, and (since `allow_headers=["*"]`) the requested header
  echoed back correctly -- including `x-csrf-token` for logout specifically, the one most likely to
  have been missed. All correct, no code change needed, but this was a real gap in what had been
  checked, not a redundant re-check.
- Also fixed: the login form's password field inherited the register field's `minLength={8}` (matches
  `RegisterRequest`'s new minimum), but the comment justifying that as harmless for login ("any stored
  account already has ≥8 characters") doesn't actually hold as a general claim -- only true by
  coincidence of what's in the db right now. Now only applied when `mode === "register"`.
- **What to watch for specifically when checking this in a browser**: the CSRF flow stacks three
  browser behaviors that have only been confirmed individually, never together in an actual browser --
  `Secure` over `http://localhost` (confirmed via curl), `SameSite=Lax` across a cross-*port*
  same-site request (5173 -> 8000, not yet observed in a browser), and `document.cookie` reading a
  non-HttpOnly cookie set by a different port. If logout comes back `403 CSRF_FAILED` in the real
  browser while login/register work fine, that's the symptom: `getCookie("csrf_token")` returned
  `null` because the browser didn't accept or expose the cookie the way assumed. Fallback if that
  happens: have `/auth/login`/`/auth/register` return the CSRF token directly in the JSON response
  body instead of relying on the frontend reading it back out of a cookie -- sidesteps the
  cookie-readability question entirely. Not built preemptively; only worth doing if the browser check
  actually fails.

**Confirmed by Pat in a real browser (screenshot, 2026-09-21).** Registered (`patmin29@yahoo.com`),
signed-in state showed correctly, session survived a page refresh (the `/auth/me` check on mount
doing its job), and logout returned `204` -- visible directly in his own DevTools Network tab, which
also shows the CSRF header made it through, matched, and passed. That resolves the one real unknown
flagged above: the CSRF cookie genuinely is readable by frontend JS across the 5173->8000 port
difference in an actual browser, not just assumed from individual pieces. The one `401` in his
Network tab was a mistyped password on a manual login attempt, not a bug -- correctly rejected.
Auth (chunks 9a-9c) is fully confirmed end to end now, not just backend-verified.

## 2026-09-21 (cont'd) -- chunk 10, scoping the trail catalog (nothing built yet)

Pat: "I say it'd be good to scope and do our research on the trail data model so we know all we need
for it" -- deliberately a research/scoping session, not implementation, matching the field guide's
own hybrid-process principle (schema decisions get more scrutiny than route handlers).

- Reused real research instead of re-deriving it: pulled the exact trailhead/destination coordinates,
  distance, and elevation gain already validated in ADR-012/018/019/020 rather than re-spiking.
  Found a real gap doing this: only Blue Lakes Trail #201 has exact coordinates saved anywhere
  durable (it's the app's live default) -- the other four trails from ADR-018's Overpass validation
  (Montrose Riverway, Hanging Lake, Maroon Lake->West Maroon, Chautauqua->Royal Arch) only have
  name/distance/ascent recorded, not exact seed lat/lon. That's real follow-up work for whenever this
  actually gets built, not something to gloss over.
- Real architectural question, recorded as ADR-021: does "search for trails" mean live search against
  an external source (Overpass, the same technique already proven 3+ times this project), or a small
  catalog the app itself owns? Decided: curated, DB-seeded catalog -- the app already fully supports
  planning to any arbitrary point (FR-2, map click / free-form lat-lon), which is what actually covers
  "the professor assigns a trail live." This new feature is specifically the browse/rate/favorite
  *experience*, which only makes sense against a stable, identified set of trails -- it doesn't need
  to be exhaustive, and a live search would add a whole new provider-dependency surface (quota, retry,
  failure handling) for a feature that doesn't need it.
- Two product decisions nailed down with Pat before writing the schema (see AskUserQuestion results in
  the transcript): ratings are 1-5 stars (not thumbs up/down -- closer to the actual IMDb reference,
  gives a real average to show), and no difficulty field for now (wasn't part of the original ask, and
  a defensible per-trail difficulty value would need real research, not a guess -- elevation_gain_m
  already covers a rough proxy).
- Schema: `trails` (id, name, region, trailhead/destination lat-lon, distance_m, elevation_gain_m),
  `trail_ratings` (trail_id, user_id, stars, unique per pair, upsert-on-rerate), `trail_favorites`
  (user_id, trail_id). Average rating computed on read (`AVG(stars)`), not denormalized -- dataset's
  tiny, a cached column would only add sync-bug risk. Estimated hiking *time* stays dynamic (depends
  on pace/date) and is computed by the existing `trip_planner`, not stored on `trails` -- distance and
  elevation gain are the only static physical properties worth caching.
- Endpoints designed to reuse chunk 9's auth infrastructure directly, zero new auth work:
  `GET /trails?q=`, `GET /trails/{id}`, `POST`/`DELETE /trails/{id}/rating`,
  `POST`/`DELETE /trails/{id}/favorite`, `GET /me/favorites`. Planning from a catalog trail doesn't
  need its own endpoint -- the frontend just pre-fills the existing trip form with the trail's
  coordinates and submits to the already-built `POST /trips/plan`.
- Written up into the actual docs, not just discussed in chat, matching how every other feature in
  this project got formalized before being built: `requirements.md` §3.11 (FR-61-67), `user-stories.md`
  E11 (US-55-61), `design.md` §6 (new ERD entities) + §7.6 (new endpoint table), `decisions.md`
  ADR-021. Explicitly marked "not yet built" everywhere it's mentioned -- this session was scoping
  only, no migration, no model, no endpoint code, no frontend.
- Next actual implementation work, in order: (1) re-run the ADR-018 Overpass technique to get exact
  seed coordinates for the four trails that don't have them saved, (2) migration + `Trail`/
  `TrailRating`/`TrailFavorite` models, (3) the six new endpoints, (4) frontend (search box, trail
  detail view, star widget, favorite button, favorites list) -- probably its own further split into
  chunks given the size, same pattern as auth's 9a/9b/9c.

## 2026-09-21 (cont'd) -- chunk 11, place search + click-the-map (FR-1, FR-2)

Pat noticed the trail catalog's curated-only search felt limited and asked directly whether picking a
town/spot on the map dynamically was possible -- checking the actual code (not just the docs) to
answer honestly surfaced a real, pre-existing gap: `requirements.md` had listed FR-1 (search by
place/address) and FR-2 (click the map) as "Built" since early in the project, but neither one
actually existed -- `ors.py` had no geocoding function at all, and `MapView.tsx` had no click
handling. Worth remembering: a status doc's claim isn't the same as the code actually existing --
this is exactly what happened once before with the "no domain logic yet" staleness (2026-09-19), just
a narrower version of it that slipped through since then.

- Verified ORS's real geocoding API before writing any code, not assumed: `GET
  /geocode/search?api_key=&text=&boundary.country=US&size=`, auth as a query param (not the
  `Authorization` header routing uses -- a genuinely different auth style on the same provider), GeoJSON
  FeatureCollection response with a ready-made `properties.label` field. Confirmed "no matches" is a
  real 200 with `"features": []`, not a 404 -- and confirmed an empty/missing `text` param is a 400,
  which is why the backend validates `q` with `min_length=2` before ever calling ORS. Saved two real
  recorded responses as fixtures (`ors_geocode_ouray.json`, `ors_geocode_no_results.json`) rather than
  hand-writing a guessed shape.
- `app/providers/ors.py::geocode(query)` (new `_get_with_retry` alongside the existing
  `_post_with_retry` -- same retry-with-backoff, different HTTP method and auth style),
  `app/api/geocode.py` (`GET /api/v1/geocode?q=`). CORS preflight re-checked live for the new endpoint
  before calling it done, given the CORS preflight gap advisor caught in chunk 9c -- this time checked
  proactively instead of after the fact.
- Frontend needed more than "add a click handler": the map only rendered *after* a plan came back
  (inside `TripResult`), so picking a point on it before planning wasn't possible at all without
  restructuring where it lives. Moved `MapView` out of `TripResult` into `App` itself, always
  rendered, and gave it double duty: no `route` yet -> picker view (origin/destination markers if
  set, Colorado-wide default view if neither is, click-to-set when a "Pick on map" button armed that
  field); `route` present -> the original post-plan view (route line, severity checkpoints),
  unchanged. `PlaceSearch.tsx` (debounced search-as-you-type, used for both origin and destination --
  a real second usage from the start, not speculative reuse) hits the new endpoint.
- Real bugs caught by an advisor pass before calling this done, not by "it built cleanly": the
  `origin`/`destination` points handed to `MapView` were `toPoint(...)` results -- new object
  literals every single `App` render, even when the coordinates hadn't changed -- and `handleMapPick`
  was a plain function, a new identity every render too. Both are `MapView`'s `useEffect` dependencies,
  so *any* unrelated state change anywhere in `App` (typing in the search box, toggling pace) was
  tearing down and rebuilding the entire Leaflet map. Concretely: zoom in, click "Pick on map", click
  a point -> the map would immediately reset its own zoom/pan back to a fresh `fitBounds`, fighting the
  user at the exact moment they were using the feature. Fixed with `useCallback` (keyed on `pickMode`,
  the only thing `handleMapPick` actually reads) and `useMemo` (keyed on the lat/lon strings) so the
  map only rebuilds when the coordinates genuinely change, not on every keystroke elsewhere on the page.
- Also fixed on the same pass: the search-results dropdown's `background: inherit` was underspecified
  -- this page has no real theming system (`color-scheme: light dark`, no explicit body colors, noted
  back in chunk 8a as cosmetic-not-a-bug), so an absolutely-positioned dropdown needed something that
  actually tracks light/dark. Used the `Canvas`/`CanvasText` CSS system-color keywords instead of a
  hardcoded color.
- The Vite dev-server log caught a real (if transient) bug mid-edit: `toPoint` was referenced in one
  edit before its definition landed in a later edit, producing one genuine `ReferenceError` at that
  exact HMR update. Confirmed it wasn't a lingering problem by checking the log's later entries (clean)
  and `tsc -b` passing on the finished file, rather than assuming either way.
- 83 backend tests (6 new: `test_fr1_geocode_returns_real_places_with_label_lat_lon`,
  `test_geocode_returns_an_empty_list_when_ors_finds_no_matches` in `test_ors_provider.py`, plus 4
  endpoint tests in the new `test_geocode_api.py`), all passing against the real fixtures. Clean
  frontend build (29 modules). **Not yet confirmed in a real browser** -- same standing caveat as
  every frontend chunk, and this one specifically needs a human to verify the zoom-preservation fix,
  since that class of bug (map resets mid-interaction) doesn't show up in a build or a log, only in
  actually using it.
- `requirements.md` needed no status-table change -- FR-1/FR-2 were already (incorrectly) marked
  "Built"; now that's actually true, so the doc didn't need editing, just the code catching up to it.

**Real browser check #1 (zoom preservation) passed.** Pat zoomed in, clicked "Pick on map," clicked a
point -- view held. The `useCallback`/`useMemo` fix from earlier in this chunk worked.

**Real browser check #2 surfaced a second, genuine bug.** After successfully planning Blue Lakes, Pat
tried picking a new origin/destination for Montrose "just to try it" -- the lat/lon fields updated
correctly, but the map didn't visibly move the origin pin at all until after also picking the
destination. Root cause: once a plan exists, `MapView`'s drawing effect branches on
`route?.coordinates?.length` and takes the "show the route" path -- picking a new point updates
`App`'s state fine, but the map stays locked showing the *old* route, completely ignoring new picks,
because nothing ever told it the old plan was stale. Fix: `handleMapPick` and `handlePlaceSelect` now
call `setResult(null)` -- picking or searching a new point is a deliberate "I'm planning something
new" action, so the stale plan (and its route) gets dropped, and the map falls back to showing live
origin/destination pins.

Caught the same class of gap before Pat could hit it a third way: manually retyping a lat/lon field
after a plan exists would have left the exact same stale-route problem (no `setResult(null)` on plain
typing). Deliberately didn't clear on every keystroke (`onChange`) -- that would nuke a valid result
mid-typo-fix -- used `onBlur` instead, which gives a real "done editing this field" signal without
being disruptive.

Explicitly did *not* assume the fix explains every detail of Pat's report. He described the origin pin
only appearing after the *second* pick (destination), which neither the old code nor the new fix
predicts on its own -- the new code should show both pins immediately after the *first* pick (new
origin where clicked, destination still at its old point). Gave Pat a specific, checkable prediction
to retest against rather than declaring this closed on reasoning alone -- if the one-beat-late
behavior repeats under the new code, that's a second, separate, still-unfound bug.

**Confirmed by Pat: behaved exactly as predicted** -- both pins appeared immediately after the first
pick, old route line gone. The "only showed up after the second pick" detail was how it read in the
moment, not a second bug. Chunk 11 (FR-1/FR-2: place search + click-the-map) is now fully built,
fully tested (83 backend tests), and fully confirmed working in a real browser through two real rounds
of Pat actually using it and reporting back what broke -- not just a single happy-path click-through.

## 2026-09-21 (cont'd) -- chunk 12, drive+hike combined summary (ADR-015 resolved)

Asked which to do next; Pat delegated ("do what you think is best"). Picked this over starting the
trail catalog implementation -- smaller, already fully decided (no new scoping needed, unlike the
catalog's still-open Overpass data-gathering step), and it closes a real gap in the actual core demo
scenario ADR-015 built driving *for* (drive to an arbitrary trail, then hike it), not just an
additive nice-to-have.

- Accidentally spawned a background research agent to re-read ADR-013/015 and the current App.tsx/
  types.ts shapes before implementing -- caught immediately that this violates the standing rule
  (don't spawn agents unless asked; it re-derives context already in hand, the expensive path) and
  stopped it, then did the same lookups directly with Read/Bash instead. Worth remembering next time
  this urge shows up: a fork/general agent is for genuinely separable work, not "let me go read four
  files I could just read myself in the next two tool calls."
- Confirmed the real resolution before building anything: ADR-013/015 plus NOTES.md's earlier "ADR-015's
  open question resolved" entry -- two separate `planTrip()` calls (drive, then hike), drive's
  `arrival_at` feeds hike's `departure_at`, frontend concatenates and takes the worse severity. Zero
  backend or schema changes, confirmed by design, not just assumed.
- `App.tsx`: replaced the single `result` state with `driveResult`/`hikeResult`. A plain single-mode
  trip (today's existing behavior) just uses `driveResult` alone, unchanged in substance. A driving
  trip can now check "Continue with a hike from the destination above," which reveals a Hike
  Destination fieldset (PlaceSearch + typed lat/lon -- deliberately no map-pick for this third point,
  to avoid touching `MapView`'s pickMode logic after three rounds of fixing it earlier this session).
  `CombinedTripResult` (new) shows total distance/duration, departure, trailhead arrival, hike finish,
  and `combineWorstSeverity` (null-safe max -- a leg with no forecast data shouldn't drag a real
  severity from the other leg down to "unknown"), then reuses `TripResult` for each leg via a new
  optional `legLabel` prop.
- Every place that used to clear a stale `result` (map pick, place search, coordinate blur) now clears
  both `driveResult` and `hikeResult` together -- changing the origin/destination invalidates a
  chained hike leg too, not just the drive.
- Real bug caught by advisor before this went anywhere near Pat: passed `out_and_back: outAndBack` to
  *both* legs, when the checkbox only ever means "hike out and back" -- there's no drive-home leg in
  this feature at all (ADR-013). Verified the actual severity before "fixing" anything (advisor's
  explicit ask: check the live endpoint, don't infer from the schema) -- `trip_planner.py` only
  applies `out_and_back` `if mode == "hiking"`, and a real curl comparison (same driving trip, true vs
  false) confirmed identical `distance_m`/`duration_s`/`arrival_at`. So the bug was inert today, not
  actively wrong -- but hardcoded the drive leg's `out_and_back` to `false` explicitly anyway, since
  correctness shouldn't depend on an incidental backend gate that could change later.
- Named a real, deliberate simplification rather than letting it surface as a surprise: the persistent
  map still only shows the drive leg (unchanged `MapView` usage); the hike leg gets its own separate
  `MapView` instance in its own results section. Two maps, not one merged view of the whole day --
  chose not to extend `MapView` to handle multiple route/checkpoint sets after three rounds of real
  bugs in that component earlier this session; reusing it twice, unmodified, is much lower risk.
- 83 backend tests (unchanged, no backend work this chunk), clean frontend build, clean dev-server log
  (one transient `ReferenceError: result is not defined` mid-edit, same class as earlier chunks --
  confirmed resolved by checking later log entries, not assumed). **Not yet confirmed in a real
  browser** -- same standing caveat as every frontend chunk.

## 2026-09-21 (cont'd) -- chunk 12b, map-pick for the hike destination

Pat tried a real drive+hike plan (Walmart in Montrose -> Blue Lakes parking, then hike to Blue Lakes)
and hit two things: search couldn't find "Blue Lakes" for the hike destination, and asked whether
picking it on the map was possible instead.

- Confirmed the search miss isn't a bug before explaining it: `curl`'d the live `/geocode?q=Blue%20Lakes`
  endpoint directly -- returns "Blue Lakes, Boca Raton, FL, USA," nothing in Colorado at all. Exactly
  ADR-016/017's already-documented finding (ORS's Pelias-based geocoder indexes addresses/places, not
  trail or park names) showing up again in a new spot -- and the concrete argument for why the
  (still-unbuilt) trail catalog earns its place, not just a nice-to-have.
- Added map-pick for the hike destination. Turned out cheaper than expected: `MapView`'s click-listener
  effect was already fully generic (doesn't branch on *which* pickMode value is active, just whether
  one is), so widening `pickMode`'s type to include `"hikeDestination"` needed zero changes to the
  effect that's been the source of three real bugs already this session. Only the drawing effect (the
  one already made robust) needed a third marker.
- Real bug caught by advisor before this reached Pat, and it was worse than "cosmetic": `handleMapPick`
  was clearing `driveResult` unconditionally on *every* pick, including a hike-destination pick -- so
  setting the hike destination on the map after already planning the drive would have silently thrown
  the drive plan away, even though the drive doesn't depend on the hike destination at all. Fixed by
  moving the clear-logic inside each pickMode branch: origin/destination picks still clear both (the
  hike's own origin is the drive's destination -- moving the trailhead really does invalidate both
  legs), but a hike-destination pick now only clears `hikeResult`.
- Second half of the same bug: even with the clearing logic fixed, the hike-destination marker still
  wouldn't have been visible, because `MapView`'s drawing effect only draws origin/destination/hike
  markers in its "no route yet" branch -- and once a drive is planned, the map permanently takes the
  "show the route" branch instead. Pulled the hike-destination marker out of that either/or entirely;
  it now draws unconditionally, on top of the route if one exists. This is deliberately different from
  origin/destination, which still only show as markers pre-plan -- the hike destination is logically
  independent of the drive leg in a way origin/destination aren't, so it needed different treatment,
  not just copy-pasting the same pattern a third time.
- One accepted, minor inefficiency, not fixed: after using map-pick to change only the hike
  destination, hitting "Plan trip" again re-plans the drive leg too (from identical inputs), not just
  the hike leg -- an extra API call, not a correctness problem. Not worth the added complexity of
  tracking "did only the hike leg change" for a "nothing big" feature.
- Clean build, clean dev-server log (one transient hook-deps-array-size warning from HMR reconciling
  the old 4-item drawing-effect deps array against the new 5-item one mid-edit -- confirmed it can't
  be a real bug since every deps array in the file is a fixed-length literal, impossible to vary at
  runtime; log stayed clean afterward). 83 backend tests, unaffected. **Not yet confirmed in a real
  browser.**

**Real doc/code mismatch, the second one this session (the first was FR-1/FR-2 marked "Built" when
they weren't).** Chunk 12's own CLAUDE.md/NOTES.md entries said "the hike leg gets its own separate
`MapView` instance within its results section" -- but that was never actually written; only one
`<MapView>` call existed in the whole file, the persistent one tied to `driveResult`. Pat caught it
from a screenshot (a lone green checkpoint + the standalone hike-destination pin, no polyline, no
other checkpoints -- exactly what the persistent drive-only map would show, not a hike map at all),
not from anything I checked myself. Fixed for real this time: `TripResult` takes an optional
`showMap` prop (only ever passed for the hike leg -- the drive leg stays covered by the persistent
map above the form, so a second copy there would be redundant), rendering its own `<MapView
route={route} checkpoints={checkpoints} />` between Summary and Timeline. Confirmed via `grep -n
"<MapView"` that exactly one call existed before this fix and exactly two exist after, rather than
trusting the diff alone.
Lesson worth repeating from the FR-1/FR-2 case: writing in CLAUDE.md/NOTES.md that something was
built is not the same as it being built, and a real user screenshot is what actually caught this one,
not a self-check. Worth treating "I described doing X" with the same suspicion as any other unverified
claim, not just for status docs written a session ago.

## 2026-09-21 (cont'd) -- chunk 13, the trail catalog, actually built

Pat: "We'll save the cut/deferred as optional stuff... Let's get the trail catalog." First real
implementation step per chunk 10's plan: get exact coordinates for the 4 trails that didn't have them
saved (only Blue Lakes did).

- Overpass access from this environment was genuinely broken over raw `curl` -- every request to
  `overpass-api.de` and the `kumi.systems` mirror came back `406 Not Acceptable` or hung until
  timeout, regardless of `Accept`/`User-Agent` headers tried. Switched to the `WebFetch` tool with a
  GET-encoded `?data=` query instead of POST, which worked immediately and consistently. Confirmed it
  was retrieving the exact same real data as before by cross-checking Blue Lakes Trail #201's way
  (OSM id 361348820) against the coordinates already in `App.tsx`'s default -- matched exactly.
- Real research judgment calls, not just mechanical lookups: Montrose's Overpass name query came back
  empty at first (the real trail isn't cleanly named in OSM the way "Blue Lakes Trail #201" is) --
  switched to querying by proximity to the already-known ADR-017 trailhead instead of by name, which
  is also just a more honest way to re-find a trail whose defining problem *is* that it isn't cleanly
  tagged. For Maroon Bells and Chautauqua, a single named way undershot a satisfying "sample hike"
  distance on the first try (0.65mi/120m gain for the naive Chautauqua->Royal-Arch-way endpoint) --
  found the actual real "Royal Arch" viewpoint node and "Chautauqua Trailhead" node in OSM instead of
  settling for an arbitrary way endpoint, which fixed both the distance (2658m/384m gain, matching
  published figures) and the precision (real named landmarks, not an estimated point).
- Got real distance_m/elevation_gain_m for all 5 trails by actually running them through this app's
  own `/trips/plan` (hiking mode) rather than estimating from mile-conversions or copying older
  approximate figures from earlier ADRs -- Blue Lakes recomputed this way (467m gain) came out ~60m
  lower than ADR-019's own figure (527.8m, computed differently, from full-resolution internal
  geometry rather than 15-minute checkpoint sampling) -- used the fresh, consistent
  checkpoint-derived number for all 5 trails rather than mixing methodologies across the catalog.
  Noted as a known coarseness (checkpoints are sparse, not a full elevation profile), not hidden.
- Re-verified ADR-018's actual methodology, not just the "it's real data" part: pulled real ORS
  turn-by-turn instructions directly (bypassing this app's own simplified response, which doesn't
  expose instruction text) for Hanging Lake ("100% Hanging Lake Trail") and Royal Arch ("Chautauqua
  Trail -> Bluebell Hiking Trail -> Royal Arch Trail -> Royal Arch", zero streets) -- both fully
  confirmed on-trail. Maroon Bells chains through real named junctions (Maroon Lake Trail, Scenic Loop
  Trail, Maroon Bells Connector, Maroon-Snowmass Trail), matching ADR-018's original finding for this
  trail almost exactly. Montrose genuinely spends real distance on named streets (Tributary Street,
  North Maple Avenue, Riverbottom Drive) -- confirmed, not assumed, and it's the one deliberately-kept
  imperfect case, same already-accepted limitation as ADR-017/018, not a new problem.
- Migration `0004`: creates `trails`/`trail_ratings`/`trail_favorites` and seeds the 5 real trails via
  `op.bulk_insert()` against a migration-local `sa.table()` definition (not importing the live ORM
  model, so this migration stays correct even if that model's shape changes later) -- first real
  data-seeding migration in this project, previous ones (`0002`/`0003`) were schema-only.
- `app/api/trails.py`: the 6 endpoints (list/search, detail, rate, unrate, favorite, unfavorite) plus
  `GET /me/favorites`, reusing `get_current_user`/`require_csrf` from chunks 9a-9c completely as-is --
  zero new auth code needed. Average rating computed on read (`AVG`/`COUNT` via SQL), never
  denormalized onto `Trail`, per ADR-021's original reasoning.
<a id="composite-pk-lookup"></a>

- Advisor caught a real ambiguity before trusting the tests: `db.get(TrailRating, {"trail_id":...,
  "user_id":...})` (dict form for a composite PK) either works via SQLAlchemy's identity map, or it
  doesn't and a duplicate-prevention bug was being masked by something else -- those look identical
  from a passing test alone. Perturbed it directly (temporarily skip the existence check in
  `favorite_trail`, rerun `test_favoriting_twice_does_not_duplicate`) and watched it fail with a real
  `psycopg.errors.UniqueViolation` -- confirms the dict-based composite-PK lookup genuinely works and
  the duplicate-prevention check is load-bearing, not coincidentally passing. Also added the missing
  lower-bound test for star ratings (`stars: 0`) -- only the upper bound (`stars: 6`) had been tested.
- 103 backend tests (19 new), all passing first run except the deliberately-broken perturbation.
  Verified live: real curl register/rate/favorite/me-favorites round trip, CORS preflight checked
  proactively for all three new route shapes (GET, POST+CSRF header, and the me/favorites GET) before
  being asked, not after.
- Frontend split deliberately, per advisor's prompt before writing it: `api/trails.ts` (client +
  `Trail` type, mirrors the `geocode.ts` precedent of keeping a simply-scoped feature's type and
  client together), `components/StarRating.tsx` (one small reusable widget, read-only or interactive
  via whether `onRate` is passed), `components/TrailCatalog.tsx` (owns all its own search/list/
  favorite/rating state) -- `App.tsx` only gained one import, one render call, and a
  `handlePlanTrail` callback that pre-fills the existing trip form (FR-63, no new planning endpoint).
- Two more real bugs caught by advisor before this reached Pat, on top of the backend one: (1) the
  "My Favorites" tab doesn't reset on logout, so a still-selected tab plus a newly-anonymous user
  would 401 the list-effect on every keystroke -- fixed by resetting `view` to `"all"` in the same
  effect that clears `favoriteIds` when `currentUser` goes null. (2) initially considered dropping a
  manual `setTrails(filter)` call after unfavoriting as "redundant" with the list-fetching effect --
  traced through the actual dependency array first and confirmed it's *not* redundant: nothing in
  that effect's deps changes from a favorite/unfavorite action alone, so without the manual filter an
  unfavorited trail would linger in the My Favorites view until some unrelated state change
  (a tab switch, a new search) happened to trigger a refetch. Kept it, documented why in the code
  rather than removing it on the advisor's tentative suggestion without checking.
- Clean frontend build (32 modules), clean dev-server log. **Not yet confirmed in a real browser** --
  standing caveat. Retest sequence for Pat: load the page (5 trails should appear immediately, no
  search needed), search "hanging", sign in, favorite a trail, rate it, switch to My Favorites and
  confirm it's there, unfavorite it there and confirm it disappears immediately (not just after
  switching tabs), then log out and confirm nothing errors (the reset-on-logout fix).

**Confirmed by Pat: the whole sequence worked as described.** His words: "not flawless... but it
works... shows what my professor was wanting for sure." Chunk 13 is done -- built, tested (103
backend tests), verified live, and now confirmed in a real browser through the actual retest
sequence, not just a single happy-path glance. This closes out the entire "IMDb-like" next-phase arc
(auth, drive+hike combined summary, trail catalog) that started with Pat's heads-up at the end of the
2026-09-20 session.

## 2026-09-21 (cont'd) -- field guide re-check, two stale docs found and fixed

Pat asked whether there's anything else the course field guide calls for. Re-fetched the guide fresh
rather than trust an old memory summary of it (that summary explicitly said not to treat it as
exhaustive) -- real difference from just reciting what was already believed.

Most of the guide's concrete requirements already had a real, if differently-named, equivalent here:
requirements/design as versioned docs, ADRs for one-way-door decisions, tests named after requirement
IDs, "watch it fail first" (genuinely practiced all session via the advisor perturbation tests), scope
decisions/non-goals written down (`requirements.md` §1.4a). No CI / no signed commits is explicitly
addressed already in `AGENTS.md` as a stated solo-project choice, not an oversight.

Two real gaps found by actually checking the repo instead of assuming:
- `CONTRIBUTING.md` still described a team+PR+CI+branch workflow, and listed `ruff`/`mypy`/`eslint`/
  `prettier` as the toolchain -- none of that was ever real (confirmed: no `.github/`, no branches
  other than `main`, no ruff/mypy config anywhere, frontend actually uses `oxlint`). `AGENTS.md` got
  updated when the team assumption was corrected early on; `CONTRIBUTING.md` never did. Same class of
  problem as the FR-1/FR-2 and hike-map issues from earlier today, just at the process-doc level
  instead of the code level.
- `docs/roadmap.md`'s Status Log had exactly one entry, dated before chunk 1 even started ("spike not
  started") -- while `CLAUDE.md`'s Status section has actually been the real, current tracker this
  whole project. Also found `HANDOFF.md` in the same stale family (written for a hypothetical
  teammate joining, "last updated" before the solo pivot) -- not rewritten (out of scope for what Pat
  asked), but `CONTRIBUTING.md` no longer points to it as something to keep updating.

Fixed both: `CONTRIBUTING.md` rewritten to describe the actual solo, no-CI, no-branch workflow and
the real toolchain; `docs/roadmap.md` gets an explicit note that it's the original 15-week planning
artifact (kept as context, same as `docs/design.md` keeps its full unbuilt scope) and that
`CLAUDE.md`'s Status section is the real tracker, not its own Status Log. Docs-only change, no code
risk, no test suite impact.

<a id="tobler-dense-segments"></a>

## 2026-09-21 (cont'd) -- chunk 14a, two real bugs from an external audit (Codex), fixed

Pat had Codex do a read-only audit while hitting a usage limit here. 14 numbered findings plus a
handful of doc-staleness notes. Went through it carefully rather than either rubber-stamping it or
being defensive -- read the actual cited code at every claim, and reproduced the two most severe ones
directly before touching anything, same discipline as every fix this session.

- **Tobler short-segment bug, real and severe.** `_MIN_SEGMENT_M`'s "too short to measure on its own"
  branch fell back to `previous_slope`, which only gets updated in the *other* branch -- so a whole
  run of consecutive sub-5m segments (plausible on real OSM trail geometry, especially switchbacks)
  silently inherits whatever slope preceded the run, or `0.0` if the run starts at the very first
  point. Reproduced directly before fixing: same 80m climb over 400m, 4m point spacing came out at
  225s, 8m spacing at 532s -- more than double, same physical climb, only the sampling density
  differed. This directly undermines ADR-004's whole reason for existing (trustworthy slope-aware
  hiking time instead of trusting an API's own estimate).
  Fix: instead of borrowing a slope, extend the measurement window forward from the start of a short
  run until it covers enough horizontal distance to give a real one, then apply that slope uniformly
  across every sub-segment inside the run (each still gets its own aligned cumulative-time value --
  the checkpoint generator needs that). New test (`test_dense_short_segments_do_not_ignore_real_elevation_gain`)
  watched red first (assertion failed: 286.4 vs 562.4, matching the reproduction), green after the fix.
  Checked the one real-data regression this touches directly rather than trust the existing tolerance
  band hid something: the real Montrose fixture (cited as "36.8 min" in ADR-010) now computes to 36.95
  min -- effectively unchanged, that particular route doesn't have the dense-vertex problem. Recomputed
  all 5 trail-catalog trails' live durations too (geometry/distance_m/elevation_gain_m are unaffected,
  those are ORS-derived, not tobler-derived) -- Hanging Lake and Royal Arch shifted +1.9min/+1.4min
  respectively (more switchback-heavy terrain, makes sense), Blue Lakes/Montrose/Maroon barely moved.
  None of those durations were ever written verbatim into a doc, so nothing needed correcting.
<a id="naive-eta-bug"></a>

- **Naive-datetime bug, real, confirmed by reading `window.py` directly then reproducing it live.**
  `_slot_at` does `forecast.times.index(target)`, a list lookup using `==`. Python's
  `datetime.__eq__` never raises for naive-vs-aware -- it just always returns `False` -- so a naive
  `departure_at` never matched any forecast slot, and every checkpoint silently came back Unknown
  with zero error anywhere. Confirmed live before and after: same mocked "Dangerous" (weather_code 95)
  forecast, aware timestamp correctly returned severity 4, naive timestamp returned `None` pre-fix.
  One real mitigating detail worth remembering: our own frontend always calls `.toISOString()`, which
  always appends `Z` -- so this was never reachable through the actual built UI, only via a direct API
  call (curl, or the `/docs` Swagger page, which `CLAUDE.md` explicitly points people to).
  Fixed at two layers: `PlanRequest.departure_at` (`app/api/schemas.py`) now has a field validator
  that assumes UTC for a naive input rather than rejecting it or silently misbehaving -- forgiving,
  since "forgot the Z" is a completely reasonable thing for a human poking at `/docs` to do, and the
  whole system is UTC internally anyway (NFR-18). Also fixed defensively inside `window.evaluate`
  itself, so the function doesn't depend on every caller having remembered to normalize first --
  belt-and-suspenders given how severe and *silent* this failure mode is (a wrong answer, not a
  crash). Two new tests, one at the window.py unit level and one through the real HTTP endpoint with
  a mocked Dangerous forecast, both watched red first.
- **Deliberately did not fix FR-4's 7-day departure window in this pass.** Codex's finding bundled
  the naive-datetime bug and FR-4's unenforced date range together as one item; they're related but
  have different risk profiles. Designed the validator for it and stopped: comparing `departure_at`
  against literal `datetime.now()` would make `test_trips_api.py` wall-clock-fragile, because its
  fixtures (`factories.py`'s `DEPARTURE` constant, and the mocked forecast's own time window built
  from it) are deliberately fixed-reference-time, per the same "don't depend on the wall clock"
  principle the field guide itself requires -- just cutting the other way here than usual. Doing this
  properly means reworking `_plan_request` and `clear_forecast` to derive from the same now-relative
  base together, so they stay aligned, not just bolting a `now()` comparison onto the existing fixed
  fixtures and quietly breaking them the next time real time drifts. Flagged clearly as a deferred,
  scoped follow-up rather than silently skipped.
- 106 backend tests (2 new), all watched failing red first, verified live against the real running
  server for both fixes. Advisor caught a precision issue before trusting the live curl check (both
  naive/aware calls happened to return identical `worst_severity: 0` since real current weather is
  clear -- the actual discriminating field was `unknown_checkpoints`, and the *test* is the real
  evidence here, not the curl pair) -- corrected how this gets described rather than overstating what
  the manual check alone proved.
- Everything else on Codex's list (the other 12 numbered findings plus the doc-staleness notes) is
  still open, to be picked up next. Codex is being asked to re-check with an explicit account of what
  was fixed here and what was deliberately deferred (the FR-4 range check specifically), so it
  doesn't just report the same open items back as new ones.

## 2026-09-21 (cont'd) -- chunk 14b, NFR-4 + FR-25 + FR-28 (Codex findings #5, #13)

Pat hit his Codex usage limit and asked me to keep working down the list alone. Realized while
reading the design spec that these two findings are the same underlying fix: NFR-4 says a weather
outage should "degrade results with clear labels," and "clear labels" *is* FR-25's data quality
field -- can't really do one without the other.

- `open_meteo.Forecast` gained a required `fetched_at` field -- set to "now" for a fresh fetch
  (`_parse_forecast`), set to the *cache row's own* `fetched_at` for a cache hit
  (`forecast_service._deserialize`). Four call sites across app/ and tests/ needed updating; missed
  `factories.py`'s `clear_forecast` on the first pass (multi-line construction, my grep only matched
  single-line patterns) -- caught immediately by the full suite run, not by a second careful look.
- `forecast_service.get_forecasts` now catches `ProviderError` around the live-fetch step and returns
  `None` for the affected coordinates instead of letting it propagate -- cells already served from
  cache are unaffected by an outage on the cells that still needed a live fetch. `window.evaluate` now
  accepts `Forecast | None` and treats `None` exactly like "no usable slots" (severity=None,
  data_quality=UNAVAILABLE), reusing FR-56's already-existing Unknown machinery rather than inventing
  a new failure path. `trips.py`'s existing `except ProviderError -> 502` handler still exists and is
  now correctly scoped to only ever fire for *routing* failures, matching NFR-4's exact wording
  ("except for routing, which is required") -- didn't need to change, just stopped being reachable
  from the weather side.
- `data_quality` (NATIVE_15/INTERPOLATED/UNAVAILABLE) computed by comparing the worst slot's time
  against a real `datetime.now(UTC) + 48h` horizon -- per ADR-009's earlier finding that this horizon
  isn't detectable from the response data itself, only from the documented constant. Built the
  NATIVE_15/INTERPOLATED test deliberately relative to a real `_NOW` snapshot, not the file's existing
  fixed `_BASE`, for the same reason FR-4's range check was deferred earlier today -- comparing
  against literal wall-clock now needs wall-clock-relative test data, not a frozen one.
  Skipped HOURLY_FALLBACK (the fourth label design.md specifies) -- that requires the NWS fallback,
  which is cut/stretch, not built. Noted in the code as specified-but-not-built, same pattern as
  other cut features throughout this project.
- Every new/changed test watched failing red first, including two caught by advisor before being
  trusted: (1) perturbed `data_quality`'s branch directly (hardcoded it to always return NATIVE_15)
  to confirm the INTERPOLATED test wasn't accidentally vacuous -- it wasn't, went red correctly.
  (2) advisor caught that `forecast_fetched_at`'s test never actually exercised the cache-hit code
  path (`_deserialize`) at all -- only the fresh-fetch path was tested, and a wrong `datetime.now()`
  there would have passed every existing test silently, on what's the *common* path once the cache is
  warm. Added a dedicated cache-hit test (insert a real DB row with a known old `fetched_at`, confirm
  it comes back unchanged, not refreshed) and watched that one fail red first too.
  Also verified `INTERPOLATED` isn't just a synthetic-test artifact: a real live plan request 3 days
  out returns `INTERPOLATED` on every checkpoint (72h > the 48h horizon); the existing near-term
  default still returns `NATIVE_15` -- confirmed both sides of the real boundary live, not assumed
  from the unit test alone.
- Frontend: surfaced `partial_data` and `data_quality` in the timeline for the first time (Codex
  finding #1 -- both fields existed in the response all along and were silently unused). A small flag
  next to the severity label, shown only for the *quiet* cases (partial data, or interpolated) --
  UNAVAILABLE isn't flagged separately since severity already reads "Unknown" for that case.
- 113 backend tests (7 new since the last update), clean frontend build. Next: batch the smaller
  frontend findings (#9 blank-coords-as-0, #11 cross-account rating leak, #12 stale search responses,
  #14 keyboard access) together since they share a build/verify cycle, per advisor's pacing note --
  not every remaining item deserves the same ceremony as this one did.

## 2026-09-21 (cont'd) -- chunk 14c, frontend batch (Codex findings #9, #11, #12, #14)

- **#9, blank coordinates submitting as 0**: `handleSubmit` used raw `Number(originLat)` instead of
  the already-computed, already-correct `originPoint`/`destinationPoint` (which go through `toPoint()`
  and correctly treat `""` as "nothing entered"). Same bug existed a second time in the hike leg's
  origin. Fixed both to use the validated points directly, plus an explicit guard rejecting the
  submit before any request goes out if either is missing. Backend defense-in-depth: `Point.lat`/`lon`
  now have real geographic range constraints (`Field(ge=-90, le=90)` / `(ge=-180, le=180)`) -- watched
  red first, then added a second test for longitude specifically after advisor pointed out the first
  test only covered latitude (the exact "only tested one side of a symmetric bound" gap from the star
  rating lower-bound miss earlier today).
- **#11, myRatings cross-account leak**: `myRatings` is now cleared in the same effect that already
  resets `favoriteIds`/`view` on every `currentUser` change, not just cleared on unmount.
<a id="frontend-stale-search"></a>

- **#12, stale search responses**: both `PlaceSearch` and `TrailCatalog`'s debounced search effects
  now use a `cancelled` closure flag, set by the effect's own cleanup, so a slower earlier request
  can't overwrite a faster later one's results if it resolves after the newer request has already
  started. Clearing the debounce *timer* alone (the old code) doesn't cancel a request that's already
  in flight by the time a newer one starts.
<a id="frontend-keyboard-accessibility"></a>

- **#14, keyboard accessibility**: `PlaceSearch`'s results and `StarRating`'s interactive stars are
  now real `<button>`s instead of `<span onClick>`/`<li onMouseDown>`.
  Caught a real bug in my *own* first attempt at this fix, by advisor: the first version kept
  `onMouseDown` as the selection handler on the new button. `onMouseDown` doesn't fire on keyboard
  activation at all -- a keyboard Enter/Space on a button fires `click` directly, skipping mousedown
  entirely -- so that version would have been focusable but functionally dead on Enter, the exact
  NFR-14 failure being fixed. Also had to rework how the dropdown closes: the original approach
  delayed closing on blur with a `setTimeout` so a mouse click could register before the list
  unmounted, but a naive "close immediately on blur" replacement would have unmounted a result button
  the instant Tab moved focus toward it (native blur fires immediately on Tab), making it unreachable
  by keyboard at all. Settled on the standard pattern: one `onBlur` on the whole widget's container,
  checking `event.relatedTarget` against the container to tell "focus moved elsewhere inside this
  component" (don't close) from "focus actually left" (close) -- correctly supports both Tab
  navigation into a result and a plain click-away-to-dismiss.
- **Honest limitation, stated plainly rather than glossed over**: all four of these are build-clean
  and reasoned-through, but none are browser-verified -- there's no headless-browser tool available
  here, same standing limitation as every frontend chunk this project. Advisor flagged this directly:
  a clean `npm run build` isn't evidence these actually behave correctly, especially the keyboard
  fix, which is specifically the kind of thing that only shows up by actually tabbing through the
  page. Flagging for Pat/Codex to verify, not claiming it as done.
- 115 backend tests (2 new), clean frontend build. Next: #6 (retry doesn't catch `ConnectError`) and
  #10 (FR-7's missing 12-hour driving cap) -- both quick, testable backend fixes, per advisor's
  suggested order. #7 (concurrent DB races) gets brought back to Pat as a scoped cost/benefit
  question rather than silently built -- advisor's read is that the realistic trigger for a solo demo
  is a double-clicked button, not concurrent users, and the fix touches four call sites either way.

<a id="driving-duration-limit"></a>

## 2026-09-21 (cont'd) -- chunk 14d, retry + FR-7 driving cap (Codex findings #6, #10)

<a id="provider-retry-connect-error"></a>

- **#6**: confirmed the exact claim directly (`issubclass(httpx.ConnectError, httpx.TimeoutException)`
  -> `False`) before touching anything -- they're siblings under `httpx.RequestError`, not parent/
  child, so `except httpx.TimeoutException` genuinely never caught a connection failure. No dedicated
  test file existed for `retry.py` itself (only indirect coverage through its two callers, and only
  for the status-code retry path, never the exception path) -- added one. Watched the two new
  `ConnectError` tests fail red (raw exception propagated) while the regression-guard tests
  (`TimeoutException`, a retryable status code) already passed, confirming those weren't accidentally
  broken too. Fixed by broadening the except clause to `httpx.RequestError`, the real common parent of
  every transport-level failure.
- **#10**: FR-7's driving half was never built -- `trip_planner.py`'s own comment already admitted
  this. Hiking's check is on distance and happens before the travel-time model runs (bails early,
  cheap); driving's limit is on *duration*, which doesn't exist until `driving.cumulative_times` has
  already run, so the check has to land right after that instead. Real bug this session's own test-
  writing caught before the fix even landed: the first version of the test took nearly 11 seconds to
  run and I didn't understand why until I realized it was because the exception wasn't being raised
  yet, so the (deliberately too-long) synthetic route fell all the way through to real checkpoint
  generation and a genuine live Open-Meteo fetch -- a real violation of CONTRIBUTING.md's "never call
  live APIs in tests" rule, but only as a *symptom* of the bug not being fixed yet, not a separate
  problem with the test itself. After the fix, the same test bails in 0.09s, matching the existing
  hiking test's speed -- confirms the early-exit actually works, not just that the exception type is
  right.
- 120 backend tests (5 new). Live-verification skipped for #10 specifically and said so rather than
  faked -- reproducing a real 13-hour drive live would mean an enormous real route and real ORS quota
  for no real additional confidence beyond what the controlled unit test already gives; not every fix
  this session needs a live curl to be trustworthy, and pretending to do one adds nothing.
- **#7 (concurrent DB check-then-insert races) deliberately not built.** Real, but the fix means
  either `ON CONFLICT` handling in Postgres or catching `IntegrityError` at four call sites
  (`forecast_service.py`, `trails.py` rating and favoriting, `auth.py` registration), and for a
  single-user course-project demo the realistic trigger is a double-clicked button, not concurrent
  users. Bringing this back to Pat as a real cost/scope question rather than absorbing the decision
  silently -- see the end-of-session summary.

## 2026-09-21 (cont'd) -- chunk 14e, Pat's call on #7 + the rest of the list

Pat's call on #7: leave it, but record it so it doesn't get silently forgotten -- recorded as
**ADR-022** (`docs/decisions.md`), framed as a field-guide "K4": a chosen, named simplification with
an understood blast radius, not an oversight. Then continued down the remaining smaller items myself
per Pat's instruction ("you can do the smaller ones").

- **#8, stale plan response (frontend race)**: picking a new trail, dragging a map pin, or toggling
  "continue with a hike" while a `planTrip()` request was still in flight could let that stale
  response land *after* the newer selection and overwrite it with results for the wrong trip. Fixed
  with a generation-counter pattern: `requestGenerationRef` (a `useRef`) bumps on every action that
  invalidates in-flight work; `handleSubmit` captures its own generation number at the start and
  checks it's still current after each `await` before touching state, including inside `catch`.
  Caught my own bug before shipping: I first gated the `finally` block's `setLoading(false)` on the
  generation match too, then realized that's wrong -- the submit button is `disabled={loading}`, so
  `handleSubmit` can never race against *itself*; only a trail-pick or map-click can bump the
  generation mid-flight without starting a new submission, and in that case nothing else would ever
  clear `loading` either, leaving the spinner stuck forever. Made `finally`'s `setLoading(false)`
  unconditional.
  Advisor then caught three more call sites I'd missed, all clearing `setHikeResult(null)` directly
  instead of going through the invalidation helper: the "continue with a hike" checkbox's `onChange`,
  the hike-destination `PlaceSearch`'s `onSelect`, and both hike-destination lat/lon `onBlur` handlers.
  Fixed all three (plus the checkbox, which I'd missed for the same reason), refactoring the two
  `onBlur`s to share a new `clearStaleHikeResult()` helper. Swept the whole file afterward for every
  `setDriveResult(null)`/`setHikeResult(null)` call site to confirm each one now pairs with an
  invalidation call. Same honest limitation as the rest of this session's frontend work: build-clean,
  reasoned through carefully, but not browser-verified -- no headless-browser tool here.
- **Timezone column type, declined.** I'd flagged a mismatch between `models.py`'s bare
  `Mapped[datetime]` columns and the migrations' explicit `sa.DateTime(timezone=True)`, and was about
  to "fix" it by adding explicit `DateTime(timezone=True)` everywhere in the ORM layer. Advisor talked
  me out of it before I touched anything: the migrations already create the columns correctly, this
  project's `alembic/env.py` says outright that migrations are hand-written and `autogenerate` never
  actually runs against these models, so the ORM annotation and the real column type never round-trip
  against each other and never can drift apart in a way that produces a wrong value. Changing six
  column definitions to fix nothing observable is exactly the kind of churn AGENTS.md argues against.
  Understood and declined -- recording it here specifically so it doesn't get rediscovered and
  "fixed" again in a future session without this context.
- **Sub-2-minute-total-trip checkpoint edge case, documented not fixed.** `checkpoints.py`'s
  `_target_times()` drops a checkpoint within `_NEAR_DUPLICATE_S` (2 minutes) of the destination as
  redundant with it (design.md §4.3's intent: don't show two checkpoints 30 seconds apart). For a trip
  whose *entire* duration is under 2 minutes, that rule fires against the seq-0 start checkpoint
  itself -- `targets` starts as `[0.0]`, the destination gets appended, and if the destination is
  under 2 minutes past `0.0`, the near-duplicate check deletes the `0.0` entry, leaving only the
  destination. The result: a real conflict with FR-17's literal wording ("a checkpoint at the start...
  and at the destination") for this one narrow case, not a crash and not wrong data -- just one fewer
  checkpoint than the spec's plain-English description promises. Advisor's call, which I agree with:
  this is a spec ambiguity to name, not a bug to silently code around (deleting the near-duplicate
  rule for short trips would just create the "two checkpoints 30 seconds apart" problem it exists to
  prevent, for trips at the boundary). No real route in this project is anywhere close to 2 minutes
  end to end, so leaving this documented rather than special-cased.
<a id="forecast-days-coverage"></a>

- **#4, Open-Meteo's `forecast_days` under-covers a full 7 days from *now*.** Confirmed live before
  touching anything, per advisor's explicit instruction not to assume: two direct `urllib` calls
  against the real Open-Meteo API at `2026-09-20T22:51` UTC. `forecast_days=7` returned coverage only
  through `2026-09-26T23:45` -- Open-Meteo anchors the window to *today's midnight*, not to the
  request's timestamp, so a request made any time after 00:00 comes up short of a genuine 7 days from
  now. `forecast_days=8` returned coverage through `2026-09-27T23:45`, past "7 days from now"
  (`2026-09-27T22:51`) with real margin. Changed `open_meteo.py`'s `_FORECAST_DAYS` from 7 to 8, and
  updated the two doc references in `data-sources.md` that quoted the old value. Added
  `test_forecast_days_requests_8_not_7` to `test_open_meteo_provider.py`, watched it fail red against
  the un-fixed value (`assert 7 == 8`) before restoring the fix. Live-verified end to end against the
  real running server afterward: a hiking plan departing `2026-09-27T20:00:00Z` (7 days out from
  today) came back with `unknown_checkpoints: 0` -- exactly the request shape that used to fall
  outside coverage.
  Two residual gaps, both smaller-magnitude than what this fix closes, neither chased further:
  (1) a *fresh* fetch made in the last ~15 minutes before midnight can still fall a few minutes short
  of a genuine 7-days-from-now, since the margin shrinks continuously across the day and goes slightly
  negative right at the end. (2) A more consequential one advisor caught by checking the cache path,
  not just the fresh-fetch path I'd live-verified: `forecast_service.py`'s `_CACHE_TTL` is 60 minutes,
  so a fetch made late on day D (anchored to D's midnight) can still be served, un-refetched, to a
  request arriving up to an hour into day D+1 -- and that request's own "7 days from now" has already
  rolled forward a full calendar day relative to what the cached fetch's window covers, a gap much
  larger than "a few minutes."
  **Correction (chunk 14g): this whole accounting was still too small.** Codex's third audit pass
  supplied a case neither (1) nor (2) above covers: it's not just about whether the *departure
  instant* falls within coverage -- the trip has its own duration (up to FR-7's 12h driving cap) and
  the weather window needs +-15min past the last checkpoint too. Worked out the real worst case: any
  fetch made after roughly 11:30 that day, paired with a near-maximal-length trip departing 7 days
  later, leaves the trip's *tail* -- up to ~12 hours of it -- outside coverage, not minutes. See chunk
  14g below for the full corrected reasoning and the updated `open_meteo.py`/`data-sources.md` comments.
  Didn't chase either with `forecast_days=9` (or a cache-invalidate-at-
  midnight rule): NFR-4's graceful degradation (an Unknown checkpoint, already built this session)
  already covers whatever remains without a crash or wrong data, and the live verification above
  only exercised the fresh-fetch path, not this cache-crossing-midnight case specifically.
- 121 backend tests (1 new since chunk 14d), full suite green.
- **README.md** and **NFR-11** also closed out this session: `README.md`'s "Getting started" section
  still said the application code hadn't been written yet and described a `docker compose up --build`
  that starts a nonexistent worker and the frontend (frontend runs separately via `npm run dev`, not
  in Docker) -- corrected to match `CLAUDE.md`'s already-accurate running instructions. Its doc map
  also still pointed to `HANDOFF.md` as "start here," a file frozen at 2026-09-15's planning-time
  status -- repointed to `CLAUDE.md` (the file that's actually kept current) and added a one-line
  "superseded for current status" note at the top of `HANDOFF.md` itself, rather than rewriting its
  content (background/pitch sections 1-4 are still accurate; only the status/next-steps sections
  needed the flag). NFR-11 (rate limiting) isn't built and wasn't listed as cut anywhere, which was
  itself the gap Codex's audit named -- added it to `requirements.md`'s cut list rather than building
  real throttling infrastructure, since that's a scope addition, not a "smaller" fix.

**Advisor pushed back on the closing claim above before I'd finished checking it, and was right to.**
Two real gaps in a "every item is fixed/declined/flagged" sentence I'd already written into three
files:

1. `requirements.md` still listed **FR-4** as fully Built while chunk 14a's own note said its 7-day
   range enforcement is unimplemented -- exactly the class of doc/code mismatch this whole audit
   started from. Fixed: FR-4 moved out of the Built list into its own "Built, partially" note (the
   naive-datetime half is genuinely built; the range-enforcement half is deliberately deferred, with
   the same reasoning chunk 14a already worked out -- a wall-clock check needs `test_trips_api.py`'s
   fixtures reworked first, not a rushed bolt-on).
2. I'd never actually re-read Codex's original numbered list against my own work item-by-item --
   just recalled it from memory across a long session, the exact failure mode this whole audit was
   about. Re-read the real paste from the pre-compaction transcript and checked every number:

   | # | Finding | Disposition |
   |---|---|---|
   | 1 | `partial_data`/`data_quality` silently ignored by the frontend | Fixed, chunk 14b |
   | 2 | Tobler short-segment slope bug | Fixed, chunk 14a |
   | 3 | Naive-datetime silently mishandled | Fixed, chunk 14a (the FR-4 *range* half of this finding is separate -- see above) |
   | 4 | `forecast_days=7` doesn't cover a real 7 days from now | Fixed, this entry |
   | 5 | Weather-provider outage discards the route (NFR-4) | Fixed, chunk 14b |
   | 6 | Retry doesn't catch `ConnectError` | Fixed, chunk 14d |
   | 7 | Concurrent DB check-then-insert races | Deliberately not fixed -- ADR-022, Pat's explicit call |
   | 8 | Stale plan response after trail/pin change mid-flight | Fixed, this entry |
   | 9 | Blank coordinates submitted as `(0,0)` | Fixed, chunk 14c |
   | 10 | 12-hour driving cap missing | Fixed, chunk 14d |
   | 11 | Rating survives switching accounts | Fixed, chunk 14c |
   | 12 | Stale debounced search responses | Fixed, chunk 14c |
   | 13 | FR-25/FR-28 missing from the response model **+** frontend omits condition/precip/worst-slot time (FR-23) | Response-model half fixed chunk 14b; the FR-23 frontend display half was genuinely still open until caught here -- see below |
   | 14 | Keyboard accessibility (search results, star ratings) | Fixed, chunk 14c |

   Plus the "maintenance and scope" list at the end of the audit: `README.md`/`HANDOFF.md` staleness
   (fixed, this entry), the timezone column mismatch (declined, see above), NFR-11 (marked Cut, see
   above), the sub-2-minute checkpoint case (documented, see above).

   **#13's frontend half was real and unfixed.** `CheckpointWeatherOut` already carries `weather_code`,
   `precip_rate_mm_h`, and `worst_slot_at` (FR-23 requires all three be reported) -- chunk 14b's fix
   only added `data_quality`/`forecast_fetched_at` and wired *those* into the timeline; `weather_code`
   and `precip_rate_mm_h` were in the response all along but the frontend never rendered them, and
   `worst_slot_at` (which can differ from a checkpoint's ETA by up to 15 min -- it's the worst of the
   three sampled slots, not necessarily the ETA slot) was never shown at all. Fixed properly, not
   silently patched over the earlier overclaim: added `weatherCodeLabel()` to `lib/severity.ts` (a WMO
   code -> plain-English table covering exactly the codes `severity.py` actually scores, so it can't
   drift silently out of sync with what the backend recognizes) and `formatPrecipRate()` to
   `lib/units.ts` (mm/h -> in/h, same conversion-boundary pattern as every other unit in that file).
   Timeline table gained Condition and Precip columns; the worst-slot time, when it differs from ETA,
   shows as a tooltip on the Condition cell rather than a whole extra column, since it matches ETA in
   the common case. Live-verified the field values render sensibly against a real response (`weather_code:
   0` -> "Clear", `precip_rate_mm_h: 0.0` -> "None") -- same honest limitation as every other frontend
   change this session: build-clean and logically checked against real data, not browser-verified (no
   headless-browser tool here).
3. The residual-gap sentence about `forecast_days=8` (above, in the #4 writeup) also got corrected in
   the same pass -- it originally understated the cache-path worst case.

121 backend tests (unchanged, this batch was doc + frontend-only), clean frontend build, full 14-point
list now genuinely accounted for -- fixed, explicitly declined with recorded reasoning, or explicitly
flagged (ADR-022), not "probably fine, closing the loop from memory."

**A second advisor pass, on the #13 frontend fix specifically, caught three more real things:**
(1) `weatherCodeLabel`'s comment claimed its table covered "exactly the codes severity.py scores" --
false: `severity.py`'s `_WEATHER_CODE_SEVERITY` has no entries for codes 1/2 (mainly clear/partly
cloudy), but the frontend table labels them anyway (reasonably -- Open-Meteo returns them, the
backend scores them 0 via its `.get(code, 0)` default, and "Mainly clear" beats "Weather code 1").
The label table itself was fine; the comment asserting a sync invariant that wasn't real was the bug
-- reworded to say what's actually true. (2) `formatPrecipRate`'s 2-decimal inches rounds a real
light-drizzle rate (~0.04 mm/h) to "0.00 in/h", reading as "none" when it isn't -- bumped to 3
decimals. (3) `worstSlotTimeTitle` compared `eta`/`worst_slot_at` as raw ISO strings -- worked in the
live check (both `Z`-suffixed, identical), but is real string equality on a timestamp, one fractional-
second or offset-format difference away from a silent false negative (a missing tooltip, not wrong
data -- low stakes, but not correct). Switched to comparing `Date.parse()` values. All three
re-verified by a clean rebuild; still not browser-verified (no headless-browser tool here) -- flagging
that explicitly for Pat, same as every other frontend change this session, rather than letting the
backend-only live-verification implicitly cover work it didn't actually check.

<a id="tobler-hairpin-regression"></a>

## 2026-09-21 (cont'd) -- chunk 14f, Codex's second-audit finding: the Tobler merge-window bug wasn't fully fixed

Pat ran Codex's re-audit as planned. Datetime fix: cleared outright ("Naive, Z-suffixed, and equivalent
-06:00 timestamps all returned severity 4 with zero unknown checkpoints"). Original Tobler fix (chunk
14a's short-segment fix): also cleared -- Codex reproduced the straight 400m/80m climb at 568.9s (4m
spacing) vs 562.1s (8m spacing), close enough to be the same real climb measured two ways, and
confirmed Montrose unchanged at 36.95 min, matching this session's own figure exactly.

**But chunk 14a's fix had a second, real bug of its own, caught by Codex's own reproduction, not by
anything checked here first.** `tobler.py`'s merge-window logic (the fix for the *first* bug) measured
the window's width -- and the slope across it -- using the straight-line (haversine) distance between
the window's start and end points, not the actual path walked between them. Fine on a straight
segment, where the two distances coincide (which is exactly why chunk 14a's own straight-geometry
regression test passed and never caught this). Wrong on a bend: a hairpin's endpoints sit much closer
together than the path connecting them, so the identical real elevation change over that shorter
apparent distance reads as an artificially steep slope, and Tobler's function makes artificially steep
terrain artificially (and wrongly) slow. Codex reproduced it directly: identical 12.12m path distance
and 2.42m ascent took 17.45s in a straight line versus 67.86s around a hairpin -- same real climb, 4x
the time, purely from the bend.

Fixed by accumulating each sub-segment's own length as the merge window extends (`path_km`,
`segment_lengths_km` in `tobler.py`), instead of recomputing the straight-line endpoint-to-endpoint
distance on every iteration -- that accumulated length is then used both for the 5m-threshold check
and the slope calculation, and reused directly (not recomputed) for the final per-sub-segment timing
loop, which is also a small efficiency win (one haversine call per segment instead of two).

Added `test_hairpin_bend_does_not_appear_artificially_steep` to `test_tobler.py`, per Codex's own
explicit ask ("the new test only covers straight geometry"). Built two synthetic 3-point geometries
with a `_bearing_offset` helper (flat-earth approximation, fine at meter scale) -- one straight
(two collinear northward legs), one a hairpin (same two leg lengths, second leg reverses course) --
both with identical total path distance and identical total elevation gain.

**First version of this test was itself wrong, caught by advisor, not by anything checked here
first.** The hairpin's second leg used `bearing_deg=180` (a full U-turn) -- run against the unfixed
code, that version came out with the hairpin *faster* than straight (4.33s vs 17.53s), backwards from
Codex's own reported direction (67.86s vs 17.45s, hairpin *slower*). I'd noticed the mismatch and
waved it off as "approximate mental arithmetic" instead of chasing it -- wrong call. Advisor re-derived
it: `cos(180°) = -1` exactly and `sin(180°) ≈ 1.2e-16`, so a full-reversal second leg lands back on the
start point closely enough that `haversine_km`'s internal `asin(sqrt(a))` rounds to *exactly* 0.0 in
floating point -- confirmed directly (`haversine_km(...)` on that exact geometry prints `0.0`). That
zero then trips the function's *other* guard (`elev1 is None or elev2 is None or path_km == 0: slope =
0.0`, i.e. "treat as flat"), not the steep-slope bug this test was supposed to exercise. A fix that
only special-cased exactly-coincident endpoints while still using straight-line distance for an
ordinary bend would have passed that version of the test and left Codex's real case broken.

Fixed the test itself: second leg's bearing changed from 180 to 150 (a sharp turn, not a full U-turn),
giving a small but genuinely nonzero endpoint distance (~1.57m against a 6.06m path -- confirmed
directly via `haversine_km`, not assumed). Added a floor to the geometry self-check
(`0.0005 < endpoint_km < path_km * 0.5`) so a future degenerate case fails the self-check loudly
instead of silently testing the wrong branch again. Re-ran red against the unfixed code with the
corrected bearing: **43.58s hairpin vs 17.53s straight** -- hairpin genuinely slower this time,
matching Codex's own direction. Green after restoring the real fix (backed up to a temp file before
reverting it for the red check, restored after, never left half-applied); rest of `test_tobler.py` (including
the straight-geometry and dense-short-segment tests from chunk 14a) stayed green throughout, confirming
none of this regressed the first fix.

Live-rechecked the real Montrose fixture post-fix: still 36.95 min, unchanged (gentle terrain, no real
hairpins). Re-ran all 5 trail-catalog trails' live out-and-back durations through the real running
server as a sanity check (Blue Lakes 161.0 min, Hanging Lake 135.5 min, Maroon Bells 90.4 min, Montrose
95.8 min, Royal Arch 105.2 min) -- none of these have ever been cited verbatim anywhere in the docs
(only geometry-derived distance/elevation figures were, e.g. ADR-018's "3.88km/431m gain" for Blue
Lakes), so nothing needed correcting, same pattern as chunk 14a's own Montrose check.

122 backend tests (1 new), full suite green. FR-4's date-range check remains the one item Codex itself
explicitly reconfirmed as still deferred -- consistent with this session's own accounting, not a new
finding.

**Lesson worth keeping**: noticing a result that contradicts an external report's direction and
writing it off as "approximate arithmetic" instead of chasing it is exactly how a wrong test would
have shipped here. The fix itself was right the whole time; the first version of its regression test
wasn't testing what it claimed to, and only advisor re-deriving the actual floating-point behavior
caught it -- a passing (well, correctly-failing-red) test isn't proof it's failing for the reason
claimed.

Next up per Pat's plan: send this back to Codex for a final check.

## 2026-09-21 (cont'd) -- chunk 14g, Codex's third audit pass: four real gaps in earlier fixes

Pat forgot to tell Codex about the full audit history on the second pass, so this third pass reviewed
everything fresh. Cleared outright: the corrected hairpin fix (17.449s both routes now), the dense-
point climbing test, Montrose. Also re-confirmed as still correct: naive timestamps, weather-outage
degradation, connection retries, blank-coordinate rejection, the driving-duration cap, stale place-
search responses, keyboard-operable search/rating buttons. Also re-confirmed as already-known,
deliberately-not-fixed: ADR-022's DB races, FR-4's range enforcement, NFR-11 cut, the ORM timestamp
mismatch, the sub-2-minute checkpoint ambiguity.

**The forecast_days=8 gap was NOT just a re-confirmation -- Codex's example exposed a real hole in
the earlier accounting, caught by advisor, not by Codex being told it was already known.** Codex's
own example (a fetch at 23:00, departure seven days later at 23:00, a two-hour trip) doesn't match
either residual case documented in chunk 14e (a fresh fetch in the last ~15 min before midnight, or
the cache-crossing-midnight case) -- 23:00 is neither. The real gap in the earlier reasoning: it only
ever checked whether the *departure instant* falls within coverage, never the trip's own duration (up
to FR-7's 12h driving cap) plus the +-15min window past the last checkpoint. Worked out the actual
worst case: any fetch made after roughly 11:30 that day, paired with a near-maximal-length trip
departing 7 days later, leaves up to ~12 hours of the trip's tail outside coverage -- not minutes.
Corrected `open_meteo.py`'s comment, `data-sources.md`, and chunk 14e's entry above to say so. Still
no code change (advisor's explicit call, agreed with): NFR-4's graceful degradation already covers
whatever the fetch pattern misses, and closing this for every time-of-day/duration/cache-age
combination would mean requesting well past 7 extra days for a case that's already handled safely.

Four real gaps found, all fixed this pass:

<a id="frontend-stale-plan-response"></a>

- **#8's invalidation was incomplete.** The generation-counter fix (chunk 14e) covered catalog picks
  and map clicks, but not the mode/pace/out-and-back/departure-time controls -- Codex reproduced
  each: change one while a plan is in flight, and the stale response for the old settings still lands
  and displays. Root cause: those four `onChange` handlers never called `invalidateInFlightRequest()`
  at all, confirmed by direct inspection before touching anything (`grep`-checked every `onChange` in
  the form). Fixed by wiring all four in, matching the granularity already established for
  `hikeDestination` changes: mode and departure invalidate both legs (`clearStaleResult()` -- mode
  changes the whole plan type, and departure shifts both the drive's ETAs and, transitively, the
  hike leg's departure, which is derived from the drive's arrival); pace and out-and-back only ever
  affect whichever leg is actually hiking, so a new `clearStaleHikingOptionsResult()` helper picks
  `clearStaleHikeResult()` when `mode === "driving"` (only the chained hike leg cares) or
  `clearStaleResult()` otherwise (mode itself is "hiking", so the primary plan *is* the hiking result).
<a id="frontend-account-switch-mutation-race"></a>

- **A second, separate stale-response race in `TrailCatalog.tsx`.** `handleRate`/`handleToggleFavorite`
  both `await` their mutation and then write results unconditionally -- no check that the signed-in
  account was still the one that started the request. Reproduced by Codex: account A rates a trail
  slowly, logs out, account B logs in before the response lands, and A's rating/favorite writes into
  B's displayed state. This is a different bug from the earlier "`myRatings` doesn't reset on account
  switch" fix (chunk 14c) -- that one covers the ordinary logout/login sequence; this one is a request
  that's *still in flight* when the account changes underneath it, the same class of race #8 fixes for
  `planTrip()`, just never applied here. Fixed with the same pattern: a `currentUserRef` that mirrors
  `currentUser` live (a plain closure over `currentUser` is frozen at the render that created the
  handler, so it can't tell "has the account changed since"), captured as `requestedBy` at the start
  of each handler, checked against `currentUserRef.current` after each `await` before writing state.
  `finally`'s `setBusyTrailId(null)` stays unconditional -- same reasoning as `handleSubmit`'s
  `setLoading(false)`: nothing else would ever clear a stuck busy-state for that specific trail if it
  were gated instead.
- **FR-28's retrieval time reached the frontend's types and never got rendered.** `forecast_fetched_at`
  has traveled correctly through the backend and `types.ts` since chunk 14b -- confirmed by `grep`,
  it really was only ever referenced in the type definition, nowhere in `App.tsx`. NFR-7 explicitly
  requires "every forecast shown includes its data quality label and retrieval time"; the data-quality
  label was shown (chunk 14b), the retrieval time wasn't. Folded into the existing Condition-cell
  tooltip (renamed `worstSlotTimeTitle` -> `conditionTooltip`, now reports both retrieval time and
  worst-slot time in one hover) rather than a 9th timeline column -- the table just settled at 8 and
  Pat confirmed it looked right, so adding more permanent width felt like the wrong tradeoff versus
  a tooltip, the same choice already made for worst-slot-time and partial-data in chunk 14e.
<a id="data-quality-anchor"></a>

- **`data_quality` was anchored to evaluation time, not fetch time -- a real logic bug, not just a
  missing feature.** `window.evaluate()` compared the worst slot's time against `datetime.now(UTC) +
  _NATIVE_HORIZON` -- the moment the code happened to run, not `forecast.fetched_at`, when the data
  was actually retrieved from Open-Meteo. Consequence, reproduced by Codex: the exact same cached
  forecast, re-evaluated 45 minutes later with no new fetch, silently flipped from INTERPOLATED to
  NATIVE_15 -- real time passing doesn't improve the resolution of data that's already sitting in the
  cache unchanged; the data's actual native-vs-interpolated status was fixed the moment it was fetched.
  The old code's own comment asserted this was deliberate ("how far... from the moment of evaluation,
  not from whenever this forecast happened to be fetched") -- that reasoning itself was the bug, not
  just the code. Fixed the anchor (`worst.at <= forecast.fetched_at + _NATIVE_HORIZON`) and the
  comment. Added `test_data_quality_is_anchored_to_when_the_data_was_fetched_not_to_evaluation_time`:
  built a forecast fetched 1 hour ago, for a slot 30 minutes past the 48h horizon *measured from that
  fetch* but still within 48h of *right now* -- the exact shape of Codex's reproduction, chosen so the
  buggy anchor and the correct anchor provably disagree regardless of exact test-run timing (worked
  through the margin by hand: real `now()` is always >= the test's `_NOW_FLOOR` reference by
  construction, so the buggy code's classification can't flip to the right answer by accident).
  Watched it fail red (`NATIVE_15` instead of the expected `INTERPOLATED`) before applying the fix.
  The existing `test_fr25_...` boundary test stayed green throughout -- it uses `fetched_at≈now()`
  (a fresh-fetch scenario), where the two anchors happen to coincide, so it was never positioned to
  catch this in the first place.

123 backend tests (1 new), clean frontend build (tsc + vite), full live re-verification against the
running server (rebuilt the api container to pick up the window.py fix; a real response now carries
a real `forecast_fetched_at` and `data_quality: NATIVE_15` for a near-term departure, matching the
fixed anchor). Sent back to Codex once more, per Pat's standing plan.

## 2026-09-21 (cont'd) -- chunk 14h, Codex's fourth audit pass: one real bug, one more of the same class

Codex confirmed all four of chunk 14g's fixes hold under independent reproduction (mode/pace/departure/
out-and-back invalidation, the account-switch guard on rate/favorite mutations, the retrieval-time
tooltip, and `data_quality` no longer drifting with evaluation time), plus the corrected hairpin fix.
One real bug remained, and it's the *same class* as chunk 14g's #2 (the rate/favorite account-switch
race), just on a different request in the same file that #2's fix didn't reach.

<a id="frontend-account-switch-effect-race"></a>

- **`TrailCatalog.tsx`'s `listFavorites()` effect had no cancellation guard at all** -- found by Codex,
  confirmed by direct inspection before touching anything: the `useEffect` keyed on `[currentUser]`
  that fetches the favorites list (for both "My Favorites" and the favorite-button state in "All
  Trails") returned no cleanup function, unlike the debounced search effect immediately below it in
  the same file, which already has the `cancelled`-flag pattern. Codex's reproduction: account A's
  favorites start loading, A logs out, B signs in and gets an (correctly) empty list -- then A's
  delayed response lands anyway and applies A's favorites as B's. Worse than a display glitch: B's
  favorite button for one of A's trails would then read "★ Favorited" when B never favorited it, so
  clicking it sends `unfavoriteTrail` instead of `favoriteTrail` -- a wrong mutation, not just a wrong
  display. Fixed with the identical `cancelled`-flag pattern already proven in the sibling search
  effect in this same file (and in `PlaceSearch.tsx`) -- a `let cancelled = false` closure variable,
  checked before both `setFavoriteIds` calls (success and the catch-branch fallback), flipped to
  `true` in the effect's cleanup function so React runs it before the next `currentUser` change starts
  a new fetch.
  Swept the frontend before considering this done, specifically because this is now the *second*
  unguarded-async bug found in `TrailCatalog.tsx` alone (chunk 14g's #2 covered the rating/favoriting
  *mutations*, not this *listing* fetch) -- didn't want to fix this one and leave a third instance
  lurking. First pass only checked `useEffect` call sites (all 8 across the frontend), which advisor
  caught as too narrow: chunk 14g's own bug (#2, the rate/favorite race) wasn't in an effect at all,
  it was in a plain async event handler, so "checked every effect" doesn't actually cover the bug
  class being swept for. Redid it properly: grepped every `await `/`.then(` in the frontend, not just
  inside `useEffect`. Full list: `App.tsx`'s `me()` call runs once on mount (`[]` deps, no "later run
  supersedes an earlier one" race is possible with only one run ever); `handleSubmit`'s two
  `planTrip()` calls are guarded by the generation counter; `MapView.tsx`'s three effects are all
  synchronous Leaflet/DOM, no fetch involved; `PlaceSearch.tsx`'s search effect and `TrailCatalog.tsx`'s
  own debounced search effect were already correctly guarded; `handleRate`/`handleToggleFavorite` are
  guarded via `currentUserRef` (chunk 14g). The one genuinely new case: `AuthBar.tsx`'s `handleSubmit`
  (login/register) and `handleLogout` were never checked before. Traced them rather than assuming --
  both are safe *by construction*, not by an explicit guard: each is fully serialized by its own
  `disabled={busy}` submit button (no way to start a second overlapping request from the same
  handler), and the signed-in/signed-out views that render them are mutually exclusive branches on the
  `user` prop, so the two handlers can never even be concurrently reachable in the first place. No fix
  needed there, but worth having actually checked instead of assuming "two handlers, must be fine."
  This was the only real gap, now closed.
  No automated test for this -- this project has no frontend test runner (no Vitest, no `.test.*`/
  `.spec.*` files exist anywhere in `frontend/`; confirmed by search, not assumed), so every frontend
  fix this whole session has been verified by a clean build plus careful manual tracing against the
  actual async control flow, never a real red-then-green cycle the way every backend fix has been.
  Worth being explicit about that gap rather than letting five backend chunks' worth of rigorous
  red/green discipline imply the frontend got the same bar -- it didn't, and can't, without adding a
  test runner to the project (a real scope decision, not something to do unilaterally mid-audit-fix).
- 123 backend tests (unchanged -- no backend work this round), clean frontend build. Codex explicitly
  confirmed the documented deferred items (ADR-022, FR-4 range enforcement, NFR-11, ORM timestamp
  mismatch, sub-2-minute checkpoint case, the forecast_days residual gap) remain deferred and
  unchanged -- no new findings there. Sent back to Codex once more.

## 2026-09-21 (cont'd) -- chunk 14i, frontend test infrastructure (Pat approved)

Asked Pat directly whether to close the gap chunk 14h had just named out loud -- four rounds of an
external audit finding the exact same bug class (an unguarded async request/effect), zero automated
coverage on the frontend to catch any of them permanently. Recommended a scoped version (add the test
runner once, write regression tests for the specific races already found, not a test-everything
initiative) rather than either doing nothing or trying to cover the whole frontend. Pat approved.

**Setup**: `npm install --save-dev vitest @testing-library/react @testing-library/jest-dom
@testing-library/user-event jsdom`. `vite.config.ts` gained a `test` block (`environment: 'jsdom'`,
`setupFiles: ['./src/setupTests.ts']`, `globals: true`) via `/// <reference types="vitest/config" />`
-- Vitest reads config out of the existing `vite.config.ts` rather than a separate file, one config to
keep in sync instead of two. `tsconfig.app.json`'s `types` array gained `vitest/globals` and
`@testing-library/jest-dom` so `describe`/`it`/`expect`/the extended matchers type-check without a
per-file import. `package.json` gained `test` (`vitest run`, single pass, what CI/CONTRIBUTING.md's
definition-of-done means) and `test:watch` (`vitest`, for actually iterating). Installed and configured
cleanly on the first attempt -- no environment friction this time, unlike this machine's earlier
missing-node saga (see the chunk 8a entry).

**What got tested, and why these three files specifically**: the three components that have actually
had a real, reproduced async-race bug this session, not a survey of the whole frontend.

- `PlaceSearch.test.tsx` -- the debounced-search stale-response guard (chunk 14c). Mocks
  `searchPlaces`, uses hand-built "deferred" promises (a small `{promise, resolve}` helper) to control
  exactly when a "Denver" search and a later "Boulder" search each resolve, independent of real
  network/timer speed -- resolves Boulder first, then Denver, and asserts Denver's stale result never
  overwrites Boulder's. Real timers throughout (a literal `await new Promise(r => setTimeout(r, 350))`
  past the 300ms debounce), not fake timers -- fake-timer/React-act interactions have a real history
  of subtle bugs in this exact stack (Vitest + RTL + React 19), and a few hundred extra ms of real wall
  time per test is a trivial cost for a small suite. Also a control case: selecting a result calls
  `onSelect` with the right place and closes the dropdown.
- `TrailCatalog.test.tsx` -- four tests. (1) The `listFavorites` account-switch race (chunk 14h):
  renders as account A, switches (via `rerender`) to account B before A's favorites request resolves,
  confirms A's stale "this trail is favorited" response doesn't apply under B. (2) The rate-mutation
  account-switch race (chunk 14g): A starts rating a trail (slow, deferred), B signs in before it
  resolves, confirms the "Your rating" stars stay unfilled under B -- checked via each interactive
  star's `star--filled` class, not just text presence, since the "Your rating" section itself renders
  for any signed-in user regardless of whether they've rated. (3) A control case: the same rate flow
  with no account switch actually updates "Your rating" -- confirms the guard doesn't block the
  ordinary path. (4) The same account-switch guard exercised on `handleToggleFavorite` instead of
  `handleRate`. `vi.mock("../api/trails", ...)` keeps the real `TrailsError` class intact (components
  use `instanceof` on it) while mocking only the network functions.
- `App.test.tsx` -- the mode-change-mid-flight invalidation (chunk 14g, the fix on top of the original
  #8 generation-counter fix): submits a plan (deferred), changes Mode to "driving" while it's still in
  flight, resolves the original (now-stale) response, confirms no `Timeline` renders -- the settings it
  was planned for no longer match the form. Plus a control case: an ordinary non-racing submit does
  render `Timeline`. Mocks `AuthBar`/`TrailCatalog`/`MapView` as null-rendering stubs and `api/auth`'s
  `me()` -- not because those are untested (`TrailCatalog` has its own file above), but because this
  test is specifically about `App.tsx`'s own generation-counter logic, and dragging in three other
  components' real network calls (plus `MapView`'s real Leaflet/DOM work, which jsdom can't do
  meaningfully -- no real layout engine) would test all of them at once instead of isolating the one
  thing actually under test here.

**Every test targeting an already-fixed bug was watched red-for-the-right-reason before being
trusted, exactly like every backend fix this session** -- the first real validation that jsdom +
React Testing Library actually catches these bugs, not just that the assertions read plausibly.
Backed up each fixed file to `/tmp`, temporarily reverted the specific guard under test, reran, and
confirmed: (1) `PlaceSearch` without its `cancelled` checks -- the DOM genuinely showed "Denver, CO"
where "Boulder, CO" should be, and only that one test failed. (2) `TrailCatalog` without the
`listFavorites` effect's cancellation guard -- the DOM genuinely showed "★ Favorited" leaking from
account A into account B's render, again only that one test failing, the other five stayed green.
(3) `App.tsx` without the mode-change `clearStaleResult()` call -- a real `<h2>Timeline</h2>` appeared
in the DOM when it shouldn't have. Restored every fix from its backup and reran to confirm green again
each time, same as the backend's established cp-to-/tmp-and-restore pattern.

**Advisor caught that this claim was still false when first written -- the `handleRate`/
`handleToggleFavorite` account-switch tests had NOT actually been red-checked**, despite the paragraph
above (in its first draft) claiming "every test." I'd reasoned through why they should be non-vacuous
rather than actually checking, which is exactly the mistake that produced the 180° hairpin test
earlier in this session -- a passing test isn't evidence the guard it targets is load-bearing until
it's been watched fail without that guard. Went back and did it properly: reverted both
`currentUserRef` checks in `handleRate` and `handleToggleFavorite`, reran, and confirmed exactly those
two tests failed (the rating-leak and favorite-leak tests) while the other six -- including the two
control cases in the same file -- stayed green. Restored, reran, all 8 green again. The paragraph
above is now accurate for real, not just plausible-sounding.

Also fixed while in there: `App.test.tsx` never mocked `./api/geocode`, relying by accident on
`PlaceSearch`'s own `query.trim().length < 2` guard to skip a real network call for the default empty
query (both origin/destination `PlaceSearch` instances fire their debounce effect on mount). That's
exactly the kind of latent risk `CONTRIBUTING.md`'s "never call live APIs in tests" rule exists to
prevent -- fine today, but one query-typing test away from actually hitting `localhost:8000` for real.
Added an explicit `vi.mock("./api/geocode", ...)`, which also cleared the `act()` warning noise from
those two debounce effects, so a real warning later won't get lost in expected ones.

**Also updated the two docs that had gone stale the moment this landed**: `CONTRIBUTING.md`'s Code
Style table now lists Vitest + RTL; its Testing Rules and Definition of Done both gained `npm test`
alongside `npm run build`, with an explicit line that this does NOT replace real-browser confirmation
(jsdom's lack of a real layout/CSS engine means visual correctness and anything `MapView` touches
still need Pat, same limitation as always -- automated tests here close the "was this logic exercised
at all" gap, not the "does this look right" one). `CLAUDE.md`'s Stack section and Running It section
both updated in the same pass.

8 frontend tests (new), 123 backend tests (unchanged, no backend work this chunk), clean `npm test`,
clean `npm run build`, clean backend suite re-confirmed. This is the first chunk all session where a
frontend fix's correctness was verified by an automated red/green cycle rather than "build-clean plus
careful manual tracing" -- worth remembering as the new bar for any frontend logic fix going forward,
not just this batch.

## 2026-09-21 — readability pilot: Tobler (FR-11/FR-12)

Pat approved a first readability chunk before applying the style across the project. The standard
now lives in [AGENTS.md](AGENTS.md#readability-and-documentation), with a reference from
`CONTRIBUTING.md`: Google-style Python docstrings, equivalent JSDoc where useful in TypeScript,
brief block descriptions, inline explanations for difficult details, and names that describe their
role and units. Simple helpers and tests should avoid boilerplate documentation.

Added [CODE_NOTES.md](CODE_NOTES.md#hiking-slope-windows) for explanations organized by topic. It
preserves the Tobler short-segment and hairpin bug reasoning, worked examples, and the reason the
hairpin test uses a 150-degree turn. Stable anchors were added to the two original journal entries
so the reference can link back to the detailed investigations without copying the entire history.

Applied the style to `tobler.py` and `test_tobler.py`. The loop names now distinguish the current
segment's endpoint from the slope window's endpoint, and distinguish segment distance from window
distance. Docstrings describe coordinate order, units, result alignment, short/empty routes, and
the existing unsupported-pace exception. Missing-elevation documentation now explicitly accounts
for smoothing: known neighbors can supply a value; a slope window whose endpoint remains missing
is treated as flat. No new validation or algorithm behavior was introduced.

Validation: all 9 existing Tobler tests passed before editing. Afterward, all 123 backend tests
passed, including the same 9 Tobler tests. The application containers were stopped, so verification
used temporary containers and a PostgreSQL database stored in memory; the source was mounted read-only
and external networking was disabled. The temporary database was removed afterward, leaving the
application containers and stored data untouched. The suite reported the same two dependency
deprecation warnings as earlier runs.

A comparison of the Python syntax trees, ignoring docstrings and explicitly mapping each local
rename back to its old name, confirmed that both files retain the same executable structure and
assertions. No new tests were needed for this readability change. The remaining modules and frontend
are outside this first chunk so Pat can review the example before the style is applied more broadly.

## 2026-09-21 — readability pass: planning pipeline

Pat approved the Tobler example and asked to continue. Applied the same style to `driving.py`,
`geo.py`, `checkpoints.py`, `trip_planner.py`, and the three existing test files for driving,
checkpoints, and trip planning (FR-7/9/15/17/18).

Docstrings now specify coordinate order, units, return shapes, supported inputs, relevant exceptions,
and the planner's cache side effects. Local names distinguish cumulative seconds from meters and
segment indices from checkpoint offsets. `_lerp` became `_interpolate_linear`, and `_lerp_optional`
became `_interpolate_elevation`; their callers and private parameter names were updated together.
Public signatures and data-class fields are unchanged.

Added topic sections to [CODE_NOTES.md](CODE_NOTES.md): driving durations/distances, checkpoint
placement, and trip planning order. The longer interface discussion and driving-limit bug explanation
link back to the original journal entries through stable anchors. Preserved existing edge behavior
explicitly in the documentation: an empty cumulative-distance input returns `[0.0]`, the checkpoint
merge rule can remove the start of a trip shorter than two minutes, and zero-length driving segments
receive their step's duration on the first segment. This pass changes none of those behaviors.

Validation: all 18 directly related tests passed before editing, and all 123 backend tests passed
afterward. Each run used temporary containers, source mounted read-only, and an isolated PostgreSQL
database held in memory; test containers were removed afterward. The two existing dependency
deprecation warnings remain. A syntax-tree comparison across all seven edited Python files confirmed
unchanged calculations, branches, and assertions after accounting for docstrings and the explicit
internal renames. No new tests were added for this readability-only work.

Providers, weather, API/database modules, and the frontend remain separate review chunks. The earlier
Tobler/style changes are still present; nothing has been staged or committed by the agent.

## 2026-09-21 — readability pass: provider adapters

Codex's usage ran out after Pat had me independently audit its Tobler + planning-pipeline readability
passes (verified via AST structural comparison, cross-reference link checking, and an independent
full test run -- all held up; one finding, a softened "this repo deliberately differs from the field
guide's comment density" framing in `AGENTS.md`, which Pat decided to leave as Codex wrote it). Pat
then asked me to continue the same readability work, in the order NOTES.md's own prior entry already
named: providers next.

Applied the same standard (`AGENTS.md#readability-and-documentation`) to `retry.py`, `ors.py`,
`open_meteo.py`, and their three test files. Google-style docstrings on every public function;
dataclasses (`Step`, `Route`, `Place`) and the plain `Forecast` class gained field/attribute
documentation matching the pattern already used for `Checkpoint`/`TripPlan`. Removed stale "chunk N"
references from comments (`retry.py`'s module docstring, a `test_ors_provider.py` comment). Public
signatures, return shapes, and every test assertion are unchanged.

Two extended-history comments moved to a new `## Provider adapters` section in `CODE_NOTES.md`, with
short in-code pointers left behind: (1) `retry.py`'s `ConnectError`-vs-`TimeoutException` sibling bug
(Codex finding #6, chunk 14d) -- the inline comment now states the current fact in two lines instead
of narrating the audit-finding history. (2) `open_meteo.py`'s `_FORECAST_DAYS` comment, which had
accumulated three rounds of investigation (the original 7-to-8 fix, an initially-wrong "last 15
minutes before midnight" framing, then the corrected "up to 12 hours" magnitude from a later audit
pass) into a 19-line block -- condensed to a 5-line current-state summary plus a link to the full
investigation. Added `<a id="provider-retry-connect-error">` and `<a id="forecast-days-coverage">`
anchors to `NOTES.md` at the exact original chunk 14d/14e passages, so the link lands on the real
trace, not just the top of a whole dated section.

**Caught and fixed a real mistake in my own work before calling this done**: I'd written the
`CODE_NOTES.md` headers as "Why retry catches RequestError, not just TimeoutException" and "Why
forecast_days is 8, and why that still isn't complete coverage," but referenced short custom anchors
(`#provider-retry-scope`, `#forecast-coverage-window`) from the source comments -- these don't match
GitHub's auto-generated header slugs at all, unlike every anchor Codex's own pass used (which always
let the header text itself be the anchor). Caught by writing a small script that extracts every
`CODE_NOTES.md#...`/`NOTES.md#...` reference from the changed files and checks it against the real
header slugs and `<a id>` tags, rather than eyeballing it the way I initially did -- the same
methodology I used auditing Codex's pass, now turned on my own work. Renamed both headers ("Provider
retry scope," "Forecast coverage window") to match the anchors already written into the code, instead
of changing every code reference. Re-ran the link checker clean afterward.

Validation: 18 provider-specific tests passed before editing and after; all 123 backend tests passed
afterward. AST structural comparison (docstrings stripped, local identifiers alpha-renamed) confirmed
all three source files unchanged in computation -- clean on the first run this time, unlike auditing
Codex's `driving.py`/`checkpoints.py`, since this pass didn't reuse a name across two scopes or rename
any function. No new tests needed; behavior didn't change.

Weather, API/database modules, and the frontend remain for later passes.

## 2026-09-22 — readability pass: weather evaluation and caching

Pat approved the providers pass and asked for the next one. Continued the stated order: weather next
-- `severity.py`, `window.py`, `forecast_service.py`, and their three test files.

Same standard, same verification discipline (baseline test run, structural AST comparison per file,
the link-resolution script). Google-style docstrings on every public function; `WindowResult` and
`_Slot` gained field/attribute documentation matching the `Checkpoint`/`TripPlan` precedent. Left the
four one-line unit-converter helpers in `severity.py` (`_mph_to_kmh`, `_mi_to_m`, `_in_to_mm`,
`_f_to_c`) and the two boolean comparators (`_at_least`, `_below`) undocumented on purpose -- their
names and signatures already say everything a docstring would, and adding "Convert X to Y" to each
would be close to the exact restatement the field guide's K3 complaint (discussed with Pat two turns
ago) warns against. Removed one stale "chunk 4" reference from `forecast_service.py`'s module docstring.

Two extended-history comments moved into two new `CODE_NOTES.md` sections ("Weather window
evaluation," "Forecast caching"), with short in-code pointers left behind: (1) `window.py`'s
`data_quality`-anchor bug (data quality flipping from INTERPOLATED to NATIVE_15 just from real time
passing, no new fetch) -- the inline comment and the regression test's comment both used to narrate
the whole audit-finding story; now state the current fact in 2-3 lines plus a link. (2)
`test_a_naive_eta_is_treated_as_utc_not_silently_unmatched`'s comment, which had the full
naive-vs-aware-datetime-equality story inline -- condensed the same way, with a link into
`CODE_NOTES.md#why-a-naive-eta-is-normalized-instead-of-rejected`. Added
`<a id="data-quality-anchor">` and `<a id="naive-eta-bug">` anchors to `NOTES.md` at the exact
original chunk 14a/14g passages.

Wrote both new `CODE_NOTES.md` section headers to exactly match the anchors already referenced from
the code this time, rather than fixing a mismatch after the fact the way the providers pass needed to
-- ran the same link-checker script before calling this done anyway, since "I was careful" isn't the
same standard as "I checked," and it's cheap to just check.

Validation: 29 weather-module tests passed before editing and after; all 123 backend tests passed
afterward. AST structural comparison confirmed all three source files unchanged in computation --
clean on the first run, no function renames or cross-scope name reuse to produce a false positive this
time. Live-reverified against the rebuilt api container with a real near-future departure timestamp
(learned from the providers pass: a hardcoded past timestamp there briefly looked like a regression
until traced to real wall-clock time having advanced past it, not a bug) -- `unknown_checkpoints: 0`,
`data_quality: "NATIVE_15"` on every checkpoint, matching expectations exactly.

**Advisor caught one more thing worth naming**: `window.py` and `forecast_service.py`'s module
docstrings each got a generic top-level `Background: CODE_NOTES.md#<topic>` pointer, but those H2
sections just restate what the module docstring already says -- the links that actually earn their
place are the precise H3 subsection links already sitting on the exact lines they explain (the
`data_quality` anchor, the naive-ETA normalization). A link's resolving correctly (which the checker
script confirms) isn't the same question as whether it's useful -- AGENTS.md's own rule is "reading an
external note should be optional," which a pointer to a section that adds nothing doesn't serve.
Removed both generic module-level pointers; kept the two precise ones.

API/database modules and the frontend remain for later passes.

## 2026-09-22 (cont'd) — readability pass: core plumbing and trip planning endpoint

Pat gave a blanket go-ahead to continue. This chunk (11 source files, ~800 lines, plus 5 test files)
was bigger than "providers" or "weather," so split it into two sub-passes the same way Codex split
Tobler from the planning pipeline: core plumbing + the trip-planning endpoint first, auth/trails/
geocode next. This entry covers the first half.

`main.py`, `core/config.py`, `core/security.py`, `db/models.py`, `db/session.py`, `api/schemas.py`,
`api/deps.py`, `api/health.py`, `api/trips.py`, and `test_health.py`/`test_trips_api.py`. `db/models.py`
already had solid class docstrings from when it was first written -- left mostly as-is, just normalized
one stray em-dash. Everything else gained Google-style docstrings on public functions and Pydantic
model classes.

For the response schemas that directly mirror an already-documented domain type
(`CheckpointWeatherOut`/`window.WindowResult`, `CheckpointOut`/`PlannedCheckpoint`,
`TripSummaryOut`/`TripPlan`), gave each a one-line "mirrors X, see that class for field meanings"
docstring rather than re-explaining every field a second time -- re-documenting the same fields in two
places is a real staleness risk (one gets updated, the other doesn't, and nothing catches it), not
just wasted effort.

Two comments condensed with links back to the naive-ETA `CODE_NOTES.md` section added during the
weather pass (`schemas.py`'s `_assume_utc_if_naive` validator, `test_trips_api.py`'s corresponding
test) -- same underlying bug, already fully documented at the window.py layer, no need for a second
copy of the story at the schema layer. `schemas.py`'s `Point` range-validation comment and its test's
comment were tightened in place rather than extracted -- real but short (4 lines), doesn't meet
AGENTS.md's own "extended" bar for moving to `CODE_NOTES.md`.

Validation: 12 tests (health + trips) passed before and after; all 123 backend tests passed afterward;
AST structural comparison clean on all 9 source files (no renames this pass, so no false positives to
chase down); link-checker script clean; live-reverified both `/health` and `/trips/plan` against the
rebuilt api container with a real near-future timestamp.

Auth, trails, and geocode endpoints are the second half of this chunk, next.

## 2026-09-22 (cont'd) — readability pass: auth, trails, and geocode endpoints

Second half of "API/database modules": `api/auth_schemas.py`, `api/auth.py`, `api/geocode.py`,
`api/trails.py`, and `test_auth_api.py`/`test_geocode_api.py`/`test_trails_api.py`.

Two duplicated extended-history comments condensed into two new `CODE_NOTES.md` sections. (1) The
`TestClient` https:// base_url workaround (httpx's cookie jar never resends a Secure cookie over the
default http://testserver host) was explained in full in `test_auth_api.py`'s fixture, then referenced
informally ("see that file's fixture comment") from `test_trails_api.py`'s identical fixture -- both
now link to one canonical `CODE_NOTES.md#why-the-auth-test-client-uses-an-https-base-url` explanation
instead. (2) The composite-primary-key `db.get()` verification story (advisor's perturbation-test
catch from chunk 13 -- confirmed the dict-form lookup for `TrailFavorite`'s composite PK is genuinely
load-bearing, not coincidentally passing) existed only in `NOTES.md`, never linked from the code that
does it -- added both the `CODE_NOTES.md` section and, for the first time this pass, a new *inbound*
link from `trails.py`'s `favorite_trail` itself, not just a condensed existing comment.

Response/request schemas got the same "mirrors X" treatment as the trip-planning schemas: `UserOut`,
`TrailOut`, `PlaceOut` are thin enough that Google-style Args/Returns would just restate their fields
a second time.

Validation: 37 tests (auth + geocode + trails) passed before and after; all 123 backend tests passed
afterward; AST structural comparison clean on all 4 source files; link-checker script clean. Live-
verified more thoroughly than any pass so far, since this is the security-sensitive half of the app:
rebuilt the api container, confirmed `/geocode` and `/trails` against the real server, then ran a full
real auth cycle end to end (register -> CSRF-protected rating -> `/auth/me` -> logout, all against the
live dev database, not mocked) and got a real 5-star rating written and a real 204 logout. Cleaned up
afterward -- deleted the test user and its rating directly via `psql` (`trail_ratings`, `trail_favorites`,
`users`), then re-checked `/trails` to confirm Blue Lakes' `average_rating` reverted to `None`/0 rather
than leaving polluted data in the dev database, matching the same discipline chunk 9a used the first
time this project registered a real test account against a live server.

This closes out "API/database modules." The frontend is the last item in the original queue.

## 2026-09-22 (cont'd) — readability pass: frontend plumbing and components

Pat committed everything so far as a single commit and said to continue. Last item in the queue:
the frontend. Different shape from the Python passes -- JSDoc instead of Google docstrings, and no
off-the-shelf AST-equivalence tool for TypeScript the way `ast` gives Python. Built one before
starting: a small Node script using the `typescript` package's own compiler API
(`ts.createSourceFile`), which -- usefully -- doesn't include comments as AST nodes at all (they're
trivia attached separately), so a plain structural dump of two files' ASTs already ignores
comment/JSDoc changes with no extra normalization needed. Validated it against both a comment-only
change (correctly reports identical) and a deliberately-injected logic change (correctly reports the
exact differing nodes) before trusting it for real. `App.tsx` at ~700 lines is the largest file in
the project, so split the frontend into its own two sub-passes: plumbing (`lib/`, `api/`) plus every
component except `App.tsx` first, `App.tsx` itself next.

First sub-pass: `lib/cookies.ts`, `lib/datetime.ts`, `lib/units.ts`, `lib/severity.ts`,
`api/types.ts`, `api/authTypes.ts`, `api/planTrip.ts`, `api/auth.ts`, `api/geocode.ts`,
`api/trails.ts`, `components/AuthBar.tsx`, `components/MapView.tsx`, `components/PlaceSearch.tsx`,
`components/StarRating.tsx`, `components/TrailCatalog.tsx`. Same restraint as the backend's unit
converters: `units.ts`'s private `metersToFeet`/`kmToMiles`/etc. helpers stayed undocumented -- names
and signatures already say everything. Response/type interfaces that mirror an already-documented
backend schema (`PlanRequest`, `CheckpointWeather`, `UserOut`, etc.) got a one-line "mirrors X"
JSDoc instead of restating every field a second time, same reasoning as the backend passes.

`TrailCatalog.tsx` had the densest concentration of extended-history comments in the whole frontend
-- five separate long narratives, several of them duplicated near-verbatim in `PlaceSearch.tsx` and
referenced informally from other files ("same pattern as PlaceSearch"). Added a new `CODE_NOTES.md`
topic, "Frontend request races," covering all four async-race shapes found across this project in one
place: the debounced-search cancelled-flag pattern (`PlaceSearch` + `TrailCatalog`'s search effect),
the multi-step-submission generation counter (`App.tsx`, referenced ahead of actually editing that
file next), and the two account-switch idioms (`currentUserRef` for plain handlers vs. a cancelled
flag for effects) with an explicit explanation of *why* they're different idioms on purpose, not
inconsistency. A second new topic, "Keyboard accessibility," covers the `onClick`-not-`onMouseDown`
story and the blur-close `relatedTarget` pattern, shared by `PlaceSearch` and `StarRating`. Added five
new `NOTES.md` anchors at the original chunk 14c/14g/14h passages these all trace back to.

Validation: 8 frontend tests passed before and after; `npm run build` clean; the new TS AST checker
confirmed all 10 lib/api files and all 5 component files structurally identical to their pre-pass
versions -- no false positives to chase down this time, since (unlike two of the Python files) nothing
here needed a rename that could trip up the checker's lack of scope-awareness. Link-checker script
(the same Python one, pointed at the new anchors) confirmed every new link resolves.

`App.tsx` -- the actual orchestrator, and the largest file in the project -- is the final piece.

## 2026-09-21 — readability pass: trip form and results

Pat resumed with Codex after the usage limit cleared. Re-read the working tree and status before
editing: Claude had completed the intervening backend passes and most frontend files, and had
started `App.tsx`. Preserved that work and finished App plus its existing regression tests.

`driveResult` also stored hiking-only plans, so renamed it to `primaryResult` and renamed the local
request result to `primaryPlan`. Expanded `cp` to `checkpoint` and made the combined distance,
duration, unknown-count, and severity-helper names descriptive. Public props, API fields, rendered
text, calculations, and test assertions are unchanged. Short JSDoc and block comments explain the
current flow; `CODE_NOTES.md` now preserves the longer default-route, parsing, map, and display
explanations alongside the existing shared-counter explanation.

Two documentation corrections mattered. MapView now separates map creation, drawing, and click
listeners; an old comment still claimed changing the callback recreated the map. Also, an unavailable
checkpoint can retain its forecast's retrieval timestamp when a forecast was fetched but has no
usable slots at that ETA. Corrected the frontend explanation and the same mistaken statement in
`window.evaluate`'s return docstring. No runtime changes were needed for either correction.

Validation: 8 frontend tests passed before and after, the production build passed, and 123 backend
tests passed using temporary containers and a disposable PostgreSQL database, removed afterward.
The backend emitted two dependency deprecation warnings. Lint completed with one existing
`TrailCatalog.tsx` state-in-effect warning. TypeScript syntax-tree comparisons against HEAD covered
all 17 modified TS/TSX files, including Claude's preceding changes; only comments and the explicit
App internal renames differ. App and its test were also compared with a snapshot taken at resumption.
Python AST comparison confirmed the weather edit changes only a docstring. Checked 86 documentation
references and whitespace errors. No live provider calls or real-browser verification this pass;
Pat still needs to review the diff and confirm browser behavior. Nothing staged or committed.

## 2026-09-21 — complete readability review by Codex

Pat asked for the whole codebase to receive Codex's own review, including the files Claude handled
while usage was exhausted. Took a new working-tree snapshot before editing so the existing draft
could be preserved and this pass compared independently. Reviewed all application modules, tests,
shared test builders, migration files, frontend clients/components/helpers, styles, and supporting
startup/build configuration. The earlier planning modules and tests still read clearly and were
left intact; a review does not require changing every file.

The main remaining work was weather evaluation/caching, provider contracts, auth/API documentation,
frontend map/catalog comments, and tests with stale historical explanations. Replaced ambiguous
locals with names such as rounded_eta, known_slots, slot_index, precipitation_mm, matching_severities,
provider_calls, and checkpoint. Function signatures, API/database fields, numerical rules, UI text,
test assertions, dependency versions, and migration operations stayed unchanged. Shortened source
comments while preserving useful background in CODE_NOTES.md, including trail-seed provenance and
the difference between checkpoint-derived elevation gain and full-resolution geometry.

Several comments needed correction, not just shortening: retry makes three attempts total and
sleeps even after the final failure; cache rows record store time rather than copying the provider
object's timestamp exactly; registration assigns its UUID before flush; zero coordinates pass range
validation; weather quality uses fetch-relative time; the recorded-forecast test exercises parsing
and evaluation rather than the whole routing pipeline. Cookie comments also overstated what
HttpOnly/SameSite provide, and a CSS comment incorrectly promised focus access to a plain span's
title. The new descriptions match current code and distinguish accepted limitations from guarantees.

Verification caught an error in this pass: renaming a weather callback's body from s to slot left its
lambda parameter unchanged. The first backend run failed 21 tests with the same NameError. The
initial AST comparison normalized identifiers but did not check that they remained bound to the
same scope. Added symbol-table checks, verified they reject the broken callback, completed its
parameter rename, then reran the full suite successfully. This is why normalized syntax comparisons
supplement tests rather than replacing them.

Final checks: 123 backend tests passed using a disposable PostgreSQL database; the temporary
containers were removed. All 8 frontend tests passed, npm run build passed with the same asset hashes,
and lint reported only the existing TrailCatalog state-in-effect warning. The backend still emits
two dependency deprecation warnings. Compared all 54 Python files with AST plus binding checks and
separately checked named function signatures and class fields; all 22 TypeScript files compare
structurally unchanged for this pass. CSS rules and requirement entries also match their baselines.
All 129 code-note references resolve, and git diff --check is clean. No new live-provider or
real-browser verification was claimed. Pat still reviews and commits; nothing staged or committed.

## 2026-09-22 — readability convention check

Reviewed the existing readability pass against AGENTS.md: substantive Python modules and functions
retain nearby contracts, frontend async flows have short step comments, and CODE_NOTES.md holds the
longer topic explanations. The convention was already linked from CONTRIBUTING.md. Found a separate
source-of-truth problem: AGENTS.md and design.md still described accounts as unbuilt despite FR-38
and the auth endpoints, while requirements.md still called combined drive+hike planning undecided.
Corrected those three scope statements to match the current code and requirements. No application
logic changed; the pre-edit baseline passed 123 backend tests and 8 frontend tests plus build.
Lint still reports the existing TrailCatalog state-in-effect warning.

## 2026-09-22 — variable-name follow-up

A direct question about names prompted a separate check of production Python identifiers and
frontend callbacks. The broad pass had not checked each local name individually. Renamed the
weather window's internal `at`/`raw` fields to `slot_time`/`weather_values`, clarified the
Fahrenheit and frontend unit-conversion parameters, and replaced one-letter trail/star callbacks.
The catalog's `request` variable held a Promise, so it is now `pendingTrails`. Kept short names
with clear local meaning or public-schema constraints, such as `lat`, `lon`, `eta`, `db`, and `q`.
No public signatures, API/database fields, calculations, or rendered text changed. The 13 window
tests passed before and after; final checks passed all 123 backend tests, 8 frontend tests, and
the frontend build with the same asset hash. Lint still reports the existing TrailCatalog
state-in-effect warning.

## 2026-09-22 — interview preparation, stack source of truth

Pat shared the professor's Thursday interview expectations: stack, process, code, tests, and design
choices. Traced the current planning path and test setup before outlining a walkthrough. The README
still named the original planned MapLibre/Recharts/PostGIS/worker/Playwright/GitHub Actions stack and
showed NWS alerts in the running pipeline; CLAUDE.md still said the Leaflet map was unwired and
called the two travel-time functions matching-signature functions. Corrected those interview-facing
status statements. This was documentation only; the code and existing checks are unchanged.

## 2026-09-23 — repository study map

Pat asked for a file-by-file guide after walking through the backend and frontend for the professor's
interview. Added `REPO_STRUCTURE.md` as a map of the implemented request flows, folders, files, and
matching tests, then linked it from `README.md`. Kept current build status in `CLAUDE.md` and longer
algorithm history in `CODE_NOTES.md` so this guide stays a navigation aid rather than another status
log. During the walkthrough, renamed checkpoint interpolation's local `fraction` to
`segment_progress` and added the 12→15→20 minute example beside the calculation; six checkpoint
tests passed after the rename.

## 2026-09-26 — interview reading path and trip-result extraction

Pat approved a read-only audit's plan to make the current build easier to study without changing
behavior. The documentation pass puts the running build and commands before CLAUDE.md's history,
replaces the frontend's Vite starter README, and marks planned pieces clearly in the full design.
The design's planning API example now follows the implemented request and response schemas.
REPO_STRUCTURE.md remains the guided code tour; a backend review found and corrected its one
checkpoint edge case: trips under two minutes omit the departure checkpoint.

App.tsx mixed the form and sequential requests with result rendering. Moved only the display
functions to frontend/src/components/TripResults.tsx; the form and request state stayed in App.
A new test covers drive-then-hike planning and the display of known and Unknown weather. The moved
render/helper bodies match the previous version except for exports and comments.

Verification: 123 backend tests passed against a disposable PostgreSQL database, then its
containers and volume were removed. The frontend's 9 tests and production build passed. Lint exits
successfully with the existing TrailCatalog state-in-effect warning. A real-browser check and
Pat's diff review remain before Pat commits; nothing was staged, committed, or pushed by the agent.

## 2026-09-28 — migrate deprecated ORS API host

A documentation audit before Pat's interview found that `backend/app/providers/ors.py` still called
`api.openrouteservice.org`. HeiGIT deprecated that host, reduced its quota to 10% of the listed plan,
and announced a September 28 shutoff. The old URL still returned a successful live plan during the
audit, so its eventual failure was a near-term risk rather than an observed outage.

Added tests for both routing profiles and geocoding URLs; all three failed against the old host for
the expected URL mismatch. Switched to `api.heigit.org/openrouteservice/v2/directions/...` and
`api.heigit.org/pelias/v1/search`, keeping request parameters and authentication unchanged. The ten
ORS adapter tests passed, followed by all 126 backend tests. Through the reloaded local API,
a live hike plan returned 200 with 12 checkpoints, a live driving plan returned 200 with 4
checkpoints, and a live `Ouray, CO` place search returned 200 with two matches. Updated
`docs/data-sources.md` where it described planned quota protection and NWS fallback as running code.
Pat's pre-existing `App.tsx` formatting change was left untouched. No files were staged or committed.

## 2026-09-28 — hiking-time comparison for interview

Pat asked how our Tobler hiking times compare with ORS's hiking durations and wanted the design
justification recorded. Added two one-way examples to `CODE_NOTES.md`: a live Blue Lakes route where
our average pace gave 91.2 minutes versus ORS's 60.0, and the recorded Montrose Riverway route where
ours gave 36.9 versus ORS's 36.7. The Blue Lakes slow/fast settings gave 113.2/76.2 minutes. These
examples show the effect of route slope and selected pace, but do not prove either estimate is more
accurate for a real hiker. This was a documentation-only change.


## 2026-09-29 — planning layout, first UI pass

Pat approved a two-view direction: a map-led planning view and a later results view with a
summary and compact checkpoint list beside the map, plus the existing full timeline behind
a Details control. The map belongs on the left. This pass addresses the planning side of
FR-1/2 and FR-61/63: the catalog now opens within the planner instead of occupying the top
of the page, choosing a trail returns to the filled route form, and the map stays visible
beside the inputs on wide screens. The header also places account controls to the right;
a compact account disclosure is still for a later pass.

A new App test first failed because Browse trails did not exist, then passed after the UI
change. App tests, build, and lint passed; lint retained its pre-existing TrailCatalog
state-in-effect warning. Map camera behavior is still unchanged: endpoint markers update,
but an unplanned map fits them only on its initial display, so a later place selection may
be off-screen. Handle that alongside map/result interaction in a later pass. Pat's diff
review is pending; nothing was staged or committed.


## 2026-09-29 — compact account control in the header

Pat reviewed the planning-layout diff and approved continuing. The next small FR-38 UI pass
replaced the always-visible login/register form with a native disclosure in the top-right
header. Its panel contains the existing login, registration, and logout actions; successful
actions close the panel. The email and password fields now have visible labels. This changes
presentation only, not the auth API or cookie flow.

Three new AuthBar tests first failed because the disclosure did not exist. After the change,
all 13 frontend tests, the production build, and lint passed; lint still reports the existing
TrailCatalog state-in-effect warning. The results view, full-table Details control,
checkpoint/map selection, and map camera updates remain for later passes. Pat's diff review
is pending; nothing was staged or committed.

## 2026-09-30 — separate results view and checkpoint selection

Pat reviewed the compact account control and approved continuing. This pass moves a completed
plan to a results view: route map on the left, selected leg summary and compact checkpoint list
on the right, and the original full weather table behind Show details below both columns.
For drive plus hike, the combined totals remain visible while Drive/Hike switches the map,
leg summary, checkpoint list, and detailed table together. Selecting a checkpoint in the
list highlights and centers its map marker; clicking a map marker selects that checkpoint
in the list. Plan another route returns to the previous form inputs. A completed drive
stays visible if the additional hike request fails.

Tests for the new view initially failed because its controls did not exist. All 17 frontend
tests, the production build, and lint now pass; lint still reports the existing
TrailCatalog state-in-effect warning. No browser visual check was available in this
environment. The planning map still fits unplanned endpoints only on its initial display;
a completed place or catalog selection can leave a new marker off-screen. That camera
behavior remains for the next pass. Pat's diff review is pending; nothing was staged or
committed.

## 2026-09-30 — planning map refits after completed form choices

Pat approved continuing after the results view. The planning map now fits the available endpoint
markers after a place search, catalog trail choice, or changed coordinate field loses focus. Merely
leaving an unchanged field does not reset the zoom. A map pick still leaves the camera where the
user positioned it. The map also waits to perform its first fit until at least one endpoint is
valid. This completes the planned map camera follow-up for
FR-1/2 and FR-63.

The new map test and App behavior test initially failed for the missing refit request. Both pass
after the change. All 19 frontend tests, the production build, and lint passed; lint still reports
the existing TrailCatalog state-in-effect warning. No browser visual check was available in this
environment. Pat's diff review is pending; nothing was staged or committed.

## 2026-09-30 — account actions at the bottom of the disclosure

Pat's browser review caught two Log in controls in the account panel. FR-38's Log in and Register
are now the two submit buttons below the shared email and password fields. The chosen button
selects the API call. Registration still requires eight password characters; login accepts an
existing shorter password. New tests first failed on the duplicate controls, then passed with
the revised form. All 21 frontend tests, the production build, and lint pass; lint retains the
existing TrailCatalog state-in-effect warning. Pat's diff review remains; nothing was staged or
committed.

## 2026-09-30 — Montrose to Delta planning crash

The screenshot's `TypeError: Failed to fetch` came from an unhandled backend exception, not an
unreachable API. The API and database were healthy, but container logs showed a 500 from
`severity._weather_code_severity`: the local line read `p.get(code, 0)` even though the lookup
table is `_WEATHER_CODE_SEVERITY`. The existing nine severity tests all failed with the same
`NameError`. Restoring the table name made them pass; this returns the line to its tracked version,
so `severity.py` has no remaining diff. The full backend suite passed (126 tests). A live request
with the screenshot's Montrose and Delta coordinates returned HTTP 200 with four checkpoints.
No files were staged or committed.

## 2026-09-30 — drive then hike field order

Pat's browser review showed the optional Hike Destination above the drive's Origin and
Destination. Moved the continuation checkbox and Hike Destination below those two fields, so
the form reads as drive A to B, then optionally hike B to C (ADR-015). The handoff explanation
stays inside Hike Destination. This changes presentation order only; the request construction,
map picks, and validation still use the same fields. All seven App tests, the production build,
and `git diff --check` pass. Pat's diff review remains; nothing was staged or committed.

## 2026-09-30 — audit follow-up before the UI commit

Pat shared Claude's read-only audit. The catalog really did unmount on each panel switch and on
results, losing its search, tab, and local “Your rating” feedback. A new App test first failed when
switching panels, then passed after the planner page kept its catalog mounted while hidden. The
planning Leaflet map still remounts on returning from results so it can size itself normally.

The audit also found that an abandoned hike request could clear a newer plan's loading indicator.
A new overlapping-request test reproduced that failure. Input changes now release their obsolete
request's loading state, and a request's `finally` only clears loading if its generation is still
current. A results test first failed for the missing hike-destination prop; the drive map now
receives that marker again, while the Hike tab uses its own route. Updated `CLAUDE.md` and
`CODE_NOTES.md` to describe the current UI and catalog lifetime. Browser checks of map interaction
and layout remain for Pat. Added a mocked-Leaflet test for route refits and checkpoint marker
events, and updated `REPO_STRUCTURE.md` where its results-view tour had gone stale. All 24 frontend
tests, the production build, lint, and `git diff --check` pass; lint retains the existing
TrailCatalog state-in-effect warning. Account disclosure focus, stale-error, and outside-click
polish remain a separate low-priority pass. No files were staged or committed.

## 2026-09-30 — documentation check

Pat asked for every document to be checked against the code. Baseline: 126 backend tests, 24
frontend tests in 6 files, the production build, and lint (existing TrailCatalog warning) all pass.
A script checked every Markdown link and every `CODE_NOTES.md#`/`NOTES.md#` reference in source;
another compared `REPO_STRUCTURE.md` and the fixtures README against the tracked files.

Dated history in `CLAUDE.md` and this file was left alone; only present-tense claims were changed:
- ADR-015 still said a `TravelTimeModel` interface was justified, and `AGENTS.md` cited it as the
  example of a real interface. Chunk 7a reversed that (see the mode-dispatch note above). Added
  ADR-023 rather than rewriting ADR-015, per the ADR file's own rule; ADR-015's status line now
  points to it. Corrected `AGENTS.md`'s example and rule wording to match.
- `CODE_NOTES.md` still said `finally` always clears loading. Since the audit follow-up, only the
  current generation's `finally` does; `invalidateInFlightRequest()` releases it on input changes.
- `REPO_STRUCTURE.md` lacked `AuthBar.test.tsx` and `TripResults.test.tsx`; the fixtures README
  lacked the two geocoding and two Open-Meteo fixtures.
- `CONTRIBUTING.md` and `CLAUDE.md` described the frontend suite as race tests only.
- `docs/data-sources.md` omitted connection errors from retryable failures; `docs/design.md` called
  the UI a single screen and said OSM tiles are unused, while the dev build uses them.
- README's documentation map and layout omitted `CODE_NOTES.md`, `NOTES.md`, the Makefile, and
  Compose; `HANDOFF.md` linked a renamed data-sources heading.

No code changed. Nothing was staged or committed.

## 2026-09-30 — documentation reorganization

A classmate mentioned the professor weighs the documentation, and `CLAUDE.md`, the "start here"
file, was 700 lines, about 590 of them chunk history. Pat approved three moves: the Build history
section went verbatim to `docs/build-history.md`; `HANDOFF.md` moved to `docs/archive/`; and the
README gained a table mapping the field guide's REQUIREMENTS/DESIGN/QUEUE/FINDINGS/AGENTS/
CONTRIBUTING to this repository's files. The history's closing paragraph listed the database-race
gap (ADR-022), which Current build lacked, so Current build now names it. The link checker now
includes untracked files and reports every link resolving. Historical mentions of `HANDOFF.md` in
this journal and the build history were left as written. Nothing was staged or committed.

## 2026-10-28 — interview preparation, starting with the ratings path

Pat wants comprehension and simplification across the frontend and backend before adding features.
The previous mock interview included tracing ratings, so the first chunk covers FR-64/65 end to end.
Keep changes feature-sized and reviewable; continue through the study order added to
`CODE_NOTES.md#interview-study-order` rather than restructuring the whole project in one diff.

Baseline: all four existing TrailCatalog tests pass. The readability draft makes the personal-rating
state's trail-ID keys explicit, names the returned trail and initiating user, expands the list update
into a simple matching-ID branch, and documents the callback and API/database boundaries. Backend
rating lookup names and the aggregate query are clearer without changing signatures or behavior.
The ratings walkthrough in `CODE_NOTES.md#follow-a-rating-from-click-to-database` includes re-rating,
flush versus commit, and why a persisted rating can coexist with blank local personal-rating feedback
after reload. Account-switch guards remain necessary; simplifying them away would restore known bugs.

Verification: all 24 frontend tests and the production build pass. Lint exits successfully with the
existing catalog state-in-effect warning; `git diff --check` passes. The edited backend module parses
successfully, but its integration tests could not run: Docker is unavailable in this WSL session.
Pat's code walkthrough remains pending. No files were staged or committed.

## 2026-10-28 — name the trip form's actions

Pat approved the next readability chunk in `App.tsx`: name the multi-step form handlers and group
related state. It covers the existing input behavior in FR-1–4 and FR-12/15. The nine existing App
tests passed before editing. Mode, departure, hiking options, hike continuation, additional hike
place selection, and opening the catalog now call named handlers. Coordinate setters stay inline,
and related state and parsed coordinates are together near the start of the component.

The hike-continuation and hike-place handlers reuse the existing `clearStaleHikeResult` helper,
which performs the same invalidation and result clearing as their previous inline blocks. No
request payloads, input timing, map-picking behavior, or public component signatures changed.
Added a short action map and Mode-change walkthrough to `CODE_NOTES.md#trip-form-actions`.
Component extraction and backend cleanup remain later chunks so this diff stays explainable.

All 24 frontend tests, the production build, lint, and `git diff --check` pass. Lint retains the
existing TrailCatalog state-in-effect warning. Browser/map interaction was not manually checked.
Pat's diff walkthrough remains pending. Nothing was staged or committed.

## 2026-10-29 — share the coordinate input fields

Pat approved extracting the repeated latitude/longitude fields from `App.tsx` as the next
readability chunk. `CoordinateInputs` is used for Origin, Destination, and Hike Destination;
this preserves the existing location-entry behavior supporting FR-1/2. It receives the two text
values, their change callbacks, and the existing focus/blur handlers. App still owns all state,
parsing, request invalidation, and map fitting. Search and map-pick controls remain with their
location fieldsets. The shared component adds no layout wrapper or new validation.

The nine existing App tests passed before editing. After extraction, all 24 frontend tests, the
production build, lint, and `git diff --check` pass. Lint retains the existing TrailCatalog
state-in-effect warning. The App tests exercise the real shared inputs, including the changed versus
unchanged blur behavior, map picks, and filling the optional hike destination before submission.
Browser layout/map interaction was not manually checked. Updated the repository guide, file map,
code notes, and build history. API-client and backend cleanup remain later chunks; Pat's diff review
is pending. Nothing was staged or committed.

## 2026-10-29 — share API error-response parsing

Pat approved consolidating the repeated error-body parsing in auth, trails, and planning clients.
This preserves existing error reporting for FR-38, FR-61–67, and trip planning's FR-7 rejection path.
The new `readApiError` helper reads the response body and returns its code/message fields. Each
client still constructs its existing named error, and all request settings and successful-response
handling stay as written. Geocoding keeps its existing distinct HTTP-status error behavior.

The component tests mock their API clients, so they cannot check this extraction. Added ten
client-level contract checks for application errors, validation/non-JSON fallbacks, the named error
classes, and `/auth/me` returning null for 401. All ten pass against the original clients before the
extraction. After extraction, all 34 frontend tests in seven files, the production build, lint, and
`git diff --check` pass. Lint retains the existing TrailCatalog state-in-effect warning. Updated
the code notes, file map, repository guide, and build history. Backend cleanup remains a later
chunk; Pat's diff review is pending. Nothing was staged or committed.

## 2026-10-29 — finish the frontend readability pass

Pat approved a final focused pass through PlaceSearch, TripResults, and AuthBar before the backend
review. This preserves FR-1 place selection, FR-31–33 result presentation, and FR-38 authentication.
The nine existing tests for these three components passed before editing. PlaceSearch now names
its typing and selection actions. TripResults chooses the displayed plan and heading with explicit
branches. AuthBar makes its login-versus-registration request with an if/else, followed by the same
shared success cleanup.

No public signatures, DOM structure, request settings, debounce timing, or stale-response guards
changed. The map lifecycle remains as written. All 34 frontend tests in seven files, the production
build, lint, and `git diff --check` pass. Lint retains the existing TrailCatalog state-in-effect
warning. Browser interaction was not manually checked.

Updated the relevant code notes and build history. Pat wants to finish the cleanup passes before
the detailed file/function walkthrough; the code notes now reflect that study order. This closes
the agreed frontend cleanup, with backend readability review next. Pat's review remains pending.
Nothing was staged or committed.

## 2026-10-29 — start the backend readability pass with trip planning

Pat approved moving from the frontend to backend cleanup. The planner already has a useful linear
pipeline, so this chunk keeps its structure and mode dispatch while clarifying the intermediate
values for FR-7/9/11/15/17/20/24/56. The return geometry is named before appending it, elapsed times
carry a seconds suffix, forecast coordinate names are explicit, and each checkpoint's forecast,
weather evaluation, and summary comparison can be followed separately. Public data fields and
function signatures are preserved; no new interfaces, helpers, or calculation rules were introduced.

Docker initially reported that WSL integration was unavailable. Pat enabled it; the API service
was stopped, so the existing Compose database and API containers were started. Nineteen existing
planner and trip-endpoint tests then passed before editing, with two dependency deprecation warnings.

The first full-suite run passed 122 tests and failed four rating tests: Blue Lakes already had a
saved 3-star rating, while those tests assume an initially unrated trail. Rollback fixtures preserve
preexisting rows as well as undoing each test's writes. No application data was deleted to satisfy
the tests. Instead, a uniquely named temporary PostgreSQL database was created, all four existing
migrations were applied with its URL passed through `DATABASE_URL`, and the full suite ran there.
All 126 tests passed, with the same two dependency warnings; the temporary database was then removed.
This also verifies the earlier ratings-backend readability changes that were waiting on Docker.

Updated the planner explanation, test-environment guidance, and build history. `git diff --check`
passes. A permanent test-database runner is outside this readability chunk; the ordinary backend
test command still uses the configured database, so its existing-data assumption is now documented.
Pat's diff review remains pending. Nothing was staged or committed.

## 2026-10-29 — clarify weather severity scoring

Pat accepted the next backend chunk: severity scoring for FR-22/29, preserving the missing-data
boundary described by FR-56. The 22 existing severity/window tests passed before editing. Visibility
had no direct coverage, so seven parameterized cases now protect its strict cutoffs, mode-specific
rules, and zero as a valid measurement. All 16 severity cases passed on the original implementation.

The readability draft names each optional measurement and its score, then keeps the highest result.
The threshold and temperature helpers now collect matches with ordinary loops. The comparison
callbacks remain: wind/precipitation share >= while visibility uses <. Conversion helper docstrings
spell out their units. No threshold values, comparisons, public signatures, or weather-code behavior
changed. After refactoring, all 133 backend tests pass in a fresh migrated temporary database, with
the same two dependency deprecation warnings. The temporary database was removed afterward; saved
development data was unchanged. `git diff --check` passes. Added a comparison reference to
`CODE_NOTES.md#severity-comparisons` and updated build history. Pat's review remains pending;
nothing was staged or committed.

## 2026-10-29 — clarify forecast-window evaluation

Pat approved the next backend chunk, preserving FR-21/23/25/28/56 and ADR-006's tie rules.
All 29 existing severity/window tests passed before editing. Extended the all-unknown-window test
to require the unavailable quality label and retain the timestamp of a forecast that was fetched
but has no coverage at the ETA. All 13 window tests passed on the original implementation with
those assertions.

The two unavailable-result constructors now share `_unavailable_result`, with the caller supplying
the retrieval timestamp or None. The known-slot filtering, partial-data condition, native-horizon
decision, and precipitation-rate conversion are explicit steps. The max-by-tuple tie-break and
quarter-hour rounding remain as written, with a clearer explanation of tuple priority. Public
signatures, result fields, and policies are preserved. All 133 backend tests pass in a fresh migrated
temporary database, with the same two dependency deprecation warnings. The database was removed
afterward; development data was unchanged. `git diff --check` passes. Added the Unknown-window
result explanation to CODE_NOTES.md and updated build history. Pat's review remains pending;
nothing was staged or committed.

## 2026-11-01 — clarify driving travel-time distribution

Pat approved continuing backend cleanup with driving time for FR-9 and the shared time input to
checkpoint placement (FR-17). The useful changes are the segment-length comprehension, the compact
zero-distance fallback, and naming each segment's duration and ending index. The provider's step
duration and horizontal-distance proportions must remain the same.

Docker initially reported that WSL integration was unavailable. Pat started Docker Desktop, then
the existing database and API containers were started. Added a regression for a step with two
zero-length segments, expecting its five seconds to be counted once. All 11 driving/checkpoint
cases passed before changing the implementation.

The segment measurements now use an ordinary loop with named start/end points. The duration share
uses explicit branches for positive distance, the first segment of a zero-distance step, and later
segments of that zero-distance step.
Each segment's seconds and ending route index are named before storing the elapsed time. No public
signature, distance formula, allocation rule, or arithmetic order changed. All 134 backend tests
pass in a fresh migrated temporary database, with the same two dependency deprecation warnings.
The temporary database was removed afterward; saved development data was unchanged. Updated the
worked example in CODE_NOTES.md and the build history. `git diff --check` passes. Hiking timing
and checkpoint readability remain later chunks; Pat's review is pending. Nothing was staged or
committed.

## 2026-11-01 — clarify hiking slope and elevation calculations

Pat approved the hiking-time readability chunk for FR-11/12 and its FR-17 checkpoint inputs.
All 15 existing hiking/checkpoint cases passed first. Three new smoothing checks cover clipped
route-end neighborhoods, missing versus zero elevation, all-missing neighborhoods, and copying
short routes without smoothing. All 12 hiking cases passed on the original implementation.

The source now names the slope window's starting index, distance in meters, endpoint elevations,
and elevation change. Segment durations name the conversion from hours to seconds. The five-point
smoothing helper names its neighborhood slice and uses explicit filtering/averaging steps. Tobler's
formula, pace factors, slope clamp, speed floor, walked-path grouping, and public signatures remain
as written. The five-point smoothing neighborhood and five-meter slope window remain distinct.
All 137 backend tests pass in a fresh migrated temporary database, with the same two dependency
deprecation warnings. The temporary database was removed afterward; saved development data was
unchanged. Added a smoothing example and the two-window distinction to CODE_NOTES.md and updated
build history. `git diff --check` passes. Checkpoint readability remains the next chunk; Pat's
review is pending. Nothing was staged or committed.

## 2026-11-01 — clarify checkpoint scheduling and interpolation

Pat approved checkpoint cleanup for FR-17/18. All 23 existing checkpoint/travel-time cases passed
before editing. Four parameterized cases now protect the strict two-minute final-gap boundary,
including the documented removal of the start on very short routes. A zero-duration case protects
the existing start-value fallback. All 11 checkpoint cases passed on the original implementation.

The source names total duration, arrival time, the final gap, and the two route points used for
interpolation. Segment-index bounds and zero-duration handling now use ordinary branches. The same
progress fraction still interpolates position, elevation, and cumulative distance. No public
signatures, checkpoint rules, safety cap, or arithmetic formulas changed. All 142 backend tests
pass in a fresh migrated temporary database, with the same two dependency deprecation warnings.
The temporary database was removed afterward; saved development data was unchanged. Updated the
checkpoint explanation and build history. `git diff --check` passes. Forecast-cache review is next;
Pat's review remains pending. Nothing was staged or committed.

## 2026-11-01 — clarify forecast-cache data flow

Pat approved forecast-cache cleanup for FR-20/28/53/56 and NFR-3/4. The seven existing cache tests
passed first. Two new checks cover a single batch for distinct cells (including duplicate input
coordinates) and a database round trip preserving forecast times, elevation, and variable arrays
with None and zero values. All nine cache cases passed on the original implementation.

The source now shows the coordinate-to-cell and coordinate-to-forecast mappings with plain loops.
It names the cache query and row before use, and reconstructs cached coordinate values and weather
arrays in explicit steps. Grid rounding, sorted cell order, batch fetching, provider-error handling,
expiration, row timestamps, and flush-without-commit behavior are preserved. The serialized JSON
shape, database fields, and public signatures are unchanged. All 144 backend tests pass in a fresh
migrated temporary database, with the same two dependency deprecation warnings. The temporary
database was removed afterward; saved development data was unchanged. Added the mapping and JSON
reconstruction explanation to CODE_NOTES.md and updated build history. Also removed trailing spaces
from an otherwise blank App.tsx line reported by `git diff --check`, preserving frontend behavior.
The diff check now passes. Provider-adapter review is next; Pat's review remains pending. Nothing
was staged or committed.

## 2026-11-01 — clarify the Open-Meteo adapter

Pat approved the next provider-adapter chunk for FR-20/28/54 and NFR-3/4. All 11 existing
Open-Meteo/retry cases passed first. Added an outgoing-batch contract check for coordinate order,
the URL, UTC, and the 15-second timeout; the variable-array test also checks the requested variable
set and UTC-aware timestamps. All eight adapter cases passed on the original implementation.

The source names the latitude/longitude text lists and the zero-argument request callback, expands
single-response normalization and positional pairing into plain steps, and parses timestamps and
variable arrays with explicit loops. Request settings, response-to-cell pairing, timestamp policy,
public signatures, and retry behavior are preserved. Parsing failures still propagate unchanged.
All 145 backend tests pass in a fresh migrated temporary database, with the same two dependency
deprecation warnings. The temporary database was removed afterward; development data was unchanged.
Updated the provider explanation and build history. `git diff --check` passes. ORS routing/place
search is next; Pat's review remains pending. Nothing was staged or committed.

## 2026-11-01 — clarify the ORS routing and place-search adapter

Pat approved the ORS readability chunk for existing FR-1/8/10/54 and NFR-4 behavior. All 14
ORS/retry cases passed first. Strengthened the existing endpoint tests to check coordinate order,
mode-specific elevation, API-key placement, the US/five-result search parameters, and 10-second
timeouts; the route-not-found test also checks the provider's message. All 14 cases passed on the
original source. Tests use a dummy API key and recorded responses, without live provider requests.

The draft names request bodies, route URLs, and retry callbacks; expands place/geometry/step
mapping into plain loops; and documents the first-feature/first-segment parsing rule. Endpoints,
profiles, coordinate ordering, optional elevations, response fields, and error/retry policies are
preserved. No structure or public signatures changed. All 29 focused provider/API cases passed,
followed by all 145 backend tests in a fresh migrated temporary database, with the same two
dependency warnings. The temporary database was removed afterward; saved development data was
unchanged. Updated CODE_NOTES.md and build history; `git diff --check` passes.

Also reviewed the shared retry helper and its four existing cases: its three-attempt loop is
already direct and documented, so it needs no rewrite. The final API/auth/database review is next.
Pat's review remains pending. Nothing was staged or committed.

## 2026-11-01 — final API, authentication, and database readability review

Pat approved the final boundary review before the guided walkthrough. The unchanged backend passed
all 145 cases in a fresh migrated temporary database, which was removed afterward. Reviewed router
registration, request/response schemas, auth handlers and dependencies, password/JWT helpers,
SQLAlchemy models and request transactions, and rating/favorite ownership checks (existing
FR-38/64/65/66, FR-56, and NFR-4 behavior).

Most of that code already reads directly. Expanded session-cookie decoding into explicit checks
and flattened trip-response mapping into named parts within the same functions. Added direct-API
cases for invalid signatures, expired tokens, and valid tokens naming nonexistent accounts;
strengthened existing trip checks for real zero values versus missing weather. All 148 cases
passed on the original source first, using another fresh temporary database that was removed
afterward. Public signatures, validation, cookie attributes, authorization, response fields,
database schema, and transaction ownership are preserved.

Final checks pass: all 148 backend tests in a fresh migrated temporary database (removed afterward,
with saved development data unchanged), all 34 frontend tests, the TypeScript/production build,
and lint. The same two backend dependency warnings and existing TrailCatalog set-state-in-effect
lint warning remain. `git diff --check` passes. Updated the API access table, dependency flow,
browser-session/database-session distinction, response mapping, and study order in CODE_NOTES.md;
linked the walkthrough from CLAUDE.md and recorded this chunk in build history.

The planned readability drafts are ready; no further cleanup module is needed before the guided
walkthrough. Pat's code review, understanding, and real-browser/visual review remain pending.
Begin with StarRating and trace a rating through the frontend, HTTP, authentication/CSRF, database,
and the returned UI update. New features still wait. Nothing was staged or committed.

## 2026-11-08 — map application events and clarify submission handling

Pat approved the suggested App readability changes and requested traces of every implemented event.
Kept this chunk within the existing form/planning and account scope (FR-1/2/3/4/12/15/38): renamed
the pending-request counter to latestSubmissionIdRef and its captured value to submissionId, used an
explicit non-null hike-destination guard instead of a TypeScript assertion, and named the date-input
formatting pieces. The request invalidation policy, public signatures, API fields, and database
schema are preserved; no component or directory restructuring was needed.

Added an App regression for a rejected initial session lookup. It failed first with a missing user
message and an unhandled rejection. The session effect now handles the failure, displays a message,
and keeps public planning available; its cleanup ignores responses from discarded effect runs. The
regression then passed and verifies that planning can still complete after the lookup fails.

Added a complete event walkthrough to CODE_NOTES.md and linked it from CLAUDE.md and REPO_STRUCTURE.md.
It traces UI triggers, callbacks/effects, HTTP endpoints, database changes, results, and failure
behavior, including API-only actions. It distinguishes filling a form from submitting it, React
state from saved data, map tiles from application API requests, and ignoring an old response from
cancelling its underlying request. Existing deeper explanations remain linked and their anchors
are unchanged.

Verification: all 35 frontend tests pass; TypeScript/production build and lint pass. Lint retains
the existing TrailCatalog set-state-in-effect warning. git diff --check passes. Backend source was
unchanged in this chunk, so backend/database checks were not rerun. Browser/visual review and Pat's
understanding of the drafts remain pending. Nothing was staged or committed.

## 2026-11-08 — add study comments to App.tsx

Pat requested short comments explaining meaningful blocks, with inline notes for unfamiliar syntax.
Applied that style to App.tsx for the frontend walkthrough: import groups, default values, state and
refs, account restoration/cleanup, input handling, request sequencing, and JSX sections. Explained
Record, useState's value/setter pair, callback dependencies, currentTarget, conditional JSX, fragments,
and local-time formatting where they appear. Kept substantial function JSDoc, requirement/ADR
references, and links to the existing longer explanations. Future files can use the same style as
the guided walkthrough reaches them.

This pass changes comments only. Compared the file with a pre-edit snapshot using TypeScript
transpilation with comments removed: the generated JavaScript is identical. The TypeScript/production
build, lint, and git diff --check pass; lint retains the existing TrailCatalog warning. No new tests
were needed for comment-only changes. Pat's review is pending. Nothing was staged or committed.

During the walkthrough, Pat found the plain-language explanations especially helpful and requested
them beside the code. Updated the comments for clearStaleResult and clearStaleHikeResult with that
wording, preserving the coordinate-blur explanation. Pat clarified that the comments should contain
the explanation directly, without a "Read it as" label or quotation marks. Use this style as the
walkthrough continues. This follow-up changes comments only;
git diff --check passes.
