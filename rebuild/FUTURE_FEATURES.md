# Future features for Route Weather Planner

The rebuild covers the full trip workflow for driving, hiking, and driving to a hike. It estimates
when a traveler will reach each checkpoint and shows the forecast around that time. I focused the
rebuild on a smaller set of features I could test and explain end to end. After graduation, I want to
expand how people find routes and bring back parts of the earlier app.

## Find trails across Colorado

The current catalog has five curated Colorado hikes. I'd like users to search for trails statewide,
highlight a matching trail on the map, and choose where they want to start and finish. A long trail
can have several access points, so choosing the endpoints is part of planning the hike. Colorado
Parks and Wildlife's statewide trail data is a starting point for mapping those choices.
[Colorado Parks and Wildlife trail dataset](https://geodata-cpw.hub.arcgis.com/datasets/CPW%3A%3Acpw-trails-shapefile-download/about)

## Choose among alternative routes

When the routing service returns multiple paths between the same endpoints, show the choices on the
map with their distance and estimated travel time. Once the traveler picks one, use that path to
calculate checkpoint ETAs and fetch the weather. This would let someone choose the route they intend
to travel and see where a forecast hazard falls along it.

## Bring back features from the reference app

| Feature | What I'd bring into the rebuild |
| --- | --- |
| Accounts | Registration, login, logout, and restoring the signed-in session. Keep trip planning available to guests. |
| Trail ratings and favorites | Let signed-in users rate trails and keep a favorites list. Show the average rating and rating count in the catalog. |
| Hiking options | Bring back slow, average, and fast pace settings and an out-and-back option that calculates ETAs and weather for the return leg. |
| Trip length limits | Restore the 12-hour driving and 50 km hiking limits so users get a clear message before the app requests weather for an oversized trip. |
| Forecast reliability | Reuse forecasts for nearby checkpoints for up to an hour and retry temporary provider failures. Label interpolated readings when the forecast data supports it. |
| Planner and results details | Add place suggestions as the user types, checkpoint elevation in the details, and a map view colored by severity. Let users inspect each leg of a combined trip and keep the completed drive available if planning the hike fails. |

The [reference build guide](../reference/CLAUDE.md#current-build) describes the earlier implementation.

## Practical follow-ups

- **Saved trips and forecast refresh.** Let a signed-in traveler reopen an upcoming trip and request
  updated weather for its route and departure. Show the retrieval time for the refreshed forecast.
- **Official weather alerts.** Surface National Weather Service watches and warnings that overlap a
  route checkpoint in place and time, with a link to the original alert.
- **Database migrations and browser checks.** Bring back versioned database migrations as accounts
  and saved trips add tables. Add automated checks for sign-in, choosing a trail, and following a
  completed trip from the map to its checkpoint cards.
