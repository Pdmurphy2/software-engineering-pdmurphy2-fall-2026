import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { searchPlaces } from "../api/geocode";
import type { Place } from "../api/geocode";
import { PlaceSearch } from "./PlaceSearch";

vi.mock("../api/geocode", () => ({
  searchPlaces: vi.fn(),
}));

/** Expose a resolver so tests choose the order in which requests finish. */
function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

describe("PlaceSearch", () => {
  it("does not let a slower earlier search overwrite a faster later one", async () => {
    // Resolve the newer query first; the older response must not replace it.
    // Background: CODE_NOTES.md#debounced-search-a-cancelled-flag-in-the-effects-own-cleanup.
    const denver = deferred<Place[]>();
    const boulder = deferred<Place[]>();
    vi.mocked(searchPlaces).mockImplementation((query: string) => {
      if (query === "Denver") return denver.promise;
      if (query === "Boulder") return boulder.promise;
      return Promise.resolve([]);
    });

    render(<PlaceSearch placeholder="Search a place..." onSelect={() => {}} />);
    const input = screen.getByPlaceholderText("Search a place...");

    fireEvent.change(input, { target: { value: "Denver" } });
    await new Promise((r) => setTimeout(r, 350)); // past the 300ms debounce -- searchPlaces("Denver") now in flight

    fireEvent.change(input, { target: { value: "Boulder" } });
    await new Promise((r) => setTimeout(r, 350)); // searchPlaces("Boulder") now in flight too

    // resolve out of order: the newer (Boulder) request finishes first
    boulder.resolve([{ label: "Boulder, CO", lat: 40.0, lon: -105.27 }]);
    await screen.findByText("Boulder, CO");

    // the older (Denver) request resolves after -- must NOT overwrite
    // Boulder's already-displayed results
    denver.resolve([{ label: "Denver, CO", lat: 39.74, lon: -104.99 }]);
    await new Promise((r) => setTimeout(r, 0)); // flush the now-resolved promise's .then()

    expect(screen.getByText("Boulder, CO")).toBeInTheDocument();
    expect(screen.queryByText("Denver, CO")).not.toBeInTheDocument();
  });

  it("selecting a result calls onSelect with that place and closes the dropdown", async () => {
    vi.mocked(searchPlaces).mockResolvedValue([{ label: "Ouray, CO", lat: 38.02, lon: -107.67 }]);
    const onSelect = vi.fn();

    render(<PlaceSearch placeholder="Search a place..." onSelect={onSelect} />);
    fireEvent.change(screen.getByPlaceholderText("Search a place..."), { target: { value: "Ouray" } });

    const result = await screen.findByText("Ouray, CO");
    // Exercise result selection by click; keyboard behavior requires a separate browser check.
    fireEvent.click(result);

    expect(onSelect).toHaveBeenCalledWith({ label: "Ouray, CO", lat: 38.02, lon: -107.67 });
    expect(screen.queryByText("Ouray, CO")).not.toBeInTheDocument();
  });
});
