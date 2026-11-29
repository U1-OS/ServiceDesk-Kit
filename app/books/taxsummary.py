"""GST / BAS summary and a simple profit and loss.

For Australia it fills the Simpler BAS labels the ATO asks for: G1 total sales (GST inclusive), 1A GST on sales and
1B GST on purchases. Accrual basis counts invoices and credit notes by their date; cash basis counts money received
and refunded, apportioning GST by each invoice's own GST share. Other countries see the same numbers under their tax
label. It prepares figures for the owner or their BAS agent to check; it does not lodge anything.
"""
from __future__ import annotations

from .expenses import category_labels


def _cash_sales(conn, lo: str, hi: str) -> tuple[int, int]:
    total = tax = 0
    for row in conn.execute(
        """SELECT p.kind, p.amount_cents, i.amount_cents AS inv_total, i.tax_cents AS inv_tax FROM payments p
           JOIN invoices i ON i.id=p.invoice_id
           WHERE p.voided_at IS NULL AND i.voided_at IS NULL AND p.received_on>=? AND p.received_on<=?""", (lo, hi)
    ).fetchall():
        sign = -1 if row["kind"] == "refund" else 1
        amount = int(row["amount_cents"]) * sign
        share = round(amount * int(row["inv_tax"] or 0) / int(row["inv_total"])) if int(row["inv_total"] or 0) else 0
        total += amount
        tax += share
    return total, tax


def _accrual_sales(conn, lo: str, hi: str) -> tuple[int, int]:
    row = conn.execute(
        """SELECT COALESCE(SUM(amount_cents),0) AS total, COALESCE(SUM(tax_cents),0) AS tax FROM invoices
           WHERE status<>'draft' AND voided_at IS NULL AND issue_date>=? AND issue_date<=?""", (lo, hi)
    ).fetchone()
    credits = conn.execute(
        """SELECT COALESCE(SUM(r.amount_cents),0) AS total, COALESCE(SUM(r.tax_cents),0) AS tax FROM refunds r
           JOIN invoices i ON i.id=r.invoice_id
           WHERE r.status='refunded' AND i.voided_at IS NULL AND r.issue_date>=? AND r.issue_date<=?""", (lo, hi)
    ).fetchone()
    return int(row["total"]) - int(credits["total"]), int(row["tax"]) - int(credits["tax"])


def build(conn, *, start: str, end: str, basis: str, cfg: dict) -> dict:
    sales, sales_tax = (_cash_sales if basis == "cash" else _accrual_sales)(conn, start, end)
    labels = category_labels()
    by_category: dict[str, dict] = {}
    purchases = purchase_tax = 0
    for row in conn.execute(
        "SELECT category, amount_cents, tax_cents FROM expenses WHERE voided_at IS NULL AND spent_on>=? AND spent_on<=?", (start, end)
    ).fetchall():
        bucket = by_category.setdefault(row["category"], {"category": row["category"], "label": labels.get(row["category"], row["category"]),
                                                           "amount_cents": 0, "tax_cents": 0, "count": 0})
        bucket["amount_cents"] += int(row["amount_cents"])
        bucket["tax_cents"] += int(row["tax_cents"])
        bucket["count"] += 1
        purchases += int(row["amount_cents"])
        purchase_tax += int(row["tax_cents"])
    registered = bool(cfg.get("tax_registered"))
    if not registered:
        sales_tax = purchase_tax = 0
    income = sales - sales_tax
    costs = purchases - purchase_tax
    categories = sorted(by_category.values(), key=lambda c: -c["amount_cents"])
    for item in categories:
        item["net_cents"] = item["amount_cents"] - (item["tax_cents"] if registered else 0)
    return {
        "start": start, "end": end, "basis": basis, "registered": registered, "country": cfg.get("country", ""),
        "tax_label": cfg.get("tax_label", "Tax"),
        "bas": {"G1": sales, "1A": sales_tax, "1B": purchase_tax, "net": sales_tax - purchase_tax},
        "pnl": {"income_cents": income, "expenses_cents": costs, "profit_cents": income - costs, "categories": categories},
    }
