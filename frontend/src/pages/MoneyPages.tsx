import React, { useCallback, useEffect, useState } from "react";
import { api, fmtDate, fmtDateTime, fmtMoney, toCents } from "../api";
import { IconCheck, IconDownload, IconPlus, IconPrint, IconRefresh, IconTimeline } from "../components/Icons";
import { Modal } from "../components/Modal";
import { Badge, EmptyState, ErrorBanner, LoadingCard, StaleBanner } from "../components/StateNotice";
import { EvidenceTarget } from "../components/TransactionEvidenceDrawer";

export const VALID_EXPENSE_CATEGORIES: [string, string][] = [
  ["supplies", "Supplies"],
  ["software", "Software & Subscriptions"],
  ["fees", "Bank & Payment Fees"],
  ["contractors", "Contractors"],
  ["rent", "Rent & Occupancy"],
  ["utilities", "Utilities"],
  ["equipment", "Equipment"],
  ["marketing", "Marketing"],
  ["travel", "Travel"],
  ["vehicle", "Vehicle"],
  ["insurance", "Insurance"],
  ["training", "Training"],
  ["other", "Other Operating"],
];

function statusTone(st: string): "emerald" | "amber" | "red" | "accent" | "muted" {
  const low = (st || "").toLowerCase();
  if (["paid", "reconciled", "approved", "issued", "matched", "resolved", "applied", "signed", "converted"].includes(low)) return "emerald";
  if (["overdue", "void", "declined", "high", "failed"].includes(low)) return "red";
  if (["pending", "draft", "open", "in_review", "partial", "unpaid", "medium"].includes(low)) return "amber";
  return "accent";
}

/* ============================================================================
   INVOICES VIEW
   ============================================================================ */
export function InvoicesView({
  isOwner,
  isClientRole = false,
  onOpenModal,
  onToast,
  onInspectEvidence,
  refreshKey,
}: {
  isOwner: boolean;
  isClientRole?: boolean;
  onOpenModal: (kind: "invoice" | "bill" | "expense") => void;
  onToast: (msg: string, bad?: boolean) => void;
  onInspectEvidence: (t: EvidenceTarget) => void;
  refreshKey: number;
}) {
  const [sub, setSub] = useState<"list" | "recurring">("list");
  const [filter, setFilter] = useState("all");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<any>(null);
  const [recurring, setRecurring] = useState<any[]>([]);
  const [clients, setClients] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const [payInv, setPayInv] = useState<any>(null);
  const [payAmt, setPayAmt] = useState("");
  const [payMethod, setPayMethod] = useState("bank");
  const [payRef, setPayRef] = useState("");

  const [refundInv, setRefundInv] = useState<any>(null);
  const [refundAmt, setRefundAmt] = useState("");
  const [refundReason, setRefundReason] = useState("Credit note / billing adjustment");

  const [recModal, setRecModal] = useState(false);
  const [recClientId, setRecClientId] = useState("");
  const [recDesc, setRecDesc] = useState("");
  const [recAmt, setRecAmt] = useState("");
  const [recFreq, setRecFreq] = useState("monthly");
  const [recNext, setRecNext] = useState(new Date().toISOString().slice(0, 10));

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams({
        page: String(page),
        page_size: "25",
        ...(filter !== "all" ? { status: filter } : {}),
        ...(q.trim() ? { q: q.trim() } : {}),
      });
      const invRes = await api(`/api/invoices?${qs.toString()}`);
      setData(invRes);
      if (!isClientRole) {
        const ac = await api("/api/accounting/overview");
        setRecurring(ac?.recurring || []);
        setClients(ac?.clients || []);
      }
    } catch (err: any) {
      setError(err?.message || "Failed to load invoices.");
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [page, filter, q, isClientRole]);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  async function mutateInv(invId: number, action: "approve" | "send" | "void" | "duplicate" | "payment-link") {
    setBusy(true);
    try {
      const res = await api(`/api/invoices/${invId}/${action}`, { method: "POST" });
      if (action === "duplicate") onToast(`Duplicated as draft ${res.number || ""}.`);
      else if (action === "payment-link") onToast(`Payment link ready: ${res.url || res.payment_url || "created"}.`);
      else onToast(`Invoice ${action} complete.`);
      load();
    } catch (err: any) {
      onToast(err?.message || `Action failed (${action}).`, true);
    } finally {
      setBusy(false);
    }
  }

  async function submitPayment(e: React.FormEvent) {
    e.preventDefault();
    if (!payInv) return;
    setBusy(true);
    try {
      await api(`/api/invoices/${payInv.id}/payments`, {
        method: "POST",
        body: JSON.stringify({
          amount_cents: toCents(payAmt),
          method: payMethod,
          kind: "payment",
          reference: payRef,
          received_on: new Date().toISOString().slice(0, 10),
        }),
      });
      onToast(`Payment recorded on ${payInv.number}.`);
      setPayInv(null);
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not record payment.", true);
    } finally {
      setBusy(false);
    }
  }

  async function submitRefund(e: React.FormEvent) {
    e.preventDefault();
    if (!refundInv) return;
    setBusy(true);
    try {
      await api("/api/refunds", {
        method: "POST",
        body: JSON.stringify({
          invoice_id: refundInv.id,
          amount_cents: toCents(refundAmt),
          reason: refundReason,
        }),
      });
      onToast(`Refund / credit note issued for ${refundInv.number}.`);
      setRefundInv(null);
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not create refund.", true);
    } finally {
      setBusy(false);
    }
  }

  async function createRecurringInv(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api("/api/accounting/recurring", {
        method: "POST",
        body: JSON.stringify({
          family_id: Number(recClientId || clients[0]?.id || 0),
          description: recDesc,
          amount_cents: toCents(recAmt),
          frequency: recFreq,
          next_run: recNext,
        }),
      });
      onToast("Recurring invoice template saved.");
      setRecModal(false);
      load();
    } catch (err: any) {
      onToast(err?.message || "Failed to save recurring invoice.", true);
    } finally {
      setBusy(false);
    }
  }

  const invoices: any[] = data?.invoices || [];
  const total = data?.total ?? 0;

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Sales Invoices</h1>
          <p className="sd-page-sub">Draft, approve, send, duplicate, collect partial/full payments, and issue credit notes</p>
        </div>
        {!isClientRole && (
          <div className="sd-head-actions">
            <a className="sd-btn" href="/api/invoices/csv" download>
              <IconDownload size={14} /> Export CSV
            </a>
            <button type="button" className="sd-btn" onClick={() => setRecModal(true)}>
              <IconPlus size={14} /> Recurring Template
            </button>
            <button type="button" className="sd-btn primary" onClick={() => onOpenModal("invoice")}>
              <IconPlus size={14} /> New Invoice
            </button>
          </div>
        )}
      </div>

      {!isClientRole && (
        <div className="sd-tabs" role="tablist">
          <button type="button" role="tab" aria-selected={sub === "list"} className={`sd-tab ${sub === "list" ? "active" : ""}`} onClick={() => setSub("list")}>
            Invoices ({total})
          </button>
          <button type="button" role="tab" aria-selected={sub === "recurring"} className={`sd-tab ${sub === "recurring" ? "active" : ""}`} onClick={() => setSub("recurring")}>
            Recurring Invoices ({recurring.length})
          </button>
        </div>
      )}

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && !data && <LoadingCard lines={6} />}

      {!error && sub === "list" && data && (
        <section className="sd-card">
          <div className="sd-filter-bar">
            <div className="sd-chip-row">
              {["all", "draft", "awaiting", "overdue", "paid", "void"].map((st) => (
                <button
                  key={st}
                  type="button"
                  className={`sd-chip ${filter === st ? "active" : ""}`}
                  onClick={() => { setFilter(st); setPage(1); }}
                >
                  {st === "all" ? "All" : st}
                </button>
              ))}
            </div>
            <input
              className="sd-input"
              style={{ width: 260 }}
              placeholder="Filter number or client..."
              value={q}
              onChange={(e) => { setQ(e.target.value); setPage(1); }}
              aria-label="Search invoices"
            />
          </div>

          {invoices.length === 0 ? (
            <EmptyState
              title="No matching invoices"
              detail="Adjust filters or create a new draft invoice."
              action={!isClientRole ? <button type="button" className="sd-btn primary" onClick={() => onOpenModal("invoice")}>New Invoice</button> : undefined}
            />
          ) : (
            <div className="sd-table-wrap">
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Number</th>
                    <th>Client</th>
                    <th>Issued / Due</th>
                    <th>Status</th>
                    <th className="num">Total</th>
                    <th className="num">Balance Due</th>
                    <th style={{ textAlign: "right" }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {invoices.map((inv) => {
                    const buyerName = inv.buyer
                      ? `${inv.buyer.first_name || ""} ${inv.buyer.last_name || ""}`.trim()
                      : `${inv.first_name || ""} ${inv.last_name || ""}`.trim();
                    const cur = inv.currency || "AUD";
                    const st = inv.voided_at ? "void" : inv.status === "draft" ? "draft" : inv.payment_status;
                    return (
                      <tr key={inv.id}>
                        <td>
                          <strong className="mono">{inv.number}</strong>
                          <div style={{ fontSize: 12, color: "var(--muted)" }}>{inv.description}</div>
                        </td>
                        <td>{buyerName || "Client"}</td>
                        <td>
                          <div>{fmtDate(inv.issue_date)}</div>
                          <div style={{ fontSize: 12, color: "var(--muted)" }}>Due {fmtDate(inv.due_date)}</div>
                        </td>
                        <td>
                          <Badge tone={statusTone(st)}>{st}</Badge>
                        </td>
                        <td className="num">{fmtMoney(inv.amount_cents, cur)}</td>
                        <td className="num"><strong>{fmtMoney(inv.balance_cents, cur)}</strong></td>
                        <td style={{ textAlign: "right" }}>
                          <div className="sd-chip-row" style={{ justifyContent: "flex-end" }}>
                            {!isClientRole && (
                              <button
                                type="button"
                                className="sd-btn sm"
                                title="Inspect Evidence Timeline"
                                onClick={() => onInspectEvidence({ entityType: "invoice", entityId: inv.id, label: inv.number })}
                              >
                                <IconTimeline size={13} /> Evidence
                              </button>
                            )}
                            <a className="sd-btn sm" href={`/invoices/${inv.id}/print`} target="_blank" rel="noreferrer">
                              <IconPrint size={13} /> PDF
                            </a>
                            {!isClientRole && inv.status === "draft" && !inv.voided_at && (
                              <button type="button" className="sd-btn primary sm" disabled={busy} onClick={() => mutateInv(inv.id, "approve")}>
                                Approve
                              </button>
                            )}
                            {!isClientRole && !inv.voided_at && inv.status === "issued" && inv.balance_cents > 0 && (
                              <>
                                <button
                                  type="button"
                                  className="sd-btn emerald sm"
                                  disabled={busy}
                                  onClick={() => {
                                    setPayInv(inv);
                                    setPayAmt((inv.balance_cents / 100).toFixed(2));
                                    setPayRef(inv.number);
                                  }}
                                >
                                  Pay
                                </button>
                                <button type="button" className="sd-btn sm" disabled={busy} onClick={() => mutateInv(inv.id, "send")}>
                                  Send
                                </button>
                              </>
                            )}
                            {!isClientRole && !inv.voided_at && (
                              <button type="button" className="sd-btn sm" disabled={busy} onClick={() => mutateInv(inv.id, "duplicate")}>
                                Duplicate
                              </button>
                            )}
                            {!isClientRole && isOwner && inv.paid_cents > 0 && !inv.voided_at && (
                              <button
                                type="button"
                                className="sd-btn sm"
                                disabled={busy}
                                onClick={() => {
                                  setRefundInv(inv);
                                  setRefundAmt((Math.min(inv.paid_cents, inv.amount_cents) / 100).toFixed(2));
                                }}
                              >
                                Refund
                              </button>
                            )}
                            {!isClientRole && !inv.voided_at && inv.paid_cents === 0 && (
                              <button type="button" className="sd-btn danger sm" disabled={busy} onClick={() => mutateInv(inv.id, "void")}>
                                Void
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {total > 25 && (
            <div className="sd-filter-bar">
              <span style={{ fontSize: 12.5, color: "var(--muted)" }}>Page {page} · {total} total invoices</span>
              <div style={{ display: "flex", gap: 6 }}>
                <button type="button" className="sd-btn sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Prev</button>
                <button type="button" className="sd-btn sm" disabled={page * 25 >= total} onClick={() => setPage((p) => p + 1)}>Next</button>
              </div>
            </div>
          )}
        </section>
      )}

      {!error && sub === "recurring" && (
        <section className="sd-card">
          <div className="sd-card-head">
            <h2 className="sd-card-title">Recurring Invoice Schedules</h2>
            <button
              type="button"
              className="sd-btn sm"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  const res = await api("/api/accounting/recurring/run-due", { method: "POST" });
                  onToast(`Generated ${res.generated || 0} due recurring invoice(s).`);
                  load();
                } catch (err: any) {
                  onToast(err?.message || "Failed to run recurring invoices.", true);
                } finally {
                  setBusy(false);
                }
              }}
            >
              Run Due Now
            </button>
          </div>
          <div className="sd-card-body" style={{ padding: 0 }}>
            {recurring.length === 0 ? (
              <EmptyState title="No recurring invoice templates" detail="Create a template to automate regular retainer billing." />
            ) : (
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Description</th>
                    <th>Frequency</th>
                    <th>Next Run</th>
                    <th>Status</th>
                    <th className="num">Amount</th>
                    <th style={{ textAlign: "right" }}>Toggle</th>
                  </tr>
                </thead>
                <tbody>
                  {recurring.map((r) => (
                    <tr key={r.id}>
                      <td><strong>{r.description}</strong></td>
                      <td style={{ textTransform: "capitalize" }}>{r.frequency}</td>
                      <td>{fmtDate(r.next_run)}</td>
                      <td><Badge tone={r.active ? "emerald" : "muted"}>{r.active ? "active" : "paused"}</Badge></td>
                      <td className="num">{fmtMoney(r.amount_cents)}</td>
                      <td style={{ textAlign: "right" }}>
                        <button
                          type="button"
                          className="sd-btn sm"
                          onClick={async () => {
                            await api(`/api/accounting/recurring/${r.id}/toggle`, {
                              method: "POST",
                              body: JSON.stringify({ active: !r.active }),
                            });
                            load();
                          }}
                        >
                          {r.active ? "Pause" : "Resume"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </section>
      )}

      {payInv && (
        <Modal title={`Record Payment — ${payInv.number}`} onClose={() => setPayInv(null)}>
          <form onSubmit={submitPayment}>
            <div className="sd-modal-body">
              <div className="sd-field">
                <label>Amount (AUD — partial payments supported)</label>
                <input className="sd-input num" type="number" step="0.01" min="0.01" required value={payAmt} onChange={(e) => setPayAmt(e.target.value)} />
              </div>
              <div className="sd-form-grid">
                <div className="sd-field">
                  <label>Method</label>
                  <select className="sd-select" value={payMethod} onChange={(e) => setPayMethod(e.target.value)}>
                    <option value="bank">Bank Transfer / EFT</option>
                    <option value="payid">PayID</option>
                    <option value="card">Card</option>
                    <option value="cash">Cash</option>
                    <option value="other">Other</option>
                  </select>
                </div>
                <div className="sd-field">
                  <label>Reference</label>
                  <input className="sd-input" value={payRef} onChange={(e) => setPayRef(e.target.value)} />
                </div>
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setPayInv(null)}>Cancel</button>
              <button type="submit" className="sd-btn emerald" disabled={busy}>Record Payment</button>
            </div>
          </form>
        </Modal>
      )}

      {refundInv && (
        <Modal title={`Issue Refund / Credit Note — ${refundInv.number}`} onClose={() => setRefundInv(null)}>
          <form onSubmit={submitRefund}>
            <div className="sd-modal-body">
              <div className="sd-field">
                <label>Refund Amount</label>
                <input className="sd-input num" type="number" step="0.01" min="0.01" required value={refundAmt} onChange={(e) => setRefundAmt(e.target.value)} />
              </div>
              <div className="sd-field">
                <label>Reason</label>
                <input className="sd-input" required value={refundReason} onChange={(e) => setRefundReason(e.target.value)} />
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setRefundInv(null)}>Cancel</button>
              <button type="submit" className="sd-btn danger" disabled={busy}>Issue Refund</button>
            </div>
          </form>
        </Modal>
      )}

      {recModal && (
        <Modal title="New Recurring Invoice Schedule" onClose={() => setRecModal(false)}>
          <form onSubmit={createRecurringInv}>
            <div className="sd-modal-body">
              <div className="sd-field">
                <label>Client</label>
                <select className="sd-select" value={recClientId} onChange={(e) => setRecClientId(e.target.value)} required>
                  <option value="">Select client...</option>
                  {clients.map((c) => <option key={c.id} value={c.id}>{c.first_name} {c.last_name}</option>)}
                </select>
              </div>
              <div className="sd-field">
                <label>Description</label>
                <input className="sd-input" required value={recDesc} onChange={(e) => setRecDesc(e.target.value)} placeholder="Monthly support retainer" />
              </div>
              <div className="sd-form-grid">
                <div className="sd-field">
                  <label>Amount</label>
                  <input className="sd-input num" type="number" step="0.01" min="0.01" required value={recAmt} onChange={(e) => setRecAmt(e.target.value)} />
                </div>
                <div className="sd-field">
                  <label>Frequency</label>
                  <select className="sd-select" value={recFreq} onChange={(e) => setRecFreq(e.target.value)}>
                    <option value="weekly">Weekly</option>
                    <option value="fortnightly">Fortnightly</option>
                    <option value="monthly">Monthly</option>
                  </select>
                </div>
              </div>
              <div className="sd-field">
                <label>Next Run Date</label>
                <input className="sd-input" type="date" required value={recNext} onChange={(e) => setRecNext(e.target.value)} />
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setRecModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary" disabled={busy}>Save Schedule</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}

/* ============================================================================
   BILLS VIEW (Payables, Approvals, Recurring Bills, ABA Batch)
   ============================================================================ */
export function BillsView({
  isOwner,
  onOpenModal,
  onToast,
  onInspectEvidence,
  refreshKey,
}: {
  isOwner: boolean;
  onOpenModal: (kind: "invoice" | "bill" | "expense") => void;
  onToast: (msg: string, bad?: boolean) => void;
  onInspectEvidence: (t: EvidenceTarget) => void;
  refreshKey: number;
}) {
  const [sub, setSub] = useState<"list" | "recurring" | "scan">("list");
  const [billsData, setBillsData] = useState<any>(null);
  const [recBills, setRecBills] = useState<any[]>([]);
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const [scanText, setScanText] = useState("");
  const [scanRes, setScanRes] = useState<any>(null);

  const [rbModal, setRbModal] = useState(false);
  const [rbSup, setRbSup] = useState("");
  const [rbAmt, setRbAmt] = useState("");
  const [rbFreq, setRbFreq] = useState("monthly");
  const [rbNext, setRbNext] = useState(new Date().toISOString().slice(0, 10));

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams({
        page: "1",
        page_size: "60",
        ...(statusFilter ? { status: statusFilter } : {}),
        ...(q.trim() ? { q: q.trim() } : {}),
      });
      const [bRes, rRes] = await Promise.all([
        api(`/api/accounting/bills?${qs.toString()}`),
        api("/api/accounting/recurring-bills"),
      ]);
      setBillsData(bRes);
      setRecBills(rRes?.recurring_bills || []);
    } catch (err: any) {
      setError(err?.message || "Failed to load supplier bills.");
      setBillsData(null);
    } finally {
      setLoading(false);
    }
  }, [statusFilter, q]);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  async function approveBill(bill: any) {
    setBusy(true);
    try {
      await api(`/api/accounting/bills/${bill.id}/approve`, { method: "POST" });
      onToast(`Bill ${bill.bill_number || `#${bill.id}`} approved for payment.`);
      load();
    } catch (err: any) {
      onToast(err?.message || "Approve failed.", true);
    } finally {
      setBusy(false);
    }
  }

  async function payBill(bill: any) {
    setBusy(true);
    try {
      await api(`/api/accounting/bills/${bill.id}/pay`, {
        method: "POST",
        body: JSON.stringify({ method: "bank", reference: bill.bill_number || `BILL-${bill.id}` }),
      });
      onToast(`Paid supplier bill ${bill.supplier_name}.`);
      load();
    } catch (err: any) {
      onToast(err?.message || "Payment failed.", true);
    } finally {
      setBusy(false);
    }
  }

  async function voidBill(bill: any) {
    setBusy(true);
    try {
      await api(`/api/accounting/bills/${bill.id}`, { method: "DELETE" });
      onToast(`Voided bill ${bill.bill_number || `#${bill.id}`}.`);
      load();
    } catch (err: any) {
      onToast(err?.message || "Void failed.", true);
    } finally {
      setBusy(false);
    }
  }

  const bills: any[] = billsData?.bills || [];

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Supplier Bills &amp; Payables</h1>
          <p className="sd-page-sub">Two-step bill approval control, recurring bills, OCR extraction, and ABA batch files</p>
        </div>
        <div className="sd-head-actions">
          {isOwner && (
            <a className="sd-btn" href="/api/accounting/batch-pay.aba" download>
              <IconDownload size={14} /> ABA Batch File
            </a>
          )}
          <button type="button" className="sd-btn" onClick={() => setRbModal(true)}>
            <IconPlus size={14} /> Recurring Bill
          </button>
          <button type="button" className="sd-btn primary" onClick={() => onOpenModal("bill")}>
            <IconPlus size={14} /> New Bill
          </button>
        </div>
      </div>

      <div className="sd-tabs" role="tablist">
        <button type="button" role="tab" aria-selected={sub === "list"} className={`sd-tab ${sub === "list" ? "active" : ""}`} onClick={() => setSub("list")}>
          Bills ({bills.length})
        </button>
        <button type="button" role="tab" aria-selected={sub === "recurring"} className={`sd-tab ${sub === "recurring" ? "active" : ""}`} onClick={() => setSub("recurring")}>
          Recurring Bills ({recBills.length})
        </button>
        <button type="button" role="tab" aria-selected={sub === "scan"} className={`sd-tab ${sub === "scan" ? "active" : ""}`} onClick={() => setSub("scan")}>
          Smart Bill Scanner
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && !billsData && <LoadingCard lines={5} />}

      {!error && sub === "list" && billsData && (
        <section className="sd-card">
          <div className="sd-filter-bar">
            <div className="sd-chip-row">
              {[
                ["", "All"],
                ["unpaid", "Unpaid"],
                ["overdue", "Overdue"],
                ["paid", "Paid"],
                ["void", "Void"],
              ].map(([val, label]) => (
                <button
                  key={val || "all"}
                  type="button"
                  className={`sd-chip ${statusFilter === val ? "active" : ""}`}
                  onClick={() => setStatusFilter(val)}
                >
                  {label}
                </button>
              ))}
            </div>
            <input
              className="sd-input"
              style={{ width: 240 }}
              placeholder="Search supplier or bill #..."
              value={q}
              onChange={(e) => setQ(e.target.value)}
              aria-label="Search bills"
            />
          </div>
          {bills.length === 0 ? (
            <EmptyState title="No bills match filters" detail="Create a supplier bill or clear active filters." />
          ) : (
            <div className="sd-table-wrap">
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Supplier</th>
                    <th>Due Date</th>
                    <th>Approval</th>
                    <th>Payment</th>
                    <th className="num">Amount</th>
                    <th style={{ textAlign: "right" }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {bills.map((b) => {
                    const appSt = b.approval_status || "approved";
                    return (
                      <tr key={b.id}>
                        <td>
                          <strong>{b.supplier_name}</strong>
                          <div className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>
                            {b.bill_number || `BILL-${b.id}`} · Acct {b.account_code}
                          </div>
                        </td>
                        <td>{fmtDate(b.due_date)}</td>
                        <td><Badge tone={statusTone(appSt)}>{appSt}</Badge></td>
                        <td><Badge tone={statusTone(b.is_overdue && b.status === "unpaid" ? "overdue" : b.status)}>{b.status}</Badge></td>
                        <td className="num"><strong>{fmtMoney(b.amount_cents)}</strong></td>
                        <td style={{ textAlign: "right" }}>
                          <div className="sd-chip-row" style={{ justifyContent: "flex-end" }}>
                            <button
                              type="button"
                              className="sd-btn sm"
                              onClick={() => onInspectEvidence({ entityType: "bill", entityId: b.id, label: b.bill_number || b.supplier_name })}
                            >
                              <IconTimeline size={13} /> Evidence
                            </button>
                            {b.status === "unpaid" && appSt !== "approved" && (
                              <button type="button" className="sd-btn primary sm" disabled={busy} onClick={() => approveBill(b)}>
                                <IconCheck size={13} /> Approve
                              </button>
                            )}
                            {isOwner && b.status === "unpaid" && appSt === "approved" && (
                              <button type="button" className="sd-btn emerald sm" disabled={busy} onClick={() => payBill(b)}>
                                Pay Now
                              </button>
                            )}
                            {b.status === "unpaid" && (
                              <button type="button" className="sd-btn danger sm" disabled={busy} onClick={() => voidBill(b)}>
                                Void
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {!error && sub === "recurring" && (
        <section className="sd-card">
          <div className="sd-card-head">
            <h2 className="sd-card-title">Recurring Supplier Bills</h2>
            <button
              type="button"
              className="sd-btn sm"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  const res = await api("/api/accounting/recurring-bills/run-due", { method: "POST" });
                  onToast(`Generated ${res.generated || 0} recurring supplier bill(s).`);
                  load();
                } catch (err: any) {
                  onToast(err?.message || "Failed to generate due bills.", true);
                } finally {
                  setBusy(false);
                }
              }}
            >
              Run Due Bills
            </button>
          </div>
          <div className="sd-card-body" style={{ padding: 0 }}>
            {recBills.length === 0 ? (
              <EmptyState title="No recurring bills configured" detail="Add rent, software, or retainer bills on a recurring schedule." />
            ) : (
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Supplier</th>
                    <th>Frequency</th>
                    <th>Next Due</th>
                    <th>Status</th>
                    <th className="num">Amount</th>
                    <th style={{ textAlign: "right" }}>Toggle</th>
                  </tr>
                </thead>
                <tbody>
                  {recBills.map((r) => (
                    <tr key={r.id}>
                      <td><strong>{r.supplier_name}</strong></td>
                      <td style={{ textTransform: "capitalize" }}>{r.frequency}</td>
                      <td>{fmtDate(r.next_run)}</td>
                      <td><Badge tone={r.active ? "emerald" : "muted"}>{r.active ? "active" : "paused"}</Badge></td>
                      <td className="num">{fmtMoney(r.amount_cents)}</td>
                      <td style={{ textAlign: "right" }}>
                        <button
                          type="button"
                          className="sd-btn sm"
                          onClick={async () => {
                            await api(`/api/accounting/recurring-bills/${r.id}/toggle`, {
                              method: "POST",
                              body: JSON.stringify({ active: !r.active }),
                            });
                            load();
                          }}
                        >
                          {r.active ? "Pause" : "Resume"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </section>
      )}

      {sub === "scan" && (
        <section className="sd-card">
          <div className="sd-card-head">
            <h2 className="sd-card-title">Smart Invoice / Bill Text Parser</h2>
          </div>
          <div className="sd-card-body">
            <textarea
              className="sd-textarea"
              rows={5}
              placeholder="Paste raw bill text (supplier, invoice number, total $, due date)..."
              value={scanText}
              onChange={(e) => setScanText(e.target.value)}
            />
            <div style={{ marginTop: 10, display: "flex", gap: 8 }}>
              <button
                type="button"
                className="sd-btn primary"
                disabled={!scanText.trim() || busy}
                onClick={async () => {
                  setBusy(true);
                  try {
                    const res = await api("/api/accounting/scan-bill", {
                      method: "POST",
                      body: JSON.stringify({ raw_text: scanText }),
                    });
                    setScanRes(res);
                  } catch (err: any) {
                    onToast(err?.message || "Scan failed.", true);
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                Extract Fields
              </button>
              {scanRes && (
                <button
                  type="button"
                  className="sd-btn emerald"
                  onClick={async () => {
                    await api("/api/accounting/bills", {
                      method: "POST",
                      body: JSON.stringify({
                        supplier_name: scanRes.supplier_name || "Supplier",
                        bill_number: scanRes.bill_number || "",
                        account_code: "6900",
                        issue_date: new Date().toISOString().slice(0, 10),
                        due_date: scanRes.due_date || new Date().toISOString().slice(0, 10),
                        amount_cents: scanRes.amount_cents || 1000,
                        approval_status: "pending_approval",
                        note: "Scanned bill draft",
                      }),
                    });
                    onToast("Draft supplier bill created (pending approval).");
                    setSub("list");
                    load();
                  }}
                >
                  Save as Draft Bill ({fmtMoney(scanRes.amount_cents)})
                </button>
              )}
            </div>
          </div>
        </section>
      )}

      {rbModal && (
        <Modal title="New Recurring Supplier Bill" onClose={() => setRbModal(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setBusy(true);
              try {
                await api("/api/accounting/recurring-bills", {
                  method: "POST",
                  body: JSON.stringify({
                    supplier_name: rbSup,
                    account_code: "6900",
                    amount_cents: toCents(rbAmt),
                    frequency: rbFreq,
                    next_run: rbNext,
                  }),
                });
                onToast("Recurring supplier bill added.");
                setRbModal(false);
                load();
              } catch (err: any) {
                onToast(err?.message || "Could not create recurring bill.", true);
              } finally {
                setBusy(false);
              }
            }}
          >
            <div className="sd-modal-body">
              <div className="sd-field">
                <label>Supplier Name</label>
                <input className="sd-input" required value={rbSup} onChange={(e) => setRbSup(e.target.value)} />
              </div>
              <div className="sd-form-grid">
                <div className="sd-field">
                  <label>Amount</label>
                  <input className="sd-input num" type="number" step="0.01" min="0.01" required value={rbAmt} onChange={(e) => setRbAmt(e.target.value)} />
                </div>
                <div className="sd-field">
                  <label>Frequency</label>
                  <select className="sd-select" value={rbFreq} onChange={(e) => setRbFreq(e.target.value)}>
                    <option value="weekly">Weekly</option>
                    <option value="fortnightly">Fortnightly</option>
                    <option value="monthly">Monthly</option>
                    <option value="quarterly">Quarterly</option>
                  </select>
                </div>
              </div>
              <div className="sd-field">
                <label>Next Run</label>
                <input className="sd-input" type="date" required value={rbNext} onChange={(e) => setRbNext(e.target.value)} />
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setRbModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary" disabled={busy}>Save Schedule</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}

/* ============================================================================
   PAYMENTS, REFUNDS & PROCESSOR FEES VIEW
   ============================================================================ */
export function PaymentsView({
  onToast,
  onInspectEvidence,
}: {
  onToast: (msg: string, bad?: boolean) => void;
  onInspectEvidence: (t: EvidenceTarget) => void;
}) {
  const [data, setData] = useState<any>(null);
  const [refunds, setRefunds] = useState<any[]>([]);
  const [q, setQ] = useState("");
  const [kind, setKind] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [feeModal, setFeeModal] = useState(false);
  const [prov, setProv] = useState("Stripe");
  const [grossAmt, setGrossAmt] = useState("100.00");
  const [netAmt, setNetAmt] = useState("97.95");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams({
        page: "1",
        page_size: "60",
        ...(kind ? { kind } : {}),
        ...(q.trim() ? { q: q.trim() } : {}),
      });
      const [pRes, rRes] = await Promise.all([
        api(`/api/payments?${qs.toString()}`),
        api("/api/refunds"),
      ]);
      setData(pRes);
      setRefunds(rRes?.refunds || []);
    } catch (err: any) {
      setError(err?.message || "Failed to load payments ledger.");
    } finally {
      setLoading(false);
    }
  }, [kind, q]);

  useEffect(() => {
    load();
  }, [load]);

  const items: any[] = data?.payments || [];

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Payments, Refunds &amp; Settlement Fees</h1>
          <p className="sd-page-sub">Complete inflow/refund register with processor fee journal splitting</p>
        </div>
        <div className="sd-head-actions">
          <button type="button" className="sd-btn primary" onClick={() => setFeeModal(true)}>
            <IconPlus size={14} /> Record Gateway Fee Split
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && !data && <LoadingCard lines={5} />}

      {!error && data && (
        <>
          <section className="sd-card">
            <div className="sd-filter-bar">
              <div className="sd-chip-row">
                {[["", "All"], ["payment", "Receipts"], ["refund", "Credit Refunds"]].map(([val, lbl]) => (
                  <button key={val || "all"} type="button" className={`sd-chip ${kind === val ? "active" : ""}`} onClick={() => setKind(val)}>
                    {lbl}
                  </button>
                ))}
              </div>
              <input className="sd-input" style={{ width: 240 }} placeholder="Search receipt or invoice #..." value={q} onChange={(e) => setQ(e.target.value)} />
            </div>
            {items.length === 0 ? (
              <EmptyState title="No payments found" detail="Payments appear when invoices are settled or matched." />
            ) : (
              <div className="sd-table-wrap">
                <table className="sd-table">
                  <thead>
                    <tr>
                      <th>Receipt / Date</th>
                      <th>Invoice</th>
                      <th>Method &amp; Reference</th>
                      <th>Kind</th>
                      <th className="num">Amount</th>
                      <th style={{ textAlign: "right" }}>Evidence</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((p) => (
                      <tr key={p.id}>
                        <td>
                          <strong className="mono">{p.receipt_number || `PAY-${p.id}`}</strong>
                          <div style={{ fontSize: 12, color: "var(--muted)" }}>{fmtDate(p.received_on)}</div>
                        </td>
                        <td className="mono">{p.invoice_number || `INV-${p.invoice_id}`}</td>
                        <td>
                          <span style={{ textTransform: "uppercase", fontWeight: 600 }}>{p.method}</span>{" "}
                          <span style={{ color: "var(--muted)" }}>{p.reference}</span>
                        </td>
                        <td><Badge tone={p.voided_at ? "red" : p.kind === "refund" ? "amber" : "emerald"}>{p.voided_at ? "void" : p.kind}</Badge></td>
                        <td className="num"><strong>{fmtMoney(p.amount_cents)}</strong></td>
                        <td style={{ textAlign: "right" }}>
                          <div className="sd-chip-row" style={{ justifyContent: "flex-end" }}>
                            <button
                              type="button"
                              className="sd-btn sm"
                              onClick={() => onInspectEvidence({ entityType: "payment", entityId: p.id, label: p.receipt_number || `PAY-${p.id}` })}
                            >
                              <IconTimeline size={13} /> Evidence
                            </button>
                            {!p.voided_at && (
                              <button
                                type="button"
                                className="sd-btn danger sm"
                                onClick={async () => {
                                  try {
                                    await api(`/api/payments/${p.id}/void`, { method: "POST" });
                                    onToast("Payment voided.");
                                    load();
                                  } catch (err: any) {
                                    onToast(err?.message || "Could not void payment.", true);
                                  }
                                }}
                              >
                                Void
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {refunds.length > 0 && (
            <section className="sd-card">
              <div className="sd-card-head">
                <h2 className="sd-card-title">Refund Requests &amp; Approvals ({refunds.length})</h2>
              </div>
              <div className="sd-table-wrap">
                <table className="sd-table">
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>Invoice</th>
                      <th>Reason</th>
                      <th>Status</th>
                      <th className="num">Amount</th>
                    </tr>
                  </thead>
                  <tbody>
                    {refunds.map((r) => (
                      <tr key={r.id}>
                        <td className="mono">RF-{r.id}</td>
                        <td className="mono">{r.invoice_number || `#${r.invoice_id}`}</td>
                        <td>{r.reason}</td>
                        <td><Badge tone={statusTone(r.status)}>{r.status}</Badge></td>
                        <td className="num">{fmtMoney(r.amount_cents)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}

      {feeModal && (
        <Modal title="Record Gateway Settlement & Fee Split Journal" onClose={() => setFeeModal(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                const res = await api("/api/accounting/fee-split", {
                  method: "POST",
                  body: JSON.stringify({
                    provider: prov,
                    gross_cents: toCents(grossAmt),
                    net_cents: toCents(netAmt),
                    entry_date: new Date().toISOString().slice(0, 10),
                  }),
                });
                onToast(`Fee journal posted (fee ${fmtMoney(res.fee_cents)}).`);
                setFeeModal(false);
              } catch (err: any) {
                onToast(err?.message || "Fee split failed.", true);
              }
            }}
          >
            <div className="sd-modal-body">
              <div className="sd-field">
                <label>Payment Processor</label>
                <input className="sd-input" value={prov} onChange={(e) => setProv(e.target.value)} required />
              </div>
              <div className="sd-form-grid">
                <div className="sd-field">
                  <label>Gross Customer Charge</label>
                  <input className="sd-input num" type="number" step="0.01" required value={grossAmt} onChange={(e) => setGrossAmt(e.target.value)} />
                </div>
                <div className="sd-field">
                  <label>Net Bank Settlement</label>
                  <input className="sd-input num" type="number" step="0.01" required value={netAmt} onChange={(e) => setNetAmt(e.target.value)} />
                </div>
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setFeeModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary">Post Fee Journal</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}

/* ============================================================================
   BANK RECONCILIATION & EXCEPTION CENTRE
   ============================================================================ */
export function BankRecView({
  onToast,
  onInspectEvidence,
  onExceptionsUpdated,
}: {
  onToast: (msg: string, bad?: boolean) => void;
  onInspectEvidence: (t: EvidenceTarget) => void;
  onExceptionsUpdated?: (openCount: number) => void;
}) {
  const [sub, setSub] = useState<"lines" | "exceptions" | "rules">("lines");
  const [statusFilter, setStatusFilter] = useState<"open" | "matched" | "ignored" | "all">("open");
  const [bankData, setBankData] = useState<any>(null);
  const [excData, setExcData] = useState<any>(null);
  const [rules, setRules] = useState<any[]>([]);
  const [openInvoices, setOpenInvoices] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const [excFilter, setExcFilter] = useState("all");
  const [excTarget, setExcTarget] = useState<{ exc: any; nextStatus: "in_review" | "resolved" | "dismissed" } | null>(null);
  const [excNote, setExcNote] = useState("Verified and reconciled");
  const [settleLine, setSettleLine] = useState<any>(null);
  const [settleInvId, setSettleInvId] = useState("");
  const [settleFee, setSettleFee] = useState("2.00");

  const [codeLine, setCodeLine] = useState<any>(null);
  const [codeSupplier, setCodeSupplier] = useState("");
  const [codeCategory, setCodeCategory] = useState("other");

  const [ruleModal, setRuleModal] = useState(false);
  const [rulePattern, setRulePattern] = useState("");
  const [ruleAcct, setRuleAcct] = useState("6900");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [bk, ex, ac, invRes] = await Promise.all([
        api(`/api/bank/lines?status=${statusFilter}`),
        api("/api/accounting/exceptions"),
        api("/api/accounting/overview"),
        api("/api/invoices?status=awaiting&page=1&page_size=60"),
      ]);
      setBankData(bk);
      setExcData(ex);
      setRules(ac?.bank_rules || []);
      setOpenInvoices((invRes?.invoices || []).filter((i: any) => i.balance_cents > 0 && !i.voided_at));
      onExceptionsUpdated?.(ex?.open_count || 0);
    } catch (err: any) {
      setError(err?.message || "Failed to load bank reconciliation data.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, onExceptionsUpdated]);

  useEffect(() => {
    load();
  }, [load]);

  async function uploadCsv(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    try {
      const raw = await file.text();
      const res = await api(`/api/bank/import?filename=${encodeURIComponent(file.name)}`, {
        method: "POST",
        headers: { "Content-Type": "text/csv" },
        body: raw,
      });
      onToast(`Imported ${res.added} line(s), skipped ${res.skipped} duplicate(s).`);
      load();
    } catch (err: any) {
      onToast(err?.message || "Bank CSV import failed.", true);
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  }

  function openResolveModal(exc: any, nextStatus: "in_review" | "resolved" | "dismissed") {
    setExcTarget({ exc, nextStatus });
    setExcNote(exc.resolution_note || "Verified and reconciled");
  }

  async function submitResolveExc(e: React.FormEvent) {
    e.preventDefault();
    if (!excTarget) return;
    setBusy(true);
    try {
      await api(`/api/accounting/exceptions/${encodeURIComponent(excTarget.exc.key)}/resolve`, {
        method: "POST",
        body: JSON.stringify({ status: excTarget.nextStatus, resolution_note: excNote }),
      });
      onToast(`Exception marked ${excTarget.nextStatus}.`);
      setExcTarget(null);
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not update exception.", true);
    } finally {
      setBusy(false);
    }
  }

  const lines: any[] = bankData?.lines || [];
  const fhealth = excData?.feed_health;
  const exceptions: any[] = (excData?.exceptions || []).filter(
    (e: any) => excFilter === "all" || e.category === excFilter
  );

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Bank Reconciliation &amp; Exception Centre</h1>
          <p className="sd-page-sub">Explainable statement matching, split fee settlements, CSV feeds, and control exception queue</p>
        </div>
        <div className="sd-head-actions">
          <label className="sd-btn" style={{ cursor: "pointer" }}>
            Import CSV Statement
            <input type="file" accept=".csv,text/csv" hidden onChange={uploadCsv} />
          </label>
          <button
            type="button"
            className="sd-btn primary"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                const res = await api("/api/bank/auto", { method: "POST" });
                onToast(`Auto-matched ${res.matched || 0} unambiguous statement line(s).`);
                load();
              } catch (err: any) {
                onToast(err?.message || "Auto-match failed.", true);
              } finally {
                setBusy(false);
              }
            }}
          >
            Run Auto-Reconcile
          </button>
        </div>
      </div>

      {fhealth?.stale && (
        <StaleBanner
          title="Bank Feed Freshness Alert"
          detail={`${fhealth.stale_reason}. Australian Open Banking (CDR) requires formal accreditation — upload your bank CSV above to keep reconciliation current.`}
        />
      )}

      {fhealth && (
        <div className="sd-kpi-grid">
          <div className="sd-kpi-card" style={{ cursor: "default" }}>
            <span className="sd-label">Reconciliation Health</span>
            <span className="sd-kpi-val" style={{ color: "var(--emerald)" }}>{fhealth.health_score}/100</span>
            <span className="sd-kpi-sub">{fhealth.match_rate_pct}% statement lines matched</span>
          </div>
          <div className="sd-kpi-card" style={{ cursor: "default" }}>
            <span className="sd-label">Open Exceptions</span>
            <span className="sd-kpi-val" style={{ color: excData?.open_count ? "var(--amber)" : "var(--emerald)" }}>
              {excData?.open_count ?? 0}
            </span>
            <span className="sd-kpi-sub">{excData?.total_count ?? 0} total exceptions tracked</span>
          </div>
          <div className="sd-kpi-card" style={{ cursor: "default" }}>
            <span className="sd-label">Open Lines</span>
            <span className="sd-kpi-val">{bankData?.counts?.open ?? 0}</span>
            <span className="sd-kpi-sub">{bankData?.counts?.matched ?? 0} matched · {bankData?.counts?.ignored ?? 0} ignored</span>
          </div>
          <div className="sd-kpi-card" style={{ cursor: "default" }}>
            <span className="sd-label">Latest Statement Import</span>
            <span className="sd-kpi-val" style={{ fontSize: 16 }}>
              {fhealth.latest_import_filename || "No CSV imported"}
            </span>
            <span className="sd-kpi-sub">Latest posted line: {fhealth.latest_posted_on || "—"}</span>
          </div>
        </div>
      )}

      <div className="sd-tabs" role="tablist">
        <button type="button" role="tab" aria-selected={sub === "lines"} className={`sd-tab ${sub === "lines" ? "active" : ""}`} onClick={() => setSub("lines")}>
          Statement Lines ({bankData?.counts?.open ?? 0} open)
        </button>
        <button type="button" role="tab" aria-selected={sub === "exceptions"} className={`sd-tab ${sub === "exceptions" ? "active" : ""}`} onClick={() => setSub("exceptions")}>
          Exception Centre ({excData?.open_count ?? 0})
        </button>
        <button type="button" role="tab" aria-selected={sub === "rules"} className={`sd-tab ${sub === "rules" ? "active" : ""}`} onClick={() => setSub("rules")}>
          Matching Rules ({rules.length})
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && !bankData && <LoadingCard lines={5} />}

      {!error && sub === "lines" && bankData && (
        <section className="sd-card">
          <div className="sd-filter-bar">
            <div className="sd-chip-row">
              {(["open", "matched", "ignored", "all"] as const).map((st) => (
                <button key={st} type="button" className={`sd-chip ${statusFilter === st ? "active" : ""}`} onClick={() => setStatusFilter(st)}>
                  {st}
                </button>
              ))}
            </div>
          </div>

          {lines.length === 0 ? (
            <EmptyState title="No bank lines in this view" detail="Upload a bank CSV statement or switch filters." />
          ) : (
            <div className="sd-table-wrap">
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Posted / Description</th>
                    <th>Status</th>
                    <th>Match Candidate</th>
                    <th className="num">Amount</th>
                    <th style={{ textAlign: "right" }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {lines.map((l) => {
                    const topSug = l.suggestions?.[0];
                    return (
                      <tr key={l.id}>
                        <td>
                          <strong>{l.description || "Bank line"}</strong>
                          <div style={{ fontSize: 12, color: "var(--muted)" }}>
                            {fmtDate(l.posted_on)} · Ref: {l.reference || "—"}
                          </div>
                        </td>
                        <td><Badge tone={statusTone(l.status)}>{l.status}</Badge></td>
                        <td>
                          {topSug ? (
                            <span style={{ fontSize: 12.5, color: "var(--accent)" }}>
                              {topSug.label || `${topSug.kind} #${topSug.id}`}
                            </span>
                          ) : l.match_kind ? (
                            <span style={{ fontSize: 12.5 }}>{l.match_kind} #{l.match_id}</span>
                          ) : (
                            <span style={{ fontSize: 12.5, color: "var(--muted)" }}>{l.supplier_guess || "Manual coding"}</span>
                          )}
                        </td>
                        <td className="num" style={{ color: l.amount_cents >= 0 ? "var(--emerald)" : "var(--ink)" }}>
                          <strong>{fmtMoney(l.amount_cents)}</strong>
                        </td>
                        <td style={{ textAlign: "right" }}>
                          <div className="sd-chip-row" style={{ justifyContent: "flex-end" }}>
                            <button
                              type="button"
                              className="sd-btn sm"
                              onClick={() => onInspectEvidence({ entityType: "bank_line", entityId: l.id, label: l.description || `Line #${l.id}` })}
                            >
                              <IconTimeline size={13} /> Evidence
                            </button>
                            {l.status === "open" && topSug && (
                              <button
                                type="button"
                                className="sd-btn emerald sm"
                                disabled={busy}
                                onClick={async () => {
                                  await api(`/api/bank/lines/${l.id}/match`, {
                                    method: "POST",
                                    body: JSON.stringify({ kind: topSug.kind, id: topSug.id }),
                                  });
                                  onToast("Matched bank line.");
                                  load();
                                }}
                              >
                                Match Suggestion
                              </button>
                            )}
                            {l.status === "open" && l.amount_cents > 0 && (
                              <button
                                type="button"
                                className="sd-btn sm"
                                onClick={() => {
                                  setSettleLine(l);
                                  setSettleInvId(openInvoices[0]?.id ? String(openInvoices[0].id) : "");
                                }}
                              >
                                Split Fee Match
                              </button>
                            )}
                            {l.status === "open" && l.amount_cents < 0 && (
                              <button
                                type="button"
                                className="sd-btn sm"
                                onClick={() => {
                                  setCodeLine(l);
                                  setCodeSupplier(l.supplier_guess || "Supplier");
                                  setCodeCategory("other");
                                }}
                              >
                                Code Expense
                              </button>
                            )}
                            {l.status === "open" && (
                              <button
                                type="button"
                                className="sd-btn sm"
                                onClick={async () => {
                                  await api(`/api/bank/lines/${l.id}/ignore`, { method: "POST" });
                                  load();
                                }}
                              >
                                Ignore
                              </button>
                            )}
                            {l.status !== "open" && (
                              <button
                                type="button"
                                className="sd-btn sm"
                                onClick={async () => {
                                  await api(`/api/bank/lines/${l.id}/undo`, { method: "POST" });
                                  onToast("Bank match undone.");
                                  load();
                                }}
                              >
                                Undo
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {!error && sub === "exceptions" && excData && (
        <section className="sd-card">
          <div className="sd-filter-bar">
            <div className="sd-chip-row">
              <button type="button" className={`sd-chip ${excFilter === "all" ? "active" : ""}`} onClick={() => setExcFilter("all")}>
                All ({excData.total_count})
              </button>
              {Object.entries(excData.by_category || {}).map(([cat, cnt]: [string, any]) => (
                <button key={cat} type="button" className={`sd-chip ${excFilter === cat ? "active" : ""}`} onClick={() => setExcFilter(cat)}>
                  {cat.replace(/_/g, " ")} ({cnt})
                </button>
              ))}
            </div>
          </div>

          {exceptions.length === 0 ? (
            <EmptyState title="No reconciliation exceptions detected" detail="All 9 statement, duplicate, settlement, and timing checks passed." />
          ) : (
            <div style={{ display: "grid", gap: 10, padding: 16 }}>
              {exceptions.map((exc) => (
                <div key={exc.key} style={{ border: "1px solid var(--line)", borderRadius: 10, padding: 14, background: "var(--surface-2)" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
                    <div>
                      <div className="sd-chip-row" style={{ marginBottom: 4 }}>
                        <Badge tone={statusTone(exc.severity)}>{exc.severity}</Badge>
                        <Badge tone={statusTone(exc.status)}>{exc.status}</Badge>
                        <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>{exc.category}</span>
                      </div>
                      <strong style={{ fontSize: 14.5 }}>{exc.title}</strong>
                    </div>
                    <div className="sd-chip-row">
                      {exc.entity_id && exc.entity_type && (
                        <button
                          type="button"
                          className="sd-btn sm"
                          onClick={() => onInspectEvidence({ entityType: exc.entity_type, entityId: Number(exc.entity_id), label: exc.title })}
                        >
                          <IconTimeline size={13} /> Evidence
                        </button>
                      )}
                      {exc.status !== "resolved" && (
                        <button type="button" className="sd-btn emerald sm" disabled={busy} onClick={() => openResolveModal(exc, "resolved")}>
                          <IconCheck size={13} /> Resolve
                        </button>
                      )}
                      {exc.status === "open" && (
                        <button type="button" className="sd-btn sm" disabled={busy} onClick={() => openResolveModal(exc, "dismissed")}>
                          Dismiss
                        </button>
                      )}
                    </div>
                  </div>
                  <p style={{ margin: "6px 0", fontSize: 13 }}>{exc.reason}</p>
                  <div style={{ fontSize: 12.5, color: "var(--muted)", display: "flex", flexWrap: "wrap", gap: 14 }}>
                    <span><strong>Owner:</strong> {exc.owner_name || "Owner"}</span>
                    <span><strong>Recommended:</strong> {exc.recommended_action}</span>
                    {exc.amount_cents > 0 && <span><strong>Amount:</strong> {fmtMoney(exc.amount_cents)}</span>}
                    {exc.resolved_by_name && (
                      <span><strong>Resolved by:</strong> {exc.resolved_by_name} ({fmtDateTime(exc.resolved_at)}) — {exc.resolution_note}</span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {!error && sub === "rules" && (
        <section className="sd-card">
          <div className="sd-card-head">
            <h2 className="sd-card-title">Automated Statement Coding Rules</h2>
            <div className="sd-head-actions">
              <button
                type="button"
                className="sd-btn sm"
                onClick={async () => {
                  const res = await api("/api/accounting/bank-rules/apply", { method: "POST" });
                  onToast(`Applied rules to ${res.applied || 0} open statement line(s).`);
                  load();
                }}
              >
                Apply Rules
              </button>
              <button type="button" className="sd-btn primary sm" onClick={() => setRuleModal(true)}>
                <IconPlus size={13} /> Add Rule
              </button>
            </div>
          </div>
          <div className="sd-card-body" style={{ padding: 0 }}>
            {rules.length === 0 ? (
              <EmptyState title="No bank rules yet" detail="Add substring rules to automatically code recurring supplier charges." />
            ) : (
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Description Contains</th>
                    <th>Category</th>
                    <th>Account</th>
                    <th style={{ textAlign: "right" }}>Delete</th>
                  </tr>
                </thead>
                <tbody>
                  {rules.map((r) => (
                    <tr key={r.id}>
                      <td><strong className="mono">{r.pattern}</strong></td>
                      <td>{r.category}</td>
                      <td className="mono">{r.account_code}</td>
                      <td style={{ textAlign: "right" }}>
                        <button
                          type="button"
                          className="sd-btn danger sm"
                          onClick={async () => {
                            await api(`/api/accounting/bank-rules/${r.id}`, { method: "DELETE" });
                            load();
                          }}
                        >
                          Remove
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </section>
      )}

      {settleLine && (
        <Modal title="Split Settlement — Gross Invoice + Merchant Fee" onClose={() => setSettleLine(null)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setBusy(true);
              try {
                await api(`/api/bank/lines/${settleLine.id}/settlement`, {
                  method: "POST",
                  body: JSON.stringify({
                    invoice_id: Number(settleInvId),
                    fee_cents: toCents(settleFee),
                    provider: "Stripe",
                  }),
                });
                onToast("Split settlement recorded (payment + fee journal).");
                setSettleLine(null);
                load();
              } catch (err: any) {
                onToast(err?.message || "Split settlement failed.", true);
              } finally {
                setBusy(false);
              }
            }}
          >
            <div className="sd-modal-body">
              <p style={{ marginTop: 0, fontSize: 13 }}>
                Statement net deposit: <strong>{fmtMoney(settleLine.amount_cents)}</strong> ({settleLine.description})
              </p>
              <div className="sd-field">
                <label>Invoice</label>
                <select className="sd-select" value={settleInvId} onChange={(e) => setSettleInvId(e.target.value)} required>
                  {openInvoices.map((i) => (
                    <option key={i.id} value={i.id}>
                      {i.number} — Due {fmtMoney(i.balance_cents)}
                    </option>
                  ))}
                </select>
              </div>
              <div className="sd-field">
                <label>Processor Fee Deducted</label>
                <input className="sd-input num" type="number" step="0.01" min="0" value={settleFee} onChange={(e) => setSettleFee(e.target.value)} required />
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setSettleLine(null)}>Cancel</button>
              <button type="submit" className="sd-btn emerald" disabled={busy}>Record Split Settlement</button>
            </div>
          </form>
        </Modal>
      )}

      {codeLine && (
        <Modal title="Code Bank Outflow as Expense" onClose={() => setCodeLine(null)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setBusy(true);
              try {
                await api(`/api/bank/lines/${codeLine.id}/expense`, {
                  method: "POST",
                  body: JSON.stringify({ supplier: codeSupplier, category: codeCategory, includes_tax: true }),
                });
                onToast("Bank outflow coded as expense.");
                setCodeLine(null);
                load();
              } catch (err: any) {
                onToast(err?.message || "Could not code expense.", true);
              } finally {
                setBusy(false);
              }
            }}
          >
            <div className="sd-modal-body">
              <div className="sd-field">
                <label>Supplier</label>
                <input className="sd-input" required value={codeSupplier} onChange={(e) => setCodeSupplier(e.target.value)} />
              </div>
              <div className="sd-field">
                <label>Category</label>
                <select className="sd-select" value={codeCategory} onChange={(e) => setCodeCategory(e.target.value)}>
                  {VALID_EXPENSE_CATEGORIES.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                </select>
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setCodeLine(null)}>Cancel</button>
              <button type="submit" className="sd-btn primary" disabled={busy}>Save &amp; Match</button>
            </div>
          </form>
        </Modal>
      )}

      {excTarget && (
        <Modal title={`Resolve Exception — ${excTarget.exc.title}`} onClose={() => setExcTarget(null)}>
          <form onSubmit={submitResolveExc}>
            <div className="sd-modal-body">
              <p style={{ marginTop: 0, fontSize: 13 }}>{excTarget.exc.reason}</p>
              <div className="sd-field">
                <label>Resolution Note</label>
                <input
                  className="sd-input"
                  required
                  value={excNote}
                  onChange={(e) => setExcNote(e.target.value)}
                />
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setExcTarget(null)}>Cancel</button>
              <button type="submit" className="sd-btn emerald" disabled={busy}>
                Confirm {excTarget.nextStatus}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {ruleModal && (
        <Modal title="Create Automated Bank Rule" onClose={() => setRuleModal(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await api("/api/accounting/bank-rules", {
                method: "POST",
                body: JSON.stringify({
                  pattern: rulePattern,
                  supplier: rulePattern,
                  category: "other",
                  account_code: ruleAcct,
                }),
              });
              onToast("Bank rule created.");
              setRuleModal(false);
              load();
            }}
          >
            <div className="sd-modal-body">
              <div className="sd-field">
                <label>Narrative Contains (substring)</label>
                <input className="sd-input" required value={rulePattern} onChange={(e) => setRulePattern(e.target.value)} placeholder="e.g. XERO or CLOUD" />
              </div>
              <div className="sd-field">
                <label>Expense Account Code</label>
                <input className="sd-input mono" required value={ruleAcct} onChange={(e) => setRuleAcct(e.target.value)} />
              </div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setRuleModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary">Save Rule</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}

/* ============================================================================
   EXPENSES VIEW
   ============================================================================ */
export function ExpensesView({
  onOpenModal,
  onToast,
  onInspectEvidence,
  refreshKey,
}: {
  onOpenModal: (kind: "invoice" | "bill" | "expense") => void;
  onToast: (msg: string, bad?: boolean) => void;
  onInspectEvidence: (t: EvidenceTarget) => void;
  refreshKey: number;
}) {
  const [data, setData] = useState<any>(null);
  const [catFilter, setCatFilter] = useState("");
  const [q, setQ] = useState("");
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
        ...(catFilter ? { category: catFilter } : {}),
        ...(q.trim() ? { q: q.trim() } : {}),
      });
      const res = await api(`/api/expenses?${qs.toString()}`);
      setData(res);
    } catch (err: any) {
      setError(err?.message || "Failed to load expenses.");
    } finally {
      setLoading(false);
    }
  }, [page, catFilter, q]);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  async function uploadReceipt(expenseId: number, file: File) {
    try {
      const buf = await file.arrayBuffer();
      await api(`/api/expenses/${expenseId}/receipt`, {
        method: "PUT",
        headers: { "Content-Type": file.type || "image/png" },
        body: buf,
      });
      onToast("Receipt attached.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Receipt upload failed.", true);
    }
  }

  const list: any[] = data?.expenses || [];

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Expenses &amp; Receipt Capture</h1>
          <p className="sd-page-sub">Track operating spend, GST input credits, and attach evidentiary receipts</p>
        </div>
        <div className="sd-head-actions">
          <a className="sd-btn" href="/api/expenses/csv" download>
            <IconDownload size={14} /> Export CSV
          </a>
          <button type="button" className="sd-btn primary" onClick={() => onOpenModal("expense")}>
            <IconPlus size={14} /> Record Expense
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && !data && <LoadingCard lines={5} />}

      {!error && data && (
        <section className="sd-card">
          <div className="sd-filter-bar">
            <select className="sd-select" style={{ width: 220 }} value={catFilter} onChange={(e) => { setCatFilter(e.target.value); setPage(1); }} aria-label="Filter expense category">
              <option value="">All Categories</option>
              {VALID_EXPENSE_CATEGORIES.map(([k, lbl]) => <option key={k} value={k}>{lbl}</option>)}
            </select>
            <input className="sd-input" style={{ width: 240 }} placeholder="Search supplier or description..." value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
          </div>
          {list.length === 0 ? (
            <EmptyState title="No expenses recorded" detail="Add an expense or import and code bank statement outflows." />
          ) : (
            <div className="sd-table-wrap">
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Date / Supplier</th>
                    <th>Category</th>
                    <th>Receipt</th>
                    <th className="num">Tax</th>
                    <th className="num">Amount</th>
                    <th style={{ textAlign: "right" }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {list.map((ex) => (
                    <tr key={ex.id}>
                      <td>
                        <strong>{ex.supplier || "Supplier"}</strong>
                        <div style={{ fontSize: 12, color: "var(--muted)" }}>{fmtDate(ex.spent_on)} · {ex.description}</div>
                      </td>
                      <td><Badge tone="muted">{ex.category}</Badge></td>
                      <td>
                        {ex.receipt_url ? (
                          <a href={ex.receipt_url} target="_blank" rel="noreferrer">View Receipt</a>
                        ) : (
                          <label style={{ cursor: "pointer", color: "var(--accent)", fontSize: 12.5, fontWeight: 600 }}>
                            Attach Image
                            <input
                              type="file"
                              accept="image/png,image/jpeg,image/webp"
                              hidden
                              onChange={(e) => { const f = e.target.files?.[0]; if (f) uploadReceipt(ex.id, f); }}
                            />
                          </label>
                        )}
                      </td>
                      <td className="num">{fmtMoney(ex.tax_cents)}</td>
                      <td className="num"><strong>{fmtMoney(ex.amount_cents)}</strong></td>
                      <td style={{ textAlign: "right" }}>
                        <div className="sd-chip-row" style={{ justifyContent: "flex-end" }}>
                          <button
                            type="button"
                            className="sd-btn sm"
                            onClick={() => onInspectEvidence({ entityType: "expense", entityId: ex.id, label: ex.supplier || `Expense #${ex.id}` })}
                          >
                            <IconTimeline size={13} /> Evidence
                          </button>
                          <button
                            type="button"
                            className="sd-btn danger sm"
                            onClick={async () => {
                              await api(`/api/expenses/${ex.id}`, { method: "DELETE" });
                              onToast("Expense voided.");
                              load();
                            }}
                          >
                            Void
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
