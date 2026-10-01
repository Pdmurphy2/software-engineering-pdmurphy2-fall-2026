# Fixtures

Real recorded API responses, not hand-built JSON — so tests assert against the actual shape a
provider returns, not our guess at it. Never call live APIs in tests (see `CONTRIBUTING.md`); these
are what stand in instead.

| File | Recorded | From |
|---|---|---|
| `ors_hiking_route.json` | 2026-09-19 | ORS `foot-hiking` + `elevation=true`, Montrose Riverway Trail segment (see `docs/decisions.md` ADR-010) |
| `ors_driving_route.json` | 2026-09-19 | ORS `driving-car`, Montrose → Ridgway, CO |
| `ors_route_not_found.json` | 2026-09-19 | ORS's real 404 body from the Blue Lakes spike's guessed destination missing the trail network (ADR-012) |
| `ors_geocode_ouray.json` | 2026-09-21 | ORS geocoding search for "Ouray, CO" (chunk 11, see `NOTES.md`) |
| `ors_geocode_no_results.json` | 2026-09-21 | ORS geocoding search with no matches: a 200 with an empty `features` list, not a 404 (chunk 11) |
| `open_meteo_single.json` | Chunk 5a (series starts 2026-09-19) | Open-Meteo 15-minute forecast for one Montrose-area cell |
| `open_meteo_batch.json` | Chunk 5a (series starts 2026-09-19) | Open-Meteo batched request for two cells; both entries report the same coordinates, so results are matched by order (see `NOTES.md`, chunk 5a) |

If ORS changes its response shape, these will drift from reality without warning — that's what the
contract-test line in `docs/design.md` §12 is for eventually; not built this week (stretch/cut list).
