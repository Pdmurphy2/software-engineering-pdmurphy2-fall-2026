import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./App";
import { me } from "./api/auth";
import { planTrip } from "./api/planTrip";
import type { PlanResponse } from "./api/types";

// App.tsx's own race-invalidation logic (handleSubmit's generation
// counter) is what's under test here -- the child components below have
// their own network calls and, in MapView's case, real Leaflet/DOM work
// jsdom can't do meaningfully. Stubbing them out keeps this test focused
// on App.tsx's own state machine instead of fighting unrelated plumbing.
vi.mock("./components/AuthBar", () => ({ AuthBar: () => null }));
vi.mock("./components/TrailCatalog", () => ({ TrailCatalog: () => null }));
vi.mock("./components/MapView", () => ({ MapView: () => null }));
vi.mock("./api/auth", () => ({ me: vi.fn() }));
vi.mock("./api/planTrip", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./api/planTrip")>();
  return { ...actual, planTrip: vi.fn() };
});
// PlaceSearch itself is real (used twice, for origin/destination) and
// fires its debounce effect on mount with query="" -- geocode.ts's own
// `query.trim().length < 2` guard happens to skip the network call for an
// empty query, but relying on that by accident is fragile: CONTRIBUTING.md
// bans live API calls in tests outright, and a test that later types into
// either field would hit the real backend with nothing mocking it. Mocked
// explicitly instead of relying on the guard.
vi.mock("./api/geocode", () => ({ searchPlaces: vi.fn().mockResolvedValue([]) }));

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

const A_PLAN_RESPONSE: PlanResponse = {
  mode: "hiking",
  summary: {
    distance_m: 3000,
    duration_s: 2000,
    departure_at: "2026-09-21T14:00:00Z",
    arrival_at: "2026-09-21T14:33:20Z",
    worst_severity: 0,
    worst_checkpoint_seq: 0,
    unknown_checkpoints: 0,
  },
  route: { type: "LineString", coordinates: [] },
  checkpoints: [],
};

async function flush() {
  await new Promise((r) => setTimeout(r, 0));
}

describe("App", () => {
  it("discards a plan response for settings that changed while the request was in flight", async () => {
    // found via a third external-audit pass (chunk 14g): mode/pace/
    // departure/out-and-back changing mid-flight never invalidated the
    // in-flight request at all -- the earlier generation-counter fix (#8)
    // only ever covered catalog picks and map clicks. A response for the
    // settings in place when submit was clicked could still land and
    // display after the user had already changed them.
    vi.mocked(me).mockResolvedValue(null);
    const inFlight = deferred<PlanResponse>();
    vi.mocked(planTrip).mockReturnValue(inFlight.promise);

    render(<App />);

    // defaults (hiking, real origin/destination) are pre-filled -- submit
    // immediately, no form-filling needed
    fireEvent.click(screen.getByRole("button", { name: "Plan trip" }));
    expect(planTrip).toHaveBeenCalledTimes(1);

    // change mode while the first request is still in flight -- this
    // should invalidate it (chunk 14g's fix, the one under test)
    fireEvent.change(screen.getByLabelText("Mode"), { target: { value: "driving" } });

    // the original (now-stale) request finally resolves
    inFlight.resolve(A_PLAN_RESPONSE);
    await flush();

    // must NOT be displayed -- the settings it was planned for no longer
    // match what's in the form
    expect(screen.queryByText("Timeline")).not.toBeInTheDocument();
  });

  it("a plan response that arrives before anything changes IS displayed", async () => {
    // control case: confirms the guard above doesn't block the ordinary,
    // non-racing path
    vi.mocked(me).mockResolvedValue(null);
    vi.mocked(planTrip).mockResolvedValue(A_PLAN_RESPONSE);

    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Plan trip" }));
    await flush();

    expect(screen.getByText("Timeline")).toBeInTheDocument();
  });
});
