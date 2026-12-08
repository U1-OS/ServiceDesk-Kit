import React, { useEffect, useRef, useState } from "react";
import { api, fmtMoney, toCents } from "../api";
import { IconClose, IconPlus } from "../components/Icons";
import { Modal } from "../components/Modal";

export function BusinessPage({
  initialSub = "invoices",
  isOwner = false,
  onOpenModal,
  onToast,
  refreshKey,
}: {
  initialSub?: string;
  isOwner?: boolean;
  onOpenModal: (kind: "invoice" | "bill" | "expense") => void;
  onToast: (msg: string, bad?: boolean) => void;
  refreshKey: number;
}) {
  const [sub, setSub] = useState(initialSub);
  const [invFilter, setInvFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [invoices, setInvoices] = useState<any[]>([]);
  const [acct, setAcct] = useState<any>(null);
  const [adv, setAdv] = useState<any>(null);
  const [expensesList, setExpensesList] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  // Detail & action modals
  const [selectedInv, setSelectedInv] = useState<any>(null);
  const [payInv, setPayInv] = useState<any>(null);
  const [payAmt, setPayAmt] = useState("");
  const [payMethod, setPayMethod] = useState("bank");
  const [payRef, setPayRef] = useState("");
  const [voidTarget, setVoidTarget] = useState<any>(null);
  const [payBillTarget, setPayBillTarget] = useState<any>(null);
  const [quoteModal, setQuoteModal] = useState(false);
  const [signQuoteTarget, setSignQuoteTarget] = useState<any>(null);
  const [poModal, setPoModal] = useState(false);
  const [invItemModal, setInvItemModal] = useState(false);
  const [busy, setBusy] = useState(false);

  // Quote & PO & Inventory form state
  const todayIso = new Date().toISOString().slice(0, 10);
  const [qClientId, setQClientId] = useState("");
  const [qTitle, setQTitle] = useState("");
  const [qAmt, setQAmt] = useState("");
  const [signerName, setSignerName] = useState("");
  const sigRef = useRef<HTMLCanvasElement>(null);
  const drawingRef = useRef(false);
  const lastPosRef = useRef<[number, number]>([0, 0]);

  const [poSup, setPoSup] = useState("");
  const [poAmt, setPoAmt] = useState("");
  const [poNotes, setPoNotes] = useState("");

  const [skuCode, setSkuCode] = useState("");
  const [skuName, setSkuName] = useState("");
  const [skuSell, setSkuSell] = useState("");
  const [skuQty, setSkuQty] = useState("10");

  useEffect(() => {
    setSub(initialSub);
  }, [initialSub]);

  async function load() {
    setLoading(true);
    try {
      const [invRes, acRes, adRes, expRes] = await Promise.all([
        api("/api/invoices").catch(() => ({ invoices: [] })),
        api("/api/accounting/overview").catch(() => null),
        api("/api/accounting/advanced").catch(() => null),
        api("/api/expenses").catch(() => ({ expenses: [] })),
      ]);
      setInvoices(invRes?.invoices || []);
      setAcct(acRes);
      setAdv(adRes);
      setExpensesList(expRes?.expenses || []);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [refreshKey]);

  async function approveInvoice(inv: any) {
    setBusy(true);
    try {
      const res = await api(`/api/invoices/${inv.id}/approve`, { method: "POST" });
      onToast(`Invoice ${res.number || ""} approved.`);
      setSelectedInv(null);
      load();
    } catch (err: any) {
      onToast(err?.message || "Approve failed.", true);
    } finally {
      setBusy(false);
    }
  }

  async function sendInvoice(inv: any) {
    setBusy(true);
    try {
      await api(`/api/invoices/${inv.id}/send`, { method: "POST" });
      onToast(`Invoice ${inv.number || ""} issued.`);
      setSelectedInv(null);
      load();
    } catch (err: any) {
      onToast(err?.message || "Send failed.", true);
    } finally {
      setBusy(false);
    }
  }

  async function submitRecordPayment(e: React.FormEvent) {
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
          received_on: todayIso,
        }),
      });
      onToast(`Payment recorded on ${payInv.number || `INV-${payInv.id}`}.`);
      setPayInv(null);
      setPayRef("");
      setSelectedInv(null);
      load();
    } catch (err: any) {
      onToast(err?.message || "Payment failed.", true);
    } finally {
      setBusy(false);
    }
  }

  async function confirmVoidInvoice() {
    if (!voidTarget) return;
    setBusy(true);
    try {
      await api(`/api/invoices/${voidTarget.id}/void`, { method: "POST" });
      onToast(`Voided ${voidTarget.number || `INV-${voidTarget.id}`}.`);
      setVoidTarget(null);
      setSelectedInv(null);
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not void invoice.", true);
    } finally {
      setBusy(false);
    }
  }

  async function confirmPayBill() {
    if (!payBillTarget) return;
    setBusy(true);
    try {
      await api(`/api/accounting/bills/${payBillTarget.id}/pay`, {
        method: "POST",
        body: JSON.stringify({ method: "bank", reference: payBillTarget.bill_number || `BILL-${payBillTarget.id}` }),
      });
      onToast(`Paid bill for ${payBillTarget.supplier_name}.`);
      setPayBillTarget(null);
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not pay bill.", true);
    } finally {
      setBusy(false);
    }
  }

  async function submitQuote(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const fid = Number(qClientId || acct?.clients?.[0]?.id || 0);
      await api("/api/accounting/quotes", {
        method: "POST",
        body: JSON.stringify({
          family_id: fid,
          title: qTitle,
          description: qTitle,
          amount_cents: toCents(qAmt),
          valid_until: todayIso,
        }),
      });
      onToast("Quote created.");
      setQuoteModal(false);
      setQTitle("");
      setQAmt("");
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not create quote.", true);
    } finally {
      setBusy(false);
    }
  }

  async function submitQuoteSignature(e: React.FormEvent) {
    e.preventDefault();
    if (!signQuoteTarget || !sigRef.current) return;
    setBusy(true);
    try {
      const png = sigRef.current.toDataURL("image/png");
      await api(`/api/accounting/quotes/${signQuoteTarget.id}/sign`, {
        method: "POST",
        body: JSON.stringify({ signer_name: signerName, signature_data: png }),
      });
      onToast(`${signQuoteTarget.quote_number} signed & accepted.`);
      setSignQuoteTarget(null);
      setSignerName("");
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not save signature.", true);
    } finally {
      setBusy(false);
    }
  }

  async function convertQuote(id: number) {
    try {
      await api(`/api/accounting/quotes/${id}/convert`, { method: "POST" });
      onToast("Quote converted to invoice.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Conversion failed.", true);
    }
  }

  async function submitPo(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api("/api/accounting/purchase-orders", {
        method: "POST",
        body: JSON.stringify({
          supplier: poSup,
          issue_date: todayIso,
          expected_date: todayIso,
          amount_cents: toCents(poAmt),
          notes: poNotes,
        }),
      });
      onToast("Purchase order created.");
      setPoModal(false);
      setPoSup("");
      setPoAmt("");
      setPoNotes("");
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not create PO.", true);
    } finally {
      setBusy(false);
    }
  }

  async function convertPO(id: number) {
    try {
      const res = await api(`/api/accounting/purchase-orders/${id}/convert`, { method: "POST" });
      onToast(`Purchase order converted to Supplier Bill #${res.bill_id}.`);
      load();
    } catch (err: any) {
      onToast(err?.message || "Conversion failed.", true);
    }
  }

  async function submitInventory(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api("/api/accounting/inventory", {
        method: "POST",
        body: JSON.stringify({
          sku: skuCode,
          name: skuName,
          sell_cents: toCents(skuSell),
          cost_cents: 0,
          qty_on_hand: Number(skuQty || 0),
          reorder_level: 5,
        }),
      });
      onToast(`Added SKU ${skuCode}.`);
      setInvItemModal(false);
      setSkuCode("");
      setSkuName("");
      setSkuSell("");
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not add SKU.", true);
    } finally {
      setBusy(false);
    }
  }

  async function adjustStock(id: number, delta: number) {
    try {
      await api(`/api/accounting/inventory/${id}/adjust`, {
        method: "POST",
        body: JSON.stringify({ delta }),
      });
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not adjust stock.", true);
    }
  }

  const clientNameOf = (inv: any) =>
    `${inv.client_first_name || ""} ${inv.client_last_name || ""}`.trim() || inv.family_name || "Client";

  const pillTone = (ps: string) =>
    ps === "paid" ? "good" : ps === "overdue" ? "bad" : ps === "partial" ? "warn" : ps === "void" ? "" : "blue";

  const q = query.trim().toLowerCase();
  const filteredInvoices = invoices.filter((i) => {
    const ps = i.payment_status || i.status || "unpaid";
    if (invFilter !== "all" && ps !== invFilter) return false;
    if (!q) return true;
    return (
      String(i.number || `INV-${i.id}`).toLowerCase().includes(q) ||
      String(i.description || "").toLowerCase().includes(q) ||
      clientNameOf(i).toLowerCase().includes(q)
    );
  });

  const bills: any[] = acct?.bills || [];
  const quotes: any[] = acct?.quotes || [];
  const pos: any[] = adv?.purchase_orders || [];
  const inventory: any[] = acct?.inventory || [];

  return (
    <div>
      <div className="x-page-head">
        <div>
          <h1>Business</h1>
          <p className="x-page-sub">Sales invoices, quotes, supplier bills, expenses, purchase orders &amp; inventory</p>
        </div>
        <div className="x-head-actions">
          <button type="button" className="x-btn" onClick={() => onOpenModal("expense")}>
            <IconPlus size={14} /> Expense
          </button>
          <button type="button" className="x-btn" onClick={() => onOpenModal("bill")}>
            <IconPlus size={14} /> New Bill
          </button>
          <button type="button" className="x-btn primary" onClick={() => onOpenModal("invoice")}>
            <IconPlus size={14} /> New Invoice
          </button>
        </div>
      </div>

      <div className="x-tabs" role="tablist">
        {[
          ["invoices", `Invoices (${invoices.length})`],
          ["quotes", `Quotes (${quotes.length})`],
          ["bills", `Bills to Pay (${bills.length})`],
          ["expenses", `Expenses (${expensesList.length})`],
          ["pos", `Purchase Orders (${pos.length})`],
          ["inventory", `Inventory (${inventory.length})`],
        ].map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={sub === id}
            className={`x-tab ${sub === id ? "active" : ""}`}
            onClick={() => setSub(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="x-card"><div className="x-card-body"><div className="x-skel" style={{ height: 140 }} /></div></div>
      ) : sub === "invoices" ? (
        <section className="x-card">
          <div className="x-card-head">
            <div className="x-seg" role="group" aria-label="Invoice filter">
              {["all", "draft", "unpaid", "partial", "overdue", "paid"].map((f) => (
                <button key={f} type="button" className={invFilter === f ? "active" : ""} onClick={() => setInvFilter(f)}>
                  {f === "all" ? "All" : f[0].toUpperCase() + f.slice(1)}
                </button>
              ))}
            </div>
            <input
              className="x-input"
              style={{ maxWidth: 260, height: 32 }}
              placeholder="Search invoice # or client..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
          <div className="x-table-wrap">
            <table className="x-table">
              <thead>
                <tr>
                  <th>Invoice</th>
                  <th>Customer</th>
                  <th>Due Date</th>
                  <th>Status</th>
                  <th className="num">Paid / Balance</th>
                  <th className="num">Total</th>
                  <th className="num">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredInvoices.length === 0 ? (
                  <tr>
                    <td colSpan={7}>
                      <div className="x-empty">
                        <strong>No invoices match this filter</strong>
                        <p className="x-label" style={{ marginBottom: 10 }}>Create and issue a tax invoice to get started.</p>
                        <button type="button" className="x-btn primary sm" onClick={() => onOpenModal("invoice")}>+ New Invoice</button>
                      </div>
                    </td>
                  </tr>
                ) : (
                  filteredInvoices.map((inv) => {
                    const ps = inv.payment_status || inv.status;
                    return (
                      <tr key={inv.id}>
                        <td>
                          <button type="button" style={{ border: 0, background: "transparent", color: "var(--brand)", fontWeight: 700, cursor: "pointer", padding: 0 }} className="mono" onClick={() => setSelectedInv(inv)}>
                            {inv.number || `DRAFT-${inv.id}`}
                          </button>
                        </td>
                        <td>
                          <strong>{clientNameOf(inv)}</strong>
                          <div className="x-label">{inv.description}</div>
                        </td>
                        <td>{inv.due_date || "—"}</td>
                        <td><span className={`x-pill ${pillTone(ps)}`}>{ps}</span></td>
                        <td className="num">
                          <span className="x-label">{fmtMoney(inv.paid_cents)} / </span>
                          <strong>{fmtMoney(inv.balance_cents)}</strong>
                        </td>
                        <td className="num"><strong>{fmtMoney(inv.amount_cents)}</strong></td>
                        <td className="num">
                          <div className="x-row-actions">
                            {ps === "draft" && (
                              <button type="button" className="x-btn sm primary" disabled={busy} onClick={() => approveInvoice(inv)}>
                                Approve
                              </button>
                            )}
                            {inv.status === "approved" && (
                              <button type="button" className="x-btn sm" disabled={busy} onClick={() => sendInvoice(inv)}>
                                Send
                              </button>
                            )}
                            {(ps === "unpaid" || ps === "partial" || ps === "overdue") && (
                              <button
                                type="button"
                                className="x-btn sm primary"
                                onClick={() => {
                                  setPayInv(inv);
                                  setPayAmt(((inv.balance_cents || 0) / 100).toFixed(2));
                                }}
                              >
                                Record Payment
                              </button>
                            )}
                            <a className="x-btn sm" href={`/invoices/${inv.id}/print`} target="_blank" rel="noopener">
                              Print
                            </a>
                            {ps !== "void" && ps !== "paid" && (
                              <button type="button" className="x-btn sm danger" onClick={() => setVoidTarget(inv)}>
                                Void
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : sub === "quotes" ? (
        <section className="x-card">
          <div className="x-card-head">
            <h2 className="x-card-title plain">Quotes &amp; Estimates</h2>
            <button type="button" className="x-btn primary sm" onClick={() => setQuoteModal(true)}>+ New Quote</button>
          </div>
          <div className="x-table-wrap">
            <table className="x-table">
              <thead>
                <tr>
                  <th>Quote #</th>
                  <th>Title</th>
                  <th>Status</th>
                  <th className="num">Amount</th>
                  <th className="num">Actions</th>
                </tr>
              </thead>
              <tbody>
                {quotes.length === 0 ? (
                  <tr>
                    <td colSpan={5}>
                      <div className="x-empty">
                        <strong>No quotes created yet</strong>
                        <p className="x-label" style={{ marginBottom: 10 }}>Send a quote for digital signature and convert it to an invoice in 1 click.</p>
                        <button type="button" className="x-btn primary sm" onClick={() => setQuoteModal(true)}>+ New Quote</button>
                      </div>
                    </td>
                  </tr>
                ) : (
                  quotes.map((qt) => (
                    <tr key={qt.id}>
                      <td className="mono" style={{ fontWeight: 700 }}>{qt.quote_number}</td>
                      <td>{qt.title}</td>
                      <td><span className={`x-pill ${qt.status === "accepted" || qt.status === "converted" ? "good" : "blue"}`}>{qt.status}</span></td>
                      <td className="num"><strong>{fmtMoney(qt.amount_cents)}</strong></td>
                      <td className="num">
                        <div className="x-row-actions">
                          {qt.status !== "converted" && qt.status !== "accepted" && !qt.signed_at && (
                            <button type="button" className="x-btn sm" onClick={() => setSignQuoteTarget(qt)}>
                              Sign
                            </button>
                          )}
                          {qt.status !== "converted" && (
                            <button type="button" className="x-btn sm primary" onClick={() => convertQuote(qt.id)}>
                              Convert → Invoice
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : sub === "bills" ? (
        <section className="x-card">
          <div className="x-card-head">
            <h2 className="x-card-title plain">Supplier Bills (Accounts Payable)</h2>
            <div className="x-row-actions">
              <a className="x-btn sm" href="/api/accounting/batch-pay.aba" download>Export ABA Batch</a>
              <button type="button" className="x-btn primary sm" onClick={() => onOpenModal("bill")}>+ New Bill</button>
            </div>
          </div>
          <div className="x-table-wrap">
            <table className="x-table">
              <thead>
                <tr>
                  <th>Supplier</th>
                  <th>Bill #</th>
                  <th>Due Date</th>
                  <th>Status</th>
                  <th className="num">Amount</th>
                  <th className="num">Action</th>
                </tr>
              </thead>
              <tbody>
                {bills.length === 0 ? (
                  <tr>
                    <td colSpan={6}>
                      <div className="x-empty">
                        <strong>No supplier bills recorded</strong>
                        <p className="x-label" style={{ marginBottom: 10 }}>Track supplier bills and pay them directly or export an ABA batch file.</p>
                        <button type="button" className="x-btn primary sm" onClick={() => onOpenModal("bill")}>+ New Bill</button>
                      </div>
                    </td>
                  </tr>
                ) : (
                  bills.map((b) => (
                    <tr key={b.id}>
                      <td><strong>{b.supplier_name}</strong></td>
                      <td className="mono">{b.bill_number || `BILL-${b.id}`}</td>
                      <td>{b.due_date || "—"}</td>
                      <td><span className={`x-pill ${b.status === "paid" ? "good" : b.is_overdue ? "bad" : "warn"}`}>{b.status}</span></td>
                      <td className="num"><strong>{fmtMoney(b.amount_cents)}</strong></td>
                      <td className="num">
                        {b.status === "unpaid" && isOwner && (
                          <button type="button" className="x-btn sm primary" onClick={() => setPayBillTarget(b)}>
                            Pay Bill
                          </button>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : sub === "expenses" ? (
        <section className="x-card">
          <div className="x-card-head">
            <h2 className="x-card-title plain">Recorded Expenses</h2>
            <div className="x-row-actions">
              <a className="x-btn sm" href="/api/expenses/csv" download>Export CSV</a>
              <button type="button" className="x-btn primary sm" onClick={() => onOpenModal("expense")}>+ Record Expense</button>
            </div>
          </div>
          <div className="x-table-wrap">
            <table className="x-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Supplier</th>
                  <th>Category</th>
                  <th>Description</th>
                  <th className="num">Amount</th>
                </tr>
              </thead>
              <tbody>
                {expensesList.length === 0 ? (
                  <tr>
                    <td colSpan={5}>
                      <div className="x-empty">
                        <strong>No expenses recorded yet</strong>
                        <button type="button" className="x-btn primary sm" onClick={() => onOpenModal("expense")}>+ Record Expense</button>
                      </div>
                    </td>
                  </tr>
                ) : (
                  expensesList.map((ex) => (
                    <tr key={ex.id}>
                      <td>{ex.spent_on}</td>
                      <td><strong>{ex.supplier}</strong></td>
                      <td><span className="x-pill">{ex.category}</span></td>
                      <td className="x-label">{ex.description || "—"}</td>
                      <td className="num"><strong>{fmtMoney(ex.amount_cents)}</strong></td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : sub === "pos" ? (
        <section className="x-card">
          <div className="x-card-head">
            <h2 className="x-card-title plain">Purchase Orders</h2>
            <button type="button" className="x-btn primary sm" onClick={() => setPoModal(true)}>+ New PO</button>
          </div>
          <div className="x-table-wrap">
            <table className="x-table">
              <thead>
                <tr>
                  <th>PO #</th>
                  <th>Supplier</th>
                  <th>Expected</th>
                  <th>Status</th>
                  <th className="num">Amount</th>
                  <th className="num">Action</th>
                </tr>
              </thead>
              <tbody>
                {pos.length === 0 ? (
                  <tr>
                    <td colSpan={6}>
                      <div className="x-empty">
                        <strong>No purchase orders yet</strong>
                        <button type="button" className="x-btn primary sm" onClick={() => setPoModal(true)}>+ New Purchase Order</button>
                      </div>
                    </td>
                  </tr>
                ) : (
                  pos.map((po) => (
                    <tr key={po.id}>
                      <td className="mono" style={{ fontWeight: 700 }}>{po.po_number}</td>
                      <td>{po.supplier}</td>
                      <td>{po.expected_date || po.issue_date}</td>
                      <td><span className="x-pill blue">{po.status}</span></td>
                      <td className="num"><strong>{fmtMoney(po.amount_cents)}</strong></td>
                      <td className="num">
                        {po.status !== "billed" ? (
                          <button type="button" className="x-btn sm primary" onClick={() => convertPO(po.id)}>Convert → Bill</button>
                        ) : (
                          <span className="x-label">Bill #{po.bill_id}</span>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : (
        <section className="x-card">
          <div className="x-card-head">
            <h2 className="x-card-title plain">Inventory &amp; Stock</h2>
            <button type="button" className="x-btn primary sm" onClick={() => setInvItemModal(true)}>+ Add SKU</button>
          </div>
          <div className="x-table-wrap">
            <table className="x-table">
              <thead>
                <tr>
                  <th>SKU</th>
                  <th>Item</th>
                  <th className="num">Sell Price</th>
                  <th className="num">On Hand</th>
                  <th className="num">Adjust</th>
                </tr>
              </thead>
              <tbody>
                {inventory.length === 0 ? (
                  <tr>
                    <td colSpan={5}>
                      <div className="x-empty">
                        <strong>No inventory items tracked</strong>
                        <button type="button" className="x-btn primary sm" onClick={() => setInvItemModal(true)}>+ Add Inventory Item</button>
                      </div>
                    </td>
                  </tr>
                ) : (
                  inventory.map((it) => (
                    <tr key={it.id}>
                      <td className="mono" style={{ fontWeight: 700 }}>{it.sku}</td>
                      <td><strong>{it.name}</strong></td>
                      <td className="num">{fmtMoney(it.sell_cents)}</td>
                      <td className="num">
                        <span className={`x-pill ${it.qty_on_hand <= it.reorder_level ? "bad" : "good"}`}>
                          {it.qty_on_hand} units
                        </span>
                      </td>
                      <td className="num">
                        <div className="x-row-actions">
                          <button type="button" className="x-btn sm" onClick={() => adjustStock(it.id, -1)}>−1</button>
                          <button type="button" className="x-btn sm" onClick={() => adjustStock(it.id, 1)}>+1</button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Invoice Slide-over Detail Drawer */}
      {selectedInv && (
        <>
          <div className="x-drawer-backdrop" onClick={() => setSelectedInv(null)} />
          <aside className="x-drawer" aria-label="Invoice detail">
            <div className="x-card-head">
              <div>
                <strong className="mono">{selectedInv.number || `DRAFT-${selectedInv.id}`}</strong>
                <div className="x-label">{clientNameOf(selectedInv)}</div>
              </div>
              <button type="button" className="x-btn sm" onClick={() => setSelectedInv(null)}><IconClose size={14} /></button>
            </div>
            <div className="x-drawer-scroll">
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 16 }}>
                <div>
                  <span className="x-label">Total Amount</span>
                  <div className="x-big-num">{fmtMoney(selectedInv.amount_cents)}</div>
                </div>
                <div style={{ textAlign: "right" }}>
                  <span className="x-label">Balance Due</span>
                  <div style={{ fontSize: 18, fontWeight: 700 }}>{fmtMoney(selectedInv.balance_cents)}</div>
                </div>
              </div>
              <p><strong>Description:</strong> {selectedInv.description}</p>
              <p><strong>Due Date:</strong> {selectedInv.due_date || "—"}</p>
              <p><strong>Tax / GST:</strong> {fmtMoney(selectedInv.tax_cents)}</p>
              <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 18 }}>
                {selectedInv.payment_status === "draft" && (
                  <button type="button" className="x-btn primary" onClick={() => approveInvoice(selectedInv)}>Approve Invoice</button>
                )}
                {selectedInv.status === "approved" && (
                  <button type="button" className="x-btn" onClick={() => sendInvoice(selectedInv)}>Issue / Email Client</button>
                )}
                {selectedInv.balance_cents > 0 && selectedInv.status !== "draft" && (
                  <button
                    type="button"
                    className="x-btn primary"
                    onClick={() => {
                      setPayInv(selectedInv);
                      setPayAmt(((selectedInv.balance_cents || 0) / 100).toFixed(2));
                    }}
                  >
                    Record Payment
                  </button>
                )}
                <a className="x-btn" href={`/invoices/${selectedInv.id}/print`} target="_blank" rel="noopener">Print / Save PDF</a>
              </div>
            </div>
          </aside>
        </>
      )}

      {/* Record Payment Modal */}
      {payInv && (
        <Modal title={`Record Payment · ${payInv.number || `INV-${payInv.id}`}`} onClose={() => setPayInv(null)}>
          <form onSubmit={submitRecordPayment}>
            <div className="x-modal-body">
              <div className="x-safeguard">
                <strong>Recording payment against {payInv.number || `INV-${payInv.id}`}</strong> ({clientNameOf(payInv)}). Remaining balance: <strong>{fmtMoney(payInv.balance_cents)}</strong>. This creates a numbered receipt and audit entry.
              </div>
              <div className="x-form-row">
                <div className="x-field">
                  <label>Amount Received</label>
                  <input className="x-input" required inputMode="decimal" value={payAmt} onChange={(e) => setPayAmt(e.target.value)} />
                </div>
                <div className="x-field">
                  <label>Method</label>
                  <select className="x-select" value={payMethod} onChange={(e) => setPayMethod(e.target.value)}>
                    <option value="bank">Bank Transfer</option>
                    <option value="payid">PayID</option>
                    <option value="card">Card</option>
                    <option value="cash">Cash</option>
                    <option value="stripe">Stripe</option>
                  </select>
                </div>
              </div>
              <div className="x-field">
                <label>Reference</label>
                <input className="x-input" value={payRef} onChange={(e) => setPayRef(e.target.value)} placeholder="Bank reference or receipt note" />
              </div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setPayInv(null)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={busy}>{busy ? "Recording..." : "Record Payment"}</button>
            </div>
          </form>
        </Modal>
      )}

      {/* Void Invoice Safeguard Modal */}
      {voidTarget && (
        <Modal title={`Void Invoice · ${voidTarget.number || `INV-${voidTarget.id}`}`} onClose={() => setVoidTarget(null)}>
          <div className="x-modal-body">
            <div className="x-safeguard">
              <strong>Confirm permanent void:</strong><br />
              Invoice: <strong>{voidTarget.number || `INV-${voidTarget.id}`}</strong> · Client: <strong>{clientNameOf(voidTarget)}</strong> · Amount: <strong>{fmtMoney(voidTarget.amount_cents)}</strong>.<br />
              Voided invoices remain preserved in the audit log for compliance and cannot be un-voided.
            </div>
          </div>
          <div className="x-modal-foot">
            <button type="button" className="x-btn" onClick={() => setVoidTarget(null)}>Cancel</button>
            <button type="button" className="x-btn danger" disabled={busy} onClick={confirmVoidInvoice}>{busy ? "Voiding..." : "Confirm Void"}</button>
          </div>
        </Modal>
      )}

      {/* Pay Bill Safeguard Modal */}
      {payBillTarget && (
        <Modal title={`Pay Supplier Bill · ${payBillTarget.supplier_name}`} onClose={() => setPayBillTarget(null)}>
          <div className="x-modal-body">
            <div className="x-safeguard">
              <strong>Confirm payment from linked Business Bank Account:</strong><br />
              Supplier: <strong>{payBillTarget.supplier_name}</strong> · Bill: <strong>{payBillTarget.bill_number || `BILL-${payBillTarget.id}`}</strong> · Amount: <strong>{fmtMoney(payBillTarget.amount_cents)}</strong>.
            </div>
          </div>
          <div className="x-modal-foot">
            <button type="button" className="x-btn" onClick={() => setPayBillTarget(null)}>Cancel</button>
            <button type="button" className="x-btn primary" disabled={busy} onClick={confirmPayBill}>{busy ? "Paying..." : "Confirm & Mark Paid"}</button>
          </div>
        </Modal>
      )}

      {/* New Quote Modal */}
      {quoteModal && (
        <Modal title="New Quote / Estimate" onClose={() => setQuoteModal(false)}>
          <form onSubmit={submitQuote}>
            <div className="x-modal-body">
              <div className="x-field">
                <label>Client</label>
                <select className="x-select" value={qClientId || String(acct?.clients?.[0]?.id || "")} onChange={(e) => setQClientId(e.target.value)} required>
                  {(acct?.clients || []).map((c: any) => (
                    <option key={c.id} value={c.id}>{`${c.first_name || ""} ${c.last_name || ""}`.trim() || c.email}</option>
                  ))}
                </select>
              </div>
              <div className="x-field">
                <label>Quote Title</label>
                <input className="x-input" required value={qTitle} onChange={(e) => setQTitle(e.target.value)} placeholder="Term package / Project scope" />
              </div>
              <div className="x-field">
                <label>Amount</label>
                <input className="x-input" required inputMode="decimal" value={qAmt} onChange={(e) => setQAmt(e.target.value)} placeholder="350.00" />
              </div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setQuoteModal(false)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={busy}>{busy ? "Saving..." : "Create Quote"}</button>
            </div>
          </form>
        </Modal>
      )}

      {/* Sign Quote Digital Signature Pad Modal */}
      {signQuoteTarget && (
        <Modal title={`Sign Quote · ${signQuoteTarget.quote_number}`} onClose={() => setSignQuoteTarget(null)}>
          <form onSubmit={submitQuoteSignature}>
            <div className="x-modal-body">
              <div className="x-field">
                <label>Signer Full Name</label>
                <input className="x-input" required value={signerName} onChange={(e) => setSignerName(e.target.value)} placeholder="Full name" />
              </div>
              <div className="x-field">
                <label>Draw Signature</label>
                <canvas
                  ref={sigRef}
                  width={480}
                  height={140}
                  className="x-sig-canvas"
                  onPointerDown={(e) => {
                    const cvs = sigRef.current;
                    if (!cvs) return;
                    const ctx = cvs.getContext("2d");
                    if (!ctx) return;
                    if (!drawingRef.current) {
                      ctx.fillStyle = "#ffffff";
                      ctx.fillRect(0, 0, cvs.width, cvs.height);
                    }
                    const r = cvs.getBoundingClientRect();
                    const x = (e.clientX - r.left) * (cvs.width / r.width);
                    const y = (e.clientY - r.top) * (cvs.height / r.height);
                    drawingRef.current = true;
                    lastPosRef.current = [x, y];
                    ctx.fillStyle = "#0f172a";
                    ctx.beginPath();
                    ctx.arc(x, y, 2.2, 0, Math.PI * 2);
                    ctx.fill();
                  }}
                  onPointerMove={(e) => {
                    if (!drawingRef.current || !sigRef.current) return;
                    const cvs = sigRef.current;
                    const ctx = cvs.getContext("2d");
                    if (!ctx) return;
                    const r = cvs.getBoundingClientRect();
                    const x = (e.clientX - r.left) * (cvs.width / r.width);
                    const y = (e.clientY - r.top) * (cvs.height / r.height);
                    const [lx, ly] = lastPosRef.current;
                    const steps = Math.max(1, Math.ceil(Math.hypot(x - lx, y - ly) / 2));
                    ctx.fillStyle = "#0f172a";
                    for (let i = 1; i <= steps; i++) {
                      ctx.beginPath();
                      ctx.arc(lx + (x - lx) * (i / steps), ly + (y - ly) * (i / steps), 2.2, 0, Math.PI * 2);
                      ctx.fill();
                    }
                    lastPosRef.current = [x, y];
                  }}
                  onPointerUp={() => { drawingRef.current = false; }}
                  onPointerLeave={() => { drawingRef.current = false; }}
                />
              </div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setSignQuoteTarget(null)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={busy}>{busy ? "Signing..." : "Accept & Sign"}</button>
            </div>
          </form>
        </Modal>
      )}

      {/* New Purchase Order Modal */}
      {poModal && (
        <Modal title="New Purchase Order" onClose={() => setPoModal(false)}>
          <form onSubmit={submitPo}>
            <div className="x-modal-body">
              <div className="x-form-row">
                <div className="x-field">
                  <label>Supplier</label>
                  <input className="x-input" required value={poSup} onChange={(e) => setPoSup(e.target.value)} />
                </div>
                <div className="x-field">
                  <label>Amount</label>
                  <input className="x-input" required inputMode="decimal" value={poAmt} onChange={(e) => setPoAmt(e.target.value)} placeholder="450.00" />
                </div>
              </div>
              <div className="x-field">
                <label>Notes</label>
                <textarea className="x-textarea" value={poNotes} onChange={(e) => setPoNotes(e.target.value)} />
              </div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setPoModal(false)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={busy}>Create PO</button>
            </div>
          </form>
        </Modal>
      )}

      {/* Add Inventory SKU Modal */}
      {invItemModal && (
        <Modal title="Add Inventory SKU" onClose={() => setInvItemModal(false)}>
          <form onSubmit={submitInventory}>
            <div className="x-modal-body">
              <div className="x-form-row">
                <div className="x-field"><label>SKU Code</label><input className="x-input" required value={skuCode} onChange={(e) => setSkuCode(e.target.value)} placeholder="SKU-001" /></div>
                <div className="x-field"><label>Item Name</label><input className="x-input" required value={skuName} onChange={(e) => setSkuName(e.target.value)} /></div>
              </div>
              <div className="x-form-row">
                <div className="x-field"><label>Sell Price</label><input className="x-input" required inputMode="decimal" value={skuSell} onChange={(e) => setSkuSell(e.target.value)} placeholder="49.00" /></div>
                <div className="x-field"><label>Opening Qty</label><input className="x-input" type="number" value={skuQty} onChange={(e) => setSkuQty(e.target.value)} /></div>
              </div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setInvItemModal(false)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={busy}>Save Item</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
