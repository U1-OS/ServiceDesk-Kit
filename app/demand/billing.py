"""Bill visits in one click, bill every unbilled visit in one run, and bill memberships on a schedule.

Rules kept on purpose:
- A visit is billed at most once: either on its own invoice, as a line on a
  batch invoice, or by a session credit from a pack. Voided invoices free it.
- Everything is created as a draft unless the owner asks to approve. Numbers
  still come only at approval, so the no-gap rule holds.
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta

from .. import credits as credit_service
from .. import invoicing
from ..errors import PortalError
from ..i18n import t
from ..security import now_iso
from . import vouchers


def _visit_label(row: dict) -> str:
    return t("demand.bill.visitLine", title=row.get("title") or "", date=row.get("occurrence_date") or "")


def billed_booking_ids(conn) -> set[int]:
    """Bookings already covered by a live invoice or by a session credit."""
    ids: set[int] = set()
    for row in conn.execute(
        "SELECT booking_id FROM invoices WHERE booking_id IS NOT NULL AND voided_at IS NULL AND kind<>'fee'"
    ).fetchall():
        ids.add(int(row["booking_id"]))
    for row in conn.execute(
        """SELECT ib.booking_id FROM invoice_bookings ib JOIN invoices i ON i.id=ib.invoice_id WHERE i.voided_at IS NULL"""
    ).fetchall():
        ids.add(int(row["booking_id"]))
    for row in conn.execute("SELECT booking_id FROM credit_ledger WHERE booking_id IS NOT NULL AND delta<0").fetchall():
        ids.add(int(row["booking_id"]))
    return ids


def unbilled(conn, *, through: str, include: str = "attended") -> list[dict]:
    """Visits with an account and a price that nobody has billed yet, grouped by client."""
    statuses = ("attended",) if include == "attended" else ("attended", "booked")
    marks = ",".join("?" for _ in statuses)
    rows = conn.execute(
        f"""SELECT b.id, b.family_id, b.occurrence_date, b.status, b.participant_id, c.title, c.price_cents,
                   u.first_name AS client_first_name, u.last_name AS client_last_name, u.email AS client_email
            FROM bookings b JOIN classes c ON c.id=b.class_id JOIN users u ON u.id=b.family_id
            WHERE b.family_id IS NOT NULL AND b.status IN ({marks}) AND b.occurrence_date<=? AND c.price_cents>0
            ORDER BY u.first_name, u.last_name, b.occurrence_date, b.id""",
        (*statuses, through),
    ).fetchall()
    done = billed_booking_ids(conn)
    groups: dict[int, dict] = {}
    for row in rows:
        if int(row["id"]) in done:
            continue
        group = groups.setdefault(row["family_id"], {
            "family_id": row["family_id"], "first_name": row["client_first_name"], "last_name": row["client_last_name"],
            "email": row["client_email"], "visits": [], "total_cents": 0,
        })
        group["visits"].append({key: row[key] for key in ("id", "occurrence_date", "status", "title", "price_cents")})
        group["total_cents"] += int(row["price_cents"])
    return list(groups.values())


def _deposits_to(conn, invoice_id: int, booking_ids: list[int]) -> None:
    for booking_id in booking_ids:
        conn.execute(
            "UPDATE payments SET invoice_id=? WHERE booking_id=? AND invoice_id IS NULL AND voided_at IS NULL AND kind='deposit'",
            (invoice_id, booking_id),
        )


def invoice_visit(conn, booking_id: int, *, actor_id: int, cfg: dict) -> dict:
    row = conn.execute(
        """SELECT b.*, c.title, c.price_cents FROM bookings b JOIN classes c ON c.id=b.class_id WHERE b.id=?""", (booking_id,)
    ).fetchone()
    if not row:
        raise PortalError(404, t("error.bookingMissing"))
    if not row.get("family_id"):
        raise PortalError(409, t("error.feeNeedsAccount"))
    if row["status"] not in {"attended", "booked"}:
        raise PortalError(409, t("demand.bill.wrongStatus"))
    if int(row["id"]) in billed_booking_ids(conn):
        raise PortalError(409, t("demand.bill.already"))
    if int(row["price_cents"]) <= 0:
        raise PortalError(409, t("demand.bill.noPrice"))
    created = invoicing.create_invoice(
        conn, family_id=row["family_id"], lines=[{"description": _visit_label(row), "quantity": 1, "unit_cents": row["price_cents"], "taxable": True}],
        notes="", kind="invoice", booking_id=booking_id, actor_id=actor_id, cfg=cfg,
    )
    conn.execute("INSERT INTO invoice_bookings(invoice_id,booking_id,created_at) VALUES(?,?,?)", (created["id"], booking_id, now_iso()))
    discount = vouchers.apply_booking_promos(conn, created["id"], [booking_id], cfg=cfg)
    if discount:
        created = {**created, **discount}
    return created


def run(conn, *, through: str, include: str, family_ids: list[int] | None, actor_id: int, cfg: dict) -> list[dict]:
    made = []
    for group in unbilled(conn, through=through, include=include):
        if family_ids and group["family_id"] not in family_ids:
            continue
        lines = [{"description": _visit_label(visit), "quantity": 1, "unit_cents": visit["price_cents"], "taxable": True} for visit in group["visits"]]
        created = invoicing.create_invoice(
            conn, family_id=group["family_id"], lines=lines, notes=t("demand.bill.runNote", through=through), kind="invoice",
            booking_id=None, actor_id=actor_id, cfg=cfg,
        )
        ids = [visit["id"] for visit in group["visits"]]
        for booking_id in ids:
            conn.execute("INSERT INTO invoice_bookings(invoice_id,booking_id,created_at) VALUES(?,?,?)", (created["id"], booking_id, now_iso()))
        _deposits_to(conn, created["id"], ids)
        discount = vouchers.apply_booking_promos(conn, created["id"], ids, cfg=cfg)
        if discount:
            created = {**created, **discount}
        made.append({**created, "family_id": group["family_id"], "visits": len(ids)})
    return made


# ---------- memberships and repeat billing ----------

def add_months(day: date, months: int) -> date:
    month = day.month - 1 + months
    year = day.year + month // 12
    month = month % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def advance(day: date, cadence: str, every_n: int) -> date:
    return day + timedelta(weeks=every_n) if cadence == "week" else add_months(day, every_n)


def create_plan(conn, *, family_id: int, name: str, amount_cents: int, taxable: bool, cadence: str, every_n: int,
                first_bill_on: str, ends_on: str, sessions_per_cycle: int, auto_send: bool, actor_id: int) -> dict:
    family = conn.execute("SELECT id FROM users WHERE id=? AND role='family' AND active=1", (family_id,)).fetchone()
    if not family:
        raise PortalError(404, t("error.familyMissing"))
    if cadence not in {"week", "month"} or not 1 <= every_n <= 12:
        raise PortalError(400, t("demand.plan.cadence"))
    if amount_cents <= 0:
        raise PortalError(400, t("error.lineAmount"))
    if ends_on and ends_on < first_bill_on:
        raise PortalError(400, t("demand.err.endDate"))
    plan_id = conn.execute(
        """INSERT INTO billing_plans(family_id,name,amount_cents,taxable,cadence,every_n,next_bill_on,ends_on,sessions_per_cycle,
               auto_send,status,created_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,'active',?,?)""",
        (family_id, name.strip()[:120], amount_cents, 1 if taxable else 0, cadence, every_n, first_bill_on, ends_on or "",
         max(0, sessions_per_cycle), 1 if auto_send else 0, actor_id, now_iso()),
    ).lastrowid
    return conn.execute("SELECT * FROM billing_plans WHERE id=?", (plan_id,)).fetchone()


def list_plans(conn, family_id: int | None = None) -> list[dict]:
    base = """SELECT p.*, u.first_name, u.last_name FROM billing_plans p JOIN users u ON u.id=p.family_id"""
    if family_id is None:
        return conn.execute(base + " ORDER BY p.status, p.next_bill_on, p.id").fetchall()
    return conn.execute(base + " WHERE p.family_id=? AND p.status<>'ended' ORDER BY p.id", (family_id,)).fetchall()


def set_plan_status(conn, plan_id: int, status: str) -> dict:
    if status not in {"active", "paused", "ended"}:
        raise PortalError(400, t("demand.plan.status"))
    row = conn.execute("SELECT * FROM billing_plans WHERE id=?", (plan_id,)).fetchone()
    if not row:
        raise PortalError(404, t("demand.plan.missing"))
    if row["status"] == "ended":
        raise PortalError(409, t("demand.plan.ended"))
    conn.execute("UPDATE billing_plans SET status=? WHERE id=?", (status, plan_id))
    return conn.execute("SELECT * FROM billing_plans WHERE id=?", (plan_id,)).fetchone()


def bill_due_plans(conn, *, today: date, cfg: dict, approve_and_send) -> list[dict]:
    """Make each due cycle's invoice. Catches up at most three missed cycles per plan per run."""
    made = []
    due = conn.execute(
        "SELECT * FROM billing_plans WHERE status='active' AND next_bill_on<=? ORDER BY id", (today.isoformat(),)
    ).fetchall()
    for plan in due:
        bill_on = date.fromisoformat(plan["next_bill_on"])
        for _ in range(3):
            if bill_on > today:
                break
            if plan["ends_on"] and bill_on.isoformat() > plan["ends_on"]:
                conn.execute("UPDATE billing_plans SET status='ended' WHERE id=?", (plan["id"],))
                break
            period_end = advance(bill_on, plan["cadence"], plan["every_n"]) - timedelta(days=1)
            label = t("demand.plan.line", name=plan["name"], start=bill_on.isoformat(), end=period_end.isoformat())
            created = invoicing.create_invoice(
                conn, family_id=plan["family_id"], lines=[{"description": label, "quantity": 1, "unit_cents": plan["amount_cents"], "taxable": bool(plan["taxable"])}],
                notes="", kind="invoice", booking_id=None, actor_id=plan["created_by"] or 0, cfg=cfg,
            )
            if plan["sessions_per_cycle"]:
                pack = credit_service.create_pack(
                    conn, family_id=plan["family_id"], name=label[:120], kind="membership", sessions=int(plan["sessions_per_cycle"]),
                    low_balance_at=0, actor_id=plan["created_by"] or 0, amount_cents=None,
                )
                conn.execute("UPDATE credit_packs SET invoice_id=? WHERE id=?", (created["id"], pack["pack_id"]))
            if plan["auto_send"]:
                approve_and_send(conn, created["id"])
            bill_on = advance(bill_on, plan["cadence"], plan["every_n"])
            conn.execute("UPDATE billing_plans SET next_bill_on=?, last_invoice_id=? WHERE id=?",
                         (bill_on.isoformat(), created["id"], plan["id"]))
            made.append({"plan_id": plan["id"], "invoice_id": created["id"]})
    return made
