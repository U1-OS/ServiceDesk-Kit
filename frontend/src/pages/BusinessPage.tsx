import { EntryDialog, type Entry } from "../components/EntryDialog";
import React, { useEffect, useState } from "react";
import { api, fmtMoney } from "../api";
import { IconPlus } from "../components/Icons";

export function BusinessPage({
  initialSub = "invoices",
  onOpenNewInvoice,
  onOpenNewBill,
  onToast,
  refreshKey,
}: {
  initialSub?: string;
  onOpenNewInvoice: () => void;
  onOpenNewBill: () => void;
  onToast: (msg: string, bad?: boolean) => void;
  refreshKey: number;
}) {
  const [entry, setEntry] = useState<Entry | null>(null);
  const [sub, setSub] = useState(initialSub);
  const [invoices, setInvoices] = useState<any[]>([]);
  const [acct, setAcct] = useState<any>(null);
  const [adv, setAdv] = useState<any>(null);
  const [query, setQuery] = useState("");
  const [loadError, setLoadError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setSub(initialSub);
  }, [initialSub]);

  async function load() {
    setLoadError("");
    setLoading(true);
    try {
      const [invRes, acRes, adRes] = await Promise.all([
        api("/api/invoices"),
        api("/api/accounting/overview"),
        api("/api/accounting/advanced"),
      ]);
      setInvoices(invRes?.invoices || []);
      setAcct(acRes);
      setAdv(adRes);
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : "Request failed.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [refreshKey]);

  async function convertQuote(id: number) {
    try {
      await api(`/api/accounting/quotes/${id}/convert`, { method: "POST" });
      onToast("Quote converted to invoice.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Conversion failed.", true);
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

  const q = query.trim().toLowerCase();
  const filteredInvoices = invoices.filter(
    (i) =>
      !q ||
      String(i.number || "").toLowerCase().includes(q) ||
      String(i.description || "").toLowerCase().includes(q) ||
      String([i.client_first_name, i.client_last_name, i.family_name, i.email].filter(Boolean).join(" ")).toLowerCase().includes(q)
  );
  const bills: any[] = acct?.bills || [];
  const quotes: any[] = acct?.quotes || [];
  const pos: any[] = adv?.purchase_orders || [];

  if (loadError) return <div className="x-notice" role="alert"><strong>Unable to load business.</strong> {loadError} <button className="x-btn sm" onClick={() => window.location.reload()}>Retry</button></div>;

  return (
    <div>
      {entry && <EntryDialog entry={entry} close={() => setEntry(null)} saved={() => { setEntry(null); load(); }} />}
      <div className="x-page-head">
        <div>
          <h1>Business</h1>
          <p className="x-page-sub">Sales invoices, quotes, supplier bills, and purchase orders</p>
        </div>
        <div className="x-head-actions">
          <button type="button" className="x-btn" onClick={onOpenNewBill}>
            <IconPlus size={14} /> New Bill
          </button>
          <button type="button" className="x-btn primary" onClick={onOpenNewInvoice}>
            <IconPlus size={14} /> New Invoice
          </button>
        </div>
      </div>

      <div className="x-tabs" role="tablist">
        {[
          ["invoices", `Invoices (${invoices.length})`],
          ["quotes", `Quotes (${quotes.length})`],
          ["bills", `Bills to Pay (${bills.length})`],
          ["pos", `Purchase Orders (${pos.length})`],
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
        <div className="x-card"><div className="x-card-body">Loading...</div></div>
      ) : sub === "invoices" ? (
        <section className="x-card">
          <div className="x-card-head">
            <h2 className="x-card-title plain">Sales Invoices</h2>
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
                  <th>Number</th>
                  <th>Client / Description</th>
                  <th>Due Date</th>
                  <th>Status</th>
                  <th className="num">Amount</th>
                </tr>
              </thead>
              <tbody>
                {filteredInvoices.length === 0 ? (
                  <tr><td colSpan={5} style={{ textAlign: "center", color: "var(--muted)", padding: 28 }}>No invoices found.</td></tr>
                ) : (
                  filteredInvoices.map((inv) => (
                    <tr key={inv.id}>
                      <td style={{ fontFamily: "var(--mono)", fontWeight: 600 }}>{inv.number || `INV-${inv.id}`}</td>
                      <td>
                        <strong>{[inv.client_first_name, inv.client_last_name].filter(Boolean).join(" ") || inv.family_name || "Client"}</strong>
                        <div className="x-label">{inv.description}</div>
                      </td>
                      <td>{inv.due_date || "—"}</td>
                      <td>
                        <span className={`x-pill ${inv.status === "paid" ? "good" : inv.status === "overdue" ? "bad" : "blue"}`}>
                          {inv.status}
                        </span>
                        {["approved", "issued"].includes(inv.status) && inv.balance_cents > 0 && <button className="x-btn sm" onClick={() => setEntry({kind: "payment", invoice: inv})}>Record payment</button>}
                        {["approved", "issued"].includes(inv.status) && inv.paid_cents > 0 && <button className="x-btn sm" onClick={() => setEntry({kind: "refund", invoice: inv})}>Record refund</button>}
                      </td>
                      <td className="num"><strong>{fmtMoney(inv.amount_cents)}</strong></td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : sub === "quotes" ? (
        <section className="x-card">
          <div className="x-card-head"><h2 className="x-card-title plain">Quotes &amp; Estimates</h2><button className="x-btn" onClick={() => setEntry({kind: "quote", clients: acct.clients})}>New quote</button></div>
          <div className="x-table-wrap">
            <table className="x-table">
              <thead>
                <tr>
                  <th>Quote #</th>
                  <th>Title</th>
                  <th>Status</th>
                  <th className="num">Amount</th>
                  <th className="num">Action</th>
                </tr>
              </thead>
              <tbody>
                {quotes.length === 0 ? (
                  <tr><td colSpan={5} style={{ textAlign: "center", color: "var(--muted)", padding: 28 }}>No quotes yet.</td></tr>
                ) : (
                  quotes.map((qt) => (
                    <tr key={qt.id}>
                      <td style={{ fontFamily: "var(--mono)", fontWeight: 600 }}>{qt.quote_number}</td>
                      <td>{qt.title}</td>
                      <td><span className="x-pill blue">{qt.status}</span></td>
                      <td className="num"><strong>{fmtMoney(qt.amount_cents)}</strong></td>
                      <td className="num">
                        {qt.status !== "converted" ? (
                          <button type="button" className="x-btn sm primary" onClick={() => convertQuote(qt.id)}>
                            Convert → Invoice
                          </button>
                        ) : (
                          <span className="x-label">Converted</span>
                        )}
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
            <h2 className="x-card-title plain">Bills to Pay</h2>
            <a className="x-btn sm" href="/api/accounting/batch-pay.aba" download>Export ABA Batch</a>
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
                </tr>
              </thead>
              <tbody>
                {bills.length === 0 ? (
                  <tr><td colSpan={5} style={{ textAlign: "center", color: "var(--muted)", padding: 28 }}>No supplier bills recorded yet.</td></tr>
                ) : (
                  bills.map((b) => (
                    <tr key={b.id}>
                      <td><strong>{b.supplier_name}</strong></td>
                      <td style={{ fontFamily: "var(--mono)" }}>{b.bill_number || `BILL-${b.id}`}</td>
                      <td>{b.due_date || "—"}</td>
                      <td><span className={`x-pill ${b.status === "paid" ? "good" : "warn"}`}>{b.status}</span></td>
                      <td className="num"><strong>{fmtMoney(b.amount_cents)}</strong></td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : (
        <section className="x-card">
          <div className="x-card-head"><h2 className="x-card-title plain">Purchase Orders</h2></div>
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
                  <tr><td colSpan={6} style={{ textAlign: "center", color: "var(--muted)", padding: 28 }}>No purchase orders created yet.</td></tr>
                ) : (
                  pos.map((po) => (
                    <tr key={po.id}>
                      <td style={{ fontFamily: "var(--mono)", fontWeight: 600 }}>{po.po_number}</td>
                      <td>{po.supplier}</td>
                      <td>{po.expected_date || po.issue_date}</td>
                      <td><span className="x-pill blue">{po.status}</span></td>
                      <td className="num"><strong>{fmtMoney(po.amount_cents)}</strong></td>
                      <td className="num">
                        {po.status !== "billed" ? (
                          <button type="button" className="x-btn sm primary" onClick={() => convertPO(po.id)}>
                            Convert → Bill
                          </button>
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
      )}
    </div>
  );
}
