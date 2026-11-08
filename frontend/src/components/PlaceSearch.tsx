/** Search places after a typing pause and report a selected result. */
import { useEffect, useRef, useState } from "react";
import { searchPlaces } from "../api/geocode";
import type { Place } from "../api/geocode";

interface PlaceSearchProps {
  placeholder: string;
  onSelect: (place: Place) => void;
}

/** Show place/address suggestions with keyboard-accessible result buttons (FR-1, NFR-14). */
export function PlaceSearch({ placeholder, onSelect }: PlaceSearchProps) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Cleanup prevents an older response from replacing results for a newer query.
    // Background: CODE_NOTES.md#debounced-search-a-cancelled-flag-in-the-effects-own-cleanup.
    let cancelled = false;
    // Wait 300 ms after the latest edit before requesting suggestions.
    const timeout = setTimeout(() => {
      searchPlaces(query)
        .then((places) => {
          if (!cancelled) setResults(places);
        })
        .catch(() => {
          if (!cancelled) setResults([]); // A failed search leaves manual coordinate entry available.
        });
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(timeout);
    };
  }, [query]);

  /** Store the edited search text and open suggestions while the search effect loads results. */
  function handleQueryChange(nextQuery: string) {
    setQuery(nextQuery);
    setOpen(true);
  }

  /** Report the selected place, show its label in the input, and close suggestions. */
  function handlePlaceSelect(place: Place) {
    onSelect(place);
    setQuery(place.label);
    setOpen(false);
  }

  /** Close suggestions when focus leaves the widget; tabbing to a result keeps it open. */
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
        onChange={(event) => handleQueryChange(event.target.value)}
        onFocus={() => setOpen(true)}
      />
      {open && results.length > 0 && (
        <ul className="place-search-results">
          {results.map((place) => (
            <li key={`${place.lat},${place.lon}`}>
              {/* Click supports mouse and keyboard activation; see CODE_NOTES.md#keyboard-accessibility. */}
              <button
                type="button"
                className="place-search-result"
                onClick={() => handlePlaceSelect(place)}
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
