import { useState } from "react";
import "./App.css";
import { planTrip, PlanTripError } from "./api/planTrip";
import type { Mode, Pace, PlanResponse } from "./api/types";
import { MapView } from "./components/MapView";
import { formatDuration, formatTime } from "./lib/datetime";
import { severityLabel } from "./lib/severity";
import { formatDistance, formatElevation, formatTemperature, formatWindGust } from "./lib/units";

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

  const [result, setResult] = useState<PlanResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const response = await planTrip({
        mode,
        origin: { lat: Number(originLat), lon: Number(originLon) },
        destination: { lat: Number(destinationLat), lon: Number(destinationLon) },
        departure_at: new Date(departureAt).toISOString(),
        options: { pace, out_and_back: outAndBack },
      });
      setResult(response);
    } catch (err) {
      // PlanTripError carries the backend's error code (design.md §7.5);
      // anything else (a network failure, etc.) is shown as-is
      setError(err instanceof PlanTripError ? `${err.code}: ${err.message}` : String(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="app">
      <h1>Route Weather Planner</h1>

      <form onSubmit={handleSubmit} className="trip-form">
        <label>
          Mode
          <select value={mode} onChange={(e) => setMode(e.target.value as Mode)}>
            <option value="hiking">Hiking</option>
            <option value="driving">Driving</option>
          </select>
        </label>

        {/* docs/decisions.md ADR-017/018: routing quality genuinely differs
            here -- a backcountry trailhead has no competing road network, so
            the routing engine follows the trail cleanly; an in-town trail
            running parallel to streets may route partly along them instead */}
        {mode === "hiking" && (
          <p className="hint">
            Routing follows backcountry trails cleanly. In-town trails (running alongside streets) may
            route partly along the nearest street instead of the dedicated path.
          </p>
        )}

        <fieldset>
          <legend>Origin</legend>
          <label>
            Lat
            <input value={originLat} onChange={(e) => setOriginLat(e.target.value)} inputMode="decimal" />
          </label>
          <label>
            Lon
            <input value={originLon} onChange={(e) => setOriginLon(e.target.value)} inputMode="decimal" />
          </label>
        </fieldset>

        <fieldset>
          <legend>Destination</legend>
          <label>
            Lat
            <input
              value={destinationLat}
              onChange={(e) => setDestinationLat(e.target.value)}
              inputMode="decimal"
            />
          </label>
          <label>
            Lon
            <input
              value={destinationLon}
              onChange={(e) => setDestinationLon(e.target.value)}
              inputMode="decimal"
            />
          </label>
        </fieldset>

        <label>
          Departure
          <input type="datetime-local" value={departureAt} onChange={(e) => setDepartureAt(e.target.value)} />
        </label>

        {/* pace/out-and-back only matter for hiking (FR-12, FR-15) */}
        {mode === "hiking" && (
          <>
            <label>
              Pace
              <select value={pace} onChange={(e) => setPace(e.target.value as Pace)}>
                <option value="slow">Slow</option>
                <option value="average">Average</option>
                <option value="fast">Fast</option>
              </select>
            </label>
            <label className="checkbox">
              <input type="checkbox" checked={outAndBack} onChange={(e) => setOutAndBack(e.target.checked)} />
              Out and back
            </label>
          </>
        )}

        <button type="submit" disabled={loading}>
          {loading ? "Planning..." : "Plan trip"}
        </button>
      </form>

      {error && <p className="error">{error}</p>}
      {result && <TripResult result={result} />}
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

function TripResult({ result }: { result: PlanResponse }) {
  const { summary, route, checkpoints } = result;

  return (
    <div className="trip-result">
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

      <MapView route={route} checkpoints={checkpoints} />

      <h2>Timeline</h2>
      <table className="timeline">
        <thead>
          <tr>
            <th>#</th>
            <th>ETA</th>
            <th>Elevation</th>
            <th>Conditions</th>
            <th>Temp</th>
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
              </td>
              <td>{formatTemperature(cp.weather.temperature_c)}</td>
              <td>{formatWindGust(cp.weather.wind_gust_kmh)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// design.md §5.1: severity is always shown as color AND text, never color
// alone (NFR-14, accessibility) -- labels/colors themselves live in
// lib/severity.ts, shared with the map's checkpoint markers
function SeverityLabel({ severity }: { severity: number | null }) {
  const className = severity === null ? "severity-unknown" : `severity-${severity}`;
  return <span className={`severity ${className}`}>{severityLabel(severity)}</span>;
}

export default App;
