# Fixtures

Real recorded API responses, not hand-built JSON — so tests assert against the actual shape a
provider returns, not our guess at it. Never call live APIs in tests (see `CONTRIBUTING.md`); these
are what stand in instead.

| File | Recorded | From |
|---|---|---|
| `ors_hiking_route.json` | 2026-09-19 | ORS `foot-hiking` + `elevation=true`, Montrose Riverway Trail segment (see `docs/decisions.md` ADR-010) |
| `ors_driving_route.json` | 2026-09-19 | ORS `driving-car`, Montrose → Ridgway, CO |
| `ors_route_not_found.json` | 2026-09-19 | ORS's real 404 body from the Blue Lakes spike's guessed destination missing the trail network (ADR-012) |

If ORS changes its response shape, these will drift from reality without warning — that's what the
contract-test line in `docs/design.md` §12 is for eventually; not built this week (stretch/cut list).
