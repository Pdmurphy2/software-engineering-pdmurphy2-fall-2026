# Workspace Guide

Route Weather Planner is being rebuilt slowly for interview preparation. Read
[AGENTS.md](AGENTS.md) for the working agreement. Pat chooses the next step and the pace; do not
begin another implementation step without agreeing on it together.

Pat wants a faster workflow: the agent implements and checks one agreed feature, then walks through
the code and reasoning with Pat before continuing — Pat still handles every commit — prioritize
the core planning flow while Pat also prepares for exams

Pat prefers short, plain-English comments without trailing periods — preserve his simplified
wording and section groupings when updating them
Use comments that translate each meaningful block into everyday English, including when JSX appears
The frontend comment pass follows this style while preserving units, callback details, and behavior

Pat authorized a frontend styling pass based on the reference app after place search and map picking
Implemented the desktop map/form columns, responsive stacking, styled result cards, and light/dark
colors — his follow-up PDF review requested wheel zoom, wider content, and better-aligned form boxes
Pat then approved a shared desktop-height frame, collapsible coordinate editors, and a visible
Plan trip footer — his next review requested removing idle status and repeated labels, letting the
header scroll away, and shrinking map-pick controls — those changes are implemented
Origin-to-destination advance, steady map view, and draggable pins are checked — his latest request
adds selected-pin Delete/Backspace and asks for a departure-time recommendation
Deletion is implemented and checked — Pat approved the recommended separate date/hour/minute/
AM-PM controls and In 15 minutes shortcut, now implemented and checked
His follow-up requested a more compact right sidebar — spacing tightened and timezone note moved
beside the time heading — checked at laptop/phone sizes
Pat next requested a separate results page and Origin renamed to Start with a green S pin
Implemented `/` and `/results` navigation and the new label/pin
Pat approved a compact results layout and removal of the large app header on results
Implemented and checked the summary, shorter cards, and expandable supporting details
Pat next requested equal-height results panels, integrated map summary, and linked map/card selection
Implemented and browser-checked the shared selection and scrolling layout — Pat confirmed it works
Pat approved a PostgreSQL-backed curated trail catalog before Drive + hike
Catalog/API/optional hiking chooser are implemented and checked — Pat confirmed it works
Pat approved Drive + hike with a third map choice and removal of the Click map to set caption
Implemented and checked sequential plans, three-point inputs, and combined results — wait for his review

## Current state

- `reference/` holds the previous implementation, tests, documentation, and local environment file.
- `rebuild/` is the new application's project root. `backend/main.py` creates the FastAPI app and
  defines GET `/health` (returns `hi`), Pat's GET `/what` experiment (returns `It worked?`), and
  POST `/api/trips/plan` for validating trip inputs and retrieving a real route.
- `rebuild/requirements.txt` pins FastAPI, Uvicorn, Pydantic, HTTPX, and psycopg[binary] for PostgreSQL.
  Their own dependencies are not locked.
- Pat installed the packages in Conda and confirmed the backend responds in the browser. At Pat's
  request, `route-weather` and the unrelated `nids_calibration` Conda environments were then removed.
  The rebuild now has a Dockerfile, Compose configuration, and run instructions in `rebuild/README.md`.
- From `rebuild/`, start the API with `docker compose up --build` and visit
  `http://localhost:8000/health` or `/what`. Local backend edits trigger Uvicorn reloads. Stop the
  foreground server with Ctrl+C and remove its stopped container with `docker compose down`.
- The rebuild Compose project is `route-weather-rebuild`, separate from the reference app. It
  includes the API and PostgreSQL 16 Alpine, with an isolated named db_data volume and no published
  database port. API waits for db's health check; DATABASE_URL uses the Docker service name db.
  The frontend runs locally with Vite. Normal down preserves catalog data.
- The agreed frontend stack for the rebuild is React with plain JavaScript and Vite. Use `.jsx`
  for components and `.js` for other JavaScript. Pat finds TypeScript annotations harder to read;
  comprehension takes priority. A reference-app conversion is a possible future task, not authorized
  implementation work in this session.
- The frontend is now implemented in `rebuild/frontend/`. `index.html` loads `src/main.jsx`, which
  mounts `App` in the root element. Form submission sends a trip POST, checks HTTP status and
  Content-Type, parses JSON, and displays route totals or the first validation/routing error through
  React state. Route state starts null and is cleared on each submission; isSubmitting disables the
  submit button until finally resets it after success or failure. Failures are also logged in the
  browser console. Vite proxies `/api`, `/health`, and `/what` to
  port 8000. From `rebuild/`, use `make frontend` in a separate terminal from `make up`; use
  `make down` to stop and remove the API containers and orphan services.
- `TripForm.jsx` is displayed by `App` and collects origin/destination coordinates, travel mode,
  and a local departure date/time, plus an input map for endpoint selection. Each control has its own state and change
  handler. Inputs show the current values; duplicate preview lines were removed in the layout
  refinement. Mode starts as driving; departure choices start blank except the AM period.
  `TripForm.css` places the map beside grouped fields and stacks the layout on small screens. A submit handler prevents
  page navigation and passes the grouped trip object to App through `props.onSubmitTrip`.
  App supplies `handleTripSubmit`, which calls planTrip.js to convert coordinate strings to numbers
  and the browser-local departure to UTC ISO text under departure_at. That module sends the prepared
  request(s) as JSON; App logs the returned route and displays a
  confirmation and summary or submission error. The original Test Click button has been replaced
  by this flow.
  The four (or six for Drive + hike) coordinate inputs, departure date, hour, and minute are required; browser form validation
  also uses the coordinate min/max bounds — AM/PM always has a value, initially AM
  `backend/schemas.py` requires both points, mode, and a timezone-aware departure. Pydantic checks
  finite latitude/longitude bounds, driving/hiking mode, and a departure from now through seven
  days ahead, then normalizes departure to UTC. FastAPI rejects invalid requests with HTTP 422
  before the handler runs. The handler calls backend/routing.py, which requests a driving-car or
  foot-hiking route from openrouteservice at api.heigit.org. Coordinates sent to the provider and
  returned in route.coordinates are longitude first; hiking requests elevation and preserves it
  as a third coordinate. Responses include route.distance_m and route.duration_s for both modes.
  App shows miles and estimated travel minutes plus checkpoint locations and local arrival times;
  distance remains meters in the backend and is divided by 1609.344 only for display.
  Departure is not sent to ORS, so driving duration is not a traffic forecast. No official alerts
  or stored trips yet. US coverage restrictions, departure defaults,
  and browser date limits remain unfinished.
- backend/geo.py measures horizontal point-to-point distance with the haversine formula.
  backend/hiking.py uses those distances and smoothed elevations to produce cumulative seconds
  at every route point. It follows the reference's average-pace Tobler model: five-point elevation
  smoothing where possible, at least five meters per slope window where possible, walked distance
  through bends, grade clamped to -1 through 1, and a 0.5 km/h speed floor. The endpoint fills
  hiking route.duration_s from the final elapsed time; the provider's hiking duration is ignored.
  The recorded route's elapsed times agree with the reference to within one microsecond.
  Pace choices and rest stops remain later chunks.
- backend/driving.py distributes each provider instruction's duration across its segments by
  horizontal distance and scales the resulting timeline to the provider's summary duration to
  reconcile rounding. Instruction ranges must cover the path contiguously; invalid timing becomes
  a 502 provider error through routing.py. The internal elapsed_seconds field is popped from the
  route before it is returned to the browser.
- backend/checkpoints.py generates departure, every fifteen-minute target, and exact arrival,
  using the mode's point-aligned elapsed times. It interpolates locations, optional elevations,
  and cumulative geometry distance, and adds offsets to departure for UTC ETAs. Departure and
  arrival are preserved even on short or zero-duration trips; exact interval arrivals are not
  duplicated. This intentionally omits the reference's two-minute endpoint merge. Longitudes
  crossing the date line follow the shorter direction. Geometry distances may differ slightly
  from provider summary distance. The response includes checkpoints; App remembers the list,
  clears it on submission, and maps it to numbered entries with local ETAs and distance in miles.
- backend/weather.py attaches weather after checkpoint generation using one Open-Meteo batch GET
  for all checkpoint coordinates, requesting five fifteen-minute variables, UTC, metric units, and
  eight forecast days. Match locations by request order because echoed grid coordinates can repeat.
  Each window uses the nearest quarter-hour ETA plus and minus fifteen minutes, without changing
  the actual checkpoint ETA. The weather object has status, window_center, forecast_fetched_at,
  and three slots with conditions, Celsius temperature, preceding-fifteen-minute precipitation in
  mm, gusts in km/h, and visibility in meters. Zero is valid; missing/non-finite/unsupported values
  remain null. Weather
  failures preserve the route and show unavailable; partial readings keep their known values.
  CheckpointWeather.jsx renders these as °F, mph, inches, miles, and local times. No weather key needed.
  Detailed quality labels, retries, and caching remain later work.
  The page says values may be interpolated; do not copy the reference's fixed 48-hour native
  heuristic without verifying it against current provider models. Current official docs name RRFS
  for North America, rather than the reference's older HRRR assumption, and some variables use
  interpolation. The current condition map includes WMO code 97 for heavy thunderstorms.
- backend/severity.py scores each sanitized reading with the reference design's fixed default
  condition-code, wind, visibility, precipitation-rate, and temperature rules. It uses the highest
  matching level, with mode-specific thresholds, and includes thunderstorm code 97 at level 4.
  Quarter-hour precipitation times four provides the hourly-equivalent rate used in its threshold.
  Missing/unsupported condition codes rate Unknown. rate_checkpoints attaches slot and checkpoint
  severity/labels and a selected worst_slot; ties use precipitation, then gust, then earlier slot.
  The returned weather_summary identifies the first highest-rated checkpoint and its forecast time,
  plus unknown and partial checkpoint counts. Known incomplete windows always retain partial_data,
  including high ratings, unlike the reference's suppression above severity 1. This summary is
  added by main after weather attachment. Rules remain fixed; admin editing and lightning rules
  are not built. CheckpointWeather shows compact selected conditions and measurements; its named
  ForecastDetails export displays all original readings and marks the selected worst reading.
  TripResults.jsx displays the route
  summary, worst known rating, link to its checkpoint, and checkpoint list. App retains submission
  handling and state and passes route, checkpoints, and weatherSummary into TripResults.
- The approved readability pass labels weather-code groups and severity thresholds, uses distinct
  slot_severity/checkpoint_severity names, and spells out tie-breaking and missing-data handling.
  Math uses named intermediate steps and modeling constants; forecast completeness is counted
  from the measurements rather than a literal total. Comments explain pop, map, React keys,
  nullish fallback, and unit conversions. Public function signatures and API fields are unchanged.
  All 73 existing backend tests and the frontend build pass. Recorded driving/hiking timelines,
  checkpoint positions, weather windows, and ratings are identical before and after. Rendered
  results are identical in five comparison cases, including partial and unavailable weather.
- RouteMap.jsx now displays completed trips inside TripResults. It uses pinned Leaflet 1.9.4,
  matching the reference's stable version, with an OpenStreetMap tile layer and visible attribution.
  The route is a line; blue numbered markers match the checkpoint list, with orange indicating
  selection. Weather colors/labels remain on cards rather than determining marker color.
  Clicking a marker selects and scrolls to its card; clicking a card selects its marker with no popup
  Native markers and card-selection buttons expose aria-pressed; both support Enter and Space
  Leaflet uses latitude-first coordinates, so the route's longitude-first points are converted.
  One useEffect creates and draws the map after rendering and removes it on cleanup or data change;
  useRef supplies the actual container element and keeps existing markers for selection updates
  Selection changes update marker attributes and drawing order without rebuilding or panning the map
  A callback ref keeps Leaflet handlers connected to the latest React selection function
  A ResizeObserver updates map dimensions after panel-size changes; resize refits the complete route
  RouteMap.css fills the remaining desktop panel height and uses 340px maps in stacked layouts
  Wheel zoom is enabled over both maps at Pat's request; scrolling outside maps moves the page
  Buttons and touch gestures also zoom the maps. Alternative-route selection remains unbuilt.
  Original map DOM checks covered popups before their replacement; browser checks now cover
  linked marker/card selection, no popups, preserved camera, list-only scrolling, keyboard selection,
  viewport fitting, responsive layouts, and existing navigation. Earlier checks cover coordinate order,
  Unknown, attribution, replacement,
  StrictMode setup/cleanup, and final unmount. Pat confirmed the map works in the browser and
  deferred layout improvements. The one-off checks used installed reference jsdom as tooling
  only; the rebuild app has no dependency on reference files and no new test framework was added.
- Place/address search (FR-1) uses GET /api/places/search?q=... and backend/geocoding.py with the
  existing ORS_API_KEY against https://api.heigit.org/pelias/v1/search — key stays on the backend
  Return up to five US matches with label/lat/lon, or an empty list for no matches — trimmed query
  must have at least two characters and raw query is capped at 200 — failures use readable details
  LocationSearch.jsx has an explicit Search button and Enter handling without submitting the trip
  The repeated Start/Destination place-or-address label is visually hidden but still names the input
  Choosing a result fills TripForm's existing coordinate strings and clears the search text/results
  Edits/unmount cancel pending searches; request identity checks prevent stale responses being shown
- LocationMap.jsx implements FR-2 in a separate always-visible input map — TripForm's origin or
  destination radio choice determines which fields a click fills — origin placement automatically
  advances the picker to Destination; destination placement stays selected
  Green S for Start and red D for Destination share coordinates with manual inputs/search — blank/invalid
  pairs are not drawn — longitude wraps into geographic bounds and clicks round to six decimals
  Effects separately manage map lifetime, the current click callback, and marker synchronization
  OpenStreetMap attribution is visible; keyboard users can use search and coordinate fields
  One-off DOM checks cover both targets, wrapping, manual edits, search selection/errors/no matches,
  stale requests, Enter behavior, unchanged trip submission, StrictMode, and unmount cleanup
  All 80 backend tests and the frontend build pass; a real Montrose search through Vite returns places
  TripForm now retains selected place labels outside collapsed coordinate editors — map picks use
  Location selected on map; manual edits clear the label and show the current coordinate pair
  Native details/summary handle expansion — onInvalidCapture opens editors synchronously so native
  required/range validation can focus their inputs — valid closed editors still submit normally
  Both input pins are draggable — dragend updates that pin's endpoint through a dedicated callback,
  independent of the active click target — drops do not change the picker selection
  Marker updates no longer fitBounds or move the camera — clicks, manual edits, and pin corrections
  preserve zoom/center — coordinate normalization is shared between clicks and drops
  Start search selection also advances the picker — separate searchPoint state requests deliberate
  centering with Math.max(current zoom,14), so search can zoom in but never zooms out
  Input-map selectedPin state is separate from the placement target — the last placed/clicked/focused/
  dragged pin receives a ring and aria-pressed — map-scoped Delete/Backspace calls TripForm's
  handlePinRemove to clear both coordinates/label and choose that endpoint for replacement
  Shortcuts do not listen on the document, so form typing is unaffected — modified/composing/repeat
  keys and deletion with no selected marker are ignored — clear selection after removal
  markersRef now keeps the two live marker objects by endpoint key, updating coordinates in place
  rather than recreating their elements — selection/focus must not interrupt a pointer drag
  Cleanup removes the map, observer, and keyboard listener — native marker focus selects that pin
- The reference-inspired styling pass keeps the existing plain-JavaScript components and form state
  App.css provides shared page colors, typography, inputs/buttons, focus outlines, and panel styles
  TripForm groups a flexible input map on the left and fields on the right — coordinate pairs share
  rows inside native details editors — search results stay in flow inside the scrollable field area
  The page now expands up to 1680px instead of 1280px — form caps at 440px, results column at 480px, and extra
  width goes to the maps — origin/destination/settings share one outer form panel with dividers
  The input map uses a section heading rather than a fieldset legend so outer panel tops align
  Duplicate live previews were removed; actual inputs and submitted state remain the same
  TripResults.css places the route map beside numbered checkpoint cards with a full-width summary
  Weather ratings use the reference's colored backgrounds plus text — unknown/partial notes and
  source attribution stay visible; retrieval times and original readings are inside checkpoint details
  Compact results show distance, duration, arrival, and worst weather above shorter cards; precise
  arrival times, coordinates, visibility, and original forecasts remain available in native details
  A shared About these forecasts disclosure explains the window and rating rules once
  Short arrivals add month/day when crossing a local calendar day; unit formatting preserves zeros
  Only the planner has the large app header — no timing/API/map-fit changes in this presentation pass
  Frontend build and browser checks pass for compact cards, details, warnings, overnight dates,
  navigation/state preservation, and overflow at desktop/phone widths using mocked API responses
  Trip results heading, Back to planner, and summary now sit inside the map panel
  Equal-height desktop map/checkpoint panels fit the viewport with credits and About these forecasts
  below; the checkpoint list scrolls independently — phones/short windows stack with page scrolling
  TripResults owns selectedCheckpointSeq; map/card clicks share it and linked summary anchors retain
  hash navigation. Marker clicks scroll only the list on desktop; cards keep expandable details
  Completed-route map refits on resize; input map preserves its chosen center/zoom and only updates
  its cached dimensions — input pins can leave view after narrowing, with normal pan/zoom available
  The frontend build and existing DOM checks pass — real Chromium checks cover widths 1920/1680/
  1440/1024/801/800/390/320, overflow, visible markers after resizing, search, Enter, map picking, submission, Unknown,
  partial data, and expanded readings — visually inspected light/dark and desktop/mobile screenshots
  Browser checks used mocked API replies with recorded route geometry and real OpenStreetMap tiles
  Explicit wheel checks confirm both maps change zoom without moving the page; outside wheel input
  scrolls the page normally — inspected both pages of Pat's local Route Weather Planner.pdf
  Playwright, its browser, and extracted missing libraries live only under /tmp, with no app dependency
  The 80 backend tests passed in the prior feature chunk; backend source was unchanged in this pass
- App's header is in normal document flow above planner-workspace, whose desktop height is
  calc(100dvh - 2rem) — scroll down to put the header out of view and fit both panels in the window
  TripForm's planner-panel has a scrollable planner-fields row and a separate planner-actions footer
  Plan trip stays visible while fields scroll — travel mode sits above the separate departure controls
  The input map fills its panel; compact Start/Destination radio controls overlay the upper-right
  corner — the map heading is visually hidden, and the former full-width instruction row is removed
  The overlay is a sibling of Leaflet's container, so control clicks do not become coordinate picks
  Initial request message is empty — no idle status strip — loading/errors appear inside
  planner-actions only when present; success navigates to /results — fields never overlap feedback
  ResizeObserver invalidates Leaflet's cached size without animation when its element changes size,
  preserving center rather than fitting markers — disconnect observer during map cleanup
  At width <=800px or height <=480px, planner uses a stacked layout and normal page scrolling
  App's user-edited padding:0rem was preserved — results are now a separate page, with no changes
  to API payloads or calculations
  Browser checks passed at 1920x1080/1440x900/1366x768/1024x600/801x600/1280x500 with the header
  fully scrolled away, aligned panels fitting the viewport, and visible action — checked no idle
  strip, compact control click/keyboard isolation, error feedback without overlap, collapsed-field validation
  and focus, internal scrolling with a fixed footer, larger text, phone/short-height fallback, selected
  labels, closed-editor submissions, and element resizing — frontend build and DOM
  interaction checks pass — scripts/screenshots are temporary files under /tmp, with mocked APIs
- Pin behavior checks first reproduced the unwanted automatic zoom change, then passed after the
  camera updates were separated from marker updates — browser tests perform real mouse drags on
  both endpoints while the other picker target is active, verify only the correct fields change,
  and confirm clicks/drags/manual edits preserve center/zoom — search never zooms out and resizing
  keeps zoom with center stable within pixel rounding — build, DOM, and full-flow checks pass
  Deletion browser checks first reproduced the absent shortcut, then passed for immediate origin
  undo after target advance, Delete/Backspace, selected-pin clicks/focus, no cascading deletion,
  correct replacement target, ordinary search/coordinate typing, and unchanged camera
- DepartureFields.jsx owns date/hour/minute/period choices in one state object and calls
  TripForm's setDepartureLocal with YYYY-MM-DDTHH:mm or an empty string for incomplete choices
  Hours 1–12, all sixty padded minutes, and AM/PM are native selects with accessible names
  Conversion explicitly handles noon/midnight — App's existing local-to-UTC conversion is unchanged
  In 15 minutes uses Date.now()+15*60*1000 and browser-local calendar getters, fills all choices
  to minute precision, and never submits the form — date/hour/minute initially blank, period AM
  DepartureFields.css places date/shortcut together, stacks them at <=400px, and keeps the time
  selectors in a row — travel mode has its own row so date/time controls stay readable
  Sidebar spacing is compact: smaller field gaps, section padding, and action padding — the timezone
  note shares the time heading instead of taking a separate row — original control heights remain
  Default collapsed fields fit without inner scrolling at 1366x768 and 1280x720; shorter windows
  can still scroll fields while Plan trip stays visible — browser frame/time checks and build pass
  No new browser date bounds or default-now behavior; existing backend now-through-seven-days rules
  still apply — no backend, provider, dependency, or payload changes
  Browser checks first failed for missing controls, then passed for all 60 minutes, required/cleared
  fields, noon/midnight/AM-PM, UTC payloads in Denver/Auckland, local midnight/year rollover, shortcut
  without submission, and phone/desktop layouts — build, DOM, frame, and full-flow checks pass
- App.jsx now tracks planner/results from the URL pathname using History pushState and a cleaned-up
  popstate listener — / is the planner, /results is the result view — checkpoint hash links keep the
  results view — page changes update document.title, scroll to the top, and focus the page heading
  Success navigates only after data is stored; errors remain on planner — Back to planner plus native
  Back/Forward work without reloading — planner stays mounted behind hidden, with an explicit CSS
  override so display:grid cannot expose it — preserves fields, DepartureFields state, and map view
  RouteMap mounts only on the results page and is removed on return — empty/direct/refreshed
  /results shows No trip to display rather than inventing/persisting a trip — no saved-result storage
  LocationMap's ResizeObserver ignores zero-size hidden containers, and trackResize:false avoids
  Leaflet resizing a hidden map independently — visible resize updates preserve the chosen camera
  User-facing Origin labels are now Start, with a green S marker and updated accessible names
  Internal origin keys/props/request fields remain intact; validation errors display Start
  New page browser checks first failed for absent /results navigation, then passed for URL/focus,
  hidden planner, preserved coordinates/date/time/zoom/center, Back/Forward, resize while on results,
  checkpoint anchors, error staying on planner, Start S/color/deletion, mobile, and refresh fallback
  Frontend build, DOM interaction, and pin-deletion checks pass — no new routing dependency
- Compose passes ORS_API_KEY from ignored rebuild/.env into the backend environment. The existing
  reference key was copied locally without changing reference/.env; no key is in source or frontend
  code. Fresh checkouts use rebuild/.env.example. Missing key returns 503, no route returns 400,
  and provider/network/response errors return 502 with a readable detail string. HTTPX uses a
  10-second timeout per network operation; automatic retries are deferred.
- backend/trails.py implements the read-only catalog with plain SQL and Psycopg 3.3.6
  GET /api/trails returns alphabetically sorted entries with ID/name/region, named degree points,
  and recorded one-way distance_m/elevation_gain_m. Optional q is a literal case-insensitive name
  substring, trimmed and capped at 100 characters; blank returns all and no match returns []
  Queries pass text separately as SQL parameters; connection contexts close after each query
  Missing configuration/database failures produce readable 503 responses without database credentials
  schemas.Trail validates catalog responses. backend/sql/001_trails.sql seeds the five reference trails
  on first empty-volume startup. Stable IDs and ON CONFLICT DO NOTHING preserve existing edits
  README documents reapplying the seed without deleting volumes; later table-shape changes need migrations
  Catalog metadata is historical one-way data, not exact trail geometry; Montrose includes streets
- TrailPicker.jsx appears for Hiking and Drive + hike, inside an optional disclosure beneath Travel mode
  It fetches GET /api/trails, filters five names locally, displays one-way miles/elevation gain feet,
  and supplies a chosen entry to TripForm. Loading/error/no-match/empty states and retry are supported
  Cleanup aborts unfinished requests; catalog failure does not disable custom trip planning
  TripForm fills existing coordinate fields, labels the endpoints, and fits both pins deliberately
  searchPoint now supports bounds for that catalog fit; ordinary place searches still preserve closer zoom
  Manual/search/map/drag/delete edits to hiking endpoints clear the selected catalog entry
  In combined mode, changing only the driving start keeps the selected trail
  Use custom locations keeps coordinates while removing catalog metadata; results return preserves selection
  Existing trip request shape and routing/timing/weather algorithms remain unchanged
  Live endpoint checks returned elevated hiking routes for all five trails; a real Riverway plan returned
  about 3988 meters, 49 estimated minutes, five checkpoints, and available weather at each checkpoint
  Frontend build, live-catalog browser checks, and existing results-navigation checks pass
  Exact stored trail tracks, ratings/favorites, and accounts remain separate chunks
- Drive + hike is a frontend mode (drive-hike); backend schemas still accept driving/hiking only
  TripForm owns three points; LocationFields shares the existing search/coordinate editor display
  Start/Trailhead/Hike destination use S/T/H markers with three labeled radio choices and no caption
  Picks advance Start to Trailhead to Hike destination; drag/delete/search/manual entry work for each
  Choosing a trail fills the hiking endpoints while retaining the driving start and its label
  Mode switches transfer points by their role: Driving destination becomes Trailhead; Hiking start
  becomes Trailhead and needs a new driving Start. Leaving combined mode removes the third marker
  planTrip.js sends driving first, then hiking with its departure_at copied from drive arrival eta
  No display-minute rounding or transfer delay is applied. Each request keeps its own backend rules
  combineTripPlans sums provider totals and shifts hiking checkpoint elapsed seconds/cumulative
  geometry meters by the drive. Both handoff entries remain with clear Drive arrival/Hike start labels
  Checkpoint numbers remain unique; the first overall highest rating and missing-data counts are selected
  Route legs draw separately in blue/purple to avoid invented connectors between snapped endpoints
  Compact leg durations/arrivals appear above the map; card labels identify drive vs hike
  Failed drive stops chaining; failed hike stays on planner with a Hike error, not a successful partial trip
  No backend/API/database changes or added dependencies; one-way hike and no drive-home/transfer stops
  npm test from frontend runs 11 Node built-in checks for requests/handoff/merging/weather/errors
  Browser checks pass for three pins, advance/drag/delete, catalog/start preservation, mode switching,
  progress/failure states, two line layers, global links/selection, overnight dates and responsive overlays
  Existing standalone navigation/catalog checks and production build pass; backend checks were unchanged
  Live browser example: about 1644 driving meters/3 minutes plus 3988 hiking meters/49 minutes,
  seven checkpoints, with available weather and an exact drive-arrival/hike-departure handoff
- From `rebuild/`, `make test` starts PostgreSQL, builds a temporary API container, and runs 89 unittest tests using
  FastAPI TestClient. They pass, including input validation and routing requests, coordinate order,
  profiles, hiking elevation, driving totals, and provider failure handling. Recorded driving and
  hiking responses were copied into backend/tests/fixtures so tests do not depend on reference or
  contact outside services. Hiking tests cover known distances, terrain effects, repeated points,
  dense climbs, bends, and elapsed-time alignment. Driving and checkpoint tests cover instruction
  times, rounding, schedules, interpolation, repeated times, endpoint preservation, and date-line
  crossings. Weather tests use recorded single/batch responses and cover rounding, window
  selection, unknown values, real zeros, failures, and API integration. Severity tests check threshold
  boundaries, mode differences, ranking, rate conversion, ties, Unknown, and incomplete data.
  Test requests use a fake key.
  Nine trail checks include six real PostgreSQL tests in isolated temporary schemas; make test sets
  TEST_DATABASE_URL. Without that environment variable, those six database tests are skipped.
  Starlette currently emits an HTTPX deprecation warning; this does not fail the suite.
- The rebuild frontend production build passes. Accepted and invalid trip POSTs were checked
  through the live Vite proxy, and both greeting endpoints still work. Pat also confirmed the
  browser checks pass for the route summary, including the hiking duration; the newly styled
  planner/results await his browser review.
  Real driving and hiking requests through Vite now pass with the configured backend key:
  Montrose to Ridgway returned about 43.8 km and 38 driving minutes; the Riverway segment returned
  about 3.1 km and elevation at every point. A live hiking POST now returns about 1.9 miles and
  37 hiking minutes, and the recorded route gives the same approximate duration.
  Both live examples now return four checkpoints at departure, minute 15, minute 30, and arrival;
  UTC ETAs and exact endpoint positions were checked through Vite.
  The live hiking request now returns available weather at all four checkpoints, with three
  readings each. Weather component render checks cover conversions, zeros, partial, and missing
  data; the styled weather cards await Pat's browser review. A live rated hiking request returned
  Clear at all four checkpoints with complete data and a consistent trip summary. Render checks
  cover selected readings, expandable details, visibility units, partial flags, and Unknown.
  The trip path is `/api/trips/plan` without a version prefix.
  Unmatched frontend paths can return HTML with HTTP
  200 through Vite's SPA fallback; the Content-Type guard rejects that response before JSON parsing.
- Docker build and startup were verified; the running rebuild API container has been refreshed
  with the trip endpoint and new dependencies. Vite remains running locally.
- Root `NOTES.md` records current work. The earlier journal remains in `reference/NOTES.md`.
- Pat suggested clickable alternative routes as a possible later improvement, motivated by a
  previous unexpected Montrose route. This is deferred; do not implement it ahead of core planning.
  Alternatives may not include the intended path, so investigate the original route issue first.
- Git history and the shared `.gitignore` remain at the repository root. Pat stages and commits.

## Using the reference app

From this repository root, run `cd reference`, then follow
[reference/CLAUDE.md](reference/CLAUDE.md#run-and-test). Its Docker, Make, and frontend commands
run from that directory or its `frontend/` subdirectory as documented.

The Compose project name is explicitly `soft-eng`, the original directory's default name, so the
move preserves the default database volume name. Existing Compose project-name overrides still
take precedence. Docker was unavailable in this WSL session during the move, so container startup
and access to the existing database have not been verified.

The reference frontend's 35 tests, lint, and TypeScript/production build pass from the new location.
Lint retains the existing TrailCatalog set-state-in-effect warning. Application source and tests
were moved without content changes.
