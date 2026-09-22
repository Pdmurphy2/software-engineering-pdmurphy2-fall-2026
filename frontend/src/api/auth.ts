/** Cookie-based auth requests; network/JSON failures propagate to the caller. */
import { getCookie } from "../lib/cookies";
import type { UserOut } from "./authTypes";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

/** An unsuccessful auth response, with its API error code when available. */
export class AuthError extends Error {
  code: string;

  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

/** Read the application error, falling back to HTTP status for other response bodies. */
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

/**
 * Register a new account and sign in immediately.
 *
 * @returns The new public account identity; the browser also receives session/CSRF cookies.
 * @throws {AuthError} Any unsuccessful HTTP response, including 409 for an existing email.
 */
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

/**
 * Sign in with email and password.
 *
 * @returns The signed-in account identity; the browser also receives session/CSRF cookies.
 * @throws {AuthError} Any unsuccessful HTTP response; incorrect credentials return 401.
 */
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

/** Sign out by clearing the session, echoing the CSRF cookie back as a header (design §10). */
export async function logout(): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/auth/logout`, {
    method: "POST",
    credentials: "include",
    // Echo the readable cookie; the backend rejects a missing or mismatched token.
    headers: { "X-CSRF-Token": getCookie("csrf_token") ?? "" },
  });
  if (!response.ok) throw await errorFrom(response);
}

/** Get the current session's user, or null if not signed in (a 401 here is expected, not an error). */
export async function me(): Promise<UserOut | null> {
  const response = await fetch(`${API_BASE_URL}/auth/me`, { credentials: "include" });
  if (response.status === 401) return null;
  if (!response.ok) throw await errorFrom(response);
  return (await response.json()) as UserOut;
}
