// Duration and time-of-day formatting, shared between the summary and the
// timeline so both display the same way -- kept separate from units.ts,
// which is specifically the metric-to-imperial conversions.

/** Format seconds as "Xh Ymin", or just "Ymin" under an hour. */
export function formatDuration(totalSeconds: number): string {
  const totalMinutes = Math.round(totalSeconds / 60);
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  return hours > 0 ? `${hours}h ${minutes}min` : `${minutes} min`;
}

/** Format an ISO timestamp as a local time-of-day, e.g. "2:45 PM". */
export function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
