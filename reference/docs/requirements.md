# Requirements Specification

**Project:** Route Weather Planner (working title)
**Related:** [User Stories](user-stories.md) · [Design](design.md) · [Data Sources](data-sources.md)

---

## 1. Introduction

### 1.1 Problem Statement
Weather forecasts are published for fixed places, but travelers move. A driver crossing a mountain pass or a hiker climbing toward a summit needs to know what conditions will be at each point *at the time they reach it*. Today that means manually estimating arrival times and checking forecasts for several locations, which is tedious and error-prone. Short-lived hazards such as afternoon thunderstorms are easy to miss when checking a single hourly forecast.

### 1.2 Solution Summary
A web application that takes a route, a departure time, and a travel mode, then:

1. Retrieves the route and estimates travel time along it.
2. Places a checkpoint every 15 minutes of travel.
3. Retrieves 15-minute-resolution forecasts for each checkpoint.
4. Evaluates the forecast from 15 minutes before to 15 minutes after each estimated arrival.
5. Reports the worst expected conditions at each checkpoint and for the trip overall, plus any official weather alerts along the route.

### 1.3 Goals
| ID | Goal |
|---|---|
| G-1 | Give travelers a clear, time-specific picture of weather along their route. |
| G-2 | Warn users of hazards near their arrival time rather than only at the forecast hour. |
| G-3 | Be transparent about data quality and estimation uncertainty. |
| G-4 | Demonstrate sound software engineering: modular design, reliable data handling, and thorough testing. |

### 1.4 Scope
**In scope (Version 1)**
- Driving routes (primary mode)
- Hiking routes with calculated travel times (secondary mode)
- Departures from now up to 7 days ahead
- Coverage: continental United States (matching HRRR and NWS coverage); demos use Colorado routes
- 15-minute checkpoints with worst-in-window weather
- Official NWS alerts intersecting the route
- User accounts, saved trips, and forecast-change notifications
- Administration and monitoring tools

**Out of scope (Version 1)**
- Turn-by-turn navigation or live GPS tracking
- Road condition and closure data
- Public transit, cycling, or aviation modes
- Multi-day trips and overnight stops
- Native mobile apps
- Locations outside the continental United States

**Future candidates:** departure-time optimizer, road conditions (e.g., state DOT feeds), multi-day hiking itineraries, community trip reports, chained multi-leg trips (drive to trailhead → hike out-and-back → drive home) — see ADR-013 for why this is deferred rather than built.

### 1.4a This week's build (V1 slice)

This full specification is the target for the course's larger arc. What's actually implemented in
the one-week solo build is a slice of it — same relationship as the `parking/` example project's
built-vs-specified components (see `AGENTS.md`). Everything below is still true as a requirement;
"cut" means not built yet, not abandoned.

**Built:** FR-1, FR-2, FR-3, FR-7, FR-8, FR-9, FR-10, FR-11, FR-12, FR-15 (out-and-back),
FR-17, FR-18, FR-20, FR-21, FR-22, FR-23, FR-24, FR-25, FR-28, FR-29, FR-31, FR-32, FR-33, FR-38
(register/login/logout — chunk 9a), FR-53, FR-54, FR-56, FR-61, FR-62, FR-63, FR-64, FR-65, FR-66,
FR-67 (trail catalog — chunk 13).

**Stretch — built only if the week allows, cut first if not:** FR-26 (NWS hourly fallback), FR-27
(NWS alerts), FR-34 (elevation profile), FR-35 (refresh), FR-55 (quota-stop at 95%).

**Cut, specified only for this build:** FR-5, FR-6 (full coverage validation — narrowed to graceful
"no route found" handling instead, see ADR-014), FR-13–14, FR-16 (rest time, GPX, stop durations),
FR-19, FR-30, FR-36, FR-37 (units toggle), FR-39–52 (saved trips, preferences, account deletion,
notifications, admin, NWS sync worker), FR-57.

**Built, partially — FR-4**: the user can pick any departure date/time and the system accepts and
plans against it (a naive value is assumed UTC, per chunk 14a). The "between now and 7 days ahead"
range itself is not enforced — no rejection of a departure in the past or too far out. Deliberately
not bolted on alongside the chunk 14a datetime fix: a literal wall-clock `now()` check would make
`test_trips_api.py`'s fixed-timestamp fixtures wall-clock-fragile, which needs `_plan_request`'s test
fixtures reworked to derive from a shared now-relative base first — a real fix, not a "smaller" one.
Flagged here explicitly (found via an external audit) rather than left silently inaccurate in the
Built list above.

Also cut, on the NFR side: **NFR-11** (rate limiting) — no anonymous/registered request throttling is
implemented; the plan endpoint accepts requests at whatever rate they arrive. Acceptable for a
single-user course-project demo with no public deployment; would need to be built before any real
deployment. Flagged here instead of left silently unmet, per an external audit's review of this file.

Mode: both driving and hiking are built this week — see ADR-015 in `docs/decisions.md` (supersedes
ADR-010's hiking-only call). The frontend can show a drive followed by a hike as one combined summary;
it requests the two plans separately and starts the hike at the drive's arrival time. A drive-home leg
is still unbuilt (ADR-013).
This reverses ADR-002's default; the reasoning for the reversal is in that ADR, not here.

### 1.5 Definitions
| Term | Meaning |
|---|---|
| Checkpoint | A point on the route where the traveler is expected to be at a specific time. |
| ETA | Estimated time of arrival at a checkpoint. |
| Weather window | The forecast slots from ETA − 15 min to ETA + 15 min. |
| Slot | A single 15-minute forecast time step. |
| Severity | A 0–4 score describing how hazardous conditions are (see Design §5). |
| HRRR | NOAA's High-Resolution Rapid Refresh model; source of native 15-minute forecasts. |
| Data quality | Label describing the forecast basis for a checkpoint: native 15-minute, interpolated, hourly fallback, or unavailable. |
| Pace factor | Multiplier applied to calculated hiking speed to reflect an individual hiker. |

### 1.6 Assumptions and Constraints
| ID | Assumption / Constraint |
|---|---|
| A-1 | The application depends on free third-party APIs with daily quotas (see Data Sources). |
| A-2 | Native 15-minute forecasts are available for roughly the next 48 hours; beyond that, values are interpolated from hourly data. |
| A-3 | Driving durations from the routing provider are sufficiently accurate for planning. |
| A-4 | Hiking durations from routing providers are not trusted; the system calculates them from distance and slope. |
| A-5 | OpenStreetMap trail coverage is adequate for common Colorado trails; users can upload a GPX track when it isn't. |
| A-6 | The project is non-commercial, which keeps it within the Open-Meteo free-use terms. |
| A-7 | The team has one academic semester (about 15 weeks). |

---

## 2. Stakeholders and Actors

| Actor | Description | Primary Goals |
|---|---|---|
| Visitor | Uses the app without an account | Plan a trip and see weather along it |
| Driver | Visitor or user planning a road trip (primary persona) | Avoid storms, snow, and high winds en route |
| Hiker | Visitor or user planning a trail outing (secondary persona) | Avoid being exposed during storms, especially lightning |
| Registered User | Has an account | Save trips, set defaults, receive forecast-change notifications |
| Administrator | Maintains the system | Monitor providers and quotas, tune severity rules, manage users |
| Scheduler (System) | Background worker | Sync alerts, re-check saved trips, clean up data |
| External Providers | openrouteservice, Open-Meteo, NWS | Supply routes, elevation, geocoding, forecasts, alerts |
| Course Instructor | Evaluator | Assess requirements, design, and delivered software |

---

## 3. Functional Requirements

Priority uses MoSCoW: **M** Must, **S** Should, **C** Could, **W** Won't (this release).

### 3.1 Trip Input
| ID | Requirement | Priority |
|---|---|---|
| FR-1 | The system shall allow the user to enter an origin and destination by searching for a place or address. | M |
| FR-2 | The system shall allow the user to set the origin and destination by clicking the map. | M |
| FR-3 | The system shall allow the user to choose a travel mode: driving or hiking. | M |
| FR-4 | The system shall allow the user to choose a departure date and time between now and 7 days ahead, defaulting to now. | M |
| FR-5 | The system shall allow up to 5 intermediate waypoints. | S |
| FR-6 | The system shall validate input and reject routes outside the supported coverage area with a clear message. | M |
| FR-7 | The system shall reject driving routes longer than 12 hours and hiking routes longer than 50 km, with a clear message. | M |

### 3.2 Routing and Travel Time
| ID | Requirement | Priority |
|---|---|---|
| FR-8 | The system shall retrieve a driving route including geometry, distance, and duration. | M |
| FR-9 | The system shall use the routing provider's durations to estimate driving ETAs along the route. | M |
| FR-10 | The system shall retrieve a hiking route including elevation for each route point. | M |
| FR-11 | The system shall calculate hiking travel time from distance and slope using Tobler's hiking function. | M |
| FR-12 | The system shall allow hikers to choose a pace (slow, average, fast) that adjusts calculated speed. | M |
| FR-13 | The system shall allow hikers to specify rest time per hour of hiking. | S |
| FR-14 | The system shall allow hikers to upload a GPX track to use instead of a generated route. | S |
| FR-15 | The system shall support an out-and-back option for hiking routes. | S |
| FR-16 | The system shall allow drivers to add stop durations at waypoints. | C |

### 3.3 Checkpoints
| ID | Requirement | Priority |
|---|---|---|
| FR-17 | The system shall place a checkpoint at the start, every 15 minutes of travel time, and at the destination. | M |
| FR-18 | The system shall record each checkpoint's location, ETA, cumulative distance, and elevation (when known). | M |
| FR-19 | The system shall allow administrators to change the checkpoint interval (5–60 minutes). | C |

### 3.4 Weather Along the Route
| ID | Requirement | Priority |
|---|---|---|
| FR-20 | The system shall retrieve 15-minute forecasts for each checkpoint. | M |
| FR-21 | The system shall evaluate the forecast slots at ETA − 15 minutes, ETA, and ETA + 15 minutes for each checkpoint. | M |
| FR-22 | The system shall assign a severity score to each slot using configurable rules. | M |
| FR-23 | The system shall report, for each checkpoint, the worst slot's condition, severity, time, temperature, precipitation, and wind gust. | M |
| FR-24 | The system shall report the worst severity for the whole trip and where and when it occurs. | M |
| FR-25 | The system shall label each checkpoint with its data quality (native 15-minute, interpolated, hourly fallback, unavailable). | M |
| FR-26 | The system shall use NWS hourly forecasts as a fallback when the primary forecast source fails. | S |
| FR-27 | The system shall display active NWS alerts that intersect any checkpoint's location at its ETA. | M |
| FR-28 | The system shall display the time the forecast was retrieved. | M |
| FR-29 | The system shall apply mode-specific severity thresholds (e.g., lower wind thresholds for hiking). | S |
| FR-30 | The system shall suggest alternative departure times with lower worst severity. | C |

### 3.5 Results Presentation
| ID | Requirement | Priority |
|---|---|---|
| FR-31 | The system shall show the route on a map with checkpoints colored by severity. | M |
| FR-32 | The system shall show a timeline listing each checkpoint's ETA and worst conditions. | M |
| FR-33 | The system shall show a trip summary with total distance, duration, arrival time, and worst conditions. | M |
| FR-34 | The system shall show an elevation profile for hiking routes. | S |
| FR-35 | The system shall allow the user to refresh a trip's forecast. | M |
| FR-36 | The system shall generate a shareable link for a planned trip, valid for 7 days. | S |
| FR-37 | The system shall display units in imperial by default, with a metric option. | S |

### 3.6 Accounts and Saved Trips
| ID | Requirement | Priority |
|---|---|---|
| FR-38 | The system shall allow users to register, log in, and log out. | M |
| FR-39 | The system shall allow registered users to save, rename, and delete trips. | M |
| FR-40 | The system shall allow registered users to set default preferences (mode, pace, units). | S |
| FR-41 | The system shall allow users to delete their account and all associated data. | S |

### 3.7 Forecast-Change Notifications
| ID | Requirement | Priority |
|---|---|---|
| FR-42 | The system shall re-check saved trips departing within 48 hours at least hourly. | M |
| FR-43 | The system shall notify the user when any checkpoint's worst severity increases and meets the user's threshold (default: Moderate). | M |
| FR-44 | The system shall deliver notifications by email and in an in-app list. | M |
| FR-45 | The system shall not send more than one notification per trip within a 3-hour cooldown unless severity reaches Dangerous. | S |
| FR-46 | The system shall allow users to turn notifications on or off per trip. | M |

### 3.8 Administration
| ID | Requirement | Priority |
|---|---|---|
| FR-47 | The system shall show administrators each provider's health, recent errors, and daily quota usage. | M |
| FR-48 | The system shall show background job status and history. | M |
| FR-49 | The system shall allow administrators to edit severity rules without redeploying. | S |
| FR-50 | The system shall allow administrators to view, disable, and delete user accounts. | S |
| FR-51 | The system shall allow administrators to edit system settings (checkpoint interval, horizons, limits). | C |

### 3.9 Data Integration (System)
| ID | Requirement | Priority |
|---|---|---|
| FR-52 | The system shall sync active NWS alerts at least every 5 minutes. | M |
| FR-53 | The system shall cache forecasts by location cell for up to 60 minutes. | M |
| FR-54 | The system shall retry failed provider requests with exponential backoff. | M |
| FR-55 | The system shall track provider usage and stop issuing new routing requests when 95% of the daily quota is used. | M |
| FR-56 | The system shall never treat missing forecast data as clear weather. | M |
| FR-57 | The system shall delete unsaved trips after 7 days. | S |

### 3.10 Deferred (Won't Have in Version 1)
| ID | Requirement | Priority |
|---|---|---|
| FR-58 | Road conditions and closures along driving routes. | W |
| FR-59 | Multi-day hiking itineraries with camps. | W |
| FR-60 | User-submitted trip reports. | W |

### 3.11 Trail Catalog (built extension)

Not part of the original Version 1 problem statement — added per the professor's "make it more
IMDb-like" instruction, scoped 2026-09-21 (see ADR-021). Builds on accounts (§3.6) rather than
replacing free-form trip planning (§3.1), which stays fully supported for any point, catalog or not.
Built 2026-09-21, chunk 13 — 5 real, ORS-verified trails seeded via migration `0004`.

| ID | Requirement | Priority |
|---|---|---|
| FR-61 | The system shall provide a catalog of named, real trails, searchable by name. | M |
| FR-62 | The system shall show each catalog trail's one-way distance and elevation gain. | M |
| FR-63 | The system shall let a user plan a trip using a catalog trail's trailhead and destination as the origin and destination. | M |
| FR-64 | The system shall allow a registered user to rate a trail 1–5 stars, replacing their own prior rating rather than adding a second one. | M |
| FR-65 | The system shall show each catalog trail's average rating and number of ratings. | M |
| FR-66 | The system shall allow a registered user to favorite and unfavorite a trail. | M |
| FR-67 | The system shall allow a registered user to view their list of favorited trails. | S |

---

## 4. Non-Functional Requirements

| ID | Category | Requirement |
|---|---|---|
| NFR-1 | Performance | A trip plan of up to 4 hours of driving returns in under 5 seconds at the 95th percentile when providers respond normally. |
| NFR-2 | Performance | Map and timeline render within 1 second of receiving plan data. |
| NFR-3 | Efficiency | A typical trip uses no more than 1 routing request and 5 forecast requests after caching. |
| NFR-4 | Reliability | Failure of one provider degrades results (with clear labels) rather than failing the whole request, except for routing, which is required. |
| NFR-5 | Reliability | The worker recovers from provider errors without crashing. |
| NFR-6 | Accuracy | Checkpoint ETAs are monotonically increasing, and checkpoint spacing matches the configured interval within ±1 minute. |
| NFR-7 | Transparency | Every forecast shown includes its data quality label and retrieval time. Every hiking ETA is labeled as an estimate. |
| NFR-8 | Security | Passwords are hashed with Argon2 or bcrypt. |
| NFR-9 | Security | Admin endpoints require the admin role. |
| NFR-10 | Security | Secrets are supplied through environment variables and never committed. |
| NFR-11 | Abuse protection | The plan endpoint is rate limited (anonymous: 10 plans/hour per IP; registered: 50 plans/day). |
| NFR-12 | Privacy | Only email and password are required to register. Unsaved trips expire after 7 days. |
| NFR-13 | Usability | The interface works on screens 375 px wide and larger. |
| NFR-14 | Accessibility | The interface meets WCAG 2.1 AA. Severity is shown with text and icons, not color alone. |
| NFR-15 | Compliance | The system follows each provider's terms, rate limits, and attribution requirements. |
| NFR-16 | Maintainability | Each provider is accessed only through its adapter module. Travel-time models are interchangeable behind a common interface. |
| NFR-17 | Testability | Planning and weather-evaluation logic has at least 85% unit test coverage; overall backend coverage is at least 70%. |
| NFR-18 | Time handling | All times are stored in UTC and displayed in the user's selected time zone. |
| NFR-19 | Portability | The full stack runs locally with a single `docker compose up`. |

---

## 5. Traceability Summary

Detailed story mappings are in [user-stories.md](user-stories.md). Design components are mapped in [design.md §13](design.md#13-traceability).

| Requirement group | Epic |
|---|---|
| FR-1 – FR-7 | E1 Trip Input |
| FR-8 – FR-9, FR-16 | E2 Driving Routes |
| FR-10 – FR-15 | E3 Hiking Routes |
| FR-17 – FR-30 | E4 Weather Along the Route |
| FR-31 – FR-37 | E5 Results Presentation |
| FR-38 – FR-41 | E6 Accounts and Saved Trips |
| FR-42 – FR-46 | E7 Forecast-Change Notifications |
| FR-47 – FR-51 | E8 Administration |
| FR-52 – FR-57 | E9 Data Integration |
| FR-58 – FR-60 | E10 Future |
| FR-61 – FR-67 | E11 Trail Catalog |
