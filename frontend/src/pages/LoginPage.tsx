import React, { useState } from "react";
import { api } from "../api";
import { IconKey, IconShield } from "../components/Icons";
import { Badge } from "../components/StateNotice";

function b64urlToBuf(s: string): ArrayBuffer {
  const pad = s.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (s.length % 4)) % 4);
  const raw = atob(pad);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out.buffer;
}

function bufToB64url(buf: ArrayBuffer | null): string {
  if (!buf) return "";
  const bytes = new Uint8Array(buf);
  let bin = "";
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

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
  const [setupData, setSetupData] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const mfaReady = Boolean(session?.mfa?.verified || session?.next === "ready");
  const mfaPending = Boolean(session?.user && !mfaReady);
  const needsSetup = Boolean(session?.next === "mfa_setup" || (session?.mfa && !session?.mfa?.enrolled));
  const hasPasskey = Boolean(session?.mfa?.passkeys > 0);
  const webauthnSupported = typeof window !== "undefined" && typeof navigator?.credentials?.get === "function";

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api("/api/login", {
        method: "POST",
        skipIdempotency: true,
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
        skipIdempotency: true,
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
      const res = await api("/api/mfa/setup", { method: "POST", skipIdempotency: true });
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
          skipIdempotency: true,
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
          skipIdempotency: true,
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

  async function signInWithPasskey() {
    setError("");
    setBusy(true);
    try {
      const opts = await api("/api/mfa/passkey/options", { method: "POST", skipIdempotency: true });
      const pubKey: PublicKeyCredentialRequestOptions = {
        ...opts,
        challenge: b64urlToBuf(opts.challenge),
        allowCredentials: (opts.allowCredentials || []).map((c: any) => ({
          ...c,
          id: b64urlToBuf(c.id),
        })),
      };
      const cred = (await navigator.credentials.get({ publicKey: pubKey })) as PublicKeyCredential | null;
      if (!cred) throw new Error("Passkey prompt cancelled.");
      const resp = cred.response as AuthenticatorAssertionResponse;
      await api("/api/mfa/passkey/verify", {
        method: "POST",
        skipIdempotency: true,
        body: JSON.stringify({
          credential: {
            id: cred.id,
            rawId: bufToB64url(cred.rawId),
            type: cred.type,
            response: {
              clientDataJSON: bufToB64url(resp.clientDataJSON),
              authenticatorData: bufToB64url(resp.authenticatorData),
              signature: bufToB64url(resp.signature),
              userHandle: bufToB64url(resp.userHandle),
            },
          },
          remember_device: true,
        }),
      });
      onLoggedIn();
    } catch (err: any) {
      setError(err?.message || "Passkey authentication failed.");
    } finally {
      setBusy(false);
    }
  }

  if (recoveryCodes) {
    return (
      <div className="sd-login-wrap">
        <div className="sd-login-card">
          <h1 style={{ margin: "0 0 8px", fontSize: 20 }}>Save your recovery codes</h1>
          <p style={{ color: "var(--muted)", marginBottom: 14, fontSize: 13 }}>
            Store these one-time recovery codes offline before entering your accounting workspace.
          </p>
          <div
            className="mono"
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              gap: 8,
              padding: 12,
              background: "var(--surface-2)",
              border: "1px solid var(--line)",
              borderRadius: 8,
              fontSize: 12.5,
              marginBottom: 16,
            }}
          >
            {recoveryCodes.map((c) => <div key={c}>{c}</div>)}
          </div>
          <button type="button" className="sd-btn primary" style={{ width: "100%" }} onClick={onLoggedIn}>
            Continue to Workspace
          </button>
        </div>
      </div>
    );
  }

  if (mfaPending) {
    return (
      <div className="sd-login-wrap">
        <div className="sd-login-card">
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
            <IconShield size={20} />
            <h1 style={{ margin: 0, fontSize: 19 }}>
              {needsSetup ? "Enable Two-Factor Authentication" : "Two-Factor Verification"}
            </h1>
          </div>
          <p style={{ margin: "0 0 14px", color: "var(--muted)", fontSize: 13 }}>
            Signed in as <strong>{session.user.email}</strong>
          </p>
          {error && <div className="sd-alert error">{error}</div>}
          {notice && <div className="sd-alert info">{notice}</div>}

          {hasPasskey && webauthnSupported && !needsSetup && (
            <button
              type="button"
              className="sd-btn primary"
              style={{ width: "100%", marginBottom: 12 }}
              disabled={busy}
              onClick={signInWithPasskey}
            >
              <IconKey size={15} /> Verify with Passkey / Security Key
            </button>
          )}

          {needsSetup && !setupData && (
            <button
              type="button"
              className="sd-btn primary"
              style={{ width: "100%", marginBottom: 12 }}
              onClick={startMfaSetup}
              disabled={busy}
            >
              Generate Authenticator Secret
            </button>
          )}

          {setupData && (
            <div style={{ marginBottom: 14, padding: 10, background: "var(--surface-2)", borderRadius: 8, border: "1px solid var(--line)" }}>
              <span className="sd-label">Manual Authenticator Key</span>
              <div className="mono" style={{ fontSize: 13, marginTop: 4 }}>{setupData.secret}</div>
            </div>
          )}

          {(!needsSetup || setupData) && (
            <form onSubmit={verifyOrConfirmMfa}>
              {!needsSetup && (
                <div className="sd-seg" style={{ width: "100%", marginBottom: 12 }}>
                  {(["totp", "recovery", "email"] as const).map((m) => (
                    <button key={m} type="button" style={{ flex: 1 }} className={mfaMethod === m ? "active" : ""} onClick={() => setMfaMethod(m)}>
                      {m === "totp" ? "Authenticator" : m === "recovery" ? "Recovery" : "Email"}
                    </button>
                  ))}
                </div>
              )}

              {!needsSetup && mfaMethod === "email" && (
                <div style={{ marginBottom: 10 }}>
                  <button
                    type="button"
                    className="sd-btn sm"
                    disabled={busy}
                    onClick={async () => {
                      setError("");
                      setNotice("");
                      try {
                        await api("/api/mfa/email-code", { method: "POST", skipIdempotency: true });
                        setNotice("Verification code queued for your email.");
                      } catch (err: any) {
                        setError(err?.message || "Could not send email code.");
                      }
                    }}
                  >
                    Send verification code to email
                  </button>
                </div>
              )}

              <div className="sd-field">
                <label htmlFor="mfa-code-input">
                  {mfaMethod === "recovery" && !needsSetup ? "Recovery code" : "6-digit authenticator code"}
                </label>
                <input
                  id="mfa-code-input"
                  className="sd-input mono"
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                  placeholder={mfaMethod === "recovery" && !needsSetup ? "XXXX-XXXX" : "123456"}
                  maxLength={24}
                  required
                />
              </div>

              <button type="submit" className="sd-btn primary" style={{ width: "100%" }} disabled={busy}>
                {busy ? "Verifying..." : "Verify & Continue"}
              </button>
            </form>
          )}

          <div style={{ display: "grid", gap: 8, marginTop: 14, paddingTop: 14, borderTop: "1px solid var(--line)" }}>
            {isDemo && (
              <button type="button" className="sd-btn emerald" style={{ width: "100%" }} disabled={busy} onClick={() => handleDemoRole("owner")}>
                Sign in as Demo Owner (Skip 2FA)
              </button>
            )}
            {onSignOut && (
              <button type="button" className="sd-btn" style={{ width: "100%" }} disabled={busy} onClick={onSignOut}>
                Sign out / Switch account
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="sd-login-wrap">
      <div className="sd-login-card">
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, marginBottom: 18 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span className="sd-brand-mark" style={{ width: 36, height: 36, fontSize: 15 }}>
              {businessName.slice(0, 2).toUpperCase()}
            </span>
            <div>
              <strong style={{ display: "block", fontSize: 16 }}>{businessName}</strong>
              <span style={{ fontSize: 12, color: "var(--muted)" }}>Australian Accounting &amp; Business OS</span>
            </div>
          </div>
          <Badge tone={isDemo ? "amber" : "emerald"}>{isDemo ? "Demo Mode" : "Live"}</Badge>
        </div>

        <h1 style={{ margin: "0 0 14px", fontSize: 19 }}>Sign in to workspace</h1>

        {error && <div className="sd-alert error">{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className="sd-field">
            <label htmlFor="login-email">Email address</label>
            <input
              id="login-email"
              className="sd-input"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="owner@business.com.au"
            />
          </div>
          <div className="sd-field">
            <label htmlFor="login-pass">Password</label>
            <input
              id="login-pass"
              className="sd-input"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <button type="submit" className="sd-btn primary" style={{ width: "100%", marginTop: 4 }} disabled={busy}>
            {busy ? "Signing in..." : "Sign in"}
          </button>
        </form>

        {isDemo && (
          <div style={{ marginTop: 18, paddingTop: 16, borderTop: "1px solid var(--line)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <span className="sd-label">1-Click Demo Access</span>
              <span style={{ fontSize: 11, color: "var(--muted)" }}>Fictional data only</span>
            </div>
            <button
              type="button"
              className="sd-btn emerald"
              style={{ width: "100%", marginBottom: 8 }}
              disabled={busy}
              onClick={() => handleDemoRole("owner")}
            >
              Sign in as Demo Owner
            </button>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 6 }}>
              <button type="button" className="sd-btn sm" disabled={busy} onClick={() => handleDemoRole("manager")}>
                Manager
              </button>
              <button type="button" className="sd-btn sm" disabled={busy} onClick={() => handleDemoRole("staff")}>
                Staff
              </button>
              <button type="button" className="sd-btn sm" disabled={busy} onClick={() => handleDemoRole("family")}>
                Client
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
