/** Show a plan's map, summary, checkpoints, and optional full timeline. */
import { useState } from "react";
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

interface TripResultsProps {
  primary: PlanResponse;
  hike?: PlanResponse | null;
  hikeDestination?: { lat: number; lon: number } | null;
  planningHike?: boolean;
  onPlanAnother: () => void;
}

/**
 * Show one selected leg at a time while retaining combined totals for drive plus hike.
 *
 * @param props.primary The standalone plan, or the driving leg of a combined trip.
 * @param props.hike The second leg when a drive continues as a hike.
 * @param props.hikeDestination The optional hike endpoint marker on the driving map.
 * @param props.planningHike Whether the second request is still in progress.
 * @param props.onPlanAnother Return to the preserved planning inputs.
 * @returns The results screen with a map, compact checkpoints, and full table.
 */
export function TripResults({ primary, hike, hikeDestination, planningHike = false, onPlanAnother }: TripResultsProps) {
  const [activeLeg, setActiveLeg] = useState<"primary" | "hike">("primary");
  const [selectedCheckpointSeq, setSelectedCheckpointSeq] = useState<number | null>(null);
  const [showDetails, setShowDetails] = useState(false);

  // Choose display values on each render: a standalone plan, the drive, or the additional hike.
  let selectedResult = primary;
  let legHeading = "Summary";
  if (hike && activeLeg === "hike") {
    selectedResult = hike;
    legHeading = "Hike";
  } else if (hike) {
    legHeading = "Drive to Trailhead";
  }

  /** Keep selection tied to the displayed leg when switching map and list. */
  function chooseLeg(leg: "primary" | "hike") {
    setActiveLeg(leg);
    setSelectedCheckpointSeq(null);
  }

  return (
    <main className="results-page">
      <h2>Route results</h2>
      <div className="results-layout">
        <div className="results-map">
          <MapView
            route={selectedResult.route}
            checkpoints={selectedResult.checkpoints}
            hikeDestination={activeLeg === "primary" ? hikeDestination : null}
            selectedCheckpointSeq={selectedCheckpointSeq}
            onSelectCheckpoint={setSelectedCheckpointSeq}
          />
        </div>

        <div className="results-panel">
          {hike && <CombinedSummary drive={primary} hike={hike} />}
          {planningHike && <p role="status">Planning hike...</p>}

          {hike && (
            <div className="leg-switcher" role="group" aria-label="Trip leg">
              <button
                type="button"
                className={activeLeg === "primary" ? "active" : ""}
                aria-pressed={activeLeg === "primary"}
                onClick={() => chooseLeg("primary")}
              >
                Drive
              </button>
              <button
                type="button"
                className={activeLeg === "hike" ? "active" : ""}
                aria-pressed={activeLeg === "hike"}
                onClick={() => chooseLeg("hike")}
              >
                Hike
              </button>
            </div>
          )}

          <h2>{legHeading}</h2>
          <LegSummary result={selectedResult} />

          <h2>Checkpoints</h2>
          <ol className="checkpoint-list" aria-label="Checkpoints">
            {selectedResult.checkpoints.map((checkpoint) => (
              <li key={checkpoint.seq}>
                <button
                  type="button"
                  className={selectedCheckpointSeq === checkpoint.seq ? "active" : ""}
                  aria-pressed={selectedCheckpointSeq === checkpoint.seq}
                  onClick={() => setSelectedCheckpointSeq(checkpoint.seq)}
                >
                  <strong>Checkpoint {checkpoint.seq}</strong>
                  <span>{formatTime(checkpoint.eta)}</span>
                  <SeverityLabel severity={checkpoint.weather.severity} />
                  <span>{weatherCodeLabel(checkpoint.weather.weather_code)}</span>
                </button>
              </li>
            ))}
          </ol>
        </div>
      </div>

      <button
        type="button"
        className="details-toggle"
        aria-expanded={showDetails}
        aria-controls="timeline-details"
        onClick={() => setShowDetails((current) => !current)}
      >
        {showDetails ? "Hide details" : "Show details"}
      </button>
      <section id="timeline-details" hidden={!showDetails}>
        <TimelineTable result={selectedResult} />
      </section>

      <button type="button" className="plan-another" onClick={onPlanAnother}>
        Plan another route
      </button>
    </main>
  );
}

/** Show the current leg's totals and worst conditions. */
function LegSummary({ result }: { result: PlanResponse }) {
  const { summary } = result;
  return (
    <ul className="summary">
      <li>Distance: {formatDistance(summary.distance_m)}</li>
      <li>Duration: {formatDuration(summary.duration_s)}</li>
      <li>Arrival: {formatTime(summary.arrival_at)}</li>
      <li>
        Worst conditions: <SeverityLabel severity={summary.worst_severity} />
        {summary.worst_checkpoint_seq !== null && " at checkpoint " + summary.worst_checkpoint_seq}
      </li>
      {summary.unknown_checkpoints > 0 && <li>{summary.unknown_checkpoints} checkpoint(s) have no forecast data</li>}
    </ul>
  );
}

/** Add the drive and hike totals without merging their checkpoint sequences. */
function CombinedSummary({ drive, hike }: { drive: PlanResponse; hike: PlanResponse }) {
  const totalDistanceM = drive.summary.distance_m + hike.summary.distance_m;
  const totalDurationSeconds = drive.summary.duration_s + hike.summary.duration_s;
  const worstSeverity = combineWorstSeverity(drive.summary.worst_severity, hike.summary.worst_severity);
  const totalUnknownCheckpoints = drive.summary.unknown_checkpoints + hike.summary.unknown_checkpoints;

  return (
    <section>
      <h2>Combined Trip Summary</h2>
      <ul className="summary">
        <li>Total distance: {formatDistance(totalDistanceM)}</li>
        <li>Total duration: {formatDuration(totalDurationSeconds)}</li>
        <li>Depart: {formatTime(drive.summary.departure_at)}</li>
        <li>Arrive at trailhead: {formatTime(drive.summary.arrival_at)}</li>
        <li>Finish hike: {formatTime(hike.summary.arrival_at)}</li>
        <li>Worst conditions all day: <SeverityLabel severity={worstSeverity} /></li>
        {totalUnknownCheckpoints > 0 && <li>{totalUnknownCheckpoints} checkpoint(s) have no forecast data</li>}
      </ul>
    </section>
  );
}

/** Preserve the original full-width weather timeline for the selected leg. */
function TimelineTable({ result }: { result: PlanResponse }) {
  return (
    <>
      <h2>Timeline</h2>
      <div className="timeline-scroll">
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
            {result.checkpoints.map((checkpoint) => (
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
                  <span title={conditionTooltip(checkpoint.eta, checkpoint.weather)}>
                    {weatherCodeLabel(checkpoint.weather.weather_code)}
                  </span>
                </td>
                <td>{formatTemperature(checkpoint.weather.temperature_c)}</td>
                <td>{formatPrecipRate(checkpoint.weather.precip_rate_mm_h)}</td>
                <td>{formatWindGust(checkpoint.weather.wind_gust_kmh)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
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
