/** Shared severity labels, marker colors, and weather-code descriptions. */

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

/** Human-readable severity label, or "Unknown" for null (FR-56 -- never guessed as Clear). */
export function severityLabel(severity: number | null): string {
  return severity === null ? "Unknown" : SEVERITY_LABELS[severity];
}

/** Marker/badge color for a severity level, or a neutral gray for Unknown. */
export function severityColor(severity: number | null): string {
  return severity === null ? UNKNOWN_COLOR : SEVERITY_COLORS[severity];
}

// WMO codes used by the backend; unlisted codes receive a numeric fallback label.
const WEATHER_CODE_LABELS: Record<number, string> = {
  0: "Clear",
  1: "Mainly clear",
  2: "Partly cloudy",
  3: "Overcast",
  45: "Fog",
  48: "Freezing fog",
  51: "Light drizzle",
  53: "Drizzle",
  55: "Moderate drizzle",
  56: "Freezing drizzle",
  57: "Freezing drizzle",
  61: "Light rain",
  63: "Rain",
  65: "Heavy rain",
  66: "Freezing rain",
  67: "Freezing rain",
  71: "Light snow",
  73: "Snow",
  75: "Heavy snow",
  77: "Snow grains",
  80: "Light showers",
  81: "Showers",
  82: "Violent showers",
  85: "Light snow showers",
  86: "Snow showers",
  95: "Thunderstorm",
  96: "Thunderstorm with hail",
  99: "Thunderstorm with heavy hail",
};

/** Human-readable label for a WMO weather code, or a generic fallback for an unlisted one. */
export function weatherCodeLabel(code: number | null): string {
  if (code === null) return "—";
  return WEATHER_CODE_LABELS[code] ?? `Weather code ${code}`;
}
