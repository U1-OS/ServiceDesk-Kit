"""Invoices with line items, sequential numbers, tax, payments and receipts.

Rules kept on purpose:
- Drafts have no number. A number is given once, at approval, from a counter
  that never goes backwards, so the sequence has no gaps from deleted drafts.
- Numbered invoices are never deleted. They can be voided while nothing is paid.
- A payment is a record a person made ("cash received", "bank transfer seen").
  The kit never takes card details and a payment link is not proof of payment.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

from . import tax as tax_service
from .errors import PortalError
from .i18n import t
from .payments import reject_card_material
from .security import now_iso

METHODS = ("cash", "bank", "payid", "card", "stripe", "apple_pay", "google_pay", "link", "other")


def next_number(conn, key: str, prefix: str) -> str:
    setting = f"seq_{key}"
    row = conn.execute("SELECT value FROM portal_settings WHERE key=?", (setting,)).fetchone()
    current = int(row["value"]) if row and str(row["value"]).isdigit() else 0
    value = current + 1
    conn.execute(
        """INSERT INTO portal_settings(key, value) VALUES(?, ?)
           ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
        (setting, str(value)),
    )
    return f"{prefix}{value:05d}"


def _clean_lines(lines: list[dict]) -> list[dict]:
    cleaned = []
    for index, line in enumerate(lines):
        description = str(line.get("description") or "").strip()
        if len(description) < 2:
            raise PortalError(400, t("error.lineDescription"))
        reject_card_material(description)
        quantity = int(round(float(line.get("quantity", 1)) * 100))
        unit = int(line.get("unit_cents", 0))
        if quantity <= 0 or quantity > 100_000 or unit < 0 or unit > 10_000_000:
            raise PortalError(400, t("error.lineAmount"))
        cleaned.append({
            "description": description[:200],
            "quantity_x100": quantity,
            "unit_cents": unit,
            "line_cents": tax_service.line_amount(quantity, unit),
            "taxable": 1 if line.get("taxable", True) else 0,
            "sort_order": index,
        })
    if not cleaned:
        raise PortalError(400, t("error.lineNeeded"))
    if sum(line["line_cents"] for line in cleaned) <= 0:
        raise PortalError(400, t("error.lineAmount"))
    return cleaned


def lines_for(conn, invoice: dict) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM invoice_lines WHERE invoice_id=? ORDER BY sort_order, id", (invoice["id"],)
    ).fetchall()
    if rows:
        return rows
    # Invoices made before line items existed: one line, treated as taxable.
    return [{
        "id": None, "invoice_id": invoice["id"], "description": invoice["description"], "quantity_x100": 100,
        "unit_cents": invoice["amount_cents"], "line_cents": invoice["amount_cents"], "taxable": 1, "sort_order": 0,
    }]


def _store_totals(conn, invoice_id: int, lines: list[dict], cfg: dict) -> dict:
    sums = tax_service.totals(lines, registered=cfg["tax_registered"], rate_bp=cfg["tax_rate_bp"], inclusive=cfg["prices_include_tax"])
    conn.execute(
        """UPDATE invoices SET amount_cents=?, subtotal_cents=?, tax_cents=?, prices_include_tax=?, tax_rate_bp=? WHERE id=?""",
        (sums["total_cents"], sums["subtotal_cents"], sums["tax_cents"], 1 if cfg["prices_include_tax"] else 0,
         cfg["tax_rate_bp"] if cfg["tax_registered"] else 0, invoice_id),
    )
    return sums


def create_invoice(conn, *, family_id: int, lines: list[dict], notes: str, kind: str, booking_id: int | None,
                   actor_id: int, cfg: dict, due_date: str = "", currency: str = "") -> dict:
    family = conn.execute("SELECT id FROM users WHERE id=? AND role='family' AND active=1", (family_id,)).fetchone()
    if not family:
        raise PortalError(404, t("error.familyMissing"))
    cleaned = _clean_lines(lines)
    reject_card_material(notes)
    description = cleaned[0]["description"] if len(cleaned) == 1 else f"{cleaned[0]['description']} (+{len(cleaned) - 1})"
    invoice_id = conn.execute(
        """INSERT INTO invoices(family_id,description,amount_cents,status,created_by,created_at,kind,booking_id,notes,due_date,currency)
           VALUES(?,?,?,'draft',?,?,?,?,?,?,?)""",
        (family_id, description[:200], 0, actor_id, now_iso(), kind, booking_id, notes[:1000], (due_date or "").strip(), (currency or "").strip().upper()[:3]),
    ).lastrowid
    for line in cleaned:
        conn.execute(
            """INSERT INTO invoice_lines(invoice_id,description,quantity_x100,unit_cents,line_cents,taxable,sort_order)
               VALUES(?,?,?,?,?,?,?)""",
            (invoice_id, line["description"], line["quantity_x100"], line["unit_cents"], line["line_cents"], line["taxable"], line["sort_order"]),
        )
    sums = _store_totals(conn, invoice_id, cleaned, cfg)
    if booking_id:
        # A deposit already taken for this booking counts towards the invoice.
        conn.execute(
            "UPDATE payments SET invoice_id=? WHERE booking_id=? AND invoice_id IS NULL AND voided_at IS NULL AND kind='deposit'",
            (invoice_id, booking_id),
        )
    return {"id": invoice_id, "status": "draft", **sums}


def duplicate_invoice(conn, invoice_id: int, *, actor_id: int, cfg: dict, due_date: str = "") -> dict:
    """Create a fresh draft copy of an invoice's lines, client, and notes (never copies number or payments)."""
    src = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
    if not src:
        raise PortalError(404, t("error.invoiceMissing"))
    src_lines = [
        {
            "description": line["description"],
            "quantity": max(0.01, float(line["quantity_x100"]) / 100.0),
            "unit_cents": int(line["unit_cents"]),
            "taxable": bool(line.get("taxable", 1)),
        }
        for line in lines_for(conn, src)
    ]
    return create_invoice(
        conn,
        family_id=int(src["family_id"]),
        lines=src_lines,
        notes=src.get("notes") or "",
        kind="invoice",
        booking_id=None,
        actor_id=actor_id,
        cfg=cfg,
        due_date=due_date,
        currency=src.get("currency") or "",
    )


def approve(conn, invoice_id: int, *, actor_id: int, cfg: dict, seller: dict, today: date) -> dict:
    invoice = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
    if not invoice:
        raise PortalError(404, t("error.invoiceMissing"))
    if invoice["status"] != "draft" or invoice.get("voided_at"):
        raise PortalError(409, t("error.invoiceDraft"))
    lines = lines_for(conn, invoice)
    sums = _store_totals(conn, invoice_id, lines, cfg)
    number = invoice.get("number") or next_number(conn, "invoice", cfg["invoice_prefix"])
    due_str = (invoice.get("due_date") or "").strip() or (today + timedelta(days=cfg["payment_terms_days"])).isoformat()
    snapshot = {
        **seller,
        "tax_registered": cfg["tax_registered"],
        "tax_label": cfg["tax_label"],
        "business_number": cfg["business_number"],
        "business_number_label": cfg["business_number_label"],
        "legal_name": cfg["legal_name"],
        "business_address": cfg["business_address"],
        "bank_details": cfg["bank_details"],
        "invoice_footer": cfg["invoice_footer"],
        "title_key": cfg["title_key"],
        "buyer_id_from_cents": cfg["buyer_id_from_cents"],
    }
    conn.execute(
        """UPDATE invoices SET status='approved', approved_by=?, approved_at=?, number=?, issue_date=?, due_date=?, seller_json=?
           WHERE id=?""",
        (actor_id, now_iso(), number, today.isoformat(), due_str, json.dumps(snapshot), invoice_id),
    )
    return {"id": invoice_id, "status": "approved", "number": number, "due_date": due_str, **sums}


def _live_payments(conn, invoice_id: int) -> list[dict]:
    return conn.execute(
        "SELECT * FROM payments WHERE invoice_id=? AND voided_at IS NULL ORDER BY id", (invoice_id,)
    ).fetchall()


def paid_cents(payments: list[dict]) -> int:
    total = 0
    for row in payments:
        if row.get("voided_at"):
            continue
        total += -int(row["amount_cents"]) if row["kind"] == "refund" else int(row["amount_cents"])
    return total


def payment_status(invoice: dict, paid: int, today: date) -> str:
    if invoice.get("voided_at"):
        return "void"
    if invoice["status"] == "draft":
        return "draft"
    balance = int(invoice["amount_cents"]) - paid
    if balance <= 0:
        return "paid"
    due = invoice.get("due_date") or ""
    if due and due < today.isoformat():
        return "overdue"
    if paid > 0:
        return "partial"
    return "unpaid"


def summarise(conn, invoice: dict, today: date) -> dict:
    payments = conn.execute("SELECT * FROM payments WHERE invoice_id=? ORDER BY id", (invoice["id"],)).fetchall()
    paid = paid_cents(payments)
    row = dict(invoice)
    row["paid_cents"] = paid
    row["balance_cents"] = max(0, int(invoice["amount_cents"]) - paid)
    row["payment_status"] = payment_status(invoice, paid, today)
    from .refunds import apply_to_summary  # local import: refunds builds on this module
    return apply_to_summary(conn, row, today)


def detail(conn, invoice_id: int, today: date) -> dict:
    invoice = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
    if not invoice:
        raise PortalError(404, t("error.invoiceMissing"))
    row = summarise(conn, invoice, today)
    row["lines"] = lines_for(conn, invoice)
    row["payments"] = conn.execute("SELECT * FROM payments WHERE invoice_id=? ORDER BY id", (invoice_id,)).fetchall()
    buyer = conn.execute("SELECT id, email, first_name, last_name, phone FROM users WHERE id=?", (invoice["family_id"],)).fetchone()
    row["buyer"] = buyer or {}
    try:
        row["seller"] = json.loads(invoice.get("seller_json") or "{}")
    except ValueError:
        row["seller"] = {}
    return row


def list_invoices(conn, *, family_id: int | None, today: date) -> list[dict]:
    base = """SELECT i.*, COALESCE(p.payment_url, '') AS payment_url, COALESCE(p.payment_note, '') AS payment_note,
                     u.first_name AS client_first_name, u.last_name AS client_last_name
              FROM invoices i LEFT JOIN invoice_payments p ON p.invoice_id=i.id LEFT JOIN users u ON u.id=i.family_id"""
    if family_id is None:
        rows = conn.execute(base + " ORDER BY i.id DESC").fetchall()
    else:
        rows = conn.execute(base + " WHERE i.family_id=? AND i.status<>'draft' ORDER BY i.id DESC", (family_id,)).fetchall()
    return [summarise(conn, row, today) for row in rows]


def record_payment(conn, invoice_id: int, *, amount_cents: int, method: str, kind: str, reference: str,
                   received_on: str, actor_id: int, cfg: dict, today: date) -> dict:
    if method not in METHODS or kind not in {"payment", "refund"}:
        raise PortalError(400, t("error.paymentMethod"))
    reject_card_material(reference)
    # Serialize balance checks and receipt creation for this invoice.
    invoice = conn.execute("UPDATE invoices SET status=status WHERE id=? RETURNING *", (invoice_id,)).fetchone()
    if not invoice:
        raise PortalError(404, t("error.invoiceMissing"))
    if invoice["status"] == "draft" or invoice.get("voided_at"):
        raise PortalError(409, t("error.paymentNeedsApproved"))
    paid = paid_cents(_live_payments(conn, invoice_id))
    balance = int(invoice["amount_cents"]) - paid
    if amount_cents <= 0:
        raise PortalError(400, t("error.lineAmount"))
    if kind == "payment" and amount_cents > balance:
        raise PortalError(409, t("error.overpaid"))
    if kind == "refund" and amount_cents > paid:
        raise PortalError(409, t("error.overRefund"))
    receipt = next_number(conn, "receipt", cfg["receipt_prefix"])
    payment_id = conn.execute(
        """INSERT INTO payments(invoice_id,family_id,booking_id,kind,method,amount_cents,reference,received_on,receipt_number,recorded_by,created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (invoice_id, invoice["family_id"], invoice.get("booking_id"), kind, method, amount_cents, reference[:120],
         received_on or today.isoformat(), receipt, actor_id, now_iso()),
    ).lastrowid
    summary = summarise(conn, conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone(), today)
    return {"id": payment_id, "receipt_number": receipt, "payment_status": summary["payment_status"],
            "balance_cents": summary["balance_cents"]}


def record_deposit(conn, booking_id: int, *, amount_cents: int, method: str, reference: str, received_on: str,
                   actor_id: int, cfg: dict, today: date) -> dict:
    if method not in METHODS:
        raise PortalError(400, t("error.paymentMethod"))
    reject_card_material(reference)
    booking = conn.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
    if not booking:
        raise PortalError(404, t("error.bookingMissing"))
    if amount_cents <= 0:
        raise PortalError(400, t("error.lineAmount"))
    receipt = next_number(conn, "receipt", cfg["receipt_prefix"])
    payment_id = conn.execute(
        """INSERT INTO payments(invoice_id,family_id,booking_id,kind,method,amount_cents,reference,received_on,receipt_number,recorded_by,created_at)
           VALUES(NULL,?,?,'deposit',?,?,?,?,?,?,?)""",
        (booking["family_id"], booking_id, method, amount_cents, reference[:120], received_on or today.isoformat(),
         receipt, actor_id, now_iso()),
    ).lastrowid
    return {"id": payment_id, "receipt_number": receipt}


def void_payment(conn, payment_id: int) -> dict:
    row = conn.execute("SELECT * FROM payments WHERE id=?", (payment_id,)).fetchone()
    if not row:
        raise PortalError(404, t("error.paymentMissing"))
    if row.get("voided_at"):
        raise PortalError(409, t("error.paymentVoided"))
    conn.execute("UPDATE payments SET voided_at=? WHERE id=?", (now_iso(), payment_id))
    return {"id": payment_id, "voided": True}


def void_invoice(conn, invoice_id: int) -> dict:
    invoice = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
    if not invoice:
        raise PortalError(404, t("error.invoiceMissing"))
    if invoice.get("voided_at"):
        raise PortalError(409, t("error.invoiceVoided"))
    if paid_cents(_live_payments(conn, invoice_id)) > 0:
        raise PortalError(409, t("error.invoiceHasPayments"))
    conn.execute("UPDATE invoices SET voided_at=? WHERE id=?", (now_iso(), invoice_id))
    conn.execute("UPDATE payments SET invoice_id=NULL WHERE invoice_id=? AND kind='deposit' AND voided_at IS NULL", (invoice_id,))
    return {"id": invoice_id, "payment_status": "void"}


def fee_invoice(conn, booking_id: int, *, fee: str, amount_cents: int | None, actor_id: int, cfg: dict) -> dict:
    if fee not in {"no_show", "late_cancel"}:
        raise PortalError(400, t("error.unknownOutcome"))
    booking = conn.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
    if not booking:
        raise PortalError(404, t("error.bookingMissing"))
    if not booking.get("family_id"):
        raise PortalError(409, t("error.feeNeedsAccount"))
    expected = "no_show" if fee == "no_show" else "cancelled"
    if booking["status"] != expected:
        raise PortalError(409, t("error.feeWrongStatus"))
    existing = conn.execute(
        "SELECT id FROM invoices WHERE booking_id=? AND kind='fee' AND voided_at IS NULL", (booking_id,)
    ).fetchone()
    if existing:
        raise PortalError(409, t("error.feeExists"))
    default = cfg["noshow_fee_cents"] if fee == "no_show" else cfg["late_cancel_fee_cents"]
    amount = int(amount_cents if amount_cents is not None else default)
    if amount <= 0:
        raise PortalError(409, t("error.feeAmount"))
    lesson = conn.execute("SELECT title FROM classes WHERE id=?", (booking["class_id"],)).fetchone()
    title = lesson["title"] if lesson else ""
    if fee == "no_show":
        label = t("invoice.noShowFee", title=title, date=booking["occurrence_date"])
    else:
        label = t("invoice.lateCancelFee", title=title, date=booking["occurrence_date"])
    return create_invoice(
        conn, family_id=booking["family_id"], lines=[{"description": label, "quantity": 1, "unit_cents": amount, "taxable": True}],
        notes="", kind="fee", booking_id=booking_id, actor_id=actor_id, cfg=cfg,
    )


def client_balances(conn, today: date) -> list[dict]:
    clients = conn.execute(
        "SELECT id, email, first_name, last_name, phone FROM users WHERE role='family' AND active=1 ORDER BY first_name, last_name"
    ).fetchall()
    owing: dict[int, int] = {}
    overdue: dict[int, int] = {}
    for invoice in list_invoices(conn, family_id=None, today=today):
        if invoice["payment_status"] in {"unpaid", "partial", "overdue"}:
            owing[invoice["family_id"]] = owing.get(invoice["family_id"], 0) + invoice["balance_cents"]
            if invoice["payment_status"] == "overdue":
                overdue[invoice["family_id"]] = overdue.get(invoice["family_id"], 0) + invoice["balance_cents"]
    for client in clients:
        client["owing_cents"] = owing.get(client["id"], 0)
        client["overdue_cents"] = overdue.get(client["id"], 0)
    return clients


def weekly_received(conn, today: date, weeks: int = 12) -> list[dict]:
    """Net money received (payments and deposits minus refunds) in rolling 7-day buckets ending today."""
    first = today - timedelta(days=weeks * 7 - 1)
    rows = conn.execute(
        "SELECT kind, amount_cents, received_on FROM payments WHERE voided_at IS NULL AND received_on >= ? AND received_on <= ?",
        (first.isoformat(), today.isoformat()),
    ).fetchall()
    buckets = [0] * weeks
    for row in rows:
        try:
            day = date.fromisoformat(str(row["received_on"])[:10])
        except ValueError:
            continue
        index = (day - first).days // 7
        if 0 <= index < weeks:
            buckets[index] += -row["amount_cents"] if row["kind"] == "refund" else row["amount_cents"]
    return [{"start": (first + timedelta(days=7 * i)).isoformat(), "cents": cents} for i, cents in enumerate(buckets)]


def money_summary(conn, today: date) -> dict:
    outstanding = overdue = 0
    for invoice in list_invoices(conn, family_id=None, today=today):
        if invoice["payment_status"] in {"unpaid", "partial", "overdue"}:
            outstanding += invoice["balance_cents"]
        if invoice["payment_status"] == "overdue":
            overdue += invoice["balance_cents"]
    month = today.isoformat()[:7]
    rows = conn.execute(
        "SELECT kind, amount_cents FROM payments WHERE voided_at IS NULL AND received_on LIKE ?", (month + "%",)
    ).fetchall()
    received = sum(-r["amount_cents"] if r["kind"] == "refund" else r["amount_cents"] for r in rows)
    return {"outstanding_cents": outstanding, "overdue_cents": overdue, "received_month_cents": received}
