# Code Notes

Explanations to consult while studying the code: algorithms, worked examples, and the reasons for
regression tests. Sections are organized by topic and linked from source comments. Keep their anchors
stable when editing. The code and its nearby comments should explain current behavior on their own.

[NOTES.md](NOTES.md) keeps the dated development history; [decisions](docs/decisions.md) records
architectural choices. This reference links to those records instead of repeating the full journal.

Topics:

- [Provider adapters](#provider-adapters)
- [Weather window evaluation](#weather-window-evaluation)
- [Forecast caching](#forecast-caching)
- [Auth and sessions](#auth-and-sessions)
- [Trail catalog](#trail-catalog)
- [Frontend request races](#frontend-request-races)
- [Trip form and result display](#trip-form-and-result-display)
- [Keyboard accessibility](#keyboard-accessibility)
- [Hiking slope windows](#hiking-slope-windows)
- [Driving durations and distances](#driving-durations-and-distances)
- [Checkpoint placement](#checkpoint-placement)
- [Trip planning order](#trip-planning-order)

## Provider adapters

Implementation: [retry.py](backend/app/providers/retry.py), [ors.py](backend/app/providers/ors.py),
[open_meteo.py](backend/app/providers/open_meteo.py). Regression tests:
[test_retry.py](backend/tests/test_retry.py), [test_ors_provider.py](backend/tests/test_ors_provider.py),
[test_open_meteo_provider.py](backend/tests/test_open_meteo_provider.py).

### Provider retry scope

The loop makes at most three attempts, not an initial attempt plus three retries. Its current
implementation sleeps for 1, 2, and 4 seconds after failures, including after the final failure before
raising. Only 429, 500, 502, 503, and 504 responses are retried. Other statuses are returned to the
adapter, which decides whether they mean a missing route or another provider error.

`request_with_retry` retries on `httpx.RequestError`, the common parent of every transport-level
failure. An earlier version caught only `httpx.TimeoutException`. `httpx.ConnectError` (DNS failure,
connection refused, network unreachable) is a *sibling* of `TimeoutException` under `RequestError`,
not a subclass of it, so a real connection failure skipped retry entirely and propagated as an
unhandled exception instead of this module's own `ProviderError`. Confirmed directly with
`issubclass(httpx.ConnectError, httpx.TimeoutException)` returning `False` before changing anything.

`test_connect_error_is_retried_then_succeeds` and `test_connect_error_gives_up_after_max_retries`
guard the fix; `test_timeout_exception_still_retries_then_succeeds` and
`test_a_retryable_status_code_still_retries_then_succeeds` confirm the already-working paths weren't
broken by broadening the except clause. No dedicated test file existed for `retry.py` itself before
this -- only indirect coverage through its two callers, and only for the status-code path, never the
exception path. See [the investigation](NOTES.md#provider-retry-connect-error) for the original trace.

### Forecast coverage window

Open-Meteo's `forecast_days` parameter anchors its coverage window to *today's midnight*, not to the
request's timestamp. Requesting 7 days late in the day therefore falls short of a genuine 7 days from
the moment of the request; 8 closes most of that gap.

Even 8 is not a full fix. Coverage ends at the fetch day plus 7, 23:45 -- a departure right at the
7-day boundary still needs its own trip duration (up to FR-7's 12-hour driving cap) and the ±15-minute
evaluation window past that. A fetch made after roughly 11:30 that day, paired with a near-maximal-
length trip departing 7 days later, can leave up to about 12 hours of the trip's tail outside coverage.
A still-within-TTL cached fetch (`forecast_service._CACHE_TTL` is 60 minutes) from late the previous
day can add close to another full day on top of that.

This residual gap is accepted, not chased further with a larger `forecast_days` or a cache-
invalidation rule: NFR-4's graceful degradation already reports the uncovered tail as Unknown
checkpoints rather than a crash or wrong data, and closing every fetch-time/duration/cache-age
combination would mean requesting well past 7 extra days for a case that's already handled safely.
`test_forecast_days_requests_8_not_7` pins the current value so it can't silently regress. See
[the coverage investigation](NOTES.md#forecast-days-coverage) for the original live measurements.

### Forecast series and severity inputs

Open-Meteo results are matched to requested cells by their positions in the response. Recorded batch
responses reported identical latitude/longitude for distinct requested cells, with differing
elevations; using returned coordinates as dictionary keys would lose that distinction. The adapter
normalizes a single-location object into a list before pairing entries. Regression coverage is in
[test_open_meteo_provider.py](backend/tests/test_open_meteo_provider.py).

Forecast variables retain provider names until the window evaluator extracts one slot. Precipitation
is a 15-minute sum in millimeters; multiplying by four produces the hourly-equivalent rate required
by severity thresholds. Each array is expected to align with the forecast timestamps.

Severity thresholds are fixed in code; the specified admin editor and severity-rules table are not
built. Imperial constants remain visible for comparison with the specification, then convert once
to metric. The highest matching rule wins. A missing weather code makes the slot unknown before
scoring; missing optional measurements skip their rules. An unrecognized non-null weather code
currently contributes severity zero, while other measurements can still raise the score.

The spike recorded null lightning potential in all 192 tested slots, leaving no threshold to tune.
The adapter still requests this variable, but scoring does not use it. This is recorded investigation
history, not a claim about every future provider response.

## Weather window evaluation

Implementation: [severity.py](backend/app/weather/severity.py),
[window.py](backend/app/weather/window.py). Regression tests:
[test_severity.py](backend/tests/test_severity.py), [test_window.py](backend/tests/test_window.py).
Specification: [design §4.5](docs/design.md#45-weather-window-evaluation),
[design §5](docs/design.md#5-severity-model).

`severity.score(slot, mode)` scores one forecast slot as the max of every matching rule --
weather code, wind gust, precipitation rate, visibility, and a two-sided temperature band -- not
just the first or highest-priority one. Thresholds stay in design.md's original imperial units,
converted once at import time, so a number in the code is still checkable against the spec table
directly. `window.evaluate(eta, forecast, mode)` rounds the ETA to the nearest 15-minute mark
(ADR-006), scores the slot at that mark plus the ones 15 minutes before and after, and keeps the
worst (tie-broken by precipitation rate, then wind gust).

### Why data_quality is anchored to fetch time, not evaluation time

`data_quality` is `NATIVE_15` when the worst slot is within Open-Meteo's ~48-hour native
15-minute horizon, `INTERPOLATED` beyond it. An earlier version measured that horizon from
`datetime.now(UTC)` -- the moment `evaluate()` happened to run -- rather than from
`forecast.fetched_at`, when the data was actually retrieved. The same cached forecast,
re-evaluated later with no new fetch, could silently flip from `INTERPOLATED` to `NATIVE_15`
purely because real time had passed; waiting doesn't improve the resolution of data already
sitting in the cache. `test_data_quality_is_anchored_to_when_the_data_was_fetched_not_to_evaluation_time`
reproduces it directly: a forecast fetched an hour ago, for a slot just past the horizon from
that fetch but still within it from now, must stay `INTERPOLATED`. See
[the investigation](NOTES.md#data-quality-anchor) for the original trace.

### Why a naive ETA is normalized instead of rejected

Python's `datetime` equality never raises for a naive-vs-aware comparison -- it just always
returns `False`. `_slot_at`'s `forecast.times.index(target)` relies on that equality, and
`forecast.times` is always UTC-aware, so a naive `eta` used to make every lookup silently miss,
with the whole checkpoint coming back Unknown and no error anywhere. Fixed at both the API
boundary (`app/api/schemas.py` assumes UTC for a naive `departure_at`) and defensively here,
since this function shouldn't depend on every caller having remembered to normalize first. See
[the investigation](NOTES.md#naive-eta-bug) for the original reproduction.

## Forecast caching

Implementation: [forecast_service.py](backend/app/weather/forecast_service.py). Regression
tests: [test_forecast_service.py](backend/tests/test_forecast_service.py). Specification:
[design §4.4](docs/design.md#44-forecast-retrieval-and-caching).

Checkpoint coordinates snap to a 0.02-degree (~2km) grid cell before any cache lookup or fetch,
so nearby checkpoints share one cached row and one live request. A cache row is trusted only
while unexpired (`expires_at`, a 60-minute TTL matching HRRR's own update cadence) -- an expired
row is a cache miss, not a stale hit. `get_forecasts` doesn't commit the database session itself;
the caller owns that boundary, but it does flush after writing, since the session has autoflush
off and a later read in the same session (a repeated request, or this module's own cache-hit
test) otherwise wouldn't see what was just written.

A weather-provider failure degrades only the cells that needed a live fetch to Unknown (NFR-4)
-- cells already served from cache are unaffected, since the outage never touches them.
`forecast_fetched_at` on a cache hit is the row's own original fetch time, not the moment it was
read back out of the cache (FR-28); `_deserialize` reads it from `row.fetched_at` specifically
for this reason, checked by `test_fr28_a_cache_hit_reports_the_original_fetch_time_not_now`,
which supplies a row twenty minutes old so replacing its timestamp with the lookup time would fail.

There is a small distinction between a fresh object's timestamp and the stored row's timestamp:
the provider parser assigns `Forecast.fetched_at`, then `_store_in_cache` samples its own current
time for all rows in that store operation. A cache hit preserves that stored timestamp. The code
does not copy the fresh object's timestamp verbatim into the row; this readability pass documents
the existing behavior without changing it. Grid spacing is measured in degrees, so “roughly 2 km”
is an approximation, not a fixed cell width at every latitude.

## Auth and sessions

Implementation: [security.py](backend/app/core/security.py), [auth.py](backend/app/api/auth.py),
[auth_schemas.py](backend/app/api/auth_schemas.py), [deps.py](backend/app/api/deps.py). Regression
tests: [test_auth_api.py](backend/tests/test_auth_api.py). Specification:
[design §10](docs/design.md#10-security-and-privacy).

Passwords are hashed with Argon2id (`security.hash_password`). Sessions use a signed JWT with a
seven-day expiry, carried in an HttpOnly, Secure, SameSite=Lax cookie. Authenticated mutations also
check the readable `csrf_token` cookie against the `X-CSRF-Token` request header.

### Browser authentication boundaries

The local frontend and API use different ports, so they have different origins. Credentialed fetches
and the API's CORS configuration allow the frontend to work with the API response and cookies.
Cookies are not isolated by port: the frontend can read the non-HttpOnly CSRF cookie on the same
host. The session cookie is HttpOnly, so JavaScript instead calls `/auth/me` to identify the account.

Secure restricts cookie transmission to secure connections, with localhost behavior verified during
development. SameSite=Lax limits cross-site sending; it does not mean “never sent cross-site,” since
some top-level navigations qualify. Likewise, HttpOnly prevents reading the cookie value through
JavaScript; it does not make the application immune to script injection. Earlier comments collapsed
these distinct boundaries into stronger claims than the attributes provide.

Logout, rating, and favorite mutations require both a session and matching CSRF values. Registration
and login establish the cookies. A page unable to read the CSRF cookie cannot derive the matching
header merely by causing a browser request. The server explicitly checks both token presence and
equality. Logout clears browser cookies; it does not revoke copies of an issued JWT.

Registration assigns a UUID before flushing the insert. The flush sends pending writes to the
database; the request's `get_db` dependency commits after successful handling or rolls back on an
exception. Tests override that dependency with a session they roll back afterward. This isolation
depends on tests not committing their own changes.

### Why the auth test client uses an https:// base URL

`TestClient`'s default `http://testserver` host means httpx's cookie jar never resends a `Secure`
cookie on a later request in the same test -- every request after the first would look signed-out,
breaking any test that registers or logs in and then makes a second call. This is a test-harness
artifact, not a real bug: confirmed directly against the actual running server that a Secure cookie
round-trips fine over real `http://localhost:8000`, since curl and real browsers (unlike a bare
cookie jar) specifically treat `localhost` as a trustworthy origin. Fixed by giving the auth and
trails test clients `TestClient(app, base_url="https://testserver")` instead -- zero production code
involved.

## Trail catalog

Implementation: [trails.py](backend/app/api/trails.py). Regression tests:
[test_trails_api.py](backend/tests/test_trails_api.py). Specification:
[design §6/§7.6](docs/design.md#6-data-model) ([ADR-021](docs/decisions.md)).

A small, curated, DB-seeded catalog, not a live external search (ADR-021) -- `list_trails`'s search
is a plain case-insensitive substring match on the name, which is enough at this scale. Average
rating is computed on read (`AVG`/`COUNT` via SQL) rather than denormalized onto `Trail`; see
`models.py`'s `TrailRating` docstring for why.

### Why the composite-PK favorite/rating lookup is trustworthy

`favorite_trail`/`rate_trail`/etc. look up an existing row with
`db.get(TrailRating, {"trail_id": ..., "user_id": ...})` -- a dict for a composite primary key. A
passing "no duplicate favorite" test can't by itself distinguish "the lookup genuinely works" from
"the lookup silently does nothing and something else happens to prevent the duplicate." Verified by
perturbation: temporarily skipped the existence check in `favorite_trail` and reran
`test_favoriting_twice_does_not_duplicate`, which then failed with a real
`psycopg.errors.UniqueViolation` -- confirming the dict-based composite-PK lookup, and the
duplicate-prevention check built on it, are both genuinely load-bearing. See
[the investigation](NOTES.md#composite-pk-lookup) for the original trace.

### Trail seed provenance

[Migration 0004](backend/alembic/versions/0004_trails.py) fixes five catalog rows at their recorded
coordinates and measurements. The original investigation used named OSM trail ways and landmarks,
checked routes through the app, and inspected ORS instructions. Blue Lakes used the established
default coordinates (ADR-012/018/019/020). Hanging Lake stayed on its named trail. Royal Arch followed
Chautauqua, Bluebell Hiking, and Royal Arch trails to the named viewpoint. Maroon Lake used its named
trail junctions. Montrose deliberately retains the documented case that also follows streets,
including Tributary Street, North Maple Avenue, and Riverbottom Drive.

The seed distances came from route planning. Elevation gains were derived from the returned
checkpoints, not an `elevation_gain_m` field in the planning response. The journal records Blue Lakes
at 467 m gain with this sampling, compared with 527.8 m from the earlier full-resolution geometry
calculation. That sampling difference is an accepted limitation of the catalog measurements.
The migration defines its own lightweight table for insertion, keeping its historical schema
independent of future ORM changes. No seed values or migration operations changed in this pass.

### Catalog view state

The API returns each trail's aggregate rating, not the current user's individual rating. The
frontend records “Your rating” locally after a successful mutation and clears it on account changes
or reload. The catalog stays mounted while hidden by the route panel or results, so switching views
does not clear its local search, tab, or ratings. The favorites endpoint supplies both the
favorite-button id set and the favorites view.
That view shows all favorites and ignores the public catalog's search text.

Removing a favorite updates the visible list immediately because the list effect's query, view, and
account dependencies have not changed. Mutation handlers clear their busy indicator in `finally`,
even if they ignored the response after an account switch. Account checks and their regression
history are described under [frontend request races](#frontend-request-races).

## Frontend request races

Implementation: [App.tsx](frontend/src/App.tsx), [PlaceSearch.tsx](frontend/src/components/PlaceSearch.tsx),
[TrailCatalog.tsx](frontend/src/components/TrailCatalog.tsx). Regression tests:
[App.test.tsx](frontend/src/App.test.tsx), [PlaceSearch.test.tsx](frontend/src/components/PlaceSearch.test.tsx),
[TrailCatalog.test.tsx](frontend/src/components/TrailCatalog.test.tsx).

React doesn't cancel a `fetch` just because the component moved on -- a slower, earlier request can
still resolve and call its own `.then()`/`.catch()` after something newer has already changed what's
on screen. An external audit found four real instances of this across three different shapes, each
needing a different fix because the "what changed" signal is different in each case.

### Debounced search: a cancelled flag in the effect's own cleanup

`PlaceSearch`'s and `TrailCatalog`'s search effects both debounce with `setTimeout`, but clearing the
*timer* on a new keystroke doesn't cancel a request already in flight by the time a newer one starts
-- a slower "Denver" search resolving after a faster "Boulder" one used to overwrite Boulder's results
with stale ones. Fixed with a `let cancelled = false` closure variable local to that effect run,
checked before applying the response; the effect's own cleanup function (which React calls before the
*next* run starts, whether from a new keystroke or an unmount) sets it `true`. This is the natural fit
specifically because the request lives entirely inside one `useEffect` run, which already has a
cleanup hook to flip the flag in.

### A multi-step submission: a shared generation counter

`App.tsx`'s `handleSubmit` isn't a single effect -- it's a sequence that can `await` two separate
`planTrip()` calls (a drive leg, then a chained hike leg), and the thing that can go stale is "the
inputs this whole submission was for," which can change from several different places (a catalog
pick, a map click, an input's `onBlur`, or a settings control's `onChange`), not just a re-run of the
same effect. A single closure-scoped `cancelled` flag doesn't fit that shape. Instead,
`requestGenerationRef` is a ref holding a counter; anything that invalidates in-flight work calls
`invalidateInFlightRequest()` to bump it. `handleSubmit` captures its own generation number at the
start and checks it's still current after each `await`, in both the success and catch paths, before
touching state. This was built incrementally and had real gaps caught along the way -- see
[the investigation](NOTES.md#frontend-stale-plan-response) for the missing call sites (mode, pace,
out-and-back, and departure-time controls didn't call `invalidateInFlightRequest()` at all on the
first pass).

Hiking pace and out-and-back settings clear only the displayed result that uses them: the primary
result in hiking mode, or the additional hike in driving mode. They still increment the shared
counter, so even a pending driving response is discarded. The current implementation uses one
counter for the entire submission rather than one per leg. Clearing a displayed result and
invalidating a pending response are related but distinct operations.

The submit button stays disabled until the request sequence finishes. Input changes invalidate its
responses but do not cancel the network calls. `invalidateInFlightRequest()` clears loading itself,
so an input change never leaves the button disabled. A request's `finally` clears loading only if its
generation is still current; otherwise an abandoned hike request finishing late would release the
loading indicator of a newer plan that is still running. `App.test.tsx` reproduces that overlap.

`App.test.tsx` stubs the auth, catalog, and map components to isolate this counter. PlaceSearch stays
real, but its geocoding function is mocked explicitly. Relying on its empty-query guard to prevent
network access would make a later query-typing test call the real backend. For this counter, one test
changes the mode during a pending request and its control checks that an unchanged form displays
results; another starts a new plan while an abandoned hike request is still pending.

### Account switching: a live ref for handlers, a cancelled flag for effects

`TrailCatalog.tsx` has two different account-switch races, fixed with two different idioms on
purpose, not by accident:

- `handleRate`/`handleToggleFavorite` are plain event handlers, not effects -- there's no cleanup hook
  to flip a flag in, and a handler's own closure over `currentUser` is frozen at the render that
  created it, so it can't tell "has the account changed since I started." Fixed with a
  `currentUserRef` that a small effect keeps mirroring the live `currentUser` value; each handler
  captures the account it was called for, then compares against `currentUserRef.current` after every
  `await` before writing state. See [the investigation](NOTES.md#frontend-account-switch-mutation-race)
  for the original reproduction (a slow rating from account A landing under account B).
- The `listFavorites()` effect that drives both "My Favorites" and the favorite-button state, by
  contrast, *is* an effect keyed on `[currentUser]` -- so the same `cancelled`-flag-in-cleanup pattern
  as the debounced search above is both sufficient and the more idiomatic fit; no ref needed. This one
  was missed on the first account-switch fixing pass (the mutation handlers got fixed, this sibling
  effect didn't) -- worse than a display bug, since it fed the favorite button's own state, so a stale
  response could make the next click send the wrong mutation. See
  [the investigation](NOTES.md#frontend-account-switch-effect-race) for the reproduction.

## Trip form and result display

Implementation: [App.tsx](frontend/src/App.tsx). Request regression tests:
[App.test.tsx](frontend/src/App.test.tsx). These tests cover submission state, not every display helper
or real map interaction described below.

### Default demo route

The form starts with Blue Lakes Trail #201 in the Mt. Sneffels Wilderness, from its trailhead to the
mapped trail near Lower Blue Lake, with out-and-back enabled. The original investigation compared
the destination with the lake's OSM shoreline polygon and found the closest mapped trail point about
99 m away. The trail crosses the outlet river rather than following the shore. Recorded routing
instructions named the trail, while earlier in-town examples sometimes followed parallel streets.
These are the reasons for this demo location; they are not guarantees about every future route.
See [ADR-012 and ADR-017 through ADR-020](docs/decisions.md) for the coordinate history.

### Map props and camera state

`useMemo` keeps parsed coordinate objects stable while their text fields are unchanged, and
`useCallback` keeps the map-pick handler stable until the selected field changes. These identities
matter because MapView's effects depend on them. Earlier comments said every new callback rebuilt
the map; that described an older implementation. The current [MapView](frontend/src/components/MapView.tsx)
creates the map in an effect with no dependencies, draws routes and markers in another effect, and
attaches the click listener separately. A callback change now refreshes the listener rather than
recreating the map. Stable coordinate objects also avoid unnecessary drawing-effect runs.

Map cleanup resets its camera refs along with the map instance. Development StrictMode can repeat
effect setup and cleanup while preserving refs and state, so a recreated map needs its own initial
fit. Before a route exists, `App` increments `mapFitRequest` after a place or catalog selection and
when a changed coordinate field loses focus. `MapView` fits the available endpoints initially and
whenever that request changes. A map click updates its marker without changing the request, keeping
the user's camera position. If no endpoints are valid, it waits until one becomes valid to fit.
Once a route exists, `MapView` fits each new route object once. Selecting a checkpoint pans to its
marker without changing the zoom. The additional hike marker is drawn outside the route/picker
branch so it remains visible over a driving route. Checkpoint circles avoid requiring marker-icon
assets for those weather markers.

Origin or primary-destination changes clear both displayed plans because an additional hike begins
at the drive's destination. Changing only the additional hike's destination preserves the displayed
drive. Typed coordinates trigger this clearing on blur, so the route remains visible while editing.

### Coordinate text parsing

JavaScript's `Number("")` returns zero. Submitting direct numeric conversions once let a cleared
coordinate field become an unintended location with latitude or longitude zero. `toPoint` explicitly
rejects blank text and conversions yielding `NaN`; both the map and submit handler use that result.
It does not check finiteness or latitude/longitude ranges. Geographic validation belongs to the API.
Its `null` result treats missing and unparseable input alike; it does not distinguish those cases.

### Forecast display details

The primary result can be driving or hiking. When driving includes a hike, the frontend submits a
second independent plan starting at the drive's destination and arrival time (ADR-015). The combined
view adds distances, durations, and unknown-checkpoint counts, and takes the highest known severity.
If both severities are unknown, the combined severity stays unknown. A failed hike request leaves
the completed driving result visible. Out-and-back applies to hiking only; no drive-home leg is added.

An earlier display omitted `partial_data` and `data_quality` even though the API supplied them.
`DataQualityNote` now shows `*` for partial data, otherwise `~` for interpolated data. Partial data
takes precedence if both apply. Unavailable weather uses the severity's Unknown label instead of a
separate flag. The interpolated label follows the backend's fetch-relative horizon heuristic.

The condition tooltip carries the retrieval timestamp (FR-28/NFR-7) and, when it differs from the
checkpoint ETA, the worst-slot timestamp (FR-23). The tooltip keeps the table at eight columns; it
does not make retrieval time permanently visible. An earlier comment incorrectly said retrieval
time must be null for unavailable weather: a fetched forecast with no usable slots at this ETA still
has a retrieval timestamp. The helper shows either timestamp when applicable and compares parsed
instants so equivalent ISO timestamps with different offsets do not produce a false difference.
See [window.py](backend/app/weather/window.py) for the source of these fields.

## Keyboard accessibility

Implementation: [PlaceSearch.tsx](frontend/src/components/PlaceSearch.tsx),
[StarRating.tsx](frontend/src/components/StarRating.tsx). Specification: NFR-14.

Search results and interactive star ratings are real `<button>` elements, not a `<span onClick>` or
`<li onMouseDown>` -- only a real button is keyboard-focusable and Enter/Space-activatable for free.

The first attempt at this fix kept `onMouseDown` as the selection handler on the new button, which
looked focusable but was functionally dead on Enter: a keyboard-triggered activation fires `click`
directly and skips `mousedown` entirely, so `onMouseDown` never fires for it at all. The actual fix
uses `onClick`, which fires for both a mouse click and a keyboard Enter/Space.

Switching away from `onMouseDown` also meant reworking how `PlaceSearch`'s dropdown closes: the
original version delayed closing on blur with a `setTimeout` so a mouse click could register before
the list unmounted, but naively closing immediately on blur would unmount a result button the instant
Tab moved focus toward it (native blur fires immediately on Tab), making it unreachable by keyboard at
all. The fix checks `event.relatedTarget` against the whole widget's container in a single
container-level `onBlur`, to tell "focus moved elsewhere inside this component" (don't close) from
"focus actually left" (close) -- this supports both Tab navigation into a result and a plain
click-away-to-dismiss. See [the investigation](NOTES.md#frontend-keyboard-accessibility) for the
original bug and fix.

**Not browser-verified.** No headless-browser tool is available in this environment, so this is
build-clean and reasoned through carefully, but the keyboard behavior specifically -- which only shows
up by actually tabbing through the page -- has never been confirmed in a real browser.

## Hiking slope windows

Implementation: [tobler.py](backend/app/planning/travel_time/tobler.py).
Regression tests: [test_tobler.py](backend/tests/test_tobler.py).
Model specification: [design §4.2](docs/design.md#42-hiking-travel-time-toblers-hiking-function).

### What the model calculates

`cumulative_times` estimates elapsed hiking seconds at every route point. It uses route geometry,
elevation, and the selected pace; the provider's hiking duration is not an input (ADR-004 in
[decisions](docs/decisions.md)). These are estimates from the chosen model, not a guarantee of a
particular hiker's speed.

The model smooths elevation using a centered five-point moving average. It averages the available
values in each neighborhood, with smaller neighborhoods at the ends. Missing elevations are excluded
from the average, so a missing point can receive an estimate from its neighbors. A neighborhood with
no known elevations stays `None`. Routes with fewer than five points skip smoothing, since averaging
most of a short route together can erase its climb.

Slope is elevation change in meters divided by horizontal path distance in meters. Tobler's formula
is `6 * exp(-3.5 * abs(slope + 0.05))` km/h, multiplied by the pace factor. The formula's peak is at a
gentle downhill grade of -0.05. This implementation clamps grade to ±1 and floors speed at 0.5 km/h.
If a measurement window has a missing endpoint elevation after smoothing, or zero path distance, it
uses a flat slope.

### Comparison with ORS hiking durations (2026-09-28)

Both comparisons use the same ORS route for each one-way hike, without rest stops. Blue Lakes was a
live request on 2026-09-28; Montrose uses the recorded response in
[ors_hiking_route.json](backend/tests/fixtures/ors_hiking_route.json).

| Route | Distance | ORS duration | Our average-pace estimate |
| --- | ---: | ---: | ---: |
| Blue Lakes Trail #201 | 5.00 km | 60.0 min | 91.2 min |
| Montrose Riverway | 3.06 km | 36.7 min | 36.9 min |

For Blue Lakes, our slow, average, and fast settings gave 113.2, 91.2, and 76.2 minutes. The
slope-based estimate was longer on this steep route; the two estimates nearly agreed on the flatter
Montrose route. This illustrates why [ADR-004](docs/decisions.md) uses route elevation and the user's
selected pace instead of the provider's hiking duration. It does not establish which estimate is
closer to a real hiker's time. Fitness, trail conditions, and stops matter, and a future ORS route
could have different geometry or elevations.

### Why short segments share a slope

Individual route segments can be shorter than five meters. Small elevation differences over such
short distances can produce noisy slope estimates. The model groups consecutive segments until their
total distance reaches five meters, or the route ends, and measures one slope across that window.

An earlier implementation reused the previous segment's slope for short segments. A whole run of
short segments could therefore inherit a flat slope even while climbing. Changing only how densely
the route was sampled could make the estimated hike dramatically faster.

`test_dense_short_segments_do_not_ignore_real_elevation_gain` compares the same 400 m route and 80 m
climb sampled at roughly 4 m and 8 m intervals. After the fix, an earlier audit recorded about 568.9 s
and 562.1 s respectively. Some difference remains because smoothing uses a number of points rather
than a fixed distance. The test allows that small difference while catching the earlier large error.
The original reproduction and fix are recorded in [the development notes](NOTES.md#tobler-dense-segments).

### Why distance must follow the path

Both the five-meter threshold and the slope calculation use the sum of the individual segment
lengths. The distance directly between a window's endpoints can be much shorter on a bend. Dividing
the climb by that shortcut would make the slope artificially steep.

An earlier audit demonstrated the problem with a 12.12 m path and 2.42 m ascent: the buggy calculation
took about 17.45 s for a straight route and 67.86 s for a hairpin. Accumulating the actual segment
lengths fixes the denominator. The same lengths are then reused to calculate each segment's time.
See [the hairpin investigation](NOTES.md#tobler-hairpin-regression) for the original measurements.

Each segment still gets its own cumulative time, even though several segments share a slope and
speed. This preserves the one-result-per-route-point alignment that checkpoint interpolation needs.

### Why the hairpin regression uses a 150-degree turn

`test_hairpin_bend_does_not_appear_artificially_steep` constructs a straight path and a bent path
with matching lengths and elevation gains. Its coordinate helper uses a local approximation, so the
test checks the resulting distances with the production `haversine_km` function.

The test's first version used a full 180-degree reversal. At those coordinates, its endpoints
coincided to floating-point precision. The old endpoint-distance calculation then reached its
zero-distance guard and treated the climb as flat. That reproduced a different failure and could
have accepted a fix that still mishandled ordinary bends.

A 150-degree turn keeps the endpoints close but distinct. The test explicitly checks that their
distance exceeds 0.5 m and is less than half the walked distance before comparing durations. The
recorded check against the buggy code then gave about 43.58 s for the hairpin versus 17.53 s straight,
the expected direction of failure. These are historical measurements from
[the test investigation](NOTES.md#tobler-hairpin-regression), not additional assertions in the test.

`test_real_montrose_route_takes_a_plausible_time` also checks the recorded 3.05 km route from ADR-010.
Earlier checks after both fixes put it at about 36.95 minutes. It is a useful real-data sanity check,
but its gentle terrain does not replace the synthetic short-segment and hairpin regressions.

## Driving durations and distances

Implementation: [driving.py](backend/app/planning/travel_time/driving.py) and
[geo.py](backend/app/planning/geo.py). Regression tests: [test_driving.py](backend/tests/test_driving.py).

A provider **step** is a driving instruction spanning a range of route points. A **segment** joins
two adjacent points. A step can therefore cover several segments. Its `way_points` are the start and
end indices in the route geometry.

The driving model preserves each step's provider-supplied duration and distributes it among those
segments according to horizontal length. For example, a 300-second step with segments of 100 m and
200 m assigns them 100 seconds and 200 seconds. `test_fr9_distributes_step_duration_proportionally_by_length`
checks this ratio, and the recorded-route test checks the final time against the provider's total.

The lengths come from the geometry, rather than the step's reported `distance_m`. Both driving and
hiking use `geo.haversine_km` to measure surface distance between longitude/latitude coordinates, in
degrees, on a sphere with radius 6371 km. `cumulative_distances_m` adds those distances along the path
and converts to meters. These distances ignore elevation and are available at every route point.

If a step contains segments but their total length is zero, its first segment receives the whole
duration. This avoids dividing by zero while preserving elapsed time; the zero-length regression
uses two coincident points and a five-second duration. A step whose start and end indices are the
same contains no segments, so the current loop assigns it no time.

Both travel-time models return one cumulative time per point, which lets checkpoints fall within a
provider step. Driving retains the provider's estimates of road travel time (ADR-002/003); hiking
calculates its own slope-based estimate (ADR-004). Their different inputs are handled by the
[planner's mode selection](#trip-planning-order).

## Checkpoint placement

Implementation: [checkpoints.py](backend/app/planning/checkpoints.py).
Regression tests: [test_checkpoints.py](backend/tests/test_checkpoints.py).
Specification: [design §4.3](docs/design.md#43-checkpoint-generation).

The generator consumes route geometry and an aligned list of elapsed seconds. It does not need to
know which travel-time model produced that list. The times must be non-decreasing so binary search
can find the segment containing each target time.

By default, targets start at zero, repeat every 900 seconds, and finish at the exact total duration.
If the penultimate target is less than 120 seconds before arrival, it is removed. For a 901-second
trip, `[0, 900, 901]` becomes `[0, 901]`. This rule also removes the starting target on trips shorter
than two minutes; that existing behavior is preserved. The loop's 500-target safety cap prevents
unbounded iteration and is separate from the planner's trip limits.

For a route with times `[0, 800, 1600, 2400]`, the 900-second checkpoint falls between the second and
third points. Its fraction through that segment is `(900 - 800) / (1600 - 800) = 0.125`. That same
fraction interpolates longitude, latitude, elevation, and cumulative distance. Its ETA is the
departure timestamp plus 900 seconds.

Interpolation uses a linear blend between adjacent values, a local approximation intended for
closely spaced route points. The helper was previously named `_lerp`, a common abbreviation for
linear interpolation; `_interpolate_linear` spells out its role. If either endpoint's elevation is
missing, the interpolated elevation remains unknown. If both endpoint times are equal, the fraction
defaults to zero rather than dividing by zero.

`bisect_right` finds the position after all times equal to the target. Subtracting one picks the
last point at or before it, then a bounds check keeps a following point available for interpolation.
The recorded Montrose-route regression checks the combined hiking-time and checkpoint calculations:
its rounded checkpoint minutes are `[0, 15, 30, 37]`.

## Trip planning order

Implementation: [trip_planner.py](backend/app/planning/trip_planner.py).
Regression tests: [test_trip_planner.py](backend/tests/test_trip_planner.py).

The planner gets a route, chooses its travel-time model, places checkpoints, retrieves forecasts,
and evaluates weather around each arrival. It returns data classes; the API layer handles HTTP
request validation and translates exceptions into responses. Routing uses `(longitude, latitude)`;
the forecast service expects `(latitude, longitude)`, so the planner builds that coordinate list
explicitly from the checkpoints.

For an out-and-back hike, the reversed geometry is appended before measuring distance or time.
Skipping the first reversed point avoids duplicating the turnaround. Recalculating over the whole
path lets Tobler account for slopes changing direction on the return. The returned geometry is the
same path used for checkpoints, so the map can draw the full route between them.

Hiking's 50 km limit is checked after adding any return leg and before calculating travel time.
Driving's 12-hour limit is checked after distributing step durations. Both checks happen before
forecast retrieval, so an oversized trip is rejected without spending weather requests.

The driving limit was once missing despite being listed as built. Its regression assigns a short
synthetic route a 13-hour step duration, so it can test the limit without a large route fixture. The
original failing test reached a live weather call because the early rejection was absent; see
[the investigation](NOTES.md#driving-duration-limit). Test providers should be mocked even when a test
expects an earlier failure. The current regression and its assertions are unchanged in this pass.

Mode selection remains a plain branch: driving takes geometry and provider steps, while hiking takes
geometry and pace. The shared result shape is useful to checkpoint generation, but a shared input
interface would require parameters one model does not use. The original reasoning is preserved in
[the planning notes](NOTES.md#planning-mode-dispatch).

The forecast service reads and may populate the cache using the supplied database session; the
caller owns the commit or rollback. A handled weather-provider failure leaves affected checkpoints
unknown. Routing failures propagate because no usable route is available. The trip summary selects
the highest known severity and retains the first checkpoint on a tie, counting unknown checkpoints
separately. If all severities are unknown, both worst-severity fields remain `None`.
