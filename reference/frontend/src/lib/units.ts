/** Convert backend metric values to display units; nullable formatters show an em dash for missing data. */

function metersToFeet(meters: number): number {
  return meters * 3.28084;
}

function kmToMiles(kilometers: number): number {
  return kilometers / 1.60934;
}

function kmhToMph(kilometersPerHour: number): number {
  return kilometersPerHour / 1.60934;
}

function celsiusToFahrenheit(celsius: number): number {
  return (celsius * 9) / 5 + 32;
}

/** Format meters as miles, e.g. "3.1 mi". */
export function formatDistance(meters: number): string {
  return `${kmToMiles(meters / 1000).toFixed(1)} mi`;
}

/** Format meters as feet, or "—" if elevation is unknown. */
export function formatElevation(meters: number | null): string {
  return meters !== null ? `${Math.round(metersToFeet(meters))} ft` : "—";
}

/** Format Celsius as Fahrenheit, or "—" if unknown. */
export function formatTemperature(celsius: number | null): string {
  return celsius !== null ? `${celsiusToFahrenheit(celsius).toFixed(0)}°F` : "—";
}

/** Format km/h as mph, or "—" if unknown. */
export function formatWindGust(windGustKmh: number | null): string {
  return windGustKmh !== null ? `${kmhToMph(windGustKmh).toFixed(0)} mph` : "—";
}

function mmToInches(millimeters: number): number {
  return millimeters / 25.4;
}

/** Format mm/h as in/h, or "None"/"—" for zero/unknown. */
export function formatPrecipRate(mmPerHour: number | null): string {
  if (mmPerHour === null) return "—";
  if (mmPerHour === 0) return "None";
  // 2 decimals of in/h rounds a real light-drizzle rate (~0.04 mm/h) to
  // "0.00", reading as "none" when it isn't -- 3 decimals keeps it visible.
  return `${mmToInches(mmPerHour).toFixed(3)} in/h`;
}
