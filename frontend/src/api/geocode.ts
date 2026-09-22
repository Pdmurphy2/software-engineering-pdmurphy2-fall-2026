/** Place-search requests to the backend geocoding endpoint. */
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

export interface Place {
  label: string;
  lat: number;
  lon: number;
}

/**
 * Search for places or addresses matching the query (FR-1).
 *
 * @param query Free-text place or address. Fewer than two trimmed characters skips the request.
 * @returns Matching places, empty if nothing matched or the query was too short.
 * @throws If the request fails.
 */
export async function searchPlaces(query: string): Promise<Place[]> {
  if (query.trim().length < 2) return [];

  const response = await fetch(`${API_BASE_URL}/geocode?q=${encodeURIComponent(query)}`);
  if (!response.ok) throw new Error(`geocode search failed (${response.status})`);
  return (await response.json()) as Place[];
}
