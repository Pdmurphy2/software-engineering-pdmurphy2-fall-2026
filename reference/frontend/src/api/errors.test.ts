/** Check real API clients with controlled HTTP replies, without contacting the backend. */
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuthError, login, me } from "./auth";
import { planTrip, PlanTripError } from "./planTrip";
import { rateTrail, TrailsError } from "./trails";

const clients = [
  {
    name: "auth",
    makeRequest: () => login("hiker@example.com", "example-password"),
    ErrorClass: AuthError,
  },
  {
    name: "trails",
    makeRequest: () => rateTrail("example-trail", 4, "example-csrf-token"),
    ErrorClass: TrailsError,
  },
  {
    name: "planning",
    makeRequest: () => planTrip({
      mode: "hiking",
      origin: { lat: 38.03, lon: -107.81 },
      destination: { lat: 38.0, lon: -107.82 },
      departure_at: "2026-10-30T14:00:00Z",
      options: { pace: "average", out_and_back: false },
    }),
    ErrorClass: PlanTripError,
  },
];

afterEach(() => {
  vi.unstubAllGlobals();
});

describe.each(clients)("$name client errors", ({ makeRequest, ErrorClass }) => {
  it("keeps the server's error code and message in the client's named error class", async () => {
    const response = new Response(JSON.stringify({
      detail: { error: { code: "EXAMPLE_ERROR", message: "The request could not be completed." } },
    }), { status: 400 });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));

    const failure = await makeRequest().catch((error: unknown) => error);

    expect(failure).toBeInstanceOf(ErrorClass);
    expect(failure).toMatchObject({
      code: "EXAMPLE_ERROR",
      message: "The request could not be completed.",
    });
  });

  it.each([
    { name: "validation errors", body: JSON.stringify({ detail: [{ msg: "Invalid input" }] }), status: 422 },
    { name: "non-JSON errors", body: "Bad Gateway", status: 502 },
  ])("uses the HTTP status fallback for $name", async ({ body, status }) => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(body, { status })));

    const failure = await makeRequest().catch((error: unknown) => error);

    expect(failure).toBeInstanceOf(ErrorClass);
    expect(failure).toMatchObject({ code: "UNKNOWN_ERROR", message: `Request failed (${status})` });
  });
});

it("treats a 401 from auth/me as signed out rather than throwing an auth error", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 401 })));

  await expect(me()).resolves.toBeNull();
});
