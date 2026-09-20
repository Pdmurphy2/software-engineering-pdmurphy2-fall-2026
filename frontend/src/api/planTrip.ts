import type { PlanRequest, PlanResponse } from "./types";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

// design.md §7.5: the backend's error body is {"error": {"code", "message"}},
// wrapped by FastAPI in {"detail": ...}. A Pydantic validation failure
// (422) doesn't follow that shape at all (FastAPI's own default format
// instead) -- code/message fall back to something generic rather than
// crash trying to read a shape that isn't there.
export class PlanTripError extends Error {
  code: string;

  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

export async function planTrip(request: PlanRequest): Promise<PlanResponse> {
  const response = await fetch(`${API_BASE_URL}/trips/plan`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });

  if (!response.ok) {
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
    throw new PlanTripError(code, message);
  }

  return (await response.json()) as PlanResponse;
}
