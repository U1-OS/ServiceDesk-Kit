import React, { useCallback, useEffect, useState } from "react";
import { api, fmtDate, fmtDateTime, fmtMoney } from "../api";
import { IconPlus, IconTimeline } from "../components/Icons";
import { Modal } from "../components/Modal";
import { RouteId } from "../components/nav";
import { Badge, EmptyState, ErrorBanner, LoadingCard } from "../components/StateNotice";
import { EvidenceTarget } from "../components/TransactionEvidenceDrawer";

export function ContactsPage({
  isClientRole = false,
  onToast,
  onNavigate,
  onInspectEvidence,
}: {
  isClientRole?: boolean;
  onToast: (msg: string, bad?: boolean) => void;
  onNavigate: (route: RouteId, sub?: string) => void;
  onInspectEvidence: (t: EvidenceTarget) => void;
}) {
  const [sub, setSub] = useState<"clients" | "bookings" | "loyalty">("clients");
  const [clients, setClients] = useState<any[]>([]);
  const [bookings, setBookings] = useState<any[]>([]);
  const [loyalty, setLoyalty] = useState<any[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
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

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [p, b] = await Promise.all([api("/api/participants"), api("/api/bookings")]);
      setClients(p.participants || []);
      setBookings(b.bookings || []);
      if (!isClientRole) {
        const l = await api("/api/loyalty");
        setLoyalty(l.balances || []);
      }
    } catch (err: any) {
      setError(err?.message || "Failed to load contacts & bookings.");
    } finally {
      setLoading(false);
    }
  }, [isClientRole]);

  useEffect(() => {
    load();
  }, [load]);

  async function openClient(c: any) {
    try {
      const [detail, notes] = await Promise.all([
        api(`/api/participants/${c.id}`),
        api(`/api/participants/${c.id}/notes`),
      ]);
      setSelectedClient({
        ...detail.participant,
        bookings: detail.bookings || [],
        invoices: detail.invoices || [],
        notes: notes.notes || [],
      });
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
      onToast("CRM note recorded.");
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
      onNavigate("invoices");
    } catch (err: any) {
      onToast(err?.message || "Could not create invoice from booking.", true);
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
      <div className="sd-page-head">
        <div>
          <h1>Contacts, CRM &amp; Bookings</h1>
          <p className="sd-page-sub">Client records, timestamped CRM notes, booking-to-invoice conversion, and loyalty points</p>
        </div>
        <div className="sd-head-actions">
          <input
            className="sd-input"
            style={{ width: 220 }}
            placeholder="Search contacts..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Search contacts"
          />
          {!isClientRole && (
            <button type="button" className="sd-btn primary" onClick={() => setAddModal(true)}>
              <IconPlus size={14} /> Add Contact
            </button>
          )}
        </div>
      </div>

      <div className="sd-tabs" role="tablist">
        <button type="button" role="tab" aria-selected={sub === "clients"} className={`sd-tab ${sub === "clients" ? "active" : ""}`} onClick={() => setSub("clients")}>
          Contacts ({clients.length})
        </button>
        <button type="button" role="tab" aria-selected={sub === "bookings"} className={`sd-tab ${sub === "bookings" ? "active" : ""}`} onClick={() => setSub("bookings")}>
          Bookings ({bookings.length})
        </button>
        {!isClientRole && (
          <button type="button" role="tab" aria-selected={sub === "loyalty"} className={`sd-tab ${sub === "loyalty" ? "active" : ""}`} onClick={() => setSub("loyalty")}>
            Loyalty ({loyalty.length})
          </button>
        )}
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && clients.length === 0 && <LoadingCard lines={5} />}

      {!error && !loading && sub === "clients" && (
        <section className="sd-card">
          {filtered.length === 0 ? (
            <EmptyState title="No contacts found" detail="Add a contact or adjust search." />
          ) : (
            <div className="sd-table-wrap">
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Contact</th>
                    <th>Segment / Level</th>
                    <th>Account Note</th>
                    <th style={{ textAlign: "right" }}>Profile</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((c) => (
                    <tr key={c.id}>
                      <td><strong>{c.first_name} {c.last_name}</strong></td>
                      <td>{c.level ? <Badge tone="accent">{c.level}</Badge> : "—"}</td>
                      <td style={{ color: "var(--muted)" }}>{c.care_alert || "—"}</td>
                      <td style={{ textAlign: "right" }}>
                        <button type="button" className="sd-btn sm" onClick={() => openClient(c)}>Open CRM Profile</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {!error && !loading && sub === "bookings" && (
        <section className="sd-card">
          {bookings.length === 0 ? (
            <EmptyState title="No bookings scheduled" detail="Scheduled appointments appear here for billing conversion." />
          ) : (
            <div className="sd-table-wrap">
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Client &amp; Service</th>
                    <th>Date / Time</th>
                    <th>Status</th>
                    <th className="num">Fee / Deposit</th>
                    <th style={{ textAlign: "right" }}>Workflow</th>
                  </tr>
                </thead>
                <tbody>
                  {bookings.map((b) => (
                    <tr key={b.id}>
                      <td>
                        <strong>{b.student_name || `${b.first_name || ""} ${b.last_name || ""}`}</strong>
                        <div style={{ fontSize: 12, color: "var(--muted)" }}>{b.class_title || b.service_name || "Appointment"}</div>
                      </td>
                      <td>{fmtDate(b.occurrence_date || b.created_at)}</td>
                      <td><Badge tone={b.status === "booked" ? "emerald" : "muted"}>{b.status}</Badge></td>
                      <td className="num">{fmtMoney(b.deposit_cents || 8500)}</td>
                      <td style={{ textAlign: "right" }}>
                        <div className="sd-chip-row" style={{ justifyContent: "flex-end" }}>
                          {b.invoice_id && (
                            <button
                              type="button"
                              className="sd-btn sm"
                              onClick={() => onInspectEvidence({ entityType: "invoice", entityId: Number(b.invoice_id) })}
                            >
                              <IconTimeline size={13} /> Evidence
                            </button>
                          )}
                          {!isClientRole && !b.invoice_id && b.status === "booked" && (
                            <button type="button" className="sd-btn emerald sm" disabled={busy} onClick={() => convertBookingToInvoice(b)}>
                              Convert to Invoice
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
      )}

      {!error && !loading && sub === "loyalty" && (
        <section className="sd-card">
          {loyalty.length === 0 ? (
            <EmptyState title="No loyalty accounts" detail="Award client reward points after settled jobs." />
          ) : (
            <div className="sd-table-wrap">
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Account</th>
                    <th className="num">Points Balance</th>
                    <th style={{ textAlign: "right" }}>Award</th>
                  </tr>
                </thead>
                <tbody>
                  {loyalty.map((l) => (
                    <tr key={l.family_id}>
                      <td><strong>{l.first_name} {l.last_name}</strong></td>
                      <td className="num"><strong>{l.points_balance} pts</strong></td>
                      <td style={{ textAlign: "right" }}>
                        <button type="button" className="sd-btn sm" onClick={() => setLoyTarget(l)}>Award Points</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {selectedClient && (
        <Modal title={`${selectedClient.first_name} ${selectedClient.last_name} — Client Record`} onClose={() => setSelectedClient(null)} wide>
          <div className="sd-modal-body">
            <div style={{ marginBottom: 14 }}>
              <span className="sd-label">Linked Invoices ({selectedClient.invoices?.length || 0})</span>
              {(selectedClient.invoices || []).slice(0, 5).map((inv: any) => (
                <div key={inv.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "6px 0", borderBottom: "1px solid var(--line)" }}>
                  <span className="mono">{inv.number} · {fmtDate(inv.issue_date)}</span>
                  <div className="sd-chip-row">
                    <strong>{fmtMoney(inv.amount_cents)}</strong>
                    <button type="button" className="sd-btn sm" onClick={() => onInspectEvidence({ entityType: "invoice", entityId: inv.id, label: inv.number })}>
                      <IconTimeline size={13} /> Evidence
                    </button>
                  </div>
                </div>
              ))}
            </div>

            <div style={{ marginBottom: 12 }}>
              <span className="sd-label">CRM Notes ({selectedClient.notes?.length || 0})</span>
              {(selectedClient.notes || []).map((n: any, idx: number) => (
                <div key={n.id || idx} style={{ padding: "8px 0", borderBottom: "1px solid var(--line)", fontSize: 13 }}>
                  <div>{n.note}</div>
                  <div style={{ fontSize: 11.5, color: "var(--muted)" }}>{fmtDateTime(n.created_at)}</div>
                </div>
              ))}
            </div>

            {!isClientRole && (
              <form onSubmit={addNote} style={{ display: "flex", gap: 8 }}>
                <input className="sd-input" required value={newNote} onChange={(e) => setNewNote(e.target.value)} placeholder="Add CRM note..." />
                <button type="submit" className="sd-btn primary" disabled={busy}>Add Note</button>
              </form>
            )}
          </div>
        </Modal>
      )}

      {addModal && (
        <Modal title="Add Contact" onClose={() => setAddModal(false)}>
          <form onSubmit={submitClient}>
            <div className="sd-modal-body">
              <div className="sd-form-grid">
                <div className="sd-field"><label>First Name</label><input className="sd-input" required value={cFirst} onChange={(e) => setCFirst(e.target.value)} /></div>
                <div className="sd-field"><label>Last Name</label><input className="sd-input" required value={cLast} onChange={(e) => setCLast(e.target.value)} /></div>
              </div>
              <div className="sd-field"><label>Segment / Level</label><input className="sd-input" value={cLevel} onChange={(e) => setCLevel(e.target.value)} /></div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setAddModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary" disabled={busy}>Save Contact</button>
            </div>
          </form>
        </Modal>
      )}

      {loyTarget && (
        <Modal title={`Award Points — ${loyTarget.first_name}`} onClose={() => setLoyTarget(null)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await api("/api/loyalty/award", {
                method: "POST",
                body: JSON.stringify({ family_id: loyTarget.family_id, points_delta: Number(loyPts), reason: loyReason }),
              });
              onToast("Points updated.");
              setLoyTarget(null);
              load();
            }}
          >
            <div className="sd-modal-body">
              <div className="sd-field"><label>Points Delta</label><input className="sd-input num" type="number" required value={loyPts} onChange={(e) => setLoyPts(e.target.value)} /></div>
              <div className="sd-field"><label>Reason</label><input className="sd-input" required value={loyReason} onChange={(e) => setLoyReason(e.target.value)} /></div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setLoyTarget(null)}>Cancel</button>
              <button type="submit" className="sd-btn primary">Award</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
