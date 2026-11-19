# Code Notes

Explanations to consult while studying the code: algorithms, worked examples, and the reasons for
regression tests. Sections are organized by topic and linked from source comments. Keep their anchors
stable when editing. The code and its nearby comments should explain current behavior on their own.

[NOTES.md](NOTES.md) keeps the dated development history; [decisions](docs/decisions.md) records
architectural choices. This reference links to those records instead of repeating the full journal.

Topics:

- [Event walkthrough](#event-walkthrough)
- [Provider adapters](#provider-adapters)
- [Weather window evaluation](#weather-window-evaluation)
- [Forecast caching](#forecast-caching)
- [Auth and sessions](#auth-and-sessions)
- [Trail catalog](#trail-catalog)
- [Frontend API errors](#frontend-api-errors)
- [Frontend request races](#frontend-request-races)
- [Trip form and result display](#trip-form-and-result-display)
- [Keyboard accessibility](#keyboard-accessibility)
- [Hiking slope windows](#hiking-slope-windows)
- [Driving durations and distances](#driving-durations-and-distances)
- [Checkpoint placement](#checkpoint-placement)
- [Trip planning order](#trip-planning-order)

## Event walkthrough

This is a map of the current application's user actions, automatic effects, and API-only actions.
Trace one action at a time: **trigger → handler → request, if any → lasting data → display**.
The frontend entry is [main.tsx](frontend/src/main.tsx); its main state owner is
[App.tsx](frontend/src/App.tsx). API paths below all start with `/api/v1`.

An event handler runs because something happened, such as a click. Calling a state setter asks React
to render the component again. Props carry the resulting values and callbacks to children. An effect
runs after rendering when its listed dependencies change; it handles outside work such as requests
or Leaflet updates. A callback is just a function passed to another component to call later.

### Opening or reloading the application

1. `main.tsx` mounts `App`. Its initial state selects hiking, the Blue Lakes endpoints, average
   pace, out-and-back, and the browser's current local departure time. Reloading resets this
   in-memory form and result state; it does not erase database rows or browser cookies.
2. `MapView` creates a Leaflet map, tile layer, and layer group. It draws endpoint markers and fits
   the initial view. Tile requests go from the browser to OpenStreetMap tile servers, independently
   of the FastAPI planning API.
3. App's session effect calls `api/auth.ts::me()` → `GET /auth/me` → `auth.py::me()` →
   `deps.py::get_current_user()`. The dependency verifies the session JWT and loads its user row.
   Success returns public ID/email. A 401 becomes `null` in the client. Other failures now display
   a message while public planning stays available. Effect cleanup ignores replies from a discarded
   effect run; it does not cancel the HTTP request.
4. `TrailCatalog` is mounted even when its panel is hidden. Its effect waits 300 ms and loads the
   public catalog. A restored account causes its account-dependent effects to run as well.

Development `StrictMode` deliberately repeats effect setup/cleanup checks. An empty dependency list
means setup on mount, with cleanup on unmount; it does not promise one network request in development.

### Opening account controls, typing credentials, registering, and logging in

Implementation: [AuthBar.tsx](frontend/src/components/AuthBar.tsx), [auth.ts](frontend/src/api/auth.ts),
[auth.py](backend/app/api/auth.py), and [auth_schemas.py](backend/app/api/auth_schemas.py).

- Clicking the account summary opens/closes a native HTML `details` element. Typing changes local
  `email` and `password` state; neither action sends credentials to the server.
- Submitting calls `AuthBar.handleSubmit`. `preventDefault()` prevents normal form navigation.
  The clicked submit button selects register or login; Enter normally uses the first, Log in.
  Browser field validation and the frontend registration-length check can stop submission early.
- Registration calls `register(email, password)` → `POST /auth/register`. Pydantic validates email
  and minimum password length and lowercases email. The handler rejects a known email, hashes the
  password with Argon2id, adds a `User`, and flushes the insert. The database stores the hash, never
  the plaintext password. Successful request cleanup commits the transaction.
- Login calls `login(email, password)` → `POST /auth/login`. The handler looks up the normalized
  email and verifies its stored hash. Unknown email or wrong password returns 401.
- Both successful actions set a signed session cookie and an independent readable CSRF cookie,
  return public ID/email, and call `onAuthChange(account)`. App stores the account; AuthBar clears
  credentials and closes the panel. Failure displays a local error; `finally` releases busy state.

`credentials: "include"` allows the browser to include/accept cookies for these requests. JavaScript
cannot read the HttpOnly session cookie. See [browser authentication boundaries](#browser-authentication-boundaries).

### Logging out and reacting to an account change

`AuthBar.handleLogout` → `api/auth.ts::logout()` → `POST /auth/logout`. The client echoes the readable
CSRF cookie in a header. The backend requires a current account plus matching CSRF cookie/header,
then clears both cookies and returns 204 (no response body). Only after success does the frontend
call `onAuthChange(null)` and close the panel. Logout does not revoke a copied, unexpired JWT.

When App's `currentUser` changes, `TrailCatalog` receives the new prop. It clears local personal-rating
feedback. Signed-out state clears favorite IDs and selects All Trails; signed-in state fetches
`GET /me/favorites` to populate favorite buttons. Its list-loading effect also reruns. Cleanup flags
ignore obsolete effect replies; mutation handlers compare the initiating account with a current-user
ref before updating the screen. These checks do not undo a write the server already accepted.

### Switching planning panels

Browse trails calls `handleBrowseTrails`: disable map picking and select the trails panel. Plan a
route selects the route panel. These clicks do not calculate a route or save anything. The catalog
stays mounted behind `hidden`, preserving its query and view across switches and trip results.
PlaceSearch components in the route form can unmount when leaving that form and lose their local
search text; the coordinate values remain in App.

### Focusing, editing, and leaving coordinate inputs

Implementation: [CoordinateInputs.tsx](frontend/src/components/CoordinateInputs.tsx) and App.

- Focus calls `rememberCoordinateBeforeEdit`, storing the old text in a ref.
- Each edit calls the parent's latitude/longitude setter. The child owns no coordinate state.
  App keeps strings so blank and partially typed values remain editable. `toPoint` derives numeric
  coordinates for the map/submission; blanks and NaN conversions produce `null`. Geographic bounds
  are validated by the API when submitting.
- Blur calls `finishMainCoordinateEdit` or `finishHikeCoordinateEdit`. If the text did not change,
  nothing is cleared. A changed main endpoint clears both results; a changed additional-hike endpoint
  clears only that hike. Both invalidate pending submissions and request a map fit.

Typing can redraw map markers before blur. Request invalidation happens on the changed field's blur,
not every keystroke. No coordinate edit calls the planning API by itself.

### Typing a place search, choosing a suggestion, and leaving suggestions

Implementation: [PlaceSearch.tsx](frontend/src/components/PlaceSearch.tsx),
[geocode.ts](frontend/src/api/geocode.ts), [geocode.py](backend/app/api/geocode.py).

1. `handleQueryChange` stores text and opens suggestions.
2. The query effect waits 300 ms. A newer edit clears the previous timer; cleanup also marks any
   earlier in-flight response obsolete. This is debouncing: wait for a pause before requesting.
3. `searchPlaces` skips requests for fewer than two trimmed characters. Otherwise it sends
   `GET /geocode?q=...`. The handler calls `ors.geocode`, which requests up to five US matches and
   returns label/latitude/longitude. No application database rows are written. Search failures
   leave an empty suggestion list, so manual entry remains possible.
4. Clicking a suggestion calls the parent's `onSelect(place)`. App fills the corresponding coordinate
   strings, invalidates the affected result, and asks the map to fit. The search widget shows the
   chosen label and closes. Setting that label also changes its query and can run another search
   effect even though suggestions are closed.
5. Focus opens available suggestions. Blur closes them only when focus leaves the whole widget;
   tabbing to a result button keeps it open. These focus changes do not themselves request a plan.

### Arming a map pick and clicking the map

The adjacent Pick on map button toggles `pickMode` for origin, destination, or hike destination.
`MapView` installs a Leaflet click listener while picking is active. A click calls
`onPick(lat, lon)` → `App.handleMapPick`, filling the selected coordinate strings and clearing the
affected results. It then sets `pickMode` to `null`, removing the listener. Picking preserves the
current map camera rather than requesting a fit. Ordinary panning/zooming changes Leaflet's view,
may load tiles, and does not plan a trip or save a database row.

### Changing mode, departure, pace, or hiking options

These controls call named App handlers, store the new setting, and clear affected results. None
submits a new plan automatically. Every action below also invalidates the entire pending submission:

| Change | Handler | Displayed results cleared |
| --- | --- | --- |
| Driving/hiking | `handleModeChange` | Both |
| Departure time | `handleDepartureChange` | Both |
| Pace | `handlePaceChange` | Primary hike in hiking mode; additional hike in driving mode |
| Out and back | `handleOutAndBackChange` | The hike using that option |
| Continue with a hike | `handleIncludeHikeChange` | Additional hike |

Departure stays local input text until submission converts it with `toISOString()`. Out-and-back
applies only to hiking. Changing a hiking option can invalidate a pending drive too, because one
submission ID covers the complete request sequence. See [trip form actions](#trip-form-actions).

### Browsing/searching trails and switching All Trails/My Favorites

Implementation: [TrailCatalog.tsx](frontend/src/components/TrailCatalog.tsx),
[trails.ts](frontend/src/api/trails.ts), [trails.py](backend/app/api/trails.py).

The list effect runs after query, view, or account changes, with a 300 ms delay. All Trails calls
`listTrails(query)` → `GET /trails` → `list_trails`. SQL loads the seeded catalog, optionally filtering
names with case-insensitive `ILIKE`, and orders by name. `%` and `_` retain SQL wildcard meanings.
`_to_trail_out` reads the average/count of saved ratings for each trail.

My Favorites calls `listFavorites()` → `GET /me/favorites` → `list_favorites`. Authentication resolves
the user, and SQL joins trails to that user's favorite rows. This view ignores the public search
query. Both actions replace `trails` state with returned objects; failures display an error. Browsing
reads database rows without changing ratings/favorites.

### Choosing Plan this trail

The catalog calls `onPlanTrail(trail)` → `App.handlePlanTrail`. App selects hiking and the route
panel, copies the catalog trailhead/destination into form state, turns off an unrelated additional
hike, clears results, invalidates pending requests, and requests a map fit. It fills the form without
submitting a route request. Catalog distance/elevation are seed measurements; an actual plan computes
its own route and totals.

### Rating or re-rating a trail

`StarRating.onRate(stars)` → `TrailCatalog.handleRate(trail, stars)` → `rateTrail` →
`POST /trails/{id}/rating` → `trails.py::rate_trail`. The session identifies the user, CSRF is checked,
and the body validates 1–5 stars. The handler inserts or updates the row identified by trail ID plus
user ID, flushes, and returns the trail with recalculated average/count. The database dependency commits.
The catalog replaces that trail and records the personal stars in local state, unless the account
changed while waiting. Missing readable CSRF skips the request; other failures reach its error display.

The saved personal rating persists in PostgreSQL, but its separate display value is currently local
because the API returns the public average/count. Reload/account change can clear Your rating without
removing its contribution to the average. The [full worked rating trace](#follow-a-rating-from-click-to-database)
explains callbacks, `.map`, object spread, the composite key, and `flush` versus commit.

### Favoriting and unfavoriting a trail

`handleToggleFavorite` reads the CSRF cookie and checks local `favoriteIds`.
Favoriting calls `favoriteTrail` → `POST /trails/{id}/favorite` → `favorite_trail`: require session/CSRF,
verify the trail exists, and insert a user/trail join row if absent. Unfavoriting calls
`unfavoriteTrail` → `DELETE /trails/{id}/favorite` → `unfavorite_trail`, deleting the row if present.
Both return 204 and commit through request cleanup. Repeating either completed operation is harmless;
simultaneous conflicting inserts remain an accepted database-race gap (ADR-022).

After success, the catalog copies and updates its `Set` of favorite IDs. Removing a favorite while
viewing My Favorites also removes that trail from the displayed list. These updates are skipped if
the account changed; errors are displayed locally. With no readable CSRF cookie, the handler skips
the write. The Set is browser state; the database join row provides persistence.

### Submitting one driving or hiking plan

Implementation: [App.tsx](frontend/src/App.tsx), [planTrip.ts](frontend/src/api/planTrip.ts),
[trips.py](backend/app/api/trips.py), [trip_planner.py](backend/app/planning/trip_planner.py).

1. `handleSubmit` prevents navigation and requires parsed endpoints. A missing required point sets
   an error and returns before sending a request. The API remains responsible for geographic ranges.
2. Increment `latestSubmissionIdRef` and capture `submissionId`. Set loading, clear error/old results,
   convert local departure to a UTC ISO string, and call `planTrip` → `POST /trips/plan`.
3. Pydantic checks mode, coordinates, date parsing, pace, and options. `plan_trip` passes validated
   inputs to `trip_planner.plan`, converting named coordinates into longitude-first routing tuples.
4. ORS supplies route geometry. For an out-and-back hike, append its reversed path, omitting the
   duplicate turnaround point. Reject hiking routes over 50 km, including any return path.
5. Driving shares each provider step's duration among its route segments by distance and rejects
   durations over 12 hours. Hiking smooths elevations, measures slope over walked-path windows,
   and applies Tobler's speed formula with the selected pace. Missing slope endpoints are modeled
   as flat. Both return elapsed seconds aligned with route points.
6. Generate checkpoints at regular 15-minute travel offsets and final arrival. Interpolate between
   surrounding route points when needed. Drop a target less than two minutes before arrival, so
   a very short trip can have only an arrival checkpoint.
7. Group checkpoint coordinates into 0.02-degree cells. Read unexpired cache rows; fetch missing
   cells together from Open-Meteo and store them with a 60-minute expiry. These are the database
   writes planning can produce; the trip itself is not saved.
8. For each checkpoint, round ETA to the nearest quarter hour and inspect that slot plus/minus
   15 minutes. Score known slots from weather code and mode-specific thresholds; select the worst
   slot with precipitation/wind tie-breakers. No usable slots means Unknown, not Clear. Track the
   first checkpoint with the highest known severity and count unknown checkpoints separately.
9. `trips.py::_to_response` builds response schemas with longitude-first map coordinates and
   checkpoint/summary data. The client parses JSON. Only the current submission updates React state.
10. `setPrimaryResult` opens `TripResults`. `MapView` draws the route and weather-colored checkpoints;
    summary and timeline format metric measurements into display units. `finally` releases loading
    only if this submission is still current.

The API maps no route/route too long to 400 and handled routing-provider failures to 502. A handled
weather-provider failure leaves unavailable cells as Unknown and can still return a route. Database
or unexpected parsing failures are not all converted into domain errors. FastAPI validation failures
use 422; current frontend error parsing shows an HTTP-status fallback for those bodies.

### Planning a drive followed by a hike

This is a frontend sequence of two ordinary planning requests. Submit the drive first with driving
out-and-back disabled. After it completes, display it and request the hike using the driving
destination as origin and the drive's returned arrival timestamp as departure. The explicit
`hikeDestinationPoint` guard supplies a non-null destination without a TypeScript `!` assertion.
The second request runs the same backend pipeline in hiking mode. While pending, the results page
says Planning hike. Success adds a leg switcher and combined totals; failure keeps the completed drive
visible with an error. No drive-home leg or extra rest time is added.

### Editing settings or starting over while a response is pending

Each relevant change increments the latest submission ID. An older handler still holds its captured
ID, so its checks after `await` stop it from displaying success/errors or releasing a newer request's
loading indicator. This ignores obsolete responses; it does not cancel provider calls or undo cache
writes. See [the submission counter](#a-multi-step-submission-a-shared-generation-counter).

### Selecting results, switching legs, showing details, and planning again

Implementation: [TripResults.tsx](frontend/src/components/TripResults.tsx) and
[MapView.tsx](frontend/src/components/MapView.tsx).

- Clicking a checkpoint list button sets `selectedCheckpointSeq`. Clicking its map circle calls
  the same setter through `onSelectCheckpoint`. MapView highlights the selected circle, opens its
  popup, and pans to it. Neither action fetches fresh weather.
- Drive/Hike buttons call `chooseLeg`, select one of the already-returned results, and clear the
  checkpoint selection. The map fits when the displayed route changes; selecting a checkpoint
  does not fit the whole route again. Combined totals still include both legs.
- Show details/Hide details toggles `showDetails` and the existing timeline's visibility. Hovering
  condition text can show a browser tooltip with forecast retrieval/worst-slot times. No API call.
- Plan another route calls App's `handlePlanAnother`: invalidate pending work, clear results/error,
  stop loading/picking, and select the route panel. Existing form values and catalog state remain.
  The results map is removed and the planning map is recreated. It does not delete saved data.

### Shared request behavior and API-only actions

All registered routes live under `/api/v1` in [main.py](backend/app/main.py). Authentication checks
are declared per endpoint; public planning does not require login. For database-backed requests,
`get_db` provides a session, commits successful work, rolls back exceptions, and always closes.
`flush()` sends pending SQL within that transaction; it is not the commit. See
[API authentication checks](#api-authentication-checks) for which requests require session/CSRF.

API clients check `response.ok` because `fetch` does not reject merely for an HTTP error status.
`readApiError` reads application `detail.error` fields or supplies an HTTP-status fallback; callers
throw their named errors. Network/JSON failures can also reach component catches. Provider adapters
use a shared retry helper for temporary failures, not a background worker. See
[provider retry scope](#provider-retry-scope) and [frontend API errors](#frontend-api-errors).

These implemented endpoints are available through direct requests or FastAPI's interactive docs,
without a dedicated current frontend action:

| Request | Handler and effect |
| --- | --- |
| `GET /trails/{id}` | `get_trail` returns one trail plus aggregate rating; missing trail is 404. |
| `DELETE /trails/{id}/rating` | `delete_rating` requires session/CSRF, removes the caller's rating if present, and returns 204. The next catalog read recalculates its average/count. |
| `GET /health` | `health` executes `SELECT 1` to check database connectivity and returns status. |

Starting the API loads settings and registers routers; it does not automatically run Alembic.
Applying migrations creates/changes tables, including the five seeded trails. There is no background
forecast refresher, saved-trip event, notification delivery, or admin workflow in the running build.

## Provider adapters

Implementation: [retry.py](backend/app/providers/retry.py), [ors.py](backend/app/providers/ors.py),
[open_meteo.py](backend/app/providers/open_meteo.py). Regression tests:
[test_retry.py](backend/tests/test_retry.py), [test_ors_provider.py](backend/tests/test_ors_provider.py),
[test_open_meteo_provider.py](backend/tests/test_open_meteo_provider.py).

### ORS routing and place search

`get_route` and `geocode` both call HeiGIT services, with different request formats:

| Request setting | Routing | Place search |
| --- | --- | --- |
| HTTP method and path | POST `/openrouteservice/v2/directions/{profile}/geojson` | GET `/pelias/v1/search` |
| API key | `Authorization` header | `api_key` query parameter |
| Inputs | Longitude-first origin/destination arrays; elevation requested for hiking | Search text, `boundary.country=US`, `size=5` |
| Timeout | 10 seconds | 10 seconds |

The API key identifies the application to ORS. User login has a separate purpose: the session cookie
identifies a user to this backend (see [Auth and sessions](#auth-and-sessions)).

The two HTTP helpers pass named `send_request` callbacks to `request_with_retry`. Each callback
sends one HTTP request. The helper checks the returned status and decodes JSON afterward; payload
parsing failures propagate rather than being retried. Separate HTTP helpers keep the different
authentication and 404 policies visible while sharing the retry loop.

Place search maps features to `Place(label, lat, lon)` in provider order. A successful response with
no features becomes an empty list. Route parsing reads the first feature and its first segment,
keeping longitude-first geometry and adding None when a point has no elevation coordinate. Step
distances remain meters, durations remain seconds, and `way_points` are indices into that geometry.
A routing 404 with ORS's error payload raises `RouteNotFoundError` with the provider's message;
other error statuses raise `ProviderError`.

The existing endpoint tests also pin outgoing coordinates, hiking elevation, key placement, search
filters, and timeouts using a dummy key and recorded responses. No live ORS requests are needed.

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

`get_forecasts` builds comma-separated latitude and longitude parameters in input order. Its named
`send_request` callback performs one HTTP request each time the retry helper invokes it. Afterward,
the adapter normalizes the JSON response and pairs locations with requested cells. `_parse_forecast`
labels the requested UTC timestamps and separates the timestamp list from the provider's variable
arrays. JSON/payload parsing remains outside the retry callback and propagates failures unchanged.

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

### Severity comparisons

`score` names each optional measurement, skips it only when its value is `None`, and collects its
severity. A value of zero is still evaluated. The threshold helpers check every applicable rule
with an ordinary loop and return the highest matching severity, or zero when none match.

| Measurement | When a threshold matches |
|---|---|
| Wind gust and precipitation rate | Value is greater than or equal to the threshold (`>=`). |
| Visibility | Value is strictly below the threshold (`<`). |
| Temperature | Value is at or below the cold boundary, or at or above the hot boundary. |

`_max_matching` receives `_at_least` or `_below` to choose the comparison used by its loop.
`_temperature_severity` checks both ends of each temperature band. The comparison directions matter
at exact cutoffs: driving visibility of 1609.34 m (one mile) does not trigger the below-one-mile rule.
The visibility cases in [test_severity.py](backend/tests/test_severity.py) cover the cutoffs, lower
values, the different travel modes, and zero visibility.

### Unknown window results

`evaluate` scores the three times around the rounded ETA and keeps only slots whose severity is
not `None`. A clear severity of zero is a known result and remains in the list. If no forecast
exists or no slots can be scored, `_unavailable_result` builds the same Unknown weather fields;
the caller supplies the retrieval timestamp:

| Situation | `forecast_fetched_at` |
|---|---|
| No forecast was available | `None`. |
| A forecast was fetched but has no usable slots at this ETA | The forecast's retrieval timestamp. |

When some slots are known, `has_missing_slots` records whether fewer than three were usable.
The existing policy sets `partial_data` only when that is true and the worst known severity is
below 2. The all-unknown result has `partial_data=False` and `data_quality="UNAVAILABLE"`.
The all-unknown-window regression also checks that a supplied forecast's retrieval time is retained.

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

`get_forecasts` keeps the coordinate mapping separate from the cell cache:

| Mapping | Key → value |
|---|---|
| `cell_by_coordinate` | Original checkpoint coordinate → rounded cache cell. |
| `forecast_by_cell` | Cache cell → available forecast, from a cached row or a fresh fetch. |
| `forecasts_by_coordinate` | Original coordinate → its forecast, or `None` when unavailable. |

The plain loops preserve one result entry per distinct input coordinate, including coordinates
that share a cell. Missing cells are fetched in one provider batch, and the returned forecasts are
paired with those same cells. `_load_from_cache` names its SQL query before executing it;
`_store_in_cache` names each row before merging it into the session.

The cache JSON contains `elevation_m`, ISO timestamp strings under `time`, and the weather-variable
arrays. `_deserialize` parses the coordinate key and timestamps, then copies only the variable
arrays into `Forecast.series`. The round-trip regression checks timestamps, elevation, and arrays
containing both `None` and zero; those values retain their distinct meanings.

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

`AuthBar.handleSubmit` uses the chosen submit button to select login or registration. Its explicit
branches call the corresponding API function, then share the success steps: report the account to
App, clear the credential fields, and close the panel. Failures display an error and release the
busy state. The frontend registration-length check supports the form; the backend validates requests.

### API authentication checks

Paths below are under `/api/v1`. Authentication depends on each route's declared dependencies:

| API calls | Session required | CSRF required |
| --- | --- | --- |
| `GET /trails`, `GET /trails/{trail_id}`, `GET /geocode`, `POST /trips/plan` | No | No |
| `POST /auth/register`, `POST /auth/login` | No | No |
| `GET /auth/me`, `GET /me/favorites` | Yes | No |
| `POST /auth/logout` | Yes | Yes |
| `POST` or `DELETE` on `/trails/{trail_id}/rating` or `/trails/{trail_id}/favorite` | Yes | Yes |

FastAPI runs a function declared with `Depends(...)` before invoking the handler body and supplies
its result as that argument. `user = Depends(get_current_user)` supplies the account; the CSRF
dependency returns None after its check. An exception from either check prevents the handler body
from running.

`get_current_user` follows three explicit steps: require a session cookie, decode/validate the JWT,
and find its user ID in the database. A missing/invalid/expired token or missing account produces
401 `UNAUTHENTICATED`. `require_csrf` separately checks cookie/header presence and equality, raising
403 `CSRF_FAILED` when that check fails. Rating and favorite handlers take `user.id` from this
resolved account rather than a caller-supplied user ID.

A curl request reaches the same handlers and dependencies. It can read the public catalog without
logging in; protected endpoints still perform their session and CSRF checks. Public endpoints still
validate queries and bodies, such as search-text length, coordinate ranges, and accepted travel modes.

The direct-API auth tests cover an invalid signature and an expired token for an existing account,
plus a correctly signed token for a nonexistent account. All return 401. Existing tests also cover
missing sessions, missing/mismatched CSRF values, and successful authenticated requests.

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

The SQLAlchemy `Session` in [get_db](backend/app/db/session.py) is the request's database workspace;
the browser's login session is the signed cookie. Public requests can use a database session too.
Opening one does not authenticate a user. The generator's `yield` lets the handler use it; afterward
the dependency commits on success, rolls back on exceptions, and closes it in `finally`.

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

### Follow a rating from click to database

Requirements: FR-64 (save or replace a personal rating), FR-65 (show the average and count).
Start with a signed-in user clicking the fourth star under **Your rating**.

```mermaid
sequenceDiagram
    participant Stars as StarRating
    participant Catalog as TrailCatalog
    participant Client as api/trails.ts
    participant API as FastAPI
    participant DB as PostgreSQL
    Stars->>Catalog: onRate(4)
    Catalog->>Client: rateTrail(trail.id, 4, csrfToken)
    Client->>API: POST /api/v1/trails/{id}/rating with {"stars": 4}
    API->>DB: Insert or update this user's rating, then flush
    API->>DB: Read AVG(stars) and COUNT(stars) for this trail
    DB-->>API: Average and count
    API-->>Client: Updated trail as JSON
    Client-->>Catalog: Updated trail object
    Catalog->>Catalog: Update trail list and personal-rating state
    Catalog->>Stars: Render again with updated values
```

Read these steps in order in the implementation:

1. [StarRating.tsx](frontend/src/components/StarRating.tsx): the fourth button calls
   `onRate(starNumber)`, passing the number `4`. This component displays stars and reports clicks;
   it does not contact the server.
2. [TrailCatalog.tsx](frontend/src/components/TrailCatalog.tsx):
   `onRate={(stars) => handleRate(trail, stars)}` connects the generic star widget to a particular
   trail. `handleRate` reads the CSRF cookie, clears the previous error, and calls `rateTrail`.
   With no readable CSRF cookie, it returns without sending a request or displaying an error.
3. [api/trails.ts](frontend/src/api/trails.ts): `rateTrail` uses `fetch` to send the HTTP request.
   The URL identifies the trail, the JSON body carries `{"stars": 4}`, and
   `credentials: "include"` lets the browser send cookies. The `X-CSRF-Token` header repeats the
   readable CSRF cookie value. The browser sends the HttpOnly session cookie without JavaScript
   reading its contents.
4. [main.py](backend/app/main.py) registers the trails router under `/api/v1`.
   [deps.py](backend/app/api/deps.py) resolves the account from the session cookie and checks the
   CSRF cookie/header match. [trails.py](backend/app/api/trails.py)'s `RateTrailRequest` validates
   the stars against the 1–5 range. Hiding rating buttons when signed out is a UI choice;
   these server checks protect the endpoint even if someone sends a request directly.
5. [trails.py](backend/app/api/trails.py)'s `rate_trail` looks up the rating by **both** trail ID
   and user ID. An existing row gets new stars; otherwise it adds a row. The
   [TrailRating model](backend/app/db/models.py) maps to `trail_ratings`; those two IDs together
   form its primary key, allowing one row per user/trail pair. Simultaneous requests can still
   collide; see ADR-022 in [decisions](docs/decisions.md).
6. `db.flush()` sends the pending write to PostgreSQL within the transaction. It makes the new
   stars visible to the aggregate query in the same transaction. It does **not** commit.
   [session.py](backend/app/db/session.py)'s `get_db` commits on success and rolls back on an
   exception.
7. `_to_trail_out` calculates the average and count, and returns a `TrailOut`. FastAPI serializes
   the response as JSON. The client parses that JSON and resolves the awaited `rateTrail` call.
   HTTP failures become `TrailsError`; network and JSON failures also reach the handler's catch.
8. `handleRate` replaces the matching trail in React state with the server's returned trail,
   then records the chosen `4` in `ownRatingsByTrailId`. React renders again: public stars use
   `trail.average_rating`, personal stars use `ownRatingsByTrailId[trail.id]`. If the account
   changed while waiting, the handler ignores the response. That guard affects the browser
   display; it does not undo a rating already saved by the server.

Three React ideas appear in this small path:

- **Props** are inputs passed from parent to child. `value` tells `StarRating` what to display;
  `onRate` gives it a callback to report a choice to its parent.
- **State** is data React remembers between renders. Setting state requests another render.
  `setTrails((currentTrails) => ...)` receives the latest list, and `.map` builds a replacement
  list. Returning `updatedTrail` only for the matching ID keeps the other trails unchanged.
- **A ref** holds a value between renders without its own updates requesting a render.
  The handler's `currentUser` belongs to the render that created it; `currentUserRef.current`
  lets the handler check the latest account after waiting for the request.

The personal-rating update uses `{ ...currentRatings, [trail.id]: stars }`: copy the previous
entries, then assign this trail's ID to the chosen stars. `Record<string, number>` describes
this ID-to-stars lookup to TypeScript; it does not create a database table or validate API JSON.

For example, if two users rated a trail 2 and 4, its average is 3 and its count is 2. If the
first user changes their rating to 5, the rows hold 5 and 4: average 4.5, count still 2.
The database stores each person's stars; it does not store a separate average. The frontend
displays the returned average and rounds it to draw filled stars, while showing its numeric value
to one decimal place. A trail with no ratings has a null average and count 0.

The personal rating persists in PostgreSQL, but the current API response does not include it as
a separate field. The frontend's **Your rating** feedback is local, so it clears on reload or an
account change. The public average still includes the saved rating.

Existing tests provide two separate checkpoints, rather than one browser-to-database test:

- [TrailCatalog.test.tsx](frontend/src/components/TrailCatalog.test.tsx) uses real star buttons
  with mocked API functions to check personal feedback and ignoring a delayed account-A response
  after switching to account B.
- [test_trails_api.py](backend/tests/test_trails_api.py) calls FastAPI with a real test database
  transaction to check saving, re-rating without increasing the count, session/CSRF requirements,
  rejected star values, and missing trails. Its fixture rolls back instead of using the normal
  `get_db` commit.

For interview practice, explain the click-to-save path, then answer: where does the user ID come
from, why does re-rating leave the count unchanged, what does `flush` do, and why can **Your rating**
be blank after a reload while the public average remains?

### Interview study order

The readability drafts are ready for review. Work through the code together one feature at a time,
file by file and function by function within that path. Pat's review and understanding are still
pending; new features wait until the existing paths are understood.

1. Ratings: callbacks, props, state, HTTP, validation, database writes, and responses (FR-64/65).
2. Trip submission and results: `App.tsx` → `planTrip.ts` → `trips.py` → `trip_planner.py` →
   `TripResults.tsx`; start with one hike, then add driving and the optional second hike.
3. Place search and map picking: effects, delayed requests, coordinates, and Leaflet (FR-1/2).
4. Accounts and favorites: session restoration, login/logout, CSRF, and account changes (FR-38/66/67).
5. Planning internals: route providers, driving/hiking time calculations, checkpoints, weather
   windows, severity, and forecast caching.
6. Supporting code: configuration, Docker, migrations, and the tests for each path.

For each path, identify its inputs, the function called at each boundary, where the lasting data
lives, the returned result, and the failure behavior. Then practice tracing it from an unexpected
starting point, such as a database field or a displayed value.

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

## Frontend API errors

Implementation: [readApiError.ts](frontend/src/api/readApiError.ts), used by
[auth.ts](frontend/src/api/auth.ts), [trails.ts](frontend/src/api/trails.ts), and
[planTrip.ts](frontend/src/api/planTrip.ts). Contract checks:
[errors.test.ts](frontend/src/api/errors.test.ts).

Each client sends its own request and checks `response.ok`. For an unsuccessful response,
`readApiError` consumes the body once and returns the code/message under `detail.error`. Validation
responses have a different body shape, and an upstream server may return plain text or HTML;
those cases use `UNKNOWN_ERROR` and `Request failed (status)` instead.

The helper returns data rather than throwing an error. Auth and trails keep small `errorFrom`
functions that construct `AuthError` and `TrailsError`; planning constructs `PlanTripError` in its
failure branch. Components can still use `instanceof` to recognize the error class and display its
fields. The ten client-level checks run the actual request functions with mocked fetch responses;
they passed both before and after consolidating the parsing.

A network failure rejects `fetch` before a response exists, so it never enters this helper.
Parsing a successful response's JSON also remains in the client, and failures propagate to its
caller. `/auth/me` handles 401 specially by returning null for a signed-out user. Geocoding keeps
its existing `geocode search failed (status)` message. URLs, methods, payloads, credentials, and
CSRF headers are still visible at each request's call site.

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
`latestSubmissionIdRef` is a ref holding a counter; anything that invalidates in-flight work calls
`invalidateInFlightRequest()` to bump it. `handleSubmit` captures its own `submissionId` at the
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
submission ID is still current; otherwise an abandoned hike request finishing late would release the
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

### Trip form actions

`App.tsx` starts with form values, screen/map state, results, and the current request's counter.
The parsed map coordinates and session-restoration effect follow those declarations. The rest
contains helpers and named actions, followed by the JSX that describes the screen.

The form's multi-step actions have names so their behavior can be read separately from its markup:

| User action | Handler | Result handling |
|---|---|---|
| Change driving/hiking mode | `handleModeChange` | Clear both plans. |
| Change departure time | `handleDepartureChange` | Clear both plans because arrival times change. |
| Change hiking pace | `handlePaceChange` | Clear the standalone hike or the additional hike, depending on mode. |
| Change out-and-back | `handleOutAndBackChange` | Clear the hike affected by the option. |
| Enable/disable the additional hike | `handleIncludeHikeChange` | Clear only the additional hike's displayed result. |
| Select the additional hike's destination from search | `handleHikePlaceSelect` | Fill coordinates, clear its result, and request a map fit. |
| Open Browse trails | `handleBrowseTrails` | Turn off map picking and show the catalog. |

For example, follow changing Mode: the select's `onChange` reads `event.target.value` and passes
it to `handleModeChange`. That function updates `mode` and calls `clearStaleResult`. The helper
makes pending responses obsolete and clears both displayed plans. React then renders with the new
selection and no previous plan. This action does not call the backend; `handleSubmit` sends the
request when the user submits Plan trip.

The `as Mode` in the select callback tells TypeScript how to treat the string value. It does not
validate data at runtime; the server's request schema still validates incoming API requests.
Checkbox callbacks pass `event.target.checked`, which is a boolean, rather than a text value.
`onClick={handleBrowseTrails}` gives React a function to call later when the button is clicked.

The shared [CoordinateInputs](frontend/src/components/CoordinateInputs.tsx) component displays the
Lat/Lon inputs for Origin, Destination, and Hike Destination. App supplies the text values and
change callbacks; the component reports edits without keeping its own state or parsing coordinates.
Each use also receives App's existing focus/blur handlers, so results still clear only after a
changed coordinate field loses focus. Search and map-pick controls stay in App's location fieldsets.
The component returns a fragment (`<>...</>`), which groups the two labels without adding a DOM
element or changing the layout.

The named actions retain the same request
invalidation rules, including invalidating the whole pending submission when a hiking option changes;
see [the shared generation counter](#a-multi-step-submission-a-shared-generation-counter).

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

`TripResults` chooses `selectedResult` and `legHeading` on each render. With one plan, the heading
is Summary. With a drive and additional hike, it shows Hike for the selected hike or Drive to
Trailhead for the primary leg. These are calculated display values, not additional React state.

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

PlaceSearch's `handleQueryChange` records typing and opens suggestions. Its `handlePlaceSelect`
reports a choice to the parent, updates the input label, and closes suggestions. The existing effect
still owns the 300 ms search delay and ignores outdated responses.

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

For example, elevations `[0, None, 10, None, 20]` meters smooth to `[5, 5, 10, 15, 15]`.
The first point averages the known values in `[0, None, 10]`; the last uses `[10, None, 20]`.
Zero is included as an actual elevation. The helper names each neighborhood's slice boundaries
and builds a new list, leaving the original elevations unchanged.

Slope is elevation change in meters divided by horizontal path distance in meters. Tobler's formula
is `6 * exp(-3.5 * abs(slope + 0.05))` km/h, multiplied by the pace factor. The formula's peak is at a
gentle downhill grade of -0.05. This implementation clamps grade to ±1 and floors speed at 0.5 km/h.
If a measurement window has a missing endpoint elevation after smoothing, or zero path distance, it
uses a flat slope.

The two windows have different units: `_SMOOTHING_WINDOW` counts five route points, while
`_MIN_SEGMENT_M` groups consecutive segments until their walked distance reaches five meters or
the route ends. `window_distance_m` and `elevation_change_m` name the denominator and numerator
of the slope calculation. Each segment's duration is converted from hours to seconds before being
added to its cumulative time.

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

The returned list holds elapsed times at route points, so that example produces `[0, 100, 300]`
seconds. In the source loop, `segment_duration_s` is added to `elapsed_seconds`, then stored at
`segment_end_index`. The segment-length loop names the two neighboring route points before
measuring their horizontal separation.

The lengths come from the geometry, rather than the step's reported `distance_m`. Both driving and
hiking use `geo.haversine_km` to measure surface distance between longitude/latitude coordinates, in
degrees, on a sphere with radius 6371 km. `cumulative_distances_m` adds those distances along the path
and converts to meters. These distances ignore elevation and are available at every route point.

If a step contains segments but their total length is zero, its first segment receives the whole
duration. This avoids dividing by zero while preserving elapsed time. The zero-length regressions
cover both two and three coincident points; with three points and a five-second step, the result
is `[0, 5, 5]`. The explicit branches assign a fraction of 1.0 to the first segment and 0.0 to later
segments when the whole step has zero distance. A step whose start and end indices are the same
contains no segments, so the current loop assigns it no time.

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

`final_gap_s` names the difference between the final two targets. The comparison stays strict:
a gap of exactly 120 seconds is kept, so a 1020-second trip produces `[0, 900, 1020]`.
The boundary regressions also cover 119- and 120-second trips, preserving the short-route rule.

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
`segment_start_index` and `segment_end_index` identify those two points. Their elapsed times give
`segment_duration_s`, and `elapsed_in_segment_s / segment_duration_s` gives the progress fraction.
The explicit zero-duration branch uses progress zero and keeps the segment's start values.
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

In the code, `return_geometry` names the reversed path before it is appended. An outbound path
`[A, B, C]` reverses to `[C, B, A]`; skipping its first point produces `[A, B, C, B, A]`.
`cumulative_times_s` records elapsed seconds at each route point, rather than a separate duration
for each segment. For example, `[0, 30, 75]` means the third point is reached 75 seconds after
departure; the final entry supplies the total duration.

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

Within the checkpoint loop, `checkpoint_coordinate` selects the raw `checkpoint_forecast` from
`forecasts_by_coordinate`. `window.evaluate` turns that forecast and the checkpoint ETA into
`weather_result`. Its `checkpoint_severity` is then compared with the trip's worst known severity.
These intermediate names expose the steps without adding another layer or changing the calculation.

At the API boundary, [trips.py](backend/app/api/trips.py)'s `_to_response` builds named response
parts: the summary, 2D longitude-first route, each checkpoint's weather, and its surrounding
checkpoint details. The final `PlanResponse` combines those models; FastAPI serializes them to
JSON. Distances remain meters and durations remain seconds. Weather values of None become JSON
null, while real zeros remain numeric zeros. The clear-weather and outage cases in
[test_trips_api.py](backend/tests/test_trips_api.py) check that distinction.
