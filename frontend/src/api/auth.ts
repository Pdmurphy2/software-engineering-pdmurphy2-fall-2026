import { getCookie } from "../lib/cookies";
import type { UserOut } from "./authTypes";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

// same shape/purpose as PlanTripError in planTrip.ts -- kept as its own
// class rather than reused so callers can tell which API a failure came
// from with a plain instanceof check
export class AuthError extends Error {
  code: string;

  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

async function errorFrom(response: Response): Promise<AuthError> {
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
  return new AuthError(code, message);
}

export async function register(email: string, password: string): Promise<UserOut> {
  const response = await fetch(`${API_BASE_URL}/auth/register`, {
    method: "POST",
    credentials: "include", // without this the session/csrf cookies are never set or sent
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!response.ok) throw await errorFrom(response);
  return (await response.json()) as UserOut;
}

export async function login(email: string, password: string): Promise<UserOut> {
  const response = await fetch(`${API_BASE_URL}/auth/login`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!response.ok) throw await errorFrom(response);
  return (await response.json()) as UserOut;
}

export async function logout(): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/auth/logout`, {
    method: "POST",
    credentials: "include",
    // design.md §10: SameSite alone isn't enough on a mutating request --
    // echo back the csrf_token cookie as a header (only same-origin JS can
    // read it, so a cross-site request can't forge a match)
    headers: { "X-CSRF-Token": getCookie("csrf_token") ?? "" },
  });
  if (!response.ok) throw await errorFrom(response);
}

export async function me(): Promise<UserOut | null> {
  const response = await fetch(`${API_BASE_URL}/auth/me`, { credentials: "include" });
  if (response.status === 401) return null; // not logged in -- expected, not an error
  if (!response.ok) throw await errorFrom(response);
  return (await response.json()) as UserOut;
}
