import { render } from "@testing-library/react";
import L from "leaflet";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Checkpoint, Route } from "../api/types";
import { MapView } from "./MapView";

// Mock Leaflet at the map boundary to check camera and marker events without tile rendering.
vi.mock("leaflet", () => {
  const map = {
    setView: vi.fn().mockReturnThis(),
    fitBounds: vi.fn(),
    panTo: vi.fn(),
    remove: vi.fn(),
    on: vi.fn(),
    off: vi.fn(),
  };
  const layers = { addTo: vi.fn().mockReturnThis(), clearLayers: vi.fn() };
  const marker = {
    addTo: vi.fn().mockReturnThis(),
    bindPopup: vi.fn().mockReturnThis(),
    on: vi.fn().mockReturnThis(),
    openPopup: vi.fn(),
  };
  return {
    default: {
      map: vi.fn(() => map),
      layerGroup: vi.fn(() => layers),
      tileLayer: vi.fn(() => ({ addTo: vi.fn() })),
      latLngBounds: vi.fn((points: L.LatLngTuple[]) => points),
      marker: vi.fn(() => marker),
      polyline: vi.fn(() => ({ addTo: vi.fn() })),
      circleMarker: vi.fn(() => marker),
    },
  };
});

describe("MapView camera", () => {
  beforeEach(() => vi.clearAllMocks());

  it("fits a completed location choice but preserves the camera for ordinary marker updates", () => {
    const destination = { lat: 38.1, lon: -107.1 };
    const { rerender } = render(
      <MapView origin={{ lat: 38, lon: -107 }} destination={destination} fitRequest={0} />,
    );
    const map = vi.mocked(L.map).mock.results[0].value;
    expect(map.fitBounds).toHaveBeenCalledTimes(1);

    // A map pick changes a point but does not ask to move the camera.
    rerender(<MapView origin={{ lat: 39, lon: -107 }} destination={destination} fitRequest={0} />);
    expect(map.fitBounds).toHaveBeenCalledTimes(1);

    // A completed search or coordinate edit explicitly requests a new fit.
    rerender(<MapView origin={{ lat: 39, lon: -107 }} destination={destination} fitRequest={1} />);
    expect(map.fitBounds).toHaveBeenCalledTimes(2);
    expect(L.latLngBounds).toHaveBeenLastCalledWith([[39, -107], [38.1, -107.1]]);
  });

  it("links checkpoint markers and keeps zoom when a checkpoint is selected", () => {
    const route: Route = { type: "LineString", coordinates: [[-107, 38], [-107.1, 38.1]] };
    const checkpoint: Checkpoint = {
      seq: 3,
      lat: 38.1,
      lon: -107.1,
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
    };
    const onSelectCheckpoint = vi.fn();
    const { rerender } = render(
      <MapView route={route} checkpoints={[checkpoint]} onSelectCheckpoint={onSelectCheckpoint} />,
    );
    const map = vi.mocked(L.map).mock.results[0].value;
    const marker = vi.mocked(L.circleMarker).mock.results[0].value;
    expect(map.fitBounds).toHaveBeenCalledTimes(1);

    const markerClick = marker.on.mock.calls[0][1];
    markerClick();
    expect(onSelectCheckpoint).toHaveBeenCalledWith(3);

    rerender(
      <MapView route={route} checkpoints={[checkpoint]} selectedCheckpointSeq={3} onSelectCheckpoint={onSelectCheckpoint} />,
    );
    expect(map.fitBounds).toHaveBeenCalledTimes(1);
    expect(map.panTo).toHaveBeenCalledWith([38.1, -107.1]);
    expect(marker.openPopup).toHaveBeenCalled();

    const hikeRoute: Route = { type: "LineString", coordinates: [[-107.1, 38.1], [-107.2, 38.2]] };
    rerender(<MapView route={hikeRoute} checkpoints={[checkpoint]} onSelectCheckpoint={onSelectCheckpoint} />);
    expect(map.fitBounds).toHaveBeenCalledTimes(2);
  });
});
