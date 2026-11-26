// Store the ratios used to convert forecast measurements
const MILLIMETERS_PER_INCH = 25.4;
const KILOMETERS_PER_MILE = 1.609344;
const METERS_PER_MILE = 1609.344;

// Show the weather rating for one checkpoint
export default function CheckpointPractice(props) {
    const weather = props.weather; // get weather object
    const isUnavailable = weather.status === "unavailable"; // check if unavailable
    const slot = isUnavailable ? null : weather.worst_slot; // use null if unavailable, otherwise use the worst reading
    const label = isUnavailable ? "Unknown" : weather.severity_label; // give label if not unknown
    const severity = weather.severity ?? "unknown"; // give severity if not unknown
    const description = isUnavailable ? "Weather unavailable" : (slot?.description ?? "Conditions unavailable");
    const measurements = slot ? formatMeasurements(slot) : null;

    return (
        <div className="checkpoint-weather">
            <p className="checkpoint-condition">
                <span>{description}</span>
                <strong className={"severity severity-" + severity}>{label}</strong>
            </p>
            {/* Show measurements when there is a reading to display */}
            {measurements !== null && (
                <p className="forecast-metrics">
                    <span>
                        {measurements.temperature === "unavailable" ? "Temperature unavailable" : measurements.temperature}
                    </span>
                    <span>Gusts {measurements.gust}</span>
                    <span>Precip {measurements.precipitation}</span>
                </p>
            )}

            {/* Show a warning when the forecast is incomplete */}
            {!isUnavailable && (weather.status === "partial" || weather.partial_data) && (
                <p className="weather-warning">Incomplete forecast — some values are unavailable</p>
            )}
        </div>
    );
}

// Show the forecast window and its readings
export function ForecastDetails(props) {
    const weather = props.weather;
    const slots = weather.slots ?? [];

    return (
        <div className="forecast-details">
            {weather.window_center && (
                <p className="weather-note">
                    Weather window centered on {new Date(weather.window_center).toLocaleString()} (±15 minutes)
                </p>
            )}
            {weather.forecast_fetched_at != null && (
                <p className="weather-note">
                    Forecast retrieved: {new Date(weather.forecast_fetched_at).toLocaleString()}
                </p>
            )}
            {slots.length > 0 ? (
                <ul className="forecast-slots" aria-label="Original forecast readings">
                    {slots.map(function (slot) {
                        // Mark the reading that matches the backend's pick
                        const isSelected = weather.worst_slot?.time === slot.time;

                        return (
                            <li key={slot.time}>
                                <ForecastReading slot={slot} selected={isSelected} />
                            </li>
                        );
                    })}
                </ul>
            ) : (
                <p className="weather-note">No forecast readings available</p>
            )}
        </div>
    );
}

// Show one reading with its time, rating, and measurements
function ForecastReading(props) {
    const slot = props.slot;
    const measurements = formatMeasurements(slot);
    const description = slot.description ?? "Conditions unavailable";

    return (
        <div className={"forecast-reading" + (props.selected ? " selected-forecast" : "")}>
            {props.selected && (
                <strong className="selected-forecast-label">Selected worst</strong>
            )}

            <p>
                <time dateTime={slot.time}>{new Date(slot.time).toLocaleString()}</time>
                {" — "}{description}{" · Rating: "}
                <span className={"severity severity-" + (slot.severity ?? "unknown")}>
                    {slot.severity_label}
                </span>
            </p>

            <p>Temperature: {measurements.temperature} · Wind gust: {measurements.gust} · Visibility: {measurements.visibility}</p>
            <p>Precipitation in the preceding 15 minutes: {measurements.precipitation}</p>
        </div>
    );
}

// Convert one forecast reading into text for the card and details
function formatMeasurements(slot) {
    // Start with a fallback for each missing measurement
    let temperature = "unavailable";
    let precipitation = "unavailable";
    let gust = "unavailable";
    let visibility = "unavailable";

    // Convert Celsius to Fahrenheit
    if (Number.isFinite(slot.temperature_c)) {
        const temperatureFahrenheit = slot.temperature_c * 9 / 5 + 32;
        temperature = temperatureFahrenheit.toFixed(1) + " °F";
    }

    // Convert millimeters of precipitation to inches
    if (Number.isFinite(slot.precipitation_mm)) {
        const precipitationInches = slot.precipitation_mm / MILLIMETERS_PER_INCH;
        precipitation = precipitationInches.toFixed(2) + " in";
    }

    // Convert kilometers per hour to miles per hour
    if (Number.isFinite(slot.wind_gust_kmh)) {
        const gustMph = slot.wind_gust_kmh / KILOMETERS_PER_MILE;
        gust = gustMph.toFixed(1) + " mph";
    }

    // Convert meters of visibility to miles
    if (Number.isFinite(slot.visibility_m)) {
        const visibilityMiles = slot.visibility_m / METERS_PER_MILE;
        visibility = visibilityMiles.toFixed(1) + " mi";
    }

    return { temperature, precipitation, gust, visibility };
}