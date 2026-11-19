import { useEffect, useRef, useState } from "react";
import CheckpointWeather, { ForecastDetails } from "./CheckpointWeather";
import RouteMap from "./RouteMap";
import "./TripResults.css";

const METERS_PER_MILE = 1609.344;

/**
 * Show the trip summary, map, and checkpoint cards with one shared selection
 * @param props Route in meters/seconds, rated checkpoints, weather summary, heading ref,
 * and onBackToPlanner callback for returning to the existing form
 * @returns Trip facts above the map, selectable cards, and supporting forecast details
 */
export default function TripResults(props) {
    const route = props.route;
    const checkpoints = props.checkpoints;
    const weatherSummary = props.weatherSummary;
    // Read the trip's start and finish times from the first and last checkpoints
    const departureETA = checkpoints[0]?.eta;
    const arrivalETA = checkpoints[checkpoints.length - 1]?.eta;
    // Remember the selected checkpoint and keep the list element available for scrolling
    const [selectedCheckpointSeq, setSelectedCheckpointSeq] = useState(null);
    const listRef = useRef(null);

    /**
     * Select a checkpoint in both views and scroll to its card when requested
     * @param seq Zero-based checkpoint sequence shared by markers and cards
     * @param scrollToCard True for map clicks and summary links; defaults to false for card clicks
     * @returns Nothing; updates React selection and may scroll the list (or page on phones)
     */
    function selectCheckpoint(seq, scrollToCard = false) {
        setSelectedCheckpointSeq(seq);
        if (!scrollToCard) return;

        const list = listRef.current;
        const card = list?.querySelector("#checkpoint-" + seq);
        if (!card) return;
        // Skip the scrolling animation if the user prefers reduced motion
        const behavior = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth";

        // Scroll just the list on desktop, or bring the card into the page view on smaller screens
        if (getComputedStyle(list).overflowY === "auto") {
            const cardTop = card.getBoundingClientRect().top - list.getBoundingClientRect().top;
            list.scrollTo({ top: list.scrollTop + cardTop, behavior });
        } else {
            card.scrollIntoView({ block: "nearest", behavior });
        }
    }

    // When a checkpoint link or browser history changes, select the checkpoint named in the URL
    useEffect(function () {
        function selectLinkedCheckpoint() {
            const checkpoint = checkpoints.find(function (item) {
                return window.location.hash === "#checkpoint-" + item.seq;
            });
            if (checkpoint) selectCheckpoint(checkpoint.seq, true);
            else setSelectedCheckpointSeq(null);
        }
        selectLinkedCheckpoint();
        window.addEventListener("hashchange", selectLinkedCheckpoint);
        window.addEventListener("popstate", selectLinkedCheckpoint);
        return function () {
            // Stop listening when these trip results are removed or replaced
            window.removeEventListener("hashchange", selectLinkedCheckpoint);
            window.removeEventListener("popstate", selectLinkedCheckpoint);
        };
    }, [checkpoints]);

    return (
        <section className="trip-results" aria-labelledby="trip-results-title">
            <div className="results-layout">
                <div className="panel results-map">
                    <header className="results-page-header">
                        {/* Let App focus this heading and handle the return button */}
                        <h1 id="trip-results-title" ref={props.headingRef} tabIndex={-1}>Trip results</h1>
                        <button type="button" onClick={props.onBackToPlanner}>Back to planner</button>
                    </header>
                    <div className="route-summary">
                        <h2 className="visually-hidden" id="route-summary-title">Route summary</h2>
                        {/* Show miles, minutes, arrival, and worst weather using the returned trip data */}
                        <dl className="route-totals">
                            <div>
                                <dt>Distance</dt>
                                <dd>{(route.distance_m / METERS_PER_MILE).toFixed(1)} miles</dd>
                            </div>
                            <div>
                                <dt>Estimated time</dt>
                                <dd>{Math.round(route.duration_s / 60)} minutes</dd>
                            </div>
                            <div>
                                <dt>Arrival</dt>
                                <dd><time dateTime={arrivalETA}>{formatTripTime(arrivalETA, departureETA)}</time></dd>
                            </div>
                            <div className="summary-weather">
                                <dt>Worst known weather</dt>
                                <dd>
                                    <strong className={"severity severity-" + (weatherSummary?.severity ?? "unknown")}>
                                        {weatherSummary?.severity_label ?? "Unknown"}
                                    </strong>
                                    {/* Include a checkpoint link only when the summary identifies a worst checkpoint */}
                                    {weatherSummary?.worst_checkpoint_seq != null && (
                                        <a
                                            href={"#checkpoint-" + weatherSummary.worst_checkpoint_seq}
                                            onClick={function (event) {
                                                // Update the link and scroll the list ourselves so the desktop page stays still
                                                event.preventDefault();
                                                const seq = weatherSummary.worst_checkpoint_seq;
                                                if (window.location.hash !== "#checkpoint-" + seq) {
                                                    window.history.pushState(null, "", "#checkpoint-" + seq);
                                                }
                                                selectCheckpoint(seq, true);
                                            }}
                                        >
                                            Checkpoint {weatherSummary.worst_checkpoint_seq + 1}
                                        </a>
                                    )}
                                </dd>
                            </div>
                        </dl>
                        {/* Include separate Drive and Hike summaries only for a combined trip */}
                        {route.legs && (
                            <ul className="trip-legs" aria-label="Trip sections">
                                {route.legs.map(function (leg) {
                                    return (
                                        <li className={"trip-leg " + leg.mode} key={leg.mode}>
                                            <strong>{leg.label}</strong> {Math.round(leg.duration_s / 60)} min
                                            {" · "}{leg.mode === "driving" ? "Trailhead" : "Finish"}{" "}
                                            <time dateTime={leg.arrival_at}>{formatTripTime(leg.arrival_at, departureETA)}</time>
                                        </li>
                                    );
                                })}
                            </ul>
                        )}
                        {/* Show unknown-weather counts when at least one checkpoint has no known rating */}
                        {weatherSummary?.unknown_checkpoints > 0 && (
                            <p className="summary-warning">
                                {weatherSummary.unknown_checkpoints} {weatherSummary.unknown_checkpoints === 1 ? "checkpoint" : "checkpoints"} with unknown weather
                            </p>
                        )}
                        {/* Show incomplete-data counts when at least one known rating uses partial data */}
                        {weatherSummary?.partial_checkpoints > 0 && (
                            <p className="summary-warning">
                                {weatherSummary.partial_checkpoints} {weatherSummary.partial_checkpoints === 1 ? "checkpoint" : "checkpoints"} with incomplete data
                            </p>
                        )}
                    </div>
                    {/* Give the map the shared selection and a callback that also scrolls to the matching card */}
                    <RouteMap
                        route={route}
                        checkpoints={checkpoints}
                        selectedCheckpointSeq={selectedCheckpointSeq}
                        onSelectCheckpoint={function (seq) { selectCheckpoint(seq, true); }}
                    />
                </div>

                <section className="panel results-panel" aria-labelledby="checkpoints-title">
                    <h2 id="checkpoints-title">Checkpoints</h2>
                    <p className="hint">Select a card or map marker · local arrival times</p>
                    <ol className="checkpoint-list" ref={listRef} tabIndex={0} aria-label="Checkpoint weather">
                        {/* Create one card per checkpoint and highlight the currently selected one */}
                        {checkpoints.map(function (checkpoint) {
                            const checkpointArrival = new Date(checkpoint.eta);
                            const isSelected = selectedCheckpointSeq === checkpoint.seq;
                            return (
                                <li
                                    className="checkpoint-card"
                                    key={checkpoint.seq}
                                    id={"checkpoint-" + checkpoint.seq}
                                    data-selected={isSelected}
                                    onClick={function () { selectCheckpoint(checkpoint.seq); }}
                                >
                                    <div className="checkpoint-card-header">
                                        <h3>
                                            {/* Let mouse and keyboard users select this card and its matching map marker */}
                                            <button
                                                type="button"
                                                className="checkpoint-select"
                                                aria-label={"Select checkpoint " + (checkpoint.seq + 1) + ", arrive " + formatTripTime(checkpoint.eta, departureETA)}
                                                aria-pressed={isSelected}
                                                onClick={function () { selectCheckpoint(checkpoint.seq); }}
                                            >
                                                <span className="checkpoint-number">{checkpoint.seq + 1}</span>
                                                <span className="checkpoint-arrival">
                                                    Arrive <time dateTime={checkpoint.eta}>{formatTripTime(checkpoint.eta, departureETA)}</time>
                                                </span>
                                            </button>
                                        </h3>
                                        <span className="checkpoint-distance">
                                            {(checkpoint.cumulative_distance_m / METERS_PER_MILE).toFixed(1)} mi
                                        </span>
                                    </div>
                                    {/* Name the driving or hiking section when this is a combined trip */}
                                    {checkpoint.leg_label && <p className={"checkpoint-leg " + checkpoint.mode}>{checkpoint.leg_label}</p>}
                                    <CheckpointWeather weather={checkpoint.weather} />
                                    {/* Keep exact times, coordinates, and original readings available inside the expandable details */}
                                    <details className="checkpoint-details">
                                        <summary>Details &amp; forecast window</summary>
                                        <div className="checkpoint-position">
                                            <p>Arrival: {checkpointArrival.toLocaleString()}</p>
                                            <p>Latitude: {checkpoint.lat.toFixed(5)}, Longitude: {checkpoint.lon.toFixed(5)}</p>
                                            <p>Time since departure: {(checkpoint.offset_s / 60).toFixed(1)} minutes</p>
                                        </div>
                                        <ForecastDetails weather={checkpoint.weather} />
                                    </details>
                                </li>
                            );
                        })}
                    </ol>
                </section>
            </div>

            {/* Keep provider credits and the shared forecast explanation below the two panels */}
            <footer className="data-sources">
                <div>
                    <p>Route data from openrouteservice / HeiGIT · © OpenStreetMap contributors · Weather data from Open-Meteo</p>
                </div>
                <details className="forecast-explainer">
                    <summary>About these forecasts</summary>
                    <p>Times use your browser's local timezone. Each checkpoint shows its worst known reading from three forecasts around its rounded arrival time: fifteen minutes before, at, and fifteen minutes after</p>
                    <p>Precipitation is the amount in the preceding fifteen minutes. Fifteen-minute values may include interpolation from hourly data</p>
                    <p>Ratings use the project's default weather rules. Expand a checkpoint to see its precise arrival, selected forecast, data retrieval time, and original readings</p>
                    {route.legs && <p>The hike starts immediately at the drive's arrival, with no transfer or rest time. Each section has its own fifteen-minute checkpoints. Drive arrival and hike start both appear because their weather rules differ. Routes may snap to slightly different points near the trailhead</p>}
                </details>
            </footer>
        </section>
    );
}

/**
 * Show a short local time, adding a date when a trip reaches a different calendar day
 * @param eta UTC arrival text, or a missing value when the trip has no checkpoints
 * @param departureETA UTC text for the first checkpoint, used to detect an overnight trip
 * @returns Local hours/minutes, a time with month/day for another day, or Unavailable
 */
function formatTripTime(eta, departureETA) {
    // Show an unavailable label when no arrival time was supplied
    if (!eta) return "Unavailable";
    const arrival = new Date(eta);
    const time = arrival.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    // Add month and day when the arrival falls on a different local date from departure
    if (departureETA && arrival.toDateString() !== new Date(departureETA).toDateString()) {
        return time + " · " + arrival.toLocaleDateString([], { month: "short", day: "numeric" });
    }
    return time;
}
