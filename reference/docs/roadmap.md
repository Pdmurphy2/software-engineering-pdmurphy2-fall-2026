# Roadmap

**Related:** [User Stories](user-stories.md) · [Requirements](requirements.md)

Driving is delivered end to end first. Hiking is layered on once the shared pipeline is proven.

**This is the original 15-week full-semester plan**, written before the actual build pivoted to a
one-week solo slice (`AGENTS.md`'s Scope discipline) plus later same-semester next-phase work (auth,
trail catalog — see `docs/decisions.md` ADR-021 and on). It's kept here as planning context, the same
way `docs/design.md` keeps the full-scope architecture even though only part of it is built — not
because it's still an accurate week-by-week schedule. **For what's actually built right now, see
`CLAUDE.md`'s Current build summary and `docs/build-history.md`** — the live snapshot and chunk record,
updated in the same pass as each piece of real work; the Status Log below is a planning-time
artifact and is not kept current.

---

## Milestones (15-week semester)

| Weeks | Milestone | Deliverables | Stories |
|---|---|---|---|
| 1–2 | **M0 Planning and Spike** | Specification docs, feasibility spike results, repo skeleton, CI, Docker Compose | — |
| 3–4 | **M1 Driving Route** | ORS adapter, ProviderGuard, driving time model, checkpoint generator, basic planner form and map | US-1–4, US-6–8, US-16, US-48, US-49 |
| 5–6 | **M2 Weather Along Route** | Open-Meteo adapter, forecast cache, window evaluator, severity rules, timeline and summary | US-17–20, US-26, US-27, US-47, US-50 |
| 7 | **M3 Alerts and Fallback** | NWS alert sync and matching, NWS hourly fallback, severity-colored map | US-21, US-23, US-25, US-46 |
| 8 | **Midterm demo** | Working driving planner with weather and alerts | — |
| 9–10 | **M4 Hiking Mode** | Tobler model, pace and rest options, elevation profile, hiking thresholds | US-10–13, US-22, US-28 |
| 11 | **M5 Hiking Extras** | GPX upload, out-and-back, waypoints | US-5, US-14, US-15 |
| 12–13 | **M6 Accounts and Notifications** | Auth, preferences, saved trips, re-check job, email notifications, sharing, refresh | US-29–40, US-51 |
| 14 | **M7 Administration** | Provider dashboard, job history, severity rule editor, user management | US-41–44 |
| 15 | **M8 Release** | E2E tests, performance and accessibility checks, deployment, final docs, demo | — |

**Could-have stories** (US-9, US-24, US-45) are pulled in only if a milestone finishes early.

---

## Cut Line

If the schedule slips, cut in this order:

1. Could-have stories (US-9, US-24, US-45)
2. Sharing and units toggle (US-30, US-31)
3. GPX upload and out-and-back (US-14, US-15)
4. Admin rule editor and user management (US-43, US-44)
5. Hiking mode entirely (E3, US-22, US-28)

**Minimum complete product:** driving trips with 15-minute checkpoints, worst-in-window weather, NWS alerts, fallback handling, accounts, saved trips, and notifications.

---

## Risks

| Risk | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|
| Provider quotas exceeded during demos or testing | Medium | High | Caching, recorded fixtures for tests, quota guard, demo with pre-warmed cache | Backend |
| Provider outage or API change | Medium | High | Adapters, fallback forecast, weekly contract tests | Backend |
| 15-minute data horizon shorter than expected | Medium | Medium | Data quality labels; default demos to trips within 48 hours | Backend |
| Hiking ETAs inaccurate | High | Medium | Tobler model, pace factor, clear labeling, spike comparison with published times | Backend |
| OSM trail gaps | Medium | Medium | GPX upload | Backend |
| Plan latency above 5 s | Medium | Medium | Batched forecast calls, caching, spatial indexes | Backend |
| Severity thresholds unconvincing | Medium | Low | Admin-editable rules; document tuning in ADRs | Team |
| Time zone and DST bugs | Medium | Medium | UTC everywhere internally; property tests around DST dates | Full stack |
| Scope creep | High | High | MoSCoW priorities, cut line, deferred epic | Team |
| Hosting cost or worker limits | Low | Medium | Free/student tiers; worker is a single lightweight process | DevOps |

---

## Status Log

Log from the original planning-time milestone schedule above — **not maintained after the pivot to a
one-week slice**; see `CLAUDE.md`'s Current build summary and `docs/build-history.md` for real
progress instead of adding entries here.

| Date | Milestone | Status | Notes |
|---|---|---|---|
| 2026-09-15 | M0 | In progress | Specification complete; spike not started |
