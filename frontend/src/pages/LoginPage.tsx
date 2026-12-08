import React, { useState } from "react";
import { api } from "../api";

export function LoginPage({
  businessName,
  isDemo,
  onLoggedIn,
}: {
  businessName: string;
  isDemo: boolean;
  onLoggedIn: () => void;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api("/api/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      onLoggedIn();
    } catch (err: any) {
      setError(err?.message || "Sign in failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDemoOwner() {
    setError("");
    setBusy(true);
    try {
      await api("/api/demo/enter", {
        method: "POST",
        body: JSON.stringify({ role: "owner" }),
      });
      onLoggedIn();
    } catch (err: any) {
      setError(err?.message || "Demo sign in failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="x-login-wrap">
      <div className="x-login-card">
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 18 }}>
          <span
            className="x-brand-mark"
            style={{ background: "var(--brand)", color: "#fff", width: 34, height: 34, fontSize: 15 }}
          >
            {businessName.slice(0, 1).toUpperCase()}
          </span>
          <div>
            <strong style={{ display: "block", fontSize: 16 }}>{businessName}</strong>
            <span className="x-label">Accounting &amp; Business Portal</span>
          </div>
        </div>

        <h1 style={{ margin: "0 0 16px", fontSize: 20 }}>Log in to your account</h1>

        {error && (
          <div role="alert" className="x-notice" style={{ borderLeftColor: "var(--red)", color: "var(--red)" }}>
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div className="x-field">
            <label htmlFor="login-email">Email address</label>
            <input
              id="login-email"
              className="x-input"
              autoComplete="username" type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@business.com"
            />
          </div>
          <div className="x-field">
            <label htmlFor="login-pass">Password</label>
            <input
              id="login-pass"
              className="x-input"
              autoComplete="current-password" type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <button type="submit" className="x-btn primary" style={{ width: "100%", marginTop: 4 }} disabled={busy}>
            {busy ? "Signing in..." : "Log in"}
          </button>
        </form>

        {isDemo && (
          <div style={{ marginTop: 18, paddingTop: 16, borderTop: "1px solid var(--line)" }}>
            <p className="x-label" style={{ margin: "0 0 8px" }}>
              Demo environment active
            </p>
            <button
              type="button"
              className="x-btn green"
              style={{ width: "100%" }}
              disabled={busy}
              onClick={handleDemoOwner}
            >
              Sign in as Demo Owner
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
