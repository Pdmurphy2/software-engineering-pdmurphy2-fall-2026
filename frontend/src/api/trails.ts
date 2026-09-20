const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

export interface TrailPoint {
  lat: number;
  lon: number;
}

export interface Trail {
  id: string;
  name: string;
  region: string;
  trailhead: TrailPoint;
  destination: TrailPoint;
  distance_m: number;
  elevation_gain_m: number;
  average_rating: number | null; // null = unrated, never 0
  rating_count: number;
}

export class TrailsError extends Error {
  code: string;

  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

async function errorFrom(response: Response): Promise<TrailsError> {
  let code = "UNKNOWN_ERROR";
  let message = `Request failed (${response.status})`;
  try {
    const body = await response.json();
    if (body?.detail?.error) {
      code = body.detail.error.code;
      message = body.detail.error.message;
    }
  } catch {
    // response body wasn't JSON -- keep the generic message above
  }
  return new TrailsError(code, message);
}

export async function listTrails(query?: string): Promise<Trail[]> {
  const url = query ? `${API_BASE_URL}/trails?q=${encodeURIComponent(query)}` : `${API_BASE_URL}/trails`;
  const response = await fetch(url);
  if (!response.ok) throw await errorFrom(response);
  return (await response.json()) as Trail[];
}

export async function listFavorites(): Promise<Trail[]> {
  const response = await fetch(`${API_BASE_URL}/me/favorites`, { credentials: "include" });
  if (!response.ok) throw await errorFrom(response);
  return (await response.json()) as Trail[];
}

export async function rateTrail(trailId: string, stars: number, csrfToken: string): Promise<Trail> {
  const response = await fetch(`${API_BASE_URL}/trails/${trailId}/rating`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
    body: JSON.stringify({ stars }),
  });
  if (!response.ok) throw await errorFrom(response);
  return (await response.json()) as Trail;
}

export async function favoriteTrail(trailId: string, csrfToken: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/trails/${trailId}/favorite`, {
    method: "POST",
    credentials: "include",
    headers: { "X-CSRF-Token": csrfToken },
  });
  if (!response.ok) throw await errorFrom(response);
}

export async function unfavoriteTrail(trailId: string, csrfToken: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/trails/${trailId}/favorite`, {
    method: "DELETE",
    credentials: "include",
    headers: { "X-CSRF-Token": csrfToken },
  });
  if (!response.ok) throw await errorFrom(response);
}
