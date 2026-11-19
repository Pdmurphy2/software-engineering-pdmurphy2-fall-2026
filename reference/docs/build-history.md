# Build History

The chunk-by-chunk record of what was built, the decisions made along the way, and how each piece
was verified. Entries are kept as written at the time, so test counts and file names reflect that
moment. For today's build, see [CLAUDE.md](../CLAUDE.md#current-build); for dated discoveries and
dead ends, see [NOTES.md](../NOTES.md). Add an entry here for each finished chunk, in the same pass
as updating `CLAUDE.md`'s Current build.

Moved here from `CLAUDE.md` on 2026-09-30 so that file stays a short guide to the current build;
the entries themselves are unchanged.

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
  FR-38 moves from Cut to Built. 71 backend tests (7 new), and independently verified against the
  live server with curl + a direct `psql` check that a real Argon2id hash landed in the db, not just
  pytest passing. A second-opinion review before calling it done caught 3 real bugs (a vacuous
  logout test, a cookie-attribute mismatch on logout, `JWT_SECRET` not actually reaching the
  container) — all fixed and reverified; see NOTES.md for the full account.
- Chunk 9b: finished design.md §10's auth model — `app/api/deps.py` (`get_current_user`,
  `require_csrf`), `GET /api/v1/auth/me` (lets the frontend ask "is there already a session" on load,
  since the JWT is HttpOnly), and `POST /auth/logout` now actually requires both a real session and a
  matching `X-CSRF-Token` header (double-submit cookie pattern) — the first protected,
  CSRF-checked mutating route. Also added a password minimum length (8 chars; there was none before,
  so `""` would previously have hashed and stored successfully). 77 backend tests (6 new).
  Real environment gotcha, not a product bug: `TestClient`'s default `http://testserver` host means
  httpx's cookie jar never resends a `Secure` cookie on a later request in the same test — confirmed
  this against the live server first (`curl` to real `http://localhost:8000` resends it fine, since
  curl/real browsers special-case `localhost` as a trustworthy origin) before concluding it was a
  test-harness artifact, not an app bug, and fixing it by giving the auth test client an
  `https://testserver` base URL instead.
- Chunk 9c: frontend auth UI — `src/components/AuthBar.tsx` (login/register form when signed out,
  "Signed in as {email}" + logout when signed in), `src/api/auth.ts` (`register`/`login`/`logout`/`me`,
  all with `credentials: "include"`), `src/lib/cookies.ts` (reads the non-HttpOnly `csrf_token` cookie
  to echo back as `X-CSRF-Token` on logout). `App.tsx` calls `me()` once on mount to restore session
  state after a page refresh (the JWT itself is invisible to JS). An account stays optional — the
  trip form isn't gated behind login, matching design.md's `TRIPS.user_id` being nullable. Clean
  TypeScript build, clean dev-server start. CORS preflight re-checked directly against the live
  server for all four endpoints (including `x-csrf-token` on logout's preflight specifically) since
  `allow_credentials=True` genuinely changes preflight handling — all correct.
  **Confirmed working by Pat in the browser** (screenshot, 2026-09-21): registered, session survived
  a page refresh, and logout returned `204` (visible in the Network tab) — meaning the CSRF cookie
  was genuinely readable across the 5173→8000 port gap and the header matched, resolving the one
  real unknown this chunk had left open. The CSRF-in-response-body fallback noted in NOTES.md is not
  needed.

- Chunk 10 (scoping only, nothing built): the trail catalog — search, 1–5 star ratings, favorites —
  per the professor's "make it more IMDb-like" instruction. Fully specified now, not built yet:
  `docs/requirements.md` §3.11 (FR-61–67), `docs/user-stories.md` E11 (US-55–61), `docs/design.md`
  §6/§7.6 (new `trails`/`trail_ratings`/`trail_favorites` tables + endpoints), `docs/decisions.md`
  ADR-021 (curated DB-seeded catalog, not live external search — reuses `get_current_user`/
  `require_csrf` from chunks 9a–9c as-is). Next actual work: re-run the Overpass technique from
  ADR-018 to get exact seed coordinates for the trails that don't have them saved yet (only Blue
  Lakes does), then build the migration/model/endpoints/frontend.

- Chunk 11: place/address search + click-the-map (FR-1, FR-2) — genuinely built this time. Real gap
  found and fixed: `requirements.md` had marked both "Built" since early in the project, but neither
  existed in the code (`ors.py` had no geocoding function; `MapView.tsx` had no click handler). Now
  real: `GET /api/v1/geocode?q=` (`app/providers/ors.py::geocode()`, `app/api/geocode.py`) against
  ORS's geocoding endpoint (data-sources.md already scoped this, just never built) — a different auth
  style from routing (`api_key` query param, not the `Authorization` header) and a different "no
  results" shape (200 + empty list, not 404), both confirmed against the real live API before writing
  any code, with real recorded fixtures. Frontend: `PlaceSearch.tsx` (debounced search-as-you-type,
  used for both origin and destination), and `MapView.tsx` now does double duty — before a plan
  exists it's a location picker (origin/destination markers, click-to-set via a "Pick on map" button
  per field), and after planning it shows the route/checkpoints exactly as before. The map is now
  always visible, not just after submitting — a real restructuring, not just adding a click handler.
  83 backend tests (6 new), CORS preflight re-checked for the new endpoint, clean frontend build.
  Caught and fixed two real bugs before calling this done (advisor pass): `handleMapPick` and the
  `origin`/`destination` points passed to `MapView` were new object/function identities on every
  render, which tore down and rebuilt the whole Leaflet map (losing the user's zoom/pan) on any
  unrelated keystroke, not just an actual pick — fixed with `useCallback`/`useMemo` in `App.tsx`.

  **Confirmed working by Pat in the browser, across two real rounds of actual use** — not just one
  happy-path click-through. Round 1 (zoom-preservation) passed. Round 2 surfaced a real second bug:
  after planning a trip, picking a *new* origin/destination didn't move the map at all — `MapView`'s
  drawing effect branches on whether a route exists, so once a plan was in hand it stayed locked
  showing that stale route and ignored new picks entirely, even though the underlying lat/lon state
  was updating correctly. Fixed by clearing the stale plan (`setResult(null)`) whenever a point is
  deliberately picked or searched (`handleMapPick`/`handlePlaceSelect`), plus the same fix on losing
  focus (`onBlur`, not `onChange` — a real "done editing" signal without nuking results mid-keystroke)
  for manually-typed coordinates, which had the identical latent bug. Gave Pat a specific, falsifiable
  prediction to retest against rather than declaring the fix correct on reasoning alone — it held.

- Chunk 12: drive+hike combined summary (ADR-015's resolution) — a driving trip can now optionally
  chain a hiking leg: check "Continue with a hike from the destination above," enter a hike
  destination, and submit plans both legs as two separate `planTrip()` calls (no backend/schema
  change, per ADR-015 — the drive's `arrival_at` becomes the hike's `departure_at`). `App.tsx` now
  tracks `driveResult`/`hikeResult` instead of one `result`; a new `CombinedTripResult` shows total
  distance/duration, departure, trailhead arrival, and hike finish, plus the worse of the two legs'
  severities (`combineWorstSeverity` — a leg with no forecast data doesn't drag the other one's real
  severity down), followed by each leg's own summary/timeline (reusing `TripResult` unchanged, with a
  new optional `legLabel`).
  Deliberately didn't touch `MapView`'s internals again after three rounds of fixing it this session —
  the persistent top map still only shows the drive leg; the hike leg gets its own separate `MapView`
  instance within its results section. **Two maps, not one combined view** — a real, visible
  simplification, not a bug, but worth knowing going in.
  Verified live before trusting the fix: confirmed `out_and_back` has zero effect on a driving-mode
  plan (`trip_planner.py` only applies it `if mode == "hiking"`) by comparing real `curl` responses
  with it true vs. false — identical `distance_m`/`duration_s`/`arrival_at`. Hardcoded the drive leg's
  `out_and_back` to `false` explicitly anyway, since relying on that backend gate implicitly would
  silently break if it ever changed. 83 backend tests (unchanged — no backend work this chunk), clean
  frontend build.

- Chunk 12b: map-pick for the hike destination, prompted by Pat hitting the real limitation directly —
  tried searching "Blue Lakes" for a hike destination and got nothing in Colorado (confirmed live:
  `/geocode?q=Blue Lakes` returns Boca Raton, FL — ADR-016/017's already-documented geocoder gap
  showing up in a new place, and the concrete case for the still-unbuilt trail catalog). `pickMode`
  widened to include `"hikeDestination"`; `MapView`'s click-listener effect needed zero changes (it
  was already fully generic, not branching per pick target). Two real bugs caught by advisor before
  this reached Pat: (1) picking a hike destination was clearing the *drive* result too, even though
  the drive doesn't depend on it — fixed by moving the clear-logic into each pickMode branch instead
  of running it unconditionally; (2) the hike-destination marker only drew in `MapView`'s "no route
  yet" branch, so it would've stayed invisible forever once a drive was planned — pulled it out to
  draw unconditionally, on top of the route when one exists. 83 backend tests (unaffected), clean
  build.

  **Confirmed by Pat in the browser, and it surfaced a real doc/code mismatch**: chunk 12's own notes
  claimed the hike leg had its own `MapView` — it didn't; only one `<MapView>` existed in the whole
  file, always tied to the drive leg, and Pat caught it from a screenshot (a lone checkpoint + the
  hike-destination pin, no route line, no other checkpoints), not from anything checked here first.
  Fixed for real: `TripResult` takes an optional `showMap` prop, passed only for the hike leg (the
  drive leg stays covered by the persistent map above the form — a second copy there would be
  redundant), rendering its own route+checkpoints map. The drive's map and the hike's map are in two
  different places on the page (persistent map above the form vs. inside the Hike section far below)
  — not one merged view, worth knowing when looking at it.

- Chunk 13: the trail catalog, built for real (FR-61–67, requirements.md §3.11, design.md §6/§7.6,
  ADR-021). Migration `0004` seeds 5 real trails (Blue Lakes #201, Montrose Riverway, Hanging Lake,
  Maroon Lake→West Maroon, Royal Arch) — every trailhead/destination came from real OSM Overpass data
  (named trail ways or named trailhead/landmark nodes, not guessed), every one confirmed routable
  through this app's own `/trips/plan`, and turn-by-turn instructions spot-checked directly against
  ORS to confirm each stays on the named trail (same method as ADR-018) — Montrose is the one
  deliberately-imperfect case, kept for realism, genuinely spending real distance on named streets,
  same already-documented limitation as ADR-017/018.
  Backend: `app/api/trails.py` — `GET /trails?q=`, `GET /trails/{id}`, `POST`/`DELETE
  /trails/{id}/rating`, `POST`/`DELETE /trails/{id}/favorite`, `GET /me/favorites`, all reusing
  `get_current_user`/`require_csrf` from chunks 9a–9c as-is. Average rating computed on read, never
  denormalized. 103 backend tests (19 new), verified live (curl + CORS preflight) the same as every
  chunk. Advisor caught a real ambiguity before this shipped: `db.get()` with a dict for a composite
  PK could have been silently doing nothing, making the "no duplicate favorite" test pass for the
  wrong reason — perturbed the code (skip the existence check, rerun the test) and watched it go red
  with a real `IntegrityError`, confirming the lookup is genuinely load-bearing.
  Frontend: `TrailCatalog.tsx` (search, favorite, rate, "My Favorites" tab), `StarRating.tsx`
  (reusable, read-only or interactive), `api/trails.ts`, wired into `App.tsx` with a `Plan this trail`
  button that pre-fills the existing trip form (FR-63) — no new planning endpoint needed. Two real
  bugs caught by advisor before Pat saw them: staying on the "My Favorites" tab through a logout would
  have 401ed on every keystroke (fixed — the tab resets on sign-out); the "Your rating" widget would
  have always shown empty stars even right after successfully rating, since the backend only returns
  the *average*, not "what did I rate this" (fixed — tracked locally, a known, accepted gap that
  resets on page reload). Clean build.

  **Confirmed by Pat in the browser** — the full sequence (catalog loads with all 5 trails, search
  narrows correctly, favorite/rate while signed in, My Favorites tab shows it, unfavorite removes it
  immediately, logout doesn't error) all worked as described. Not polished, and Pat's fine with that
  for now — but it demonstrates the "IMDb-like" ask the professor gave, which was the actual goal.

- Chunk 14a: two bugs from an external read-only audit (Codex), fixed. (1) `tobler.py`'s handling of
  route segments shorter than 5m used to silently ignore real elevation change across a whole run of
  them (`previous_slope` never updated during the run) — a real risk for real trail geometry with
  dense vertices (switchbacks). Reproduced directly (same 80m climb, 4m vs 8m point spacing gave
  225s vs 532s) before fixing; fix extends the measurement window forward until it covers enough
  horizontal distance to give a real slope, applied uniformly across every sub-segment in that run,
  instead of borrowing a stale value. (2) A `departure_at` with no timezone offset silently made
  every checkpoint come back Unknown — `datetime.__eq__` never raises for naive-vs-aware, it just
  always returns `False`, so `forecast.times.index(target)` missed every slot. Fixed at the API
  boundary (`PlanRequest` now assumes UTC for a naive input, doesn't reject it) and defensively
  inside `window.evaluate` itself. Both watched failing red first. 106 backend tests (2 new),
  verified live. **Deliberately not fixed in this pass**: FR-4's 7-day departure window itself is
  still unenforced — adding a check against literal wall-clock `now()` would make `test_trips_api.py`
  wall-clock-fragile (its fixtures use a fixed reference timestamp, the same no-wall-clock-dependence
  principle the field guide requires, just cutting the other way here); doing this properly means
  reworking `_plan_request`/`clear_forecast` to derive from the same now-relative base first. Real
  Montrose regression figure checked directly post-fix (36.95 min vs ADR-010's cited 36.8 min —
  effectively unchanged, that fixture doesn't have the dense-vertex problem); Hanging Lake and Royal
  Arch shifted more (+1.9 min, +1.4 min) since their terrain is genuinely more switchback-heavy, but
  neither duration was ever cited verbatim in the docs, only geometry-derived distance/elevation
  (unaffected by this fix), so nothing needed correcting.

- Chunk 14b: NFR-4 + FR-25 + FR-28 (Codex findings #5, #13) — the same underlying fix, since NFR-4's
  "degrade results with clear labels" *is* FR-25's data quality field. `open_meteo.Forecast` gained a
  required `fetched_at`; `forecast_service.get_forecasts` now catches a weather-provider `ProviderError`
  and returns `None` for the affected cells instead of propagating (cells already cached are
  unaffected); `window.evaluate` treats a `None` forecast exactly like FR-56's existing "no usable
  slots" case, reusing that machinery rather than inventing a new one. `CheckpointWeatherOut` gained
  `data_quality` (NATIVE_15/INTERPOLATED/UNAVAILABLE — HOURLY_FALLBACK skipped, needs the not-built
  NWS fallback) and `forecast_fetched_at`. Frontend now actually shows `partial_data`/`data_quality`
  in the timeline (Codex finding #1 — both fields existed in the response all along, silently unused).
  Verified live on both sides of the NATIVE_15/INTERPOLATED boundary (a real departure 3 days out
  genuinely comes back INTERPOLATED, near-term stays NATIVE_15) — not just the synthetic unit test.
  113 backend tests (7 new), clean frontend build.

- Chunk 14c: frontend batch (Codex findings #9, #11, #12, #14) — blank coordinates no longer submit
  as `(0,0)` (`handleSubmit` now uses the already-validated `originPoint`/`destinationPoint`, plus a
  matching `Point.lat`/`lon` range constraint on the backend); `myRatings` no longer leaks across a
  same-session account switch; `PlaceSearch`/`TrailCatalog`'s debounced search can no longer show a
  slower, stale response over a faster, newer one; `PlaceSearch` results and `StarRating`'s
  interactive stars are real `<button>`s now (NFR-14). Caught and fixed a real bug in the keyboard
  fix's own first attempt — `onMouseDown` doesn't fire on keyboard activation, so that version would
  have been focusable but dead on Enter. 115 backend tests, clean build. **Honestly unverified in a
  real browser** — no headless-browser tool available; flagged for Pat/Codex to check, not claimed done.

- Chunk 14d: retry + FR-7's driving cap (Codex findings #6, #10). `retry.py` only caught
  `httpx.TimeoutException`, not `httpx.ConnectError` — confirmed directly that they're siblings under
  `httpx.RequestError`, not parent/child, so a real connection failure skipped retry entirely. Fixed
  by broadening to `httpx.RequestError`; new `tests/test_retry.py` (retry.py never had direct tests
  before, only indirect coverage via its two callers). FR-7's driving half (12-hour cap) was never
  built — `trip_planner.py`'s own comment already admitted it. Added the check right after
  `driving.cumulative_times` runs (duration isn't known any earlier). 120 backend tests (5 new).
  **#7 (concurrent DB check-then-insert races) deliberately not fixed** — real, but touches 4 call
  sites and the realistic trigger for a solo demo is a double-clicked button, not concurrent users;
  brought back to Pat as a scope question rather than silently built.

- Chunk 14e: closed out the rest of the Codex list per Pat's call. #7 recorded as **ADR-022**
  ("leave it, but flag it" — Pat's own words) rather than silently built or silently dropped. #8
  (stale plan response overwriting a newer selection) fixed with a request-generation counter in
  `App.tsx`; advisor caught 3 of 7 invalidation call sites I'd missed on the first pass. #4 (Open-Meteo
  `forecast_days=7` under-covers a full 7 days from *now* — it anchors to today's midnight, not the
  request time) confirmed live before fixing, then changed to 8; live-reverified a 7-day-out request
  that used to come back with an Unknown checkpoint now returns full coverage. A residual gap remains
  and is now honestly sized, not hand-waved: a request served a still-within-TTL cached fetch from
  late the prior day can fall short by up to about a day, not "a few minutes" as first written — NFR-4
  covers it either way. Timezone column type mismatch in `models.py` — advisor's call, declined:
  migrations are hand-written, autogenerate never runs, nothing observable to fix. Sub-2-minute-total-
  trip checkpoint edge case (FR-17 vs the near-duplicate-merge rule) — documented as a spec ambiguity
  in NOTES.md, not code-fixed. NFR-11 (rate limiting) marked explicitly Cut in requirements.md, and
  **FR-4 corrected from fully Built to partially Built** (the range-enforcement half was never
  implemented — a real doc/code mismatch this audit itself was about, caught by advisor re-checking my
  own closing claim, not caught before writing it). `README.md`'s stale "code hasn't been written yet"
  Getting Started section, stale Project status, and a doc map that still pointed to the frozen
  `HANDOFF.md` as "start here" all corrected — `HANDOFF.md` gets a one-line superseded notice instead
  of a rewrite. Finding #13's frontend half (FR-23: the timeline never rendered `weather_code`,
  `precip_rate_mm_h`, or `worst_slot_at`, only severity/temp/wind) was still genuinely open after chunk
  14b's response-model fix — fixed for real: `lib/severity.ts::weatherCodeLabel()`, `lib/units.ts::
  formatPrecipRate()`, two new timeline columns, worst-slot time as a tooltip when it differs from ETA.
  A second advisor pass on that fix specifically caught 3 more real things: a comment overclaiming
  `weatherCodeLabel`'s table exactly mirrors `severity.py`'s (it doesn't — deliberately covers more,
  reworded to say so), `formatPrecipRate`'s 2-decimal rounding collapsing a real light-drizzle rate to
  "0.00 in/h" (bumped to 3 decimals), and the worst-slot tooltip comparing raw ISO strings instead of
  parsed instants (switched to `Date.parse()`). 121 backend tests, clean frontend build. All 14
  numbered Codex findings now individually accounted for (fixed / declined-with-reasoning / flagged via
  ADR-022 — full per-number table in NOTES.md), not just recalled-from-memory as "handled" — next step
  per Pat's plan is a final Codex re-audit.

- Chunk 14f: Codex's second-audit pass cleared the datetime fix and chunk 14a's original Tobler fix
  outright, but caught a real second bug **in that same fix**: the merge-window logic measured a
  window's width and slope using the straight-line distance between its start and end points, not the
  actual path walked between them — correct on a straight segment (the two coincide, which is exactly
  why chunk 14a's own straight-geometry test never caught this), wrong on a bend, where a hairpin's
  endpoints sit much closer together than the path connecting them, making the same real elevation
  change read as an artificially steep (and artificially slow) slope. Codex reproduced it directly:
  identical 12.12m path distance and 2.42m ascent, 17.45s straight vs 67.86s around a hairpin. Fixed
  by accumulating each sub-segment's own length as the window extends and reusing that for both the
  5m threshold and the slope calc, instead of recomputing a straight-line shortcut. Added
  `test_hairpin_bend_does_not_appear_artificially_steep` (a synthetic hairpin vs. straight geometry
  with identical real distance/climb, verified as a genuine hairpin before trusting the comparison).
  **The test's first version was itself wrong** — its hairpin used a full 180° reversal, which lands
  close enough to the start point that `haversine_km` rounds the endpoint distance to exactly 0.0 in
  floating point, tripping the function's *other* zero-distance guard (treat as flat) instead of the
  steep-slope bug being tested — caught by advisor after I noticed the result ran backwards from
  Codex's own reported direction and wrongly wrote it off as approximation error rather than chasing
  it. Fixed the test (150° instead of 180°, plus a floor on the self-check so a future degenerate case
  fails loudly); re-verified red-for-the-right-reason first (43.58s hairpin vs 17.53s straight, now
  matching Codex's direction), green after the real fix. Real Montrose regression figure unchanged
  (36.95 min, gentle terrain). 122 backend tests (1 new). FR-4's date-range check remains the one thing
  Codex itself reconfirmed as still deferred — no new finding, matches this session's own accounting.

- Chunk 14g: Codex's third audit pass (fresh, not told about the earlier history) cleared the
  corrected hairpin fix and everything from chunks 14a–14e except four real gaps, all fixed:
  (1) **#8's invalidation was incomplete** — mode/pace/out-and-back/departure changing mid-flight
  never called `invalidateInFlightRequest()` at all (confirmed by direct inspection before touching
  anything), so a stale response for the old settings could still land and display. Wired all four in,
  matching `hikeDestination`'s existing granularity: mode/departure invalidate both legs; pace/
  out-and-back only invalidate whichever leg is actually hiking (`clearStaleHikingOptionsResult()`).
  (2) **A second, separate account-switch race**, this time in `TrailCatalog.tsx` — `handleRate`/
  `handleToggleFavorite` wrote their result unconditionally after `await`, with no check the signed-in
  account was still the one that started the request; a slow rate/favorite from account A could land
  after B signed in and show as B's. Different from chunk 14c's `myRatings`-reset fix (that covers the
  ordinary logout/login sequence, not a request still in flight when the account changes). Fixed with
  a `currentUserRef` mirroring `currentUser` live, checked after each `await`.
  (3) **FR-28's `forecast_fetched_at` never rendered** — reached the frontend's types since chunk 14b,
  confirmed by `grep` to be referenced nowhere else. Folded into the existing Condition-cell tooltip
  (`worstSlotTimeTitle` → `conditionTooltip`) rather than a 9th column, since Pat had just confirmed
  the 8-column table looked right.
  (4) **`data_quality` was anchored to evaluation time, not fetch time — a real logic bug**:
  `window.evaluate()` compared against `datetime.now(UTC) + _NATIVE_HORIZON`, not
  `forecast.fetched_at` — meaning the exact same cached forecast could silently flip from
  INTERPOLATED to NATIVE_15 just from real time passing, with no new data. The old comment had
  asserted this was deliberate; that reasoning was the bug. Fixed the anchor and the comment; added
  `test_data_quality_is_anchored_to_when_the_data_was_fetched_not_to_evaluation_time` (a forecast
  fetched 1 hour ago, a slot just past the horizon from *that* fetch but still within it from *now* —
  watched it fail red first). The pre-existing `test_fr25_...` boundary test never caught this since
  it uses `fetched_at≈now()`, where the two anchors happen to coincide.
  **Also corrected, not just fixed**: chunk 14e's documented `forecast_days=8` residual gap ("a
  request served a cached fetch... can fall short by up to about a day") turned out to be too small
  itself — Codex's example (fetch at 23:00, departure 7 days later at 23:00, a 2-hour trip) is neither
  of the two cases that paragraph covered. The earlier reasoning only ever checked whether the
  *departure instant* fell within coverage, never the trip's own duration (up to FR-7's 12h driving
  cap) plus the ±15min window past it. Real worst case: any fetch after roughly 11:30 that day, paired
  with a near-maximal-length trip departing 7 days later, leaves up to ~12 hours of the trip's tail
  outside coverage — hours, not minutes. Corrected `open_meteo.py`'s comment, `data-sources.md`, and
  chunk 14e's own entry above; no code change (NFR-4's degradation already covers it, and closing this
  for every fetch-time/duration/cache-age combination would mean requesting well past 7 extra days for
  a case already handled safely).
  123 backend tests (1 new), clean frontend build, live-reverified against the rebuilt api container.
  Sent back to Codex once more.

- Chunk 14h: Codex's fourth pass confirmed all four of 14g's fixes hold under independent
  reproduction, plus the corrected hairpin fix, plus every previously-documented deferred item still
  correctly deferred (no new findings there). One real bug remained — the same *class* as 14g's #2,
  on a different request in the same file: `TrailCatalog.tsx`'s `listFavorites()` effect had no
  cancellation guard at all, unlike the debounced search effect right below it. Account A's favorites
  could load, then A logs out and B signs in, then A's delayed response lands and applies as B's —
  worse than a display bug, since B's favorite button would then read "already favorited" for a trail
  B never favorited, and clicking it sends `unfavoriteTrail` instead of `favoriteTrail`. Fixed with the
  same `cancelled`-flag pattern already proven in the sibling effect. Swept the frontend afterward,
  specifically because this was the *second* unguarded-async bug in this one file — first pass only
  checked `useEffect` sites, which advisor correctly called too narrow (14g's own #2 bug wasn't in an
  effect at all, just a plain async handler). Redid it as every `await`/`.then(` in the frontend: the
  one genuinely new case was `AuthBar.tsx`'s login/register/logout handlers, never checked before —
  traced them and confirmed they're safe *by construction* (each serialized by its own
  `disabled={busy}` button, and the two live in mutually-exclusive signed-in/signed-out render
  branches, so they can never even be concurrently reachable), not by an explicit guard. No third
  instance found.
  **Honest limitation, stated plainly**: this project has no frontend test runner (no Vitest, no
  `.test.*`/`.spec.*` files anywhere — confirmed by search) — every frontend fix this session has been
  verified by a clean build plus manual tracing of the async control flow, never a real red/green
  cycle the way every backend fix has been. 123 backend tests (unchanged). Sent back to Codex once more.

- Chunk 14i: frontend test infrastructure, added after Pat approved closing the gap chunk 14h just
  named. Vitest + React Testing Library + jsdom (`npm test`), scoped deliberately — regression tests
  for the specific async-race bugs already found across chunks 14c/14e/14g/14h, not a test-everything
  pass. 8 tests across 3 files: `PlaceSearch.test.tsx` (the stale-debounced-search guard, plus a normal
  selection case), `TrailCatalog.test.tsx` (the `listFavorites` account-switch race from 14h, the
  rate/favorite account-switch race from 14g, plus two control cases confirming the guards don't block
  the ordinary non-racing path), `App.test.tsx` (the mode-change-mid-flight invalidation from 14g,
  plus a control case). Every test that targets an already-fixed bug was verified red-for-the-right-
  reason first: temporarily reverted the specific guard, confirmed the exact targeted test (and only
  that one) failed showing the real bug's symptom (e.g. "Denver, CO" overwriting "Boulder, CO",
  "★ Favorited" leaking across accounts, a stale `Timeline` rendering), then restored the fix and
  confirmed green — the same discipline as every backend fix, applied to the frontend for the first
  time. **Advisor caught that claim was still false on the first draft** — the two `currentUserRef`
  account-switch tests had been reasoned about, not actually red-checked, the same shortcut that
  produced the 180° hairpin test earlier this session. Went back and reverted both checks for real;
  exactly those two tests failed, the other six (including two control cases) stayed green. Also
  closed a latent live-API risk in `App.test.tsx`: `./api/geocode` wasn't mocked, relying by accident
  on `PlaceSearch`'s own short-circuit for an empty query rather than an explicit test boundary — one
  query-typing test away from hitting `localhost:8000` for real, against `CONTRIBUTING.md`'s own rule.
  `App.test.tsx` mocks out `AuthBar`/`TrailCatalog`/`MapView` and `api/auth`'s `me()` so the test
  isolates App.tsx's own generation-counter logic from its children's unrelated network calls and (for
  `MapView`) real Leaflet/DOM work jsdom can't do meaningfully.
  **Doesn't replace real-browser verification** — jsdom has no layout/CSS engine, so visual
  correctness and anything MapView touches still need Pat's confirmation, same limitation as every
  frontend chunk before this one; stated in `CONTRIBUTING.md` now, not just here. 123 backend tests
  (unchanged, no backend work this chunk), 8 frontend tests (new), clean `npm run build`.

- Readability pilot (FR-11/FR-12): established the documentation and naming standard in
  `AGENTS.md`, referenced from `CONTRIBUTING.md`. Added `CODE_NOTES.md` as a topic-based reference
  and applied the style to `tobler.py` and its tests: Google-style docstrings, short block comments,
  clearer local names, and links to the preserved short-segment/hairpin explanations. Public
  signatures, calculations, and test assertions are unchanged; a Python syntax-tree comparison
  confirmed only docstrings and the listed local names differ after ignoring formatting/comments.
  All 9 Tobler tests passed before editing; all 123 backend tests passed afterward against a
  disposable PostgreSQL database. Pat reviewed and approved this example before the planning pass
  below.

- Planning readability pass (FR-7/9/15/17/18): applied the approved style to `driving.py`, `geo.py`,
  `checkpoints.py`, `trip_planner.py`, and their three existing test modules. Added function contracts,
  short block explanations, clearer names for distances/times/indices, and descriptive interpolation
  helper names. `CODE_NOTES.md` now covers driving step distribution, checkpoint scheduling and
  interpolation, and planning order, with links to the original mode-selection and driving-limit
  investigations. Public signatures, result fields, calculations, and assertions are preserved.
  All 18 directly related tests passed before editing; all 123 backend tests passed afterward using
  disposable containers and an isolated database. A syntax-tree comparison confirmed that executable
  changes are limited to the intended internal renames. Providers, weather, API/database modules,
  and frontend readability remain for later passes.

- Readability pass: provider adapters. Codex's usage ran out after Pat had Claude independently audit
  its first two readability chunks (AST-diffed every file, checked every `CODE_NOTES.md`/`NOTES.md`
  link resolves, re-ran the full suite — all held up). Pat then asked Claude to continue the same
  work, starting where the prior entry's own "remain for later passes" list said to: `retry.py`,
  `ors.py`, `open_meteo.py`, and their three test files. Same standard, same verification — Google-
  style docstrings, dataclass/class field documentation, stale "chunk N" references removed. Two
  extended-history comments (the `ConnectError`/`TimeoutException` retry bug, and `_FORECAST_DAYS`'
  three-round investigation history) moved into a new "Provider adapters" section in `CODE_NOTES.md`,
  with short in-code pointers left behind and new anchors added to `NOTES.md` at the exact original
  passages. **Caught a real mistake in this pass before calling it done**: the new `CODE_NOTES.md`
  headers didn't actually match the short anchor names referenced from the code — wrote a small
  script to check every link against real header slugs and `<a id>` tags (the same method just used
  auditing Codex) rather than eyeball it, caught the mismatch, fixed the headers. 18 provider tests
  passed before and after; 123 backend tests passed afterward; AST structural comparison confirmed no
  source files changed in computation. Weather, API/database modules, and frontend readability remain.

- Readability pass: weather evaluation and caching. Continued the stated order: `severity.py`,
  `window.py`, `forecast_service.py`, and their three test files. Same standard and verification
  discipline. `WindowResult`/`_Slot` gained field documentation; the four one-line unit-converter
  helpers in `severity.py` were deliberately left undocumented — their names/signatures already say
  everything, and a "Convert X to Y" docstring would be close to the field-guide's own K3 complaint
  (dense per-function doc-comments that restate the signature) discussed with Pat this session. Two
  extended-history comments (the `data_quality` fetch-time-vs-evaluation-time anchor bug, and the
  naive-ETA datetime-equality bug) moved into two new `CODE_NOTES.md` sections, with `NOTES.md`
  anchors at the exact original passages. Wrote the new section headers to already match their
  referenced anchors this time, then ran the link-checker script anyway rather than trust that care
  alone was enough. 29 weather tests passed before and after; 123 backend tests passed afterward; AST
  structural comparison clean on the first run (no renames to trip false positives this time).
  Live-reverified against the rebuilt api container with a real near-future timestamp — learned from
  the providers pass, where a stale hardcoded date briefly looked like a regression. **Advisor caught
  one more thing**: two module docstrings had a generic `Background: CODE_NOTES.md#<topic>` pointer to
  an H2 section that just restated the docstring itself — a link resolving correctly isn't the same as
  it being useful. Removed both; kept the two precise H3-level links that actually explain something.
  API/database modules and the frontend remain.

- Readability pass: core plumbing and trip planning endpoint (first half of "API/database modules").
  This chunk was bigger than providers or weather (~800 lines across 11 files), so split into two
  sub-passes: `main.py`, `core/config.py`, `core/security.py`, `db/models.py`, `db/session.py`,
  `api/schemas.py`, `api/deps.py`, `api/health.py`, `api/trips.py` first; auth/trails/geocode next.
  Response schemas that mirror an already-documented domain type (`CheckpointWeatherOut`/
  `WindowResult`, etc.) got a one-line "mirrors X" docstring instead of re-explaining every field a
  second time — avoids two copies of the same documentation silently drifting apart. Two comments
  linked back to the naive-ETA `CODE_NOTES.md` section from the weather pass instead of restating that
  story a third time. 12 tests (health + trips) passed before and after; 123 backend tests passed
  afterward; AST-clean on all 9 files; live-reverified `/health` and `/trips/plan`. Auth, trails, and
  geocode are the second half, next.

- Readability pass: auth, trails, and geocode endpoints (second half of "API/database modules," now
  closing it out). `api/auth_schemas.py`, `api/auth.py`, `api/geocode.py`, `api/trails.py`, and their
  three test files. Two duplicated test-harness comments (the `TestClient` https:// base_url
  workaround, explained in full in one file and only referenced from the other) condensed into one
  shared `CODE_NOTES.md` explanation. The composite-primary-key `db.get()` verification story
  (advisor's chunk-13 perturbation-test catch) existed only in `NOTES.md` with no link from the code —
  added both the `CODE_NOTES.md` section and a new inbound link from `trails.py::favorite_trail`
  itself. Response schemas (`UserOut`, `TrailOut`, `PlaceOut`) got one-line docstrings rather than
  restating their already-self-explanatory fields. 37 tests passed before and after; 123 backend tests
  passed afterward; AST-clean; links verified. Live-verified more thoroughly than any pass so far,
  since this is the security-sensitive half: ran a full real auth cycle against the live server
  (register → CSRF-protected rating → `/auth/me` → logout), then cleaned up the test user/rating
  directly via `psql` afterward so the dev database wasn't left with polluted data.

**"API/database modules" is now fully done.** The frontend is the last item in the original queue.

- Readability pass: frontend plumbing and components (first half of the frontend, the last item in
  the queue). Different shape from the Python passes — JSDoc instead of Google docstrings, and no
  off-the-shelf AST-equivalence tool for TypeScript. Built one before starting: a small Node script
  using the `typescript` compiler API (`ts.createSourceFile`) — comments aren't AST nodes in
  TypeScript at all, so a plain structural dump already ignores comment/JSDoc changes with no extra
  normalization needed. Validated against both a comment-only diff and a deliberately-injected logic
  change before trusting it. `App.tsx` (~700 lines, the largest file in the project) got split into
  its own sub-pass; this one covers `lib/`, `api/`, and every component except `App.tsx`.
  `TrailCatalog.tsx` had the densest concentration of extended-history comments in the frontend, several
  duplicated near-verbatim in `PlaceSearch.tsx` — consolidated into two new `CODE_NOTES.md` topics,
  "Frontend request races" (all four async-race shapes this project has hit, including *why* the
  account-switch fix uses two different idioms on purpose) and "Keyboard accessibility." 8 frontend
  tests passed before and after; clean build; AST-clean on all 15 files; links verified. `App.tsx`
  is the final piece.

- Readability pass: trip form and results. Finished the partially edited `App.tsx` and its existing
  tests after Pat resumed with Codex. Renamed `driveResult` to `primaryResult` because it also holds
  hiking-only plans; clarified checkpoint and combined-total names. Added concise JSDoc and block
  comments, and moved route history, coordinate-parsing background, map-effect history, and forecast
  display details into `CODE_NOTES.md`. Corrected stale descriptions of map recreation and missing
  forecast timestamps, including the matching `window.evaluate` return docstring. No behavior,
  request/response fields, rendered text, or test assertions changed. All 8 frontend tests passed
  before and after, the production build passed, and all 123 backend tests passed against a disposable
  database. Syntax-tree comparisons covered all 17 currently modified TypeScript files (including
  the preceding pass) and the Python docstring correction; documentation links resolve. Lint has
  one existing `TrailCatalog` state-in-effect warning. This completes the module queue's first
  readability pass; Pat's review and real-browser confirmation remain. Nothing staged or committed.

- Full readability review by Codex: Pat requested a personal review of the entire codebase, including
  Claude's intervening work. Reviewed backend modules/tests/migrations, frontend components/clients/
  utilities/tests, styles, and supporting configuration. Kept the earlier planning pass intact;
  tightened remaining weather/provider/API/frontend explanations and clarified local names and
  shared test builders. Moved extended map, cookie, severity, and trail-seed explanations into
  `CODE_NOTES.md`. Corrected inaccurate descriptions of retry counts/delays, cache timestamps, UUID
  assignment, coordinate validation, cookie boundaries, and test coverage. No public signatures,
  model/API fields, migration operations, dependencies, calculations, or assertions changed.
  The final run passed all 123 backend tests and 8 frontend tests; the frontend build passed with
  unchanged asset hashes. AST and binding comparisons covered 54 Python files; TypeScript comparisons
  covered 22 files; CSS rules and dependency entries are unchanged. All 129 code-note references
  resolve. One existing frontend lint warning and two backend dependency warnings remain. Browser
  confirmation and Pat's review remain outstanding; all edits are unstaged and uncommitted.

- Readability convention check (2026-09-22): the existing code and CODE_NOTES.md already follow
  the agreed docstring/block/inline-comment split. Corrected stale account and combined-trip status
  in AGENTS.md, docs/design.md, and docs/requirements.md. No runtime code changed. Baseline checks:
  123 backend tests, 8 frontend tests, and frontend build passed; the existing TrailCatalog lint
  warning remains. Pat still reviews the unstaged diff.

- Variable-name follow-up (2026-09-22): checked short and mode-sensitive names separately.
  Clarified internal weather-slot fields, unit-conversion parameters, star/trail callbacks, and
  the trail-list Promise name. Public contracts and behavior are unchanged. Final checks: 123
  backend tests, 8 frontend tests, and frontend build passed; existing lint warning remains.

- Interview preparation docs check (2026-09-22): verified the running stack and trip flow for
  Pat's upcoming course interview. Updated README.md's stack, pipeline, and status descriptions
  and removed two stale claims in this file's Stack section. No application behavior changed.

- Result display extraction (2026-09-26, FR-31–33): moved the display-only `TripResult` and
  `CombinedTripResult` components, their weather labels, and combined-total calculations from
  `App.tsx` to `frontend/src/components/TripResults.tsx`. `App.tsx` still owns the form, planning
  requests, and result state. Added a drive-plus-hike Unknown-weather regression test. The moved
  render/helper bodies match the prior code; 9 frontend tests, the frontend build, and 123 backend
  tests against an isolated database passed. Lint exits successfully with the existing
  `TrailCatalog` warning. Browser appearance and Pat's diff review remain to be checked.

- ORS endpoint migration (2026-09-28, FR-1, FR-8, FR-10): HeiGIT deprecated
  `api.openrouteservice.org` and announced a September 28 shutoff. Updated the routing and
  geocoding URLs to `api.heigit.org` with their separate service prefixes. The request bodies,
  key handling, response parsing, and public API are unchanged. All 126 backend tests passed;
  live hiking, driving, and geocoding requests verified the new paths. See `NOTES.md` for the check.

- Planner and results UI (2026-09-29–30, FR-1/2, FR-31–33, FR-38, FR-61/63): moved account actions
  into the header, put the planning map beside the route form, and made the trail catalog a panel.
  Planning a trip now opens a separate map and summary view with linked checkpoint selection and
  the full timeline behind Show details. Drive plus hike results switch legs. The planning map
  refits after completed location choices, and the form presents drive endpoints before the optional
  hike destination. Later browser review moved Log in and Register to the bottom of their panel.
  The catalog now retains its local view state across panel switches and results; the drive map
  again shows the hike destination. See `NOTES.md` for the passes and checks.
  A later audit also caught an old hike request releasing a newer request's loading indicator;
  the generation guard now covers that cleanup.

- Documentation check (2026-09-30): re-verified the docs against the code (126 backend tests,
  24 frontend tests in 6 files, build, and lint with the known `TrailCatalog` warning) and a
  link/anchor checker. Fixed present-tense drift only; dated history above is left as written.
  Recorded the `TravelTimeModel` reversal as ADR-023, since ADR-015 still called the interface
  justified and `AGENTS.md` cited it as an example. Also corrected `CODE_NOTES.md`'s loading-state
  description, missing test/fixture rows, the frontend-testing scope, retry conditions, the
  design's frontend and tile notes, README's doc map, and one broken `HANDOFF.md` anchor. No code
  changed.

- Documentation reorganization (2026-09-30): at Pat's request, moved this build history out of
  `CLAUDE.md` into `docs/build-history.md` (entries unchanged), so `CLAUDE.md` is a short guide to
  the current build (700 lines down to about 130). Moved the archived `HANDOFF.md` to
  `docs/archive/`. Added a README table mapping the course field guide's core documents
  (REQUIREMENTS, DESIGN, QUEUE, FINDINGS, AGENTS, CONTRIBUTING) to this repository's files. Updated
  every reference to the moved files; all links resolve. No code changed.

- Shared coordinate fields (2026-10-29, existing location input supporting FR-1/2): extracted the
  repeated Lat/Lon inputs into `CoordinateInputs`, used for all three trip locations. App retains
  state, parsing, focus/blur handling, request invalidation, and map behavior. All 24 frontend tests,
  the production build, lint with the existing catalog warning, and `git diff --check` pass.
  Browser interaction and Pat's diff review remain pending.

- Shared API error parsing (2026-10-29, existing FR-7/38/61–67 error reporting): auth, trails, and
  planning now use `readApiError` to read application errors or provide the HTTP-status fallback.
  Each client retains its existing error class and request behavior. Ten new client-level contract
  checks passed before extraction; afterward all 34 frontend tests in seven files, the production
  build, lint with the existing catalog warning, and `git diff --check` pass. Pat's review is pending.

- Final frontend readability pass (2026-10-29, existing FR-1/31–33/38): named the search typing and
  selection actions, expanded result/heading selection into ordinary branches, and made the account
  form's login/registration requests explicit. All 34 frontend tests, the production build, lint
  with the existing catalog warning, and `git diff --check` pass. Detailed code review follows the
  remaining backend cleanup; browser interaction was not manually checked.

- Planner readability (2026-10-29, existing FR-7/9/11/15/17/20/24/56): named the return path,
  elapsed times, and per-checkpoint forecast/evaluation steps while preserving mode dispatch and
  calculation order. Nineteen planner/endpoint tests passed before editing. All 126 backend tests
  pass in a fresh temporary database seeded with the existing migrations, with two dependency
  deprecation warnings; the temporary database was removed afterward. The development database's
  existing rating exposed four catalog tests' clean-data assumption, now documented in CLAUDE.md
  and NOTES.md. Pat's code review remains pending.

- Severity readability (2026-10-29, existing FR-22/29 and FR-56 boundary): named optional
  measurements and their scores, expanded threshold matching into ordinary loops, and documented
  comparison directions. Seven new visibility cases passed on the original code before refactoring.
  All 133 backend tests pass in a fresh migrated temporary database, with the existing two dependency
  warnings; that database was removed afterward. `git diff --check` passes. Thresholds and scoring
  behavior are preserved; Pat's review remains pending.

- Weather-window readability (2026-10-29, existing FR-21/23/25/28/56): shared the two unavailable
  result constructors and made known-slot filtering, partial-data detection, horizon classification,
  and precipitation conversion explicit. Extended the all-unknown regression to protect the quality
  label and retained retrieval timestamp. All 133 backend tests pass in a fresh migrated temporary
  database, with two existing dependency warnings; that database was removed afterward.
  `git diff --check` passes. Rounding and tie-breaking are preserved; Pat's review is pending.

- Driving-time readability (2026-11-01, existing FR-9/17): expanded segment measurement and the
  zero-distance allocation into ordinary loops and branches, naming segment duration and ending
  route index. A new multi-segment zero-length regression passed before refactoring, alongside all
  11 driving/checkpoint cases. All 134 backend tests pass in a fresh migrated temporary database,
  with the existing two dependency warnings; that database was removed afterward. Calculations
  and public signatures are preserved. `git diff --check` passes; Pat's review is pending.

- Hiking-time readability (2026-11-01, existing FR-11/12/17): named slope-window distances and
  elevations, separated the hours-to-seconds conversion, and expanded elevation smoothing into
  explicit neighborhood, filtering, and averaging steps. Three smoothing cases passed before
  refactoring. All 137 backend tests pass in a fresh migrated temporary database, with the existing
  two dependency warnings; that database was removed afterward. Formula, pace factors, slope clamp,
  speed floor, and walked-path grouping are preserved. `git diff --check` passes; Pat's review is pending.

- Checkpoint readability (2026-11-01, existing FR-17/18): named target duration, arrival, final gap,
  and interpolation endpoints; expanded index bounds and zero-duration handling into branches.
  Five new boundary cases passed before refactoring. All 142 backend tests pass in a fresh migrated
  temporary database, with the existing two dependency warnings; that database was removed afterward.
  Timing, merge rules, interpolation formulas, and public signatures are preserved.
  `git diff --check` passes; Pat's review is pending.

- Forecast-cache readability (2026-11-01, existing FR-20/28/53/56 and NFR-3/4): expanded coordinate
  mappings and cached-data reconstruction into plain steps, naming the SQL query and stored row.
  Two new batch/round-trip cases passed before refactoring. All 144 backend tests pass in a fresh
  migrated temporary database, with two existing dependency warnings; that database was removed
  afterward. Expiration, retrieval timestamps, batching, missing-data behavior, storage shape, and
  transaction ownership are preserved. `git diff --check` passes; Pat's review is pending.

- Open-Meteo readability (2026-11-01, existing FR-20/28/54 and NFR-3/4): named request parameters
  and callback, expanded response normalization and positional pairing, and clarified timestamp and
  variable parsing. The new request contract and extended variable/UTC checks passed before
  refactoring. All 145 backend tests pass in a fresh migrated temporary database, with two existing
  dependency warnings; that database was removed afterward. Request settings and parsing/retry
  behavior are preserved. `git diff --check` passes; Pat's review is pending.

- ORS readability (2026-11-01, existing FR-1/8/10/54 and NFR-4): named request values and callbacks,
  expanded place/geometry/step mapping, and documented parsing/error policies. Strengthened existing
  request checks for longitude-first coordinates, hiking elevation, API-key placement, search
  filters, and timeouts; they passed before refactoring. All 29 focused provider/API cases and all
  145 backend tests pass, with two existing dependency warnings. The full suite used a fresh migrated
  temporary database that was removed afterward. Request/response behavior and public signatures
  are preserved. Reviewed the already-clear shared retry helper without rewriting it. Updated study
  notes; `git diff --check` passes. Pat's review is pending.

- Final API/auth/database readability review (2026-11-01, existing FR-38/64/65/66, FR-56, NFR-4):
  expanded session checks and built trip response models from named parts. Reviewed routers,
  schemas, auth/security helpers, database models/transactions, and ownership checks. Added three
  direct-API session rejection cases and strengthened zero-versus-missing weather checks; all 148
  cases passed before refactoring. Final verification: 148 backend tests, 34 frontend tests,
  TypeScript/production build, lint, and `git diff --check` pass. Two existing backend dependency
  warnings and one existing TrailCatalog lint warning remain. Temporary test databases were removed;
  development data is unchanged. Public behavior/schema/signatures are preserved. Updated study
  notes and CLAUDE.md; readability drafts are ready for Pat's review and the guided walkthrough.

- Event walkthrough and App clarity (2026-11-08, existing FR-1/2/3/4/12/15/38): mapped every
  implemented UI action and API-only action in CODE_NOTES.md, linking the existing deeper traces.
  Named the pending submission IDs and date-formatting pieces, and replaced the additional-hike
  non-null assertion with an explicit guard. A new session-lookup regression failed first with an
  unhandled rejection; the effect now reports failure while allowing public planning. All 35
  frontend tests, TypeScript/production build, lint, and git diff --check pass; the existing
  TrailCatalog lint warning remains. Backend code was unchanged in this chunk. Pat's code review,
  understanding, and browser/visual review remain pending. Nothing was staged or committed.

- App study comments (2026-11-08): added brief block descriptions and inline syntax explanations
  for the frontend walkthrough, preserving function JSDoc and existing requirement/ADR/reference
  links. Comments are the only source change; TypeScript emits identical JavaScript with comments
  removed. TypeScript/production build, lint, and git diff --check pass, with the existing catalog
  lint warning. Pat's review is pending; nothing was staged or committed.

Not built: the stretch items (NWS alerts/fallback, elevation profile, refresh — cut first if the week
runs short, requirements.md §1.4a). Register/login/logout (FR-38) is now built (chunk 9a); saved
trips, preferences, account deletion, notifications, admin panel, rate limiting (NFR-11), and a worker
process are still cut, see requirements.md §1.4a. Concurrent-request DB races (ADR-022) are a known,
accepted gap, not a cut feature — see NOTES.md/decisions.md.

This build record once went stale for two chunks (2026-09-19), saying "no domain logic yet"
after domain logic existed. The discovery is recorded in NOTES.md. Keep `CLAUDE.md`'s Current build
summary accurate in the same pass as each new chunk.
