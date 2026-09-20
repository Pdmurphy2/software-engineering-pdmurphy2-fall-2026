// The backend stores everything internally in metric/SI on purpose
// (docs/design.md's own architecture: "conversion to imperial happens in
// the frontend") -- this is that conversion, and the only place it
// happens. Formatters return "—" for null so callers don't each need
// their own null check.

function metersToFeet(m: number): number {
  return m * 3.28084;
}

function kmToMiles(km: number): number {
  return km / 1.60934;
}

function kmhToMph(kmh: number): number {
  return kmh / 1.60934;
}

function celsiusToFahrenheit(c: number): number {
  return (c * 9) / 5 + 32;
}

export function formatDistance(meters: number): string {
  return `${kmToMiles(meters / 1000).toFixed(1)} mi`;
}

export function formatElevation(meters: number | null): string {
  return meters !== null ? `${Math.round(metersToFeet(meters))} ft` : "—";
}

export function formatTemperature(celsius: number | null): string {
  return celsius !== null ? `${celsiusToFahrenheit(celsius).toFixed(0)}°F` : "—";
}

export function formatWindGust(kmh: number | null): string {
  return kmh !== null ? `${kmhToMph(kmh).toFixed(0)} mph` : "—";
}

function mmToInches(mm: number): number {
  return mm / 25.4;
}

export function formatPrecipRate(mmPerHour: number | null): string {
  if (mmPerHour === null) return "—";
  if (mmPerHour === 0) return "None";
  // 2 decimals of in/h rounds a real light-drizzle rate (~0.04 mm/h) to
  // "0.00", reading as "none" when it isn't -- 3 decimals keeps it visible.
  return `${mmToInches(mmPerHour).toFixed(3)} in/h`;
}
