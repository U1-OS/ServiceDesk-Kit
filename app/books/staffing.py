"""Worker profiles with auto-assigned Employee IDs (EMP-0001...), DOB, phone, email, photo integration,
and Staff Leave / Time-Off / Sick requests linked into the Weekly Roster Calendar.
"""
from __future__ import annotations

from datetime import date

from ..db import audit
from ..errors import PortalError
from ..security import new_token, now_iso, password_hash

STAFF_ROLES = ("owner", "manager", "staff")
LEAVE_TYPES = ("annual", "sick", "personal", "unpaid")
LEAVE_DECISIONS = ("approved", "declined")


def _next_employee_code(conn) -> str:
    rows = conn.execute("SELECT employee_code FROM staff_profiles").fetchall()
    used = {r["employee_code"] for r in rows}
    seq = len(used) + 1
    while True:
        cand = f"EMP-{seq:04d}"
        if cand not in used:
            return cand
        seq += 1


def ensure_employee_codes(conn) -> None:
    """Auto-assign a unique EMP-XXXX code to every active owner/manager/staff user who doesn't have one yet."""
    for col, coldef in (
        ("resume_key", "TEXT NOT NULL DEFAULT ''"),
        ("resume_name", "TEXT NOT NULL DEFAULT ''"),
        ("resume_mime", "TEXT NOT NULL DEFAULT ''"),
    ):
        try:
            conn.execute(f"ALTER TABLE staff_profiles ADD COLUMN {col} {coldef}")
        except Exception:
            pass
    users = conn.execute(
        "SELECT id, phone FROM users WHERE active=1 AND role IN ('owner','manager','staff') ORDER BY id"
    ).fetchall()
    existing = {r["user_id"] for r in conn.execute("SELECT user_id FROM staff_profiles").fetchall()}
    ts = now_iso()
    for u in users:
        if u["id"] not in existing:
            code = _next_employee_code(conn)
            conn.execute(
                "INSERT INTO staff_profiles(user_id, employee_code, phone, updated_at) VALUES(?,?,?,?)",
                (u["id"], code, u["phone"] or "", ts),
            )
            existing.add(u["id"])


def list_workers(conn) -> list[dict]:
    ensure_employee_codes(conn)
    rows = conn.execute(
        """SELECT u.id, u.email, u.first_name, u.last_name, u.role, u.phone AS user_phone,
                  u.avatar_url, u.active, u.created_at,
                  p.employee_code, p.date_of_birth, p.phone AS profile_phone,
                  p.job_title, p.emergency_contact, p.hourly_rate_cents,
                  p.resume_key, p.resume_name
           FROM users u
           LEFT JOIN staff_profiles p ON p.user_id = u.id
           WHERE u.active = 1 AND u.role IN ('owner','manager','staff')
           ORDER BY p.employee_code, u.first_name, u.last_name"""
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["phone"] = d["profile_phone"] or d["user_phone"] or ""
        d["has_resume"] = bool(d.pop("resume_key", ""))
        out.append(d)
    return out


def create_worker(conn, data: dict, *, actor_id: int) -> dict:
    email = (data.get("email") or "").strip().lower()
    if not email or "@" not in email:
        raise PortalError(400, "Valid email address is required.")
    if conn.execute("SELECT 1 FROM users WHERE LOWER(email)=?", (email,)).fetchone():
        raise PortalError(409, "An account with this email already exists.")
    role = data.get("role", "staff")
    if role not in ("staff", "manager"):
        role = "staff"
    dob = (data.get("date_of_birth") or "").strip()
    if dob:
        try:
            date.fromisoformat(dob)
        except ValueError as exc:
            raise PortalError(400, "Invalid date of birth.") from exc
    phone = (data.get("phone") or "").strip()[:40]
    pw = (data.get("password") or "").strip() or new_token(18)
    ts = now_iso()
    uid = conn.execute(
        "INSERT INTO users(email, first_name, last_name, role, phone, password_hash, active, created_at) "
        "VALUES(?,?,?,?,?,?,1,?)",
        (email, data["first_name"].strip()[:80], (data.get("last_name") or "").strip()[:80], role, phone, password_hash(pw), ts),
    ).lastrowid
    code = _next_employee_code(conn)
    conn.execute(
        "INSERT INTO staff_profiles(user_id, employee_code, date_of_birth, phone, job_title, emergency_contact, hourly_rate_cents, updated_at) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (uid, code, dob, phone, (data.get("job_title") or "").strip()[:80], (data.get("emergency_contact") or "").strip()[:160],
         max(0, int(data.get("hourly_rate_cents") or 0)), ts),
    )
    audit(conn, actor_id, "worker_create", "user", uid, f"{code} {email}")
    return next(w for w in list_workers(conn) if w["id"] == uid)


def update_worker(conn, user_id: int, data: dict, *, actor_id: int) -> dict:
    ensure_employee_codes(conn)
    row = conn.execute("SELECT id, email, role FROM users WHERE id=? AND active=1 AND role IN ('owner','manager','staff')", (user_id,)).fetchone()
    if not row:
        raise PortalError(404, "Worker not found.")
    dob = (data.get("date_of_birth") or "").strip()
    if dob:
        try:
            date.fromisoformat(dob)
        except ValueError as exc:
            raise PortalError(400, "Invalid date of birth.") from exc
    email = (data.get("email") or row["email"]).strip().lower()
    if email != row["email"].lower():
        if conn.execute("SELECT 1 FROM users WHERE LOWER(email)=? AND id<>?", (email, user_id)).fetchone():
            raise PortalError(409, "Another account already uses this email.")
    phone = (data.get("phone") or "").strip()[:40]
    conn.execute(
        "UPDATE users SET first_name=?, last_name=?, email=?, phone=? WHERE id=?",
        (data["first_name"].strip()[:80], (data.get("last_name") or "").strip()[:80], email, phone, user_id),
    )
    conn.execute(
        "UPDATE staff_profiles SET date_of_birth=?, phone=?, job_title=?, emergency_contact=?, hourly_rate_cents=?, updated_at=? WHERE user_id=?",
        (dob, phone, (data.get("job_title") or "").strip()[:80], (data.get("emergency_contact") or "").strip()[:160],
         max(0, int(data.get("hourly_rate_cents") or 0)), now_iso(), user_id),
    )
    audit(conn, actor_id, "worker_update", "user", user_id, email)
    return next(w for w in list_workers(conn) if w["id"] == user_id)


# ---------- Time-Off, Sick Leave & Unavailability ----------
def list_leave(conn, *, staff_id: int | None = None) -> list[dict]:
    ensure_employee_codes(conn)
    if staff_id is not None:
        rows = conn.execute(
            """SELECT l.*, u.first_name, u.last_name, u.role, p.employee_code
               FROM staff_leave l
               JOIN users u ON u.id = l.staff_id
               LEFT JOIN staff_profiles p ON p.user_id = l.staff_id
               WHERE l.staff_id = ?
               ORDER BY l.start_date DESC, l.id DESC""",
            (staff_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT l.*, u.first_name, u.last_name, u.role, p.employee_code
               FROM staff_leave l
               JOIN users u ON u.id = l.staff_id
               LEFT JOIN staff_profiles p ON p.user_id = l.staff_id
               ORDER BY CASE l.status WHEN 'pending' THEN 0 ELSE 1 END, l.start_date DESC, l.id DESC"""
        ).fetchall()
    return [dict(r) for r in rows]


def request_leave(conn, *, staff_id: int, leave_type: str, start_date: str, end_date: str, reason: str, actor_id: int, auto_approve: bool = False) -> dict:
    if leave_type not in LEAVE_TYPES:
        raise PortalError(400, "Invalid leave type.")
    try:
        sd = date.fromisoformat(start_date)
        ed = date.fromisoformat(end_date)
    except ValueError as exc:
        raise PortalError(400, "Invalid leave dates.") from exc
    if ed < sd:
        raise PortalError(400, "End date must be on or after start date.")
    status = "approved" if auto_approve else "pending"
    lid = conn.execute(
        "INSERT INTO staff_leave(staff_id, leave_type, start_date, end_date, reason, status, reviewed_by, created_at) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (staff_id, leave_type, start_date, end_date, (reason or "").strip()[:400], status, actor_id if auto_approve else None, now_iso()),
    ).lastrowid
    audit(conn, actor_id, f"leave_{leave_type}", "staff_leave", lid, f"{start_date}..{end_date} {status}")
    return next(r for r in list_leave(conn) if r["id"] == lid)


def decide_leave(conn, leave_id: int, decision: str, *, actor_id: int) -> dict:
    if decision not in LEAVE_DECISIONS:
        raise PortalError(400, "Invalid decision.")
    row = conn.execute("SELECT id FROM staff_leave WHERE id=?", (leave_id,)).fetchone()
    if not row:
        raise PortalError(404, "Leave request not found.")
    conn.execute("UPDATE staff_leave SET status=?, reviewed_by=? WHERE id=?", (decision, actor_id, leave_id))
    audit(conn, actor_id, f"leave_{decision}", "staff_leave", leave_id)
    return next(r for r in list_leave(conn) if r["id"] == leave_id)
