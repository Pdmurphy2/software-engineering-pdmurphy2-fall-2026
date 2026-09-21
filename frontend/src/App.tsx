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

// Default demo trip: Blue Lakes Trail #201 (Mt. Sneffels Wilderness,
// docs/decisions.md ADR-012/ADR-018/ADR-019/ADR-020) -- trailhead to
// Lower Blue Lake. Destination is the closest point the actual mapped
// trail comes to OSM's own Lower Blue Lake polygon (~99m -- checked
// against every point on the lake's shoreline, not just one; the trail
// crosses the outlet river and doesn't hug the shore any closer than
// that anywhere near here). Every routing instruction names the actual
// trail, not a street. In-town trails (see ADR-017) route less cleanly
// through this free engine -- a real backcountry trailhead like this one
// is the more reliable default.
const DEFAULT_ORIGIN = { lat: "38.0339793", lon: "-107.8076779" };
const DEFAULT_DESTINATION = { lat: "38.002891", lon: "-107.815990" };

// human-readable labels for the "click the map to set the ___" hint --
// pickMode's own values are field names, not always grammatical on their own
const PICK_MODE_LABEL: Record<"origin" | "destination" | "hikeDestination", string> = {
  origin: "origin",
  destination: "destination",
  hikeDestination: "hike destination",
};

function App() {
  const [mode, setMode] = useState<Mode>("hiking");
  const [originLat, setOriginLat] = useState(DEFAULT_ORIGIN.lat);
  const [originLon, setOriginLon] = useState(DEFAULT_ORIGIN.lon);
  const [destinationLat, setDestinationLat] = useState(DEFAULT_DESTINATION.lat);
  const [destinationLon, setDestinationLon] = useState(DEFAULT_DESTINATION.lon);
  const [departureAt, setDepartureAt] = useState(() => toLocalInputValue(new Date()));
  const [pace, setPace] = useState<Pace>("average");
  // defaults to a real hike-in-and-back, not a one-way traverse -- more
  // realistic for a backcountry trail than ending mid-wilderness
  const [outAndBack, setOutAndBack] = useState(true);

  // driveResult doubles as "the only result" for a plain single-mode trip
  // (hiking-only or driving-only) and as the first leg of a combined trip;
  // hikeResult only gets set when includeHikeLeg actually chains a second
  // planTrip() call (ADR-015's resolution: two separate trip plans, not
  // one multi-leg trip -- the frontend concatenates them, no schema change)
  const [driveResult, setDriveResult] = useState<PlanResponse | null>(null);
  const [hikeResult, setHikeResult] = useState<PlanResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  // found via external audit: submitting, then changing an input (e.g.
  // picking a different catalog trail) before the response arrives, let
  // the stale response land anyway and overwrite what the now-different
  // inputs actually described. Every place that changes what's being
  // planned bumps this; handleSubmit checks it's still current before
  // applying each response, so a superseded request's result is ignored
  // rather than shown.
  const requestGenerationRef = useRef(0);
  function invalidateInFlightRequest() {
    requestGenerationRef.current++;
  }

  // only offered for driving -- "drive to a trailhead, then hike" is the
  // scenario ADR-015 was built for in the first place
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

  // MapView's effect depends on this function's identity (it's what wires
  // up the click listener) -- without useCallback it's a new function on
  // every App render, which would tear down and rebuild the whole Leaflet
  // map (losing the user's zoom/pan) on every unrelated keystroke, not
  // just on an actual pick
  const handleMapPick = useCallback(
    (lat: number, lon: number) => {
      // which stale result(s) a pick invalidates depends on *which* point
      // moved -- the hike destination is independent of the drive, so
      // picking it shouldn't throw away a drive plan that's still
      // perfectly valid; origin/destination moving invalidates both,
      // since the hike's own origin is the drive's destination (the
      // trailhead)
      if (pickMode === "origin") {
        setOriginLat(String(lat));
        setOriginLon(String(lon));
        invalidateInFlightRequest();
        setDriveResult(null);
        setHikeResult(null);
      } else if (pickMode === "destination") {
        setDestinationLat(String(lat));
        setDestinationLon(String(lon));
        invalidateInFlightRequest();
        setDriveResult(null);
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

  // same reasoning as handleMapPick's clearing above -- but keyed to
  // onBlur, not onChange, so a stale route doesn't vanish mid-keystroke
  // while someone's still typing a correction, only once they're done
  // with the field
  function clearStaleResult() {
    invalidateInFlightRequest();
    setDriveResult(null);
    setHikeResult(null);
  }

  // same idea as clearStaleResult, scoped to just the hike leg -- the
  // hike destination doesn't affect the drive, so only its own result
  // needs invalidating (matches handleMapPick's hikeDestination branch)
  function clearStaleHikeResult() {
    invalidateInFlightRequest();
    setHikeResult(null);
  }

  // pace/out-and-back only ever affect whichever leg is actually hiking --
  // the primary plan when mode itself is "hiking", or just the chained
  // hike leg when mode is "driving" (the drive leg always ignores both,
  // see handleSubmit's options below), so that's the only *displayed*
  // result this clears. It still invalidates the whole in-flight
  // submission, though, not just the affected leg -- invalidateInFlightRequest()
  // bumps one shared generation counter that both legs' awaits check, so a
  // still-pending drive response gets discarded too even though pace
  // doesn't change what it should look like. Not worth a per-leg counter
  // just for that UX nicety. Found via a third external-audit pass:
  // mode/departure/pace/out-and-back changing mid-flight didn't invalidate
  // anything at all, so a response for the settings in place when submit
  // was clicked could still land and display after they'd changed -- same
  // bug class as #8, just missing from these four controls.
  function clearStaleHikingOptionsResult() {
    if (mode === "driving") {
      clearStaleHikeResult();
    } else {
      clearStaleResult();
    }
  }

  function handlePlaceSelect(field: "origin" | "destination", place: Place) {
    if (field === "origin") {
      setOriginLat(String(place.lat));
      setOriginLon(String(place.lon));
    } else {
      setDestinationLat(String(place.lat));
      setDestinationLon(String(place.lon));
    }
    clearStaleResult(); // same reasoning as handleMapPick above
  }

  // FR-63: picking a trail from the catalog pre-fills the existing trip
  // form with its trailhead/destination -- no new planning endpoint, this
  // is exactly what typing or clicking the same coordinates would do
  function handlePlanTrail(trail: Trail) {
    setMode("hiking"); // every catalog trail is a hiking destination
    setOriginLat(String(trail.trailhead.lat));
    setOriginLon(String(trail.trailhead.lon));
    setDestinationLat(String(trail.destination.lat));
    setDestinationLon(String(trail.destination.lon));
    setIncludeHikeLeg(false); // this trail *is* the hike -- clear any unrelated drive+hike setup
    clearStaleResult();
  }

  // parsed once here so both the map (markers) and the submit handler
  // agree on what "a valid point is currently entered" means; null (not
  // NaN) when a field is empty or not a real number, so the map can tell
  // "nothing set" from "something invalid". Memoized for the same reason
  // as handleMapPick above -- toPoint(...) would otherwise return a new
  // object every render even when the coordinates haven't actually changed,
  // which is exactly the kind of "different identity, same value" churn
  // that was rebuilding the map on every unrelated keystroke
  const originPoint = useMemo(() => toPoint(originLat, originLon), [originLat, originLon]);
  const destinationPoint = useMemo(() => toPoint(destinationLat, destinationLon), [destinationLat, destinationLon]);

  // the session lives in an HttpOnly cookie the frontend can't read
  // directly, so on load this is the only way to know "is someone already
  // logged in" (e.g. after a page refresh) -- a 401 here just means
  // "not logged in", not a real error, so nothing to catch/display
  const [currentUser, setCurrentUser] = useState<UserOut | null>(null);
  useEffect(() => {
    me().then(setCurrentUser);
  }, []);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();

    // found via external audit -- this comment used to claim
    // Number("") is NaN. It isn't: Number("") is 0. Submitting via raw
    // Number(originLat)/Number(originLon) meant clearing a coordinate
    // field silently sent {lat: 0, lon: ...} instead of being rejected --
    // a real, valid-looking location, just the wrong one. originPoint/
    // destinationPoint (already computed via toPoint(), which does treat
    // "" as "nothing entered") are the actual source of truth here now.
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

    // this submission's own generation -- also invalidates any earlier
    // in-flight submit, the same as picking a new point does
    const generation = ++requestGenerationRef.current;
    setLoading(true);
    setError(null);
    setDriveResult(null);
    setHikeResult(null);

    try {
      const drive = await planTrip({
        mode,
        origin: originPoint,
        destination: destinationPoint,
        departure_at: new Date(departureAt).toISOString(),
        // out_and_back always means "hike out and back," never "drive out
        // and back" -- there's no drive-home leg in this feature at all
        // (ADR-013). The backend only ever applies it for hiking mode
        // anyway (trip_planner.plan()), so this is currently inert either
        // way, but hardcoding false here keeps that correct on purpose
        // rather than by coincidence of how the backend happens to gate it.
        options: { pace, out_and_back: mode === "hiking" ? outAndBack : false },
      });
      // found via external audit: without this check, a response for a
      // submit the user has since moved on from (e.g. picked a different
      // catalog trail before this resolved) would still land and show a
      // route that no longer matches what's in the form
      if (requestGenerationRef.current !== generation) return;
      setDriveResult(drive);

      if (mode === "driving" && includeHikeLeg) {
        // ADR-015's resolution: the hike is a second, separate plan, not a
        // leg of the same one -- its origin is the drive's destination
        // (the trailhead) and its departure is the drive's arrival, which
        // is what actually chains them into one day
        const hike = await planTrip({
          mode: "hiking",
          origin: destinationPoint, // same fix as above -- already validated non-null at the top of this function
          destination: hikeDestinationPoint!,
          departure_at: drive.summary.arrival_at,
          options: { pace, out_and_back: outAndBack },
        });
        if (requestGenerationRef.current !== generation) return;
        setHikeResult(hike);
      }
    } catch (err) {
      if (requestGenerationRef.current !== generation) return; // superseded -- don't show an error for a request nobody's waiting on anymore
      // PlanTripError carries the backend's error code (design.md §7.5);
      // anything else (a network failure, etc.) is shown as-is. If the
      // drive leg already succeeded, driveResult stays set and visible --
      // a hike-leg failure doesn't erase a perfectly good drive plan.
      setError(err instanceof PlanTripError ? `${err.code}: ${err.message}` : String(err));
    } finally {
      // unconditional, not gated by generation: the submit button is
      // disabled while loading, so handleSubmit can never genuinely
      // overlap with itself -- only a trail pick / map click can bump the
      // generation mid-flight (invalidating the *result*), and that alone
      // shouldn't leave the spinner stuck on with no second submit ever
      // coming along to clear it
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

        {/* docs/decisions.md ADR-015: the drive and the hike stay two
            separate plans (not one multi-leg trip) -- this just chains
            them, drive's arrival feeding the hike's departure */}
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

        {/* docs/decisions.md ADR-017/018: routing quality genuinely differs
            here -- a backcountry trailhead has no competing road network, so
            the routing engine follows the trail cleanly; an in-town trail
            running parallel to streets may route partly along them instead */}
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
          route={driveResult?.route}
          checkpoints={driveResult?.checkpoints}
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
              // departure shifts every ETA on the drive leg, and (if
              // chained) the hike leg's departure too, since that's
              // derived from the drive's arrival -- both legs are stale
              clearStaleResult();
            }}
          />
        </label>

        {/* pace/out-and-back apply to whichever leg is actually hiking
            (FR-12, FR-15) -- a plain hiking trip, or a driving trip with a
            chained hike leg */}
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
      {driveResult && hikeResult ? (
        <CombinedTripResult drive={driveResult} hike={hikeResult} />
      ) : (
        driveResult && <TripResult result={driveResult} />
      )}
    </div>
  );
}

// <input type="datetime-local"> wants "YYYY-MM-DDTHH:mm" in the browser's
// local time, no timezone suffix -- this formats a Date the same way, so
// the form starts pre-filled with "now"
function toLocalInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

// null (not NaN) for an empty or invalid field, so the map can tell
// "nothing entered yet" from "garbage entered" -- either way, no marker
function toPoint(lat: string, lon: string): { lat: number; lon: number } | null {
  const parsedLat = Number(lat);
  const parsedLon = Number(lon);
  if (lat.trim() === "" || lon.trim() === "" || Number.isNaN(parsedLat) || Number.isNaN(parsedLon)) return null;
  return { lat: parsedLat, lon: parsedLon };
}

function TripResult({
  result,
  legLabel,
  showMap,
}: {
  result: PlanResponse;
  legLabel?: string;
  // the drive leg's route is already shown on the persistent map above
  // the form, so only the hike leg (in a combined trip) needs its own --
  // a plain single-mode trip never passes this, unchanged from before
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
          {checkpoints.map((cp) => (
            <tr key={cp.seq}>
              <td>{cp.seq}</td>
              <td>{formatTime(cp.eta)}</td>
              <td>{formatElevation(cp.elevation_m)}</td>
              <td>
                <SeverityLabel severity={cp.weather.severity} />
                <DataQualityNote weather={cp.weather} />
              </td>
              <td>
                {/* FR-23's worst-slot time and FR-28's retrieval time both
                    surfaced as a tooltip here rather than two more columns
                    -- the timeline is already at 8 columns, and both match
                    the already-shown ETA / are unremarkable in the common
                    case, so a hover beats permanent clutter. */}
                <span title={conditionTooltip(cp.eta, cp.weather)}>{weatherCodeLabel(cp.weather.weather_code)}</span>
              </td>
              <td>{formatTemperature(cp.weather.temperature_c)}</td>
              <td>{formatPrecipRate(cp.weather.precip_rate_mm_h)}</td>
              <td>{formatWindGust(cp.weather.wind_gust_kmh)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ADR-015's resolution: the drive and the hike are two independently-
// fetched PlanResponses, not one backend trip -- this is pure display
// composition (concatenate + take the worst), no new schema or endpoint.
function CombinedTripResult({ drive, hike }: { drive: PlanResponse; hike: PlanResponse }) {
  const totalDistance = drive.summary.distance_m + hike.summary.distance_m;
  const totalDuration = drive.summary.duration_s + hike.summary.duration_s;
  const worstSeverity = combineWorstSeverity(drive.summary.worst_severity, hike.summary.worst_severity);
  const totalUnknown = drive.summary.unknown_checkpoints + hike.summary.unknown_checkpoints;

  return (
    <div className="trip-result">
      <h2>Combined Trip Summary</h2>
      <ul className="summary">
        <li>Total distance: {formatDistance(totalDistance)}</li>
        <li>Total duration: {formatDuration(totalDuration)}</li>
        <li>Depart: {formatTime(drive.summary.departure_at)}</li>
        <li>Arrive at trailhead: {formatTime(drive.summary.arrival_at)}</li>
        <li>Finish hike: {formatTime(hike.summary.arrival_at)}</li>
        <li>
          Worst conditions all day: <SeverityLabel severity={worstSeverity} />
        </li>
        {totalUnknown > 0 && <li>{totalUnknown} checkpoint(s) have no forecast data</li>}
      </ul>

      <TripResult result={drive} legLabel="Drive to Trailhead" />
      <TripResult result={hike} legLabel="Hike" showMap />
    </div>
  );
}

// null means "no known severity for this leg", not "zero/mild" -- a leg
// with no forecast data shouldn't silently drag the combined worst down
function combineWorstSeverity(a: number | null, b: number | null): number | null {
  if (a === null) return b;
  if (b === null) return a;
  return Math.max(a, b);
}

// design.md §5.1: severity is always shown as color AND text, never color
// alone (NFR-14, accessibility) -- labels/colors themselves live in
// lib/severity.ts, shared with the map's checkpoint markers
function SeverityLabel({ severity }: { severity: number | null }) {
  const className = severity === null ? "severity-unknown" : `severity-${severity}`;
  return <span className={`severity ${className}`}>{severityLabel(severity)}</span>;
}

// FR-25/found via external audit: partial_data and data_quality existed in
// the API response all along but were never shown -- a checkpoint could
// read "Clear" with no indication some of its forecast window was
// actually missing. UNAVAILABLE isn't flagged here separately since
// severity already shows "Unknown" for that case (SeverityLabel above) --
// this is specifically for the *quieter* case, real data that's either
// incomplete or lower-confidence.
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

// FR-23's "worst slot's ... time" -- worst_slot_at is which of the three
// ETA-15/ETA/ETA+15 slots actually produced the worst reading, which isn't
// always the ETA slot itself. Compares parsed instants, not raw ISO
// strings -- the backend's exact serialization (fractional seconds, offset
// form) isn't a contract this should depend on for equality.
//
// FR-28/NFR-7 (found via a third external-audit pass: forecast_fetched_at
// reached the frontend's types all along but nothing ever rendered it --
// "every forecast shown includes ... retrieval time" was unmet): when this
// checkpoint's weather was actually retrieved from the provider. null for
// an UNAVAILABLE checkpoint (severity is already "Unknown" in that case,
// so there's nothing to attach a retrieval time to).
function conditionTooltip(eta: string, weather: CheckpointWeather): string | undefined {
  const parts: string[] = [];
  if (weather.forecast_fetched_at !== null) {
    parts.push(`Forecast retrieved at ${formatTime(weather.forecast_fetched_at)}`);
  }
  if (weather.worst_slot_at !== null && Date.parse(weather.worst_slot_at) !== Date.parse(eta)) {
    parts.push(`Worst conditions were at ${formatTime(weather.worst_slot_at)}, not this checkpoint's ETA`);
  }
  return parts.length > 0 ? parts.join(" -- ") : undefined;
}

export default App;
