import { useEffect, useRef, useState } from "react";
import { searchPlaces } from "../api/geocode";
import type { Place } from "../api/geocode";

interface PlaceSearchProps {
  placeholder: string;
  onSelect: (place: Place) => void;
}

// Used twice (origin, destination) -- a real second usage from the start,
// not speculative reuse, so it's its own component rather than inlined.
export function PlaceSearch({ placeholder, onSelect }: PlaceSearchProps) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // found via external audit: clearing the debounce *timer* on a new
    // keystroke doesn't cancel a request that's already in flight -- if an
    // earlier, slower search (e.g. "Denver") resolves after a later,
    // faster one (e.g. "Boulder"), it would overwrite the newer results
    // with stale ones. `cancelled` is this effect run's own closure
    // variable; React calls this cleanup before the *next* run starts, so
    // only the most recent request's result actually gets applied.
    let cancelled = false;
    // debounced: data-sources.md calls this out specifically -- ORS's
    // geocoding quota is shared with routing, so a request per keystroke
    // would waste it fast
    const timeout = setTimeout(() => {
      searchPlaces(query)
        .then((places) => {
          if (!cancelled) setResults(places);
        })
        .catch(() => {
          if (!cancelled) setResults([]); // search is a nice-to-have; a failed lookup shouldn't block typing coordinates directly
        });
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(timeout);
    };
  }, [query]);

  // Closes the dropdown only when focus leaves the whole widget, not when
  // it moves *within* it (e.g. Tab-ing from the input into a result
  // button). Without this, closing on every blur would unmount a result
  // button the instant Tab moved focus toward it, making it unreachable
  // by keyboard at all -- the opposite of what NFR-14 needs.
  function handleBlur(event: React.FocusEvent<HTMLDivElement>) {
    if (!containerRef.current?.contains(event.relatedTarget as Node | null)) {
      setOpen(false);
    }
  }

  return (
    <div className="place-search" ref={containerRef} onBlur={handleBlur}>
      <input
        type="text"
        placeholder={placeholder}
        value={query}
        onChange={(e) => {
          setQuery(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
      />
      {open && results.length > 0 && (
        <ul className="place-search-results">
          {results.map((place) => (
            <li key={`${place.lat},${place.lon}`}>
              {/* a real <button>, not a <li onMouseDown> -- keyboard-
                  focusable and Enter/Space-activatable (NFR-14, found via
                  external audit). Selection lives in onClick, which fires
                  for both a mouse click and a keyboard Enter/Space --
                  onMouseDown alone (an earlier version of this fix) would
                  NOT have fired on keyboard activation, since a keyboard-
                  triggered click skips mousedown entirely. */}
              <button
                type="button"
                className="place-search-result"
                onClick={() => {
                  onSelect(place);
                  setQuery(place.label);
                  setOpen(false);
                }}
              >
                {place.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
