import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./App";
import { me } from "./api/auth";
import { planTrip } from "./api/planTrip";
import type { Trail } from "./api/trails";
import type { PlanResponse } from "./api/types";

// Isolate App's submission state from child requests and Leaflet's browser rendering.
vi.mock("./components/AuthBar", () => ({ AuthBar: () => null }));
vi.mock("./components/TrailCatalog", () => ({
  TrailCatalog: ({ onPlanTrail }: { onPlanTrail: (trail: Trail) => void }) => (
    <>
      <input aria-label="Catalog query" />
      <button
        type="button"
        onClick={() => onPlanTrail({
          id: "sample-trail",
          name: "Sample Trail",
          region: "Colorado",
          trailhead: { lat: 39, lon: -106 },
          destination: { lat: 39.1, lon: -106.1 },
          distance_m: 1000,
          elevation_gain_m: 100,
          average_rating: null,
          rating_count: 0,
        })}
      >
        Choose sample trail
      </button>
    </>
  ),
}));
vi.mock("./components/MapView", () => ({
  MapView: ({
    fitRequest,
    pickMode,
    onPick,
  }: {
    fitRequest?: number;
    pickMode?: string | null;
    onPick?: (lat: number, lon: number) => void;
  }) => (
    <div data-testid="map" data-fit-request={fitRequest}>
      <button type="button" onClick={() => pickMode && onPick?.(39, -106)}>
        Choose map point
      </button>
    </div>
  ),
}));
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
  it("reports a failed session lookup and still lets the user plan a trip", async () => {
    vi.mocked(me).mockRejectedValue(new Error("Session service unavailable"));
    vi.mocked(planTrip).mockResolvedValue(A_PLAN_RESPONSE);

    render(<App />);

    expect(await screen.findByText(
      "Could not check your session. You can still plan a trip or try logging in.",
    )).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Plan trip" }));
    expect(await screen.findByRole("button", { name: "Plan another route" })).toBeInTheDocument();
  });

  it("keeps catalog input across panel switches and a completed trip", async () => {
    vi.mocked(me).mockResolvedValue(null);
    vi.mocked(planTrip).mockResolvedValue(A_PLAN_RESPONSE);
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Browse trails" }));
    fireEvent.change(screen.getByLabelText("Catalog query"), { target: { value: "blue" } });
    fireEvent.click(screen.getByRole("button", { name: "Plan a route" }));
    fireEvent.click(screen.getByRole("button", { name: "Browse trails" }));
    expect(screen.getByLabelText("Catalog query")).toHaveValue("blue");

    fireEvent.click(screen.getByRole("button", { name: "Plan a route" }));
    fireEvent.click(screen.getByRole("button", { name: "Plan trip" }));
    fireEvent.click(await screen.findByRole("button", { name: "Plan another route" }));
    fireEvent.click(screen.getByRole("button", { name: "Browse trails" }));
    expect(screen.getByLabelText("Catalog query")).toHaveValue("blue");
  });

  it("requests a camera fit after a trail or typed coordinate, not after a map pick", () => {
    vi.mocked(me).mockResolvedValue(null);
    render(<App />);

    const map = screen.getByTestId("map");
    expect(map).toHaveAttribute("data-fit-request", "0");
    fireEvent.click(screen.getByRole("button", { name: "Browse trails" }));
    fireEvent.click(screen.getByRole("button", { name: "Choose sample trail" }));
    expect(map).toHaveAttribute("data-fit-request", "1");

    const origin = screen.getByRole("group", { name: "Origin" });
    fireEvent.click(within(origin).getByRole("button", { name: "Pick on map" }));
    fireEvent.click(screen.getByRole("button", { name: "Choose map point" }));
    expect(map).toHaveAttribute("data-fit-request", "1");

    const latitude = within(origin).getByLabelText("Lat");
    fireEvent.focus(latitude);
    fireEvent.blur(latitude);
    expect(map).toHaveAttribute("data-fit-request", "1");

    fireEvent.focus(latitude);
    fireEvent.change(latitude, { target: { value: "40" } });
    fireEvent.blur(latitude);
    expect(map).toHaveAttribute("data-fit-request", "2");
  });

  it("shows a results view and returns to the preserved route form", async () => {
    vi.mocked(me).mockResolvedValue(null);
    vi.mocked(planTrip).mockResolvedValue(A_PLAN_RESPONSE);

    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Plan trip" }));

    const planAnother = await screen.findByRole("button", { name: "Plan another route" });
    expect(screen.queryByLabelText("Mode")).not.toBeInTheDocument();

    fireEvent.click(planAnother);
    expect(screen.getByLabelText("Mode")).toHaveValue("hiking");
    const origin = screen.getByRole("group", { name: "Origin" });
    expect(within(origin).getByLabelText("Lat")).toHaveValue("38.0339793");
  });

  it("returns to the route form after a catalog trail is chosen", () => {
    vi.mocked(me).mockResolvedValue(null);

    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Browse trails" }));
    expect(screen.getByRole("button", { name: "Choose sample trail" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Choose sample trail" }));
    expect(screen.getByLabelText("Mode")).toHaveValue("hiking");
    const origin = screen.getByRole("group", { name: "Origin" });
    expect(within(origin).getByLabelText("Lat")).toHaveValue("39");
    expect(within(origin).getByLabelText("Lon")).toHaveValue("-106");
  });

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

    expect(screen.getByRole("button", { name: "Show details" })).toBeInTheDocument();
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
    fireEvent.click(screen.getByLabelText("Continue with a hike after the drive"));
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
    expect(screen.getByRole("heading", { name: "Drive to Trailhead" })).toBeInTheDocument();
    expect(screen.getAllByText("Moderate")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "Hike" }));
    expect(screen.getByRole("heading", { name: "Hike" })).toBeInTheDocument();
    const checkpoints = screen.getByRole("list", { name: "Checkpoints" });
    expect(within(checkpoints).getByText("Unknown")).toBeVisible();
    expect(screen.getAllByText("1 checkpoint(s) have no forecast data")).toHaveLength(2);
  });

  it("keeps the completed drive visible if the additional hike fails", async () => {
    vi.mocked(me).mockResolvedValue(null);
    const drive = { ...A_PLAN_RESPONSE, mode: "driving" as const };
    vi.mocked(planTrip).mockResolvedValueOnce(drive).mockRejectedValueOnce(new Error("Hike unavailable"));

    render(<App />);
    fireEvent.change(screen.getByLabelText("Mode"), { target: { value: "driving" } });
    fireEvent.click(screen.getByLabelText("Continue with a hike after the drive"));
    const hikeDestination = screen.getByRole("group", { name: "Hike Destination" });
    fireEvent.change(within(hikeDestination).getByLabelText("Lat"), { target: { value: "38.01" } });
    fireEvent.change(within(hikeDestination).getByLabelText("Lon"), { target: { value: "-107.82" } });
    fireEvent.click(screen.getByRole("button", { name: "Plan trip" }));

    expect(await screen.findByText("Error: Hike unavailable")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Route results" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Plan another route" })).toBeInTheDocument();
  });

  it("keeps a new plan loading when an abandoned hike request finishes", async () => {
    vi.mocked(me).mockResolvedValue(null);
    const drive = { ...A_PLAN_RESPONSE, mode: "driving" as const };
    const oldHike = deferred<PlanResponse>();
    const newDrive = deferred<PlanResponse>();
    vi.mocked(planTrip)
      .mockResolvedValueOnce(drive)
      .mockReturnValueOnce(oldHike.promise)
      .mockReturnValueOnce(newDrive.promise);

    render(<App />);
    fireEvent.change(screen.getByLabelText("Mode"), { target: { value: "driving" } });
    fireEvent.click(screen.getByLabelText("Continue with a hike after the drive"));
    const hikeDestination = screen.getByRole("group", { name: "Hike Destination" });
    fireEvent.change(within(hikeDestination).getByLabelText("Lat"), { target: { value: "38.01" } });
    fireEvent.change(within(hikeDestination).getByLabelText("Lon"), { target: { value: "-107.82" } });
    fireEvent.click(screen.getByRole("button", { name: "Plan trip" }));
    expect(await screen.findByText("Planning hike...")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Plan another route" }));
    // The new trip is drive-only, leaving one pending request to isolate the old hike's cleanup.
    fireEvent.click(screen.getByLabelText("Continue with a hike after the drive"));
    fireEvent.click(screen.getByRole("button", { name: "Plan trip" }));
    expect(screen.getByRole("button", { name: "Planning..." })).toBeDisabled();

    oldHike.resolve(A_PLAN_RESPONSE);
    await flush();
    expect(screen.getByRole("button", { name: "Planning..." })).toBeDisabled();

    newDrive.resolve(drive);
    expect(await screen.findByRole("button", { name: "Plan another route" })).toBeInTheDocument();
  });
});
