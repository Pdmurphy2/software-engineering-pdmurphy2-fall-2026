/** Read the error fields shared by auth, trail, and trip-planning responses. */

/**
 * Read an application error, keeping an HTTP-status fallback for other response bodies.
 *
 * @param response Unsuccessful fetch response; its body is read once here.
 * @returns The application's detail.error code/message, or UNKNOWN_ERROR and an HTTP-status
 * message for validation responses, non-JSON bodies, or failures while reading the body.
 */
export async function readApiError(response: Response): Promise<{ code: string; message: string }> {
  // Start with a useful message even when the server did not return an application error.
  let code = "UNKNOWN_ERROR";
  let message = `Request failed (${response.status})`;

  try {
    // Application failures use detail.error; FastAPI validation failures have another shape.
    const body = await response.json();
    const applicationError = body?.detail?.error;
    if (applicationError) {
      code = applicationError.code;
      message = applicationError.message;
    }
  } catch {
    // Keep the fallback if the body cannot be read or parsed as JSON.
  }

  // Each API client wraps these fields in its existing named error class.
  return { code, message };
}
