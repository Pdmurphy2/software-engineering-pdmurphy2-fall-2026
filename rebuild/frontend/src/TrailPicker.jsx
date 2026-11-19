import { useEffect, useRef, useState } from "react";

const METERS_PER_MILE = 1609.344;
const FEET_PER_METER = 3.28084;

/**
 * Show our trail catalog and pass the chosen trail back to TripForm
 * @param props selectedTrail is a catalog entry or null for custom locations
 * onSelect receives a trail with named trailhead/destination points, or null to use custom locations
 * @returns An optional chooser with recorded one-way miles and elevation gain in feet
 */
export default function TrailPicker(props) {
    // Remember the catalog, filter text, loading/error state, and retry requests
    const [trails, setTrails] = useState([]);
    const [query, setQuery] = useState("");
    const [isLoading, setIsLoading] = useState(true);
    const [errorMessage, setErrorMessage] = useState("");
    const [retryCount, setRetryCount] = useState(0);
    // Keep the actual details element so we can close it after a choice
    const detailsRef = useRef(null);

    // Load trails when this chooser appears or Retry is clicked, cancelling old requests during cleanup
    useEffect(function () {
        const controller = new AbortController();
        async function loadTrails() {
            setIsLoading(true);
            setErrorMessage("");
            try {
                // Ask our backend for the catalog stored in PostgreSQL
                const response = await fetch("/api/trails", { signal: controller.signal });
                // Check the response format before reading the returned data
                if (!response.headers.get("content-type")?.includes("application/json")) {
                    throw new Error("Expected JSON from the trail catalog");
                }
                const result = await response.json();
                // Display request failures rather than treating an error response as a trail list
                if (!response.ok) {
                    throw new Error(typeof result.detail === "string" ? result.detail : "Could not load trails");
                }
                if (!Array.isArray(result)) throw new Error("The trail catalog returned unreadable results");
                // Ignore results if this request was cancelled while we waited
                if (!controller.signal.aborted) setTrails(result);
            } catch (error) {
                if (!controller.signal.aborted) setErrorMessage(error.message);
            } finally {
                if (!controller.signal.aborted) setIsLoading(false);
            }
        }
        loadTrails();
        return function () { controller.abort(); };
    }, [retryCount]);

    function handleSelect(trail) {
        // Tell TripForm which trail was selected, or pass null for custom locations
        props.onSelect(trail);
        setQuery("");
        // Close the choices and move keyboard focus back to the visible summary
        detailsRef.current.open = false;
        detailsRef.current.querySelector("summary").focus();
    }

    // Keep only names containing the filter text, ignoring case and avoiding another server request
    const searchText = query.trim().toLowerCase();
    const matches = trails.filter(function (trail) { return trail.name.toLowerCase().includes(searchText); });

    return (
        <details className="trail-picker" ref={detailsRef}>
            {/* Show the selected trail name, or invite the user to choose a trail */}
            <summary>{props.selectedTrail ? props.selectedTrail.name : "Choose a trail (optional)"}</summary>
            {/* Include recorded miles and elevation gain only when a trail is selected */}
            {props.selectedTrail && (
                <p className="trail-description">
                    {props.selectedTrail.region} · {(props.selectedTrail.distance_m / METERS_PER_MILE).toFixed(1)} miles one way
                    {" · "}{Math.round(props.selectedTrail.elevation_gain_m * FEET_PER_METER)} ft elevation gain
                </p>
            )}
            {/* Show loading text, an error with Retry, or the available trail choices */}
            {isLoading ? <p role="status">Loading trails...</p> : errorMessage ? (
                <div className="trail-feedback">
                    <p role="status">{errorMessage}</p>
                    <button type="button" onClick={function () { setRetryCount(retryCount + 1); }}>Retry trails</button>
                </div>
            ) : (
                <div className="trail-choices">
                    <label>
                        <span className="visually-hidden">Filter trail names</span>
                        <input type="search" value={query} maxLength={100} placeholder="Filter trail names"
                            onChange={function (event) { setQuery(event.target.value); }}
                            onKeyDown={function (event) { if (event.key === "Enter") event.preventDefault(); }} />
                    </label>
                    {/* Explain an empty list or show a button for each matching trail */}
                    {matches.length === 0 ? <p role="status">{trails.length === 0 ? "No trails in the catalog yet" : "No matching trails"}</p> : (
                        <ul className="trail-options" aria-label="Trail choices">
                            {matches.map(function (trail) {
                                return (
                                    <li key={trail.id}>
                                        <button type="button" aria-label={trail.name}
                                            aria-pressed={props.selectedTrail?.id === trail.id}
                                            onClick={function () { handleSelect(trail); }}>
                                            <strong>{trail.name}</strong>
                                            <span>{trail.region}</span>
                                            <span>{(trail.distance_m / METERS_PER_MILE).toFixed(1)} mi one way · {Math.round(trail.elevation_gain_m * FEET_PER_METER)} ft gain</span>
                                        </button>
                                    </li>
                                );
                            })}
                        </ul>
                    )}
                </div>
            )}
            <p className="hint">Recorded one-way distances; the planned route may differ. You can also choose locations on the map</p>
            {/* Offer custom locations only when there is a catalog choice to clear */}
            {props.selectedTrail && (
                <button type="button" onClick={function () { handleSelect(null); }}>Use custom locations</button>
            )}
        </details>
    );
}
