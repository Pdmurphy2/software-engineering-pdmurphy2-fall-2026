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
whose own comment explains why a less careful version of this test would still pass even if that
were wrong.

## Auth and sessions

Implementation: [security.py](backend/app/core/security.py), [auth.py](backend/app/api/auth.py),
[auth_schemas.py](backend/app/api/auth_schemas.py), [deps.py](backend/app/api/deps.py). Regression
tests: [test_auth_api.py](backend/tests/test_auth_api.py). Specification:
[design §10](docs/design.md#10-security-and-privacy).

Passwords are hashed with Argon2id (`security.hash_password`); sessions are a signed JWT (7-day
expiry) carried in an HttpOnly, Secure, SameSite=Lax cookie -- readable by the server, invisible to
JS, not sent cross-site. A second, non-HttpOnly `csrf_token` cookie implements the double-submit
pattern (design §10): the frontend reads it itself and echoes it back as a header on every mutating
request (`deps.require_csrf`), which a cross-site attacker's forged request carries automatically but
can't read to also set.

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
