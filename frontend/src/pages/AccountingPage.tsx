import { EntryDialog, type Entry } from "../components/EntryDialog";
import React, { useEffect, useState } from "react";
import { api, fmtMoney } from "../api";

export function AccountingPage({
  initialSub = "reports",
  onToast,
}: {
  initialSub?: string;
  onToast: (msg: string, bad?: boolean) => void;
}) {
  const [entry, setEntry] = useState<Entry | null>(null);
  const [sub, setSub] = useState(initialSub);
  const [acct, setAcct] = useState<any>(null);
  const [adv, setAdv] = useState<any>(null);
  const [lockDate, setLockDate] = useState("");
  const [loadError, setLoadError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setSub(initialSub);
  }, [initialSub]);

  async function load() {
    setLoadError("");
    setLoading(true);
    try {
      const [ac, ad] = await Promise.all([
        api("/api/accounting/overview"),
        api("/api/accounting/advanced"),
      ]);
      setAcct(ac);
      setAdv(ad);
      setLockDate(ad?.lock_date || "");
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : "Request failed.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function saveLock(val: string) {
    try {
      await api("/api/accounting/lock-date", {
        method: "PUT",
        body: JSON.stringify({ lock_date: val }),
      });
      onToast(val ? `Accounting period locked through ${val}.` : "Accounting period unlocked.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not update lock date.", true);
    }
  }

  async function depreciateAsset(id: number) {
    try {
      const res = await api(`/api/accounting/fixed-assets/${id}/depreciate`, { method: "POST" });
      onToast(`Posted depreciation journal #${res.journal_id} (${fmtMoney(res.depreciated_cents)}).`);
      load();
    } catch (err: any) {
      onToast(err?.message || "Depreciation failed.", true);
    }
  }

  async function runAutomation(id: number) {
    try {
      const res = await api(`/api/accounting/automations/${id}/run`, { method: "POST" });
      onToast(res.summary || "Automation executed.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Automation failed.", true);
    }
  }

  const bs = acct?.balance_sheet || {};
  const ar = bs.ageing?.receivables || {};
  const ap = bs.ageing?.payables || {};
  const coa: any[] = acct?.coa || [];
  const assets: any[] = adv?.fixed_assets || [];
  const automations: any[] = adv?.automations || [];
  const autoRuns: any[] = adv?.automation_runs || [];
  const accountants: any[] = adv?.accountant_access || [];

  if (loadError) return <div className="x-notice" role="alert"><strong>Unable to load accounting.</strong> {loadError} <button className="x-btn sm" onClick={() => window.location.reload()}>Retry</button></div>;

  return (
    <div>
      {entry && <EntryDialog entry={entry} close={() => setEntry(null)} saved={() => { setEntry(null); load(); }} />}
      <div className="x-page-head">
        <div>
          <h1>Accounting</h1>
          <p className="x-page-sub">Financial statements, Chart of Accounts, Fixed Assets, Lock Dates &amp; Automations</p>
        </div>
        <div className="x-head-actions">
          <a className="x-btn" href="/api/accounting/statements/print" target="_blank" rel="noopener">
            Print Statements
          </a>
          <a className="x-btn primary" href="/api/accounting/trial-balance.csv" download>
            Trial Balance CSV
          </a>
        </div>
      </div>

      <div className="x-notice">
        <strong>Bookkeeping &amp; tax-helper workspace:</strong> Figures are computed deterministically from your recorded ledger. Always verify final BAS, GST/VAT, and year-end lodgements with a registered accountant or tax agent.
      </div>

      <div className="x-tabs" role="tablist">
        {[
          ["reports", "Reports & Ageing"],
          ["coa", `Chart of Accounts (${coa.length})`],
          ["assets", `Fixed Assets (${assets.length})`],
          ["controls", "Lock Dates & Accountant"],
          ["automations", `Automations (${automations.length})`],
        ].map(([id, label]) => (
          <button
            key={id}
            type="button"
            className={`x-tab ${sub === id ? "active" : ""}`}
            onClick={() => setSub(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="x-card"><div className="x-card-body">Loading accounting workspace...</div></div>
      ) : sub === "reports" ? (
        <div className="x-grid-2">
          <section className="x-card">
            <div className="x-card-head"><h2 className="x-card-title plain">Balance Sheet Summary</h2></div>
            <div className="x-table-wrap">
              <table className="x-table">
                <tbody>
                  <tr><td>Cash at Bank</td><td className="num">{fmtMoney(bs.assets?.cash_at_bank_cents)}</td></tr>
                  <tr><td>Accounts Receivable</td><td className="num">{fmtMoney(bs.assets?.accounts_receivable_cents)}</td></tr>
                  <tr><td><strong>Total Assets</strong></td><td className="num"><strong>{fmtMoney(bs.assets?.total_cents)}</strong></td></tr>
                  <tr><td>Accounts Payable</td><td className="num">{fmtMoney(bs.liabilities?.accounts_payable_cents)}</td></tr>
                  <tr><td>Estimated Tax Payable</td><td className="num">{fmtMoney(bs.liabilities?.tax_payable_cents)}</td></tr>
                  <tr><td><strong>Total Liabilities</strong></td><td className="num"><strong>{fmtMoney(bs.liabilities?.total_cents)}</strong></td></tr>
                  <tr><td><strong>Net Equity</strong></td><td className="num"><strong>{fmtMoney(bs.equity?.total_cents)}</strong></td></tr>
                </tbody>
              </table>
            </div>
          </section>

          <section className="x-card">
            <div className="x-card-head"><h2 className="x-card-title plain">Aged Receivables &amp; Payables</h2></div>
            <div className="x-table-wrap">
              <table className="x-table">
                <thead>
                  <tr>
                    <th>Bucket</th>
                    <th className="num">Current</th>
                    <th className="num">1–30d</th>
                    <th className="num">31–60d</th>
                    <th className="num">60+d</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td><strong>Receivables (AR)</strong></td>
                    <td className="num">{fmtMoney(ar.current)}</td>
                    <td className="num">{fmtMoney(ar.d1_30)}</td>
                    <td className="num">{fmtMoney(ar.d31_60)}</td>
                    <td className="num">{fmtMoney(ar.d60_plus)}</td>
                  </tr>
                  <tr>
                    <td><strong>Payables (AP)</strong></td>
                    <td className="num">{fmtMoney(ap.current)}</td>
                    <td className="num">{fmtMoney(ap.d1_30)}</td>
                    <td className="num">{fmtMoney(ap.d31_60)}</td>
                    <td className="num">{fmtMoney(ap.d60_plus)}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>
      ) : sub === "coa" ? (
        <section className="x-card">
          <div className="x-card-head"><h2 className="x-card-title plain">Chart of Accounts</h2></div>
          <div className="x-table-wrap">
            <table className="x-table">
              <thead>
                <tr>
                  <th>Code</th>
                  <th>Account Name</th>
                  <th>Type</th>
                  <th>Tax Default</th>
                </tr>
              </thead>
              <tbody>
                {coa.map((c) => (
                  <tr key={c.code}>
                    <td style={{ fontFamily: "var(--mono)", fontWeight: 600 }}>{c.code}</td>
                    <td>{c.name}</td>
                    <td><span className="x-pill">{c.acct_type}</span></td>
                    <td>{c.tax_default || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : sub === "assets" ? (
        <section className="x-card">
          <div className="x-card-head"><h2 className="x-card-title plain">Fixed Assets &amp; Straight-Line Depreciation</h2><button className="x-btn" onClick={() => setEntry({kind: "asset"})}>New asset</button></div>
          <div className="x-table-wrap">
            <table className="x-table">
              <thead>
                <tr>
                  <th>Asset</th>
                  <th className="num">Cost</th>
                  <th className="num">Accum. Dep.</th>
                  <th className="num">Net Book Value</th>
                  <th className="num">Action</th>
                </tr>
              </thead>
              <tbody>
                {assets.length === 0 ? (
                  <tr><td colSpan={5} style={{ textAlign: "center", color: "var(--muted)", padding: 28 }}>No fixed assets registered yet.</td></tr>
                ) : (
                  assets.map((a) => (
                    <tr key={a.id}>
                      <td><strong>{a.asset_code}</strong> · {a.name}</td>
                      <td className="num">{fmtMoney(a.cost_cents)}</td>
                      <td className="num">{fmtMoney(a.accumulated_depreciation_cents)}</td>
                      <td className="num"><strong>{fmtMoney(a.net_book_value_cents)}</strong></td>
                      <td className="num">
                        {a.status === "active" ? (
                          <button type="button" className="x-btn sm primary" onClick={() => depreciateAsset(a.id)}>
                            Post Dep ({fmtMoney(a.monthly_depreciation_cents)})
                          </button>
                        ) : (
                          <span className="x-pill">{a.status}</span>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : sub === "controls" ? (
        <div className="x-col">
          <section className="x-card">
            <div className="x-card-head">
              <div>
                <h2 className="x-card-title plain">Accounting Period Lock Date</h2>
                <span className="x-label">Blocks journals, bills, depreciation, and asset entries dated on or before this date</span>
              </div>
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <input
                  type="date"
                  className="x-input"
                  style={{ width: 165 }}
                  value={lockDate}
                  onChange={(e) => setLockDate(e.target.value)}
                />
                <button type="button" className="x-btn primary sm" onClick={() => saveLock(lockDate)}>
                  Save Lock Date
                </button>
                {lockDate && (
                  <button type="button" className="x-btn sm" onClick={() => saveLock("")}>
                    Unlock
                  </button>
                )}
              </div>
            </div>
          </section>

          <section className="x-card">
            <div className="x-card-head"><h2 className="x-card-title plain">External Accountant Read-Only Access ({accountants.length})</h2></div>
            <div className="x-table-wrap">
              <table className="x-table">
                <thead>
                  <tr>
                    <th>Accountant / Firm</th>
                    <th>Email</th>
                    <th>Expires</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {accountants.length === 0 ? (
                    <tr><td colSpan={4} style={{ textAlign: "center", color: "var(--muted)", padding: 24 }}>No external accountants invited yet.</td></tr>
                  ) : (
                    accountants.map((a) => (
                      <tr key={a.id}>
                        <td><strong>{a.accountant_name}</strong> {a.firm_name ? `· ${a.firm_name}` : ""}</td>
                        <td>{a.email}</td>
                        <td>{a.expires_at}</td>
                        <td><span className={`x-pill ${a.status === "active" ? "good" : ""}`}>{a.status}</span></td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      ) : (
        <div className="x-col">
          <section className="x-card">
            <div className="x-card-head"><h2 className="x-card-title plain">Smart Automation Centre</h2></div>
            <div className="x-table-wrap">
              <table className="x-table">
                <thead>
                  <tr>
                    <th>Rule</th>
                    <th>Cadence</th>
                    <th>Last Run</th>
                    <th className="num">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {automations.map((r) => (
                    <tr key={r.id}>
                      <td>
                        <strong>{r.title}</strong>
                        <div className="x-label">{r.description}</div>
                      </td>
                      <td><span className="x-pill">{r.trigger_type}</span></td>
                      <td>{r.last_run_at ? `${r.last_run_at.slice(0, 16).replace("T", " ")} (${r.run_count}×)` : "Never"}</td>
                      <td className="num">
                        <button type="button" className="x-btn sm primary" onClick={() => runAutomation(r.id)}>
                          Run Now
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {autoRuns.length > 0 && (
            <section className="x-card">
              <div className="x-card-head"><h2 className="x-card-title plain">Execution History</h2></div>
              <div className="x-table-wrap">
                <table className="x-table">
                  <thead>
                    <tr>
                      <th>Rule</th>
                      <th>Summary</th>
                      <th>Status</th>
                      <th className="num">Duration</th>
                    </tr>
                  </thead>
                  <tbody>
                    {autoRuns.map((run) => (
                      <tr key={run.id}>
                        <td><strong>{run.rule_title}</strong></td>
                        <td>{run.summary}</td>
                        <td><span className="x-pill good">{run.status}</span></td>
                        <td className="num">{run.duration_ms}ms</td>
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
