# Contributing

These mechanics describe the reference app; run its commands from `reference/`. The shared working
agreement is [AGENTS.md](../AGENTS.md), and current rebuild guidance is in [../CLAUDE.md](../CLAUDE.md).

How changes get made in this repository. This is a solo project, not a team — see `../AGENTS.md` for
the human/AI working agreement specifically; this file is the mechanics that agreement produces.

---

## Workflow

No branches, no pull requests, no CI — `../AGENTS.md` states this up front as a deliberate choice for a
solo build, not an oversight. Work happens directly on `main`, in small, explainable chunks (roughly
one module plus its tests per pass). The actual step-by-step (agree on the chunk → write tests first
→ watch them fail → write the minimal code to pass → walk the diff out loud → Pat reads and can
explain it → commit) lives in `../AGENTS.md`'s Process section, not here.

Pat runs every `git add`/`git commit` himself, by design — Claude proposes a commit message, never
stages or commits.

## Commit Messages

Plain and descriptive, referencing the requirement ID or chunk where relevant:

```
Add auth: register/login/logout (FR-38)
Fix logout's CSRF cookie deletion to match the attributes it was set with
Seed the trail catalog with 5 real, Overpass-verified trails (FR-61-67)
```

No enforced format — clarity over convention, matching this project's priority on being explainable
over looking process-correct.

## Code Style

Follow the [readability and documentation standard in AGENTS.md](../AGENTS.md#readability-and-documentation)
for docstrings, block comments, names, and links to background explanations.

| Area | Tools |
|---|---|
| Python | No linter/formatter configured. Review readability using the standard linked above; validate behavior with pytest. |
| TypeScript | `oxlint` (`npm run lint`), `tsc -b` (type checking, part of `npm run build`), Vitest + React Testing Library (`npm test`) |
| SQL | Alembic migrations only; never edit the schema by hand |

## Testing Rules

- New logic needs a test, named after the requirement ID it satisfies where one exists (e.g.
  `test_fr38_...`, `test_fr61_...`) — greppable from test name back to the line in
  `docs/requirements.md` it proves.
- Watch it fail first, for the right reason, before making it pass (`../AGENTS.md`'s Process section).
- **Never call live external APIs in unit or integration tests.** Use recorded fixtures in
  `backend/tests/fixtures/` — real recorded responses, not hand-guessed shapes.
- Store all times in UTC in tests and code.
- Bug fixes include a test that fails without the fix.
- Readability changes use the existing tests to check that behavior is preserved. Run the relevant
  tests before and after the change; a failing test is required when fixing behavior, not when
  changing only documentation or internal names.
- Run the real suite before calling a chunk done — there's no CI to catch a skipped run:
  `docker compose run --rm api python -m pytest -v` (see `CLAUDE.md`'s Run and test section).
- Frontend changes: `npm run build` clean, `npm test` clean, and actually tried in a real browser. Vitest + React Testing Library
  (added in chunk 14i, see `NOTES.md`) covers component logic in jsdom: the async request-race
  regressions an external audit found four separate times, plus the account disclosure, results
  view, and catalog state. `MapView` has focused tests against a mocked Leaflet (camera fits and
  checkpoint marker events). None of this replaces a real-browser check: jsdom has no layout/CSS
  engine and can't render Leaflet, so visual correctness and real map interaction still need Pat's
  confirmation. Claude can't verify frontend behavior in a real browser by itself (no headless
  browser tool).

## Secrets

- Put keys in `.env` (git-ignored). Document a new variable's name (never its value) where it's
  introduced — see `CLAUDE.md`'s Secrets section.
- Never commit keys, tokens, or real user data. If a key is exposed, rotate it immediately.

## Documentation

Specifications and decisions live in `docs/`; working guidance and code notes also live at the
reference project root. Documentation is part of the definition of done. When you:

| Change | Update |
|---|---|
| Add or change a requirement | `docs/requirements.md` |
| Add or change a story or acceptance criteria | `docs/user-stories.md` |
| Change architecture, API, schema, jobs, or algorithms | `docs/design.md` |
| Change a provider or its limits | `docs/data-sources.md` |
| Make a significant, hard-to-reverse technical decision | A new ADR in `docs/decisions.md` |
| Preserve an extended code explanation or bug example | The relevant topic in `CODE_NOTES.md`, linked from the code |
| Finish a chunk of real work | `CLAUDE.md`'s Current build summary and `docs/build-history.md`, in the same pass |
| Hit a gotcha, dead end, or worth-remembering discovery | `NOTES.md`, as it happens |

`CLAUDE.md`'s Current build summary is the live snapshot; `docs/build-history.md` records each chunk.
Check those for what's actually built, not `docs/roadmap.md`'s Status Log (a planning-time artifact) or
`docs/archive/HANDOFF.md` (written for a hypothetical teammate joining, predates the solo pivot, not maintained).

## Definition of Done

A chunk is done when:

- [ ] It satisfies a real requirement ID from `docs/requirements.md` (or is a scoping/process task).
- [ ] For behavior changes, tests were watched failing first, then made to pass. For readability
      changes, existing tests passed before and after the edit.
- [ ] The real test suite passes: `docker compose run --rm api python -m pytest -v`.
- [ ] For frontend work: `npm run build` is clean, `npm test` is clean, and it's been confirmed in a
      real browser.
- [ ] Pat has read the diff and can explain why each part is there.
- [ ] `CLAUDE.md`'s Current build summary and `docs/build-history.md` are updated in the same pass.
- [ ] Relevant docs from the table above are updated.
- [ ] Error cases and missing/unknown data are handled per the design, not silently treated as a
      default value (design.md §5.1/FR-56's "never treat missing as clear" rule, applied generally).
