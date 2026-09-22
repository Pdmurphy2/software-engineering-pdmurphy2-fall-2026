/** Catalog requests; HTTP failures become TrailsError, network/JSON failures propagate. */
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

/** Parse an application error or fall back to its HTTP status. */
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

/** List catalog trails, optionally filtered by a case-insensitive name search. */
export async function listTrails(query?: string): Promise<Trail[]> {
  const url = query ? `${API_BASE_URL}/trails?q=${encodeURIComponent(query)}` : `${API_BASE_URL}/trails`;
  const response = await fetch(url);
  if (!response.ok) throw await errorFrom(response);
  return (await response.json()) as Trail[];
}

/** List the signed-in user's favorited trails. */
export async function listFavorites(): Promise<Trail[]> {
  const response = await fetch(`${API_BASE_URL}/me/favorites`, { credentials: "include" });
  if (!response.ok) throw await errorFrom(response);
  return (await response.json()) as Trail[];
}

/**
 * Replace the signed-in user's rating (FR-64).
 * @param trailId Catalog trail UUID.
 * @param stars Whole-star rating from 1 through 5.
 * @param csrfToken Value read from the csrf_token cookie.
 * @returns Updated trail details, including the aggregate rating.
 * @throws {TrailsError} An unsuccessful HTTP response.
 */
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

/** Favorite a trail for the caller (idempotent -- favoriting twice is a no-op). */
export async function favoriteTrail(trailId: string, csrfToken: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/trails/${trailId}/favorite`, {
    method: "POST",
    credentials: "include",
    headers: { "X-CSRF-Token": csrfToken },
  });
  if (!response.ok) throw await errorFrom(response);
}

/** Remove a trail from the caller's favorites, if it's there. */
export async function unfavoriteTrail(trailId: string, csrfToken: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/trails/${trailId}/favorite`, {
    method: "DELETE",
    credentials: "include",
    headers: { "X-CSRF-Token": csrfToken },
  });
  if (!response.ok) throw await errorFrom(response);
}
