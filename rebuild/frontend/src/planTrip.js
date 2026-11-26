/* Ask the backend for a trip, connecting two requests when the user chooses Drive + hike */

// Plan a single trip or connect a drive and a hike at the trailhead
export async function planTrip(inputs, onProgress = function () {}) {
    // Convert the local departure to UTC and the named coordinates in degrees to numbers
    const departure = new Date(inputs.departureLocal).toISOString();
    const origin = numericPoint(inputs.origin);
    const destination = numericPoint(inputs.destination);
    // Driving or Hiking alone needs just one backend request
    if (inputs.mode !== "drive-hike") {
        return requestPlan({ origin, destination, mode: inputs.mode, departure_at: departure });
    }

    // Plan the drive from Start to Trailhead before requesting the hike
    const trailhead = numericPoint(inputs.trailhead);
    // Let the caller show progress while each leg is requested
    onProgress("Planning the drive...");
    const drive = await requestPlan(
        { origin, destination: trailhead, mode: "driving", departure_at: departure },
        "Drive", { origin: "Start", destination: "Trailhead" },
    );
    // Read the final driving checkpoint's arrival and stop if it is missing or unreadable
    const driveArrival = drive.checkpoints.at(-1)?.eta;
    if (!driveArrival || !Number.isFinite(new Date(driveArrival).getTime())) {
        throw new Error("The drive did not include a usable arrival time");
    }

    // Start hiking at the drive's exact arrival, keeping seconds rather than rounding to displayed minutes
    onProgress("Drive found — planning the hike...");
    const hike = await requestPlan(
        { origin: trailhead, destination, mode: "hiking", departure_at: driveArrival },
        "Hike", { origin: "Trailhead", destination: "Hike destination" },
    );
    // Return the combined plan only after both requests succeed
    return combineTripPlans(drive, hike);
}

// Turn the form's latitude and longitude text into numbers for the backend
function numericPoint(point) {
    return { lat: Number(point.lat), lon: Number(point.lon) };
}

// Send one trip request to the backend and return its plan or throw a readable error
async function requestPlan(request, legLabel = "", locationLabels = { origin: "Start", destination: "Destination" }) {
    try {
        // Send the mode, named points in degrees, and timezone-aware departure as JSON through Vite
        const response = await fetch("/api/trips/plan", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(request),
        });
        // Reject missing or unexpected response formats before trying to read JSON
        const contentType = response.headers.get("content-type");
        if (contentType == null) throw new Error("The response has no Content-Type header");
        if (!contentType.includes("application/json")) throw new Error("Expected JSON, but received " + contentType);
        const result = await response.json();
        // An HTTP error still produces a fetch response, so check whether the request succeeded
        if (!response.ok) {
            if (Array.isArray(result.detail) && result.detail.length > 0) {
                // Turn the first validation error into a message using the visible location names
                const firstError = result.detail[0];
                const field = firstError.loc.map(function (part) { return locationLabels[part] ?? part; }).join(" → ");
                throw new Error(field + ": " + firstError.msg);
            }
            // Routing errors use a single text message instead of a list of invalid fields
            if (typeof result.detail === "string") throw new Error(result.detail);
            throw new Error("The backend could not accept this trip");
        }
        return result;
    } catch (error) {
        // For combined trips, identify whether the Drive or Hike request failed
        throw new Error((legLabel ? legLabel + ": " : "") + error.message);
    }
}

// Build a new trip from the driving and hiking plans while keeping each leg's weather ratings
export function combineTripPlans(drive, hike) {
    // Copy the driving checkpoints and label the final one as the trailhead arrival
    const driveArrival = drive.checkpoints.at(-1);
    const checkpoints = drive.checkpoints.map(function (checkpoint, index) {
        const legLabel = index === drive.checkpoints.length - 1 ? "Drive · trailhead arrival" : "Drive";
        return { ...checkpoint, mode: "driving", leg_label: legLabel };
    });
    // Keep both the drive arrival and the hike start because their weather ratings may differ
    for (const checkpoint of hike.checkpoints) {
        // Give hiking checkpoints unique numbers and offsets measured from the whole trip's start
        let legLabel = "Hike";
        if (checkpoint.seq === 0) legLabel = "Hike · start";
        else if (checkpoint.seq === hike.checkpoints.at(-1).seq) legLabel = "Hike · finish";
        checkpoints.push({
            ...checkpoint,
            seq: checkpoints.length,
            mode: "hiking",
            leg_label: legLabel,
            offset_s: drive.route.duration_s + checkpoint.offset_s,
            cumulative_distance_m: driveArrival.cumulative_distance_m + checkpoint.cumulative_distance_m,
        });
    }

    // Keep each mode's existing ratings and find the first highest rating across the whole trip
    const weatherSummary = {
        severity: null, severity_label: "Unknown", worst_checkpoint_seq: null,
        worst_slot_at: null, unknown_checkpoints: 0, partial_checkpoints: 0,
    };
    // Count unknown and incomplete checkpoints while keeping zero as a valid known rating
    for (const checkpoint of checkpoints) {
        const weather = checkpoint.weather;
        if (weather.severity == null) weatherSummary.unknown_checkpoints += 1;
        if (weather.severity != null && weather.partial_data) weatherSummary.partial_checkpoints += 1;
        if (weather.severity != null && (weatherSummary.severity == null || weather.severity > weatherSummary.severity)) {
            weatherSummary.severity = weather.severity;
            weatherSummary.severity_label = weather.severity_label;
            weatherSummary.worst_checkpoint_seq = checkpoint.seq;
            weatherSummary.worst_slot_at = weather.worst_slot?.time ?? null;
        }
    }

    // Add route totals and keep each section's path so the map can draw separate lines
    return {
        route: {
            coordinates: [...drive.route.coordinates, ...hike.route.coordinates],
            distance_m: drive.route.distance_m + hike.route.distance_m,
            duration_s: drive.route.duration_s + hike.route.duration_s,
            legs: [
                { ...drive.route, mode: "driving", label: "Drive", arrival_at: driveArrival.eta },
                { ...hike.route, mode: "hiking", label: "Hike", arrival_at: hike.checkpoints.at(-1).eta },
            ],
        },
        checkpoints,
        weather_summary: weatherSummary,
    };
}
