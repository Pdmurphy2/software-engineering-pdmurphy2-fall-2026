/** Display one trip or a drive followed by a hike, including their weather timelines. */
import type { CheckpointWeather, PlanResponse } from "../api/types";
import { formatDuration, formatTime } from "../lib/datetime";
import { severityLabel, weatherCodeLabel } from "../lib/severity";
import {
  formatDistance,
  formatElevation,
  formatPrecipRate,
  formatTemperature,
  formatWindGust,
} from "../lib/units";
import { MapView } from "./MapView";

/**
 * Render one plan's summary and checkpoint timeline.
 *
 * @param props.result Plan to display, including its route and forecast checkpoints.
 * @param props.legLabel Optional heading for a leg within a combined trip.
 * @param props.showMap Show a separate map for the additional hike; defaults to false.
 * @returns The plan's summary, optional map, and checkpoint timeline.
 */
export function TripResult({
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

/**
 * Combine two plans' totals, then show each leg's results separately (ADR-015).
 *
 * @param props.drive Driving plan to the trailhead.
 * @param props.hike Hiking plan that starts after the drive.
 * @returns Combined totals followed by both legs' summaries and timelines.
 */
export function CombinedTripResult({ drive, hike }: { drive: PlanResponse; hike: PlanResponse }) {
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

