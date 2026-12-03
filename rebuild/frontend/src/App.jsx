import { useEffect, useRef, useState } from "react";

import TripForm from "./TripForm";
import TripResults from "./TripResults";
import { planTrip } from "./planTrip";
import "./App.css";

// Show the planner and manage the trip results page
export default function App() {
    // Remember which page is open, starting with the current URL
    const [page, setPage] = useState(pageFromURL);
    // Check whether the current page is results
    const isResultsPage = page === "results";
    // Keep references to the headings so we can focus them after switching pages
    const plannerHeadingRef = useRef(null);
    const resultsHeadingRef = useRef(null);

    // Remember the progress or error message shown in the form
    const [message, setMessage] = useState("");

    // Remember the completed plan and whether planning is running
    const [route, setRoute] = useState(null);
    const [checkpoints, setCheckpoints] = useState([]);
    const [weatherSummary, setWeatherSummary] = useState(null);
    const [isSubmitting, setIsSubmitting] = useState(false);

    // When browser Back or Forward changes the URL, update the page shown by React
    useEffect(function () {
        // Read the new URL and update the current page
        function handleHistoryChange() {
            setPage(pageFromURL());
        }
        window.addEventListener("popstate", handleHistoryChange);
        return function () {
            // Stop listening when this effect is removed
            window.removeEventListener("popstate", handleHistoryChange);
        };
    }, []);

    // When the page changes, update the tab title, scroll to the top, and focus its heading
    useEffect(function () {
        document.title = isResultsPage ? "Trip results | Route Weather Planner" : "Route Weather Planner";
        window.scrollTo(0, 0);
        const heading = isResultsPage ? resultsHeadingRef.current : plannerHeadingRef.current;
        heading?.focus({ preventScroll: true });
    }, [isResultsPage]);

    // Change the browser URL and show the requested page
    function navigateTo(nextPage) {
        const path = nextPage === "results" ? "/results" : "/";
        if (window.location.pathname !== path || window.location.hash) {
            // Add a history entry without reloading, clearing any checkpoint link in the URL
            window.history.pushState(null, "", path);
        }
        // Tell React which page to display
        setPage(nextPage);
    }

    // Return to the planner with the current form inputs
    function goBackToPlanner() {
        navigateTo("planner");
    }

    // Plan the trip using the values collected by TripForm
    async function submitTrip(tripInputs) {
        // Clear the previous results and show that planning has started
        setMessage("Finding a route...");
        setRoute(null);
        setCheckpoints([]);
        setWeatherSummary(null);
        setIsSubmitting(true);

        try {
            // Wait for the completed plan and let planTrip update the progress message
            // For Drive + hike, the hike starts at the drive's exact arrival time
            const result = await planTrip(tripInputs, setMessage);

            // Save the completed plan so the results component can display it
            console.log("Returned route:", result.route);
            setRoute(result.route);
            setCheckpoints(result.checkpoints);
            setWeatherSummary(result.weather_summary);
            // Clear the progress message and open the results page
            setMessage("");
            navigateTo("results");
        }
        catch (error) {
            // If planning fails, show the error and stay on the planner
            console.error("Trip submission failed:", error);
            setMessage(error.message);
        } finally {
            // Mark planning as finished so another submission is allowed
            setIsSubmitting(false);
        }
    }

    // Describe the page using the current state
    return (
        <main className="app">
            {/* Display the app header when we're on the planner */}
            {!isResultsPage && (
                <header className="app-header">
                    <h1 ref={plannerHeadingRef} tabIndex={-1}>Route Weather Planner</h1>
                    <p>Plan a drive or hike and check the weather along your route</p>
                </header>
            )}
            {/* Hide the planner on results while keeping its inputs, pins, and map view for when we return */}
            <section className="planner-workspace" aria-label="Trip planner" hidden={isResultsPage}>
                <TripForm
                    submitTrip={submitTrip}
                    isSubmitting={isSubmitting}
                    message={message}
                />
            </section>

            {/* Include the results section when isResultsPage is true */}
            {isResultsPage && (
                <section className="results-page" aria-labelledby="trip-results-title">
                    {/* Show the saved trip when a route exists, or show a message explaining that no trip is stored */}
                    {route !== null ? (
                        <TripResults
                            route={route}
                            checkpoints={checkpoints}
                            weatherSummary={weatherSummary}
                            headingRef={resultsHeadingRef}
                            goBackToPlanner={goBackToPlanner}
                        />
                    ) : (
                        <div className="panel">
                            <div className="results-page-header">
                                <h1 id="trip-results-title" ref={resultsHeadingRef} tabIndex={-1}>Trip results</h1>
                                <button type="button" onClick={goBackToPlanner}>Back to planner</button>
                            </div>
                            <h2>No trip to display</h2>
                            <p>Return to the planner and submit a trip to see its route and weather</p>
                        </div>
                    )}
                </section>
            )}
        </main>
    );
}

// Choose the page from the URL path so checkpoint links stay on the results page
function pageFromURL() {
    return window.location.pathname === "/results" ? "results" : "planner";
}
