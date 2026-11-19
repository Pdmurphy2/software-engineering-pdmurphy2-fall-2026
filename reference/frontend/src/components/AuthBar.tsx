/** Optional account sign-in, registration, and logout controls. */
import { useRef, useState } from "react";
import { AuthError, login, logout, register } from "../api/auth";
import type { UserOut } from "../api/authTypes";

interface AuthBarProps {
  user: UserOut | null;
  onAuthChange: (user: UserOut | null) => void;
}

/** Keep account actions in a compact header disclosure. */
export function AuthBar({ user, onAuthChange }: AuthBarProps) {
  const detailsRef = useRef<HTMLDetailsElement>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  /** Close the account panel after a successful account action. */
  function closePanel() {
    if (detailsRef.current) detailsRef.current.open = false;
  }

  /**
   * Run the chosen account action, displaying failures and clearing credentials on success.
   *
   * @param event Form submission; its submitter selects login or registration without a page reload.
   * @returns Resolves after validation or the request finishes; reports the account on success.
   */
  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    // The clicked submit button chooses the action; Enter defaults to the first (Log in).
    const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    const action = submitter?.value === "register" ? "register" : "login";
    if (action === "register" && password.length < 8) {
      setError("Registration password must be at least 8 characters.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      // Both actions return a public account identity; the API client handles the request.
      let account: UserOut;
      if (action === "login") {
        account = await login(email, password);
      } else {
        account = await register(email, password);
      }

      // Tell App which account signed in, then clear the fields and close the panel.
      onAuthChange(account);
      setEmail("");
      setPassword("");
      closePanel();
    } catch (err) {
      setError(err instanceof AuthError ? err.code + ": " + err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  /** End the browser session and notify the parent only after the request succeeds. */
  async function handleLogout() {
    setBusy(true);
    setError(null);
    try {
      await logout();
      onAuthChange(null);
      closePanel();
    } catch (err) {
      setError(err instanceof AuthError ? err.code + ": " + err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="auth-bar" ref={detailsRef}>
      <summary>{user ? "Account" : "Log in / Register"}</summary>
      <div className="auth-panel">
        {user ? (
          <>
            <p>Signed in as {user.email}</p>
            <button type="button" onClick={handleLogout} disabled={busy}>
              Log out
            </button>
          </>
        ) : (
          <form aria-label="Account credentials" onSubmit={handleSubmit}>
            <label>
              Email
              <input
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                required
              />
            </label>
            <label>
              Password
              <input
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                required
              />
            </label>
            <div className="auth-actions">
              <button type="submit" value="login" disabled={busy}>Log in</button>
              <button type="submit" value="register" disabled={busy}>Register</button>
            </div>
          </form>
        )}
        {error && <p className="error">{error}</p>}
      </div>
    </details>
  );
}
