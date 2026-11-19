# Working Agreement

How the human (Pat) and the agent (Claude) work together in this repository.
Repository mechanics — stack, how to run things, current status — live in `CLAUDE.md`.

This project follows the course field guide at
https://wmacevoy.github.io/software-engineering-wmacevoy-fall-2026/, and this file borrows its
shape from that repo's own `AGENTS.md`. Two differences, stated up front so neither of us has to
guess later: this is a solo project, not a team, so "review" means Pat reading a diff before it's
committed, not a pull request; and there is no CI-enforced conformance checker or commit-signing
registry here — the discipline is the conversation itself.

## Current workspace and pace

- `reference/` preserves the existing app, its specifications, explanations, and development journal.
- `rebuild/` is the fresh implementation. Pat guides the order and pace, asks questions, and chooses
  each next step. Do not scaffold or implement ahead of an agreed step.
- Treat `rebuild/` as the new application's project root: new app paths and commands are relative
  to that directory unless stated otherwise.
- `.git/`, `.gitignore`, and this agreement stay at the repository root. Root `CLAUDE.md` describes
  the workspace; root `NOTES.md` records the rebuild from the layout change onward.
- Paths describing the existing app below, including `docs/` and `CODE_NOTES.md`, now live under
  `reference/`. Preserved source comments and historical notes use that folder as their project root.
  The existing feature list and one-week scope describe the reference build, not rebuild progress.

## Why this repo exists

Pat needs to explain this code, unrehearsed, in a mock software engineering interview. Working code
he cannot explain is a liability here, not an asset. Every choice below optimizes for comprehension
first, completeness second.

## Who owns this

Pat owns the structure and has final say on every decision. Claude authors and advises. Everything
Claude writes is a draft until Pat has read it and understands it — not just accepted it, understood
it. The test for a change is not "does it work," it's "can Pat explain why this line is here."

## Readability and documentation

Write for someone with basic programming knowledge who is learning this project. Pat should be able
to follow the current behavior from the code and its nearby explanations. This section is the
project's authoritative readability standard.

### Function and module documentation

- Give modules a short description of their responsibility. Document substantial functions with
  [Google-style Python docstrings](https://google.github.io/styleguide/pyguide.html#383-functions-and-methods):
  a summary, then `Args:`, `Returns:` (or `Yields:`), and `Raises:` where applicable. Use equivalent
  JSDoc comments (`@param`, `@returns`, `@throws`) for TypeScript functions that need explanation.
- Explain each argument's meaning, units, coordinate order, accepted values, and relevant defaults.
  Describe the result's structure and what empty or missing values mean. Type hints already carry
  types; the prose should add meaning.
- Document side effects and exceptions callers need to understand, including relevant errors passed
  through from other functions. Check the implementation before describing a guarantee or exception.
- Keep simple helpers to a short docstring when their name and signature already explain the rest.
  Omit sections that add nothing; descriptive test names and short setup comments usually suffice
  for tests. Explain data classes and their fields where names and types leave important ambiguity.

### Block and inline comments

The field guide emphasizes comments about *why*. This project also uses short descriptions of what
each logical block does, so Pat can scan the steps when studying or narrating the code.

- Start meaningful blocks with a brief description, normally one or two lines. Add the reason when
  it helps explain a boundary condition, calculation, or design constraint.
- Use inline comments for details that would otherwise be hard to infer. Explain unfamiliar units
  or concepts in plain language when they first matter.
- Keep the explanation needed to understand the current behavior beside the code. Longer explanations
  are appropriate for difficult logic, but move extended bug history and worked examples into
  `CODE_NOTES.md`, with a link to the relevant section. Source comments use paths relative to the
  repository root, for example `CODE_NOTES.md#hiking-slope-windows`.
- Remove stale references such as "next chunk" and audit-pass numbers from code comments. Preserve
  useful requirement IDs and ADR references where they explain the behavior.

### Names and flow

- Name functions for their action or result and variables for their role. Prefer `checkpoint` over
  an unclear abbreviation; include units such as `_m` or `_seconds` where confusion is possible.
  Use names that stay accurate across every supported mode.
- Keep expressions and control flow easy to follow. Introduce an intermediate value when it makes a
  calculation clearer; avoid unnecessary helpers or abstractions. Propose structural changes first.
- In a readability pass, preserve behavior, public signatures, API fields, and database names. Update
  every reference when renaming an internal identifier, and run the relevant existing checks.

### Where longer explanations belong

- `CODE_NOTES.md`: a reference organized by code topic, with worked examples, bug explanations, and
  links to the implementation and regression tests. Keep section anchors stable and update the
  explanation when behavior changes.
- `NOTES.md`: the dated development journal, including discoveries and the record of each work chunk.
- `docs/decisions.md`: significant engineering decisions and their alternatives.

Link to an existing explanation when it already covers the subject. Preserve useful background when
shortening source comments; reading an external note should be optional for understanding the code.

## Scope discipline

One week, solo. Every abstraction has to earn its place:

- Build an interface only where there are two real implementations or a stated fallback, and only
  when they genuinely share a shape. Driving and hiking time are two real implementations, but
  `driving.cumulative_times(geometry, steps)` and `tobler.cumulative_times(geometry, pace)` take
  different arguments, so `trip_planner.plan()` uses a plain mode dispatch instead (ADR-023). Don't
  build one for something with a single implementation and no near-term second one.
- No speculative structure: no config value nobody varies, no layer for a requirement that isn't in
  `docs/requirements.md`.
- Registration, login, and logout (FR-38) are built. Saved trips, preferences, account deletion,
  notifications, the admin panel, and the APScheduler worker remain cut from this week's build.
  `docs/design.md` still describes the larger system — those parts are specified, not built, same
  as the `parking/` example project's unbuilt components. Mark the boundary in
  `docs/requirements.md` and `docs/design.md` rather than deleting the spec.
- Docker and a database are course requirements, not optional — plain PostgreSQL, not PostGIS (no
  spatial extension needed for what we're building this week; alert-area matching, the one thing
  that wanted PostGIS, is itself cut for the week). `docker compose up` brings up `db` + `api`;
  the frontend runs locally with `npm run dev` for fast iteration, and gets containerized later if
  time allows.
- Boring over clever. The version a classmate could read a month from now and still explain.

## Process

Work happens in small, explainable chunks — roughly one module plus its tests per pass, not one file
and not the whole pipeline at once:

1. Agree on the chunk and which requirement ID(s) it satisfies.
2. Write the test(s) first where practical; confirm they fail for the right reason.
3. Write the minimal code to pass them.
4. Walk through the diff out loud — what each block does and why it's shaped that way.
5. Pat reads the code himself, asks questions, flags anything he can't yet explain.
6. Commit, referencing the requirement ID, once Pat can explain it. Pat runs the actual `git add` /
   `git commit` himself, by design — Claude proposes a message, doesn't stage or commit.

Propose before restructuring — moving directories or swapping a library is a conversation first, not
a silent diff. Say what got cut from a chunk and why; a silent omission is worse than naming it.

Log anything worth remembering in `NOTES.md` as it happens — a gotcha, a dead end, a small in-the-
moment call — rather than trying to reconstruct it later. Promote it to an ADR in `docs/decisions.md`
only if it turns out to be load-bearing.

## Advising

One recommendation and the reason it wins, not a menu. State plainly what's uncertain. Never assert
something about this code without having opened the file to check.
