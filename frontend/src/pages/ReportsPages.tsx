import React, { useCallback, useEffect, useState } from "react";
import { api, fmtDate, fmtMoney, toCents } from "../api";
import { IconDownload, IconPlus, IconPrint } from "../components/Icons";
import { Modal } from "../components/Modal";
import { Badge, EmptyState, ErrorBanner, LoadingCard } from "../components/StateNotice";

/* ============================================================================
   PROFIT & LOSS REPORT VIEW
   ============================================================================ */
export function ProfitLossView({ onToast }: { onToast: (m: string, b?: boolean) => void }) {
  const [basis, setBasis] = useState<"cash" | "accrual">("accrual");
  const [taxRep, setTaxRep] = useState<any>(null);
  const [analytics, setAnalytics] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [tr, an] = await Promise.all([
        api(`/api/books/tax?basis=${basis}`),
        api(`/api/analytics/overview?basis=${basis}`),
      ]);
      setTaxRep(tr);
      setAnalytics(an);
    } catch (err: any) {
      setError(err?.message || "Failed to load Profit & Loss.");
    } finally {
      setLoading(false);
    }
  }, [basis]);

  useEffect(() => {
    load();
  }, [load]);

  const pnl = taxRep?.pnl;
  const cats: any[] = pnl?.categories || [];

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Profit and Loss Statement</h1>
          <p className="sd-page-sub">
            {basis === "cash" ? "Cash receipts & expenses" : "Accrual income & incurred costs"} · Statement Date {fmtDate(analytics?.statement_date)}
          </p>
        </div>
        <div className="sd-head-actions">
          <div className="sd-seg">
            <button type="button" className={basis === "cash" ? "active" : ""} onClick={() => setBasis("cash")}>Cash</button>
            <button type="button" className={basis === "accrual" ? "active" : ""} onClick={() => setBasis("accrual")}>Accrual</button>
          </div>
          <a className="sd-btn" href={`/api/analytics/export.csv?basis=${basis}`} download>
            <IconDownload size={14} /> Monthly CSV
          </a>
          <a className="sd-btn" href="/api/accounting/statements/print" target="_blank" rel="noreferrer">
            <IconPrint size={14} /> Printable Report
          </a>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && !pnl && <LoadingCard lines={6} />}

      {!error && pnl && (
        <section className="sd-card">
          <div className="sd-card-head">
            <h2 className="sd-card-title">Income Statement ({basis.toUpperCase()})</h2>
            <Badge tone={pnl.profit_cents >= 0 ? "emerald" : "red"}>Net {fmtMoney(pnl.profit_cents)}</Badge>
          </div>
          <div className="sd-table-wrap">
            <table className="sd-table">
              <thead>
                <tr>
                  <th>Account / Category</th>
                  <th className="num">Amount ({analytics?.currency || "AUD"})</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td><strong>Operating Revenue (Excl. Tax)</strong></td>
                  <td className="num" style={{ color: "var(--emerald)" }}><strong>{fmtMoney(pnl.income_cents)}</strong></td>
                </tr>
                {cats.map((c: any) => (
                  <tr key={c.category || c.label}>
                    <td style={{ paddingLeft: 28 }}>{c.label || c.category}</td>
                    <td className="num">({fmtMoney(c.net_cents)})</td>
                  </tr>
                ))}
                <tr>
                  <td><strong>Total Operating Expenses</strong></td>
                  <td className="num"><strong>{fmtMoney(pnl.expense_cents)}</strong></td>
                </tr>
                <tr style={{ background: "var(--surface-2)" }}>
                  <td><strong>Net Operating Profit</strong></td>
                  <td className="num" style={{ color: pnl.profit_cents >= 0 ? "var(--emerald)" : "var(--red)" }}>
                    <strong>{fmtMoney(pnl.profit_cents)}</strong>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}

/* ============================================================================
   BALANCE SHEET & OPENING BALANCES VIEW
   ============================================================================ */
export function BalanceSheetView({ isOwner, onToast }: { isOwner: boolean; onToast: (m: string, b?: boolean) => void }) {
  const [acct, setAcct] = useState<any>(null);
  const [ob, setOb] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [obModal, setObModal] = useState(false);
  const [obDate, setObDate] = useState(new Date().toISOString().slice(0, 10));
  const [obCash, setObCash] = useState("10000.00");
  const [obEquity, setObEquity] = useState("10000.00");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [ac, o] = await Promise.all([api("/api/accounting/overview"), api("/api/accounting/opening-balances")]);
      setAcct(ac);
      setOb(o);
    } catch (err: any) {
      setError(err?.message || "Failed to load Balance Sheet.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const bs = acct?.balance_sheet;

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Balance Sheet &amp; Opening Balances</h1>
          <p className="sd-page-sub">Double-entry statement of financial position, equity reconciliation, and initial opening balances</p>
        </div>
        <div className="sd-head-actions">
          <a className="sd-btn" href="/api/accounting/trial-balance.csv" download>
            <IconDownload size={14} /> Trial Balance CSV
          </a>
          {isOwner && (
            <button type="button" className="sd-btn primary" onClick={() => setObModal(true)}>
              <IconPlus size={14} /> Post Opening Balances
            </button>
          )}
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && !bs && <LoadingCard lines={6} />}

      {!error && bs && (
        <div className="sd-grid-3">
          <section className="sd-card">
            <div className="sd-card-head"><h2 className="sd-card-title">Assets</h2></div>
            <div className="sd-card-body" style={{ display: "grid", gap: 8 }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}><span>Cash at Bank (1000)</span><strong className="num">{fmtMoney(bs.assets?.cash_at_bank_cents)}</strong></div>
              <div style={{ display: "flex", justifyContent: "space-between" }}><span>Accounts Receivable (1200)</span><strong className="num">{fmtMoney(bs.assets?.accounts_receivable_cents)}</strong></div>
              <div style={{ display: "flex", justifyContent: "space-between" }}><span>Fixed Assets &amp; Inventory</span><strong className="num">{fmtMoney((bs.assets?.fixed_assets_net_cents || 0) + (bs.assets?.inventory_cents || 0))}</strong></div>
              <hr style={{ border: 0, borderTop: "1px solid var(--line)", width: "100%" }} />
              <div style={{ display: "flex", justifyContent: "space-between" }}><strong>Total Assets</strong><strong className="num">{fmtMoney(bs.assets?.total_cents)}</strong></div>
            </div>
          </section>

          <section className="sd-card">
            <div className="sd-card-head"><h2 className="sd-card-title">Liabilities</h2></div>
            <div className="sd-card-body" style={{ display: "grid", gap: 8 }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}><span>Accounts Payable (2000)</span><strong className="num">{fmtMoney(bs.liabilities?.accounts_payable_cents)}</strong></div>
              <div style={{ display: "flex", justifyContent: "space-between" }}><span>GST / Tax Clearing (2200)</span><strong className="num">{fmtMoney(bs.liabilities?.gst_payable_cents)}</strong></div>
              <div style={{ display: "flex", justifyContent: "space-between" }}><span>Accrued Wages / Other</span><strong className="num">{fmtMoney((bs.liabilities?.total_cents || 0) - (bs.liabilities?.accounts_payable_cents || 0) - (bs.liabilities?.gst_payable_cents || 0))}</strong></div>
              <hr style={{ border: 0, borderTop: "1px solid var(--line)", width: "100%" }} />
              <div style={{ display: "flex", justifyContent: "space-between" }}><strong>Total Liabilities</strong><strong className="num">{fmtMoney(bs.liabilities?.total_cents)}</strong></div>
            </div>
          </section>

          <section className="sd-card">
            <div className="sd-card-head">
              <h2 className="sd-card-title">Equity</h2>
              <Badge tone="emerald">Balanced</Badge>
            </div>
            <div className="sd-card-body" style={{ display: "grid", gap: 8 }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}><span>Net Assets (Assets - Liab)</span><strong className="num">{fmtMoney(bs.equity?.total_cents)}</strong></div>
              <div style={{ fontSize: 12.5, color: "var(--muted)" }}>
                Opening balance batches posted: <strong>{ob?.batches?.length || 0}</strong>
              </div>
              {ob?.batches?.[0] && (
                <div style={{ fontSize: 12, color: "var(--muted)" }}>
                  Latest: {fmtDate(ob.batches[0].as_of_date)} ({fmtMoney(ob.batches[0].total_debit_cents)})
                </div>
              )}
            </div>
          </section>
        </div>
      )}

      {obModal && (
        <Modal title="Post Balanced Opening Balances" onClose={() => setObModal(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                await api("/api/accounting/opening-balances", {
                  method: "POST",
                  body: JSON.stringify({
                    as_of_date: obDate,
                    lines: [
                      { account_code: "1000", debit_cents: toCents(obCash), credit_cents: 0 },
                      { account_code: "3000", debit_cents: 0, credit_cents: toCents(obEquity) },
                    ],
                  }),
                });
                onToast("Balanced opening balances posted.");
                setObModal(false);
                load();
              } catch (err: any) {
                onToast(err?.message || "Failed to post opening balances.", true);
              }
            }}
          >
            <div className="sd-modal-body">
              <div className="sd-field"><label>As-Of Date</label><input className="sd-input" type="date" required value={obDate} onChange={(e) => setObDate(e.target.value)} /></div>
              <div className="sd-form-grid">
                <div className="sd-field"><label>Debit Bank (1000)</label><input className="sd-input num" type="number" step="0.01" required value={obCash} onChange={(e) => setObCash(e.target.value)} /></div>
                <div className="sd-field"><label>Credit Owner Equity (3000)</label><input className="sd-input num" type="number" step="0.01" required value={obEquity} onChange={(e) => setObEquity(e.target.value)} /></div>
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setObModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary">Post Opening Journal</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}

/* ============================================================================
   CASH FLOW & TREASURY VIEW
   ============================================================================ */
export function CashFlowView({ isOwner, onToast }: { isOwner: boolean; onToast: (m: string, b?: boolean) => void }) {
  const [analytics, setAnalytics] = useState<any>(null);
  const [treasury, setTreasury] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [txModal, setTxModal] = useState(false);
  const [txKind, setTxKind] = useState("deposit");
  const [txAmt, setTxAmt] = useState("");
  const [txRef, setTxRef] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [an, tr] = await Promise.all([api("/api/analytics/overview?basis=cash"), api("/api/treasury")]);
      setAnalytics(an);
      setTreasury(tr);
    } catch (err: any) {
      setError(err?.message || "Failed to load Cash Flow & Treasury.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const scenarios: any[] = analytics?.scenarios || [];
  const accounts: any[] = treasury?.accounts || [];

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Cash Flow Forecast &amp; Treasury</h1>
          <p className="sd-page-sub">30-day inflow/outflow projections, scenario stress-testing, and GST tax vault reserve</p>
        </div>
        {isOwner && (
          <div className="sd-head-actions">
            <button
              type="button"
              className="sd-btn"
              onClick={async () => {
                try {
                  const res = await api("/api/accounting/auto-tax-vault", { method: "POST" });
                  onToast(res.message || "Tax vault transfer complete.");
                  load();
                } catch (err: any) {
                  onToast(err?.message || "Tax vault transfer failed.", true);
                }
              }}
            >
              Reserve Estimated GST to Vault
            </button>
            <button type="button" className="sd-btn primary" onClick={() => setTxModal(true)}>
              <IconPlus size={14} /> Owner Treasury Entry
            </button>
          </div>
        )}
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && !analytics && <LoadingCard lines={5} />}

      {!error && analytics && (
        <div className="sd-grid-2">
          <section className="sd-card">
            <div className="sd-card-head"><h2 className="sd-card-title">30-Day Cash Scenarios</h2></div>
            <div className="sd-card-body" style={{ display: "grid", gap: 10 }}>
              {scenarios.map((s) => (
                <div key={s.key} style={{ padding: 12, borderRadius: 8, border: "1px solid var(--line)", background: "var(--surface-2)" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <strong>{s.label}</strong>
                    <strong className="num" style={{ color: s.net_cash_30d_cents >= 0 ? "var(--emerald)" : "var(--red)" }}>
                      {fmtMoney(s.net_cash_30d_cents)}
                    </strong>
                  </div>
                  <div style={{ fontSize: 12, color: "var(--muted)", marginTop: 4 }}>
                    Closing Balance: {fmtMoney(s.closing_cash_cents)} · Collection rate {s.collection_pct}%
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="sd-card">
            <div className="sd-card-head"><h2 className="sd-card-title">Treasury &amp; Vault Accounts ({accounts.length})</h2></div>
            <div className="sd-table-wrap">
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Account</th>
                    <th>Kind</th>
                    <th className="num">Balance</th>
                  </tr>
                </thead>
                <tbody>
                  {accounts.map((a) => (
                    <tr key={a.id}>
                      <td><strong>{a.name}</strong></td>
                      <td><Badge tone="muted">{a.kind}</Badge></td>
                      <td className="num"><strong>{fmtMoney(a.balance_cents)}</strong></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {txModal && (
        <Modal title="Record Owner Treasury Entry" onClose={() => setTxModal(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await api("/api/treasury/tx", {
                method: "POST",
                body: JSON.stringify({
                  kind: txKind,
                  amount_cents: toCents(txAmt),
                  reference: txRef,
                  occurred_on: new Date().toISOString().slice(0, 10),
                }),
              });
              onToast("Treasury transaction recorded.");
              setTxModal(false);
              load();
            }}
          >
            <div className="sd-modal-body">
              <div className="sd-form-grid">
                <div className="sd-field">
                  <label>Type</label>
                  <select className="sd-select" value={txKind} onChange={(e) => setTxKind(e.target.value)}>
                    <option value="deposit">Owner Capital Deposit</option>
                    <option value="draw">Owner Draw</option>
                    <option value="tax_reserve">Transfer to Tax Vault</option>
                  </select>
                </div>
                <div className="sd-field"><label>Amount</label><input className="sd-input num" type="number" step="0.01" required value={txAmt} onChange={(e) => setTxAmt(e.target.value)} /></div>
              </div>
              <div className="sd-field"><label>Reference Note</label><input className="sd-input" required value={txRef} onChange={(e) => setTxRef(e.target.value)} /></div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setTxModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary">Post Entry</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}

/* ============================================================================
   TAX SUMMARY (GST/BAS), JOURNALS (w/ REVERSAL), COA & PERIOD LOCKS
   ============================================================================ */
export function TaxSummaryView({ isOwner, onToast }: { isOwner: boolean; onToast: (m: string, b?: boolean) => void }) {
  const [basis, setBasis] = useState<"cash" | "accrual">("cash");
  const [taxRep, setTaxRep] = useState<any>(null);
  const [acct, setAcct] = useState<any>(null);
  const [adv, setAdv] = useState<any>(null);
  const [lockDate, setLockDate] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [jModal, setJModal] = useState(false);
  const [jMemo, setJMemo] = useState("");
  const [jDr, setJDr] = useState("6900");
  const [jCr, setJCr] = useState("1000");
  const [jAmt, setJAmt] = useState("");

  const [coaModal, setCoaModal] = useState(false);
  const [cCode, setCCode] = useState("");
  const [cName, setCName] = useState("");
  const [cType, setCType] = useState("expense");

  const [yeModal, setYeModal] = useState(false);
  const [yeLabel, setYeLabel] = useState("FY 2025-26");
  const [yeDate, setYeDate] = useState("2026-06-30");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [tr, ac, ad] = await Promise.all([
        api(`/api/books/tax?basis=${basis}`),
        api("/api/accounting/overview"),
        api("/api/accounting/advanced"),
      ]);
      setTaxRep(tr);
      setAcct(ac);
      setAdv(ad);
      setLockDate(ad?.lock_date || "");
    } catch (err: any) {
      setError(err?.message || "Failed to load Tax Summary & General Ledger.");
    } finally {
      setLoading(false);
    }
  }, [basis]);

  useEffect(() => {
    load();
  }, [load]);

  const bas = taxRep?.bas;
  const journals: any[] = acct?.journals || [];
  const coa: any[] = acct?.coa || [];

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>GST / BAS Summary &amp; General Ledger</h1>
          <p className="sd-page-sub">Prepares G1, 1A &amp; 1B BAS figures, manual &amp; reversing journals, Chart of Accounts, and period locks</p>
        </div>
        <div className="sd-head-actions">
          <div className="sd-seg">
            <button type="button" className={basis === "cash" ? "active" : ""} onClick={() => setBasis("cash")}>Cash</button>
            <button type="button" className={basis === "accrual" ? "active" : ""} onClick={() => setBasis("accrual")}>Accrual</button>
          </div>
          <a className="sd-btn" href={`/api/books/tax/csv?basis=${basis}`} download>
            <IconDownload size={14} /> GST CSV
          </a>
          <button type="button" className="sd-btn primary" onClick={() => setJModal(true)}>
            <IconPlus size={14} /> Manual Journal
          </button>
        </div>
      </div>

      <div className="sd-alert info" style={{ marginBottom: 16 }}>
        <span>
          <strong>ATO BAS Preparation Notice:</strong> Working figures (G1, 1A, 1B) are computed from your recorded ledger. Electronic ATO SBR/STP filing requires formal DSP gateway credentials and BAS agent sign-off.
        </span>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && !bas && <LoadingCard lines={5} />}

      {!error && bas && (
        <>
          <div className="sd-kpi-grid">
            <div className="sd-kpi-card" style={{ cursor: "default" }}>
              <span className="sd-label">G1 — Total Sales</span>
              <span className="sd-kpi-val">{fmtMoney(bas.G1)}</span>
            </div>
            <div className="sd-kpi-card" style={{ cursor: "default" }}>
              <span className="sd-label">1A — GST on Sales</span>
              <span className="sd-kpi-val">{fmtMoney(bas["1A"])}</span>
            </div>
            <div className="sd-kpi-card" style={{ cursor: "default" }}>
              <span className="sd-label">1B — GST Credits</span>
              <span className="sd-kpi-val" style={{ color: "var(--emerald)" }}>{fmtMoney(bas["1B"])}</span>
            </div>
            <div className="sd-kpi-card" style={{ cursor: "default" }}>
              <span className="sd-label">Net GST Position</span>
              <span className="sd-kpi-val" style={{ color: "var(--accent)" }}>{fmtMoney(bas.net)}</span>
            </div>
          </div>

          <div className="sd-grid-2">
            <section className="sd-card">
              <div className="sd-card-head">
                <h2 className="sd-card-title">General Journals ({journals.length})</h2>
              </div>
              <div className="sd-table-wrap">
                {journals.length === 0 ? (
                  <EmptyState title="No manual journals" detail="Post balanced double-entry journals or reversals here." />
                ) : (
                  <table className="sd-table">
                    <thead>
                      <tr>
                        <th>Date / Memo</th>
                        <th className="num">Entries</th>
                        <th style={{ textAlign: "right" }}>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {journals.map((j) => (
                        <tr key={j.id}>
                          <td>
                            <strong>{j.memo}</strong>
                            <div className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>
                              {fmtDate(j.entry_date)} · {j.reference || `JNL-${j.id}`}
                              {j.reversed_by_entry_id && " · Reversed"}
                            </div>
                          </td>
                          <td className="num">{(j.lines || []).length} lines</td>
                          <td style={{ textAlign: "right" }}>
                            {!j.reversed_by_entry_id && (
                              <button
                                type="button"
                                className="sd-btn sm"
                                onClick={async () => {
                                  try {
                                    await api(`/api/accounting/journals/${j.id}/reverse`, {
                                      method: "POST",
                                      body: JSON.stringify({ reason: "Manual reversal" }),
                                    });
                                    onToast(`Posted reversing journal for #${j.id}.`);
                                    load();
                                  } catch (err: any) {
                                    onToast(err?.message || "Reversal failed.", true);
                                  }
                                }}
                              >
                                Reverse
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </section>

            <section className="sd-card">
              <div className="sd-card-head">
                <h2 className="sd-card-title">Period Lock &amp; Year-End Close</h2>
              </div>
              <div className="sd-card-body">
                <div className="sd-field">
                  <label>Lock Accounting Period Through Date (Owner Only)</label>
                  <div style={{ display: "flex", gap: 8 }}>
                    <input className="sd-input" type="date" value={lockDate} onChange={(e) => setLockDate(e.target.value)} disabled={!isOwner} />
                    {isOwner && (
                      <button
                        type="button"
                        className="sd-btn primary"
                        onClick={async () => {
                          await api("/api/accounting/lock-date", {
                            method: "PUT",
                            body: JSON.stringify({ lock_date: lockDate }),
                          });
                          onToast(`Period lock updated (${lockDate || "cleared"}).`);
                          load();
                        }}
                      >
                        Set Lock
                      </button>
                    )}
                  </div>
                </div>
                {isOwner && (
                  <div style={{ marginTop: 14, paddingTop: 12, borderTop: "1px solid var(--line)" }}>
                    <button type="button" className="sd-btn" onClick={() => setYeModal(true)}>
                      Run Year-End Closing Journal
                    </button>
                  </div>
                )}
                <div style={{ marginTop: 14 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                    <span className="sd-label">Chart of Accounts ({coa.length})</span>
                    <button type="button" className="sd-btn sm" onClick={() => setCoaModal(true)}>+ Add Account</button>
                  </div>
                  <div style={{ maxHeight: 160, overflowY: "auto", fontSize: 12.5 }}>
                    {coa.slice(0, 14).map((c) => (
                      <div key={c.code} style={{ display: "flex", justifyContent: "space-between", padding: "3px 0" }}>
                        <span><strong className="mono">{c.code}</strong> — {c.name}</span>
                        <span style={{ color: "var(--muted)", textTransform: "capitalize" }}>{c.type}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </section>
          </div>
        </>
      )}

      {jModal && (
        <Modal title="Post Balanced Double-Entry Journal" onClose={() => setJModal(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              const cents = toCents(jAmt);
              await api("/api/accounting/journals", {
                method: "POST",
                body: JSON.stringify({
                  entry_date: new Date().toISOString().slice(0, 10),
                  memo: jMemo,
                  lines: [
                    { account_code: jDr, debit_cents: cents, credit_cents: 0 },
                    { account_code: jCr, debit_cents: 0, credit_cents: cents },
                  ],
                }),
              });
              onToast("Balanced journal posted.");
              setJModal(false);
              load();
            }}
          >
            <div className="sd-modal-body">
              <div className="sd-field"><label>Narration / Memo</label><input className="sd-input" required value={jMemo} onChange={(e) => setJMemo(e.target.value)} /></div>
              <div className="sd-form-grid">
                <div className="sd-field"><label>Debit Account Code</label><input className="sd-input mono" required value={jDr} onChange={(e) => setJDr(e.target.value)} /></div>
                <div className="sd-field"><label>Credit Account Code</label><input className="sd-input mono" required value={jCr} onChange={(e) => setJCr(e.target.value)} /></div>
              </div>
              <div className="sd-field"><label>Amount</label><input className="sd-input num" type="number" step="0.01" required value={jAmt} onChange={(e) => setJAmt(e.target.value)} /></div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setJModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary">Post Journal</button>
            </div>
          </form>
        </Modal>
      )}

      {coaModal && (
        <Modal title="Add Chart of Accounts Entry" onClose={() => setCoaModal(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await api("/api/accounting/coa", {
                method: "POST",
                body: JSON.stringify({ code: cCode, name: cName, type: cType, tax_code: "GST" }),
              });
              onToast(`Account ${cCode} added.`);
              setCoaModal(false);
              load();
            }}
          >
            <div className="sd-modal-body">
              <div className="sd-form-grid">
                <div className="sd-field"><label>Code</label><input className="sd-input mono" required value={cCode} onChange={(e) => setCCode(e.target.value)} placeholder="6450" /></div>
                <div className="sd-field">
                  <label>Type</label>
                  <select className="sd-select" value={cType} onChange={(e) => setCType(e.target.value)}>
                    <option value="expense">Expense</option>
                    <option value="revenue">Revenue</option>
                    <option value="asset">Asset</option>
                    <option value="liability">Liability</option>
                    <option value="equity">Equity</option>
                  </select>
                </div>
              </div>
              <div className="sd-field"><label>Account Name</label><input className="sd-input" required value={cName} onChange={(e) => setCName(e.target.value)} /></div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setCoaModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary">Add Account</button>
            </div>
          </form>
        </Modal>
      )}

      {yeModal && (
        <Modal title="Year-End Close & Lock Period" onClose={() => setYeModal(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await api("/api/accounting/year-end-close", {
                method: "POST",
                body: JSON.stringify({ close_date: yeDate, fy_label: yeLabel }),
              });
              onToast(`Year-end closed for ${yeLabel}.`);
              setYeModal(false);
              load();
            }}
          >
            <div className="sd-modal-body">
              <div className="sd-field"><label>Financial Year Label</label><input className="sd-input" required value={yeLabel} onChange={(e) => setYeLabel(e.target.value)} /></div>
              <div className="sd-field"><label>Close &amp; Lock Date</label><input className="sd-input" type="date" required value={yeDate} onChange={(e) => setYeDate(e.target.value)} /></div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setYeModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary">Execute Year-End Close</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
