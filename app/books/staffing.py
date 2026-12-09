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
    used = {str(r["employee_code"] or "").strip().upper() for r in rows}
    max_seq = 0
    for code in used:
        if code.startswith("EMP-"):
            tail = code[4:]
            if tail.isdigit():
                max_seq = max(max_seq, int(tail))
    seq = max(max_seq + 1, 1)
    while True:
        cand = f"EMP-{seq:04d}"
        if cand not in used:
            return cand
        seq += 1


def _tenure_info(start_str: str) -> tuple[int, str]:
    if not start_str:
        return 0, "—"
    try:
        sd = date.fromisoformat(start_str[:10])
    except ValueError:
        return 0, "—"
    today = date.today()
    days = (today - sd).days
    if days < 0:
        return days, f"Starts in {abs(days)}d"
    if days == 0:
        return 0, "Started today"
    years = days // 365
    rem = days % 365
    months = rem // 30
    rem_days = rem % 30
    parts = []
    if years:
        parts.append(f"{years} yr" + ("s" if years != 1 else ""))
    if months:
        parts.append(f"{months} mo" + ("s" if months != 1 else ""))
    if not years and (rem_days or not parts):
        parts.append(f"{rem_days} day" + ("s" if rem_days != 1 else ""))
    return days, " ".join(parts)


def ensure_employee_codes(conn) -> None:
    """Auto-assign a unique EMP-XXXX code and start_date to every active owner/manager/staff user."""
    columns = conn.columns("staff_profiles")
    for col, coldef in (
        ("start_date", "TEXT NOT NULL DEFAULT ''"),
        ("resume_key", "TEXT NOT NULL DEFAULT ''"),
        ("resume_name", "TEXT NOT NULL DEFAULT ''"),
        ("resume_mime", "TEXT NOT NULL DEFAULT ''"),
    ):
        if col not in columns:
            conn.execute(f"ALTER TABLE staff_profiles ADD COLUMN {col} {coldef}")
    users = conn.execute(
        "SELECT id, phone, created_at FROM users WHERE active=1 AND role IN ('owner','manager','staff') ORDER BY id"
    ).fetchall()
    existing_rows = conn.execute("SELECT user_id, employee_code, start_date FROM staff_profiles").fetchall()
    existing = {r["user_id"]: dict(r) for r in existing_rows}
    ts = now_iso()
    for u in users:
        default_start = str(u["created_at"] or ts)[:10]
        if u["id"] not in existing:
            code = _next_employee_code(conn)
            conn.execute(
                "INSERT INTO staff_profiles(user_id, employee_code, phone, start_date, updated_at) VALUES(?,?,?,?,?)",
                (u["id"], code, u["phone"] or "", default_start, ts),
            )
            existing[u["id"]] = {"employee_code": code, "start_date": default_start}
        else:
            cur = existing[u["id"]]
            if not (cur.get("employee_code") or "").strip():
                code = _next_employee_code(conn)
                conn.execute("UPDATE staff_profiles SET employee_code=?, updated_at=? WHERE user_id=?", (code, ts, u["id"]))
            if not (cur.get("start_date") or "").strip():
                conn.execute("UPDATE staff_profiles SET start_date=?, updated_at=? WHERE user_id=?", (default_start, ts, u["id"]))


def list_workers(conn) -> list[dict]:
    ensure_employee_codes(conn)
    rows = conn.execute(
        """SELECT u.id, u.email, u.first_name, u.last_name, u.role, u.phone AS user_phone,
                  u.avatar_url, u.active, u.created_at,
                  p.employee_code, p.date_of_birth, p.phone AS profile_phone,
                  p.job_title, p.emergency_contact, p.hourly_rate_cents,
                  p.start_date, p.resume_key, p.resume_name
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
        sd = (d.get("start_date") or str(d.get("created_at") or "")[:10]).strip()
        d["start_date"] = sd
        tdays, tlabel = _tenure_info(sd)
        d["tenure_days"] = tdays
        d["tenure_label"] = tlabel
        out.append(d)
    return out


def _normalize_code(raw: str) -> str:
    cleaned = "".join(ch for ch in (raw or "").strip().upper() if ch.isalnum() or ch in "-_")[:32]
    return cleaned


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
    start_d = (data.get("start_date") or "").strip() or date.today().isoformat()
    try:
        date.fromisoformat(start_d)
    except ValueError as exc:
        raise PortalError(400, "Invalid start date.") from exc
    phone = (data.get("phone") or "").strip()[:40]
    pw = (data.get("password") or "").strip() or new_token(18)
    ts = now_iso()
    custom_code = _normalize_code(data.get("employee_code") or "")
    if custom_code:
        if conn.execute("SELECT 1 FROM staff_profiles WHERE UPPER(employee_code)=?", (custom_code,)).fetchone():
            raise PortalError(409, f"Staff ID {custom_code} is already in use.")
        code = custom_code
    else:
        code = _next_employee_code(conn)
    uid = conn.execute(
        "INSERT INTO users(email, first_name, last_name, role, phone, password_hash, active, created_at) "
        "VALUES(?,?,?,?,?,?,1,?)",
        (email, data["first_name"].strip()[:80], (data.get("last_name") or "").strip()[:80], role, phone, password_hash(pw), ts),
    ).lastrowid
    rate = max(0, int(data.get("hourly_rate_cents") or 0))
    conn.execute(
        "INSERT INTO staff_profiles(user_id, employee_code, date_of_birth, phone, job_title, emergency_contact, hourly_rate_cents, start_date, updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (uid, code, dob, phone, (data.get("job_title") or "").strip()[:80], (data.get("emergency_contact") or "").strip()[:160],
         rate, start_d, ts),
    )
    conn.execute(
        "INSERT INTO staff_rate_history(staff_id, effective_from, hourly_rate_cents, super_rate_pct, note, created_by, created_at) "
        "VALUES(?,?,?,?,?,?,?)",
        (uid, start_d, rate, 11.5, "Initial engagement rate", actor_id, ts),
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
    cur_prof = conn.execute("SELECT employee_code, start_date FROM staff_profiles WHERE user_id=?", (user_id,)).fetchone()
    start_d = (data.get("start_date") or (cur_prof["start_date"] if cur_prof else "") or date.today().isoformat()).strip()
    try:
        date.fromisoformat(start_d)
    except ValueError as exc:
        raise PortalError(400, "Invalid start date.") from exc
    code = _normalize_code(data.get("employee_code") or "") or (cur_prof["employee_code"] if cur_prof else _next_employee_code(conn))
    if conn.execute("SELECT 1 FROM staff_profiles WHERE UPPER(employee_code)=? AND user_id<>?", (code, user_id)).fetchone():
        raise PortalError(409, f"Staff ID {code} is already in use.")
    email = (data.get("email") or row["email"]).strip().lower()
    if email != row["email"].lower():
        if conn.execute("SELECT 1 FROM users WHERE LOWER(email)=? AND id<>?", (email, user_id)).fetchone():
            raise PortalError(409, "Another account already uses this email.")
    phone = (data.get("phone") or "").strip()[:40]
    conn.execute(
        "UPDATE users SET first_name=?, last_name=?, email=?, phone=? WHERE id=?",
        (data["first_name"].strip()[:80], (data.get("last_name") or "").strip()[:80], email, phone, user_id),
    )
    new_rate = max(0, int(data.get("hourly_rate_cents") or 0))
    old_prof = conn.execute("SELECT hourly_rate_cents FROM staff_profiles WHERE user_id=?", (user_id,)).fetchone()
    conn.execute(
        "UPDATE staff_profiles SET employee_code=?, date_of_birth=?, phone=?, job_title=?, emergency_contact=?, hourly_rate_cents=?, start_date=?, updated_at=? WHERE user_id=?",
        (code, dob, phone, (data.get("job_title") or "").strip()[:80], (data.get("emergency_contact") or "").strip()[:160],
         new_rate, start_d, now_iso(), user_id),
    )
    if not old_prof or int(old_prof["hourly_rate_cents"] or 0) != new_rate:
        conn.execute(
            "INSERT INTO staff_rate_history(staff_id, effective_from, hourly_rate_cents, super_rate_pct, note, created_by, created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (user_id, date.today().isoformat(), new_rate, 11.5, "Profile rate update", actor_id, now_iso()),
        )
    audit(conn, actor_id, "worker_update", "user", user_id, f"{code} {email}")
    return next(w for w in list_workers(conn) if w["id"] == user_id)


def list_rate_history(conn, staff_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM staff_rate_history WHERE staff_id=? ORDER BY effective_from DESC, id DESC",
        (staff_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def add_rate_history(
    conn,
    *,
    staff_id: int,
    effective_from: str,
    hourly_rate_cents: int,
    super_rate_pct: float = 11.5,
    note: str = "",
    actor_id: int,
) -> dict:
    try:
        date.fromisoformat(effective_from)
    except ValueError as exc:
        raise PortalError(400, "Invalid effective_from date.") from exc
    if not conn.execute("SELECT 1 FROM users WHERE id=? AND active=1 AND role IN ('owner','manager','staff')", (staff_id,)).fetchone():
        raise PortalError(404, "Worker not found.")
    rid = conn.execute(
        "INSERT INTO staff_rate_history(staff_id, effective_from, hourly_rate_cents, super_rate_pct, note, created_by, created_at) "
        "VALUES(?,?,?,?,?,?,?)",
        (staff_id, effective_from, max(0, int(hourly_rate_cents)), float(super_rate_pct), (note or "").strip()[:200], actor_id, now_iso()),
    ).lastrowid
    # If effective_from <= today and this is the latest effective row, sync active profile rate
    latest = conn.execute(
        "SELECT hourly_rate_cents FROM staff_rate_history WHERE staff_id=? AND effective_from<=? ORDER BY effective_from DESC, id DESC LIMIT 1",
        (staff_id, date.today().isoformat()),
    ).fetchone()
    if latest:
        conn.execute("UPDATE staff_profiles SET hourly_rate_cents=?, updated_at=? WHERE user_id=?",
                     (int(latest["hourly_rate_cents"]), now_iso(), staff_id))
    audit(conn, actor_id, "staff_rate_add", "user", staff_id, f"{effective_from} {hourly_rate_cents}c")
    return dict(conn.execute("SELECT * FROM staff_rate_history WHERE id=?", (rid,)).fetchone())


def effective_rate_on(conn, staff_id: int, work_date: str, fallback_rate_cents: int = 0) -> dict:
    row = conn.execute(
        "SELECT hourly_rate_cents, super_rate_pct, effective_from FROM staff_rate_history "
        "WHERE staff_id=? AND effective_from<=? ORDER BY effective_from DESC, id DESC LIMIT 1",
        (staff_id, work_date[:10]),
    ).fetchone()
    if row:
        return {
            "hourly_rate_cents": int(row["hourly_rate_cents"] or 0),
            "super_rate_pct": float(row["super_rate_pct"] or 11.5),
            "effective_from": row["effective_from"],
        }
    return {"hourly_rate_cents": fallback_rate_cents, "super_rate_pct": 11.5, "effective_from": ""}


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
