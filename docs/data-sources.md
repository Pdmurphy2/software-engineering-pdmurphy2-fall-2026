# Data Sources

**Related:** [Design](design.md) · [Decisions](decisions.md)

Securing reliable, queryable data is this project's central challenge. This document lists the
external sources in the full design, their limits, and failure handling. The running build connects
openrouteservice and Open-Meteo; the NWS integration described below remains planned.

> Limits and terms were checked in September 2026. Providers change them, so re-check the linked pages before relying on a number, and record any changes here.

---

## Summary

| Source | Used for | Auth | Free-tier limits | Criticality |
|---|---|---|---|---|
| openrouteservice | Routes, durations, elevation, geocoding | API key | Directions: 2,000/day, 40/min (default) | **Required** |
| Open-Meteo | 15-minute and hourly forecasts, elevation fill-in | None | < 10,000 calls/day, 5,000/hour, 600/min; non-commercial | Primary weather |
| NWS API | Active alerts, zone geometry, hourly fallback forecast | None (User-Agent required) | Not published; be polite and cache | Alerts + fallback |

---

## 1. openrouteservice (ORS)

**Website:** https://openrouteservice.org · **Docs:** https://giscience.github.io/openrouteservice/ · **Limits:** https://openrouteservice.org/restrictions/

**What we use**

| Endpoint | Purpose | Notes |
|---|---|---|
| Directions `driving-car` | Driving route, steps, durations | Primary mode |
| Directions `foot-hiking` | Hiking route geometry | Durations **not** used; we compute our own |
| Directions `elevation=true` | 3D coordinates for hiking | Needed for Tobler model |
| Geocoding (search) | Place and address search | Counts toward quota; debounce input |

**Limits that matter**
- Directions: 2,000 requests per day and 40 per minute by default; the daily window resets 24 hours after the first request, not at midnight.
- Hitting the daily limit returns HTTP 403; hitting the per-minute limit returns HTTP 429.
- Remaining quota is available in the `x-ratelimit-remaining` and `x-ratelimit-reset` response headers. `ProviderGuard` records these.
- Up to 50 waypoints per route (we allow 5).

**Attribution:** "© openrouteservice.org by HeiGIT | Map data © OpenStreetMap contributors"

**Failure handling:** Retry transient errors (timeouts, 5xx, 429) up to 3 times with backoff. On 403 or at 95% usage, stop issuing requests and return `QUOTA_PROTECTED`. There is no routing fallback in Version 1.

**Risk:** Hiking routes depend on OpenStreetMap trail coverage. Mitigation: GPX upload (FR-14).

---

## 2. Open-Meteo

**Website:** https://open-meteo.com · **Docs:** https://open-meteo.com/en/docs · **Terms:** https://open-meteo.com/en/terms

**What we use**

| Endpoint | Purpose |
|---|---|
| `/v1/forecast` with `minutely_15=` | 15-minute forecasts for checkpoint cells |
| `/v1/forecast` with `hourly=` | Longer-range data if needed |
| Elevation API | Fill in elevation for GPX tracks without it |

**Why this source:** In North America, 15-minute data comes from NOAA's HRRR model, which updates hourly and is designed for short-term forecasts, including the onset of storms. Outside supported regions, 15-minute values are interpolated from hourly output.

**Horizon:** High-resolution HRRR data covers roughly the next 2 days; longer forecasts rely on global models such as GFS. Our `NATIVE_15` label depends on this (see [Design §4.4](design.md#44-forecast-retrieval-and-caching)).

**Request parameters (planned)**
```
latitude=<lat1>,<lat2>,...&longitude=<lon1>,<lon2>,...
&minutely_15=weather_code,temperature_2m,precipitation,wind_speed_10m,wind_gusts_10m,visibility,lightning_potential
&timezone=GMT
&forecast_days=8
```
`forecast_days` is 8, not 7: Open-Meteo anchors this window to today's
midnight, not to the request's timestamp, so 7 falls short of a real 7 days
from *now* for any request made after midnight (confirmed against a live
response — see NOTES.md). 8 still doesn't fully close this: it covers a
*departure instant* up to 7 days out, but not necessarily that departure's
own trip duration (up to FR-7's 12h driving cap) plus the ±15 min window
past it — a fetch made after roughly 11:30 that day, paired with a
near-maximal-length trip departing 7 days later, can leave several hours
of the trip's tail outside coverage. Accepted rather than chased further;
see `open_meteo.py`'s `_FORECAST_DAYS` comment and NOTES.md for the full
reasoning and why NFR-4's graceful degradation covers it.

**Limits and terms**
- Free use requires fewer than 10,000 calls per day, 5,000 per hour, and 600 per minute, for non-commercial purposes only, under CC BY 4.0.
- Requests with more than 10 variables or more than 2 weeks of data for one location count as multiple calls. We request 7 variables and 8 days.
- The free API has no uptime guarantee, which is why we keep an NWS fallback.

**Attribution:** "Weather data by Open-Meteo.com" with a link, under CC BY 4.0.

**Failure handling:** Retry transient errors; if still failing, fall back to NWS hourly for affected cells; label results `HOURLY_FALLBACK`.

---

## 3. National Weather Service (NWS) API

**Base URL:** https://api.weather.gov · **Docs:** https://www.weather.gov/documentation/services-web-api · **Community:** https://weather-gov.github.io/api

**What we use**

| Endpoint | Purpose | Caching |
|---|---|---|
| `/alerts/active` | All active alerts (synced every 5 min) | Replaced each sync |
| `/zones/{type}/{zoneId}` | Geometry for alerts that only list zones | Long-lived (`nws_zones`) |
| `/points/{lat},{lon}` | Find forecast grid for a cell | Long-lived (`nws_points`) |
| `forecastHourly` URL from `/points` | Fallback hourly forecast | 60 min |

**Requirements**
- Send a `User-Agent` header identifying the app and a contact email, e.g. `RouteWeatherPlanner/0.1 (team-email@example.edu)`.
- Rate limits aren't published; cache aggressively and avoid bursts.
- Coverage is U.S. only.

**Failure handling:** If alert sync fails, keep the last successful set and mark it stale after 15 minutes. If the fallback forecast fails, label checkpoints `UNAVAILABLE`.

---

## 4. Sources Considered and Not Chosen (Version 1)

| Source | Reason not chosen |
|---|---|
| Commercial routing APIs (e.g., Google, Mapbox) | Billing setup and commercial terms; ORS meets our needs for free |
| Public OSRM demo server | Not intended for application traffic; self-hosting adds work |
| NWS hourly forecast as primary | Hourly resolution doesn't support the ±15-minute window |
| Commercial minute-level weather APIs | Paid tiers; Open-Meteo provides 15-minute data free for non-commercial use |
| COTREX (Colorado trails) | Useful for validation, but ORS already routes on OpenStreetMap trails |
| State DOT road condition feeds | Deferred (FR-58) |

---

## 5. Feasibility Spike Checklist

Complete during Weeks 1–2 and record results in [decisions.md](decisions.md).

- [ ] Obtain an ORS key; request a driving route between two Colorado cities and confirm steps, `way_points`, and durations.
- [ ] Request a `foot-hiking` route to a known Colorado summit with `elevation=true`; confirm 3D coordinates and plausible trail geometry.
- [ ] Compare our Tobler-based time for that hike against a published trail estimate.
- [ ] Call Open-Meteo with multiple coordinates in one request; record the practical batch size.
- [ ] Confirm which `minutely_15` variables are native vs. interpolated, including `lightning_potential` and `visibility`.
- [ ] Test requesting the HRRR model explicitly and check whether values beyond its horizon are null.
- [ ] Fetch `/alerts/active` and count alerts with null geometry; resolve one via its zone.
- [ ] Fetch `/points` and `forecastHourly` for one cell.
- [ ] Measure end-to-end latency for a 4-hour driving plan with an empty cache.
- [ ] Choose a map tile provider with a free tier and record its terms.

---

## 6. Environment Variables

| Variable | Purpose |
|---|---|
| `ORS_API_KEY` | openrouteservice key |
| `ORS_DAILY_LIMIT` | Quota used by `ProviderGuard` (default 2000) |
| `OPEN_METEO_BASE_URL` | Default `https://api.open-meteo.com` |
| `NWS_USER_AGENT` | Required identifying User-Agent |
| `MAP_TILE_URL` / `MAP_TILE_KEY` | Frontend tile provider |

See `.env.example` for the full list.
