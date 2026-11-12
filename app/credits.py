"""Session packs and memberships. Attendance spends one credit."""
from __future__ import annotations

from .errors import PortalError
from .security import now_iso

SPEND_STATUSES = {"present", "late"}


def _snapshot(row: dict) -> dict:
    remaining = int(row["sessions_remaining"])
    low_at = int(row["low_balance_at"])
    return {
        "pack_id": row["id"],
        "family_id": row["family_id"],
        "name": row["name"],
        "kind": row["kind"],
        "sessions_total": row["sessions_total"],
        "sessions_remaining": remaining,
        "low_balance_at": low_at,
        "low": row["status"] != "void" and remaining <= low_at,
        "status": row["status"],
        "invoice_id": row.get("invoice_id"),
    }


def list_packs(conn, family_id: int | None = None) -> list[dict]:
    if family_id is None:
        rows = conn.execute("SELECT * FROM credit_packs ORDER BY id DESC").fetchall()
    else:
        rows = conn.execute("SELECT * FROM credit_packs WHERE family_id=? ORDER BY id DESC", (family_id,)).fetchall()
    return [_snapshot(row) for row in rows]


def create_pack(conn, *, family_id: int, name: str, kind: str, sessions: int, low_balance_at: int, actor_id: int, amount_cents: int | None, payment_url: str = "", payment_note: str = "") -> dict:
    family = conn.execute("SELECT id FROM users WHERE id=? AND role='family' AND active=1", (family_id,)).fetchone()
    if not family:
        raise PortalError(404, "Family account not found")
    if kind not in {"pack", "membership"}:
        raise PortalError(400, "Kind must be pack or membership")
    if low_balance_at > sessions:
        raise PortalError(400, "The low-balance warning cannot be higher than the pack size")
    invoice_id = None
    if amount_cents:
        invoice_id = conn.execute(
            """INSERT INTO invoices(family_id,description,amount_cents,status,created_by,created_at)
               VALUES(?,?,?,'draft',?,?)""",
            (family_id, name[:200], amount_cents, actor_id, now_iso()),
        ).lastrowid
        if payment_url or payment_note:
            conn.execute(
                "INSERT INTO invoice_payments(invoice_id,payment_url,payment_note,created_at) VALUES(?,?,?,?)",
                (invoice_id, payment_url, payment_note, now_iso()),
            )
    pack_id = conn.execute(
        """INSERT INTO credit_packs(family_id,name,kind,sessions_total,sessions_remaining,low_balance_at,status,invoice_id,created_by,created_at)
           VALUES(?,?,?,?,?,?,'active',?,?,?)""",
        (family_id, name, kind, sessions, sessions, low_balance_at, invoice_id, actor_id, now_iso()),
    ).lastrowid
    conn.execute(
        "INSERT INTO credit_ledger(pack_id,delta,reason,actor_id,created_at) VALUES(?,?,?,?,?)",
        (pack_id, sessions, "recorded", actor_id, now_iso()),
    )
    row = conn.execute("SELECT * FROM credit_packs WHERE id=?", (pack_id,)).fetchone()
    return _snapshot(row)


def _family_for_enrolment(conn, enrolment_id: int) -> int | None:
    row = conn.execute(
        """SELECT p.family_id FROM enrolments e JOIN participants p ON p.id=e.participant_id WHERE e.id=?""",
        (enrolment_id,),
    ).fetchone()
    return row["family_id"] if row else None


def _active_pack(conn, family_id: int):
    return conn.execute(
        """SELECT * FROM credit_packs
           WHERE family_id=? AND status='active' AND sessions_remaining>0
           ORDER BY id LIMIT 1""",
        (family_id,),
    ).fetchone()


def _existing_ledger(conn, *, attendance_id: int | None = None, booking_id: int | None = None):
    if attendance_id is not None:
        return conn.execute("SELECT * FROM credit_ledger WHERE attendance_id=?", (attendance_id,)).fetchone()
    if booking_id is not None:
        return conn.execute("SELECT * FROM credit_ledger WHERE booking_id=?", (booking_id,)).fetchone()
    return None


def _consume(conn, family_id: int | None, *, attendance_id: int | None, booking_id: int | None, actor_id: int, reason: str) -> dict | None:
    if not family_id:
        return None
    existing = _existing_ledger(conn, attendance_id=attendance_id, booking_id=booking_id)
    if existing:
        row = conn.execute("SELECT * FROM credit_packs WHERE id=?", (existing["pack_id"],)).fetchone()
        return _snapshot(row) if row else None
    pack = _active_pack(conn, family_id)
    if not pack:
        return None
    remaining = int(pack["sessions_remaining"]) - 1
    status = "exhausted" if remaining <= 0 else "active"
    conn.execute(
        "UPDATE credit_packs SET sessions_remaining=?, status=? WHERE id=?",
        (remaining, status, pack["id"]),
    )
    conn.execute(
        """INSERT INTO credit_ledger(pack_id,attendance_id,booking_id,delta,reason,actor_id,created_at)
           VALUES(?,?,?,?,?,?,?)""",
        (pack["id"], attendance_id, booking_id, -1, reason, actor_id, now_iso()),
    )
    row = conn.execute("SELECT * FROM credit_packs WHERE id=?", (pack["id"],)).fetchone()
    return _snapshot(row)


def _restore(conn, *, attendance_id: int | None = None, booking_id: int | None = None) -> dict | None:
    existing = _existing_ledger(conn, attendance_id=attendance_id, booking_id=booking_id)
    if not existing or int(existing["delta"]) >= 0:
        return None
    pack = conn.execute("SELECT * FROM credit_packs WHERE id=?", (existing["pack_id"],)).fetchone()
    if not pack or pack["status"] == "void":
        return None
    remaining = min(int(pack["sessions_total"]), int(pack["sessions_remaining"]) + 1)
    conn.execute(
        "UPDATE credit_packs SET sessions_remaining=?, status='active' WHERE id=?",
        (remaining, pack["id"]),
    )
    if attendance_id is not None:
        conn.execute("DELETE FROM credit_ledger WHERE attendance_id=?", (attendance_id,))
    else:
        conn.execute("DELETE FROM credit_ledger WHERE booking_id=?", (booking_id,))
    row = conn.execute("SELECT * FROM credit_packs WHERE id=?", (pack["id"],)).fetchone()
    return _snapshot(row)


def apply_attendance(conn, *, enrolment_id: int, attendance_id: int, status: str, actor_id: int) -> dict | None:
    family_id = _family_for_enrolment(conn, enrolment_id)
    if status in SPEND_STATUSES:
        return _consume(conn, family_id, attendance_id=attendance_id, booking_id=None, actor_id=actor_id, reason="attendance")
    return _restore(conn, attendance_id=attendance_id)


def apply_booking(conn, *, booking_id: int, family_id: int | None, present: bool, actor_id: int) -> dict | None:
    if present:
        return _consume(conn, family_id, attendance_id=None, booking_id=booking_id, actor_id=actor_id, reason="attendance")
    return _restore(conn, booking_id=booking_id)
