import React, { useEffect, useState } from "react";
import { api, fmtMoney } from "../api";
import { IconClose, IconPlus } from "../components/Icons";
import { Modal } from "../components/Modal";

export function ContactsPage({
  initialSub = "clients",
  onToast,
  onNavigate,
}: {
  initialSub?: string;
  onToast: (msg: string, bad?: boolean) => void;
  onNavigate: (tab: string, sub?: string) => void;
}) {
  const [sub, setSub] = useState(initialSub);
  const [clients, setClients] = useState<any[]>([]);
  const [bookings, setBookings] = useState<any[]>([]);
  const [loyalty, setLoyalty] = useState<any[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const [selectedClient, setSelectedClient] = useState<any>(null);
  const [newNote, setNewNote] = useState("");
  const [addModal, setAddModal] = useState(false);
  const [cFirst, setCFirst] = useState("");
  const [cLast, setCLast] = useState("");
  const [cLevel, setCLevel] = useState("");

  const [loyTarget, setLoyTarget] = useState<any>(null);
  const [loyPts, setLoyPts] = useState("100");
  const [loyReason, setLoyReason] = useState("Loyalty reward");

  useEffect(() => {
    setSub(initialSub);
  }, [initialSub]);

  async function load() {
    setLoading(true);
    try {
      const [p, b, l] = await Promise.all([
        api("/api/participants").catch(() => ({ participants: [] })),
        api("/api/bookings").catch(() => ({ bookings: [] })),
        api("/api/loyalty").catch(() => ({ balances: [] })),
      ]);
      setClients(p.participants || []);
      setBookings(b.bookings || []);
      setLoyalty(l.balances || []);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function openClient(c: any) {
    try {
      const detail = await api(`/api/participants/${c.id}`);
      const notes = await api(`/api/participants/${c.id}/notes`).catch(() => ({ notes: [] }));
      setSelectedClient({ ...detail.participant, bookings: detail.bookings || [], invoices: detail.invoices || [], notes: notes.notes || [] });
    } catch (err: any) {
      onToast(err?.message || "Could not load client profile.", true);
    }
  }

  async function addNote(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedClient || !newNote.trim()) return;
    setBusy(true);
    try {
      await api(`/api/participants/${selectedClient.id}/notes`, {
        method: "POST",
        body: JSON.stringify({ note: newNote.trim() }),
      });
      setNewNote("");
      openClient(selectedClient);
      onToast("Note added.");
    } catch (err: any) {
      onToast(err?.message || "Failed to add note.", true);
    } finally {
      setBusy(false);
    }
  }

  async function submitClient(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api("/api/participants", {
        method: "POST",
        body: JSON.stringify({ first_name: cFirst, last_name: cLast, level: cLevel, care_alert: "" }),
      });
      onToast("Contact added.");
      setAddModal(false);
      setCFirst("");
      setCLast("");
      setCLevel("");
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not add contact.", true);
    } finally {
      setBusy(false);
    }
  }

  async function convertBookingToInvoice(b: any) {
    setBusy(true);
    try {
      const res = await api(`/api/bookings/${b.id}/invoice`, {
        method: "POST",
        body: JSON.stringify({ amount_cents: b.deposit_cents || 8500 }),
      });
      onToast(`Created Draft Invoice #${res.invoice_id ?? res.id} from booking.`);
      onNavigate("business", "invoices");
    } catch (err: any) {
      onToast(err?.message || "Could not create invoice from booking.", true);
    } finally {
      setBusy(false);
    }
  }

  async function cancelBooking(id: number) {
    try {
      await api(`/api/bookings/${id}/cancel`, { method: "POST" });
      onToast("Booking cancelled.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Cancel failed.", true);
    }
  }

  async function submitLoyalty(e: React.FormEvent) {
    e.preventDefault();
    if (!loyTarget) return;
    setBusy(true);
    try {
      const res = await api("/api/loyalty/award", {
        method: "POST",
        body: JSON.stringify({ family_id: loyTarget.family_id, points_delta: Number(loyPts), reason: loyReason }),
      });
      onToast(`Updated points balance: ${res.new_balance} pts.`);
      setLoyTarget(null);
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not update points.", true);
    } finally {
      setBusy(false);
    }
  }

  const q = query.trim().toLowerCase();
  const filtered = clients.filter(
    (c) => !q || `${c.first_name || ""} ${c.last_name || ""} ${c.level || ""}`.toLowerCase().includes(q)
  );

  return (
    <div>
      <div className="x-page-head">
        <div>
          <h1>Contacts &amp; Bookings</h1>
          <p className="x-page-sub">Client CRM profiles, bookings → 1-click invoice conversion &amp; loyalty points</p>
        </div>
        <div className="x-head-actions">
          <input
            className="x-input"
            style={{ width: 230 }}
            placeholder="Search contacts..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button type="button" className="x-btn primary" onClick={() => setAddModal(true)}>
            <IconPlus size={14} /> Add Contact
          </button>
        </div>
      </div>

      <div className="x-tabs" role="tablist">
        {[
          ["clients", `Contacts (${clients.length})`],
          ["bookings", `Bookings (${bookings.length})`],
          ["loyalty", `Loyalty Points (${loyalty.length})`],
        ].map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={sub === id} className={`x-tab ${sub === id ? "active" : ""}`} onClick={() => setSub(id)}>
            {label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="x-card"><div className="x-card-body"><div className="x-skel" style={{ height: 140 }} /></div></div>
      ) : sub === "clients" ? (
        <section className="x-card">
          <div className="x-table-wrap">
            <table className="x-table">
              <thead><tr><th>Name</th><th>Segment / Level</th><th>Alert / Note</th><th className="num">Profile</th></tr></thead>
              <tbody>
                {filtered.length === 0 ? (
                  <tr><td colSpan={4}><div className="x-empty"><strong>No contacts found</strong></div></td></tr>
                ) : (
                  filtered.map((c) => (
                    <tr key={c.id}>
                      <td><strong>{`${c.first_name || ""} ${c.last_name || ""}`.trim()}</strong></td>
                      <td>{c.level ? <span className="x-pill">{c.level}</span> : "—"}</td>
                      <td>{c.care_alert ? <span className="x-pill warn">{c.care_alert}</span> : "—"}</td>
                      <td className="num">
                        <button type="button" className="x-btn sm" onClick={() => openClient(c)}>Open Profile</button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : sub === "bookings" ? (
        <section className="x-card">
          <div className="x-table-wrap">
            <table className="x-table">
              <thead><tr><th>Service / Class</th><th>Date</th><th>Client</th><th>Status</th><th className="num">Actions</th></tr></thead>
              <tbody>
                {bookings.length === 0 ? (
                  <tr><td colSpan={5}><div className="x-empty"><strong>No bookings recorded yet</strong></div></td></tr>
                ) : (
                  bookings.map((b) => (
                    <tr key={b.id}>
                      <td><strong>{b.title || `Booking #${b.id}`}</strong></td>
                      <td>{b.occurrence_date}</td>
                      <td>{b.participant_name || b.guest_name || "Client"}</td>
                      <td><span className={`x-pill ${b.status === "booked" ? "good" : b.status === "cancelled" ? "bad" : "blue"}`}>{b.status}</span></td>
                      <td className="num">
                        <div className="x-row-actions">
                          {b.family_id && b.status !== "cancelled" && (
                            <button type="button" className="x-btn sm primary" disabled={busy} onClick={() => convertBookingToInvoice(b)}>
                              Create Invoice
                            </button>
                          )}
                          {b.status === "booked" && (
                            <button type="button" className="x-btn sm danger" onClick={() => cancelBooking(b.id)}>Cancel</button>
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
      ) : (
        <section className="x-card">
          <div className="x-table-wrap">
            <table className="x-table">
              <thead><tr><th>Account</th><th className="num">Points Balance</th><th className="num">Actions</th></tr></thead>
              <tbody>
                {loyalty.map((l) => (
                  <tr key={l.family_id}>
                    <td><strong>{l.client_name || l.email}</strong><div className="x-label">{l.email}</div></td>
                    <td className="num"><strong>{l.points_balance || 0} pts</strong></td>
                    <td className="num">
                      <button type="button" className="x-btn sm primary" onClick={() => setLoyTarget(l)}>Award / Redeem</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Client Profile Slide-over */}
      {selectedClient && (
        <>
          <div className="x-drawer-backdrop" onClick={() => setSelectedClient(null)} />
          <aside className="x-drawer" aria-label="Client profile">
            <div className="x-card-head">
              <div>
                <strong>{`${selectedClient.first_name || ""} ${selectedClient.last_name || ""}`.trim()}</strong>
                <div className="x-label">{selectedClient.account_email || "No email"}</div>
              </div>
              <button type="button" className="x-btn sm" onClick={() => setSelectedClient(null)}><IconClose size={14} /></button>
            </div>
            <div className="x-drawer-scroll">
              <p><strong>Phone:</strong> {selectedClient.account_phone || "—"}</p>
              <p><strong>Segment:</strong> {selectedClient.level || "—"}</p>
              <h3 style={{ fontSize: 13.5, marginTop: 18 }}>Recent Invoices ({(selectedClient.invoices || []).length})</h3>
              {(selectedClient.invoices || []).slice(0, 5).map((inv: any) => (
                <div key={inv.id} style={{ display: "flex", justifyContent: "space-between", padding: "6px 0", borderBottom: "1px solid var(--line)" }}>
                  <span className="mono">{inv.number || `INV-${inv.id}`}</span>
                  <strong>{fmtMoney(inv.amount_cents)}</strong>
                </div>
              ))}
              <h3 style={{ fontSize: 13.5, marginTop: 18 }}>Case Notes ({(selectedClient.notes || []).length})</h3>
              <form onSubmit={addNote} style={{ display: "flex", gap: 6, marginBottom: 10 }}>
                <input className="x-input" placeholder="Add private note..." value={newNote} onChange={(e) => setNewNote(e.target.value)} />
                <button type="submit" className="x-btn sm primary" disabled={busy}>Add</button>
              </form>
              {(selectedClient.notes || []).map((n: any, i: number) => (
                <div key={i} style={{ padding: 8, background: "var(--surface-2)", borderRadius: 6, marginBottom: 6, fontSize: 12.5 }}>
                  <div>{n.note}</div>
                  <div className="x-label">{(n.created_at || "").slice(0, 10)}</div>
                </div>
              ))}
            </div>
          </aside>
        </>
      )}

      {addModal && (
        <Modal title="Add Contact" onClose={() => setAddModal(false)}>
          <form onSubmit={submitClient}>
            <div className="x-modal-body">
              <div className="x-form-row">
                <div className="x-field"><label>First Name</label><input className="x-input" required value={cFirst} onChange={(e) => setCFirst(e.target.value)} /></div>
                <div className="x-field"><label>Last Name</label><input className="x-input" value={cLast} onChange={(e) => setCLast(e.target.value)} /></div>
              </div>
              <div className="x-field"><label>Category / Level</label><input className="x-input" value={cLevel} onChange={(e) => setCLevel(e.target.value)} placeholder="VIP / Retainer / Standard" /></div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setAddModal(false)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={busy}>Save Contact</button>
            </div>
          </form>
        </Modal>
      )}

      {loyTarget && (
        <Modal title={`Loyalty Points · ${loyTarget.client_name || loyTarget.email}`} onClose={() => setLoyTarget(null)}>
          <form onSubmit={submitLoyalty}>
            <div className="x-modal-body">
              <div className="x-field"><label>Points (+ award, − redeem)</label><input className="x-input" type="number" required value={loyPts} onChange={(e) => setLoyPts(e.target.value)} /></div>
              <div className="x-field"><label>Reason</label><input className="x-input" required value={loyReason} onChange={(e) => setLoyReason(e.target.value)} /></div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setLoyTarget(null)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={busy}>Update Balance</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
