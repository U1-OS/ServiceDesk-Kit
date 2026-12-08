import React, { useState } from "react";
import { api } from "../api";

export function LoginPage({
  businessName,
  isDemo,
  onLoggedIn,
  onSignOut,
  session,
}: {
  businessName: string;
  isDemo: boolean;
  onLoggedIn: () => void;
  onSignOut?: () => void;
  session?: any;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mfaMethod, setMfaMethod] = useState<"totp" | "recovery" | "email">("totp");
  const [totpCode, setTotpCode] = useState("");
  const [setupData, setSetupData] = useState<{ secret: string; otpauth_uri: string; qr_svg?: string } | null>(null);
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const mfaReady = Boolean(session?.mfa?.verified || session?.next === "ready");
  const mfaPending = Boolean(session?.user && !mfaReady);
  const needsSetup = Boolean(session?.next === "mfa_setup" || (session?.mfa && !session?.mfa?.enrolled));
  const [notice, setNotice] = useState("");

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
      setError(err?.message || "Invalid email or password.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDemoRole(role: "owner" | "manager" | "staff" | "family") {
    setError("");
    setBusy(true);
    try {
      await api("/api/demo/enter", {
        method: "POST",
        body: JSON.stringify({ role }),
      });
      onLoggedIn();
    } catch (err: any) {
      setError(err?.message || "Demo sign-in failed.");
    } finally {
      setBusy(false);
    }
  }

  async function startMfaSetup() {
    setError("");
    setBusy(true);
    try {
      const res = await api("/api/mfa/setup", { method: "POST" });
      setSetupData(res);
    } catch (err: any) {
      setError(err?.message || "Could not start 2FA setup.");
    } finally {
      setBusy(false);
    }
  }

  async function verifyOrConfirmMfa(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (needsSetup) {
        const res = await api("/api/mfa/confirm", {
          method: "POST",
          body: JSON.stringify({ code: totpCode.trim() }),
        });
        if (res.recovery_codes?.length) {
          setRecoveryCodes(res.recovery_codes);
        } else {
          onLoggedIn();
        }
      } else {
        await api("/api/mfa/verify", {
          method: "POST",
          body: JSON.stringify({ method: mfaMethod, code: totpCode.trim(), remember_device: true }),
        });
        onLoggedIn();
      }
    } catch (err: any) {
      setError(err?.message || "Code rejected.");
    } finally {
      setBusy(false);
    }
  }

  if (recoveryCodes) {
    return (
      <div className="x-login-wrap">
        <div className="x-login-card">
          <h1 style={{ margin: "0 0 8px", fontSize: 20 }}>Save your recovery codes</h1>
          <p className="x-label" style={{ marginBottom: 14 }}>
            Store these one-time codes safely in case you lose your authenticator app.
          </p>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, padding: 12, background: "var(--surface-2)", borderRadius: 6, fontFamily: "var(--mono)", fontSize: 12.5, marginBottom: 16 }}>
            {recoveryCodes.map((c) => <div key={c}>{c}</div>)}
          </div>
          <button type="button" className="x-btn primary" style={{ width: "100%" }} onClick={onLoggedIn}>
            Continue to Portal
          </button>
        </div>
      </div>
    );
  }

  if (mfaPending) {
    return (
      <div className="x-login-wrap">
        <div className="x-login-card">
          <h1 style={{ margin: "0 0 6px", fontSize: 20 }}>
            {needsSetup ? "Set up Two-Factor Authentication" : "Two-Factor Verification"}
          </h1>
          <p className="x-label" style={{ marginBottom: 16 }}>
            Signed in as {session.user.email}
          </p>
          {error && <div className="x-alert-err">{error}</div>}
          {needsSetup && !setupData && (
            <button type="button" className="x-btn primary" style={{ width: "100%", marginBottom: 12 }} onClick={startMfaSetup} disabled={busy}>
              Generate Authenticator Secret
            </button>
          )}
          {setupData && (
            <div style={{ marginBottom: 14, textAlign: "center" }}>
              <p className="x-label" style={{ marginBottom: 8 }}>Scan or enter manual key: <code className="mono">{setupData.secret}</code></p>
            </div>
          )}
          {(!needsSetup || setupData) && (
            <form onSubmit={verifyOrConfirmMfa}>
              {!needsSetup && (
                <div className="x-seg" style={{ width: "100%", marginBottom: 12 }}>
                  {(["totp", "recovery", "email"] as const).map((m) => (
                    <button key={m} type="button" style={{ flex: 1 }} className={mfaMethod === m ? "active" : ""} onClick={() => setMfaMethod(m)}>
                      {m === "totp" ? "Authenticator" : m === "recovery" ? "Recovery Code" : "Email Code"}
                    </button>
                  ))}
                </div>
              )}
              {!needsSetup && mfaMethod === "email" && (
                <div style={{ marginBottom: 10 }}>
                  <button
                    type="button"
                    className="x-btn sm"
                    disabled={busy}
                    onClick={async () => {
                      setError("");
                      setNotice("");
                      try {
                        await api("/api/mfa/email-code", { method: "POST" });
                        setNotice("Verification code sent to your email.");
                      } catch (err: any) {
                        setError(err?.message || "Could not send email code.");
                      }
                    }}
                  >
                    Send verification code by email
                  </button>
                  {notice && <span className="x-label" style={{ marginLeft: 8 }}>{notice}</span>}
                </div>
              )}
              <div className="x-field">
                <label>{mfaMethod === "recovery" && !needsSetup ? "Recovery code" : "6-digit code"}</label>
                <input
                  className="x-input mono"
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                  placeholder={mfaMethod === "recovery" && !needsSetup ? "XXXX-XXXX" : "123456"}
                  maxLength={24}
                  required
                />
              </div>
              <button type="submit" className="x-btn primary" style={{ width: "100%" }} disabled={busy}>
                {busy ? "Verifying..." : "Verify & Continue"}
              </button>
            </form>
          )}
          <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 14, paddingTop: 14, borderTop: "1px solid var(--line)" }}>
            {isDemo && (
              <button type="button" className="x-btn green" style={{ width: "100%" }} disabled={busy} onClick={() => handleDemoRole("owner")}>
                Sign in as Demo Owner (Skip 2FA)
              </button>
            )}
            {onSignOut && (
              <button type="button" className="x-btn" style={{ width: "100%" }} disabled={busy} onClick={onSignOut}>
                Sign out / Use another account
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="x-login-wrap">
      <div className="x-login-card">
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 18 }}>
          <span className="x-brand-mark" style={{ background: "var(--brand)", color: "#fff", width: 34, height: 34, fontSize: 15 }}>
            {businessName.slice(0, 1).toUpperCase()}
          </span>
          <div>
            <strong style={{ display: "block", fontSize: 16 }}>{businessName}</strong>
            <span className="x-label">Accounting &amp; Business Operating System</span>
          </div>
        </div>

        <h1 style={{ margin: "0 0 14px", fontSize: 19 }}>Sign in to your account</h1>

        {error && <div className="x-alert-err">{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className="x-field">
            <label htmlFor="login-email">Email address</label>
            <input
              id="login-email"
              className="x-input"
              type="email"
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
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <button type="submit" className="x-btn primary" style={{ width: "100%", marginTop: 4 }} disabled={busy}>
            {busy ? "Signing in..." : "Sign in"}
          </button>
        </form>

        {isDemo && (
          <div style={{ marginTop: 18, paddingTop: 16, borderTop: "1px solid var(--line)" }}>
            <span className="x-label">1-Click Demo Access</span>
            <button
              type="button"
              className="x-btn green"
              style={{ width: "100%", marginTop: 8 }}
              disabled={busy}
              onClick={() => handleDemoRole("owner")}
            >
              Sign in as Demo Owner
            </button>
            <div className="x-demo-grid">
              <button type="button" className="x-btn sm" disabled={busy} onClick={() => handleDemoRole("manager")}>
                Manager Demo
              </button>
              <button type="button" className="x-btn sm" disabled={busy} onClick={() => handleDemoRole("staff")}>
                Staff Demo
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
