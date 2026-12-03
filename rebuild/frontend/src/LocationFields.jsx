import LocationSearch from "./LocationSearch";

// Show one location's search, selected name, and editable coordinates
export default function LocationFields(props) {
    const lowerLabel = props.label.toLowerCase();
    return (
        <fieldset className="trip-form">
            <legend>{props.label}</legend>
            {/* Pass the endpoint and TripForm's callback through to the search box */}
            <LocationSearch endpoint={props.endpoint} label={props.label} applySearchResult={props.applySearchResult} />
            {/* Show the chosen name, the filled coordinate pair, or a message that no location is selected */}
            <p className="location-selection" role="status">
                {props.locationLabel || (props.latitude !== "" && props.longitude !== ""
                    ? props.latitude + ", " + props.longitude : "No " + lowerLabel + " selected")}
            </p>
            {/* Expand the coordinate editor if the browser finds a required or out-of-range value */}
            <details className="coordinate-editor" onInvalidCapture={function (event) { event.currentTarget.open = true; }}>
                <summary>Edit {lowerLabel} coordinates</summary>
                <div className="coordinate-fields">
                    {/* Tell TripForm which location and coordinate the user edited */}
                    <label>
                        Latitude
                        <input type="number" required step="any" min="-90" max="90" value={props.latitude}
                            onChange={function (event) {
                                props.updateCoordinate(props.endpoint, "latitude", event.target.value);
                            }} />
                    </label>
                    <label>
                        Longitude
                        <input type="number" required step="any" min="-180" max="180" value={props.longitude}
                            onChange={function (event) {
                                props.updateCoordinate(props.endpoint, "longitude", event.target.value);
                            }} />
                    </label>
                </div>
            </details>
        </fieldset>
    );
}
