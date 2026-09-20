// Reading a same-origin cookie by name -- used only for csrf_token, the
// one auth cookie the backend deliberately leaves non-HttpOnly so this can
// work (design.md §10's double-submit pattern; see backend/app/api/auth.py).

export function getCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}
