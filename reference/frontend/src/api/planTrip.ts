/** Trip-planning requests and translation of HTTP error responses. */
import type { PlanRequest, PlanResponse } from "./types";
import { readApiError } from "./readApiError";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

/** API code/message for a failed plan; non-application errors use a generic HTTP message. */
export class PlanTripError extends Error {
  code: string;

  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

/**
 * Plan a trip via POST /trips/plan.
 *
 * @param request - Mode, origin/destination, departure time, and options.
 * @returns The route, checkpoints, and weather for the planned trip.
 * @throws {PlanTripError} If the server returns an unsuccessful HTTP status.
 * Network and successful-response JSON parsing failures propagate without wrapping.
 */
export async function planTrip(request: PlanRequest): Promise<PlanResponse> {
  const response = await fetch(`${API_BASE_URL}/trips/plan`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    const { code, message } = await readApiError(response);
    throw new PlanTripError(code, message);
  }

  return (await response.json()) as PlanResponse;
}
