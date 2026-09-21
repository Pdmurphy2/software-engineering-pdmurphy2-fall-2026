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

// FR-61/62/64/65/66/67: search the curated catalog, see distance/elevation/
// rating, rate and favorite (both require being signed in), view your own
// favorites. Deliberately its own component/state, not lifted into
// App.tsx -- that file already carries the trip form, auth bar, map, and
// two result views.
export function TrailCatalog({ currentUser, onPlanTrail }: TrailCatalogProps) {
  const [view, setView] = useState<"all" | "favorites">("all");
  const [query, setQuery] = useState("");
  const [trails, setTrails] = useState<Trail[]>([]);
  const [favoriteIds, setFavoriteIds] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [busyTrailId, setBusyTrailId] = useState<string | null>(null);
  // the backend only returns the *average* rating, not "what did I rate
  // this" -- tracked locally so the "Your rating" widget reflects a
  // just-submitted click instead of always looking empty/unresponsive.
  // Resets on reload -- an accepted, deliberate gap for this scope, not a bug
  const [myRatings, setMyRatings] = useState<Record<string, number>>({});

  // mirrors currentUser so handleRate/handleToggleFavorite below can tell,
  // after an await, whether the account is still the one that started the
  // request -- found via a third external-audit pass: a slow rate/favorite
  // request begun under account A could still land after B signed in,
  // showing A's rating/favorite as B's. A plain closure over `currentUser`
  // can't answer that (it's frozen at the render that created the handler);
  // this ref always reads the live value.
  const currentUserRef = useRef(currentUser);
  useEffect(() => {
    currentUserRef.current = currentUser;
  }, [currentUser]);

  // the favorites *list* (for "My Favorites") vs the favorite *id set*
  // (for showing the right button state in "All Trails" too) are both
  // driven by the same GET /me/favorites -- re-fetched whenever the signed-
  // in user changes, so logging in/out keeps this in sync
  useEffect(() => {
    // found via external audit: myRatings was keyed only by trail id, not
    // by user -- if account A rated a trail, logged out, and account B
    // logged in without a page reload, B would see A's rating displayed
    // as their own. Reset it on every account change (including to/from
    // signed-out), not just on unmount.
    setMyRatings({});

    if (!currentUser) {
      setFavoriteIds(new Set());
      // the "My Favorites" tab is gone once signed out, but `view` itself
      // doesn't reset on its own -- without this, a still-"favorites" view
      // survives a logout and the list effect below keeps calling
      // listFavorites() for an anonymous user, 401ing on every keystroke
      setView("all");
      return;
    }
    // found via a fourth external-audit pass: this request had no
    // cancellation guard, unlike the debounced list effect right below it.
    // Account A's listFavorites() could still resolve after A logged out
    // and B signed in, applying A's favorites as B's -- and from there,
    // clicking a button whose state now lies (shows "favorited" for a
    // trail B never favorited) would send an unfavorite request instead
    // of a favorite one. Same cancelled-flag pattern as the search effect
    // below -- a different idiom from handleRate/handleToggleFavorite's
    // currentUserRef check above on purpose, not by accident: those are
    // plain event handlers with no natural "this run is superseded"
    // signal, so they compare against a live ref; this is an *effect*
    // keyed on [currentUser], where React already calls this cleanup
    // before the next run starts, making a run-scoped closure flag both
    // sufficient and the more idiomatic fit (matches the sibling effect).
    let cancelled = false;
    listFavorites()
      .then((favorites) => {
        if (!cancelled) setFavoriteIds(new Set(favorites.map((t) => t.id)));
      })
      .catch(() => {
        if (!cancelled) setFavoriteIds(new Set());
      });
    return () => {
      cancelled = true;
    };
  }, [currentUser]);

  // debounced search against the real catalog endpoint (FR-61), same
  // pattern as PlaceSearch -- except "My Favorites" always shows the
  // full favorites list regardless of what's typed, so a search doesn't
  // quietly hide trails you've already favorited
  useEffect(() => {
    // same stale-response guard as PlaceSearch (found via external audit)
    // -- clearing the debounce timer doesn't cancel a request already in
    // flight, so a slower earlier search could otherwise overwrite a
    // faster later one's results
    let cancelled = false;
    const timeout = setTimeout(() => {
      const request = view === "favorites" ? listFavorites() : listTrails(query);
      request
        .then((result) => {
          if (!cancelled) setTrails(result);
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

  async function handleRate(trail: Trail, stars: number) {
    const csrfToken = getCookie("csrf_token");
    if (!csrfToken) return; // not actually signed in (or cookie unreadable) -- button is hidden in that case anyway
    const requestedBy = currentUser;
    setBusyTrailId(trail.id);
    setError(null);
    try {
      const updated = await rateTrail(trail.id, stars, csrfToken);
      // found via a third external-audit pass: without this check, a slow
      // rate request begun under one account could still land after a
      // different account signed in, showing the first account's rating
      // as the second's
      if (currentUserRef.current?.id !== requestedBy?.id) return;
      setTrails((current) => current.map((t) => (t.id === updated.id ? updated : t)));
      setMyRatings((current) => ({ ...current, [trail.id]: stars }));
    } catch (err) {
      if (currentUserRef.current?.id !== requestedBy?.id) return;
      setError(err instanceof TrailsError ? `${err.code}: ${err.message}` : String(err));
    } finally {
      // unconditional, not account-gated: the account-change effect above
      // already resets favoriteIds/myRatings on its own, but nothing else
      // would ever clear busyTrailId for this trail if this were skipped --
      // same reasoning as App.tsx's setLoading(false) in handleSubmit
      setBusyTrailId(null);
    }
  }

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
        // same account-change guard as handleRate above
        if (currentUserRef.current?.id !== requestedBy?.id) return;
        setFavoriteIds((current) => {
          const next = new Set(current);
          next.delete(trail.id);
          return next;
        });
        // not redundant with the list effect above: nothing in that
        // effect's deps (query/view/currentUser) changes just from
        // unfavoriting, so without this the trail would keep showing here
        // until something unrelated (a tab switch, a new search) happened
        // to re-trigger a refetch
        if (view === "favorites") setTrails((current) => current.filter((t) => t.id !== trail.id));
      } else {
        await favoriteTrail(trail.id, csrfToken);
        if (currentUserRef.current?.id !== requestedBy?.id) return;
        setFavoriteIds((current) => new Set(current).add(trail.id));
      }
    } catch (err) {
      if (currentUserRef.current?.id !== requestedBy?.id) return;
      setError(err instanceof TrailsError ? `${err.code}: ${err.message}` : String(err));
    } finally {
      // unconditional -- same reasoning as handleRate's finally above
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
