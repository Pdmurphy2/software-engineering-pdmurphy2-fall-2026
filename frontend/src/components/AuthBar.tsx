import { useState } from "react";
import { AuthError, login, logout, register } from "../api/auth";
import type { UserOut } from "../api/authTypes";

interface AuthBarProps {
  user: UserOut | null;
  onAuthChange: (user: UserOut | null) => void;
}

// Login/register form when signed out; identity + logout when signed in.
// Kept separate from the trip form because an account is optional here
// (design.md's TRIPS.user_id is nullable) -- planning a trip never
// requires being logged in.
export function AuthBar({ user, onAuthChange }: AuthBarProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const account = mode === "login" ? await login(email, password) : await register(email, password);
      onAuthChange(account);
      setEmail("");
      setPassword("");
    } catch (err) {
      setError(err instanceof AuthError ? `${err.code}: ${err.message}` : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleLogout() {
    setBusy(true);
    setError(null);
    try {
      await logout();
      onAuthChange(null);
    } catch (err) {
      setError(err instanceof AuthError ? `${err.code}: ${err.message}` : String(err));
    } finally {
      setBusy(false);
    }
  }

  if (user) {
    return (
      <div className="auth-bar">
        <span>Signed in as {user.email}</span>
        <button type="button" onClick={handleLogout} disabled={busy}>
          Log out
        </button>
        {error && <p className="error">{error}</p>}
      </div>
    );
  }

  return (
    <form className="auth-bar" onSubmit={handleSubmit}>
      <div className="auth-toggle">
        <button
          type="button"
          className={mode === "login" ? "active" : ""}
          onClick={() => setMode("login")}
        >
          Log in
        </button>
        <button
          type="button"
          className={mode === "register" ? "active" : ""}
          onClick={() => setMode("register")}
        >
          Register
        </button>
      </div>
      <input
        type="email"
        placeholder="Email"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        required
      />
      <input
        type="password"
        placeholder="Password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        required
        // only register is actually constrained server-side
        // (Field(min_length=8) on RegisterRequest) -- applying this to
        // login too would wrongly block a real account whose password
        // predates that rule
        minLength={mode === "register" ? 8 : undefined}
      />
      <button type="submit" disabled={busy}>
        {busy ? "..." : mode === "login" ? "Log in" : "Register"}
      </button>
      {error && <p className="error">{error}</p>}
    </form>
  );
}
