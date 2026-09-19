# Notes

A running, informal log of discoveries, gotchas, and small in-the-moment choices — kept
contemporaneously, as they happen, rather than reconstructed later. This is not `docs/decisions.md`:

| | `docs/decisions.md` | `NOTES.md` (this file) |
|---|---|---|
| What goes here | Load-bearing engineering decisions, with alternatives considered | Everything else worth remembering |
| Format | ADR template, formal | Dated bullets, informal |
| Edited after the fact? | No — new ADR supersedes an old one | Yes, it's a journal |

If something here turns out to matter for *why the system is built the way it is*, it graduates to
an ADR. Most of it won't, and that's fine — it's here so it doesn't have to be re-discovered later,
and it doubles as raw material for interview prep (Pat can be asked "what surprised you during this
build," and the honest answer is probably in here).

---

## 2026-09-18

- Repo reorg: the six spec docs were flat at root but every cross-link in `README.md`/`HANDOFF.md`
  already pointed at `docs/...`. Moving them into `docs/` fixed every link with zero edits — the
  bug was already there, just latent because nobody had clicked through.
- `route-weather-planner.zip` turned out to be byte-identical (diffed, confirmed) to the docs already
  at root, just in the intended folder layout. Used it as the reference for where things should live,
  then deleted it — no information lost.
- Open-Meteo spike: no key needed, hit `minutely_15` directly for a Colorado coordinate. Caught a
  real 0.1mm precipitation blip at one 15-minute slot with dry/clear readings immediately before and
  after — the exact scenario this whole project exists to catch. Also found no null values out to 7
  days, which broke the original plan to detect the native-vs-interpolated horizon via nulls (see
  ADR-009).

## 2026-09-19

- Pat's `.env` had `ors_key = <value>` — lowercase, spaces around `=`. Breaks plain `bash source`
  (which parses it as a command invocation, not an assignment) even though some parsers tolerate the
  spaces. Normalized to `ORS_API_KEY=<value>` in place; never printed the actual key value anywhere,
  just checked variable names with `cut -d'=' -f1 .env`.
- ORS's geocoder (Pelias/whosonfirst) doesn't index trail or park names — "Montrose Riverway Trail
  North Trailhead" and "Blue Lakes Trailhead" both fell back to city/street matches instead of a real
  POI hit. Addresses work fine. This is exactly why FR-2 (set point by clicking the map) is worth
  keeping in this week's build — it's the real fallback for "the geocoder doesn't know this place."
- Discovered ORS's `round_trip` directions option (start point + target loop distance, no destination
  coordinate required) after a guessed destination coordinate for Blue Lakes Trail missed the
  routable network by more than 350m. Straight-line distance/bearing guesses don't reliably land on
  winding mountain trails — `round_trip` sidesteps needing a real endpoint at all. Worth remembering
  for any future "I know roughly where, not exactly where" routing need.
- Open-Meteo returns metric by default (`wind_gusts_10m` came back in km/h in the raw response) but
  `docs/design.md` §5.2's severity thresholds are all written in mph/°F/inches. Not a new decision —
  the design already says convert once at the boundary, keep everything internal in SI — just an
  easy trap to fall into mid-chunk and mistake for a severity-logic bug when it's actually a units bug.
- Tried to clean up an old, unrelated `seismic-*`/`full-stack-*` Docker project on Pat's machine
  (three containers, one bound to port 5432 which would've collided with this project's `db` service
  anyway). The harness blocked the deletion even with Pat's go-ahead in chat — container removal
  needs Pat to run it himself or grant a standing permission rule, conversational consent isn't
  enough. Pat ran it himself; no lasting issue, just a thing to expect again for any future
  irreversible action.
- Scope correction: driving is required, not just hiking — the professor assigns an arbitrary
  Colorado trail live, and the realistic scenario includes the drive there. ADR-013 (hiking-only)
  superseded by ADR-015 (both modes). Good reminder that a scope call made from a guess about intent
  should get checked against the actual person before it hardens into three ADRs of reasoning.
- ADR-015's open question resolved: Pat wants the drive and the hike planned as two separate trips
  (not chained). The "one combined timeline summary" he also wants doesn't need a schema change —
  the drive's arrival becomes the hike's departure time, so both trips' checkpoints already line up
  chronologically; the frontend just concatenates two already-fetched trip results and takes the max
  severity. No `linked_trip_id` column, no new FR, no new ADR — this is display composition, not a
  data model question.
- No `pip` on this machine at all (not even `python3 -m pip`), and `python3 -m venv` fails too
  (needs `python3.12-venv`, needs sudo, no passwordless sudo here). Built and tested everything
  inside Docker instead of a local venv — works fine, just means the fast local-iteration loop isn't
  available unless Pat runs the apt install himself.
- `alembic` and `pytest` invoked as bare console-script commands don't add the working directory to
  Python's import path; `from app...` imports then fail with `ModuleNotFoundError`. `python -m alembic`
  / `python -m pytest` fixes it (the `-m` flag is what adds cwd to `sys.path`). Hit this for real on
  the first migration run — see `CLAUDE.md`'s Running It section, now corrected.
- Docker Desktop hung mid-session (buildx driver errors, then port-forwarding timeouts, then wouldn't
  start at all) and needed a Task Manager kill + relaunch, which triggered an auto-update that fixed
  it. Total detour: a while. Nothing about our code caused it or was lost — everything was already
  written and saved before Docker even entered the picture. Lesson for future sessions: if Docker
  starts throwing daemon-connection errors on a command that worked moments before, it's the
  environment, not the compose file — stop retrying the same command and check `docker info` /
  suggest a Desktop restart instead of iterating.
