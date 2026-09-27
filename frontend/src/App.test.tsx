import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./App";
import { me } from "./api/auth";
import { planTrip } from "./api/planTrip";
import type { PlanResponse } from "./api/types";

// Isolate App's submission state from child requests and Leaflet's browser rendering.
vi.mock("./components/AuthBar", () => ({ AuthBar: () => null }));
vi.mock("./components/TrailCatalog", () => ({ TrailCatalog: () => null }));
vi.mock("./components/MapView", () => ({ MapView: () => null }));
vi.mock("./api/auth", () => ({ me: vi.fn() }));
vi.mock("./api/planTrip", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./api/planTrip")>();
  return { ...actual, planTrip: vi.fn() };
});
// Keep PlaceSearch real but mock its network boundary, including for future query-typing tests.
vi.mock("./api/geocode", () => ({ searchPlaces: vi.fn().mockResolvedValue([]) }));

/** Expose a resolver so a test can choose when a pending request completes. */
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

/** Let pending promise handlers and React updates run before checking the screen. */
async function flush() {
  await new Promise((r) => setTimeout(r, 0));
}

describe("App", () => {
  it("discards a plan response for settings that changed while the request was in flight", async () => {
    // Hold the response until after the form changes.
    // Background: CODE_NOTES.md#a-multi-step-submission-a-shared-generation-counter.
    vi.mocked(me).mockResolvedValue(null);
    const inFlight = deferred<PlanResponse>();
    vi.mocked(planTrip).mockReturnValue(inFlight.promise);

    render(<App />);

    // Submit the pre-filled hike without editing its endpoints.
    fireEvent.click(screen.getByRole("button", { name: "Plan trip" }));
    expect(planTrip).toHaveBeenCalledTimes(1);

    // Changing mode makes the pending hike response obsolete.
    fireEvent.change(screen.getByLabelText("Mode"), { target: { value: "driving" } });

    // Finish the original request after the form has changed.
    inFlight.resolve(A_PLAN_RESPONSE);
    await flush();

    // The old response must not display a timeline for the new settings.
    expect(screen.queryByText("Timeline")).not.toBeInTheDocument();
  });

  it("a plan response that arrives before anything changes IS displayed", async () => {
    // Control case: a response for unchanged settings still displays normally.
    vi.mocked(me).mockResolvedValue(null);
    vi.mocked(planTrip).mockResolvedValue(A_PLAN_RESPONSE);

    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Plan trip" }));
    await flush();

    expect(screen.getByText("Timeline")).toBeInTheDocument();
  });

  it("shows both legs and Unknown weather after a drive followed by a hike", async () => {
    vi.mocked(me).mockResolvedValue(null);
    const drive: PlanResponse = {
      ...A_PLAN_RESPONSE,
      mode: "driving",
      summary: {
        ...A_PLAN_RESPONSE.summary,
        arrival_at: "2026-09-21T14:30:00Z",
        worst_severity: 2,
      },
    };
    const hike: PlanResponse = {
      ...A_PLAN_RESPONSE,
      summary: {
        ...A_PLAN_RESPONSE.summary,
        departure_at: drive.summary.arrival_at,
        worst_severity: null,
        worst_checkpoint_seq: null,
        unknown_checkpoints: 1,
      },
      checkpoints: [
        {
          seq: 0,
          lat: 38.002891,
          lon: -107.81599,
          elevation_m: null,
          eta: drive.summary.arrival_at,
          cumulative_distance_m: 0,
          weather: {
            severity: null,
            weather_code: null,
            worst_slot_at: null,
            temperature_c: null,
            precip_rate_mm_h: null,
            wind_gust_kmh: null,
            partial_data: false,
            data_quality: "UNAVAILABLE",
            forecast_fetched_at: null,
          },
        },
      ],
    };
    vi.mocked(planTrip).mockResolvedValueOnce(drive).mockResolvedValueOnce(hike);

    render(<App />);
    fireEvent.change(screen.getByLabelText("Mode"), { target: { value: "driving" } });
    fireEvent.click(screen.getByLabelText("Continue with a hike from the destination above"));
    const hikeDestination = screen.getByRole("group", { name: "Hike Destination" });
    fireEvent.change(within(hikeDestination).getByLabelText("Lat"), { target: { value: "38.01" } });
    fireEvent.change(within(hikeDestination).getByLabelText("Lon"), { target: { value: "-107.82" } });
    fireEvent.click(screen.getByRole("button", { name: "Plan trip" }));

    expect(await screen.findByText("Combined Trip Summary")).toBeInTheDocument();
    expect(planTrip).toHaveBeenCalledTimes(2);
    expect(planTrip).toHaveBeenNthCalledWith(
      2,
      expect.objectContaining({ mode: "hiking", departure_at: drive.summary.arrival_at }),
    );
    expect(screen.getByText("Drive to Trailhead")).toBeInTheDocument();
    expect(screen.getByText("Hike")).toBeInTheDocument();
    expect(screen.getAllByText("Moderate")).toHaveLength(2);
    expect(screen.getAllByText("Unknown")).toHaveLength(2);
    expect(screen.getAllByText("1 checkpoint(s) have no forecast data")).toHaveLength(2);
  });
});
