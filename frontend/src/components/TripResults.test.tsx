import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { Checkpoint, PlanResponse } from "../api/types";
import { TripResults } from "./TripResults";

// Show the props that connect the checkpoint list to the map without starting Leaflet.
vi.mock("./MapView", () => ({
  MapView: ({
    checkpoints,
    hikeDestination,
    selectedCheckpointSeq,
    onSelectCheckpoint,
  }: {
    checkpoints?: Checkpoint[];
    hikeDestination?: { lat: number; lon: number } | null;
    selectedCheckpointSeq?: number | null;
    onSelectCheckpoint?: (seq: number) => void;
  }) => (
    <div data-testid="result-map">
      <span>First latitude: {checkpoints?.[0]?.lat}</span>
      <span>Hike destination: {hikeDestination ? `${hikeDestination.lat},${hikeDestination.lon}` : "none"}</span>
      <span>Selected: {selectedCheckpointSeq ?? "none"}</span>
      {checkpoints?.[0] && (
        <button type="button" onClick={() => onSelectCheckpoint?.(checkpoints[0].seq)}>
          Map checkpoint {checkpoints[0].seq}
        </button>
      )}
    </div>
  ),
}));

const DRIVE: PlanResponse = {
  mode: "driving",
  summary: {
    distance_m: 3000,
    duration_s: 900,
    departure_at: "2026-09-30T14:00:00Z",
    arrival_at: "2026-09-30T14:15:00Z",
    worst_severity: 2,
    worst_checkpoint_seq: 3,
    unknown_checkpoints: 0,
  },
  route: { type: "LineString", coordinates: [[-107, 38], [-107.1, 38.1]] },
  checkpoints: [{
    seq: 3,
    lat: 38,
    lon: -107,
    elevation_m: 2000,
    eta: "2026-09-30T14:15:00Z",
    cumulative_distance_m: 3000,
    weather: {
      severity: 2,
      weather_code: 3,
      worst_slot_at: "2026-09-30T14:15:00Z",
      temperature_c: 20,
      precip_rate_mm_h: 0,
      wind_gust_kmh: 10,
      partial_data: false,
      data_quality: "NATIVE_15",
      forecast_fetched_at: "2026-09-30T13:00:00Z",
    },
  }],
};

const HIKE: PlanResponse = {
  ...DRIVE,
  mode: "hiking",
  summary: {
    ...DRIVE.summary,
    departure_at: DRIVE.summary.arrival_at,
    arrival_at: "2026-09-30T14:30:00Z",
    worst_severity: null,
    worst_checkpoint_seq: null,
    unknown_checkpoints: 1,
  },
  checkpoints: [{
    ...DRIVE.checkpoints[0],
    seq: 7,
    lat: 39,
    weather: {
      ...DRIVE.checkpoints[0].weather,
      severity: null,
      weather_code: null,
      data_quality: "UNAVAILABLE",
    },
  }],
};

describe("TripResults", () => {
  it("links a compact checkpoint to the map and reveals the full table on request", () => {
    render(<TripResults primary={DRIVE} onPlanAnother={() => {}} />);

    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    const checkpointList = screen.getByRole("list", { name: "Checkpoints" });
    const checkpoint = within(checkpointList).getByRole("button", { name: /Checkpoint 3/ });
    fireEvent.click(checkpoint);
    expect(within(screen.getByTestId("result-map")).getByText("Selected: 3")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Show details" }));
    const table = screen.getByRole("table");
    expect(within(table).getByRole("columnheader", { name: "Wind gust" })).toBeInTheDocument();
    expect(within(table).getByText("3")).toBeInTheDocument();
  });

  it("switches the map and checkpoint list together between drive and hike", () => {
    render(<TripResults primary={DRIVE} hike={HIKE} hikeDestination={{ lat: 40, lon: -108 }} onPlanAnother={() => {}} />);

    expect(screen.getByText("Combined Trip Summary")).toBeInTheDocument();
    expect(within(screen.getByTestId("result-map")).getByText("Hike destination: 40,-108")).toBeInTheDocument();
    fireEvent.click(within(screen.getByRole("list", { name: "Checkpoints" })).getByRole("button", { name: /Checkpoint 3/ }));
    fireEvent.click(screen.getByRole("button", { name: "Hike" }));
    expect(within(screen.getByTestId("result-map")).getByText("First latitude: 39")).toBeInTheDocument();
    expect(within(screen.getByTestId("result-map")).getByText("Hike destination: none")).toBeInTheDocument();
    expect(within(screen.getByTestId("result-map")).getByText("Selected: none")).toBeInTheDocument();
    const checkpointList = screen.getByRole("list", { name: "Checkpoints" });
    expect(within(checkpointList).getByRole("button", { name: /Checkpoint 7/ })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Map checkpoint 7" }));
    expect(within(checkpointList).getByRole("button", { name: /Checkpoint 7/ })).toHaveAttribute("aria-pressed", "true");
  });
});
