import { useState } from "react";
import LocationFields from "./LocationFields";
import LocationMap from "./LocationMap";
import DepartureFields from "./DepartureFields";
import TrailPicker from "./TrailPicker";
import "./TripForm.css";

// Remember the form inputs and hand them to App when submitted
export default function TripForm(props) {
    // Keep coordinates as text while editing; planTrip converts them to numbers before sending JSON
    const [originLatitude, setOriginLatitude] = useState("");
    const [originLongitude, setOriginLongitude] = useState("");
    const [destinationLatitude, setDestinationLatitude] = useState("");
    const [destinationLongitude, setDestinationLongitude] = useState("");
    const [trailheadLatitude, setTrailheadLatitude] = useState("");
    const [trailheadLongitude, setTrailheadLongitude] = useState("");

    // Remember readable place names separately from their coordinates
    const [originLabel, setOriginLabel] = useState("");
    const [destinationLabel, setDestinationLabel] = useState("");
    const [trailheadLabel, setTrailheadLabel] = useState("");
    // Remember which location the next map click fills and where a search should center the map
    const [mapTarget, setMapTarget] = useState("origin");
    const [mapSearchPoint, setMapSearchPoint] = useState(null);
    // Remember the selected travel mode, catalog trail, and local departure time
    const [travelMode, setTravelMode] = useState("driving");
    const [selectedTrail, setSelectedTrail] = useState(null);
    const [departureLocal, setDepartureLocal] = useState("");
    // Drive + hike needs a trailhead and calls its final point Hike destination
    const isCombined = travelMode === "drive-hike";
    const destinationLabelText = isCombined ? "Hike destination" : "Destination";

    // ===================== Location handlers =================================

    // Use the chosen point as the trip's Start
    function updateStartCoordinates(place) {
        // A different driving start does not change the selected hiking trail
        if (!isCombined) setSelectedTrail(null);
        setOriginLatitude(String(place.lat));
        setOriginLongitude(String(place.lon));
        setOriginLabel(place.label ?? "Location selected on map");
    }

    // Replace the destination and clear any catalog choice that no longer matches
    function updateDestinationCoordinates(place) {
        setSelectedTrail(null);
        setDestinationLatitude(String(place.lat));
        setDestinationLongitude(String(place.lon));
        setDestinationLabel(place.label ?? "Location selected on map");
    }

    // Replace the trailhead and clear any catalog choice that no longer matches
    function updateTrailheadCoordinates(place) {
        setSelectedTrail(null);
        setTrailheadLatitude(String(place.lat));
        setTrailheadLongitude(String(place.lon));
        setTrailheadLabel(place.label ?? "Location selected on map");
    }

    // Save a chosen search result and ask the map to center on it
    function applySearchResult(endpoint, place) {
        updateLocationAndAdvance(endpoint, place);
        setMapSearchPoint({ lat: place.lat, lon: place.lon });
    }

    // Apply a map click to the location selected by the map buttons
    function setLocationFromMapClick(point) {
        updateLocationAndAdvance(mapTarget, point);
    }

    // Fill the named location and advance the map picker after Start or Trailhead
    function updateLocationAndAdvance(endpoint, point) {
        if (endpoint === "origin") {
            updateStartCoordinates(point);
            setMapTarget(isCombined ? "trailhead" : "destination");
        } else if (endpoint === "trailhead") {
            updateTrailheadCoordinates(point);
            setMapTarget("destination");
        } else {
            updateDestinationCoordinates(point);
        }
    }

    // Delete only the selected pin and prepare the map to replace that same point
    function clearLocationForPin(endpoint) {
        if (endpoint === "origin") {
            if (!isCombined) setSelectedTrail(null);
            setOriginLatitude("");
            setOriginLongitude("");
            setOriginLabel("");
        } 
        else if (endpoint === "trailhead") {
            setSelectedTrail(null);
            setTrailheadLatitude("");
            setTrailheadLongitude("");
            setTrailheadLabel("");
        } 
        else {
            setSelectedTrail(null);
            setDestinationLatitude("");
            setDestinationLongitude("");
            setDestinationLabel("");
        }
        setMapTarget(endpoint);
    }

    // Save one typed coordinate as text in degrees and clear any old place name
    function updateCoordinate(endpoint, coordinate, value) {
        // Editing the driving start of a combined trip keeps the selected hiking trail
        if (endpoint !== "origin" || !isCombined) setSelectedTrail(null);

        // Update the latitude or longitude of the location whose field changed
        if (endpoint === "origin") {
            if (coordinate === "latitude") setOriginLatitude(value);
            else setOriginLongitude(value);
            setOriginLabel("");
        } else if (endpoint === "trailhead") {
            if (coordinate === "latitude") setTrailheadLatitude(value);
            else setTrailheadLongitude(value);
            setTrailheadLabel("");
        } else {
            if (coordinate === "latitude") setDestinationLatitude(value);
            else setDestinationLongitude(value);
            setDestinationLabel("");
        }
    }

    // Keep existing locations in the right roles when the travel mode changes
    function handleTravelModeChange(event) {
        const nextMode = event.target.value;
        if (nextMode === "drive-hike") {
            if (travelMode === "hiking") {
                // Keep the hike's two endpoints and ask for a separate driving start
                setTrailheadLatitude(originLatitude);
                setTrailheadLongitude(originLongitude);
                setTrailheadLabel(originLabel);
                setOriginLatitude("");
                setOriginLongitude("");
                setOriginLabel("");
                setMapTarget("origin");
            } else {
                // The driving destination becomes the trailhead; the hike still needs an endpoint
                setTrailheadLatitude(destinationLatitude);
                setTrailheadLongitude(destinationLongitude);
                setTrailheadLabel(destinationLabel);
                setDestinationLatitude("");
                setDestinationLongitude("");
                setDestinationLabel("");
                if (originLatitude === "" || originLongitude === "") setMapTarget("origin");
                else setMapTarget(destinationLatitude === "" || destinationLongitude === "" ? "trailhead" : "destination");
            }
        } else if (isCombined) {
            if (nextMode === "driving") {
                // Keep the driving section by making its trailhead the destination
                setDestinationLatitude(trailheadLatitude);
                setDestinationLongitude(trailheadLongitude);
                setDestinationLabel(trailheadLabel);
                setSelectedTrail(null);
            } else {
                // Keep the hiking section by making its trailhead the start
                setOriginLatitude(trailheadLatitude);
                setOriginLongitude(trailheadLongitude);
                setOriginLabel(trailheadLabel);
            }
            setMapTarget("destination");
        } else {
            setSelectedTrail(null);
        }
        setTravelMode(nextMode);
    }

    // Use the chosen trail's hiking endpoints while keeping a combined trip's driving start
    function applyCatalogTrail(trail) {
        setSelectedTrail(trail);
        if (trail === null) return; // Current coordinates remain available for a custom trip

        if (isCombined) {
            setTrailheadLatitude(String(trail.trailhead.lat));
            setTrailheadLongitude(String(trail.trailhead.lon));
            setTrailheadLabel(trail.name + " trailhead");
        } 
        else {
            setOriginLatitude(String(trail.trailhead.lat));
            setOriginLongitude(String(trail.trailhead.lon));
            setOriginLabel(trail.name + " trailhead");
        }
        setDestinationLatitude(String(trail.destination.lat));
        setDestinationLongitude(String(trail.destination.lon));
        setDestinationLabel(trail.name + " hiking destination");
        setMapTarget(isCombined && (originLatitude === "" || originLongitude === "") ? "origin" : "destination");
        const bounds = [trail.trailhead, trail.destination];
        // Include a valid driving start when asking the map to show the selected trail
        if (isCombined && originLatitude !== "" && originLongitude !== ""
            && Math.abs(Number(originLatitude)) <= 90 && Math.abs(Number(originLongitude)) <= 180) {
            bounds.push({ lat: Number(originLatitude), lon: Number(originLongitude) });
        }
        setMapSearchPoint({ bounds });
    }

    // Send the current trip inputs to App
    function handleSubmit(event) {
        // Handle submission in JavaScript instead of letting the browser reload the page
        event.preventDefault();
        // Hand the current inputs to App, including a trailhead only for Drive + hike
        props.submitTrip({
            origin: { lat: originLatitude, lon: originLongitude },
            destination: { lat: destinationLatitude, lon: destinationLongitude },
            ...(isCombined ? { trailhead: { lat: trailheadLatitude, lon: trailheadLongitude } } : {}),
            mode: travelMode,
            departureLocal,
        });
    }

    // ===================== Display ============================================

    return (
        <form className="planner-layout" onSubmit={handleSubmit}>
            {/* Show the map and let the user choose which location a click will fill */}
            <section className="trip-form planner-map" aria-labelledby="location-map-title">
                <h2 className="visually-hidden" id="location-map-title">Choose locations on the map</h2>
                <div className="map-choices" role="group" aria-label="Choose which location the map sets">
                    <label className="map-choice">
                        <input type="radio" name="map-target" value="origin" checked={mapTarget === "origin"}
                            aria-label="Set start on map" onChange={function (event) { setMapTarget(event.target.value); }} /> Start
                    </label>
                    {/* Include the Trailhead map button only for Drive + hike */}
                    {isCombined && (
                        <label className="map-choice">
                            <input type="radio" name="map-target" value="trailhead" checked={mapTarget === "trailhead"}
                                aria-label="Set trailhead on map" onChange={function (event) { setMapTarget(event.target.value); }} /> Trailhead
                        </label>
                    )}
                    <label className="map-choice">
                        <input type="radio" name="map-target" value="destination" checked={mapTarget === "destination"}
                            aria-label={"Set " + destinationLabelText.toLowerCase() + " on map"}
                            onChange={function (event) { setMapTarget(event.target.value); }} /> {destinationLabelText}
                    </label>
                </div>
                {/* Give the map the current coordinates and callbacks for placing, moving, or deleting pins */}
                <LocationMap
                    originLatitude={originLatitude} originLongitude={originLongitude}
                    destinationLatitude={destinationLatitude} destinationLongitude={destinationLongitude}
                    trailheadLatitude={trailheadLatitude} trailheadLongitude={trailheadLongitude}
                    isCombined={isCombined}
                    setLocationFromMapClick={setLocationFromMapClick}
                    updateStartCoordinates={updateStartCoordinates}
                    updateTrailheadCoordinates={updateTrailheadCoordinates}
                    updateDestinationCoordinates={updateDestinationCoordinates}
                    clearLocationForPin={clearLocationForPin} clickTarget={mapTarget} searchPoint={mapSearchPoint}
                />
            </section>

            <div className="planner-panel">
                <div className="planner-fields" role="region" aria-label="Trip details" tabIndex={0}>
                    {/* Choose the travel mode before filling the locations it needs */}
                    <div className="trip-form">
                        <label>
                            Travel mode
                            <select value={travelMode} onChange={handleTravelModeChange}>
                                <option value="driving">Driving</option>
                                <option value="hiking">Hiking</option>
                                <option value="drive-hike">Drive + hike</option>
                            </select>
                        </label>
                    </div>
                    {/* The endpoint tells the shared callbacks which form location to update */}
                    <LocationFields endpoint="origin" label="Start" latitude={originLatitude} longitude={originLongitude}
                        locationLabel={originLabel} applySearchResult={applySearchResult} updateCoordinate={updateCoordinate} />
                    {/* Include the Trailhead fields only for Drive + hike */}
                    {isCombined && (
                        <LocationFields endpoint="trailhead" label="Trailhead" latitude={trailheadLatitude} longitude={trailheadLongitude}
                            locationLabel={trailheadLabel} applySearchResult={applySearchResult} updateCoordinate={updateCoordinate} />
                    )}
                    <LocationFields endpoint="destination" label={destinationLabelText} latitude={destinationLatitude} longitude={destinationLongitude}
                        locationLabel={destinationLabel} applySearchResult={applySearchResult} updateCoordinate={updateCoordinate} />
                    <fieldset className="trip-form trip-settings">
                        <legend>Trip settings</legend>
                        {/* Offer catalog trails for Hiking and Drive + hike */}
                        {travelMode !== "driving" && (
                            <TrailPicker selectedTrail={selectedTrail} applyCatalogTrail={applyCatalogTrail} />
                        )}
                        {isCombined && <p className="hint">The hike starts when the drive arrives · one-way hike</p>}
                        {/* Store the combined local date and time whenever a departure choice changes */}
                        <DepartureFields setDepartureLocal={setDepartureLocal} />
                    </fieldset>
                </div>

                <div className="planner-actions">
                    {/* Show progress or errors when App supplies a message */}
                    {props.message && <p className="planner-status" role="status">{props.message}</p>}
                    {/* Disable submission and show Planning while a request is running */}
                    <button className="primary-button" type="submit" disabled={props.isSubmitting}>
                        {props.isSubmitting ? "Planning..." : "Plan trip"}
                    </button>
                </div>
            </div>
        </form>
    );
}
