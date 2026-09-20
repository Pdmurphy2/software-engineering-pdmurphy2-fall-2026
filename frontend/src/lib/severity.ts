// design.md §5.1 -- shared between the timeline (text badge) and the map
// (marker fill color), so both always agree on what a severity means.
// Extracted here once the map needed the same mapping the timeline
// already had -- a real second use, not a guess that this might be handy.

const SEVERITY_LABELS: Record<number, string> = {
  0: "Clear",
  1: "Light",
  2: "Moderate",
  3: "Severe",
  4: "Dangerous",
};

const SEVERITY_COLORS: Record<number, string> = {
  0: "#16a34a",
  1: "#2563eb",
  2: "#ca8a04",
  3: "#ea580c",
  4: "#dc2626",
};

const UNKNOWN_COLOR = "#6b7280";

export function severityLabel(severity: number | null): string {
  return severity === null ? "Unknown" : SEVERITY_LABELS[severity];
}

export function severityColor(severity: number | null): string {
  return severity === null ? UNKNOWN_COLOR : SEVERITY_COLORS[severity];
}
