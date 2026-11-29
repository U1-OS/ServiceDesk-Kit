"""Gift vouchers (a stored balance spent like money) and promo codes (a discount on a draft invoice).

GST note for AU and similar regimes: selling a gift voucher is not a taxable
supply, so its sale line is GST-free. Tax is charged when the voucher is spent
on a taxable invoice, which is what recording it as a payment does.
"""
from __future__ import annotations

import secrets
from datetime import date

from .. import invoicing
from ..errors import PortalError
from ..i18n import t
from ..security import now_iso
from .util import savepoint

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_code(prefix: str = "") -> str:
    body = "".join(secrets.choice(ALPHABET) for _ in range(8))
    return f"{prefix}{body[:4]}-{body[4:]}"


def normal(code: str) -> str:
    return "".join(ch for ch in (code or "").upper() if ch.isalnum() or ch == "-").strip("-")


def public(row: dict, *, owner: bool) -> dict:
    keep = ["id", "code", "kind", "label", "initial_cents", "balance_cents", "percent_off", "amount_off_cents",
            "max_uses", "uses", "expires_on", "active", "recipient_name", "created_at"]
    if owner:
        keep += ["family_id", "recipient_email", "message", "sale_invoice_id"]
    return {key: row.get(key) for key in keep}


def create(conn, *, kind: str, label: str, value_cents: int, percent_off: int, amount_off_cents: int, max_uses: int,
           expires_on: str, code: str, family_id: int | None, recipient_name: str, recipient_email: str, message: str,
           actor_id: int | None, sell: bool, cfg: dict) -> dict:
    if kind not in {"gift", "promo"}:
        raise PortalError(400, t("demand.voucher.kind"))
    code = normal(code) or new_code("G-" if kind == "gift" else "P-")
    if len(code) < 4 or len(code) > 24:
        raise PortalError(400, t("demand.voucher.codeShape"))
    if conn.execute("SELECT id FROM vouchers WHERE code=?", (code,)).fetchone():
        raise PortalError(409, t("demand.voucher.codeTaken"))
    if kind == "gift":
        if not 100 <= value_cents <= 1_000_000:
            raise PortalError(400, t("demand.err.value"))
        percent_off, amount_off_cents = 0, 0
    else:
        value_cents = 0
        if not ((1 <= percent_off <= 100) ^ (amount_off_cents > 0)):
            raise PortalError(400, t("demand.err.discount"))
    sale_invoice = None
    if kind == "gift" and sell:
        if not family_id:
            raise PortalError(400, t("demand.err.buyer"))
        sale_invoice = invoicing.create_invoice(
            conn, family_id=family_id, lines=[{"description": t("demand.voucher.saleLine", code=code), "quantity": 1,
                                                "unit_cents": value_cents, "taxable": False}],
            notes="", kind="invoice", booking_id=None, actor_id=actor_id or 0, cfg=cfg,
        )["id"]
    voucher_id = conn.execute(
        """INSERT INTO vouchers(code,kind,label,initial_cents,balance_cents,percent_off,amount_off_cents,max_uses,uses,expires_on,
               family_id,recipient_name,recipient_email,message,sale_invoice_id,active,created_by,created_at)
           VALUES(?,?,?,?,?,?,?,?,0,?,?,?,?,?,?,1,?,?)""",
        (code, kind, label.strip()[:120], value_cents, value_cents, percent_off, amount_off_cents, max(0, max_uses), expires_on or "",
         family_id, recipient_name.strip()[:120], recipient_email.strip().lower()[:254], message.strip()[:500], sale_invoice,
         actor_id, now_iso()),
    ).lastrowid
    return conn.execute("SELECT * FROM vouchers WHERE id=?", (voucher_id,)).fetchone()


def find_usable(conn, code: str, today: date, kind: str | None = None) -> dict:
    row = conn.execute("SELECT * FROM vouchers WHERE code=?", (normal(code),)).fetchone()
    if not row or not row["active"] or (kind and row["kind"] != kind):
        raise PortalError(404, t("demand.voucher.unknown"))
    if row["expires_on"] and row["expires_on"] < today.isoformat():
        raise PortalError(409, t("demand.voucher.expired"))
    if row["kind"] == "gift" and row["balance_cents"] <= 0:
        raise PortalError(409, t("demand.voucher.empty"))
    if row["kind"] == "promo" and row["max_uses"] and row["uses"] >= row["max_uses"]:
        raise PortalError(409, t("demand.voucher.usedUp"))
    return row


def check(conn, code: str, today: date) -> dict:
    row = find_usable(conn, code, today)
    return public(row, owner=False)


def redeem_gift(conn, *, code: str, invoice_id: int, family_id: int | None, actor_id: int | None, cfg: dict, today: date) -> dict:
    voucher = find_usable(conn, code, today, kind="gift")
    invoice = invoicing.detail(conn, invoice_id, today)
    if family_id is not None and invoice["family_id"] != family_id:
        raise PortalError(404, t("error.invoiceMissing"))
    if invoice["status"] == "draft" or invoice.get("voided_at"):
        raise PortalError(409, t("error.paymentNeedsApproved"))
    amount = min(int(voucher["balance_cents"]), int(invoice["balance_cents"]))
    if amount <= 0:
        raise PortalError(409, t("demand.voucher.nothingOwing"))
    paid = invoicing.record_payment(
        conn, invoice_id, amount_cents=amount, method="other", kind="payment",
        reference=t("demand.voucher.reference", code=voucher["code"]), received_on=today.isoformat(),
        actor_id=actor_id, cfg=cfg, today=today,
    )
    # Guarded update: two tabs spending the same voucher cannot take it below zero.
    conn.execute("UPDATE vouchers SET balance_cents=balance_cents-?, uses=uses+1 WHERE id=? AND balance_cents>=?",
                 (amount, voucher["id"], amount))
    left = conn.execute("SELECT balance_cents FROM vouchers WHERE id=?", (voucher["id"],)).fetchone()["balance_cents"]
    if left < 0 or left == voucher["balance_cents"]:
        raise PortalError(409, t("demand.voucher.empty"))
    conn.execute(
        "INSERT INTO voucher_redemptions(voucher_id,invoice_id,payment_id,amount_cents,created_at) VALUES(?,?,?,?,?)",
        (voucher["id"], invoice_id, paid["id"], amount, now_iso()),
    )
    return {**paid, "applied_cents": amount, "voucher_balance_cents": left}


def _discount_lines(lines: list[dict], voucher: dict) -> list[dict]:
    gross_taxable = sum(int(line["line_cents"]) for line in lines if line["taxable"])
    gross_free = sum(int(line["line_cents"]) for line in lines if not line["taxable"])
    gross = gross_taxable + gross_free
    if gross <= 0:
        return []
    if voucher["percent_off"]:
        off = gross * int(voucher["percent_off"]) // 100
    else:
        off = min(int(voucher["amount_off_cents"]), gross)
    off_taxable = off * gross_taxable // gross if gross else 0
    off_free = off - off_taxable
    label = t("demand.voucher.discountLine", code=voucher["code"])
    out = []
    if off_taxable:
        out.append({"description": label, "line_cents": -off_taxable, "taxable": 1})
    if off_free:
        out.append({"description": label, "line_cents": -off_free, "taxable": 0})
    return out


def apply_promo(conn, *, code: str, invoice_id: int, booking_id: int | None, cfg: dict, today: date) -> dict:
    """Add a discount line to a draft. Approved tax invoices are never edited; use a credit note for those."""
    voucher = find_usable(conn, code, today, kind="promo")
    invoice = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
    if not invoice:
        raise PortalError(404, t("error.invoiceMissing"))
    if invoice["status"] != "draft" or invoice.get("voided_at"):
        raise PortalError(409, t("demand.voucher.draftOnly"))
    if conn.execute("SELECT id FROM voucher_redemptions WHERE invoice_id=? AND voucher_id=?", (invoice_id, voucher["id"])).fetchone():
        raise PortalError(409, t("demand.voucher.alreadyApplied"))
    lines = invoicing.lines_for(conn, invoice)
    positive = [line for line in lines if int(line["line_cents"]) > 0]
    extra = _discount_lines(positive, voucher)
    if not extra:
        raise PortalError(409, t("demand.voucher.nothingOwing"))
    order = max((int(line.get("sort_order") or 0) for line in lines), default=0)
    for index, line in enumerate(extra, start=1):
        conn.execute(
            """INSERT INTO invoice_lines(invoice_id,description,quantity_x100,unit_cents,line_cents,taxable,sort_order)
               VALUES(?,?,100,?,?,?,?)""",
            (invoice_id, line["description"], line["line_cents"], line["line_cents"], line["taxable"], order + index),
        )
    sums = invoicing._store_totals(conn, invoice_id, invoicing.lines_for(conn, invoice), cfg)
    conn.execute("UPDATE vouchers SET uses=uses+1 WHERE id=?", (voucher["id"],))
    discount = -sum(line["line_cents"] for line in extra)
    conn.execute(
        "INSERT INTO voucher_redemptions(voucher_id,invoice_id,booking_id,amount_cents,created_at) VALUES(?,?,?,?,?)",
        (voucher["id"], invoice_id, booking_id, discount, now_iso()),
    )
    return {"discount_cents": discount, **sums}


def attach_to_booking(conn, *, code: str, booking_id: int, today: date) -> dict:
    voucher = find_usable(conn, code, today, kind="promo")
    booking = conn.execute("SELECT status FROM bookings WHERE id=?", (booking_id,)).fetchone()
    if not booking or booking["status"] != "booked":
        raise PortalError(409, t("demand.voucher.bookingOpen"))
    conn.execute(
        """INSERT INTO booking_promos(booking_id,voucher_id,created_at) VALUES(?,?,?)
           ON CONFLICT(booking_id) DO UPDATE SET voucher_id=excluded.voucher_id""",
        (booking_id, voucher["id"], now_iso()),
    )
    return {"booking_id": booking_id, "code": voucher["code"], "percent_off": voucher["percent_off"],
            "amount_off_cents": voucher["amount_off_cents"]}


def apply_booking_promos(conn, invoice_id: int, booking_ids: list[int], *, cfg: dict) -> dict | None:
    """When visits are billed, honour the codes clients attached to those bookings (one code per invoice)."""
    if not booking_ids:
        return None
    marks = ",".join("?" for _ in booking_ids)
    row = conn.execute(
        f"""SELECT bp.booking_id, v.code FROM booking_promos bp JOIN vouchers v ON v.id=bp.voucher_id
            WHERE bp.booking_id IN ({marks}) AND bp.applied_invoice_id IS NULL ORDER BY bp.created_at LIMIT 1""",
        tuple(booking_ids),
    ).fetchone()
    if not row:
        return None
    try:
        with savepoint(conn):
            result = apply_promo(conn, code=row["code"], invoice_id=invoice_id, booking_id=row["booking_id"], cfg=cfg, today=date.today())
    except PortalError:
        return None
    conn.execute(f"UPDATE booking_promos SET applied_invoice_id=? WHERE booking_id IN ({marks})", (invoice_id, *booking_ids))
    return result


def liability_cents(conn, today: date) -> int:
    row = conn.execute(
        "SELECT COALESCE(SUM(balance_cents),0) AS n FROM vouchers WHERE kind='gift' AND active=1 AND (expires_on='' OR expires_on>=?)",
        (today.isoformat(),),
    ).fetchone()
    return int(row["n"])
