import React, { useEffect, useState } from "react";
import { api, fmtMoney } from "../api";
import { IconPlus } from "../components/Icons";

export function DashboardPage({
  businessName,
  onNavigate,
  onOpenModal,
}: {
  businessName: string;
  onNavigate: (tab: string, sub?: string) => void;
  onOpenModal: (kind: "invoice" | "bill" | "expense") => void;
}) {
  const [basis, setBasis] = useState<"cash" | "accrual">("cash");
  const [analytics, setAnalytics] = useState<any>(null);
  const [acct, setAcct] = useState<any>(null);
  const [bankOpenCount, setBankOpenCount] = useState(0);
  const [hoverMonth, setHoverMonth] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    Promise.all([
      api(`/api/analytics/overview?basis=${basis}`),
      api("/api/accounting/overview").catch(() => null),
      api("/api/bank/lines?status=open").catch(() => ({ counts: { open: 0 } })),
    ])
      .then(([an, ac, bk]) => {
        if (!alive) return;
        setAnalytics(an);
        setAcct(ac);
        setBankOpenCount(bk?.counts?.open || 0);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [basis]);

  const sym = analytics?.currency_symbol || "$";
  const k = analytics?.kpis || {};
  const bs = acct?.balance_sheet || {};
  const cashAtBankCents = bs.assets?.cash_at_bank_cents ?? k.bank_balance_cents ?? 0;
  const months: any[] = analytics?.months || [];
  const maxBar = Math.max(100, ...months.flatMap((m) => [m.revenue_cents || 0, m.expense_cents || 0]));
  const cats: any[] = analytics?.categories || [];
  const queue: any[] = analytics?.action_queue || [];
  const marginPct = k.revenue_cents > 0 ? Math.round((k.net_profit_cents / k.revenue_cents) * 100) : 0;

  return (
    <div>
      <div className="x-page-head">
        <div>
          <h1>{businessName}</h1>
          <p className="x-page-sub">
            Business overview · {basis === "cash" ? "Cash accounting" : "Accrual accounting"} · Live ledger
          </p>
        </div>
        <div className="x-head-actions">
          <div className="x-seg" role="group" aria-label="Accounting basis">
            <button type="button" className={basis === "cash" ? "active" : ""} onClick={() => setBasis("cash")}>
              Cash
            </button>
            <button type="button" className={basis === "accrual" ? "active" : ""} onClick={() => setBasis("accrual")}>
              Accrual
            </button>
          </div>
          <button type="button" className="x-btn" onClick={() => onOpenModal("expense")}>
            <IconPlus size={14} /> Expense
          </button>
          <button type="button" className="x-btn" onClick={() => onOpenModal("bill")}>
            <IconPlus size={14} /> Bill
          </button>
          <button type="button" className="x-btn primary" onClick={() => onOpenModal("invoice")}>
            <IconPlus size={14} /> New Invoice
          </button>
        </div>
      </div>

      {/* Top 4-Card KPI Strip */}
      <div className="x-kpi-strip">
        <button type="button" className="x-kpi-card" onClick={() => onNavigate("accounting", "bank")}>
          <span className="x-label">Cash at Bank (1000)</span>
          <strong style={{ color: "var(--brand)" }}>{fmtMoney(cashAtBankCents, sym)}</strong>
          <span className="x-kpi-sub">{bankOpenCount} bank lines to reconcile</span>
        </button>
        <button type="button" className="x-kpi-card" onClick={() => onNavigate("business", "invoices")}>
          <span className="x-label">Collected Revenue</span>
          <strong style={{ color: "var(--green)" }}>{fmtMoney(k.revenue_cents, sym)}</strong>
          <span className="x-kpi-sub">{k.active_clients || 0} active clients</span>
        </button>
        <button type="button" className="x-kpi-card" onClick={() => onNavigate("business", "expenses")}>
          <span className="x-label">Total Expenses</span>
          <strong>{fmtMoney(k.expenses_cents, sym)}</strong>
          <span className="x-kpi-sub">Bills awaiting payment: {fmtMoney(k.open_ap_cents, sym)}</span>
        </button>
        <button type="button" className="x-kpi-card" onClick={() => onNavigate("accounting", "reports")}>
          <span className="x-label">Net Profit</span>
          <strong>{fmtMoney(k.net_profit_cents, sym)}</strong>
          <span className="x-kpi-sub">{marginPct}% operating margin</span>
        </button>
      </div>

      {loading && !analytics ? (
        <div className="x-grid-2">
          <div className="x-card"><div className="x-card-body"><div className="x-skel" style={{ width: "60%", marginBottom: 12 }} /><div className="x-skel" style={{ height: 110 }} /></div></div>
          <div className="x-card"><div className="x-card-body"><div className="x-skel" style={{ width: "55%", marginBottom: 12 }} /><div className="x-skel" style={{ height: 110 }} /></div></div>
        </div>
      ) : (
        <div className="x-grid-2">
          {/* LEFT COLUMN */}
          <div className="x-col">
            <section className="x-card">
              <div className="x-card-head">
                <div>
                  <h2 className="x-card-title">Business Bank Account</h2>
                  <span className="x-label">Operating cash position &amp; feed status</span>
                </div>
                <button
                  type="button"
                  className="x-btn primary sm"
                  onClick={() => onNavigate("accounting", "bank")}
                >
                  {bankOpenCount > 0 ? `Reconcile ${bankOpenCount} items` : "Bank Reconciliation"}
                </button>
              </div>
              <div className="x-card-body">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 16 }}>
                  <div>
                    <span className="x-label">Balance in Ledger</span>
                    <div className="x-big-num">{fmtMoney(cashAtBankCents, sym)}</div>
                  </div>
                  <div style={{ textAlign: "right" }}>
                    <span className="x-label">Statement feed balance</span>
                    <div style={{ fontSize: 17, fontWeight: 700, fontVariantNumeric: "tabular-nums" }}>
                      {fmtMoney(k.bank_balance_cents, sym)}
                    </div>
                  </div>
                </div>
                <div className="x-stat-row">
                  <div className="x-stat-item">
                    <span className="x-label">Health Score</span>
                    <strong>{analytics?.health?.score ?? 100}/100 · {analytics?.health?.grade || "Strong"}</strong>
                  </div>
                  <div className="x-stat-item">
                    <span className="x-label">Est. {analytics?.tax_name || "GST"}</span>
                    <strong>{fmtMoney(bs.liabilities?.tax_payable_cents ?? k.est_tax_cents, sym)}</strong>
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
                <h2 className="x-card-title">Account Watchlist</h2>
                <button type="button" className="x-btn sm" onClick={() => onNavigate("accounting", "coa")}>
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
                      <td>1000 · Business Bank Account</td>
                      <td className="num">{fmtMoney(cashAtBankCents, sym)}</td>
                    </tr>
                    <tr>
                      <td>1100 · Accounts Receivable</td>
                      <td className="num">{fmtMoney(bs.assets?.accounts_receivable_cents ?? k.open_ar_cents, sym)}</td>
                    </tr>
                    <tr>
                      <td>2000 · Accounts Payable (Bills)</td>
                      <td className="num">{fmtMoney(bs.liabilities?.accounts_payable_cents ?? k.open_ap_cents, sym)}</td>
                    </tr>
                    <tr>
                      <td>2100 · {analytics?.tax_name || "GST"} / Tax Payable</td>
                      <td className="num">{fmtMoney(bs.liabilities?.tax_payable_cents ?? k.est_tax_cents, sym)}</td>
                    </tr>
                    <tr>
                      <td><strong>Net Equity</strong></td>
                      <td className="num"><strong>{fmtMoney(bs.equity?.total_cents ?? k.net_profit_cents, sym)}</strong></td>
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
              <div className="x-card-body" style={{ paddingTop: 4, paddingBottom: 4 }}>
                {queue.length === 0 ? (
                  <p className="x-label" style={{ padding: "14px 0" }}>
                    All caught up — zero overdue invoices or alerts.
                  </p>
                ) : (
                  queue.map((item, i) => (
                    <button
                      key={i}
                      type="button"
                      className="x-q-row"
                      onClick={() => onNavigate(item.view === "finance" ? "business" : "accounting", item.view === "finance" ? "invoices" : "controls")}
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

          {/* RIGHT COLUMN */}
          <div className="x-col">
            <section className="x-card">
              <div className="x-card-head">
                <div>
                  <h2 className="x-card-title">Total Cash In and Out</h2>
                  <span className="x-label">Last 6 months · Hover any month for exact totals</span>
                </div>
                <a className="x-btn sm" href={`/api/analytics/export.csv?basis=${basis}`} download>
                  Export CSV
                </a>
              </div>
              <div className="x-card-body">
                {hoverMonth && (
                  <div className="x-chart-tooltip">
                    <strong>{hoverMonth.label} ({hoverMonth.month})</strong>
                    <span style={{ color: "var(--brand)" }}>In: {fmtMoney(hoverMonth.revenue_cents, sym)}</span>
                    <span>Out: {fmtMoney(hoverMonth.expense_cents, sym)}</span>
                    <strong>Net: {fmtMoney((hoverMonth.revenue_cents || 0) - (hoverMonth.expense_cents || 0), sym)}</strong>
                  </div>
                )}
                <svg viewBox="0 0 420 170" style={{ width: "100%", height: 170, display: "block" }} role="img" aria-label="6-month cash in and out">
                  {months.map((m, i) => {
                    const gx = 16 + i * 66;
                    const rh = Math.max(4, Math.round(((m.revenue_cents || 0) / maxBar) * 120));
                    const eh = Math.max(4, Math.round(((m.expense_cents || 0) / maxBar) * 120));
                    return (
                      <g
                        key={m.month}
                        style={{ cursor: "pointer" }}
                        onMouseEnter={() => setHoverMonth(m)}
                        onMouseLeave={() => setHoverMonth(null)}
                      >
                        <rect x={gx} y={138 - rh} width="22" height={rh} rx="3" fill="#0078c8" />
                        <rect x={gx + 26} y={138 - eh} width="22" height={eh} rx="3" fill="#94a3b8" />
                        <text x={gx + 24} y="158" textAnchor="middle" fill="currentColor" opacity="0.68" fontSize="11" fontWeight="600">
                          {m.label}
                        </text>
                      </g>
                    );
                  })}
                </svg>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 8, fontSize: 12, color: "var(--muted)" }}>
                  <div style={{ display: "flex", gap: 16 }}>
                    <span><b style={{ color: "#0078c8" }}>■</b> Cash In</span>
                    <span><b style={{ color: "#94a3b8" }}>■</b> Cash Out</span>
                  </div>
                  {cats.length > 0 && <span>Top spend: {cats[0].category} ({fmtMoney(cats[0].total_cents, sym)})</span>}
                </div>
              </div>
            </section>

            <section className="x-card">
              <div className="x-card-head">
                <h2 className="x-card-title">Invoices Owed to You</h2>
                <button type="button" className="x-btn sm" onClick={() => onOpenModal("invoice")}>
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
                    Manage invoices
                  </button>
                </div>
                <div className="x-stat-row">
                  <div className="x-stat-item">
                    <span className="x-label">Overdue count</span>
                    <strong style={{ color: k.overdue_count > 0 ? "var(--red)" : "var(--ink)" }}>{k.overdue_count || 0}</strong>
                  </div>
                  <div className="x-stat-item">
                    <span className="x-label">Base 30d projection</span>
                    <strong>{fmtMoney(k.forecast_30d_net_cents, sym)}</strong>
                  </div>
                  <div className="x-stat-item">
                    <span className="x-label">Active clients</span>
                    <strong>{k.active_clients || 0}</strong>
                  </div>
                </div>
              </div>
            </section>

            <section className="x-card">
              <div className="x-card-head">
                <h2 className="x-card-title">Bills You Need to Pay</h2>
                <button type="button" className="x-btn sm" onClick={() => onOpenModal("bill")}>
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
