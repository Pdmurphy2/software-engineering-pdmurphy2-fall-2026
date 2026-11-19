# User Stories

**Related:** [Requirements](requirements.md) · [Design](design.md) · [Roadmap](roadmap.md)

Stories use the format *As a [role], I want [goal] so that [benefit].*
Priority uses MoSCoW (M/S/C/W). Points use a Fibonacci scale (1, 2, 3, 5, 8, 13).

---

## Epic Overview

| Epic | Name | Focus | Stories |
|---|---|---|---|
| E1 | Trip Input | Entering where, when, and how | US-1 – US-6 |
| E2 | Driving Routes | Primary mode | US-7 – US-9 |
| E3 | Hiking Routes | Secondary mode | US-10 – US-15 |
| E4 | Weather Along the Route | Core value | US-16 – US-24 |
| E5 | Results Presentation | Map, timeline, summary | US-25 – US-31 |
| E6 | Accounts and Saved Trips | Persistence | US-32 – US-36 |
| E7 | Forecast-Change Notifications | Proactive warnings | US-37 – US-40 |
| E8 | Administration | Operations | US-41 – US-45 |
| E9 | Data Integration | System stories | US-46 – US-51 |
| E10 | Future | Deferred | US-52 – US-54 |
| E11 | Trail Catalog | Browse, rate, and favorite real trails (built after the original V1 plan) | US-55 – US-61 |

---

## E1: Trip Input

| ID | Story | Pri | Pts | Req |
|---|---|---|---|---|
| US-1 | As a visitor, I want to search for my start and destination by name or address so that I can plan a trip quickly. | M | 3 | FR-1 |
| US-2 | As a visitor, I want to click the map to set my start and destination so that I can choose places without an address, like a trailhead. | M | 3 | FR-2 |
| US-3 | As a visitor, I want to choose driving or hiking so that travel times match how I'm traveling. | M | 1 | FR-3 |
| US-4 | As a visitor, I want to pick a departure date and time so that I can plan trips in advance. | M | 2 | FR-4 |
| US-5 | As a driver, I want to add stops along the way so that the route matches my actual trip. | S | 3 | FR-5 |
| US-6 | As a visitor, I want clear messages when my trip can't be planned so that I know what to change. | M | 2 | FR-6, FR-7 |

## E2: Driving Routes (Primary)

| ID | Story | Pri | Pts | Req |
|---|---|---|---|---|
| US-7 | As a driver, I want the app to find my driving route and travel time so that I know where I'll be and when. | M | 5 | FR-8, FR-9 |
| US-8 | As a driver, I want to see my estimated arrival time so that I can plan around it. | M | 1 | FR-9, FR-33 |
| US-9 | As a driver, I want to add how long I'll stop at each waypoint so that later ETAs account for breaks. | C | 3 | FR-16 |

## E3: Hiking Routes (Secondary)

| ID | Story | Pri | Pts | Req |
|---|---|---|---|---|
| US-10 | As a hiker, I want the app to find a walking route between my trailhead and destination so that I don't have to draw it myself. | M | 5 | FR-10 |
| US-11 | As a hiker, I want travel times that account for climbing and descending so that ETAs are realistic in the mountains. | M | 8 | FR-11 |
| US-12 | As a hiker, I want to choose my pace so that estimates match how fast I actually hike. | M | 2 | FR-12 |
| US-13 | As a hiker, I want to include rest time so that my afternoon ETAs aren't too optimistic. | S | 2 | FR-13 |
| US-14 | As a hiker, I want to upload a GPX track so that I can use the exact trail I plan to hike. | S | 5 | FR-14 |
| US-15 | As a hiker, I want an out-and-back option so that I can see conditions on my return trip too. | S | 3 | FR-15 |

## E4: Weather Along the Route (Core)

| ID | Story | Pri | Pts | Req |
|---|---|---|---|---|
| US-16 | As a traveler, I want the app to check the weather every 15 minutes along my route so that I know conditions throughout the trip. | M | 5 | FR-17, FR-18, FR-20 |
| US-17 | As a traveler, I want to see the worst conditions from 15 minutes before to 15 minutes after I reach each point so that a storm doesn't surprise me. | M | 5 | FR-21, FR-23 |
| US-18 | As a traveler, I want conditions described in plain language with a severity level so that I can understand risk at a glance. | M | 5 | FR-22 |
| US-19 | As a traveler, I want to know the single worst part of my trip so that I can decide whether to go. | M | 2 | FR-24 |
| US-20 | As a traveler, I want to know how reliable each forecast is so that I don't over-trust long-range data. | M | 3 | FR-25, FR-28 |
| US-21 | As a traveler, I want official weather alerts along my route so that I don't miss warnings. | M | 5 | FR-27 |
| US-22 | As a hiker, I want severity thresholds suited to hiking so that wind and lightning risks are flagged appropriately. | S | 3 | FR-29 |
| US-23 | As a traveler, I still want a forecast when the main weather source is down so that I can plan anyway. | S | 5 | FR-26 |
| US-24 | As a traveler, I want the app to suggest a better departure time so that I can avoid bad weather. | C | 8 | FR-30 |

## E5: Results Presentation

| ID | Story | Pri | Pts | Req |
|---|---|---|---|---|
| US-25 | As a traveler, I want to see my route on a map with checkpoints colored by severity so that I can spot trouble areas. | M | 5 | FR-31 |
| US-26 | As a traveler, I want a timeline of checkpoints with times and conditions so that I can read the trip in order. | M | 3 | FR-32 |
| US-27 | As a traveler, I want a trip summary so that I get the key facts first. | M | 2 | FR-33 |
| US-28 | As a hiker, I want an elevation profile with checkpoints marked so that I can see when I'll be on exposed high ground. | S | 3 | FR-34 |
| US-29 | As a traveler, I want to refresh the forecast so that I see the latest data before leaving. | M | 2 | FR-35 |
| US-30 | As a traveler, I want to share a trip link so that people I'm traveling with see the same plan. | S | 3 | FR-36 |
| US-31 | As a traveler, I want to switch between imperial and metric units so that numbers are familiar. | S | 2 | FR-37 |

## E6: Accounts and Saved Trips

| ID | Story | Pri | Pts | Req |
|---|---|---|---|---|
| US-32 | As a visitor, I want to create an account so that I can save trips. | M | 3 | FR-38 |
| US-33 | As a registered user, I want to log in and out securely so that my trips stay private. | M | 2 | FR-38 |
| US-34 | As a registered user, I want to save, rename, and delete trips so that I can manage upcoming plans. | M | 3 | FR-39 |
| US-35 | As a registered user, I want to set default mode, pace, and units so that I don't re-enter them each time. | S | 2 | FR-40 |
| US-36 | As a registered user, I want to delete my account so that my data is removed. | S | 2 | FR-41 |

## E7: Forecast-Change Notifications

| ID | Story | Pri | Pts | Req |
|---|---|---|---|---|
| US-37 | As a registered user, I want to be notified if the forecast for my saved trip gets worse so that I can change plans. | M | 8 | FR-42, FR-43, FR-44 |
| US-38 | As a registered user, I want to choose the severity level that triggers notifications so that I only get alerts I care about. | S | 2 | FR-43 |
| US-39 | As a registered user, I don't want repeated notifications for the same trip so that alerts stay meaningful. | S | 3 | FR-45 |
| US-40 | As a registered user, I want to turn notifications on or off per trip so that I control what I receive. | M | 2 | FR-46 |

## E8: Administration

| ID | Story | Pri | Pts | Req |
|---|---|---|---|---|
| US-41 | As an admin, I want to see each provider's health and quota usage so that I can prevent outages. | M | 5 | FR-47, FR-55 |
| US-42 | As an admin, I want to see background job history so that I can spot failures. | M | 3 | FR-48 |
| US-43 | As an admin, I want to edit severity rules so that warnings can be tuned without redeploying. | S | 5 | FR-49 |
| US-44 | As an admin, I want to manage user accounts so that I can handle abuse and support requests. | S | 3 | FR-50 |
| US-45 | As an admin, I want to adjust system settings so that limits can change without code changes. | C | 3 | FR-51 |

## E9: Data Integration (System Stories)

| ID | Story | Pri | Pts | Req |
|---|---|---|---|---|
| US-46 | As the system, I need to sync active NWS alerts every 5 minutes so that route alerts are current. | M | 5 | FR-52 |
| US-47 | As the system, I need to cache forecasts by location cell so that nearby checkpoints share requests and quotas last. | M | 5 | FR-53 |
| US-48 | As the system, I need to retry failed requests and record errors so that temporary outages are handled gracefully. | M | 3 | FR-54 |
| US-49 | As the system, I need to track provider usage and stop before quotas run out so that the app degrades predictably. | M | 3 | FR-55 |
| US-50 | As the system, I need to mark missing data as unavailable, never as clear, so that users aren't misled. | M | 2 | FR-56 |
| US-51 | As the system, I need to re-check saved trips hourly and clean up expired trips so that notifications are timely and storage stays small. | M | 5 | FR-42, FR-57 |

## E10: Future (Won't Have in Version 1)

| ID | Story | Pri | Req |
|---|---|---|---|
| US-52 | As a driver, I want road closures and conditions on my route so that I can avoid blocked roads. | W | FR-58 |
| US-53 | As a backpacker, I want to plan a multi-day route with camps so that I can see weather each day. | W | FR-59 |
| US-54 | As a traveler, I want to read and share trip reports so that I learn from others' recent experience. | W | FR-60 |

## E11: Trail Catalog (built extension)

Added after the original Version 1 plan per the professor's "make it more IMDb-like" instruction;
built in the current slice (FR-61–67). See ADR-021. Builds on E6 (Accounts)
rather than replacing E1's free-form trip input, which stays fully supported regardless.

| ID | Story | Pri | Pts | Req |
|---|---|---|---|---|
| US-55 | As a visitor, I want to search a catalog of real trails by name so that I can quickly find one to plan without knowing its exact coordinates. | M | 3 | FR-61 |
| US-56 | As a visitor, I want to see a trail's distance and elevation gain in the catalog so that I know what I'm getting into before planning it. | M | 2 | FR-62 |
| US-57 | As a visitor, I want selecting a trail from the catalog to pre-fill the trip planner so that I don't have to enter coordinates by hand. | M | 2 | FR-63 |
| US-58 | As a registered user, I want to rate a trail 1–5 stars so that my opinion is recorded and reflected in the trail's average. | M | 3 | FR-64, FR-65 |
| US-59 | As a registered user, I want to favorite a trail so that I can quickly find it again later. | M | 2 | FR-66 |
| US-60 | As a registered user, I want to unfavorite a trail so that my list stays relevant. | M | 1 | FR-66 |
| US-61 | As a registered user, I want to see my list of favorited trails so that I can revisit them. | S | 2 | FR-67 |

---

## Acceptance Criteria

Written in Given/When/Then form. Each criterion should map to at least one automated test.

### US-7: Driving route and travel time
```gherkin
Given a valid origin and destination within coverage
When the user plans a driving trip
Then the response includes the route geometry, total distance, total duration, and arrival time
And exactly one routing request is made to the routing provider

Given the routing provider returns an error after all retries
When the user plans a driving trip
Then the user sees "We couldn't calculate a route right now. Please try again shortly."
And no partial weather results are shown
```

### US-11: Slope-aware hiking time
```gherkin
Given a hiking route with elevation data
When travel time is calculated at average pace with no rest
Then each segment's speed follows Tobler's hiking function
And a 1 km flat segment takes between 11 and 13 minutes
And a 1 km segment climbing 200 m takes longer than a 1 km flat segment

Given a hiking route without elevation data
When travel time is calculated
Then the system treats the route as flat
And shows the message "Elevation unavailable; times assume flat terrain"
```

### US-16: Checkpoints every 15 minutes
```gherkin
Given a driving trip with a total duration of 62 minutes
When checkpoints are generated with the default interval
Then checkpoints exist at 0, 15, 30, 45, and 60 minutes, plus the destination at 62 minutes
And each checkpoint's location lies on the route
And checkpoint ETAs strictly increase
```

### US-17: Worst conditions in the ±15-minute window
```gherkin
Given a checkpoint with ETA 14:07
And forecast slots of 13:45 Clear, 14:00 Clear, 14:15 Thunderstorm, 14:30 Clear
When the weather window is evaluated
Then the ETA is rounded to the 14:00 slot
And the window contains slots 13:45, 14:00, and 14:15
And the checkpoint reports "Thunderstorm", severity 4 (Dangerous), at 14:15

Given two window slots have the same severity
When the worst slot is chosen
Then the slot with the greater precipitation is chosen
And if precipitation is equal, the slot with the stronger wind gust is chosen
```

### US-20: Data quality labels
```gherkin
Given a checkpoint ETA 6 hours from now and native 15-minute data is returned
Then the checkpoint is labeled "15-minute forecast"

Given a checkpoint ETA 4 days from now
Then the checkpoint is labeled "Interpolated from hourly forecast"

Given the primary forecast provider failed and NWS hourly data was used
Then the checkpoint is labeled "Hourly forecast (backup source)"

Given no forecast data is available for a checkpoint
Then the checkpoint is labeled "Forecast unavailable"
And its severity is shown as "Unknown", not "Clear"
And the trip summary states that some checkpoints lack data
```

### US-21: Official alerts on the route
```gherkin
Given an active NWS Severe Thunderstorm Warning whose area contains a checkpoint
And the checkpoint's ETA falls between the alert's effective and expiration times
When the trip is planned
Then the checkpoint shows the warning's event name and expiration time
And the checkpoint severity is at least 4 (Dangerous)

Given an alert that expires before the checkpoint's ETA
Then the alert is not attached to that checkpoint
```

### US-37: Forecast-change notification
```gherkin
Given a saved trip departing in 20 hours with notifications on and threshold Moderate
And the stored worst severity at checkpoint 3 is 1 (Light)
When the hourly re-check finds severity 3 (Severe) at checkpoint 3
Then the user receives one email and one in-app notification
And the message names the checkpoint time, location, and new condition

Given a notification was sent for this trip 1 hour ago
When the next re-check finds a further increase to severity 3 elsewhere
Then no notification is sent because of the 3-hour cooldown

Given a notification was sent 1 hour ago
When a re-check finds severity 4 (Dangerous)
Then a notification is sent despite the cooldown
```

### US-41: Provider health and quotas
```gherkin
Given an admin opens the provider dashboard
Then each provider shows status, last success, last error, requests today, and daily limit

Given routing usage reaches 95% of the daily quota
When a visitor plans a trip
Then the request is refused with HTTP 503 and a friendly "daily capacity reached" message
And the dashboard shows routing as "Quota protected"

Given a non-admin requests the dashboard
Then the API returns HTTP 403
```

### US-50: Missing data is never "clear"
```gherkin
Given a forecast response with null values for a checkpoint's window slots
When the window is evaluated
Then the result has severity "Unknown" and data quality "Forecast unavailable"
And the trip's worst severity is not lowered by that checkpoint
```

---

## Definition of Ready (for a story)
- Written in the standard format with a clear benefit.
- Acceptance criteria agreed.
- Estimated by the team.
- Dependencies identified.

## Definition of Done
See [CONTRIBUTING.md](../CONTRIBUTING.md#definition-of-done).
