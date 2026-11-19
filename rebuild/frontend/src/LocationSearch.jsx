import { useEffect, useRef, useState } from "react";

/**
 * Search for place names and pass the chosen location back to the form
 * @param props A location label and an onSelect callback accepting a named place with lat/lon degrees
 * @returns Search controls and buttons for matching place labels
 */
export default function LocationSearch(props) {
    // Remember the typed search, returned places, feedback, and whether a search is running
    const [query, setQuery] = useState("");
    const [places, setPlaces] = useState([]);
    const [message, setMessage] = useState("");
    const [isSearching, setIsSearching] = useState(false);

    // Keep the active request so we can cancel it and ignore results from an older search
    const requestRef = useRef(null);
    useEffect(function () {
        return function () {
            // Cancel an unfinished search when this component is removed
            requestRef.current?.abort();
            requestRef.current = null;
        };
    }, []);

    function handleQueryChange(event) {
        // When the text changes, cancel the old search and clear its results and message
        requestRef.current?.abort();
        requestRef.current = null;
        setQuery(event.target.value);
        setPlaces([]);
        setMessage("");
        setIsSearching(false);
    }

    async function handleSearch() {
        // Remove outside spaces and require at least two characters before searching
        const searchText = query.trim();
        if (searchText.length < 2) {
            setMessage("Enter at least two characters to search");
            return;
        }

        // Cancel any previous request and show that this new search is running
        requestRef.current?.abort();
        const controller = new AbortController();
        requestRef.current = controller;
        setPlaces([]);
        setMessage("Searching...");
        setIsSearching(true);

        try {
            // Put the search text in the URL safely, including spaces and special characters
            const params = new URLSearchParams({ q: searchText });
            const response = await fetch("/api/places/search?" + params, { signal: controller.signal });
            const contentType = response.headers.get("content-type");
            // Reject an unexpected page response instead of trying to read it as place data
            if (!contentType?.includes("application/json")) {
                throw new Error("Expected JSON from the place search service");
            }
            const result = await response.json();
            // Show the backend's error message if the request did not succeed
            if (!response.ok) {
                const detail = typeof result.detail === "string" ? result.detail : "Could not search for places";
                throw new Error(detail);
            }
            if (!Array.isArray(result)) {
                throw new Error("The place search service returned unreadable results");
            }

            // Only the latest active search is allowed to replace the displayed results
            if (requestRef.current !== controller) return;
            setPlaces(result);
            setMessage(result.length === 0 ? "No matches found — try a town, state, or fuller address" : "Choose a result to fill the coordinates");
        } catch (error) {
            // Ignore cancelled or outdated searches and show other search errors
            if (requestRef.current !== controller || error.name === "AbortError") return;
            setMessage(error.message);
        } finally {
            // Finish the loading state only if this is still the current search
            if (requestRef.current === controller) {
                requestRef.current = null;
                setIsSearching(false);
            }
        }
    }

    function handleSelect(place) {
        // Tell the parent which place the user selected
        props.onSelect(place);
        // Clear the search controls now that the chosen location is stored by the form
        setQuery("");
        setPlaces([]);
        setMessage("");
    }

    function handleKeyDown(event) {
        if (event.key === "Enter") {
            // Make Enter search for places without submitting the whole trip
            event.preventDefault();
            handleSearch();
        }
    }

    return (
        <div className="place-search">
            <label>
                <span className="visually-hidden">{props.label} place or address</span>
                <input type="text" value={query} maxLength={200}
                    onChange={handleQueryChange} onKeyDown={handleKeyDown}
                    placeholder="For example: Montrose, CO" />
            </label>
            <button type="button" onClick={handleSearch} disabled={isSearching}>
                {isSearching ? "Searching..." : "Search " + props.label.toLowerCase()}
            </button>
            <p role="status">{message}</p>
            {/* Include the result list only when the search returned places */}
            {places.length > 0 && (
                <ul className="place-search-results" aria-label={props.label + " search results"}>
                    {/* Make one choice button for each returned place */}
                    {places.map(function (place, index) {
                        return (
                            <li key={index}>
                                <button type="button" onClick={function () { handleSelect(place); }}>
                                    {place.label}
                                </button>
                            </li>
                        );
                    })}
                </ul>
            )}
        </div>
    );
}
