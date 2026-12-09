import React, { useCallback, useEffect, useState } from "react";
import { api, fmtDate, fmtDateTime, fmtMoney } from "../api";
import { IconPlus, IconTimeline } from "../components/Icons";
import { RouteId } from "../components/nav";
import { Badge, EmptyState, ErrorBanner, LoadingCard, StaleBanner } from "../components/StateNotice";
import { EvidenceTarget } from "../components/TransactionEvidenceDrawer";

export function DashboardPage({
  businessName,
  onNavigate,
  onOpenModal,
  onInspectEvidence,
  refreshKey,
}: {
  businessName: string;
  onNavigate: (route: RouteId, sub?: string) => void;
  onOpenModal: (kind: "invoice" | "bill" | "expense") => void;
  onInspectEvidence: (target: EvidenceTarget) => void;
  refreshKey?: number;
}) {
  const [basis, setBasis] = useState<"cash" | "accrual">("cash");
  const [analytics, setAnalytics] = useState<any>(null);
  const [acct, setAcct] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [hoverMonth, setHoverMonth] = useState<any>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [an, ac] = await Promise.all([
        api(`/api/analytics/overview?basis=${basis}`),
        api("/api/accounting/overview"),
      ]);
      setAnalytics(an);
      setAcct(ac);
    } catch (err: any) {
      setError(err?.message || "Failed to load live dashboard figures.");
      setAnalytics(null);
      setAcct(null);
    } finally {
      setLoading(false);
    }
  }, [basis]);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  const cur = analytics?.currency || acct?.currency || "AUD";
  const k = analytics?.kpis;
  const fhealth = analytics?.feed_health || acct?.feed_health;
  const months: any[] = analytics?.months || [];
  const maxBar = Math.max(100, ...months.flatMap((m) => [m.revenue_cents || 0, m.expense_cents || 0]));
  const overdueList: any[] = analytics?.overdue_invoices || [];
  const billsDue: any[] = analytics?.bills_due_soon || [];
  const recentActivity: any[] = analytics?.recent_activity || [];
  const queue: any[] = analytics?.action_queue || [];
  const scenarios: any[] = analytics?.scenarios || [];
  const marginPct = k && k.revenue_cents > 0 ? Math.round((k.net_profit_cents / k.revenue_cents) * 100) : 0;

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>{businessName} Command Centre</h1>
          <p className="sd-page-sub">
            {basis === "cash" ? "Cash basis" : "Accrual basis"} ·{" "}
            {analytics?.statement_date ? `Statement Date ${fmtDate(analytics.statement_date)}` : "Live operational telemetry"}{" "}
            {analytics?.as_of ? `· Calculated ${fmtDateTime(analytics.as_of)}` : ""}
          </p>
        </div>
        <div className="sd-head-actions">
          <div className="sd-seg" role="group" aria-label="Accounting basis switch">
            <button type="button" className={basis === "cash" ? "active" : ""} onClick={() => setBasis("cash")}>
              Cash
            </button>
            <button type="button" className={basis === "accrual" ? "active" : ""} onClick={() => setBasis("accrual")}>
              Accrual
            </button>
          </div>
          <button type="button" className="sd-btn" onClick={() => onOpenModal("expense")}>
            <IconPlus size={14} /> Expense
          </button>
          <button type="button" className="sd-btn" onClick={() => onOpenModal("bill")}>
            <IconPlus size={14} /> Bill
          </button>
          <button type="button" className="sd-btn primary" onClick={() => onOpenModal("invoice")}>
            <IconPlus size={14} /> New Invoice
          </button>
        </div>
      </div>

      {error && (
        <ErrorBanner
          title="Financial dashboard unavailable"
          message={error}
          onRetry={load}
        />
      )}

      {!error && loading && !analytics && (
        <>
          <LoadingCard lines={3} />
          <LoadingCard lines={5} />
        </>
      )}

      {!error && analytics && k && (
        <>
          {fhealth?.stale && (
            <StaleBanner
              title="Bank statement feed requires attention"
              detail={`${fhealth.stale_reason}. Import a current CSV statement so cash position and reconciliation match real bank activity.`}
              actionLabel="Open Bank Reconciliation"
              onAction={() => onNavigate("bank_rec")}
            />
          )}

          {/* Primary Financial Position Strip */}
          <div className="sd-kpi-grid">
            <button type="button" className="sd-kpi-card" onClick={() => onNavigate("bank_rec")}>
              <span className="sd-label">Cash Position (1000)</span>
              <span className="sd-kpi-val" style={{ color: "var(--accent)" }}>
                {fmtMoney(k.cash_at_bank_cents, cur)}
              </span>
              <span className="sd-kpi-sub">
                {fhealth ? `${fhealth.open_count} open line(s) · ${fhealth.match_rate_pct}% matched` : "Treasury & bank"}
              </span>
            </button>

            <button type="button" className="sd-kpi-card" onClick={() => onNavigate("invoices")}>
              <span className="sd-label">Accounts Receivable</span>
              <span className="sd-kpi-val" style={{ color: "var(--emerald)" }}>
                {fmtMoney(k.open_ar_cents, cur)}
              </span>
              <span className="sd-kpi-sub">
                {k.overdue_count} overdue · {k.active_clients} active client(s)
              </span>
            </button>

            <button type="button" className="sd-kpi-card" onClick={() => onNavigate("bills")}>
              <span className="sd-label">Accounts Payable</span>
              <span className="sd-kpi-val" style={{ color: k.open_ap_cents > 0 ? "var(--amber)" : "var(--ink)" }}>
                {fmtMoney(k.open_ap_cents, cur)}
              </span>
              <span className="sd-kpi-sub">
                {billsDue.length} supplier bill(s) awaiting settlement
              </span>
            </button>

            <button type="button" className="sd-kpi-card" onClick={() => onNavigate("pnl")}>
              <span className="sd-label">Net Operating Position</span>
              <span className="sd-kpi-val" style={{ color: k.net_profit_cents >= 0 ? "var(--emerald)" : "var(--red)" }}>
                {fmtMoney(k.net_profit_cents, cur)}
              </span>
              <span className="sd-kpi-sub">
                {marginPct}% margin · {fmtMoney(k.revenue_cents, cur)} {basis} rev
              </span>
            </button>
          </div>

          {/* Secondary Operational Health & Obligations */}
          <div className="sd-grid-3" style={{ marginBottom: 16 }}>
            <section className="sd-card" style={{ marginBottom: 0 }}>
              <div className="sd-card-body">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span className="sd-label">Reconciliation Health</span>
                  <Badge tone={fhealth?.health_score >= 80 ? "emerald" : fhealth?.health_score >= 55 ? "amber" : "red"}>
                    {fhealth?.health_score ?? "—"} / 100
                  </Badge>
                </div>
                <div style={{ marginTop: 8, fontSize: 13 }}>
                  Latest import: <strong>{fhealth?.latest_import_filename || "None yet"}</strong>
                </div>
                <div style={{ fontSize: 12, color: "var(--muted)", marginTop: 2 }}>
                  Statement latest line: {fhealth?.latest_posted_on ? fmtDate(fhealth.latest_posted_on) : "No lines imported"}
                </div>
              </div>
            </section>

            <section className="sd-card" style={{ marginBottom: 0 }}>
              <div className="sd-card-body">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span className="sd-label">Tax &amp; Payroll Obligations</span>
                  <button type="button" className="sd-btn sm" onClick={() => onNavigate("tax_summary")}>
                    BAS Prep
                  </button>
                </div>
                <div style={{ marginTop: 8, display: "flex", justifyContent: "space-between", fontSize: 13 }}>
                  <span>Estimated {analytics.tax_name || "GST"}:</span>
                  <strong className="num">{fmtMoney(k.est_tax_cents, cur)}</strong>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13, marginTop: 4 }}>
                  <span>Accrued Payroll:</span>
                  <strong className="num">{fmtMoney(k.payroll_accrued_cents, cur)}</strong>
                </div>
              </div>
            </section>

            <section className="sd-card" style={{ marginBottom: 0 }}>
              <div className="sd-card-body">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span className="sd-label">30-Day Cash Forecast</span>
                  <Badge tone="accent">Score {analytics.health?.score}/100 ({analytics.health?.grade})</Badge>
                </div>
                <div style={{ marginTop: 8, fontSize: 18, fontWeight: 700, color: k.forecast_30d_net_cents >= 0 ? "var(--emerald)" : "var(--red)" }}>
                  {fmtMoney(k.forecast_30d_net_cents, cur)}
                </div>
                <div style={{ fontSize: 12, color: "var(--muted)", marginTop: 2 }}>
                  {scenarios[0] ? `${scenarios[0].label}: ${fmtMoney(scenarios[0].net_cash_30d_cents, cur)}` : "Includes open AR & unpaid AP"}
                </div>
              </div>
            </section>
          </div>

          {/* Chart & Recommended Next Actions */}
          <div className="sd-grid-main">
            <section className="sd-card">
              <div className="sd-card-head">
                <div>
                  <h2 className="sd-card-title">Monthly Cash In vs Cash Out</h2>
                  <span style={{ fontSize: 12, color: "var(--muted)" }}>
                    {hoverMonth
                      ? `${hoverMonth.label}: In ${fmtMoney(hoverMonth.revenue_cents, cur)} · Out ${fmtMoney(hoverMonth.expense_cents, cur)} · Net ${fmtMoney(hoverMonth.profit_cents, cur)}`
                      : `6-month ${basis} trajectory (${cur})`}
                  </span>
                </div>
                <div className="sd-chip-row">
                  <Badge tone="accent">Inflow</Badge>
                  <Badge tone="muted">Outflow</Badge>
                </div>
              </div>
              <div className="sd-card-body">
                {months.length === 0 ? (
                  <EmptyState title="No monthly cash data yet" detail="Record invoices or expenses to chart monthly movements." />
                ) : (
                  <svg
                    viewBox={`0 0 ${months.length * 76} 186`}
                    style={{ width: "100%", height: 210, display: "block" }}
                    role="img"
                    aria-label="Monthly Cash In and Cash Out Bar Chart"
                  >
                    {months.map((mo, idx) => {
                      const x = idx * 76 + 14;
                      const hRev = Math.max(4, Math.round((mo.revenue_cents / maxBar) * 136));
                      const hExp = Math.max(4, Math.round((mo.expense_cents / maxBar) * 136));
                      return (
                        <g
                          key={mo.month || idx}
                          onMouseEnter={() => setHoverMonth(mo)}
                          onClick={() => setHoverMonth(mo)}
                          style={{ cursor: "pointer" }}
                        >
                          <rect
                            x={x}
                            y={146 - hRev}
                            width={20}
                            height={hRev}
                            rx={4}
                            fill="var(--accent)"
                            className="sd-chart-bar"
                          />
                          <rect
                            x={x + 24}
                            y={146 - hExp}
                            width={20}
                            height={hExp}
                            rx={4}
                            fill="var(--line-strong)"
                            className="sd-chart-bar"
                          />
                          <text
                            x={x + 22}
                            y={170}
                            textAnchor="middle"
                            fontSize={11}
                            fill="var(--muted)"
                            fontWeight={600}
                          >
                            {mo.label}
                          </text>
                        </g>
                      );
                    })}
                  </svg>
                )}
              </div>
            </section>

            <section className="sd-card">
              <div className="sd-card-head">
                <h2 className="sd-card-title">Recommended Next Actions</h2>
                <Badge tone={queue.length > 0 ? "amber" : "emerald"}>{queue.length} open</Badge>
              </div>
              <div className="sd-card-body" style={{ display: "grid", gap: 8 }}>
                {queue.length === 0 ? (
                  <EmptyState title="Books look clean" detail="No immediate accounting controls or overdue actions flagged." />
                ) : (
                  queue.slice(0, 5).map((q, i) => (
                    <button
                      key={i}
                      type="button"
                      className="sd-btn"
                      style={{
                        width: "100%",
                        justifyContent: "space-between",
                        alignItems: "flex-start",
                        height: "auto",
                        padding: "10px 12px",
                        textAlign: "left",
                        whiteSpace: "normal",
                      }}
                      onClick={() => {
                        if (q.view === "exceptions") onNavigate("bank_rec");
                        else if (q.view === "bills") onNavigate("bills");
                        else if (q.view === "pos") onNavigate("purchase_orders");
                        else if (q.view === "settings") onNavigate("tax_summary");
                        else onNavigate("invoices");
                      }}
                    >
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <strong style={{ display: "block", fontSize: 13 }}>{q.title}</strong>
                        <span style={{ fontSize: 12, color: "var(--muted)", display: "block" }}>{q.detail}</span>
                      </div>
                      <Badge tone={q.severity === "high" ? "red" : q.severity === "medium" ? "amber" : "accent"}>
                        {q.dept}
                      </Badge>
                    </button>
                  ))
                )}
              </div>
            </section>
          </div>

          {/* Operational Tables: Overdue Invoices, Bills Due Soon, Recent Activity */}
          <div className="sd-grid-3">
            <section className="sd-card">
              <div className="sd-card-head">
                <h2 className="sd-card-title">Overdue Invoices</h2>
                <button type="button" className="sd-btn sm" onClick={() => onNavigate("invoices")}>All Invoices</button>
              </div>
              <div className="sd-card-body" style={{ padding: 0 }}>
                {overdueList.length === 0 ? (
                  <EmptyState title="No overdue invoices" detail="All issued receivables are current." />
                ) : (
                  <div className="sd-table-wrap">
                    <table className="sd-table">
                      <tbody>
                        {overdueList.map((inv) => (
                          <tr key={inv.id}>
                            <td>
                              <strong className="mono">{inv.number}</strong>
                              <div style={{ fontSize: 12, color: "var(--muted)" }}>Due {fmtDate(inv.due_date)}</div>
                            </td>
                            <td className="num"><strong>{fmtMoney(inv.balance_cents, cur)}</strong></td>
                            <td style={{ textAlign: "right" }}>
                              <button
                                type="button"
                                className="sd-btn icon sm"
                                title="Inspect Evidence"
                                aria-label={`Inspect evidence for invoice ${inv.number}`}
                                onClick={() => onInspectEvidence({ entityType: "invoice", entityId: inv.id, label: inv.number })}
                              >
                                <IconTimeline size={14} />
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </section>

            <section className="sd-card">
              <div className="sd-card-head">
                <h2 className="sd-card-title">Bills Due Soon</h2>
                <button type="button" className="sd-btn sm" onClick={() => onNavigate("bills")}>All Bills</button>
              </div>
              <div className="sd-card-body" style={{ padding: 0 }}>
                {billsDue.length === 0 ? (
                  <EmptyState title="No bills due" detail="Supplier payables are settled." />
                ) : (
                  <div className="sd-table-wrap">
                    <table className="sd-table">
                      <tbody>
                        {billsDue.map((b) => (
                          <tr key={b.id}>
                            <td>
                              <strong>{b.supplier_name}</strong>
                              <div style={{ fontSize: 12, color: "var(--muted)" }}>
                                {b.bill_number || `BILL-${b.id}`} · Due {fmtDate(b.due_date)}
                              </div>
                            </td>
                            <td>
                              <Badge tone={b.approval_status === "approved" ? "emerald" : "amber"}>
                                {b.approval_status || "approved"}
                              </Badge>
                            </td>
                            <td className="num"><strong>{fmtMoney(b.amount_cents, cur)}</strong></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </section>

            <section className="sd-card">
              <div className="sd-card-head">
                <h2 className="sd-card-title">Recent Ledger Activity</h2>
                <button type="button" className="sd-btn sm" onClick={() => onNavigate("audit_log")}>Audit Log</button>
              </div>
              <div className="sd-card-body">
                {recentActivity.length === 0 ? (
                  <EmptyState title="No recent events" detail="New actions will appear here chronologically." />
                ) : (
                  <div style={{ display: "grid", gap: 8 }}>
                    {recentActivity.slice(0, 6).map((a) => (
                      <div key={a.id} style={{ fontSize: 12.5, paddingBottom: 6, borderBottom: "1px solid var(--line)" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                          <strong>{a.action}</strong>
                          <span style={{ color: "var(--muted)", fontSize: 11.5 }}>{fmtDateTime(a.created_at)}</span>
                        </div>
                        <div style={{ color: "var(--muted)" }}>
                          {a.actor_name || `User`} · {a.entity_type} {a.entity_id ? `#${a.entity_id}` : ""}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
