import React, { useCallback, useEffect, useState } from "react";
import { api, fmtDateTime } from "../api";
import { IconCheck, IconDownload, IconKey, IconPlus, IconRefresh, IconShield, IconTimeline } from "../components/Icons";
import { RouteId } from "../components/nav";
import { Badge, EmptyState, ErrorBanner, LoadingCard } from "../components/StateNotice";
import { EvidenceTarget } from "../components/TransactionEvidenceDrawer";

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

/* ============================================================================
   SETTINGS & ENTITIES VIEW
   ============================================================================ */
export function SettingsView({
  isOwner,
  onToast,
  onNavigate,
}: {
  isOwner: boolean;
  onToast: (m: string, b?: boolean) => void;
  onNavigate: (r: RouteId) => void;
}) {
  const [ucfg, setUcfg] = useState<any>(null);
  const [entities, setEntities] = useState<any[]>([]);
  const [country, setCountry] = useState("AU");
  const [industry, setIndustry] = useState("general");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [u, ac] = await Promise.all([api("/api/universal-config"), api("/api/accounting/overview")]);
      setUcfg(u);
      setCountry(u?.active?.country || "AU");
      setIndustry(u?.active?.industry || "general");
      setEntities(ac?.entities || []);
    } catch (err: any) {
      setError(err?.message || "Failed to load workspace settings.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Settings &amp; Business Entities</h1>
          <p className="sd-page-sub">Country/tax presets, multi-entity workspace selector, and portable configuration bundle</p>
        </div>
        <div className="sd-head-actions">
          <button type="button" className="sd-btn" onClick={() => onNavigate("onboarding")}>Open Setup Wizard</button>
          {isOwner && (
            <a className="sd-btn primary" href="/api/universal-config/export" download>
              <IconDownload size={14} /> Export Config JSON
            </a>
          )}
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && !ucfg && <LoadingCard lines={4} />}

      {!error && ucfg && (
        <div className="sd-grid-2">
          <section className="sd-card">
            <div className="sd-card-head"><h2 className="sd-card-title">Jurisdiction &amp; Tax Preset</h2></div>
            <div className="sd-card-body">
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  setBusy(true);
                  try {
                    await api("/api/universal-config", {
                      method: "PUT",
                      body: JSON.stringify({ country, industry }),
                    });
                    onToast(`Applied ${country} / ${industry} preset.`);
                    load();
                  } catch (err: any) {
                    onToast(err?.message || "Could not update settings.", true);
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                <div className="sd-field">
                  <label>Country / Jurisdiction</label>
                  <select className="sd-select" value={country} onChange={(e) => setCountry(e.target.value)} disabled={!isOwner}>
                    {(ucfg.countries || []).map((c: any) => (
                      <option key={c.code} value={c.code}>{c.name} ({c.currency} · {c.tax_label} {c.tax_rate_bp / 100}%)</option>
                    ))}
                  </select>
                </div>
                <div className="sd-field">
                  <label>Industry Vertical</label>
                  <select className="sd-select" value={industry} onChange={(e) => setIndustry(e.target.value)} disabled={!isOwner}>
                    {(ucfg.industries || []).map((i: any) => (
                      <option key={i.code} value={i.code}>{i.name}</option>
                    ))}
                  </select>
                </div>
                {isOwner && (
                  <button type="submit" className="sd-btn primary" disabled={busy}>
                    {busy ? "Applying..." : "Apply Jurisdiction Preset"}
                  </button>
                )}
              </form>
            </div>
          </section>

          <section className="sd-card">
            <div className="sd-card-head"><h2 className="sd-card-title">Business Entities ({entities.length})</h2></div>
            <div className="sd-card-body">
              {entities.map((ent) => (
                <div key={ent.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "8px 0", borderBottom: "1px solid var(--line)" }}>
                  <div>
                    <strong>{ent.name}</strong>
                    <div style={{ fontSize: 12, color: "var(--muted)" }}>{ent.currency} · {ent.tax_number || "No tax ID set"}</div>
                  </div>
                  {ent.is_default ? (
                    <Badge tone="emerald">Active</Badge>
                  ) : isOwner ? (
                    <button
                      type="button"
                      className="sd-btn sm"
                      onClick={async () => {
                        await api(`/api/accounting/entities/${ent.id}/activate`, { method: "POST" });
                        onToast("Active entity switched.");
                        load();
                      }}
                    >
                      Switch
                    </button>
                  ) : null}
                </div>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

/* ============================================================================
   USERS, ROLES, PASSKEYS & SECURITY VIEW
   ============================================================================ */
export function UsersRolesView({
  isOwner,
  role,
  onToast,
}: {
  isOwner: boolean;
  role: string;
  onToast: (m: string, b?: boolean) => void;
}) {
  const [meSec, setMeSec] = useState<any>(null);
  const [users, setUsers] = useState<any[]>([]);
  const [orgSec, setOrgSec] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const canManage = role === "owner" || role === "manager";
  const webauthnOk = typeof window !== "undefined" && typeof navigator?.credentials?.create === "function";

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const m = await api("/api/me/security");
      setMeSec(m);
      if (canManage) {
        const [u, s] = await Promise.all([api("/api/users"), api("/api/security/overview")]);
        setUsers(u?.users || []);
        setOrgSec(s);
      }
    } catch (err: any) {
      setError(err?.message || "Failed to load security & user settings.");
    } finally {
      setLoading(false);
    }
  }, [canManage]);

  useEffect(() => {
    load();
  }, [load]);

  async function registerPasskey() {
    setBusy(true);
    try {
      const opts = await api("/api/mfa/passkey/register-options", { method: "POST", skipIdempotency: true });
      const pubKey: PublicKeyCredentialCreationOptions = {
        ...opts,
        challenge: b64urlToBuf(opts.challenge),
        user: { ...opts.user, id: b64urlToBuf(opts.user.id) },
        excludeCredentials: (opts.excludeCredentials || []).map((c: any) => ({ ...c, id: b64urlToBuf(c.id) })),
      };
      const cred = (await navigator.credentials.create({ publicKey: pubKey })) as PublicKeyCredential | null;
      if (!cred) throw new Error("Passkey creation cancelled.");
      const resp = cred.response as AuthenticatorAttestationResponse;
      await api("/api/mfa/passkey/register", {
        method: "POST",
        skipIdempotency: true,
        body: JSON.stringify({
          name: "Workspace Passkey",
          credential: {
            id: cred.id,
            rawId: bufToB64url(cred.rawId),
            type: cred.type,
            response: {
              clientDataJSON: bufToB64url(resp.clientDataJSON),
              attestationObject: bufToB64url(resp.attestationObject),
            },
          },
        }),
      });
      onToast("Passkey registered cleanly.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Passkey registration failed.", true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Users, Roles &amp; Security Controls</h1>
          <p className="sd-page-sub">Manage passkeys, 2FA recovery codes, active sessions, and staff role permissions</p>
        </div>
        <div className="sd-head-actions">
          {webauthnOk && (
            <button type="button" className="sd-btn primary" disabled={busy} onClick={registerPasskey}>
              <IconKey size={14} /> Register Passkey
            </button>
          )}
          <button
            type="button"
            className="sd-btn"
            onClick={async () => {
              await api("/api/security/sessions/revoke-others", { method: "POST" });
              onToast("Other active sessions revoked.");
              load();
            }}
          >
            Revoke Other Sessions
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && !meSec && <LoadingCard lines={4} />}

      {!error && meSec && (
        <div className="sd-grid-2">
          <section className="sd-card">
            <div className="sd-card-head">
              <h2 className="sd-card-title">Your Security &amp; Passkeys</h2>
              <Badge tone={meSec.mfa?.enrolled ? "emerald" : "amber"}>{meSec.mfa?.enrolled ? "2FA Enrolled" : "Pending 2FA"}</Badge>
            </div>
            <div className="sd-card-body">
              <div style={{ marginBottom: 12, fontSize: 13 }}>
                Recovery codes remaining: <strong>{meSec.recovery_left ?? 0}</strong>
              </div>
              <div className="sd-label" style={{ marginBottom: 6 }}>Registered Passkeys ({(meSec.passkeys || []).length})</div>
              {(meSec.passkeys || []).length === 0 ? (
                <p style={{ fontSize: 13, color: "var(--muted)", marginTop: 4 }}>No passkeys enrolled on your account yet.</p>
              ) : (
                meSec.passkeys.map((pk: any) => (
                  <div key={pk.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "6px 0", borderBottom: "1px solid var(--line)" }}>
                    <span><IconShield size={13} /> {pk.name || "Passkey"} · Added {fmtDateTime(pk.created_at)}</span>
                    <button
                      type="button"
                      className="sd-btn danger sm"
                      onClick={async () => {
                        try {
                          await api(`/api/mfa/passkeys/${pk.id}`, { method: "DELETE" });
                          onToast("Passkey removed.");
                          load();
                        } catch (err: any) {
                          onToast(err?.message || "Cannot remove sole authentication factor.", true);
                        }
                      }}
                    >
                      Remove
                    </button>
                  </div>
                ))
              )}
              {orgSec?.sessions && (
                <div style={{ marginTop: 14 }}>
                  <div className="sd-label" style={{ marginBottom: 6 }}>Active Sessions ({orgSec.sessions.length})</div>
                  {orgSec.sessions.slice(0, 6).map((s: any) => (
                    <div key={s.id} style={{ fontSize: 12.5, padding: "4px 0", color: "var(--muted)" }}>
                      <strong style={{ color: "var(--ink)" }}>{s.device_label || "Session"}</strong> · {s.ip || "local"} {s.current ? "(Current)" : ""}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>

          {canManage && (
            <section className="sd-card">
              <div className="sd-card-head"><h2 className="sd-card-title">Workspace Directory ({users.length})</h2></div>
              <div className="sd-table-wrap">
                <table className="sd-table">
                  <thead>
                    <tr>
                      <th>User</th>
                      <th>Role</th>
                      <th>2FA</th>
                      {isOwner && <th style={{ textAlign: "right" }}>Control</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {users.map((u) => (
                      <tr key={u.id}>
                        <td>
                          <strong>{u.first_name} {u.last_name}</strong>
                          <div style={{ fontSize: 12, color: "var(--muted)" }}>{u.email}</div>
                        </td>
                        <td><Badge tone="accent">{u.role}</Badge></td>
                        <td><Badge tone={u.mfa_enabled ? "emerald" : "muted"}>{u.mfa_enabled ? "On" : "Off"}</Badge></td>
                        {isOwner && (
                          <td style={{ textAlign: "right" }}>
                            <button
                              type="button"
                              className="sd-btn sm"
                              onClick={async () => {
                                await api(`/api/users/${u.id}/mfa-reset`, { method: "POST" });
                                onToast(`2FA reset required on next sign-in for ${u.email}.`);
                                load();
                              }}
                            >
                              Reset 2FA
                            </button>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}

/* ============================================================================
   AUDIT LOG VIEW (Server Paginated + Filterable + Evidence Trigger)
   ============================================================================ */
export function AuditLogView({ onInspectEvidence }: { onInspectEvidence: (t: EvidenceTarget) => void }) {
  const [data, setData] = useState<any>(null);
  const [q, setQ] = useState("");
  const [entityType, setEntityType] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams({
        page: String(page),
        page_size: "30",
        ...(entityType ? { entity_type: entityType } : {}),
        ...(q.trim() ? { q: q.trim() } : {}),
      });
      const res = await api(`/api/audit?${qs.toString()}`);
      setData(res);
    } catch (err: any) {
      setError(err?.message || "Failed to load audit log.");
    } finally {
      setLoading(false);
    }
  }, [page, entityType, q]);

  useEffect(() => {
    load();
  }, [load]);

  const events: any[] = data?.events || [];
  const evidenceTypes = new Set(["invoice", "payment", "refund", "expense", "bill", "bank_line"]);

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Immutable Audit Log</h1>
          <p className="sd-page-sub">Chronological ledger trail with actor attribution and one-click evidence timeline lookup</p>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && !data && <LoadingCard lines={6} />}

      {!error && data && (
        <section className="sd-card">
          <div className="sd-filter-bar">
            <select className="sd-select" style={{ width: 200 }} value={entityType} onChange={(e) => { setEntityType(e.target.value); setPage(1); }}>
              <option value="">All Record Types</option>
              <option value="invoice">Invoices</option>
              <option value="supplier_bill">Supplier Bills</option>
              <option value="payment">Payments</option>
              <option value="bank_line">Bank Lines</option>
              <option value="expense">Expenses</option>
              <option value="journal_entry">Journals</option>
              <option value="user">Users &amp; Auth</option>
            </select>
            <input className="sd-input" style={{ width: 260 }} placeholder="Search action, actor, or detail..." value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
          </div>
          {events.length === 0 ? (
            <EmptyState title="No audit events found" detail="Adjust search filter or record type." />
          ) : (
            <div className="sd-table-wrap">
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Timestamp</th>
                    <th>Actor</th>
                    <th>Action</th>
                    <th>Entity &amp; Detail</th>
                    <th style={{ textAlign: "right" }}>Evidence</th>
                  </tr>
                </thead>
                <tbody>
                  {events.map((a) => {
                    const mappedType = a.entity_type === "supplier_bill" ? "bill" : a.entity_type;
                    const canInspect = evidenceTypes.has(mappedType) && /^\d+$/.test(String(a.entity_id || ""));
                    return (
                      <tr key={a.id}>
                        <td className="mono" style={{ fontSize: 12 }}>{fmtDateTime(a.created_at)}</td>
                        <td>
                          <strong>{a.actor_name || `User #${a.user_id || 0}`}</strong>
                          <div style={{ fontSize: 11.5, color: "var(--muted)" }}>{a.actor_role || "system"}</div>
                        </td>
                        <td><Badge tone="accent">{a.action}</Badge></td>
                        <td>
                          <span className="mono">{a.entity_type} {a.entity_id ? `#${a.entity_id}` : ""}</span>
                          {a.detail && <div style={{ fontSize: 12, color: "var(--muted)" }}>{a.detail}</div>}
                        </td>
                        <td style={{ textAlign: "right" }}>
                          {canInspect && (
                            <button
                              type="button"
                              className="sd-btn sm"
                              onClick={() => onInspectEvidence({ entityType: mappedType, entityId: Number(a.entity_id) })}
                            >
                              <IconTimeline size={13} /> Timeline
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
          {data.total > 30 && (
            <div className="sd-filter-bar">
              <span style={{ fontSize: 12.5, color: "var(--muted)" }}>Page {page} · {data.total} audit events</span>
              <div style={{ display: "flex", gap: 6 }}>
                <button type="button" className="sd-btn sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Prev</button>
                <button type="button" className="sd-btn sm" disabled={page * 30 >= data.total} onClick={() => setPage((p) => p + 1)}>Next</button>
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
}

/* ============================================================================
   INTEGRATIONS VIEW (Xero Sync, External Accountant Access, Automations)
   ============================================================================ */
export function IntegrationsView({ isOwner, onToast }: { isOwner: boolean; onToast: (m: string, b?: boolean) => void }) {
  const [xero, setXero] = useState<any>(null);
  const [adv, setAdv] = useState<any>(null);
  const [accountants, setAccountants] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [firm, setFirm] = useState("");
  const [email, setEmail] = useState("");
  const [packUrl, setPackUrl] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [xs, ad] = await Promise.all([api("/api/xero/status"), api("/api/accounting/advanced")]);
      setXero(xs);
      setAdv(ad);
      if (isOwner) {
        const accRes = await api("/api/accounting/accountant-access");
        setAccountants(accRes?.access || []);
      }
    } catch (err: any) {
      setError(err?.message || "Failed to load integrations.");
    } finally {
      setLoading(false);
    }
  }, [isOwner]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Integrations, Accountant Pack &amp; Automations</h1>
          <p className="sd-page-sub">External ledger sync, read-only accountant portal links, and workflow automation rules</p>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && !xero && <LoadingCard lines={4} />}

      {!error && xero && (
        <div className="sd-grid-2">
          <section className="sd-card">
            <div className="sd-card-head">
              <h2 className="sd-card-title">Xero &amp; External Feed Bridges</h2>
              <Badge tone={xero.connected ? "emerald" : "muted"}>{xero.connected ? "Connected" : "Configured / Offline"}</Badge>
            </div>
            <div className="sd-card-body">
              <p style={{ marginTop: 0, fontSize: 13 }}>
                Invoices queued for external ledger sync: <strong>{xero.pending ?? 0}</strong>
              </p>
              <div className="sd-chip-row">
                {isOwner && !xero.connected && (
                  <button
                    type="button"
                    className="sd-btn primary"
                    onClick={async () => {
                      const res = await api("/api/xero/connect", { method: "POST" });
                      if (res.authorize_url) window.open(res.authorize_url, "_blank");
                      else onToast(res.message || "Xero connect updated.");
                      load();
                    }}
                  >
                    Connect Xero OAuth
                  </button>
                )}
                {xero.connected && (
                  <button
                    type="button"
                    className="sd-btn emerald"
                    onClick={async () => {
                      const res = await api("/api/xero/sync", { method: "POST" });
                      onToast(`Synced ${res.pushed || 0} invoice(s).`);
                      load();
                    }}
                  >
                    Sync Invoices Now
                  </button>
                )}
              </div>
              <div style={{ marginTop: 14, paddingTop: 12, borderTop: "1px solid var(--line)", fontSize: 12, color: "var(--muted)" }}>
                <strong>Scope Transparency:</strong> Australian Open Banking (CDR) and ATO SBR/STP require registered aggregator/DSP accreditation; CSV statement imports and BAS working packs operate natively offline/locally.
              </div>
            </div>
          </section>

          {isOwner && (
            <section className="sd-card">
              <div className="sd-card-head"><h2 className="sd-card-title">External Accountant Access ({accountants.length})</h2></div>
              <div className="sd-card-body">
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    const res = await api("/api/accounting/accountant-access", {
                      method: "POST",
                      body: JSON.stringify({ accountant_name: name, firm_name: firm, email }),
                    });
                    setPackUrl(res.pack_url || "");
                    onToast("Read-only accountant invite issued.");
                    setName("");
                    setFirm("");
                    setEmail("");
                    load();
                  }}
                >
                  <div className="sd-form-grid">
                    <div className="sd-field"><label>Accountant Name</label><input className="sd-input" required value={name} onChange={(e) => setName(e.target.value)} /></div>
                    <div className="sd-field"><label>Practice / Firm</label><input className="sd-input" required value={firm} onChange={(e) => setFirm(e.target.value)} /></div>
                  </div>
                  <div className="sd-field"><label>Email</label><input className="sd-input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></div>
                  <button type="submit" className="sd-btn primary sm"><IconPlus size={13} /> Invite Accountant</button>
                </form>
                {packUrl && (
                  <div className="sd-alert info" style={{ marginTop: 10 }}>
                    <span>Read-only pack URL: <a href={packUrl} target="_blank" rel="noreferrer">{packUrl}</a></span>
                  </div>
                )}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}

/* ============================================================================
   BACKUPS & DISASTER RECOVERY VIEW (Owner Only)
   ============================================================================ */
export function BackupsView({ onToast }: { onToast: (m: string, b?: boolean) => void }) {
  const [data, setData] = useState<any>(null);
  const [verifyReport, setVerifyReport] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api("/api/backups");
      setData(res);
      if (res?.last_verified_detail) setVerifyReport(res.last_verified_detail);
    } catch (err: any) {
      setError(err?.message || "Failed to load backup inventory.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Backups &amp; Integrity Verification</h1>
          <p className="sd-page-sub">Encrypted local backups, SHA-256 verification checks, and disaster recovery exports</p>
        </div>
        <div className="sd-head-actions">
          <a className="sd-btn" href="/api/export/csv" download><IconDownload size={14} /> Portable CSV Pack</a>
          {data?.backend === "sqlite" && (
            <a className="sd-btn" href="/api/export/database" download><IconDownload size={14} /> Download DB Copy</a>
          )}
          <button
            type="button"
            className="sd-btn"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                const rep = await api("/api/backups/verify", { method: "POST" });
                setVerifyReport(rep);
                onToast(`Verified ${rep.file} (${rep.sha256?.slice(0, 12) || "ok"}).`);
                load();
              } catch (err: any) {
                onToast(err?.message || "Backup verification failed.", true);
              } finally {
                setBusy(false);
              }
            }}
          >
            <IconCheck size={14} /> Verify Latest Backup
          </button>
          <button
            type="button"
            className="sd-btn primary"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                const res = await api("/api/backups/run", { method: "POST" });
                onToast(`Created snapshot ${res.created}.`);
                load();
              } catch (err: any) {
                onToast(err?.message || "Backup snapshot failed.", true);
              } finally {
                setBusy(false);
              }
            }}
          >
            <IconRefresh size={14} /> Create Snapshot Now
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && !data && <LoadingCard lines={4} />}

      {!error && data && (
        <div className="sd-grid-2">
          <section className="sd-card">
            <div className="sd-card-head">
              <h2 className="sd-card-title">Backup Status ({data.count} retained)</h2>
              <Badge tone={verifyReport?.verified ? "emerald" : "amber"}>
                {verifyReport?.verified ? "Verified Healthy" : "Unverified"}
              </Badge>
            </div>
            <div className="sd-card-body">
              <div><strong>Backend Engine:</strong> {data.backend}</div>
              <div><strong>Latest File:</strong> <span className="mono">{data.latest?.name || "None created yet"}</span></div>
              <div><strong>Last Verified At:</strong> {data.last_verified_at ? fmtDateTime(data.last_verified_at) : "Never"}</div>
              {verifyReport && (
                <div style={{ marginTop: 10, padding: 10, background: "var(--surface-2)", borderRadius: 8, border: "1px solid var(--line)", fontSize: 12 }}>
                  <div>
                    <strong>Integrity Check:</strong> {verifyReport.verified ? "Passed (SQLite header + PRAGMA ok)" : "Failed"}
                    {verifyReport.counts && ` · Users: ${verifyReport.counts.users}, Invoices: ${verifyReport.counts.invoices}, Journals: ${verifyReport.counts.journals}`}
                  </div>
                  <div className="mono" style={{ wordBreak: "break-all" }}><strong>SHA-256:</strong> {verifyReport.sha256}</div>
                </div>
              )}
            </div>
          </section>

          <section className="sd-card">
            <div className="sd-card-head"><h2 className="sd-card-title">Retention Archive</h2></div>
            <div className="sd-table-wrap">
              {(data.backups || []).length === 0 ? (
                <EmptyState title="No snapshot archives yet" detail="Click Create Snapshot Now to generate an integrity-checked archive." />
              ) : (
                <table className="sd-table">
                  <thead>
                    <tr>
                      <th>Archive Filename</th>
                      <th className="num">Size (bytes)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.backups.map((b: any) => (
                      <tr key={b.name}>
                        <td className="mono" style={{ fontSize: 12 }}>{b.name}</td>
                        <td className="num">{Number(b.bytes || 0).toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
