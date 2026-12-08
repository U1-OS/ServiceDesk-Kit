import React, { useEffect, useState } from "react";
import { api, fmtMoney } from "../api";

export function PayrollPage() {
  const [workers, setWorkers] = useState<any[]>([]);
  const [leave, setLeave] = useState<any[]>([]);
  const [canViewPay, setCanViewPay] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api("/api/staff"),
      api("/api/leave"),
    ])
      .then(([s, l]) => {
        setWorkers(s.workers || []);
        setCanViewPay(Boolean(s.can_view_pay));
        setLeave(l.requests || []);
      })
      .catch((error) => setLoadError(error.message || "Request failed."))
      .finally(() => setLoading(false));
  }, []);

  if (loadError) return <div className="x-notice" role="alert"><strong>Unable to load payroll.</strong> {loadError} <button className="x-btn sm" onClick={() => window.location.reload()}>Retry</button></div>;

  return (
    <div>
      <div className="x-page-head">
        <div>
          <h1>Payroll &amp; Team</h1>
          <p className="x-page-sub">Employees, Staff IDs, tenure, hourly rates (owner-only), and leave requests</p>
        </div>
      </div>

      {loading ? (
        <div className="x-card"><div className="x-card-body">Loading team...</div></div>
      ) : (
        <div className="x-col">
          <section className="x-card">
            <div className="x-card-head">
              <h2 className="x-card-title plain">Employees ({workers.length})</h2>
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
                  </tr>
                </thead>
                <tbody>
                  {workers.length === 0 ? (
                    <tr><td colSpan={5} style={{ textAlign: "center", color: "var(--muted)", padding: 28 }}>No employees recorded.</td></tr>
                  ) : (
                    workers.map((w) => (
                      <tr key={w.id}>
                        <td style={{ fontFamily: "var(--mono)", fontWeight: 600 }}>{w.employee_code || `EMP-${w.id}`}</td>
                        <td>
                          <strong>{`${w.first_name || ""} ${w.last_name || ""}`.trim() || w.email}</strong>
                          <div className="x-label">{w.email}</div>
                        </td>
                        <td>
                          <span className="x-pill blue">{w.role}</span> {w.job_title ? `· ${w.job_title}` : ""}
                        </td>
                        <td>{w.tenure_label || w.start_date || "—"}</td>
                        {canViewPay && <td className="num">{w.hourly_rate_cents ? `${fmtMoney(w.hourly_rate_cents)}/hr` : "—"}</td>}
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>

          <section className="x-card">
            <div className="x-card-head">
              <h2 className="x-card-title plain">Leave Requests ({leave.length})</h2>
            </div>
            <div className="x-table-wrap">
              <table className="x-table">
                <thead>
                  <tr>
                    <th>Employee</th>
                    <th>Type</th>
                    <th>Dates</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {leave.length === 0 ? (
                    <tr><td colSpan={4} style={{ textAlign: "center", color: "var(--muted)", padding: 24 }}>No leave requests.</td></tr>
                  ) : (
                    leave.map((lr) => (
                      <tr key={lr.id}>
                        <td><strong>{lr.staff_name || `Staff #${lr.staff_id}`}</strong></td>
                        <td>{lr.leave_type}</td>
                        <td>{lr.start_date} → {lr.end_date}</td>
                        <td><span className={`x-pill ${lr.status === "approved" ? "good" : "warn"}`}>{lr.status}</span></td>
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
