# Code Notes

Explanations to consult while studying the code: algorithms, worked examples, and the reasons for
regression tests. Sections are organized by topic and linked from source comments. Keep their anchors
stable when editing. The code and its nearby comments should explain current behavior on their own.

[NOTES.md](NOTES.md) keeps the dated development history; [decisions](docs/decisions.md) records
architectural choices. This reference links to those records instead of repeating the full journal.

Topics:

- [Hiking slope windows](#hiking-slope-windows)
- [Driving durations and distances](#driving-durations-and-distances)
- [Checkpoint placement](#checkpoint-placement)
- [Trip planning order](#trip-planning-order)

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
