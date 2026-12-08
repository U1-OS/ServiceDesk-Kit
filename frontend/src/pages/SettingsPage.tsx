import React, { useEffect, useState } from "react";
import { api } from "../api";

export function SettingsPage({
  isOwner = false,
  onToast,
}: {
  isOwner?: boolean;
  onToast: (msg: string, bad?: boolean) => void;
}) {
  const [sub, setSub] = useState("universal");
  const [ucfg, setUcfg] = useState<any>(null);
  const [entities, setEntities] = useState<any[]>([]);
  const [sec, setSec] = useState<any>(null);
  const [country, setCountry] = useState("AU");
  const [industry, setIndustry] = useState("general");
  const [busy, setBusy] = useState(false);

  async function load() {
    const [u, ac, s] = await Promise.all([
      api("/api/universal-config").catch(() => null),
      api("/api/accounting/overview").catch(() => null),
      api("/api/security/overview").catch(() => null),
    ]);
    if (u) {
      setUcfg(u);
      setCountry(u.active?.country || "AU");
      setIndustry(u.active?.industry || "general");
    }
    if (ac?.entities) setEntities(ac.entities);
    if (s) setSec(s);
  }

  useEffect(() => {
    load();
  }, []);

  async function saveUniversal(e: React.FormEvent) {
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
      onToast(err?.message || "Could not apply preset.", true);
    } finally {
      setBusy(false);
    }
  }

  async function activateEntity(id: number) {
    try {
      await api(`/api/accounting/entities/${id}/activate`, { method: "POST" });
      onToast("Active business entity switched.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Switch failed.", true);
    }
  }

  return (
    <div>
      <div className="x-page-head">
        <div>
          <h1>Settings &amp; Security</h1>
          <p className="x-page-sub">Universal country/tax presets, business entities, 2FA security &amp; portable backups</p>
        </div>
        {isOwner && (
          <div className="x-head-actions">
            <a className="x-btn" href="/api/universal-config/export" download>Export Config JSON</a>
            <a className="x-btn primary" href="/api/export/database" download>Download Database Backup</a>
          </div>
        )}
      </div>

      <div className="x-tabs" role="tablist">
        {[
          ["universal", "Regional & Industry Presets"],
          ["entities", `Business Entities (${entities.length})`],
          ["security", "Security & Sessions"],
        ].map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={sub === id} className={`x-tab ${sub === id ? "active" : ""}`} onClick={() => setSub(id)}>
            {label}
          </button>
        ))}
      </div>

      {sub === "universal" ? (
        <section className="x-card">
          <div className="x-card-head">
            <div>
              <h2 className="x-card-title plain">Universal Configuration Center</h2>
              <span className="x-label">1-click jurisdiction presets for currency, GST/VAT rate, business tax ID label &amp; payroll cycle</span>
            </div>
          </div>
          <div className="x-card-body">
            <form onSubmit={saveUniversal} style={{ maxWidth: 560 }}>
              <div className="x-form-row">
                <div className="x-field">
                  <label>Country / Tax Jurisdiction (14 Presets)</label>
                  <select className="x-select" value={country} onChange={(e) => setCountry(e.target.value)}>
                    {(ucfg?.countries || []).map((c: any) => (
                      <option key={c.code} value={c.code}>{c.name} ({c.currency} · {c.tax_label} {c.tax_rate_bp / 100}%)</option>
                    ))}
                  </select>
                </div>
                <div className="x-field">
                  <label>Industry Vertical</label>
                  <select className="x-select" value={industry} onChange={(e) => setIndustry(e.target.value)}>
                    {(ucfg?.industries || []).map((ind: any) => (
                      <option key={ind.code} value={ind.code}>{ind.name}</option>
                    ))}
                  </select>
                </div>
              </div>
              {isOwner && (
                <button type="submit" className="x-btn primary" disabled={busy}>
                  {busy ? "Applying..." : "Apply Jurisdiction Preset"}
                </button>
              )}
            </form>
          </div>
        </section>
      ) : sub === "entities" ? (
        <section className="x-card">
          <div className="x-card-head"><h2 className="x-card-title plain">Business Entities &amp; Locations</h2></div>
          <div className="x-table-wrap">
            <table className="x-table">
              <thead><tr><th>Entity Name</th><th>Location</th><th>Currency</th><th>Status</th><th className="num">Action</th></tr></thead>
              <tbody>
                {entities.map((e) => (
                  <tr key={e.id}>
                    <td><strong>{e.name}</strong></td>
                    <td>{e.location || "Primary"}</td>
                    <td>{e.currency}</td>
                    <td><span className={`x-pill ${e.is_default ? "good" : ""}`}>{e.is_default ? "Active" : "Standby"}</span></td>
                    <td className="num">
                      {!e.is_default && isOwner && (
                        <button type="button" className="x-btn sm primary" onClick={() => activateEntity(e.id)}>Switch To</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : (
        <section className="x-card">
          <div className="x-card-head">
            <div>
              <h2 className="x-card-title plain">Security Overview</h2>
              <span className="x-label">Mandatory 2FA, session integrity &amp; active devices</span>
            </div>
            <button
              type="button"
              className="x-btn sm danger"
              onClick={() => api("/api/security/sessions/revoke-others", { method: "POST" }).then(() => { onToast("Signed out all other sessions."); load(); })}
            >
              Revoke Other Sessions
            </button>
          </div>
          <div className="x-table-wrap">
            <table className="x-table">
              <thead><tr><th>Device / Method</th><th>Created</th><th>Status</th></tr></thead>
              <tbody>
                {(sec?.sessions || []).map((s: any) => (
                  <tr key={s.id}>
                    <td><strong>{s.auth_method || "session"}</strong> · {s.ip_address || "local"}</td>
                    <td>{(s.created_at || "").slice(0, 16).replace("T", " ")}</td>
                    <td><span className="x-pill good">{s.mfa_verified ? "MFA Verified" : "Pending"}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
