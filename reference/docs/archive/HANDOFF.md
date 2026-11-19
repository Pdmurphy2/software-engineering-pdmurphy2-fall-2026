# Project Handoff

> **Archived planning handoff** (moved to `docs/archive/` on 2026-09-30). Start with [CLAUDE.md](../../CLAUDE.md) for what runs today and how to
> start it, then [REPO_STRUCTURE.md](../../REPO_STRUCTURE.md) to trace the code. This file records the
> original project pitch and planning assumptions. Some services and components in sections 1–4
> were never built; sections 5–11 are historical and should not be used for current status, paths,
> or next steps. The solo working agreement is in [AGENTS.md](../../../AGENTS.md).

_Last updated: 2026-09-15 · Phase: Planning complete, feasibility spike next_

---

## 1. The Project in 60 Seconds

**What:** A web app that forecasts weather along a trip, based on where the traveler will be and when.

**How:** The user enters start, destination, departure time, and mode. We get a route, estimate travel time along it, drop a checkpoint every 15 minutes of travel, fetch 15-minute forecasts, and report the **worst weather from 15 minutes before to 15 minutes after** each arrival, along with official NWS alerts.

**Modes:** Driving is primary. Hiking is secondary and uses our own slope-based pace calculation instead of an API's hiking time.

**The hard part:** Getting reliable data we can query, handling failures, and being honest when data is missing or uncertain.

---

## 2. Background: How We Got Here

1. We first planned a Colorado outdoor conditions dashboard (rivers, snowpack, trails).
2. Our instructor redirected us toward a route-based weather planner with the ±15-minute worst-case window.
3. The instructor was confident in driving time estimates but not in API-provided hiking times, so driving became primary and hiking uses our own calculation.
4. The instructor identified securing reliable, queryable data as the main challenge, which shaped the provider, caching, and fallback design.

Decisions and their reasoning are recorded in [`docs/decisions.md`](../decisions.md).

---

## 3. Key Concepts

| Concept | Short explanation | Details |
|---|---|---|
| Checkpoint | A point on the route with an ETA, placed every 15 minutes of travel | [Design §4.3](../design.md#43-checkpoint-generation) |
| Weather window | Forecast slots at ETA − 15, ETA, ETA + 15 (after rounding ETA) | [Design §4.5](../design.md#45-weather-window-evaluation) |
| Severity | 0 Clear → 4 Dangerous, or Unknown | [Design §5](../design.md#5-severity-model) |
| Data quality | Native 15-min / interpolated / hourly fallback / unavailable | [Design §4.4](../design.md#44-forecast-retrieval-and-caching) |
| Tobler's function | Hiking speed from slope: `6·exp(−3.5·|slope+0.05|)` km/h | [Design §4.2](../design.md#42-hiking-travel-time-toblers-hiking-function) |
| Forecast cell | ~2 km grid square; nearby checkpoints share one cached forecast | [Design §4.4](../design.md#44-forecast-retrieval-and-caching) |
| ProviderGuard | Wrapper for every external call: retries, usage tracking, quota protection | [Design §2](../design.md#2-backend-module-structure) |

**Golden rule:** missing data is **Unknown**, never **Clear**.

---

## 4. External Services

| Service | Role | Needs |
|---|---|---|
| openrouteservice | Routes, drive times, elevation, geocoding | Free API key (sign up on their site) |
| Open-Meteo | 15-minute forecasts | Nothing; non-commercial use only; attribution |
| NWS API | Alerts and backup hourly forecasts | A descriptive `User-Agent` with a contact email |

Limits, endpoints, and failure handling: [`docs/data-sources.md`](../data-sources.md).

**Don't burn quotas in tests.** Use recorded fixtures in `backend/tests/fixtures/`. Only contract tests call live APIs.

---

## 5. Current Status

| Area | Status |
|---|---|
| Requirements, stories, design, ADRs | ✅ Done (Version 1 draft) |
| Feasibility spike | ⏳ Not started |
| Repo skeleton, Docker Compose, CI | ⏳ Not started |
| Backend | ⏳ Not started |
| Frontend | ⏳ Not started |
| Deployment | ⏳ Not started |

---

## 6. Next Steps (in order)

1. **Get an openrouteservice API key** and add it to your local `.env`.
2. **Run the feasibility spike** using the checklist in [`docs/data-sources.md` §5](../data-sources.md#5-original-feasibility-spike-checklist-historical). Save any exploratory scripts in `spikes/` and record findings as new ADRs.
3. **Resolve pending decisions** listed at the bottom of [`docs/decisions.md`](../decisions.md).
4. **Create the repo skeleton:** FastAPI app, React app, `docker-compose.yml`, Alembic migrations, GitHub Actions CI.
5. **Create issues** for M1 stories from [`docs/roadmap.md`](../roadmap.md), using the story IDs in titles (e.g., `US-7: Driving route and travel time`).
6. **Start M1:** ORS adapter → ProviderGuard → driving time model → checkpoint generator, each with unit tests.

---

## 7. Where Things Live

```
route-weather-planner/
├── README.md             Project overview and doc map
├── HANDOFF.md            This file
├── CONTRIBUTING.md       Workflow and definition of done
├── .env.example          Environment variable template
├── docs/
│   ├── requirements.md   What the system must do
│   ├── user-stories.md   Stories and acceptance criteria
│   ├── design.md         How it works
│   ├── data-sources.md   External APIs and the spike checklist
│   ├── decisions.md      ADRs
│   └── roadmap.md        Milestones, cut line, risks, status log
├── backend/              FastAPI app (see backend/README.md)
├── frontend/             React app (see frontend/README.md)
├── spikes/               Throwaway exploration scripts (create during spike)
└── .github/workflows/    CI
```

---

## 8. Where to Change What

| If you need to... | Look in |
|---|---|
| Add or change a data provider | `backend/app/providers/` + `docs/data-sources.md` |
| Change how drive or hike times are calculated | `backend/app/planning/travel_time/` |
| Change checkpoint spacing logic | `backend/app/planning/checkpoints.py` |
| Change what counts as "worst" | `backend/app/weather/window.py` |
| Change severity thresholds | Admin UI (runtime) or `backend/app/weather/default_rules.py` (seed data) |
| Add an API endpoint | `backend/app/api/` + update `docs/design.md §7` |
| Change the database | New Alembic migration + update `docs/design.md §6` |
| Add a background job | `backend/app/jobs/` + update `docs/design.md §8` |
| Add a page | `frontend/src/pages/` + update `docs/design.md §9` |

---

## 9. Open Questions

| Question | Who decides | Notes |
|---|---|---|
| How many coordinates can one Open-Meteo request include? | Spike | Affects NFR-3 |
| Can we detect the true end of native 15-minute data? | Spike | Affects data quality labels |
| Is the lightning potential variable useful, and at what threshold? | Spike + team | Severity rule |
| Which map tile provider and email provider? | Team | Free tiers; record terms |
| Should demo routes stay in Colorado only? | Instructor | Coverage is continental U.S. by design |
| Are system stories acceptable in grading? | Instructor | Kept in a separate epic (E9) |
| Team roles and ownership | Team | Fill in the table below |

---

## 10. Team and Contacts

| Name | Role | Areas | Contact |
|---|---|---|---|
| _TBD_ | Project lead | Planning, docs | |
| _TBD_ | Backend | Providers, planning engine | |
| _TBD_ | Frontend | UI, map, timeline | |
| _TBD_ | DevOps / QA | CI, deployment, tests | |

**Instructor:** _TBD_

---

## 11. Original maintenance note (superseded)

At planning time, this handoff was meant to track milestone status and next steps. Those now live in
[CLAUDE.md](../../CLAUDE.md); the implemented file map lives in [REPO_STRUCTURE.md](../../REPO_STRUCTURE.md).
