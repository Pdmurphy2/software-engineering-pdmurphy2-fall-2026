# Route Weather Planner frontend

This React and TypeScript app lets a user plan driving or hiking trips, inspect weather along the
route, and browse the trail catalog. It talks to the FastAPI server at `http://localhost:8000`.
The frontend runs locally with Vite; Docker Compose runs the database and API.

## Run locally

First start the database and API using [CLAUDE.md](../CLAUDE.md#run-and-test). Then, from the
repository root, run:

```sh
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173`. An openrouteservice API key is needed by the backend to plan routes;
see [.env.example](../.env.example).

## Read the code

[REPO_STRUCTURE.md](../REPO_STRUCTURE.md) is the file-by-file tour of the current app. Start with
[`src/App.tsx`](src/App.tsx) for the trip form and request state, then
[`src/api/planTrip.ts`](src/api/planTrip.ts) for the planning call. After the backend responds,
[`src/components/TripResults.tsx`](src/components/TripResults.tsx) displays the summary and timeline.

## Checks

Run these from `frontend/`:

```sh
npm test
npm run lint
npm run build
```
