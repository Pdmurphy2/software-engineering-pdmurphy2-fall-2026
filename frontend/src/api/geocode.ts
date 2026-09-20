const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

export interface Place {
  label: string;
  lat: number;
  lon: number;
}

export async function searchPlaces(query: string): Promise<Place[]> {
  // mirrors the backend's min_length=2 (app/api/geocode.py) -- skip the
  // request entirely rather than send one that would just 422
  if (query.trim().length < 2) return [];

  const response = await fetch(`${API_BASE_URL}/geocode?q=${encodeURIComponent(query)}`);
  if (!response.ok) throw new Error(`geocode search failed (${response.status})`);
  return (await response.json()) as Place[];
}
