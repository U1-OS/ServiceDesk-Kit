import React, { useEffect, useState } from "react";
import { api, fmtMoney } from "../api";
import { IconPlus } from "../components/Icons";

export function DashboardPage({
  businessName,
  onNavigate,
  onOpenNewInvoice,
  onOpenNewBill,
}: {
  businessName: string;
  onNavigate: (tab: string, sub?: string) => void;
  onOpenNewInvoice: () => void;
  onOpenNewBill: () => void;
}) {
  const [basis, setBasis] = useState<"cash" | "accrual">("cash");
  const [analytics, setAnalytics] = useState<any>(null);
  const [acct, setAcct] = useState<any>(null);
  const [loadError, setLoadError] = useState("");
  const [selectedMonth, setSelectedMonth] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    let pending = false;
    const controller = new AbortController();
    async function refresh() {
      if (pending || document.hidden) return;
      pending = true;
      try {
        const [an, ac] = await Promise.all([
          api(`/api/analytics/overview?basis=${basis}`, { signal: controller.signal }),
          api("/api/accounting/overview", { signal: controller.signal }),
        ]);
        if (alive) { setAnalytics(an); setAcct(ac); setLoadError(""); }
      } catch (err) {
        if (alive) setLoadError(err instanceof Error ? err.message : "Request failed.");
      } finally {
        pending = false;
        if (alive) setLoading(false);
      }
    }
    setLoading(true);
    refresh();
    const timer = window.setInterval(refresh, 60000);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      alive = false;
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [basis]);

  const sym = analytics?.currency_symbol || "$";
  const k = analytics?.kpis || {};
  const months: any[] = analytics?.months || [];
  const maxBar = Math.max(100, ...months.flatMap((m) => [m.revenue_cents || 0, m.expense_cents || 0]));
  const selected = months.find(m => m.month === selectedMonth) || months[months.length - 1];
  const bs = acct?.balance_sheet || {};
  const queue: any[] = analytics?.action_queue || [];

  if (loadError) return <div className="x-notice" role="alert"><strong>Unable to load dashboard.</strong> {loadError} <button className="x-btn sm" onClick={() => window.location.reload()}>Retry</button></div>;

  return (
    <div>
      <div className="x-page-head">
        <div>
          <h1>Financial overview</h1>
          <p className="x-page-sub">
            {businessName} · {basis === "cash" ? "Cash basis" : "Accrual basis"}
          </p>
        </div>
        <div className="x-head-actions">
          {analytics?.as_of && !loading && <time className="ledger-time" dateTime={analytics.as_of}>Updated {new Date(analytics.as_of).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"})}</time>}
          <div style={{ display: "inline-flex", border: "1px solid var(--line-strong)", borderRadius: 6, overflow: "hidden" }}>
            <button
              type="button"
              className={`x-btn sm ${basis === "cash" ? "primary" : ""}`}
              style={{ border: 0, borderRadius: 0 }}
              onClick={() => setBasis("cash")}
            >
              Cash
            </button>
            <button
              type="button"
              className={`x-btn sm ${basis === "accrual" ? "primary" : ""}`}
              style={{ border: 0, borderRadius: 0 }}
              onClick={() => setBasis("accrual")}
            >
              Accrual
            </button>
          </div>
          <button type="button" className="x-btn primary" onClick={onOpenNewInvoice}>
            <IconPlus size={15} /> New Invoice
          </button>
        </div>
      </div>

      {loading ? (
        <div className="x-card">
          <div className="x-card-body">Loading live ledger...</div>
        </div>
      ) : (
        <div className="x-grid-2">
          {/* LEFT COLUMN — Iconic Xero Bank Account + Account Watchlist + Needs Attention */}
          <div className="x-col">
            <section className="x-card">
              <div className="x-card-head">
                <div>
                  <h2 className="x-card-title">Business Bank Account</h2>
                  <span className="x-label">Net of recorded bank entries</span>
                </div>
                <button
                  type="button"
                  className="x-btn primary sm"
                  onClick={() => onNavigate("bank")}
                >
                  Reconcile entries
                </button>
              </div>
              <div className="x-card-body">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 16 }}>
                  <div>
                    <span className="x-label">Imported bank activity</span>
                    <div className="x-big-num">{fmtMoney(k.bank_balance_cents, sym)}</div>
                  </div>
                  <div style={{ textAlign: "right" }}>
                    <span className="x-label">After open invoices and bills</span>
                    <div style={{ fontSize: 18, fontWeight: 700, fontVariantNumeric: "tabular-nums" }}>
                      {fmtMoney(k.forecast_30d_net_cents, sym)}
                    </div>
                  </div>
                </div>
                <div className="x-stat-row">
                  <div className="x-stat-item">
                    <span className="x-label">Revenue</span>
                    <strong style={{ color: "var(--green)" }}>{fmtMoney(k.revenue_cents, sym)}</strong>
                  </div>
                  <div className="x-stat-item">
                    <span className="x-label">Total expenses</span>
                    <strong>{fmtMoney(k.expenses_cents, sym)}</strong>
                  </div>
                  <div className="x-stat-item">
                    <span className="x-label">Net profit</span>
                    <strong>{fmtMoney(k.net_profit_cents, sym)}</strong>
                  </div>
                </div>
              </div>
            </section>

            <section className="x-card">
              <div className="x-card-head">
                <h2 className="x-card-title">Account Watchlist</h2>
                <button
                  type="button"
                  className="x-btn sm"
                  onClick={() => onNavigate("accounting", "coa")}
                >
                  Chart of Accounts
                </button>
              </div>
              <div className="x-table-wrap">
                <table className="x-table">
                  <thead>
                    <tr>
                      <th>Account</th>
                      <th className="num">Balance</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>Cash at Bank (1000)</td>
                      <td className="num">{fmtMoney(bs.assets?.cash_at_bank_cents ?? k.bank_balance_cents, sym)}</td>
                    </tr>
                    <tr>
                      <td>Accounts Receivable (1100)</td>
                      <td className="num">{fmtMoney(bs.assets?.accounts_receivable_cents ?? k.open_ar_cents, sym)}</td>
                    </tr>
                    <tr>
                      <td>Accounts Payable (2000)</td>
                      <td className="num">{fmtMoney(bs.liabilities?.accounts_payable_cents ?? k.open_ap_cents, sym)}</td>
                    </tr>
                    <tr>
                      <td>Est. {analytics?.tax_name || "GST"} Payable (2200)</td>
                      <td className="num">{fmtMoney(bs.liabilities?.tax_payable_cents ?? k.est_tax_cents, sym)}</td>
                    </tr>
                    <tr>
                      <td><strong>Net Equity</strong></td>
                      <td className="num"><strong>{fmtMoney(bs.equity?.total_cents, sym)}</strong></td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>

            <section className="x-card">
              <div className="x-card-head">
                <h2 className="x-card-title plain">Needs Attention</h2>
                <span className="x-pill blue">{queue.length}</span>
              </div>
              <div className="x-card-body" style={{ paddingTop: 6, paddingBottom: 6 }}>
                {queue.length === 0 ? (
                  <p className="x-label" style={{ padding: "12px 0" }}>
                    All caught up — no overdue invoices or alerts.
                  </p>
                ) : (
                  queue.map((item, i) => (
                    <button
                      key={i}
                      type="button"
                      className="x-q-row"
                      onClick={() => onNavigate(item.view === "finance" ? "business" : "accounting")}
                    >
                      <div>
                        <strong style={{ display: "block", fontSize: 13.5 }}>{item.title}</strong>
                        <span className="x-label">{item.detail}</span>
                      </div>
                      <span className={`x-pill ${item.severity === "high" ? "bad" : item.severity === "medium" ? "warn" : "blue"}`}>
                        Review →
                      </span>
                    </button>
                  ))
                )}
              </div>
            </section>
          </div>

          {/* RIGHT COLUMN — Iconic Xero Cash In/Out Chart + Invoices Owed to You + Bills to Pay */}
          <div className="x-col">
            <section className="x-card">
              <div className="x-card-head">
                <div>
                  <h2 className="x-card-title">Revenue and expenses</h2>
                  <span className="x-label">Last 6 months · Historical ledger</span>
                </div>
                <a className="x-btn sm" href={`/api/analytics/export.csv?basis=${basis}`} download>
                  Export CSV
                </a>
              </div>
              <div className="x-card-body">
                <svg viewBox="0 0 420 175" style={{ width: "100%", height: 175, display: "block" }} aria-hidden="true">
                  {months.map((m, i) => {
                    const gx = 16 + i * 66;
                    const rh = Math.max(0, Math.round(((m.revenue_cents || 0) / maxBar) * 124));
                    const eh = Math.max(0, Math.round(((m.expense_cents || 0) / maxBar) * 124));
                    return (
                      <g key={m.month} className="chart-bars" opacity={selected?.month === m.month ? 1 : 0.64} onClick={() => setSelectedMonth(m.month)}>
                        <rect x={gx} y={142 - rh} width="22" height={rh} rx="3" fill="var(--brand)">
                          <title>{m.label} Cash In: {fmtMoney(m.revenue_cents, sym)}</title>
                        </rect>
                        <rect x={gx + 26} y={142 - eh} width="22" height={eh} rx="3" fill="#94a3b8">
                          <title>{m.label} Cash Out: {fmtMoney(m.expense_cents, sym)}</title>
                        </rect>
                        <text x={gx + 24} y="162" textAnchor="middle" fill="currentColor" opacity="0.65" fontSize="11" fontWeight="600">
                          {m.label}
                        </text>
                      </g>
                    );
                  })}
                </svg>
                <div className="month-selector" aria-label="Inspect monthly totals">{months.map(m =>
                  <button type="button" key={m.month} aria-pressed={selected?.month === m.month} onClick={() => setSelectedMonth(m.month)}>{m.label}</button>
                )}</div>
                {selected && <p aria-live="polite">{selected.month} · Revenue {fmtMoney(selected.revenue_cents, sym)} · Expenses {fmtMoney(selected.expense_cents, sym)}</p>}
                <div style={{ display: "flex", gap: 16, marginTop: 8, fontSize: 12, color: "var(--muted)" }}>
                  <span><b style={{ color: "#0078c8" }}>■</b> Revenue</span>
                  <span><b style={{ color: "#94a3b8" }}>■</b> Expenses</span>
                </div>
              </div>
            </section>

            <section className="x-card">
              <div className="x-card-head">
                <h2 className="x-card-title">Invoices Owed to You</h2>
                <button type="button" className="x-btn sm" onClick={onOpenNewInvoice}>
                  + New Invoice
                </button>
              </div>
              <div className="x-card-body">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <div>
                    <span className="x-label">Awaiting payment</span>
                    <div className="x-big-num">{fmtMoney(k.open_ar_cents, sym)}</div>
                  </div>
                  <button type="button" className="x-btn sm" onClick={() => onNavigate("business", "invoices")}>
                    View all invoices
                  </button>
                </div>
                <div className="x-stat-row">
                  <div className="x-stat-item">
                    <span className="x-label">Overdue invoices</span>
                    <strong style={{ color: k.overdue_count > 0 ? "var(--red)" : "var(--ink)" }}>
                      {k.overdue_count || 0}
                    </strong>
                  </div>
                  <div className="x-stat-item">
                    <span className="x-label">Active clients</span>
                    <strong>{k.active_clients || 0}</strong>
                  </div>
                  <div className="x-stat-item">
                    <span className="x-label">Upcoming bookings</span>
                    <strong>{k.upcoming_bookings || 0}</strong>
                  </div>
                </div>
              </div>
            </section>

            <section className="x-card">
              <div className="x-card-head">
                <h2 className="x-card-title">Bills You Need to Pay</h2>
                <button type="button" className="x-btn sm" onClick={onOpenNewBill}>
                  + New Bill
                </button>
              </div>
              <div className="x-card-body">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <div>
                    <span className="x-label">Unpaid supplier bills</span>
                    <div className="x-big-num">{fmtMoney(k.open_ap_cents, sym)}</div>
                  </div>
                  <div style={{ display: "flex", gap: 8 }}>
                    <a className="x-btn sm" href="/api/accounting/batch-pay.aba" download>
                      ABA Batch
                    </a>
                    <button type="button" className="x-btn sm" onClick={() => onNavigate("business", "bills")}>
                      Manage bills
                    </button>
                  </div>
                </div>
              </div>
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
