import React, { useCallback, useEffect, useState } from "react";
import { api, fmtDate, fmtDateTime, fmtMoney, toCents } from "../api";
import { IconDownload, IconPlus } from "../components/Icons";
import { Modal } from "../components/Modal";
import { Badge, EmptyState, ErrorBanner, LoadingCard } from "../components/StateNotice";

export function PayrollPage({
  isOwner = false,
  canManage = false,
  onToast,
}: {
  isOwner?: boolean;
  canManage?: boolean;
  onToast: (msg: string, bad?: boolean) => void;
}) {
  const [sub, setSub] = useState<"employees" | "timesheets" | "leave">("employees");
  const [workers, setWorkers] = useState<any[]>([]);
  const [timesheets, setTimesheets] = useState<any[]>([]);
  const [tsSummary, setTsSummary] = useState<any>(null);
  const [openEntry, setOpenEntry] = useState<any>(null);
  const [leave, setLeave] = useState<any[]>([]);
  const [canViewPay, setCanViewPay] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const [empModal, setEmpModal] = useState(false);
  const [editWorker, setEditWorker] = useState<any>(null);
  const [fn, setFn] = useState("");
  const [ln, setLn] = useState("");
  const [em, setEm] = useState("");
  const [jt, setJt] = useState("");
  const [code, setCode] = useState("");
  const [rate, setRate] = useState("45.00");

  // Historical Effective-Dated Rates Modal (Owner)
  const [rateWorker, setRateWorker] = useState<any>(null);
  const [rateHistory, setRateHistory] = useState<any[]>([]);
  const [effDate, setEffDate] = useState(new Date().toISOString().slice(0, 10));
  const [effRate, setEffRate] = useState("52.00");
  const [effSuper, setEffSuper] = useState("11.5");
  const [effNote, setEffNote] = useState("Annual award adjustment");

  const [leaveModal, setLeaveModal] = useState(false);
  const todayIso = new Date().toISOString().slice(0, 10);
  const [lType, setLType] = useState("annual");
  const [lStart, setLStart] = useState(todayIso);
  const [lEnd, setLEnd] = useState(todayIso);
  const [lReason, setLReason] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [s, l, t] = await Promise.all([api("/api/staff"), api("/api/leave"), api("/api/timesheets")]);
      setWorkers(s.workers || []);
      setCanViewPay(Boolean(s.can_view_pay));
      setLeave(l.requests || []);
      setTimesheets(t.entries || []);
      setTsSummary(t.summary || null);
      setOpenEntry(t.open_entry || null);
    } catch (err: any) {
      setError(err?.message || "Failed to load payroll & team schedules.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function toggleClock() {
    setBusy(true);
    try {
      const res = await api("/api/clock", {
        method: "POST",
        body: JSON.stringify({ action: openEntry ? "out" : "in", location: "Workspace Portal" }),
      });
      onToast(res.status === "open" ? "Shift clocked in." : "Shift finished and recorded with effective rate.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Clock action failed.", true);
    } finally {
      setBusy(false);
    }
  }

  async function openRateHistory(w: any) {
    setRateWorker(w);
    setEffRate(((w.hourly_rate_cents || 4500) / 100).toFixed(2));
    try {
      const res = await api(`/api/staff/${w.id}/rates`);
      setRateHistory(res?.rates || []);
    } catch (err: any) {
      onToast(err?.message || "Could not load rate history.", true);
    }
  }

  async function addEffectiveRate(e: React.FormEvent) {
    e.preventDefault();
    if (!rateWorker) return;
    setBusy(true);
    try {
      await api(`/api/staff/${rateWorker.id}/rates`, {
        method: "POST",
        body: JSON.stringify({
          effective_from: effDate,
          hourly_rate_cents: toCents(effRate),
          super_rate_pct: Number(effSuper || 11.5),
          note: effNote,
        }),
      });
      onToast(`Effective-dated rate saved for ${rateWorker.first_name} from ${effDate}.`);
      const res = await api(`/api/staff/${rateWorker.id}/rates`);
      setRateHistory(res?.rates || []);
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not add pay rate.", true);
    } finally {
      setBusy(false);
    }
  }

  const activeShift = Boolean(openEntry);

  return (
    <div>
      <div className="sd-page-head">
        <div>
          <h1>Payroll, Time Clock &amp; Effective Rates</h1>
          <p className="sd-page-sub">Staff profiles, historical effective-dated award rates, shift clock, leave approvals, and printable payslips</p>
        </div>
        <div className="sd-head-actions">
          <button type="button" className={`sd-btn ${activeShift ? "danger" : "emerald"}`} disabled={busy} onClick={toggleClock}>
            {activeShift ? "Clock Out (Finish Shift)" : "Clock In (Start Shift)"}
          </button>
          {isOwner && (
            <a className="sd-btn" href="/api/timesheets/csv" download>
              <IconDownload size={14} /> Timesheets CSV
            </a>
          )}
          <button type="button" className="sd-btn" onClick={() => setLeaveModal(true)}>
            Request Leave
          </button>
          {canManage && (
            <button
              type="button"
              className="sd-btn primary"
              onClick={() => {
                setEditWorker(null);
                setFn("");
                setLn("");
                setEm("");
                setJt("");
                setCode("");
                setRate("45.00");
                setEmpModal(true);
              }}
            >
              <IconPlus size={14} /> Add Employee
            </button>
          )}
        </div>
      </div>

      <div className="sd-tabs" role="tablist">
        <button type="button" role="tab" aria-selected={sub === "employees"} className={`sd-tab ${sub === "employees" ? "active" : ""}`} onClick={() => setSub("employees")}>
          Team &amp; Pay Rates ({workers.length})
        </button>
        <button type="button" role="tab" aria-selected={sub === "timesheets"} className={`sd-tab ${sub === "timesheets" ? "active" : ""}`} onClick={() => setSub("timesheets")}>
          Timesheets ({timesheets.length})
        </button>
        <button type="button" role="tab" aria-selected={sub === "leave"} className={`sd-tab ${sub === "leave" ? "active" : ""}`} onClick={() => setSub("leave")}>
          Leave Requests ({leave.length})
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {!error && loading && workers.length === 0 && <LoadingCard lines={5} />}

      {!error && !loading && sub === "employees" && (
        <section className="sd-card">
          {workers.length === 0 ? (
            <EmptyState title="No employees found" detail="Add staff members to track timesheets and pay runs." />
          ) : (
            <div className="sd-table-wrap">
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Staff ID / Name</th>
                    <th>Role / Job Title</th>
                    {canViewPay && <th className="num">Hourly Rate</th>}
                    <th style={{ textAlign: "right" }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {workers.map((w) => (
                    <tr key={w.id}>
                      <td>
                        <strong>{w.first_name} {w.last_name}</strong>
                        <div className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>{w.employee_code || `EMP-${w.id}`} · {w.email}</div>
                      </td>
                      <td>
                        <Badge tone="accent">{w.role}</Badge>{" "}
                        <span style={{ color: "var(--muted)", marginLeft: 4 }}>{w.job_title || "Staff"}</span>
                      </td>
                      {canViewPay && <td className="num"><strong>{fmtMoney(w.hourly_rate_cents)}</strong>/hr</td>}
                      <td style={{ textAlign: "right" }}>
                        <div className="sd-chip-row" style={{ justifyContent: "flex-end" }}>
                          {isOwner && (
                            <button type="button" className="sd-btn sm" onClick={() => openRateHistory(w)}>
                              Rate History
                            </button>
                          )}
                          {canManage && (
                            <button
                              type="button"
                              className="sd-btn sm"
                              onClick={() => {
                                setEditWorker(w);
                                setFn(w.first_name || "");
                                setLn(w.last_name || "");
                                setEm(w.email || "");
                                setJt(w.job_title || "");
                                setCode(w.employee_code || "");
                                setRate(((w.hourly_rate_cents || 0) / 100).toFixed(2));
                                setEmpModal(true);
                              }}
                            >
                              Edit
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

      {!error && !loading && sub === "timesheets" && (
        <section className="sd-card">
          {tsSummary && (
            <div className="sd-filter-bar">
              <span>Period Hours: <strong>{tsSummary.hours ?? 0}h</strong></span>
              {canViewPay && <span>Gross Pay Accrued: <strong>{fmtMoney(tsSummary.gross_pay_cents)}</strong></span>}
            </div>
          )}
          <div className="sd-table-wrap">
            {timesheets.length === 0 ? (
              <EmptyState title="No recorded shifts" detail="Click Clock In to start recording shifts." />
            ) : (
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Staff</th>
                    <th>Clock In / Out</th>
                    <th className="num">Duration</th>
                    {canViewPay && <th className="num">Rate / Gross</th>}
                  </tr>
                </thead>
                <tbody>
                  {timesheets.map((t) => (
                    <tr key={t.id}>
                      <td><strong>{t.first_name || ""} {t.last_name || `Staff #${t.staff_id}`}</strong></td>
                      <td className="mono" style={{ fontSize: 12 }}>
                        {fmtDateTime(t.clock_in)} → {t.clock_out ? fmtDateTime(t.clock_out) : "OPEN"}
                      </td>
                      <td className="num">{t.duration_minutes ? `${t.duration_minutes}m` : "Active"}</td>
                      {canViewPay && (
                        <td className="num">
                          {fmtMoney(t.gross_pay_cents)} ({fmtMoney(t.hourly_rate_cents)}/h)
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </section>
      )}

      {!error && !loading && sub === "leave" && (
        <section className="sd-card">
          <div className="sd-table-wrap">
            {leave.length === 0 ? (
              <EmptyState title="No leave requests" detail="Staff annual or personal leave requests appear here." />
            ) : (
              <table className="sd-table">
                <thead>
                  <tr>
                    <th>Employee / Type</th>
                    <th>Dates</th>
                    <th>Status</th>
                    {canManage && <th style={{ textAlign: "right" }}>Decision</th>}
                  </tr>
                </thead>
                <tbody>
                  {leave.map((l) => (
                    <tr key={l.id}>
                      <td>
                        <strong>{l.first_name} {l.last_name}</strong> · {l.leave_type}
                        <div style={{ fontSize: 12, color: "var(--muted)" }}>{l.reason}</div>
                      </td>
                      <td>{fmtDate(l.start_date)} → {fmtDate(l.end_date)}</td>
                      <td><Badge tone={l.status === "approved" ? "emerald" : l.status === "declined" ? "red" : "amber"}>{l.status}</Badge></td>
                      {canManage && (
                        <td style={{ textAlign: "right" }}>
                          {l.status === "pending" && (
                            <div className="sd-chip-row" style={{ justifyContent: "flex-end" }}>
                              <button
                                type="button"
                                className="sd-btn emerald sm"
                                onClick={async () => {
                                  await api(`/api/leave/${l.id}/decision`, { method: "POST", body: JSON.stringify({ decision: "approved" }) });
                                  load();
                                }}
                              >
                                Approve
                              </button>
                              <button
                                type="button"
                                className="sd-btn danger sm"
                                onClick={async () => {
                                  await api(`/api/leave/${l.id}/decision`, { method: "POST", body: JSON.stringify({ decision: "declined" }) });
                                  load();
                                }}
                              >
                                Decline
                              </button>
                            </div>
                          )}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </section>
      )}

      {rateWorker && (
        <Modal title={`Effective-Dated Pay Rates — ${rateWorker.first_name} ${rateWorker.last_name}`} onClose={() => setRateWorker(null)} wide>
          <div className="sd-modal-body">
            <p style={{ marginTop: 0, fontSize: 13, color: "var(--muted)" }}>
              Historical timesheets and payslips apply the latest rate whose effective date is on or before each shift date — preserving prior pay runs when award rates increase.
            </p>
            <form onSubmit={addEffectiveRate} style={{ marginBottom: 16, paddingBottom: 14, borderBottom: "1px solid var(--line)" }}>
              <div className="sd-form-grid">
                <div className="sd-field"><label>Effective From Date</label><input className="sd-input" type="date" required value={effDate} onChange={(e) => setEffDate(e.target.value)} /></div>
                <div className="sd-field"><label>Hourly Rate</label><input className="sd-input num" type="number" step="0.01" min="0" required value={effRate} onChange={(e) => setEffRate(e.target.value)} /></div>
              </div>
              <div className="sd-form-grid">
                <div className="sd-field"><label>Super Guarantee (%)</label><input className="sd-input num" type="number" step="0.1" value={effSuper} onChange={(e) => setEffSuper(e.target.value)} /></div>
                <div className="sd-field"><label>Award / Adjustment Note</label><input className="sd-input" value={effNote} onChange={(e) => setEffNote(e.target.value)} /></div>
              </div>
              <button type="submit" className="sd-btn primary" disabled={busy}>Add Effective Rate</button>
            </form>
            <div className="sd-label" style={{ marginBottom: 6 }}>Historical Rate Schedule</div>
            {rateHistory.length === 0 ? (
              <span style={{ color: "var(--muted)", fontSize: 13 }}>Using profile rate only.</span>
            ) : (
              <table className="sd-table">
                <thead><tr><th>Effective From</th><th>Hourly Rate</th><th>Super %</th><th>Note</th></tr></thead>
                <tbody>
                  {rateHistory.map((r) => (
                    <tr key={r.id}>
                      <td className="mono">{fmtDate(r.effective_from)}</td>
                      <td><strong>{fmtMoney(r.hourly_rate_cents)}/hr</strong></td>
                      <td>{r.super_rate_pct}%</td>
                      <td style={{ color: "var(--muted)" }}>{r.note || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </Modal>
      )}

      {empModal && (
        <Modal title={editWorker ? "Edit Employee Profile" : "Add Employee"} onClose={() => setEmpModal(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setBusy(true);
              try {
                if (editWorker) {
                  await api(`/api/staff/${editWorker.id}`, {
                    method: "PUT",
                    body: JSON.stringify({
                      first_name: fn,
                      last_name: ln,
                      email: em,
                      job_title: jt,
                      hourly_rate_cents: isOwner ? toCents(rate) : 0,
                      employee_code: code,
                    }),
                  });
                  onToast("Worker updated.");
                } else {
                  await api("/api/staff", {
                    method: "POST",
                    body: JSON.stringify({
                      first_name: fn,
                      last_name: ln,
                      email: em,
                      job_title: jt,
                      role: "staff",
                      hourly_rate_cents: isOwner ? toCents(rate) : 0,
                      employee_code: code,
                    }),
                  });
                  onToast("Employee created.");
                }
                setEmpModal(false);
                load();
              } catch (err: any) {
                onToast(err?.message || "Save failed.", true);
              } finally {
                setBusy(false);
              }
            }}
          >
            <div className="sd-modal-body">
              <div className="sd-form-grid">
                <div className="sd-field"><label>First Name</label><input className="sd-input" required value={fn} onChange={(e) => setFn(e.target.value)} /></div>
                <div className="sd-field"><label>Last Name</label><input className="sd-input" required value={ln} onChange={(e) => setLn(e.target.value)} /></div>
              </div>
              <div className="sd-field"><label>Email</label><input className="sd-input" type="email" required value={em} onChange={(e) => setEm(e.target.value)} /></div>
              <div className="sd-form-grid">
                <div className="sd-field"><label>Job Title</label><input className="sd-input" value={jt} onChange={(e) => setJt(e.target.value)} /></div>
                <div className="sd-field"><label>Employee Code</label><input className="sd-input mono" value={code} onChange={(e) => setCode(e.target.value)} /></div>
              </div>
              {isOwner && <div className="sd-field"><label>Hourly Rate</label><input className="sd-input num" type="number" step="0.01" value={rate} onChange={(e) => setRate(e.target.value)} /></div>}
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setEmpModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary" disabled={busy}>Save Employee</button>
            </div>
          </form>
        </Modal>
      )}

      {leaveModal && (
        <Modal title="Request Leave" onClose={() => setLeaveModal(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await api("/api/leave", {
                method: "POST",
                body: JSON.stringify({ leave_type: lType, start_date: lStart, end_date: lEnd, reason: lReason }),
              });
              onToast("Leave request submitted.");
              setLeaveModal(false);
              load();
            }}
          >
            <div className="sd-modal-body">
              <div className="sd-field">
                <label>Leave Type</label>
                <select className="sd-select" value={lType} onChange={(e) => setLType(e.target.value)}>
                  <option value="annual">Annual Leave</option>
                  <option value="sick">Personal / Sick Leave</option>
                  <option value="unpaid">Unpaid Leave</option>
                </select>
              </div>
              <div className="sd-form-grid">
                <div className="sd-field"><label>Start Date</label><input className="sd-input" type="date" required value={lStart} onChange={(e) => setLStart(e.target.value)} /></div>
                <div className="sd-field"><label>End Date</label><input className="sd-input" type="date" required value={lEnd} onChange={(e) => setLEnd(e.target.value)} /></div>
              </div>
              <div className="sd-field"><label>Notes</label><input className="sd-input" value={lReason} onChange={(e) => setLReason(e.target.value)} /></div>
            </div>
            <div className="sd-modal-foot">
              <button type="button" className="sd-btn" onClick={() => setLeaveModal(false)}>Cancel</button>
              <button type="submit" className="sd-btn primary">Submit Request</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
