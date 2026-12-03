# Route Weather Planner rebuild

This directory is the new application's project root. We are building one small piece at a time;
the form now sends a trip to Python for validation and a real route lookup. The original app remains
in `../reference/`.

## Run the backend

Start Docker Desktop with WSL integration enabled. For a fresh checkout, copy `.env.example` to
`.env` and replace its placeholder with your openrouteservice API key. Keep `.env` local; Git and
Docker builds exclude it. Compose reads `ORS_API_KEY` from it and passes the value into the API
container's environment. The browser never receives the key.

From this directory, run:

```bash
docker compose up --build
```

Compose starts PostgreSQL and the API, waiting for the database health check before starting Python.
The database has no published laptop port; the API reaches it through Docker's `db` service name.
Its local development credentials and `DATABASE_URL` are in `compose.yaml`.

Open <http://localhost:8000/health> to see `"hi"`, or <http://localhost:8000/what> to see
`"It worked?"`. FastAPI sends these Python strings as JSON, which includes the quotation marks.
The server uses port 8000 on your laptop, so stop another server using that port before starting it.

Keep the terminal open while using the app. Saving changes in `backend/` automatically reloads the
server. When finished, press Ctrl+C, then run `docker compose down` to remove the stopped container
and its Compose network. The named database volume stays, so the trail catalog survives normal stops.

## What the files do

- `backend/main.py` defines the FastAPI application and its request handlers.
- `backend/schemas.py` describes required trip fields and validates their values.
- `backend/routing.py` requests routes from openrouteservice and reads their path and totals.
- `backend/place_search.py` searches place names and addresses and returns labeled coordinates.
- `backend/trails.py` reads trail records from PostgreSQL using Psycopg and a parameterized SQL query.
- `backend/sql/001_trails.sql` creates the catalog table and inserts its five starting records.
- `backend/distance.py` measures horizontal distances between geographic route points.
- `backend/hiking.py` calculates hiking time from those distances and elevation changes.
- `backend/driving.py` shares provider instruction times across driving route points.
- `backend/checkpoints.py` places departure, fifteen-minute, and arrival checkpoints.
- `backend/weather.py` fetches and selects three forecast readings per checkpoint.
- `backend/severity.py` applies project rating rules and selects the worst known readings.
- `frontend/src/App.jsx` handles form submission, backend requests, and React state.
- `frontend/src/planTrip.js` requests each plan and connects driving arrival to hiking departure.
- `frontend/src/App.css` supplies shared colors, page spacing, and control styles.
- `frontend/src/TripForm.jsx` owns the coordinates shared by manual input, search, and map clicks.
- `frontend/src/LocationFields.jsx` displays the same search/coordinate controls for each location.
- `frontend/src/TrailPicker.jsx` loads and filters the optional catalog for Hiking or Drive + hike.
- `frontend/src/LocationSearch.jsx` searches for matches and returns the user's chosen place.
- `frontend/src/LocationMap.jsx` displays editable origin/destination markers on an input map.
- `frontend/src/DepartureFields.jsx` collects a local date and hour/minute/AM-PM choices.
- `frontend/src/DepartureFields.css` lays out those controls and the fifteen-minute shortcut.
- `frontend/src/TripResults.jsx` displays route totals, the weather summary, and checkpoints.
- `frontend/src/TripForm.css` and `TripResults.css` arrange the planner and results for screen size.
- `frontend/src/RouteMap.jsx` draws the completed route and numbered markers linked to the checkpoint list.
- `frontend/src/RouteMap.css` sizes the map and distinguishes blue markers from the orange selection.
- `frontend/src/CheckpointWeather.jsx` displays compact weather with US units and exports the expanded forecast details.
- `requirements.txt` lists the Python packages installed inside the image. Their direct versions
  are pinned; their own dependencies are not locked.
- `Dockerfile` installs Python packages, copies the backend, and starts Uvicorn.
- `compose.yaml` starts PostgreSQL with a persistent volume, builds the API image, publishes port 8000,
  and mounts local backend files for reloading.
- `.dockerignore` keeps local secrets and generated files out of the Docker build context.

Python runs inside the container; a local Conda environment is not needed to run this setup.
After editing `requirements.txt` or the Dockerfile, rebuild with `docker compose up --build`.

## Run the frontend

In another terminal, from this directory, run:

```bash
make frontend
```

Open the local URL printed by Vite, usually <http://localhost:5173>. Choose start and destination
locations, driving or hiking, and a departure in the future within seven days. Submit the form
to open `/results` with route distance in miles and estimated travel time in minutes.
Driving uses the provider's duration; hiking uses our average-pace Tobler calculation.
The checkpoint list shows local arrival times and miles traveled at departure, every fifteen minutes,
and arrival. Short arrival times include the date when the trip crosses into another local day.
Each compact card shows its worst known conditions and rating, temperature in °F, gusts in mph,
and precipitation in inches. Unknown and incomplete weather notices stay visible.
Expand Details & forecast window for precise arrival, coordinates, elapsed time, retrieval time,
visibility in miles, and all three original readings with the selected worst reading marked.
Times use the browser's local timezone. About these forecasts explains the shared window and rules.
Precipitation is the preceding fifteen minutes, not a probability or hourly rate.
An invalid departure displays a backend validation error. The submit button stays disabled while
a request is running, and submitting another trip clears the previous route summary.

Choose Departure date with the calendar, then an hour, minute, and AM/PM under Departure time.
Hours run 01–12 and every minute from 00–59 is available. Date, hour, and minute start blank;
AM is the initial period. In 15 minutes fills all four choices from the browser's current local
time without submitting the form, including the local calendar date if it crosses midnight.
Controls use minute precision. Clearing a required choice clears the combined departure too.
The component converts 12 AM to hour 00 and 12 PM to hour 12, producing the same local
YYYY-MM-DDTHH:mm text that App already converts to UTC. The backend's departure rules stay in force.

For each location, type a place or address and press its Search button or Enter, then choose one of
the matching labels to fill the coordinate fields. Searches return up to five US matches and use
the existing backend API key. Search text alone does not choose a location. The text clears after
selection so it cannot become a stale location label after a later map click or manual edit.
No matches and failed searches show a message without changing the current coordinates.
Start/Destination headings and input placeholders supply the visible context; the more detailed
input labels remain available to screen readers without taking another row.

Alternatively, select Start or Destination in the compact control over the map's upper-right
corner and click the input map. Changing that control does not itself select a point.
The chosen endpoint's coordinate fields update immediately; a green S marks Start and D marks
destination. Placing a start automatically selects Destination for the next click, including after
choosing a start search result. Destination stays selected after placement; use the picker to replace Start.
Drive + hike adds a Trailhead choice between Start and Hike destination; placing pins advances through
those three roles. Start is S, Trailhead is T, and Hike destination is H. The old Click map to set
caption has been removed; the choices retain their accessible labels.
Drag either pin to correct it, regardless of which picker choice is active. Pin drops update the
matching fields and clear any old place-name label, without changing the active click choice.
The most recently placed, clicked, focused, or dragged pin is selected with a ring. While the map
or a pin has keyboard focus, Delete or Backspace removes that selected pin and clears its coordinate
fields. The picker switches to the removed endpoint so the next click can replace it. Repeated
deletion does not remove another unselected pin. Typing in search, coordinate, and other form fields
keeps its normal editing behavior. Existing pin elements are retained when state changes so keyboard
focus and dragging stay intact.
Map clicks, pin drops, and manual coordinate edits preserve the map's current center and zoom.
Choosing a search result deliberately centers that place, zooming in to level 14 from an overview
while preserving any closer zoom already chosen. The completed route map still fits the full route.
The coordinate fields remain available under Edit start coordinates and Edit destination coordinates
for precise entry and keyboard use. A chosen place name stays visible while its editor is closed;
map selection shows Location selected on map, and manual edits show the current coordinate pair.
Submitting missing or invalid coordinates opens their editor before the browser focuses the field.
This input map is separate from the route/weather map that appears after submission.

The layout starts from the reference app: on desktop, the header scrolls normally above a planner
frame sized slightly shorter than the window. Scroll past the header to see the full map and form
aligned at both edges. Fields scroll inside the form if needed, while Plan trip stays visible in its
footer. The idle Enter your trip details strip is gone; loading/error/success feedback appears near
Plan trip only when relevant. Travel mode is above the separate departure date and time controls.
Successful planning navigates from `/` to a separate `/results` view. Back to planner and the
browser's Back/Forward controls switch views without reloading the app. The planner stays mounted
but hidden while viewing results, preserving coordinates, selected names, departure choices, pins,
and input-map zoom/center. Routing failures stay on the planner with their error message.
Results live in React state; refreshing or opening `/results` directly shows No trip to display,
with a button back to the planner. There is no saved-results or share-link feature yet.
Results use a map beside compact numbered weather cards. The map panel contains the Trip results
heading, Back to planner, distance, estimated time, arrival, and worst known weather above the map.
Both panels share the available desktop screen height; checkpoint cards scroll within their panel.
About these forecasts sits at the bottom with the data credits. The large app header appears only
on the planner to save results space.
Blue numbered markers turn orange when selected. Click a marker to select and scroll to its card;
click a card to highlight its marker. Selection keeps the map's current zoom and position, with no
popup. Keyboard users can select card headings and map markers with Enter or Space.
Weather severity colors and labels remain on the cards; marker colors now indicate selection.
The page expands up to 1680px; the form column caps at 440px and checkpoint column at 480px,
leaving additional width for the maps. Start, destination, and settings share one form panel.
Compact section spacing keeps the main fields visible at typical laptop heights, with the browser
timezone note beside the time heading. Expanded coordinates, long results, or short windows can
still use the form's scroll area while Plan trip remains visible.
At 800px and below, or for windows no taller than 480px, the planner stacks and uses normal page
scrolling. The date and shortcut stack at 400px and below; the three time selectors stay together.
The results columns also stack at 800px and below or window heights of 480px and below, using normal
page scrolling and a 340px map.
Navigation uses the browser History API in App.jsx for these two views, with no routing dependency.
The UI calls the starting location Start; its existing `origin` request field and backend names
remain unchanged. Backend field errors are displayed using the Start label.
The completed route map refits its points when the window resizes. The input map keeps its zoom
and center while updating its dimensions, rather than reframing the pins. It also watches its own
element size, so a layout edit that changes its dimensions updates Leaflet's visible area too.
The page follows the browser's light/dark preference. Weather colors always include a written rating,
and controls have visible keyboard focus outlines. These styles use ordinary CSS and existing JSX
grouping elements, with no new UI framework or changes to the planning request.

To tune the desktop frame, edit `.planner-workspace` in `frontend/src/App.css`:
`calc(100dvh - 2rem)` uses the current window height with room for top/bottom gutters.
In `TripForm.css`, `.planner-panel` reserves a separate row for the action footer and
`.planner-fields` controls scrolling. The input map fills its panel beneath the overlaid picker;
its 320px height applies only to the narrow/short-window layout.

After submission, the route also appears on an interactive map. Marker numbers match the checkpoint
list; their colors indicate weather rating, with gray for Unknown. Click a marker for its local
arrival time, worst known conditions, and a link to full details. Markers can also be focused with
the keyboard. Use the mouse wheel while pointing at either map to zoom, or use the +/− controls
and touch gestures. Drag to pan. Scrolling outside the maps moves the page normally.
Background tiles load directly from OpenStreetMap,
and its attribution remains visible on the map. Tile loading needs an internet connection.

For a driving example, use origin `38.4783, -107.8762` and destination `38.1567, -107.7563`
(Montrose to Ridgway). For a hiking example, use `38.483141, -107.882607` to
`38.464696, -107.879` (a Montrose Riverway Trail segment). These pairs are latitude, longitude.

App converts coordinate text to numbers and local departure time to a UTC timestamp, then sends
JSON with POST `/api/trips/plan`. Vite forwards `/api` requests to port 8000. FastAPI checks the
request using the rules in `backend/schemas.py` before calling the handler in `backend/main.py`.
Invalid inputs receive HTTP 422 with details. After validation, Python requests a driving-car or
foot-hiking route with longitude-first coordinates. Hiking requests also ask for elevation.
Successful responses receive HTTP 200 with a message, validated trip, and a `route` containing
`coordinates`, `distance_m`, and `duration_s`. For hiking, the endpoint calculates duration from
the returned route geometry using Tobler's slope-based speed estimate. Route points are longitude,
latitude, and (for hiking) elevation in meters.
The backend keeps meters; App divides distance by 1609.344 to display miles.

Hiking time uses horizontal distance between successive route points and smoothed elevation
changes. Short segments are grouped into at least five meters where possible before calculating
slope. Grade is limited to -100% through +100%, and modeled speed has a 0.5 km/h minimum, matching
the reference build. The calculation keeps elapsed seconds at each route point and uses the final
value as total travel time. It currently assumes average pace without rest stops.

Driving keeps the provider's different instruction times and shares each instruction's time among
its route segments in proportion to distance. A small scaling adjustment reconciles rounding in
instruction times with the provider's summary duration, so the final arrival matches the summary.
The internal driving timeline is removed from the route response before it reaches the browser.

The response also includes `checkpoints`, each with `seq`, `lat`, `lon`, `elevation_m`,
`cumulative_distance_m`, `offset_s`, and `eta`. Positions between route points are interpolated
using travel time. ETAs are UTC timestamps; React formats them in the browser's local timezone.
Departure and arrival are always retained, including on short trips; an arrival exactly on a
fifteen-minute mark is included once. Checkpoint distances come from the geometry and can differ
slightly from provider summary distance. Elevation is null when the surrounding points lack it.

After generating checkpoints, the endpoint attaches weather using one Open-Meteo batch request
for all their coordinates. No weather API key is required. Forecasts are requested in metric units,
UTC, and fifteen-minute steps with eight days of coverage. Responses are matched by request order;
different requested points can echo identical provider grid coordinates.

For each checkpoint, arrival is rounded to the nearest quarter hour (halfway cases round forward),
then readings are selected fifteen minutes before, at, and fifteen minutes after that center.
The checkpoint's actual ETA stays unchanged. Its `weather` field contains `window_center`,
`forecast_fetched_at`, `slots`, and a status of `available`, `partial`, or `unavailable` based on
the presence of condition, temperature, precipitation, gust, and visibility values across the three slots.
Missing values remain null. A weather-provider failure preserves the route and marks weather
unavailable. The page notes that fifteen-minute values may be interpolated from hourly forecasts;
it does not claim a specific native-data horizon.

The endpoint rates each reading using condition-code, wind, temperature, precipitation-rate, and
visibility rules. Levels are Clear (0), Light (1), Moderate (2),
Severe (3), Dangerous (4), and Unknown (null). The highest matching rule wins. Rules differ by
driving/hiking mode. Heavy snow, heavy snow showers, freezing rain, and freezing drizzle rate
Dangerous in both modes. Moderate snow starts at Severe. Unknown condition codes produce Unknown.
Code 97 is included with the other thunderstorm codes. Precipitation is multiplied by four to compare
its hourly-equivalent rate to the reference threshold. The displayed value is the original
fifteen-minute sum.

Each weather window gains `severity`, `severity_label`, `worst_slot`, and `partial_data`.
Equal slot ratings prefer more precipitation, then stronger gusts, then the earlier reading.
The original selected reading's measurements stay together. Incomplete data is flagged even when
the known rating is high. The response's `weather_summary` reports severity, its label, the worst
checkpoint sequence and forecast timestamp, and counts of unknown/partially known checkpoints.
Equal checkpoint ratings keep the first in route order; the page links to that checkpoint.

These are fixed project rules based on the reference design. Admin editing, lightning-potential
rules, official alerts, detailed resolution labels, retries, and database caching remain later work.
Arrivals outside the returned forecast coverage show unavailable or partial weather.

The frontend checks the response's status and Content-Type and displays the summary or error.
No route found returns HTTP 400, missing API configuration returns 503, and provider failures or
unreadable routing data return 502. Routing uses a ten-second timeout per network operation;
weather uses fifteen seconds. Automatic retries are not implemented yet.

RouteMap uses Leaflet 1.9.4, pinned in frontend/package.json. React renders its container, useRef
supplies that page element, and useEffect creates the map after rendering. Cleanup removes the old
map and event listeners before replacement or unmount. The route's longitude-first coordinates are
converted to the latitude-first order expected by Leaflet. RouteMap displays completed results;
LocationMap handles endpoint selection before submission. Choosing route alternatives is later work.
TripResults owns the selected checkpoint sequence and passes it and a callback to RouteMap.
Leaflet keeps its existing markers between selections; an effect updates their pressed state and
highlight. A ResizeObserver keeps the map fitted when its panel dimensions change.

GET `/api/places/search?q=Montrose%2C%20CO` passes a trimmed search of 2–200 characters to
HeiGIT's Pelias endpoint. It translates longitude-first provider points into `label`, `lat`, and `lon`
fields. No matches returns an empty list with HTTP 200; invalid queries return 422, missing
configuration returns 503, and provider/network/unreadable-data failures return 502.
Search requests use a ten-second timeout per network operation. The search component cancels
pending requests when text changes or it unmounts, and ignores any late response from an old search.

Driving duration is a provider estimate,
not a traffic forecast for the selected departure. Hiking pace choices, rest stops, official alerts,
and stored trips are later steps. Coordinate checks cover geographic bounds, not a US
coverage restriction.
Departure starts incomplete in the form, with the shortcut available to fill it quickly; an automatic
default and browser date limits remain later work.
PostgreSQL now stores the curated trail catalog; stored trips and database caching remain later work.

## Choose a catalog trail

Select Hiking under Travel mode, then expand Choose a trail (optional). Filter by name and choose
one of the five trails: Blue Lakes Trail #201, Hanging Lake Trail, Maroon Lake to West Maroon Trail,
Montrose Riverway Trail, or Royal Arch Trail. The chooser shows recorded one-way miles and elevation
gain in feet. Selecting a trail fills Start with its trailhead and Destination with its hiking endpoint,
then deliberately fits both pins on the input map. Departure remains your choice.

The chooser uses GET `/api/trails`, which reads PostgreSQL and returns name, region, stable ID,
named trailhead/destination points, distance_m, and elevation_gain_m. Optional `?q=riverway` searches
names case-insensitively; blank returns all entries and no match returns an empty list. The five-entry
frontend list filters locally as you type. Missing configuration or database errors return a readable
503 response. A failed catalog request has Retry trails and does not prevent custom hiking inputs.

Choosing a trail does not submit automatically. Plan trip sends the same endpoint-based hiking request
as before. Editing coordinates, searching for another place, moving/removing a pin, or changing mode
clears the selected catalog entry. Use custom locations clears the catalog choice while keeping its
coordinates available to edit. Returning from results preserves the selected trail and departure.

Seed values were copied from the reference catalog; see
[recorded provenance](../reference/CODE_NOTES.md#trail-seed-provenance). They are historical route
measurements, not an exact stored trail track or a promise that a new route will match them. Montrose's
recorded route includes some streets. Current endpoint checks returned usable elevated hiking routes
for all five trails; the planner still calculates its own path and time.

## Drive to a trail, then hike

Choose Drive + hike under Travel mode. Set Start to your driving location, Trailhead to where you
switch to walking, and Hike destination to the end of the one-way hike. Search, map picks, dragging,
coordinate editing, and pin deletion work for all three points. Choosing a catalog trail fills
Trailhead and Hike destination while preserving Start. Editing only the driving start keeps the
trail selection; editing either hiking endpoint clears it.

When switching from Driving, its destination becomes Trailhead and the hiking endpoint starts blank.
When switching from Hiking, its start becomes Trailhead and the driving Start starts blank. Switching
back to Driving retains Start to Trailhead; switching to Hiking retains Trailhead to Hike destination.
The extra pin is removed in standalone modes, keeping two visible endpoints.

App calls `planTrip.js`, which sends the existing POST `/api/trips/plan` twice, in sequence:

1. Driving from Start to Trailhead at the selected departure.
2. Hiking from Trailhead to Hike destination at the drive's exact arrival timestamp.

The backend still accepts only driving or hiking per request, applying each mode's existing timing
and weather rules. No new backend route, database table, or dependency is needed. If either request
fails, the planner shows which section failed and does not display a partial trip as complete. Each
request's departure must satisfy the backend's forecast-window validation, including hiking departure.

The frontend sums route distance/time and gives all checkpoints unique numbers. Hiking elapsed time
and distance are shifted by the drive's totals so the list describes the whole trip; cumulative point
distances still follow geometry and can differ slightly from provider summary distances. Each leg's
fifteen-minute schedule starts at its own departure. Drive arrival and hike start both appear, with
explicit labels, because weather ratings can differ at the same location under different travel rules.
Existing ratings remain unchanged; the combined summary selects the first highest-rated checkpoint
and counts unknown/incomplete entries across both sections.

Results draw Driving in blue and Hiking in purple, with written section labels and duration/arrival
details above the map. Selecting markers/cards still shares one selection across the whole list.
Separate lines avoid inventing a connector when driving/hiking routes snap to different nearby points.
This first version assumes an immediate transfer, with no rest/parking delay, return hike, or drive home.

PostgreSQL runs `001_trails.sql` on the first initialization of an empty volume, as described in the
[official image documentation](https://hub.docker.com/_/postgres). To reapply this file to an existing
database without removing its volume, run from `rebuild/`:

```bash
docker compose exec -T db psql -U routeweather -d routeweather < backend/sql/001_trails.sql
```

The SQL creates the table if missing and inserts missing IDs. It does not overwrite existing trail
edits or migrate an existing table to a different shape. Ordinary `make down` keeps the database data.

## Check the backend

From this directory, with Docker running:

```bash
make test
```

This starts the database, builds a temporary API container, and runs 90 unittest tests through
FastAPI's TestClient. It supplies TEST_DATABASE_URL so the PostgreSQL tests run too.
The tests cover accepted trips, invalid coordinates, required fields, travel modes, timezone
conversion, departure limits, and the endpoint's required HTTP method. Routing tests use recorded
provider responses to check coordinate order, travel profiles, elevation, totals, and failure cases.
Hiking tests cover known distances, flat and sloped terrain, repeated points, densely sampled
climbs, bends, and elapsed-time alignment with the route.
Driving and checkpoint tests cover instruction timing, rounding, fifteen-minute schedules,
interpolation, endpoint preservation, repeated times, and date-line crossings.
Weather tests cover forecast windows and rounding, batching, missing values, zero readings,
provider failures, incomplete coverage, and successful API integration using recorded responses.
Rating tests cover weather codes, mode-specific threshold boundaries, the highest matching rule,
hourly-equivalent precipitation, worst-reading ties, Unknown data, and partial-data reporting.
Place-search tests cover labeled coordinate order, query validation, no matches, missing keys,
timeouts, provider errors, and unreadable responses without exposing private provider details.
They do not call outside services, require a real key, or need the API server to be running.
Trail tests cover failure messages, response fields, metric/coordinate meanings, literal name searches,
reading database edits, and reapplying the seed without duplicating or overwriting rows. Database tests
create and remove their own randomly named schemas, keeping application records untouched. Running
unittest directly without TEST_DATABASE_URL skips those six database checks.
The temporary container is removed afterward.
The current Starlette version emits a deprecation warning for HTTPX; the tests still pass.

Build the frontend from `frontend/` with `npx vite build`. This checks that the app can be built;
browser interactions still need to be checked in the page.

From `frontend/`, `npm test` runs 11 checks with Node's built-in test tools, with no new dependency.
They verify standalone requests, sequential planning, exact arrival handoff, combined totals and
checkpoint offsets, preserved source data, weather ranking/counts, unknown/zero handling, and failures.
Browser checks also cover all three pins, catalog integration, mode switching, map/card interaction,
overnight dates, preserved inputs, errors, and small-screen layout. A live Riverway example returned
a roughly three-minute drive followed by a 49-minute hike, with seven total checkpoints.
