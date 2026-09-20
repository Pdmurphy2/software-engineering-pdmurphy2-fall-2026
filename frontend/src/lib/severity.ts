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

// WMO weather codes (backend/app/weather/severity.py's own vocabulary).
// Covers every code severity.py's _WEATHER_CODE_SEVERITY explicitly scores,
// plus the common non-hazardous codes (1, 2 -- mainly clear, partly cloudy)
// Open-Meteo actually returns that severity.py scores as 0 via its default
// (`.get(code, 0)`) rather than listing explicitly. Deliberately NOT a 1:1
// mirror of that dict -- a code missing here falls through to a generic
// "Weather code N" rather than a guessed label.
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

export function weatherCodeLabel(code: number | null): string {
  if (code === null) return "—";
  return WEATHER_CODE_LABELS[code] ?? `Weather code ${code}`;
}
