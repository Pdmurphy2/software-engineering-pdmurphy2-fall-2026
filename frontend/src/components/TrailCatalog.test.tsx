import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { favoriteTrail, listFavorites, listTrails, rateTrail, unfavoriteTrail } from "../api/trails";
import type { Trail } from "../api/trails";
import type { UserOut } from "../api/authTypes";
import { TrailCatalog } from "./TrailCatalog";

vi.mock("../api/trails", async (importOriginal) => {
  // keep the real TrailsError class (components use `instanceof` on it) --
  // only the network functions themselves need to be mockable
  const actual = await importOriginal<typeof import("../api/trails")>();
  return {
    ...actual,
    listTrails: vi.fn(),
    listFavorites: vi.fn(),
    rateTrail: vi.fn(),
    favoriteTrail: vi.fn(),
    unfavoriteTrail: vi.fn(),
  };
});

// a controllable promise -- lets a test resolve two in-flight requests in
// whatever order it wants, independent of real network/timer speed
function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

const BLUE_LAKES: Trail = {
  id: "trail-1",
  name: "Blue Lakes Trail #201",
  region: "Sneffels Wilderness",
  trailhead: { lat: 38.03, lon: -107.81 },
  destination: { lat: 38.0, lon: -107.82 },
  distance_m: 7760,
  elevation_gain_m: 431,
  average_rating: 4.5,
  rating_count: 3,
};

const USER_A: UserOut = { id: "user-a", email: "a@example.com" };
const USER_B: UserOut = { id: "user-b", email: "b@example.com" };

async function flush() {
  await new Promise((r) => setTimeout(r, 0));
}

describe("TrailCatalog", () => {
  beforeEach(() => {
    vi.mocked(listTrails).mockResolvedValue([BLUE_LAKES]);
    document.cookie = "csrf_token=; Max-Age=0"; // clear between tests
  });

  it("does not apply a delayed favorites response from a signed-out account to the new one", async () => {
    // found via a fourth external-audit pass (chunk 14h): the effect that
    // fetches listFavorites() for button-state had no cancellation guard.
    // Account A's favorites (listing this trail as favorited) resolving
    // AFTER account B has already signed in used to mark the trail
    // favorited for B too -- and from there, B's next click would send
    // unfavoriteTrail on a trail B never favorited.
    const favoritesForA = deferred<Trail[]>();
    const favoritesForB = deferred<Trail[]>();
    vi.mocked(listFavorites).mockImplementationOnce(() => favoritesForA.promise).mockImplementationOnce(() => favoritesForB.promise);

    const { rerender } = render(<TrailCatalog currentUser={USER_A} onPlanTrail={() => {}} />);
    await screen.findByText("Blue Lakes Trail #201");

    // A signs out, B signs in -- before A's favorites request has resolved
    rerender(<TrailCatalog currentUser={USER_B} onPlanTrail={() => {}} />);

    // B's own (empty) favorites list resolves first
    favoritesForB.resolve([]);
    await flush();
    expect(screen.getByText("☆ Favorite")).toBeInTheDocument();

    // A's delayed response finally arrives, listing this trail as favorited
    favoritesForA.resolve([BLUE_LAKES]);
    await flush();

    // must still read unfavorited under B -- A's stale response must not apply
    expect(screen.getByText("☆ Favorite")).toBeInTheDocument();
    expect(screen.queryByText("★ Favorited")).not.toBeInTheDocument();
  });

  it("does not apply a delayed rating response after the account that started it signs out", async () => {
    // found via a third external-audit pass (chunk 14g): handleRate wrote
    // its result unconditionally after awaiting rateTrail(), with no check
    // that the signed-in account was still the one that started the
    // request -- a slow rating from A could land after B signed in and
    // show as B's "Your rating".
    vi.mocked(listFavorites).mockResolvedValue([]);
    const rating = deferred<Trail>();
    vi.mocked(rateTrail).mockReturnValue(rating.promise);
    document.cookie = "csrf_token=test-token";

    const { rerender } = render(<TrailCatalog currentUser={USER_A} onPlanTrail={() => {}} />);
    await screen.findByText("Blue Lakes Trail #201");

    // A rates the trail 5 stars -- the request is slow (deliberately not
    // yet resolved)
    fireEvent.click(screen.getByRole("button", { name: "Rate 5 stars" }));
    expect(rateTrail).toHaveBeenCalledWith("trail-1", 5, "test-token");

    // A signs out, B signs in before the rating request resolves
    rerender(<TrailCatalog currentUser={USER_B} onPlanTrail={() => {}} />);
    await flush();

    // A's delayed rating response finally arrives
    rating.resolve({ ...BLUE_LAKES, average_rating: 5.0, rating_count: 4 });
    await flush();

    // "Your rating" must show no stars filled under B -- A's rating must
    // not have leaked into B's session
    const rateButtons = screen.getAllByRole("button", { name: /^Rate \d star/ });
    expect(rateButtons).toHaveLength(5);
    for (const button of rateButtons) {
      expect(button).not.toHaveClass("star--filled");
    }
  });

  it("a normal rate while signed in updates 'Your rating' for that same account", async () => {
    // control case, same account throughout -- confirms the guard above
    // doesn't block the ordinary, non-racing path
    vi.mocked(listFavorites).mockResolvedValue([]);
    vi.mocked(rateTrail).mockResolvedValue({ ...BLUE_LAKES, average_rating: 5.0, rating_count: 4 });
    document.cookie = "csrf_token=test-token";

    render(<TrailCatalog currentUser={USER_A} onPlanTrail={() => {}} />);
    await screen.findByText("Blue Lakes Trail #201");

    fireEvent.click(screen.getByRole("button", { name: "Rate 5 stars" }));
    await flush();

    expect(screen.getByRole("button", { name: "Rate 5 stars" })).toHaveClass("star--filled");
  });

  it("does not favorite/unfavorite across an account switch mid-request", async () => {
    // same account-switch guard as the rating test above, exercised on
    // handleToggleFavorite instead
    vi.mocked(listFavorites).mockResolvedValue([]);
    const favoriting = deferred<void>();
    vi.mocked(favoriteTrail).mockReturnValue(favoriting.promise);
    document.cookie = "csrf_token=test-token";

    const { rerender } = render(<TrailCatalog currentUser={USER_A} onPlanTrail={() => {}} />);
    await screen.findByText("Blue Lakes Trail #201");

    fireEvent.click(screen.getByText("☆ Favorite"));
    expect(favoriteTrail).toHaveBeenCalledWith("trail-1", "test-token");

    rerender(<TrailCatalog currentUser={USER_B} onPlanTrail={() => {}} />);
    await flush();

    favoriting.resolve();
    await flush();

    // still unfavorited under B -- A's in-flight favorite must not apply
    expect(screen.getByText("☆ Favorite")).toBeInTheDocument();
    expect(screen.queryByText("★ Favorited")).not.toBeInTheDocument();
    expect(unfavoriteTrail).not.toHaveBeenCalled();
  });
});
