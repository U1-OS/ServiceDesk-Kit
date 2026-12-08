import React, { useEffect, useState } from "react";
import { api } from "../api";

export function ContactsPage() {
  const [clients, setClients] = useState<any[]>([]);
  const [loyalty, setLoyalty] = useState<any[]>([]);
  const [query, setQuery] = useState("");
  const [loadError, setLoadError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api("/api/participants"),
      api("/api/loyalty"),
    ])
      .then(([p, l]) => {
        setClients(p.participants || []);
        setLoyalty(l.balances || []);
      })
      .catch((error) => setLoadError(error.message || "Request failed."))
      .finally(() => setLoading(false));
  }, []);

  const q = query.trim().toLowerCase();
  const filtered = clients.filter(
    (c) => !q || `${c.first_name || ""} ${c.last_name || ""} ${c.level || ""}`.toLowerCase().includes(q)
  );

  if (loadError) return <div className="x-notice" role="alert"><strong>Unable to load contacts.</strong> {loadError} <button className="x-btn sm" onClick={() => window.location.reload()}>Retry</button></div>;

  return (
    <div>
      <div className="x-page-head">
        <div>
          <h1>Contacts</h1>
          <p className="x-page-sub">Clients, contacts, and loyalty balances</p>
        </div>
        <input
          className="x-input"
          style={{ maxWidth: 260 }}
          placeholder="Search contacts..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>

      {loading ? (
        <div className="x-card"><div className="x-card-body">Loading contacts...</div></div>
      ) : (
        <div className="x-grid-2">
          <section className="x-card">
            <div className="x-card-head"><h2 className="x-card-title plain">All Contacts ({filtered.length})</h2></div>
            <div className="x-table-wrap">
              <table className="x-table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Category / Level</th>
                    <th>Note</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.length === 0 ? (
                    <tr><td colSpan={3} style={{ textAlign: "center", color: "var(--muted)", padding: 28 }}>No contacts found.</td></tr>
                  ) : (
                    filtered.map((c) => (
                      <tr key={c.id}>
                        <td><strong>{`${c.first_name || ""} ${c.last_name || ""}`.trim()}</strong></td>
                        <td>{c.level ? <span className="x-pill">{c.level}</span> : "—"}</td>
                        <td>{c.care_alert ? <span className="x-pill warn">{c.care_alert}</span> : "—"}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>

          <section className="x-card">
            <div className="x-card-head"><h2 className="x-card-title plain">Customer Loyalty Points ({loyalty.length})</h2></div>
            <div className="x-table-wrap">
              <table className="x-table">
                <thead>
                  <tr>
                    <th>Account</th>
                    <th className="num">Points</th>
                  </tr>
                </thead>
                <tbody>
                  {loyalty.length === 0 ? (
                    <tr><td colSpan={2} style={{ textAlign: "center", color: "var(--muted)", padding: 28 }}>No loyalty accounts yet.</td></tr>
                  ) : (
                    loyalty.map((l) => (
                      <tr key={l.family_id}>
                        <td>
                          <strong>{l.client_name || l.email}</strong>
                          <div className="x-label">{l.email}</div>
                        </td>
                        <td className="num"><strong>{l.points_balance || 0} pts</strong></td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
