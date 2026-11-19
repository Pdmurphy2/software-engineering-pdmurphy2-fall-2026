const MILLIMETERS_PER_INCH = 25.4;
const KILOMETERS_PER_MILE = 1.609344;
const METERS_PER_MILE = 1609.344;

/** Show a checkpoint's worst known forecast and explain when weather data is missing **/
export default function CheckpointWeather(props) {
    const weather = props.weather;
    // Use Unknown and hide measurements when this checkpoint's weather is unavailable
    const isUnavailable = weather.status === "unavailable";
    const slot = isUnavailable ? null : weather.worst_slot;
    const label = isUnavailable ? "Unknown" : weather.severity_label;
    const severity = isUnavailable ? "unknown" : (weather.severity ?? "unknown");
    const description = isUnavailable ? "Weather unavailable" : (slot?.description ?? "Conditions unavailable");
    const measurements = slot ? formatMeasurements(slot) : null;

    return (
        <div className="checkpoint-weather">
            <p className="checkpoint-condition">
                <span>{description}</span>
                <strong className={"severity severity-" + severity}>{label}</strong>
            </p>
            {/* Include measurements only when there is a selected forecast to display */}
            {measurements !== null && (
                <p className="forecast-metrics">
                    <span>{measurements.temperature === "unavailable" ? "Temperature unavailable" : measurements.temperature}</span>
                    <span>Gusts {measurements.gust}</span>
                    <span>Precip {measurements.precipitation}</span>
                </p>
            )}
            {/* Show an incomplete-data notice when the returned forecast has missing values */}
            {!isUnavailable && (weather.status === "partial" || weather.partial_data) && (
                <p className="weather-warning">Incomplete forecast — some values are unavailable</p>
            )}
        </div>
    );
}

/**
 * Show all original readings and their timestamps inside the checkpoint's details
 * @param props A weather object with its rounded window center, retrieval time, optional worst_slot,
 *   and original slots — missing readings remain unavailable rather than becoming zero
 * @returns Window metadata and all received readings, identifying the selected worst reading
 */
export function ForecastDetails(props) {
    const weather = props.weather;
    // Treat a missing list as empty so the details can explain that no readings are available
    const slots = weather.slots ?? [];

    return (
        <div className="forecast-details">
            {/* Include the rounded forecast-window time when it is known */}
            {weather.window_center && (
                <p className="weather-note">Weather window centered on {new Date(weather.window_center).toLocaleString()} (±15 minutes)</p>
            )}
            {/* Include the retrieval time even if the weather itself is unavailable */}
            {weather.forecast_fetched_at != null && (
                <p className="weather-note">Forecast retrieved: {new Date(weather.forecast_fetched_at).toLocaleString()}</p>
            )}
            {/* Show each original reading, or explain that no readings are available */}
            {slots.length > 0 ? (
                <ul className="forecast-slots" aria-label="Original forecast readings">
                    {slots.map(function (slot) {
                        // Mark the reading that the backend selected as this checkpoint's worst
                        const isSelected = weather.worst_slot?.time === slot.time;
                        return <li key={slot.time}><ForecastReading slot={slot} selected={isSelected} /></li>;
                    })}
                </ul>
            ) : (
                <p className="weather-note">No forecast readings available</p>
            )}
        </div>
    );
}

/** Display one original reading using the forecast time rather than the checkpoint's arrival time **/
function ForecastReading(props) {
    const slot = props.slot;
    const measurements = formatMeasurements(slot);
    const description = slot.description ?? "Conditions unavailable";

    return (
        <div className={"forecast-reading" + (props.selected ? " selected-forecast" : "")}>
            {/* Label this reading when it is the selected worst forecast */}
            {props.selected && <strong className="selected-forecast-label">Selected worst</strong>}
            <p>
                <time dateTime={slot.time}>{new Date(slot.time).toLocaleString()}</time>
                {" — "}{description} · Rating: <span className={"severity severity-" + (slot.severity ?? "unknown")}>{slot.severity_label}</span>
            </p>
            <p>Temperature: {measurements.temperature} · Wind gust: {measurements.gust} · Visibility: {measurements.visibility}</p>
            <p>Precipitation in the preceding 15 minutes: {measurements.precipitation}</p>
        </div>
    );
}

/**
 * Convert one reading's metric measurements into display text shared by both views
 * @param slot Temperature in Celsius, gusts in km/h, precipitation in mm over fifteen minutes,
 *   and visibility in meters — null/missing measurements are unavailable
 * @returns Temperature in °F, gust in mph, precipitation in inches, and visibility in miles
 */
function formatMeasurements(slot) {
    // Start with unavailable labels so missing values never appear as real measurements
    let temperature = "unavailable";
    let precipitation = "unavailable";
    let gust = "unavailable";
    let visibility = "unavailable";

    // Convert only finite numbers, keeping real zeros and leaving missing values unavailable
    if (Number.isFinite(slot.temperature_c)) {
        const temperatureFahrenheit = slot.temperature_c * 9 / 5 + 32;
        temperature = temperatureFahrenheit.toFixed(1) + " °F";
    }
    // Change millimeters over the preceding fifteen minutes to inches over that same period
    if (Number.isFinite(slot.precipitation_mm)) {
        const precipitationInches = slot.precipitation_mm / MILLIMETERS_PER_INCH;
        precipitation = precipitationInches.toFixed(2) + " in";
    }
    // Change kilometers per hour to miles per hour for display
    if (Number.isFinite(slot.wind_gust_kmh)) {
        const gustMph = slot.wind_gust_kmh / KILOMETERS_PER_MILE;
        gust = gustMph.toFixed(1) + " mph";
    }
    // Change visibility from meters to miles for display
    if (Number.isFinite(slot.visibility_m)) {
        const visibilityMiles = slot.visibility_m / METERS_PER_MILE;
        visibility = visibilityMiles.toFixed(1) + " mi";
    }
    return { temperature: temperature, precipitation: precipitation, gust: gust, visibility: visibility };
}
