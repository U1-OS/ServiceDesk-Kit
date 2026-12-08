import React, { useEffect, useState } from "react";
import { api, fmtMoney, toCents } from "../api";
import { IconPlus } from "../components/Icons";
import { Modal } from "../components/Modal";

export function PayrollPage({
  isOwner = false,
  canManage = false,
  onToast,
}: {
  isOwner?: boolean;
  canManage?: boolean;
  onToast: (msg: string, bad?: boolean) => void;
}) {
  const [sub, setSub] = useState("employees");
  const [workers, setWorkers] = useState<any[]>([]);
  const [timesheets, setTimesheets] = useState<any[]>([]);
  const [tsTotals, setTsTotals] = useState<any>(null);
  const [openEntry, setOpenEntry] = useState<any>(null);
  const [leave, setLeave] = useState<any[]>([]);
  const [canViewPay, setCanViewPay] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const [empModal, setEmpModal] = useState(false);
  const [editWorker, setEditWorker] = useState<any>(null);
  const [leaveModal, setLeaveModal] = useState(false);

  const todayIso = new Date().toISOString().slice(0, 10);
  const [fn, setFn] = useState("");
  const [ln, setLn] = useState("");
  const [em, setEm] = useState("");
  const [jt, setJt] = useState("");
  const [code, setCode] = useState("");
  const [rate, setRate] = useState("45.00");

  const [lType, setLType] = useState("annual");
  const [lStart, setLStart] = useState(todayIso);
  const [lEnd, setLEnd] = useState(todayIso);
  const [lReason, setLReason] = useState("");

  async function load() {
    setLoading(true);
    try {
      const [s, l, t] = await Promise.all([
        api("/api/staff").catch(() => ({ workers: [], can_view_pay: false })),
        api("/api/leave").catch(() => ({ requests: [] })),
        api("/api/timesheets").catch(() => ({ entries: [], summary: null })),
      ]);
      setWorkers(s.workers || []);
      setCanViewPay(Boolean(s.can_view_pay));
      setLeave(l.requests || []);
      setTimesheets(t.entries || []);
      setTsTotals(t.summary || null);
      setOpenEntry(t.open_entry || null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function toggleClock() {
    setBusy(true);
    try {
      const res = await api("/api/clock", {
        method: "POST",
        body: JSON.stringify({ action: openEntry ? "out" : "in", location: "Portal" }),
      });
      onToast(res.status === "open" ? "Shift started." : "Shift finished and logged.");
      load();
    } catch (err: any) {
      onToast(err?.message || "Clock action failed.", true);
    } finally {
      setBusy(false);
    }
  }

  async function decideLeave(id: number, decision: "approved" | "declined") {
    try {
      await api(`/api/leave/${id}/decision`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
      onToast(`Leave ${decision}.`);
      load();
    } catch (err: any) {
      onToast(err?.message || "Decision failed.", true);
    }
  }

  async function submitWorker(e: React.FormEvent) {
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
            phone: editWorker.phone || "",
            date_of_birth: editWorker.date_of_birth || "",
            job_title: jt,
            emergency_contact: editWorker.emergency_contact || "",
            hourly_rate_cents: isOwner ? toCents(rate) : 0,
            employee_code: code,
            start_date: editWorker.start_date || "",
          }),
        });
        onToast("Worker profile updated.");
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
        onToast("Employee added.");
      }
      setEmpModal(false);
      setEditWorker(null);
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not save employee.", true);
    } finally {
      setBusy(false);
    }
  }

  async function submitLeave(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api("/api/leave", {
        method: "POST",
        body: JSON.stringify({
          leave_type: lType,
          start_date: lStart,
          end_date: lEnd,
          reason: lReason,
        }),
      });
      onToast("Leave request submitted.");
      setLeaveModal(false);
      setLReason("");
      load();
    } catch (err: any) {
      onToast(err?.message || "Could not submit leave request.", true);
    } finally {
      setBusy(false);
    }
  }

  function openNewEmp() {
    setEditWorker(null);
    setFn("");
    setLn("");
    setEm("");
    setJt("");
    setCode("");
    setRate("45.00");
    setEmpModal(true);
  }

  function openEditEmp(w: any) {
    setEditWorker(w);
    setFn(w.first_name || "");
    setLn(w.last_name || "");
    setEm(w.email || "");
    setJt(w.job_title || "");
    setCode(w.employee_code || "");
    setRate(((w.hourly_rate_cents || 0) / 100).toFixed(2));
    setEmpModal(true);
  }

  const activeShift = Boolean(openEntry);

  return (
    <div>
      <div className="x-page-head">
        <div>
          <h1>Payroll &amp; Team</h1>
          <p className="x-page-sub">Employees, Staff IDs, shift time clock, leave &amp; printable payslips</p>
        </div>
        <div className="x-head-actions">
          <button type="button" className={`x-btn ${activeShift ? "danger" : "green"}`} disabled={busy} onClick={toggleClock}>
            {activeShift ? "Finish Shift" : "Start Shift"}
          </button>
          {isOwner && <a className="x-btn" href="/api/timesheets/csv" download>Timesheets CSV</a>}
          {canManage && (
            <button type="button" className="x-btn primary" onClick={openNewEmp}>
              <IconPlus size={14} /> Add Employee
            </button>
          )}
        </div>
      </div>

      <div className="x-tabs" role="tablist">
        {[
          ["employees", `Employees (${workers.length})`],
          ["timesheets", `Time Clock & Shifts (${timesheets.length})`],
          ["leave", `Leave (${leave.length})`],
        ].map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={sub === id} className={`x-tab ${sub === id ? "active" : ""}`} onClick={() => setSub(id)}>
            {label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="x-card"><div className="x-card-body"><div className="x-skel" style={{ height: 140 }} /></div></div>
      ) : sub === "employees" ? (
        <section className="x-card">
          <div className="x-card-head">
            <h2 className="x-card-title plain">Staff Directory</h2>
            <span className="x-label">{canViewPay ? "Owner view: pay rates & payslips enabled" : "Pay rates hidden from non-owners"}</span>
          </div>
          <div className="x-table-wrap">
            <table className="x-table">
              <thead>
                <tr>
                  <th>Staff ID</th>
                  <th>Employee</th>
                  <th>Role / Title</th>
                  <th>Tenure</th>
                  {canViewPay && <th className="num">Hourly Rate</th>}
                  {(canManage || isOwner) && <th className="num">Actions</th>}
                </tr>
              </thead>
              <tbody>
                {workers.length === 0 ? (
                  <tr><td colSpan={6}><div className="x-empty"><strong>No team members found</strong></div></td></tr>
                ) : (
                  workers.map((w) => (
                    <tr key={w.id}>
                      <td className="mono" style={{ fontWeight: 700 }}>{w.employee_code || `EMP-${w.id}`}</td>
                      <td>
                        <strong>{`${w.first_name || ""} ${w.last_name || ""}`.trim() || w.email}</strong>
                        {w.email && <div className="x-label">{w.email}</div>}
                      </td>
                      <td><span className="x-pill blue">{w.role}</span> {w.job_title ? `· ${w.job_title}` : ""}</td>
                      <td>{w.tenure_label || w.start_date || "—"}</td>
                      {canViewPay && <td className="num">{w.hourly_rate_cents ? `${fmtMoney(w.hourly_rate_cents)}/hr` : "—"}</td>}
                      {(canManage || isOwner) && (
                        <td className="num">
                          <div className="x-row-actions">
                            {canManage && <button type="button" className="x-btn sm" onClick={() => openEditEmp(w)}>Edit</button>}
                            {isOwner && (
                              <a className="x-btn sm primary" href={`/api/payroll/payslip/${w.id}/print`} target="_blank" rel="noopener">
                                Payslip
                              </a>
                            )}
                          </div>
                        </td>
                      )}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : sub === "timesheets" ? (
        <section className="x-card">
          <div className="x-card-head">
            <h2 className="x-card-title plain">Recorded Shifts</h2>
            <button type="button" className="x-btn sm primary" disabled={busy} onClick={toggleClock}>
              {activeShift ? "Finish Active Shift" : "Clock In Now"}
            </button>
          </div>
          <div className="x-table-wrap">
            <table className="x-table">
              <thead><tr><th>Staff</th><th>Clock In</th><th>Clock Out</th><th className="num">Hours</th></tr></thead>
              <tbody>
                {timesheets.length === 0 ? (
                  <tr><td colSpan={4}><div className="x-empty"><strong>No shift entries recorded yet</strong></div></td></tr>
                ) : (
                  timesheets.map((ts) => {
                    const who = `${ts.first_name || ""} ${ts.last_name || ""}`.trim() || ts.staff_name || `Staff #${ts.staff_id}`;
                    const hrs = ts.hours != null ? Number(ts.hours) : ts.duration_minutes != null ? Number(ts.duration_minutes) / 60 : null;
                    return (
                      <tr key={ts.id}>
                        <td><strong>{who}</strong></td>
                        <td>{(ts.clock_in || "").slice(0, 16).replace("T", " ")}</td>
                        <td>{ts.clock_out ? ts.clock_out.slice(0, 16).replace("T", " ") : <span className="x-pill good">Active now</span>}</td>
                        <td className="num">{hrs != null ? `${hrs.toFixed(2)}h` : "—"}</td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : (
        <section className="x-card">
          <div className="x-card-head">
            <h2 className="x-card-title plain">Leave Requests</h2>
            <button type="button" className="x-btn primary sm" onClick={() => setLeaveModal(true)}>+ Request Leave</button>
          </div>
          <div className="x-table-wrap">
            <table className="x-table">
              <thead><tr><th>Employee</th><th>Type</th><th>Dates</th><th>Status</th>{canManage && <th className="num">Decision</th>}</tr></thead>
              <tbody>
                {leave.length === 0 ? (
                  <tr><td colSpan={5}><div className="x-empty"><strong>No leave requests submitted</strong></div></td></tr>
                ) : (
                  leave.map((lr) => (
                    <tr key={lr.id}>
                      <td><strong>{lr.staff_name || `Staff #${lr.staff_id}`}</strong><div className="x-label">{lr.reason}</div></td>
                      <td>{lr.leave_type}</td>
                      <td>{lr.start_date} → {lr.end_date}</td>
                      <td><span className={`x-pill ${lr.status === "approved" ? "good" : lr.status === "declined" ? "bad" : "warn"}`}>{lr.status}</span></td>
                      {canManage && (
                        <td className="num">
                          {lr.status === "pending" && (
                            <div className="x-row-actions">
                              <button type="button" className="x-btn sm green" onClick={() => decideLeave(lr.id, "approved")}>Approve</button>
                              <button type="button" className="x-btn sm danger" onClick={() => decideLeave(lr.id, "declined")}>Decline</button>
                            </div>
                          )}
                        </td>
                      )}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {empModal && (
        <Modal title={editWorker ? "Edit Employee Profile" : "Add Employee"} onClose={() => setEmpModal(false)}>
          <form onSubmit={submitWorker}>
            <div className="x-modal-body">
              <div className="x-form-row">
                <div className="x-field"><label>First Name</label><input className="x-input" required value={fn} onChange={(e) => setFn(e.target.value)} /></div>
                <div className="x-field"><label>Last Name</label><input className="x-input" value={ln} onChange={(e) => setLn(e.target.value)} /></div>
              </div>
              <div className="x-form-row">
                <div className="x-field"><label>Email</label><input className="x-input" type="email" required value={em} onChange={(e) => setEm(e.target.value)} /></div>
                <div className="x-field"><label>Staff ID</label><input className="x-input mono" value={code} onChange={(e) => setCode(e.target.value)} placeholder="EMP-0004" /></div>
              </div>
              <div className="x-form-row">
                <div className="x-field"><label>Job Title</label><input className="x-input" value={jt} onChange={(e) => setJt(e.target.value)} placeholder="Instructor / Technician" /></div>
                {isOwner && <div className="x-field"><label>Hourly Rate</label><input className="x-input" inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} /></div>}
              </div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setEmpModal(false)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={busy}>Save Employee</button>
            </div>
          </form>
        </Modal>
      )}

      {leaveModal && (
        <Modal title="Request Leave" onClose={() => setLeaveModal(false)}>
          <form onSubmit={submitLeave}>
            <div className="x-modal-body">
              <div className="x-field">
                <label>Leave Type</label>
                <select className="x-select" value={lType} onChange={(e) => setLType(e.target.value)}>
                  <option value="annual">Annual Leave</option>
                  <option value="sick">Sick / Personal</option>
                  <option value="unpaid">Unpaid Leave</option>
                </select>
              </div>
              <div className="x-form-row">
                <div className="x-field"><label>Start Date</label><input className="x-input" type="date" required value={lStart} onChange={(e) => setLStart(e.target.value)} /></div>
                <div className="x-field"><label>End Date</label><input className="x-input" type="date" required value={lEnd} onChange={(e) => setLEnd(e.target.value)} /></div>
              </div>
              <div className="x-field"><label>Reason</label><textarea className="x-textarea" value={lReason} onChange={(e) => setLReason(e.target.value)} /></div>
            </div>
            <div className="x-modal-foot">
              <button type="button" className="x-btn" onClick={() => setLeaveModal(false)}>Cancel</button>
              <button type="submit" className="x-btn primary" disabled={busy}>Submit Request</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
