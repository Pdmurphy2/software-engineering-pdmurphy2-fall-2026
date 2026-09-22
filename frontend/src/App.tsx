/** Trip form, sequential planning requests, and weather results. */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import "./App.css";
import { me } from "./api/auth";
import type { UserOut } from "./api/authTypes";
import type { Place } from "./api/geocode";
import { planTrip, PlanTripError } from "./api/planTrip";
import type { Trail } from "./api/trails";
import type { CheckpointWeather, Mode, Pace, PlanResponse } from "./api/types";
import { AuthBar } from "./components/AuthBar";
import { MapView } from "./components/MapView";
import { PlaceSearch } from "./components/PlaceSearch";
import { TrailCatalog } from "./components/TrailCatalog";
import { formatDuration, formatTime } from "./lib/datetime";
import { severityLabel, weatherCodeLabel } from "./lib/severity";
import {
  formatDistance,
  formatElevation,
  formatPrecipRate,
  formatTemperature,
  formatWindGust,
} from "./lib/units";

// Blue Lakes Trail #201: trailhead to the mapped trail near Lower Blue Lake.
// Coordinate history: CODE_NOTES.md#default-demo-route.
const DEFAULT_ORIGIN = { lat: "38.0339793", lon: "-107.8076779" };
const DEFAULT_DESTINATION = { lat: "38.002891", lon: "-107.815990" };

// Human-readable labels for the "click the map to set the ___" hint --
// pickMode's own values are field names, not always grammatical on their own.
const PICK_MODE_LABEL: Record<"origin" | "destination" | "hikeDestination", string> = {
  origin: "origin",
  destination: "destination",
  hikeDestination: "hike destination",
};

/**
 * Plan a driving or hiking trip, with an optional hike after driving (ADR-015).
 * Owns the form, session state, map selection, and displayed results.
 */
function App() {
  // Keep coordinate text as entered; parse it for map markers and submission below.
  const [mode, setMode] = useState<Mode>("hiking");
  const [originLat, setOriginLat] = useState(DEFAULT_ORIGIN.lat);
  const [originLon, setOriginLon] = useState(DEFAULT_ORIGIN.lon);
  const [destinationLat, setDestinationLat] = useState(DEFAULT_DESTINATION.lat);
  const [destinationLon, setDestinationLon] = useState(DEFAULT_DESTINATION.lon);
  const [departureAt, setDepartureAt] = useState(() => toLocalInputValue(new Date()));
  const [pace, setPace] = useState<Pace>("average");
  // Start with a return to the trailhead included in the hike.
  const [outAndBack, setOutAndBack] = useState(true);

  // The primary result uses the selected mode; the optional second result is a hike.
  const [primaryResult, setPrimaryResult] = useState<PlanResponse | null>(null);
  const [hikeResult, setHikeResult] = useState<PlanResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  // A counter marks which submission is current; discard responses with an older value.
  // CODE_NOTES.md#a-multi-step-submission-a-shared-generation-counter.
  const requestGenerationRef = useRef(0);
  /** Make pending responses obsolete without cancelling their network requests. */
  function invalidateInFlightRequest() {
    requestGenerationRef.current++;
  }

  // A second hike starts at the driving destination when that option is enabled.
  const [includeHikeLeg, setIncludeHikeLeg] = useState(false);
  const [hikeDestinationLat, setHikeDestinationLat] = useState("");
  const [hikeDestinationLon, setHikeDestinationLon] = useState("");
  const hikeDestinationPoint = useMemo(
    () => toPoint(hikeDestinationLat, hikeDestinationLon),
    [hikeDestinationLat, hikeDestinationLon],
  );

  // FR-2: which field the next map click sets, if any. Cleared as soon as
  // a click is applied, so a stray second click doesn't move it again.
  const [pickMode, setPickMode] = useState<"origin" | "destination" | "hikeDestination" | null>(null);

  /**
   * Apply a map click to the selected coordinate field and clear affected results (FR-2).
   * useCallback keeps MapView's click listener stable until the selected field changes.
   *
   * @param lat Latitude in degrees from the map click.
   * @param lon Longitude in degrees from the map click.
   */
  const handleMapPick = useCallback(
    (lat: number, lon: number) => {
      // Origin/destination changes affect both legs; a hike destination affects only the hike.
      if (pickMode === "origin") {
        setOriginLat(String(lat));
        setOriginLon(String(lon));
        invalidateInFlightRequest();
        setPrimaryResult(null);
        setHikeResult(null);
      } else if (pickMode === "destination") {
        setDestinationLat(String(lat));
        setDestinationLon(String(lon));
        invalidateInFlightRequest();
        setPrimaryResult(null);
        setHikeResult(null);
      } else if (pickMode === "hikeDestination") {
        setHikeDestinationLat(String(lat));
        setHikeDestinationLon(String(lon));
        invalidateInFlightRequest();
        setHikeResult(null);
      }
      setPickMode(null);
    },
    [pickMode],
  );

  /**
   * Discard pending responses and clear both results.
   * Manual coordinate edits call this on blur, once the user leaves the field.
   */
  function clearStaleResult() {
    invalidateInFlightRequest();
    setPrimaryResult(null);
    setHikeResult(null);
  }

  /** Discard pending responses and clear only the additional hike's displayed result. */
  function clearStaleHikeResult() {
    invalidateInFlightRequest();
    setHikeResult(null);
  }

  /**
   * Clear the result affected by hiking options: the primary hike or the additional hike.
   *
   * The shared counter still invalidates the entire pending submission.
   * See CODE_NOTES.md#a-multi-step-submission-a-shared-generation-counter.
   */
  function clearStaleHikingOptionsResult() {
    if (mode === "driving") {
      clearStaleHikeResult();
    } else {
      clearStaleResult();
    }
  }

  /** Apply a place-search result to the origin or destination field. */
  function handlePlaceSelect(field: "origin" | "destination", place: Place) {
    if (field === "origin") {
      setOriginLat(String(place.lat));
      setOriginLon(String(place.lon));
    } else {
      setDestinationLat(String(place.lat));
      setDestinationLon(String(place.lon));
    }
    clearStaleResult();
  }

  /**
   * Select hiking mode and fill the trail's endpoints without submitting a plan (FR-63).
   */
  function handlePlanTrail(trail: Trail) {
    setMode("hiking"); // Every catalog trail is a hiking destination.
    setOriginLat(String(trail.trailhead.lat));
    setOriginLon(String(trail.trailhead.lon));
    setDestinationLat(String(trail.destination.lat));
    setDestinationLon(String(trail.destination.lon));
    setIncludeHikeLeg(false); // This trail *is* the hike -- clear any unrelated drive+hike setup.
    clearStaleResult();
  }

  // Share parsed coordinates with the map and submission; useMemo keeps unchanged objects stable.
  // Map effect history: CODE_NOTES.md#map-props-and-camera-state.
  const originPoint = useMemo(() => toPoint(originLat, originLon), [originLat, originLon]);
  const destinationPoint = useMemo(() => toPoint(destinationLat, destinationLon), [destinationLat, destinationLon]);

  // Restore the session through the API because JavaScript cannot read the HttpOnly cookie.
  const [currentUser, setCurrentUser] = useState<UserOut | null>(null);
  useEffect(() => {
    me().then(setCurrentUser);
  }, []);

  /**
   * Validate endpoints, request the primary plan, then request any additional hike.
   * Updates loading, result, and error state; handled failures keep an already completed drive.
   *
   * @param event Form submission to handle without a page reload.
   * @returns Resolves after validation or planning finishes; results are stored in component state.
   */
  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();

    // Require parsed endpoints before starting either request. The API checks coordinate ranges.
    if (!originPoint) {
      setError("Enter a valid origin, or pick one on the map.");
      return;
    }
    if (!destinationPoint) {
      setError("Enter a valid destination, or pick one on the map.");
      return;
    }
    if (mode === "driving" && includeHikeLeg && !hikeDestinationPoint) {
      setError("Enter a valid hike destination, or turn off the hike leg.");
      return;
    }

    // Start a new submission, clearing previous results and recording its counter value.
    const generation = ++requestGenerationRef.current;
    setLoading(true);
    setError(null);
    setPrimaryResult(null);
    setHikeResult(null);

    try {
      // Convert the browser's local departure time to UTC for the primary plan.
      const primaryPlan = await planTrip({
        mode,
        origin: originPoint,
        destination: destinationPoint,
        departure_at: new Date(departureAt).toISOString(),
        // Return travel applies only to hiking; this feature has no drive-home leg (ADR-013).
        options: { pace, out_and_back: mode === "hiking" ? outAndBack : false },
      });
      // Only display the response if the form still describes this submission.
      if (requestGenerationRef.current !== generation) return;
      setPrimaryResult(primaryPlan);

      if (mode === "driving" && includeHikeLeg) {
        // Start the separate hike at the drive's destination and arrival time (ADR-015).
        const hike = await planTrip({
          mode: "hiking",
          origin: destinationPoint, // Already validated non-null at the top of this function.
          destination: hikeDestinationPoint!,
          departure_at: primaryPlan.summary.arrival_at,
          options: { pace, out_and_back: outAndBack },
        });
        if (requestGenerationRef.current !== generation) return;
        setHikeResult(hike);
      }
    } catch (err) {
      if (requestGenerationRef.current !== generation) return; // Superseded -- nobody's waiting on this anymore.
      // Show the API error code when available; keep any completed drive visible.
      setError(err instanceof PlanTripError ? `${err.code}: ${err.message}` : String(err));
    } finally {
      // Release the disabled submit button even when an input change invalidated the response.
      setLoading(false);
    }
  }

  return (
    <div className="app">
      <h1>Route Weather Planner</h1>

      <AuthBar user={currentUser} onAuthChange={setCurrentUser} />

      <TrailCatalog currentUser={currentUser} onPlanTrail={handlePlanTrail} />

      <form onSubmit={handleSubmit} className="trip-form">
        <label>
          Mode
          <select
            value={mode}
            onChange={(e) => {
              setMode(e.target.value as Mode);
              clearStaleResult(); // mode changes the whole plan -- both legs are stale
            }}
          >
            <option value="hiking">Hiking</option>
            <option value="driving">Driving</option>
          </select>
        </label>

        {/* Offer a separate hike starting when the drive arrives (ADR-015). */}
        {mode === "driving" && (
          <label className="checkbox">
            <input
              type="checkbox"
              checked={includeHikeLeg}
              onChange={(e) => {
                setIncludeHikeLeg(e.target.checked);
                invalidateInFlightRequest();
                setHikeResult(null);
              }}
            />
            Continue with a hike from the destination above
          </label>
        )}

        {mode === "driving" && includeHikeLeg && (
          <fieldset>
            <legend>Hike Destination</legend>
            <p className="hint">
              The hike starts at the drive's destination (the trailhead) and departs as soon as the
              drive arrives there.
            </p>
            <PlaceSearch
              placeholder="Search a place or address..."
              onSelect={(p) => {
                setHikeDestinationLat(String(p.lat));
                setHikeDestinationLon(String(p.lon));
                invalidateInFlightRequest();
                setHikeResult(null);
              }}
            />
            <label>
              Lat
              <input
                value={hikeDestinationLat}
                onChange={(e) => setHikeDestinationLat(e.target.value)}
                onBlur={clearStaleHikeResult}
                inputMode="decimal"
              />
            </label>
            <label>
              Lon
              <input
                value={hikeDestinationLon}
                onChange={(e) => setHikeDestinationLon(e.target.value)}
                onBlur={clearStaleHikeResult}
                inputMode="decimal"
              />
            </label>
            <button
              type="button"
              className={pickMode === "hikeDestination" ? "active" : ""}
              onClick={() => setPickMode(pickMode === "hikeDestination" ? null : "hikeDestination")}
            >
              {pickMode === "hikeDestination" ? "Click the map..." : "Pick on map"}
            </button>
          </fieldset>
        )}

        {/* Explain the routing engine's in-town trail limitation (ADR-017/018). */}
        {(mode === "hiking" || includeHikeLeg) && (
          <p className="hint">
            Routing follows backcountry trails cleanly. In-town trails (running alongside streets) may
            route partly along the nearest street instead of the dedicated path.
          </p>
        )}

        <fieldset>
          <legend>Origin</legend>
          {/* FR-1: search by place/address */}
          <PlaceSearch placeholder="Search a place or address..." onSelect={(p) => handlePlaceSelect("origin", p)} />
          <label>
            Lat
            <input
              value={originLat}
              onChange={(e) => setOriginLat(e.target.value)}
              onBlur={clearStaleResult}
              inputMode="decimal"
            />
          </label>
          <label>
            Lon
            <input
              value={originLon}
              onChange={(e) => setOriginLon(e.target.value)}
              onBlur={clearStaleResult}
              inputMode="decimal"
            />
          </label>
          {/* FR-2: click the map instead -- the map below arms on this button */}
          <button
            type="button"
            className={pickMode === "origin" ? "active" : ""}
            onClick={() => setPickMode(pickMode === "origin" ? null : "origin")}
          >
            {pickMode === "origin" ? "Click the map..." : "Pick on map"}
          </button>
        </fieldset>

        <fieldset>
          <legend>Destination</legend>
          <PlaceSearch
            placeholder="Search a place or address..."
            onSelect={(p) => handlePlaceSelect("destination", p)}
          />
          <label>
            Lat
            <input
              value={destinationLat}
              onChange={(e) => setDestinationLat(e.target.value)}
              onBlur={clearStaleResult}
              inputMode="decimal"
            />
          </label>
          <label>
            Lon
            <input
              value={destinationLon}
              onChange={(e) => setDestinationLon(e.target.value)}
              onBlur={clearStaleResult}
              inputMode="decimal"
            />
          </label>
          <button
            type="button"
            className={pickMode === "destination" ? "active" : ""}
            onClick={() => setPickMode(pickMode === "destination" ? null : "destination")}
          >
            {pickMode === "destination" ? "Click the map..." : "Pick on map"}
          </button>
        </fieldset>

        {pickMode && <p className="hint">Click anywhere on the map below to set the {PICK_MODE_LABEL[pickMode]}.</p>}

        <MapView
          route={primaryResult?.route}
          checkpoints={primaryResult?.checkpoints}
          origin={originPoint}
          destination={destinationPoint}
          hikeDestination={hikeDestinationPoint}
          pickMode={pickMode}
          onPick={handleMapPick}
        />

        <label>
          Departure
          <input
            type="datetime-local"
            value={departureAt}
            onChange={(e) => {
              setDepartureAt(e.target.value);
              // Departure shifts arrival times in both the primary plan and any additional hike.
              clearStaleResult();
            }}
          />
        </label>

        {/* Hiking options apply to a standalone hike or the hike after a drive (FR-12/15). */}
        {(mode === "hiking" || includeHikeLeg) && (
          <>
            <label>
              Pace
              <select
                value={pace}
                onChange={(e) => {
                  setPace(e.target.value as Pace);
                  clearStaleHikingOptionsResult();
                }}
              >
                <option value="slow">Slow</option>
                <option value="average">Average</option>
                <option value="fast">Fast</option>
              </select>
            </label>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={outAndBack}
                onChange={(e) => {
                  setOutAndBack(e.target.checked);
                  clearStaleHikingOptionsResult();
                }}
              />
              Out and back
            </label>
          </>
        )}

        <button type="submit" disabled={loading}>
          {loading ? "Planning..." : "Plan trip"}
        </button>
      </form>

      {error && <p className="error">{error}</p>}
      {primaryResult && hikeResult ? (
        <CombinedTripResult drive={primaryResult} hike={hikeResult} />
      ) : (
        primaryResult && <TripResult result={primaryResult} />
      )}
    </div>
  );
}

/**
 * Format browser-local time as YYYY-MM-DDTHH:mm, without an offset, for datetime-local inputs.
 */
function toLocalInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

/**
 * Parse coordinate text for the map and form; geographic ranges are checked by the API.
 *
 * @param lat Latitude text in degrees.
 * @param lon Longitude text in degrees.
 * @returns Parsed coordinates, or null for blank text or a conversion yielding NaN.
 */
function toPoint(lat: string, lon: string): { lat: number; lon: number } | null {
  const parsedLat = Number(lat);
  const parsedLon = Number(lon);
  // Number("") is zero, so blanks need a separate check. See CODE_NOTES.md#coordinate-text-parsing.
  if (lat.trim() === "" || lon.trim() === "" || Number.isNaN(parsedLat) || Number.isNaN(parsedLon)) return null;
  return { lat: parsedLat, lon: parsedLon };
}

/** Render one plan's summary and checkpoint timeline, optionally with a label and its own map. */
function TripResult({
  result,
  legLabel,
  showMap,
}: {
  result: PlanResponse;
  legLabel?: string;
  // The primary route uses the form's map; only an additional hike needs a separate map.
  showMap?: boolean;
}) {
  const { summary, route, checkpoints } = result;

  return (
    <div className="trip-result">
      {legLabel && <h3 className="leg-label">{legLabel}</h3>}
      <h2>Summary</h2>
      <ul className="summary">
        <li>Distance: {formatDistance(summary.distance_m)}</li>
        <li>Duration: {formatDuration(summary.duration_s)}</li>
        <li>Arrival: {formatTime(summary.arrival_at)}</li>
        <li>
          Worst conditions: <SeverityLabel severity={summary.worst_severity} />
          {summary.worst_checkpoint_seq !== null && ` at checkpoint ${summary.worst_checkpoint_seq}`}
        </li>
        {summary.unknown_checkpoints > 0 && <li>{summary.unknown_checkpoints} checkpoint(s) have no forecast data</li>}
      </ul>

      {showMap && <MapView route={route} checkpoints={checkpoints} />}

      <h2>Timeline</h2>
      <table className="timeline">
        <thead>
          <tr>
            <th>#</th>
            <th>ETA</th>
            <th>Elevation</th>
            <th>Severity</th>
            <th>Condition</th>
            <th>Temp</th>
            <th>Precip</th>
            <th>Wind gust</th>
          </tr>
        </thead>
        <tbody>
          {checkpoints.map((checkpoint) => (
            <tr key={checkpoint.seq}>
              <td>{checkpoint.seq}</td>
              <td>{formatTime(checkpoint.eta)}</td>
              <td>{formatElevation(checkpoint.elevation_m)}</td>
              <td>
                <SeverityLabel severity={checkpoint.weather.severity} />
                <DataQualityNote weather={checkpoint.weather} />
              </td>
              <td>
                {/* Show available forecast timestamps in the condition tooltip (FR-23/28). */}
                <span title={conditionTooltip(checkpoint.eta, checkpoint.weather)}>{weatherCodeLabel(checkpoint.weather.weather_code)}</span>
              </td>
              <td>{formatTemperature(checkpoint.weather.temperature_c)}</td>
              <td>{formatPrecipRate(checkpoint.weather.precip_rate_mm_h)}</td>
              <td>{formatWindGust(checkpoint.weather.wind_gust_kmh)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Combine two plans' totals, then show each leg's results separately (ADR-015). */
function CombinedTripResult({ drive, hike }: { drive: PlanResponse; hike: PlanResponse }) {
  // Add distances, durations, and unknown counts; retain the highest known severity.
  const totalDistanceM = drive.summary.distance_m + hike.summary.distance_m;
  const totalDurationSeconds = drive.summary.duration_s + hike.summary.duration_s;
  const worstSeverity = combineWorstSeverity(drive.summary.worst_severity, hike.summary.worst_severity);
  const totalUnknownCheckpoints = drive.summary.unknown_checkpoints + hike.summary.unknown_checkpoints;

  return (
    <div className="trip-result">
      <h2>Combined Trip Summary</h2>
      <ul className="summary">
        <li>Total distance: {formatDistance(totalDistanceM)}</li>
        <li>Total duration: {formatDuration(totalDurationSeconds)}</li>
        <li>Depart: {formatTime(drive.summary.departure_at)}</li>
        <li>Arrive at trailhead: {formatTime(drive.summary.arrival_at)}</li>
        <li>Finish hike: {formatTime(hike.summary.arrival_at)}</li>
        <li>
          Worst conditions all day: <SeverityLabel severity={worstSeverity} />
        </li>
        {totalUnknownCheckpoints > 0 && <li>{totalUnknownCheckpoints} checkpoint(s) have no forecast data</li>}
      </ul>

      <TripResult result={drive} legLabel="Drive to Trailhead" />
      <TripResult result={hike} legLabel="Hike" showMap />
    </div>
  );
}

/** Return the highest known severity, or null when neither leg has a known severity. */
function combineWorstSeverity(firstSeverity: number | null, secondSeverity: number | null): number | null {
  if (firstSeverity === null) return secondSeverity;
  if (secondSeverity === null) return firstSeverity;
  return Math.max(firstSeverity, secondSeverity);
}

/** Show severity as both text and color, with a distinct Unknown label for null (NFR-14). */
function SeverityLabel({ severity }: { severity: number | null }) {
  const className = severity === null ? "severity-unknown" : `severity-${severity}`;
  return <span className={`severity ${className}`}>{severityLabel(severity)}</span>;
}

/**
 * Flag partial data first, otherwise interpolated data (FR-25).
 * Unavailable data uses the severity's Unknown label. See CODE_NOTES.md#forecast-display-details.
 */
function DataQualityNote({ weather }: { weather: CheckpointWeather }) {
  if (weather.partial_data) {
    return (
      <span className="data-quality-flag" title="Some slots in this checkpoint's weather window were unavailable">
        *
      </span>
    );
  }
  if (weather.data_quality === "INTERPOLATED") {
    return (
      <span
        className="data-quality-flag"
        title="Interpolated from hourly data -- beyond the ~48h high-resolution forecast horizon"
      >
        ~
      </span>
    );
  }
  return null;
}

/**
 * Describe retrieval time and any worst-slot time that differs from the checkpoint ETA.
 *
 * @param eta Checkpoint arrival as an ISO timestamp.
 * @param weather Evaluated forecast; either timestamp may be null.
 * @returns Tooltip text, or undefined when neither detail is available or needed.
 */
function conditionTooltip(eta: string, weather: CheckpointWeather): string | undefined {
  const parts: string[] = [];
  // Preserve the retrieval timestamp even when a forecast has no usable slots at this ETA.
  if (weather.forecast_fetched_at !== null) {
    parts.push(`Forecast retrieved at ${formatTime(weather.forecast_fetched_at)}`);
  }
  // Compare instants so equivalent timestamps with different UTC offsets still match.
  if (weather.worst_slot_at !== null && Date.parse(weather.worst_slot_at) !== Date.parse(eta)) {
    parts.push(`Worst conditions were at ${formatTime(weather.worst_slot_at)}, not this checkpoint's ETA`);
  }
  return parts.length > 0 ? parts.join(" -- ") : undefined;
}

export default App;
