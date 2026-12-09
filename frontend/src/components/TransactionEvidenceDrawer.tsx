import React, { useEffect, useState } from "react";
import { api, fmtDate, fmtDateTime, fmtMoney } from "../api";
import { IconClose, IconShield, IconTimeline } from "./Icons";
import { Badge, ErrorBanner, LoadingCard } from "./StateNotice";

export type EvidenceTarget = {
  entityType: "invoice" | "payment" | "refund" | "expense" | "bill" | "bank_line";
  entityId: number;
  label?: string;
} | null;

export function TransactionEvidenceDrawer({
  target,
  onClose,
  currency = "AUD",
}: {
  target: EvidenceTarget;
  onClose: () => void;
  currency?: string;
}) {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function load(t: NonNullable<EvidenceTarget>) {
    setLoading(true);
    setError("");
    try {
      const res = await api(`/api/accounting/evidence/${encodeURIComponent(t.entityType)}/${t.entityId}`);
      setData(res);
    } catch (err: any) {
      setError(err?.message || "Failed to load transaction evidence.");
      setData(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!target) {
      setData(null);
      setError("");
      return;
    }
    load(target);
  }, [target?.entityType, target?.entityId]);

  useEffect(() => {
    if (!target) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [target, onClose]);

  if (!target) return null;

  return (
    <div className="sd-backdrop" onClick={onClose} role="presentation" style={{ justifyContent: "flex-end", padding: 0 }}>
      <aside
        className="sd-drawer"
        role="dialog"
        aria-modal="true"
        aria-label="Transaction Evidence Timeline"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="sd-drawer-head">
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <IconTimeline size={18} />
            <div>
              <strong style={{ display: "block", fontSize: 15 }}>Transaction Evidence</strong>
              <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>
                {target.label || `${target.entityType} #${target.entityId}`}
              </span>
            </div>
          </div>
          <button type="button" className="sd-btn icon sm" onClick={onClose} aria-label="Close evidence drawer">
            <IconClose size={14} />
          </button>
        </div>

        <div className="sd-drawer-body">
          {loading && <LoadingCard lines={5} />}
          {error && <ErrorBanner message={error} onRetry={() => load(target)} />}

          {!loading && !error && data && (
            <div style={{ display: "grid", gap: 16 }}>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
                <Badge tone={data.review_state === "reconciled" ? "emerald" : data.review_state === "void" ? "red" : "accent"}>
                  State: {data.review_state}
                </Badge>
                <Badge tone={data.confidence === "high" || data.confidence === "verified_with_fees" ? "emerald" : "amber"}>
                  Confidence: {data.confidence}
                </Badge>
                {data.approved_by_name && <Badge tone="muted">Approved by {data.approved_by_name}</Badge>}
              </div>

              <div className="sd-card" style={{ marginBottom: 0 }}>
                <div className="sd-card-head">
                  <span className="sd-label">Verified Evidence Chain</span>
                  <IconShield size={15} />
                </div>
                <div className="sd-card-body">
                  <ol className="sd-timeline">
                    <li className="sd-timeline-item">
                      <span className="sd-timeline-dot" />
                      <div className="sd-label">1. Source Record</div>
                      <div>
                        {data.source_record?.kind === "booking" && (
                          <span>Booking #{data.source_record.id} — {data.source_record.title} ({fmtDate(data.source_record.date)})</span>
                        )}
                        {data.source_record?.kind === "quote" && (
                          <span>Quote {data.source_record.number} — {data.source_record.title}</span>
                        )}
                        {data.source_record?.kind === "purchase_order" && (
                          <span>Purchase Order {data.source_record.number} ({data.source_record.supplier})</span>
                        )}
                        {data.source_record?.kind === "direct_entry" && (
                          <span>Direct Ledger Record #{data.source_record.id}</span>
                        )}
                        {data.customer_or_supplier && (
                          <div style={{ fontSize: 12.5, color: "var(--muted)" }}>
                            Counterparty: {data.customer_or_supplier.first_name
                              ? `${data.customer_or_supplier.first_name} ${data.customer_or_supplier.last_name || ""}`
                              : data.customer_or_supplier.name}
                          </div>
                        )}
                      </div>
                    </li>

                    {data.invoice && (
                      <li className="sd-timeline-item">
                        <span className="sd-timeline-dot" />
                        <div className="sd-label">2. Invoice Document</div>
                        <div>
                          <strong className="mono">{data.invoice.number}</strong> · {fmtMoney(data.invoice.amount_cents, data.invoice.currency || currency)}
                          <div style={{ fontSize: 12.5, color: "var(--muted)" }}>
                            Issued {fmtDate(data.invoice.issue_date)} · Due {fmtDate(data.invoice.due_date)} · Balance {fmtMoney(data.invoice.balance_cents, data.invoice.currency || currency)}
                          </div>
                        </div>
                      </li>
                    )}

                    {data.bill && (
                      <li className="sd-timeline-item">
                        <span className="sd-timeline-dot" />
                        <div className="sd-label">2. Supplier Bill</div>
                        <div>
                          <strong>{data.bill.supplier_name}</strong> ({data.bill.bill_number || `BILL-${data.bill.id}`}) · {fmtMoney(data.bill.amount_cents, currency)}
                          <div style={{ fontSize: 12.5, color: "var(--muted)" }}>
                            Approval: {data.bill.approval_status || "approved"} · Status: {data.bill.status}
                          </div>
                        </div>
                      </li>
                    )}

                    {data.expense && (
                      <li className="sd-timeline-item">
                        <span className="sd-timeline-dot" />
                        <div className="sd-label">2. Expense Entry</div>
                        <div>
                          <strong>{data.expense.supplier || "Supplier"}</strong> · {fmtMoney(data.expense.amount_cents, currency)}
                          <div style={{ fontSize: 12.5, color: "var(--muted)" }}>
                            Spent {fmtDate(data.expense.spent_on)} · Category: {data.expense.category}
                          </div>
                        </div>
                      </li>
                    )}

                    {(data.payments?.length > 0 || data.refunds?.length > 0) && (
                      <li className="sd-timeline-item">
                        <span className="sd-timeline-dot emerald" />
                        <div className="sd-label">3. Payments &amp; Refunds ({(data.payments?.length || 0) + (data.refunds?.length || 0)})</div>
                        {(data.payments || []).map((p: any) => (
                          <div key={p.id} style={{ fontSize: 13, marginBottom: 4 }}>
                            <strong className="mono">{p.receipt_number || `PAY-${p.id}`}</strong> · {p.kind} · {fmtMoney(p.amount_cents, currency)} ({p.method}) on {fmtDate(p.received_on)}
                          </div>
                        ))}
                        {(data.refunds || []).map((r: any) => (
                          <div key={`rf-${r.id}`} style={{ fontSize: 13, color: "var(--red)" }}>
                            Refund #{r.id} · {fmtMoney(r.amount_cents, currency)} · {r.status}
                          </div>
                        ))}
                      </li>
                    )}

                    {data.fees_cents > 0 && (
                      <li className="sd-timeline-item">
                        <span className="sd-timeline-dot amber" />
                        <div className="sd-label">4. Processing Fees Recorded</div>
                        <div>Total fees: <strong>{fmtMoney(data.fees_cents, currency)}</strong></div>
                        {(data.fees || []).map((f: any) => (
                          <div key={f.journal_id} style={{ fontSize: 12, color: "var(--muted)" }}>
                            Journal #{f.journal_id} ({fmtDate(f.entry_date)}): {f.memo}
                          </div>
                        ))}
                      </li>
                    )}

                    <li className="sd-timeline-item" style={{ paddingBottom: 0 }}>
                      <span className={`sd-timeline-dot ${data.bank_transactions?.length ? "emerald" : "amber"}`} />
                      <div className="sd-label">5. Bank Statement Evidence</div>
                      {data.bank_transactions?.length ? (
                        data.bank_transactions.map((bl: any) => (
                          <div key={bl.id} style={{ fontSize: 12.5, padding: "6px 8px", background: "var(--surface-2)", borderRadius: 6, marginTop: 4 }}>
                            <div><strong>Statement Date:</strong> {fmtDate(bl.statement_date)} · <strong>Amount:</strong> {fmtMoney(bl.amount_cents, currency)}</div>
                            <div><strong>Imported:</strong> {fmtDateTime(bl.import_date)} ({bl.import_filename || "CSV import"})</div>
                            <div className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>ID: {bl.transaction_identifier}</div>
                            <div>
                              <strong>Matched by:</strong> {bl.matched_by_name || "Rule / User"}
                              {bl.matched_rule ? ` via rule "${bl.matched_rule.pattern}"` : ""}
                            </div>
                          </div>
                        ))
                      ) : (
                        <div style={{ fontSize: 12.5, color: "var(--muted)" }}>No bank statement line matched yet.</div>
                      )}
                    </li>
                  </ol>
                </div>
              </div>

              <div className="sd-card" style={{ marginBottom: 0 }}>
                <div className="sd-card-head">
                  <span className="sd-label">Complete Audit History ({data.audit_history?.length || 0})</span>
                </div>
                <div className="sd-card-body" style={{ maxHeight: 220, overflowY: "auto" }}>
                  {data.audit_history?.length ? (
                    data.audit_history.map((a: any) => (
                      <div key={a.id} style={{ fontSize: 12.5, paddingBottom: 8, marginBottom: 8, borderBottom: "1px solid var(--line)" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                          <strong>{a.action}</strong>
                          <span style={{ color: "var(--muted)", fontSize: 11.5 }}>{fmtDateTime(a.created_at)}</span>
                        </div>
                        <div style={{ color: "var(--muted)" }}>
                          Actor: {a.actor_name || `User #${a.user_id}`} ({a.actor_role || "user"}) {a.detail ? `· ${a.detail}` : ""}
                        </div>
                      </div>
                    ))
                  ) : (
                    <span style={{ color: "var(--muted)", fontSize: 12.5 }}>No audit trail events recorded.</span>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}
