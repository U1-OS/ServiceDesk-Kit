"""Expenses with receipt photos and GST credits (what Xero does with Hubdoc and MYOB Solo with 'snap a receipt')."""
from __future__ import annotations

from ..errors import PortalError
from ..i18n import t
from ..security import now_iso

CATEGORIES = ("supplies", "rent", "equipment", "software", "marketing", "travel", "vehicle", "insurance", "fees",
              "training", "utilities", "contractors", "other")
METHODS = ("card", "bank", "payid", "stripe", "apple_pay", "google_pay", "cash", "other")


def category_labels() -> dict:
    return {
        "supplies": t("books.cat.supplies"), "rent": t("books.cat.rent"), "equipment": t("books.cat.equipment"),
        "software": t("books.cat.software"), "marketing": t("books.cat.marketing"), "travel": t("books.cat.travel"),
        "vehicle": t("books.cat.vehicle"), "insurance": t("books.cat.insurance"), "fees": t("books.cat.fees"),
        "training": t("books.cat.training"), "utilities": t("books.cat.utilities"), "contractors": t("books.cat.contractors"),
        "other": t("books.cat.other"),
    }


def included_tax(amount_cents: int, rate_bp: int) -> int:
    """Tax inside a tax-inclusive price, e.g. 1/11th for Australian GST at 10%."""
    if rate_bp <= 0 or amount_cents <= 0:
        return 0
    return round(amount_cents * rate_bp / (10000 + rate_bp))


def create(conn, data: dict, *, actor_id: int, rate_bp: int, registered: bool) -> int:
    if data["category"] not in CATEGORIES or data["method"] not in METHODS:
        raise PortalError(400, t("books.err.category"))
    amount = int(data["amount_cents"])
    tax = 0
    if registered and data.get("includes_tax", True):
        tax = int(data["tax_cents"]) if data.get("tax_cents") is not None else included_tax(amount, rate_bp)
        if tax < 0 or tax > amount:
            raise PortalError(400, t("books.err.tax"))
    return conn.execute(
        """INSERT INTO expenses(spent_on,supplier,category,description,amount_cents,tax_cents,method,receipt_key,receipt_mime,bank_line_id,created_by,created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (data["spent_on"], data["supplier"], data["category"], data.get("description", ""), amount, tax, data["method"],
         data.get("receipt_key", ""), data.get("receipt_mime", ""), data.get("bank_line_id"), actor_id, now_iso()),
    ).lastrowid


def listing(conn, start: str, end: str) -> list[dict]:
    return conn.execute(
        """SELECT id, spent_on, supplier, category, description, amount_cents, tax_cents, method, receipt_key, receipt_mime, bank_line_id
           FROM expenses WHERE voided_at IS NULL AND spent_on>=? AND spent_on<=? ORDER BY spent_on DESC, id DESC""",
        (start, end),
    ).fetchall()
