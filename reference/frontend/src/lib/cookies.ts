/** Read browser-visible cookies; the HttpOnly session cookie is unavailable here. */

/** Read and decode a visible cookie, or null if absent; use a literal-safe name such as csrf_token. */
export function getCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}
