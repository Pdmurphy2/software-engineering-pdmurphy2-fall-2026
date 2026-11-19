import LocationSearch from "./LocationSearch";

/**
 * Show one location's search, selected name, and editable coordinates
 * @param props label names the point; latitude/longitude are degree text owned by TripForm
 * locationLabel is a chosen place name or empty; onSelect receives a search result
 * onLatitudeChange/onLongitudeChange receive input events and update the parent's state
 * @returns A fieldset with required geographic coordinates and an optional place search
 */
export default function LocationFields(props) {
    const lowerLabel = props.label.toLowerCase();
    return (
        <fieldset className="trip-form">
            <legend>{props.label}</legend>
            {/* Send the chosen search result to the handler supplied by TripForm */}
            <LocationSearch label={props.label} onSelect={props.onSelect} />
            {/* Show the chosen name, the filled coordinate pair, or a message that no location is selected */}
            <p className="location-selection" role="status">
                {props.locationLabel || (props.latitude !== "" && props.longitude !== ""
                    ? props.latitude + ", " + props.longitude : "No " + lowerLabel + " selected")}
            </p>
            {/* Expand the coordinate editor if the browser finds a required or out-of-range value */}
            <details className="coordinate-editor" onInvalidCapture={function (event) { event.currentTarget.open = true; }}>
                <summary>Edit {lowerLabel} coordinates</summary>
                <div className="coordinate-fields">
                    {/* Display the parent's coordinate values and report edits through its callbacks */}
                    <label>
                        Latitude
                        <input type="number" required step="any" min="-90" max="90" value={props.latitude}
                            onChange={props.onLatitudeChange} />
                    </label>
                    <label>
                        Longitude
                        <input type="number" required step="any" min="-180" max="180" value={props.longitude}
                            onChange={props.onLongitudeChange} />
                    </label>
                </div>
            </details>
        </fieldset>
    );
}
