import { useEffect, useState } from "react";
import { api, fmtMoney } from "../api";

interface Match {
  id: number;
  kind: "invoice" | "payment" | "expense";
  name: string;
  number?: string;
  date?: string;
  receipt?: string;
  balance_cents?: number;
  partial?: boolean;
}
interface BankEntry {
  id: number;
  posted_on: string;
  description: string;
  amount_cents: number;
  suggestions: Match[];
}

export function BankPage({ symbol }: { symbol: string }) {
  const [entries, setEntries] = useState<BankEntry[] | null>(null);
  const [lastImport, setLastImport] = useState<{filename: string; created_at: string} | null>(null);
  const [version, setVersion] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    setError("");
    setEntries(null);
    api<{ lines: BankEntry[]; last_import: typeof lastImport }>("/api/bank/lines?status=open")
      .then(data => { if (active) { setEntries(data.lines); setLastImport(data.last_import); } })
      .catch(err => { if (active) setError(err.message); });
    return () => { active = false; };
  }, [version]);

  async function match(entry: BankEntry, target: Match) {
    setBusy(true);
    setError("");
    try {
      await api(`/api/bank/lines/${entry.id}/match`, {
        method: "POST",
        body: JSON.stringify({ id: target.id, kind: target.kind }),
      });
      setVersion(v => v + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save this match.");
    } finally {
      setBusy(false);
    }
  }

  return <section>
    <div className="x-page-head"><h1>Bank reconciliation</h1><button className="x-btn" disabled={busy} onClick={() => setVersion(v => v + 1)}>Refresh</button></div>
    {error && <p role="alert" className="x-notice">{error}</p>}
    {!entries && !error && <p role="status">Loading bank entries…</p>}
    {entries && <p className="x-notice">{lastImport ? "Last import · " + lastImport.filename + " · " + new Date(lastImport.created_at).toLocaleString() : "No statement import recorded."}</p>}
    {entries && <div className="x-card"><div className="x-card-head"><h2 className="x-card-title">Unmatched bank entries</h2></div>
      <div className="x-card-body">{entries.length === 0 && <p>No entries awaiting reconciliation.</p>}
      {entries.map(entry => <article className="bank-entry" key={entry.id}>
        <header><strong>{entry.description}</strong><strong>{fmtMoney(entry.amount_cents, symbol)}</strong></header>
        <small>{entry.posted_on}</small>
        {entry.suggestions.length === 0 && <p>No suggested matches.</p>}
        {entry.suggestions.map(target => <div key={target.kind + target.id}>
          <p className="x-label">{target.kind} {target.receipt || target.number || "#" + target.id}
            {target.date && " · " + target.date}
            {target.balance_cents !== undefined && " · Open " + fmtMoney(target.balance_cents, symbol)}
            {target.partial && " · Partial payment"}</p>
          <button className="x-btn sm" disabled={busy} onClick={() => match(entry, target)}>
            {target.kind === "invoice" ? "Record payment against invoice" : "Match " + target.kind} {target.number || "#" + target.id} · {target.name}
          </button>
        </div>)}
      </article>)}</div></div>}
  </section>;
}
