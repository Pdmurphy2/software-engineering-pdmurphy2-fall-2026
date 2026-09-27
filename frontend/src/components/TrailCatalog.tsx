/** Search the trail catalog and manage account-specific ratings and favorites. */
import { useEffect, useRef, useState } from "react";
import type { Trail } from "../api/trails";
import { favoriteTrail, listFavorites, listTrails, rateTrail, TrailsError, unfavoriteTrail } from "../api/trails";
import type { UserOut } from "../api/authTypes";
import { getCookie } from "../lib/cookies";
import { formatDistance, formatElevation } from "../lib/units";
import { StarRating } from "./StarRating";

interface TrailCatalogProps {
  currentUser: UserOut | null;
  // selecting a trail pre-fills the existing trip form (FR-63) -- App.tsx
  // owns that state, this component just reports the choice up
  onPlanTrail: (trail: Trail) => void;
}

/** Browse trails and fill the trip form; signed-in users can rate and favorite (FR-61–67). */
export function TrailCatalog({ currentUser, onPlanTrail }: TrailCatalogProps) {
  const [view, setView] = useState<"all" | "favorites">("all");
  const [query, setQuery] = useState("");
  const [trails, setTrails] = useState<Trail[]>([]);
  const [favoriteIds, setFavoriteIds] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [busyTrailId, setBusyTrailId] = useState<string | null>(null);
  // Own ratings are local feedback for this session; the API returns only trail averages.
  // Persistence limits: CODE_NOTES.md#catalog-view-state.
  const [myRatings, setMyRatings] = useState<Record<string, number>>({});

  // Handlers read this ref after await to check whether their initiating account is still active.
  // Background: CODE_NOTES.md#account-switching-a-live-ref-for-handlers-a-cancelled-flag-for-effects.
  const currentUserRef = useRef(currentUser);
  useEffect(() => {
    currentUserRef.current = currentUser;
  }, [currentUser]);

  // Reload favorite-button state when the account changes.
  useEffect(() => {
    // Discard local ratings belonging to the previous account.
    setMyRatings({});

    if (!currentUser) {
      setFavoriteIds(new Set());
      // Signed-out users return to the public catalog.
      setView("all");
      return;
    }
    // Ignore this account's favorites response after cleanup changes the active account.
    let cancelled = false;
    listFavorites()
      .then((favorites) => {
        if (!cancelled) setFavoriteIds(new Set(favorites.map((trail) => trail.id)));
      })
      .catch(() => {
        if (!cancelled) setFavoriteIds(new Set());
      });
    return () => {
      cancelled = true;
    };
  }, [currentUser]);

  // Debounce public catalog searches; the favorites view ignores the query and loads all favorites.
  useEffect(() => {
    // Same stale-response guard as PlaceSearch. Background:
    // CODE_NOTES.md#debounced-search-a-cancelled-flag-in-the-effects-own-cleanup.
    let cancelled = false;
    const timeout = setTimeout(() => {
      const pendingTrails = view === "favorites" ? listFavorites() : listTrails(query);
      pendingTrails
        .then((loadedTrails) => {
          if (!cancelled) setTrails(loadedTrails);
        })
        .catch((err) => {
          if (!cancelled) setError(err instanceof TrailsError ? err.message : String(err));
        });
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(timeout);
    };
  }, [query, view, currentUser]);

  /**
   * Submit a rating and update the average plus local "Your rating" feedback.
   * Errors are displayed locally; results are ignored if the account changed.
   * @param trail Catalog trail being rated.
   * @param stars Whole-star rating from 1 through 5.
   */
  async function handleRate(trail: Trail, stars: number) {
    const csrfToken = getCookie("csrf_token");
    if (!csrfToken) return; // A mutation needs the readable CSRF token, even if account state is present.
    const requestedBy = currentUser;
    setBusyTrailId(trail.id);
    setError(null);
    try {
      const updated = await rateTrail(trail.id, stars, csrfToken);
      // Account-switch guard. Background:
      // CODE_NOTES.md#account-switching-a-live-ref-for-handlers-a-cancelled-flag-for-effects.
      if (currentUserRef.current?.id !== requestedBy?.id) return;
      setTrails((currentTrails) =>
        currentTrails.map((listedTrail) => (listedTrail.id === updated.id ? updated : listedTrail)),
      );
      setMyRatings((current) => ({ ...current, [trail.id]: stars }));
    } catch (err) {
      if (currentUserRef.current?.id !== requestedBy?.id) return;
      setError(err instanceof TrailsError ? `${err.code}: ${err.message}` : String(err));
    } finally {
      // Release the busy indicator even if an account change caused the response to be ignored.
      setBusyTrailId(null);
    }
  }

  /**
   * Toggle a trail's favorite state for the current account and update the visible list.
   * A missing CSRF token skips the request; handled failures appear in the catalog.
   */
  async function handleToggleFavorite(trail: Trail) {
    const csrfToken = getCookie("csrf_token");
    if (!csrfToken) return;
    const requestedBy = currentUser;
    setBusyTrailId(trail.id);
    setError(null);
    const isFavorited = favoriteIds.has(trail.id);
    try {
      if (isFavorited) {
        await unfavoriteTrail(trail.id, csrfToken);
        // Same account-change guard as handleRate above.
        if (currentUserRef.current?.id !== requestedBy?.id) return;
        setFavoriteIds((current) => {
          const next = new Set(current);
          next.delete(trail.id);
          return next;
        });
        // Remove the unfavorited trail now; the list effect's dependencies have not changed.
        if (view === "favorites") {
          setTrails((currentTrails) => currentTrails.filter((listedTrail) => listedTrail.id !== trail.id));
        }
      } else {
        await favoriteTrail(trail.id, csrfToken);
        if (currentUserRef.current?.id !== requestedBy?.id) return;
        setFavoriteIds((current) => new Set(current).add(trail.id));
      }
    } catch (err) {
      if (currentUserRef.current?.id !== requestedBy?.id) return;
      setError(err instanceof TrailsError ? `${err.code}: ${err.message}` : String(err));
    } finally {
      // Unconditional -- same reasoning as handleRate's finally above.
      setBusyTrailId(null);
    }
  }

  return (
    <section className="trail-catalog">
      <h2>Trail Catalog</h2>

      <div className="trail-catalog-tabs">
        <button type="button" className={view === "all" ? "active" : ""} onClick={() => setView("all")}>
          All Trails
        </button>
        {currentUser && (
          <button type="button" className={view === "favorites" ? "active" : ""} onClick={() => setView("favorites")}>
            My Favorites
          </button>
        )}
      </div>

      {view === "all" && (
        <input
          type="text"
          placeholder="Search trails by name..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      )}

      {error && <p className="error">{error}</p>}
      {view === "favorites" && trails.length === 0 && <p className="hint">No favorites yet.</p>}

      <ul className="trail-list">
        {trails.map((trail) => (
          <li key={trail.id} className="trail-card">
            <div className="trail-card-header">
              <strong>{trail.name}</strong>
              {currentUser && (
                <button
                  type="button"
                  className={favoriteIds.has(trail.id) ? "favorite-button active" : "favorite-button"}
                  disabled={busyTrailId === trail.id}
                  onClick={() => handleToggleFavorite(trail)}
                >
                  {favoriteIds.has(trail.id) ? "★ Favorited" : "☆ Favorite"}
                </button>
              )}
            </div>
            <p className="hint">
              {trail.region} · {formatDistance(trail.distance_m)} · {formatElevation(trail.elevation_gain_m)} gain
            </p>
            <div className="trail-card-rating">
              <StarRating value={trail.average_rating} />
              <span className="hint">
                {trail.average_rating !== null
                  ? `${trail.average_rating.toFixed(1)} (${trail.rating_count})`
                  : "No ratings yet"}
              </span>
            </div>
            {currentUser && (
              <div className="trail-card-rating">
                <span className="hint">Your rating:</span>
                <StarRating value={myRatings[trail.id] ?? null} onRate={(stars) => handleRate(trail, stars)} />
              </div>
            )}
            <button type="button" onClick={() => onPlanTrail(trail)}>
              Plan this trail
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
