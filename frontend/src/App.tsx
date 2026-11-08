/** Trip form and sequential planning requests. */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import "./App.css";
import { me } from "./api/auth";
import type { UserOut } from "./api/authTypes";
import type { Place } from "./api/geocode";
import { planTrip, PlanTripError } from "./api/planTrip";
import type { Trail } from "./api/trails";
import type { Mode, Pace, PlanResponse } from "./api/types";
import { AuthBar } from "./components/AuthBar";
import { CoordinateInputs } from "./components/CoordinateInputs";
import { MapView } from "./components/MapView";
import { PlaceSearch } from "./components/PlaceSearch";
import { TrailCatalog } from "./components/TrailCatalog";
import { TripResults } from "./components/TripResults";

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

  // A second hike starts at the driving destination when that option is enabled.
  const [includeHikeLeg, setIncludeHikeLeg] = useState(false);
  const [hikeDestinationLat, setHikeDestinationLat] = useState("");
  const [hikeDestinationLon, setHikeDestinationLon] = useState("");

  // Screen choices and map interaction are separate from the values sent to the API.
  const [plannerPanel, setPlannerPanel] = useState<"route" | "trails">("route");
  const [currentUser, setCurrentUser] = useState<UserOut | null>(null);

  // The next map click fills this field, then coordinate picking turns off (FR-2).
  const [pickMode, setPickMode] = useState<"origin" | "destination" | "hikeDestination" | null>(null);
  const [mapFitRequest, setMapFitRequest] = useState(0);
  const coordinateBeforeEditRef = useRef<string | null>(null);

  // The primary result uses the selected mode; the optional second result is a hike.
  const [primaryResult, setPrimaryResult] = useState<PlanResponse | null>(null);
  const [hikeResult, setHikeResult] = useState<PlanResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  // A counter marks which submission is current; discard responses with an older value.
  // CODE_NOTES.md#a-multi-step-submission-a-shared-generation-counter.
  const latestSubmissionIdRef = useRef(0);

  // Share parsed coordinates with the map and submission; useMemo keeps unchanged objects stable.
  // Map effect history: CODE_NOTES.md#map-props-and-camera-state.
  const originPoint = useMemo(() => toPoint(originLat, originLon), [originLat, originLon]);
  const destinationPoint = useMemo(() => toPoint(destinationLat, destinationLon), [destinationLat, destinationLon]);
  const hikeDestinationPoint = useMemo(
    () => toPoint(hikeDestinationLat, hikeDestinationLon),
    [hikeDestinationLat, hikeDestinationLon],
  );

  // Restore the session through the API because JavaScript cannot read the HttpOnly cookie.
  useEffect(() => {
    let cancelled = false;
    me()
      .then((account) => {
        if (!cancelled) setCurrentUser(account);
      })
      .catch(() => {
        // Account lookup failure must not prevent public trip planning (FR-38).
        if (!cancelled) {
          setError("Could not check your session. You can still plan a trip or try logging in.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  /** Make pending responses obsolete and release their loading indicator. */
  function invalidateInFlightRequest() {
    latestSubmissionIdRef.current++;
    setLoading(false);
  }

  /** Fit the planning map after a completed form choice, not after a map pick. */
  function requestMapFit() {
    setMapFitRequest((current) => current + 1);
  }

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
   * Changed coordinate fields call this on blur, once the user leaves the field.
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

  /** Remember the text so leaving an unchanged coordinate will not move the map. */
  function rememberCoordinateBeforeEdit(event: React.FocusEvent<HTMLInputElement>) {
    coordinateBeforeEditRef.current = event.currentTarget.value;
  }

  /** Return whether a coordinate changed since focus, then forget its old value. */
  function coordinateChangedOnBlur(event: React.FocusEvent<HTMLInputElement>): boolean {
    const changed = coordinateBeforeEditRef.current !== event.currentTarget.value;
    coordinateBeforeEditRef.current = null;
    return changed;
  }

  /** Finish a changed origin or destination so its map marker is visible. */
  function finishMainCoordinateEdit(event: React.FocusEvent<HTMLInputElement>) {
    if (!coordinateChangedOnBlur(event)) return;
    clearStaleResult();
    requestMapFit();
  }

  /** Finish a changed hike destination without clearing a completed drive. */
  function finishHikeCoordinateEdit(event: React.FocusEvent<HTMLInputElement>) {
    if (!coordinateChangedOnBlur(event)) return;
    clearStaleHikeResult();
    requestMapFit();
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

  // Form actions keep each setting change and its result clearing together.
  // Walkthrough: CODE_NOTES.md#trip-form-actions.

  /** Select driving or hiking and discard results calculated for the previous mode (FR-3). */
  function handleModeChange(nextMode: Mode) {
    setMode(nextMode);
    clearStaleResult();
  }

  /** Store the datetime-local input's local time text and clear both plans (FR-4). */
  function handleDepartureChange(nextDepartureAt: string) {
    setDepartureAt(nextDepartureAt);
    // Changing departure shifts arrival times in the primary plan and any additional hike.
    clearStaleResult();
  }

  /** Apply slow, average, or fast pace and clear the hike that uses it (FR-12). */
  function handlePaceChange(nextPace: Pace) {
    setPace(nextPace);
    clearStaleHikingOptionsResult();
  }

  /** Change whether the hike returns to its start and clear that hike's result (FR-15). */
  function handleOutAndBackChange(nextOutAndBack: boolean) {
    setOutAndBack(nextOutAndBack);
    clearStaleHikingOptionsResult();
  }

  /** Enable or disable the hike after driving, clearing the additional hike's result. */
  function handleIncludeHikeChange(nextIncludeHikeLeg: boolean) {
    setIncludeHikeLeg(nextIncludeHikeLeg);
    clearStaleHikeResult();
  }

  /** Open the trail catalog and turn off coordinate picking. */
  function handleBrowseTrails() {
    setPickMode(null);
    setPlannerPanel("trails");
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
    requestMapFit();
  }

  /** Fill the additional hike's destination from search, clear its result, and fit the map (FR-1). */
  function handleHikePlaceSelect(place: Place) {
    setHikeDestinationLat(String(place.lat));
    setHikeDestinationLon(String(place.lon));
    clearStaleHikeResult();
    requestMapFit();
  }

  /**
   * Select hiking mode and fill the trail's endpoints without submitting a plan (FR-63).
   */
  function handlePlanTrail(trail: Trail) {
    setMode("hiking"); // Every catalog trail is a hiking destination.
    setPlannerPanel("route");
    setOriginLat(String(trail.trailhead.lat));
    setOriginLon(String(trail.trailhead.lon));
    setDestinationLat(String(trail.destination.lat));
    setDestinationLon(String(trail.destination.lon));
    setIncludeHikeLeg(false); // This trail *is* the hike -- clear any unrelated drive+hike setup.
    clearStaleResult();
    requestMapFit();
  }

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
    const submissionId = ++latestSubmissionIdRef.current;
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
      if (latestSubmissionIdRef.current !== submissionId) return;
      setPrimaryResult(primaryPlan);

      if (mode === "driving" && includeHikeLeg && hikeDestinationPoint) {
        // Start the separate hike at the drive's destination and arrival time (ADR-015).
        const hike = await planTrip({
          mode: "hiking",
          origin: destinationPoint, // Already validated non-null at the top of this function.
          destination: hikeDestinationPoint,
          departure_at: primaryPlan.summary.arrival_at,
          options: { pace, out_and_back: outAndBack },
        });
        if (latestSubmissionIdRef.current !== submissionId) return;
        setHikeResult(hike);
      }
    } catch (err) {
      if (latestSubmissionIdRef.current !== submissionId) return; // Superseded -- nobody's waiting on this anymore.
      // Show the API error code when available; keep any completed drive visible.
      setError(err instanceof PlanTripError ? `${err.code}: ${err.message}` : String(err));
    } finally {
      // An older request must not release a newer submission's loading indicator.
      if (latestSubmissionIdRef.current === submissionId) setLoading(false);
    }
  }

  /** Return from results to the same route inputs for a new plan. */
  function handlePlanAnother() {
    invalidateInFlightRequest();
    setPrimaryResult(null);
    setHikeResult(null);
    setError(null);
    setLoading(false);
    setPickMode(null);
    setPlannerPanel("route");
  }

  return (
    <div className="app">
      <header className="app-header">
        <h1>Route Weather Planner</h1>
        <AuthBar user={currentUser} onAuthChange={setCurrentUser} />
      </header>

      {error && <p className="error">{error}</p>}

      {/* Keep catalog state across panel changes and results; recreate only the Leaflet map. */}
      <main className="planner-layout" hidden={Boolean(primaryResult)}>
        <div className="planner-map">
          {!primaryResult && (
            <MapView
              origin={originPoint}
              destination={destinationPoint}
              hikeDestination={hikeDestinationPoint}
              fitRequest={mapFitRequest}
              pickMode={pickMode}
              onPick={handleMapPick}
            />
          )}
        </div>
        <div className="planner-panel">
          <div className="planner-switcher" role="group" aria-label="Planning options">
            <button
              type="button"
              className={plannerPanel === "route" ? "active" : ""}
              aria-pressed={plannerPanel === "route"}
              onClick={() => setPlannerPanel("route")}
            >
              Plan a route
            </button>
            <button
              type="button"
              className={plannerPanel === "trails" ? "active" : ""}
              aria-pressed={plannerPanel === "trails"}
              onClick={handleBrowseTrails}
            >
              Browse trails
            </button>
          </div>

          <div hidden={plannerPanel !== "trails"}>
            <TrailCatalog currentUser={currentUser} onPlanTrail={handlePlanTrail} />
          </div>
          {!primaryResult && plannerPanel === "route" && (
            <form onSubmit={handleSubmit} className="trip-form">
              <label>
                Mode
                <select
                  value={mode}
                  onChange={(event) => handleModeChange(event.target.value as Mode)}
                >
                  <option value="hiking">Hiking</option>
                  <option value="driving">Driving</option>
                </select>
              </label>

              <fieldset>
                <legend>Origin</legend>
                {/* FR-1: search by place/address */}
                <PlaceSearch placeholder="Search a place or address..." onSelect={(place) => handlePlaceSelect("origin", place)} />
                <CoordinateInputs
                  latitudeText={originLat}
                  longitudeText={originLon}
                  onLatitudeChange={setOriginLat}
                  onLongitudeChange={setOriginLon}
                  onFocus={rememberCoordinateBeforeEdit}
                  onBlur={finishMainCoordinateEdit}
                />
                {/* FR-2: arm the adjacent map to set the origin with one click. */}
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
                  onSelect={(place) => handlePlaceSelect("destination", place)}
                />
                <CoordinateInputs
                  latitudeText={destinationLat}
                  longitudeText={destinationLon}
                  onLatitudeChange={setDestinationLat}
                  onLongitudeChange={setDestinationLon}
                  onFocus={rememberCoordinateBeforeEdit}
                  onBlur={finishMainCoordinateEdit}
                />
                <button
                  type="button"
                  className={pickMode === "destination" ? "active" : ""}
                  onClick={() => setPickMode(pickMode === "destination" ? null : "destination")}
                >
                  {pickMode === "destination" ? "Click the map..." : "Pick on map"}
                </button>
              </fieldset>

              {/* The drive goes from Origin to Destination before an optional hike (ADR-015). */}
              {mode === "driving" && (
                <label className="checkbox">
                  <input
                    type="checkbox"
                    checked={includeHikeLeg}
                    onChange={(event) => handleIncludeHikeChange(event.target.checked)}
                  />
                  Continue with a hike after the drive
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
                    onSelect={handleHikePlaceSelect}
                  />
                  <CoordinateInputs
                    latitudeText={hikeDestinationLat}
                    longitudeText={hikeDestinationLon}
                    onLatitudeChange={setHikeDestinationLat}
                    onLongitudeChange={setHikeDestinationLon}
                    onFocus={rememberCoordinateBeforeEdit}
                    onBlur={finishHikeCoordinateEdit}
                  />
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

              {pickMode && <p className="hint">Click the map to set the {PICK_MODE_LABEL[pickMode]}.</p>}

              <label>
                Departure
                <input
                  type="datetime-local"
                  value={departureAt}
                  onChange={(event) => handleDepartureChange(event.target.value)}
                />
              </label>

              {/* Hiking options apply to a standalone hike or the hike after a drive (FR-12/15). */}
              {(mode === "hiking" || includeHikeLeg) && (
                <>
                  <label>
                    Pace
                    <select
                      value={pace}
                      onChange={(event) => handlePaceChange(event.target.value as Pace)}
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
                      onChange={(event) => handleOutAndBackChange(event.target.checked)}
                    />
                    Out and back
                  </label>
                </>
              )}

              <button type="submit" disabled={loading}>
                {loading ? "Planning..." : "Plan trip"}
              </button>
            </form>
          )}
        </div>
      </main>

      {primaryResult && (
        <TripResults
          primary={primaryResult}
          hike={hikeResult}
          hikeDestination={mode === "driving" && includeHikeLeg ? hikeDestinationPoint : null}
          planningHike={mode === "driving" && includeHikeLeg && loading && !hikeResult}
          onPlanAnother={handlePlanAnother}
        />
      )}
    </div>
  );
}

/**
 * Format browser-local time as YYYY-MM-DDTHH:mm, without an offset, for datetime-local inputs.
 */
function toLocalInputValue(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  const year = date.getFullYear();
  const month = pad(date.getMonth() + 1); // JavaScript months start at zero.
  const day = pad(date.getDate());
  const hours = pad(date.getHours());
  const minutes = pad(date.getMinutes());
  return `${year}-${month}-${day}T${hours}:${minutes}`;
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

export default App;
