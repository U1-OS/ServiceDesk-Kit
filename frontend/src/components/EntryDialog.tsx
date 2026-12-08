import { useEffect, useRef, useState } from "react";
import { api, toCents } from "../api";

type Client = { id: number; first_name: string; last_name: string };
type Invoice = { id: number; number: string; paid_cents: number; balance_cents: number };
export type Entry =
  | { kind: "asset" }
  | { kind: "quote"; clients: Client[] }
  | { kind: "payment" | "refund"; invoice: Invoice };

const titles = { quote: "New quote", asset: "New fixed asset", payment: "Record payment", refund: "Record refund" };

export function EntryDialog({ entry, close, saved }: { entry: Entry; close: () => void; saved: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);
  const monetary = entry.kind === "refund" || entry.kind === "payment";
  const maximum = entry.kind === "refund" ? entry.invoice.paid_cents : entry.kind === "payment" ? entry.invoice.balance_cents : undefined;
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const data = new FormData(event.currentTarget);
    const get = (name: string) => String(data.get(name) || "").trim();
    const amount = toCents(get("amount"));
    let path: string;
    let payload: object;
    if (entry.kind === "asset") {
      path = "/api/accounting/fixed-assets";
      payload = { name: get("name"), purchase_date: get("date"), useful_life_months: Number(get("life")), cost_cents: amount, salvage_cents: toCents(get("salvage")) };
    } else if (entry.kind === "quote") {
      path = "/api/accounting/quotes";
      payload = { family_id: Number(get("client")), title: get("name"), amount_cents: amount, valid_until: get("date") };
    } else {
      path = `/api/invoices/${entry.invoice.id}/payments`;
      payload = { kind: entry.kind, amount_cents: amount, method: get("method"), reference: get("reference"), received_on: get("date") };
    }
    setError(""); setBusy(true);
    try {
      await api(path, { method: "POST", body: JSON.stringify(payload) });
      saved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save.");
    } finally { setBusy(false); }
  }
  return <dialog ref={dialog} className="x-modal entry-dialog" aria-labelledby="entry-heading" onCancel={e => { e.preventDefault(); if (!busy) close(); }}>
    <div className="x-modal-head"><h2 id="entry-heading">{titles[entry.kind]}</h2></div>
    <form onSubmit={submit}><div className="x-modal-body">
      {monetary && <p>Invoice {entry.invoice.number}. Record money already received or returned.</p>}
      {entry.kind === "quote" && <label className="x-field">Client<select className="x-select" name="client" required>{entry.clients.map(c => <option key={c.id} value={c.id}>{c.first_name} {c.last_name}</option>)}</select></label>}
      {!monetary && <label className="x-field">{entry.kind === "asset" ? "Asset name" : "Quote title"}<input className="x-input" name="name" required maxLength={140}/></label>}
      <label className="x-field">Amount<input className="x-input" name="amount" type="number" step="0.01" min="0.01" max={maximum === undefined ? undefined : maximum / 100} required/></label>
      <label className="x-field">{entry.kind === "quote" ? "Valid until" : entry.kind === "asset" ? "Purchase date" : "Transaction date"}<input className="x-input" name="date" type="date" required={entry.kind !== "quote"}/></label>
      {entry.kind === "asset" && <>
        <label className="x-field">Useful life in months<input className="x-input" type="number" name="life" min="1" max="600" required/></label>
        <label className="x-field">Residual value<input className="x-input" type="number" name="salvage" step="0.01" min="0" defaultValue="0" required/></label>
      </>}
      {monetary && <>
        <label className="x-field">Method<select className="x-select" name="method"><option value="bank">Bank</option><option value="cash">Cash</option><option value="card">Card</option><option value="other">Other</option></select></label>
        <label className="x-field">Reference<input className="x-input" name="reference" maxLength={120}/></label>
      </>}
      {error && <p role="alert">{error}</p>}
    </div><div className="x-modal-foot"><button className="x-btn" type="button" disabled={busy} onClick={close}>Cancel</button><button className="x-btn primary" disabled={busy}>Save</button></div></form>
  </dialog>;
}
