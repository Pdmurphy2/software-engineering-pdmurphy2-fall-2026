# Contributing

How our team works in this repository.

---

## Workflow

1. Pick an issue from the current milestone. Issues are named after stories, e.g. `US-17: Worst conditions in the ±15-minute window`.
2. Create a branch from `main`:
   - `feature/US-17-weather-window`
   - `fix/US-16-checkpoint-rounding`
   - `docs/update-design-api`
   - `spike/open-meteo-batching`
3. Commit in small, focused steps.
4. Open a pull request (PR) into `main` and request at least one reviewer.
5. Merge after approval and passing CI. Delete the branch.

`main` is protected: no direct pushes.

## Commit Messages

Use [Conventional Commits](https://www.conventionalcommits.org/):

```
feat(planning): add Tobler hiking time model (US-11)
fix(weather): treat null slots as unknown (US-50)
docs(design): document alert zone resolution
test(checkpoints): add property test for ETA ordering
chore(ci): cache pip dependencies
```

## Pull Requests

Every PR should include:

- **What** changed and **why**, with story IDs.
- **How to test** it.
- Screenshots for UI changes.
- Doc updates when behavior, APIs, data model, or decisions change.

Keep PRs under roughly 400 changed lines when possible.

## Code Style

| Area | Tools |
|---|---|
| Python | `ruff` (lint + format), `mypy` (types) |
| TypeScript | `eslint`, `prettier`, `tsc --noEmit` |
| SQL | Alembic migrations only; never edit the schema by hand |

## Testing Rules

- New logic needs unit tests. Planning and weather logic targets 85% coverage.
- **Never call live external APIs in unit or integration tests.** Use recorded fixtures in `backend/tests/fixtures/`.
- Store all times in UTC in tests and code.
- Bug fixes include a test that fails without the fix.

## Secrets

- Put keys in `.env` (git-ignored). Add new variables to `.env.example` with a placeholder and a comment.
- Never commit keys, tokens, or real user data. If a key is exposed, rotate it immediately.

## Documentation

Docs live in `docs/` and are part of the definition of done. When you:

| Change | Update |
|---|---|
| Add or change a requirement | `docs/requirements.md` |
| Add or change a story or acceptance criteria | `docs/user-stories.md` |
| Change architecture, API, schema, jobs, or algorithms | `docs/design.md` |
| Change a provider or its limits | `docs/data-sources.md` |
| Make a significant technical decision | New ADR in `docs/decisions.md` |
| Finish a milestone | `docs/roadmap.md` status log and `HANDOFF.md` |

## Definition of Done

A story is done when:

- [ ] Acceptance criteria are met.
- [ ] Code is reviewed and merged into `main`.
- [ ] Automated tests cover the acceptance criteria and pass in CI.
- [ ] Lint, format, and type checks pass.
- [ ] No live API calls in tests.
- [ ] Error cases and missing data are handled per the design.
- [ ] Relevant docs are updated.
- [ ] UI changes are usable on mobile widths and keyboard accessible.
