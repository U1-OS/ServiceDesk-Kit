"""Refunds, returns and adjustment (credit) notes.

How the money adds up, on purpose:
- An issued credit note (numbered CN-xxxxx) reduces what the invoice is worth.
  Its GST adjustment follows the original invoice: same rate, same inclusive or
  exclusive basis, and only taxable lines carry GST.
- When the money goes back by cash, bank, card or a link, a matching refund
  payment is also recorded, so "paid" and "owed" both stay true.
- Store credit gives no money back: the client is left in credit on that invoice.
  Pack credit adds sessions back to one of the client's active packs.
- Clients can ask for a refund or a return on their own issued invoice. The owner
  approves or declines; nothing moves until the owner issues the credit note.

A record of a refund is not proof that money moved. The kit never touches cards.
"""
from __future__ import annotations

import json
from datetime import date

from . import tax as tax_service
from .errors import PortalError
from .i18n import t
from .invoicing import lines_for, next_number, paid_cents, summarise
from .payments import reject_card_material
from .security import now_iso

REASONS = ("cancellation", "no_show_waiver", "service_issue", "goodwill", "product_return", "other")
METHODS = ("cash", "bank", "payid", "card", "stripe", "apple_pay", "google_pay", "link", "store_credit", "pack_credit")
MONEY_METHODS = {"cash", "bank", "payid", "card", "stripe", "apple_pay", "google_pay", "link"}
STATUSES = ("requested", "approved", "refunded", "declined")
CONDITIONS = ("unopened", "as_new", "used", "damaged")


def credited_cents(conn, invoice_id: int) -> int:
    row = conn.execute(
        "SELECT COALESCE(SUM(amount_cents), 0) AS n FROM refunds WHERE invoice_id=? AND status='refunded'", (invoice_id,)
    ).fetchone()
    return int(row["n"] or 0)


def _invoice(conn, invoice_id: int) -> dict:
    invoice = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
    if not invoice:
        raise PortalError(404, t("error.invoiceMissing"))
    if invoice["status"] == "draft" or invoice.get("voided_at"):
        raise PortalError(409, t("error.refundNeedsIssued"))
    return invoice


def _gst_split(invoice: dict, amount_cents: int, lines: list[dict] | None) -> tuple[int, int]:
    """Return (gross amount, GST in it) for a credit against this invoice."""
    rate = int(invoice.get("tax_rate_bp") or 0)
    if rate <= 0 or not int(invoice.get("tax_cents") or 0):
        return amount_cents, 0
    if lines:
        sums = tax_service.totals(lines, registered=True, rate_bp=rate, inclusive=bool(invoice.get("prices_include_tax")))
        return sums["total_cents"], sums["tax_cents"]
    # Amount refunds take GST in the same share as the original invoice.
    total = int(invoice["amount_cents"]) or 1
    tax = round(amount_cents * int(invoice["tax_cents"]) / total)
    return amount_cents, int(tax)


def _picked_lines(conn, invoice: dict, picked: list[dict]) -> list[dict]:
    source = {str(line["id"]): line for line in lines_for(conn, invoice) if line.get("id") is not None}
    if not source:
        fallback = lines_for(conn, invoice)[0]
        source = {"0": {**fallback, "id": 0}}
    chosen = []
    for item in picked:
        line = source.get(str(item.get("line_id")))
        if not line:
            raise PortalError(400, t("error.refundLine"))
        quantity = int(round(float(item.get("quantity", line["quantity_x100"] / 100)) * 100))
        if quantity <= 0 or quantity > int(line["quantity_x100"]):
            raise PortalError(400, t("error.refundLine"))
        chosen.append({
            "line_id": line["id"], "description": line["description"], "quantity_x100": quantity,
            "unit_cents": int(line["unit_cents"]), "line_cents": tax_service.line_amount(quantity, int(line["unit_cents"])),
            "taxable": int(line.get("taxable", 1)),
        })
    if not chosen:
        raise PortalError(400, t("error.refundLine"))
    return chosen


def _clean_text(value: str, limit: int) -> str:
    text = str(value or "").strip()
    reject_card_material(text)
    return text[:limit]


def request_refund(conn, *, user: dict, invoice_id: int, kind: str, reason: str, amount_cents: int | None,
                   note: str, items_returned: str) -> dict:
    invoice = _invoice(conn, invoice_id)
    if invoice["family_id"] != user["id"]:
        raise PortalError(404, t("error.invoiceMissing"))
    if reason not in REASONS or kind not in {"refund", "return"}:
        raise PortalError(400, t("error.refundReason"))
    open_one = conn.execute(
        "SELECT id FROM refunds WHERE invoice_id=? AND status IN ('requested','approved')", (invoice_id,)
    ).fetchone()
    if open_one:
        raise PortalError(409, t("error.refundOpen"))
    limit = int(invoice["amount_cents"]) - credited_cents(conn, invoice_id)
    amount = int(amount_cents or limit)
    if amount <= 0 or amount > limit:
        raise PortalError(409, t("error.refundTooMuch"))
    ident = conn.execute(
        """INSERT INTO refunds(invoice_id,family_id,status,kind,reason,amount_cents,tax_cents,client_note,items_returned,
                               requested_by,created_at,lines_json,notes,item_condition,restock,method,number)
           VALUES(?,?,'requested',?,?,?,0,?,?,?,?,'[]','','',0,'','')""",
        (invoice_id, invoice["family_id"], kind, reason, amount, _clean_text(note, 1000), _clean_text(items_returned, 500),
         user["id"], now_iso()),
    ).lastrowid
    return {"id": ident, "status": "requested"}


def _validate(conn, invoice: dict, *, amount: int, method: str, refund_id: int | None = None) -> None:
    if method not in METHODS:
        raise PortalError(400, t("error.refundMethod"))
    limit = int(invoice["amount_cents"]) - credited_cents(conn, invoice["id"])
    if amount <= 0 or amount > limit:
        raise PortalError(409, t("error.refundTooMuch"))
    if method in MONEY_METHODS:
        paid = paid_cents(conn.execute("SELECT * FROM payments WHERE invoice_id=? AND voided_at IS NULL", (invoice["id"],)).fetchall())
        if amount > paid:
            raise PortalError(409, t("error.overRefund"))


def create(conn, *, actor_id: int, invoice_id: int, kind: str, reason: str, method: str, amount_cents: int | None,
           lines: list[dict] | None, notes: str, items_returned: str, item_condition: str, restock: bool, pack_id: int | None,
           pack_sessions: int, issue: bool, cfg: dict, today: date) -> dict:
    invoice = _invoice(conn, invoice_id)
    if reason not in REASONS or kind not in {"refund", "return"}:
        raise PortalError(400, t("error.refundReason"))
    if item_condition and item_condition not in CONDITIONS:
        raise PortalError(400, t("error.refundReason"))
    chosen = _picked_lines(conn, invoice, lines) if lines else None
    amount, gst = _gst_split(invoice, int(amount_cents or 0), chosen)
    _validate(conn, invoice, amount=amount, method=method)
    ident = conn.execute(
        """INSERT INTO refunds(invoice_id,family_id,status,kind,reason,method,amount_cents,tax_cents,lines_json,notes,
                               items_returned,item_condition,restock,pack_id,pack_sessions,requested_by,created_at,client_note,number)
           VALUES(?,?,'approved',?,?,?,?,?,?,?,?,?,?,?,?,?,?,'','')""",
        (invoice_id, invoice["family_id"], kind, reason, method, amount, gst, json.dumps(chosen or []),
         _clean_text(notes, 1000), _clean_text(items_returned, 500), item_condition or "", 1 if restock else 0,
         pack_id, max(0, int(pack_sessions or 0)), actor_id, now_iso()),
    ).lastrowid
    conn.execute("UPDATE refunds SET decided_by=?, decided_at=? WHERE id=?", (actor_id, now_iso(), ident))
    if issue:
        return issue_credit(conn, ident, actor_id=actor_id, cfg=cfg, today=today)
    return {"id": ident, "status": "approved", "amount_cents": amount, "tax_cents": gst}


def approve(conn, refund_id: int, *, actor_id: int, method: str, amount_cents: int | None, notes: str,
            issue: bool, cfg: dict, today: date, item_condition: str = "", restock: bool = False, pack_id: int | None = None,
            pack_sessions: int = 0) -> dict:
    row = get(conn, refund_id)
    if row["status"] != "requested":
        raise PortalError(409, t("error.refundState"))
    invoice = _invoice(conn, row["invoice_id"])
    amount, gst = _gst_split(invoice, int(amount_cents or row["amount_cents"]), None)
    _validate(conn, invoice, amount=amount, method=method)
    conn.execute(
        """UPDATE refunds SET status='approved', method=?, amount_cents=?, tax_cents=?, notes=?, item_condition=?, restock=?,
                              pack_id=?, pack_sessions=?, decided_by=?, decided_at=? WHERE id=?""",
        (method, amount, gst, _clean_text(notes, 1000), item_condition or "", 1 if restock else 0, pack_id,
         max(0, int(pack_sessions or 0)), actor_id, now_iso(), refund_id),
    )
    if issue:
        return issue_credit(conn, refund_id, actor_id=actor_id, cfg=cfg, today=today)
    return {"id": refund_id, "status": "approved"}


def decline(conn, refund_id: int, *, actor_id: int, notes: str) -> dict:
    row = get(conn, refund_id)
    if row["status"] not in {"requested", "approved"}:
        raise PortalError(409, t("error.refundState"))
    conn.execute("UPDATE refunds SET status='declined', notes=?, decided_by=?, decided_at=? WHERE id=?",
                 (_clean_text(notes, 1000), actor_id, now_iso(), refund_id))
    return {"id": refund_id, "status": "declined"}


def issue_credit(conn, refund_id: int, *, actor_id: int, cfg: dict, today: date) -> dict:
    row = get(conn, refund_id)
    if row["status"] != "approved":
        raise PortalError(409, t("error.refundState"))
    invoice = _invoice(conn, row["invoice_id"])
    _validate(conn, invoice, amount=int(row["amount_cents"]), method=row["method"])
    number = next_number(conn, "credit_note", cfg.get("credit_prefix") or "CN-")
    payment_id = None
    if row["method"] in MONEY_METHODS:
        receipt = next_number(conn, "receipt", cfg["receipt_prefix"])
        payment_id = conn.execute(
            """INSERT INTO payments(invoice_id,family_id,booking_id,kind,method,amount_cents,reference,received_on,receipt_number,recorded_by,created_at)
               VALUES(?,?,?,'refund',?,?,?,?,?,?,?)""",
            (invoice["id"], invoice["family_id"], invoice.get("booking_id"), row["method"], int(row["amount_cents"]),
             number, today.isoformat(), receipt, actor_id, now_iso()),
        ).lastrowid
    if row["method"] == "pack_credit" and row.get("pack_id") and int(row.get("pack_sessions") or 0) > 0:
        pack = conn.execute("SELECT * FROM credit_packs WHERE id=? AND family_id=? AND status<>'void'",
                            (row["pack_id"], invoice["family_id"])).fetchone()
        if not pack:
            raise PortalError(404, t("error.refundPack"))
        sessions = int(row["pack_sessions"])
        conn.execute("UPDATE credit_packs SET sessions_remaining=sessions_remaining+?, sessions_total=sessions_total+?, status='active' WHERE id=?",
                     (sessions, sessions, pack["id"]))
        conn.execute("INSERT INTO credit_ledger(pack_id,delta,reason,actor_id,created_at) VALUES(?,?,?,?,?)",
                     (pack["id"], sessions, f"credit note {number}", actor_id, now_iso()))
    conn.execute("UPDATE refunds SET status='refunded', number=?, issue_date=?, refunded_at=?, payment_id=? WHERE id=?",
                 (number, today.isoformat(), now_iso(), payment_id, refund_id))
    return {"id": refund_id, "status": "refunded", "number": number, "amount_cents": int(row["amount_cents"]),
            "tax_cents": int(row["tax_cents"]), "payment_id": payment_id}


def get(conn, refund_id: int) -> dict:
    row = conn.execute(
        """SELECT r.*, i.number AS invoice_number, i.issue_date AS invoice_date, i.amount_cents AS invoice_total,
                  u.first_name, u.last_name, u.email FROM refunds r
           JOIN invoices i ON i.id=r.invoice_id LEFT JOIN users u ON u.id=r.family_id WHERE r.id=?""",
        (refund_id,),
    ).fetchone()
    if not row:
        raise PortalError(404, t("error.refundMissing"))
    try:
        row["lines"] = json.loads(row.get("lines_json") or "[]")
    except ValueError:
        row["lines"] = []
    return row


def list_refunds(conn, *, family_id: int | None, status: str = "") -> list[dict]:
    sql = """SELECT r.*, i.number AS invoice_number, u.first_name, u.last_name FROM refunds r
             JOIN invoices i ON i.id=r.invoice_id LEFT JOIN users u ON u.id=r.family_id WHERE 1=1"""
    params: list = []
    if family_id is not None:
        sql += " AND r.family_id=?"
        params.append(family_id)
    if status in STATUSES:
        sql += " AND r.status=?"
        params.append(status)
    return conn.execute(sql + " ORDER BY r.id DESC LIMIT 500", tuple(params)).fetchall()


def summary(conn, today: date) -> dict:
    month = today.isoformat()[:7]
    refunded = conn.execute(
        "SELECT COALESCE(SUM(amount_cents),0) AS n, COUNT(*) AS c FROM refunds WHERE status='refunded' AND issue_date LIKE ?",
        (month + "%",),
    ).fetchone()
    pending = conn.execute("SELECT COUNT(*) AS n FROM refunds WHERE status IN ('requested','approved')").fetchone()
    returns = conn.execute("SELECT COUNT(*) AS n FROM refunds WHERE kind='return' AND status='refunded' AND issue_date LIKE ?",
                           (month + "%",)).fetchone()
    return {"refunded_month_cents": int(refunded["n"] or 0), "refunded_month_count": int(refunded["c"] or 0),
            "pending": int(pending["n"] or 0), "returns_month": int(returns["n"] or 0)}


def apply_to_summary(conn, row: dict, today: date) -> dict:
    """Adjust an invoice summary for issued credit notes (refunded / part refunded)."""
    credited = credited_cents(conn, row["id"])
    if not credited or row.get("payment_status") in {"draft", "void"}:
        row["credited_cents"] = credited
        return row
    effective = int(row["amount_cents"]) - credited
    paid = int(row.get("paid_cents") or 0)
    row["credited_cents"] = credited
    row["balance_cents"] = max(0, effective - paid)
    row["credit_balance_cents"] = max(0, paid - effective)
    if credited >= int(row["amount_cents"]):
        row["payment_status"] = "refunded"
    elif row["balance_cents"] <= 0:
        row["payment_status"] = "part_refunded"
    return row
