"""Bank statement CSV import and reconciliation.

Works with the CSV every bank's online banking exports (with or without a header row, one signed amount column or
separate debit/credit columns, day-first or month-first dates). Each line is fingerprinted so importing an
overlapping statement twice never doubles anything. Money in is matched to payments already recorded or to open
invoices (number in the narrative wins); money out is matched to expenses or turned into one in a tap.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import date, datetime, timedelta

from ..errors import PortalError
from ..i18n import t

MAX_ROWS = 5000
DATE_HEADS = ("date", "posted", "transaction date", "value date", "fecha", "datum", "data", "日期", "booking date")
AMOUNT_HEADS = ("amount", "value", "importe", "montant", "betrag", "valor", "金额", "amount (aud)")
DEBIT_HEADS = ("debit", "withdrawal", "withdrawals", "money out", "paid out", "debit amount", "débit", "soll")
CREDIT_HEADS = ("credit", "deposit", "deposits", "money in", "paid in", "credit amount", "crédit", "haben")
TEXT_HEADS = ("description", "narrative", "details", "transaction details", "memo", "payee", "particulars", "descripción",
              "libellé", "verwendungszweck", "descrição", "摘要", "name")
REF_HEADS = ("reference", "ref", "référence", "referenz", "referência", "cheque number")
MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}


def parse_amount(value: str) -> int | None:
    text = (value or "").strip()
    if not text:
        return None
    negative = text.startswith("-") or (text.startswith("(") and text.endswith(")")) or text.upper().endswith("DR")
    if text.upper().endswith("CR"):
        negative = False
    digits = re.sub(r"[^\d.,]", "", text)
    if not digits or not re.search(r"\d", digits):
        return None
    if "," in digits and "." in digits:
        digits = digits.replace(",", "") if digits.rfind(".") > digits.rfind(",") else digits.replace(".", "").replace(",", ".")
    elif "," in digits and re.search(r",\d{2}$", digits):
        digits = digits.replace(",", ".")
    else:
        digits = digits.replace(",", "")
    try:
        cents = round(float(digits) * 100)
    except ValueError:
        return None
    return -cents if negative else cents


def parse_date(value: str, month_first: bool) -> date | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text[:10]).date()
    except ValueError:
        pass
    match = re.fullmatch(r"(\d{1,2})[/\-. ](\d{1,2})[/\-. ](\d{2,4})(?:\s.*)?", text)
    if match:
        a, b, year = (int(x) for x in match.groups())
        year += 2000 if year < 100 else 0
        day, month = (b, a) if month_first else (a, b)
        if month > 12 and day <= 12:
            day, month = month, day
        try:
            return date(year, month, day)
        except ValueError:
            return None
    match = re.fullmatch(r"(\d{1,2})[ \-]([A-Za-z]{3})[A-Za-z]*[ \-,]+(\d{2,4})", text)
    if match and match.group(2).lower() in MONTHS:
        year = int(match.group(3))
        year += 2000 if year < 100 else 0
        try:
            return date(year, MONTHS[match.group(2).lower()], int(match.group(1)))
        except ValueError:
            return None
    return None


def _find(header: list[str], names: tuple) -> int | None:
    for index, cell in enumerate(header):
        if cell in names:
            return index
    for index, cell in enumerate(header):
        if any(name in cell for name in names):
            return index
    return None


def parse(text: str, *, month_first: bool = False) -> list[dict]:
    if text.startswith("\ufeff"):
        text = text[1:]
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = [row for row in csv.reader(io.StringIO(text), dialect) if any(cell.strip() for cell in row)]
    if not rows:
        raise PortalError(400, t("books.err.csvEmpty"))
    if len(rows) > MAX_ROWS + 1:
        raise PortalError(413, t("books.err.csvRows", rows=MAX_ROWS))
    header = [cell.strip().lower() for cell in rows[0]]
    has_header = parse_date(rows[0][0] if rows[0] else "", month_first) is None and any(h in " ".join(header) for h in ("date", "amount", "fecha", "datum", "data", "日期", "montant", "debit", "credit"))
    if has_header:
        body = rows[1:]
        col_date = _find(header, DATE_HEADS)
        col_amount = _find(header, AMOUNT_HEADS)
        col_debit = _find(header, DEBIT_HEADS)
        col_credit = _find(header, CREDIT_HEADS)
        col_text = _find(header, TEXT_HEADS)
        col_ref = _find(header, REF_HEADS)
        if col_amount in (col_debit, col_credit):
            col_amount = None if col_debit is not None and col_credit is not None else col_amount
    else:
        body = rows
        first = rows[0]
        col_date = next((i for i, cell in enumerate(first) if parse_date(cell, month_first)), None)
        col_amount = next((i for i, cell in enumerate(first) if i != col_date and parse_amount(cell) is not None), None)
        texts = [i for i, cell in enumerate(first) if i not in (col_date, col_amount) and parse_amount(cell) is None]
        col_text = max(texts, key=lambda i: len(first[i]), default=None)
        col_debit = col_credit = col_ref = None
    if col_date is None or (col_amount is None and col_debit is None and col_credit is None):
        raise PortalError(400, t("books.err.csvColumns"))
    out, seen = [], {}
    for row in body:
        cell = lambda i: row[i].strip() if i is not None and i < len(row) else ""  # noqa: E731
        when = parse_date(cell(col_date), month_first)
        if not when:
            continue
        if col_amount is not None:
            amount = parse_amount(cell(col_amount))
        else:
            debit, credit = parse_amount(cell(col_debit)) or 0, parse_amount(cell(col_credit)) or 0
            amount = abs(credit) - abs(debit) if (debit or credit) else None
        if not amount:
            continue
        description = re.sub(r"\s+", " ", cell(col_text))[:300]
        reference = cell(col_ref)[:120]
        base = f"{when.isoformat()}|{amount}|{description.lower()}|{reference.lower()}"
        seen[base] = seen.get(base, 0) + 1
        fingerprint = hashlib.sha256(f"{base}|{seen[base]}".encode()).hexdigest()
        out.append({"posted_on": when.isoformat(), "amount_cents": amount, "description": description, "reference": reference,
                    "fingerprint": fingerprint})
    if not out:
        raise PortalError(400, t("books.err.csvColumns"))
    return out


def _near(day: str, other: str, days: int = 10) -> bool:
    try:
        return abs((date.fromisoformat(day[:10]) - date.fromisoformat(other[:10])).days) <= days
    except ValueError:
        return False


def suggestions(conn, line: dict, open_invoices: list[dict]) -> list[dict]:
    """Best matches first. Each has kind, id, label, score (0-100)."""
    text = f"{line['description']} {line['reference']}".lower()
    amount = int(line["amount_cents"])
    found: list[dict] = []
    if amount > 0:
        for row in conn.execute(
            """SELECT p.id, p.amount_cents, p.received_on, p.receipt_number, i.number, u.first_name, u.last_name FROM payments p
               JOIN invoices i ON i.id=p.invoice_id LEFT JOIN users u ON u.id=i.family_id
               WHERE p.voided_at IS NULL AND p.kind='payment' AND p.amount_cents=?
                 AND p.id NOT IN (SELECT match_id FROM bank_lines WHERE match_kind='payment' AND status='matched' AND match_id IS NOT NULL)""",
            (amount,),
        ).fetchall():
            if not _near(row["received_on"], line["posted_on"]):
                continue
            score = 80 + (15 if row["number"] and row["number"].lower() in text else 0)
            found.append({"kind": "payment", "id": row["id"], "score": score, "number": row["number"], "receipt": row["receipt_number"],
                          "name": f"{row['first_name'] or ''} {row['last_name'] or ''}".strip(), "date": row["received_on"][:10]})
        for invoice in open_invoices:
            balance = int(invoice["balance_cents"])
            number_hit = bool(invoice.get("number")) and invoice["number"].lower() in text
            name_hit = bool(invoice.get("client_last_name")) and len(invoice["client_last_name"]) > 2 and invoice["client_last_name"].lower() in text
            if balance != amount and not (number_hit and amount < balance):
                continue
            score = (60 if balance == amount else 40) + (35 if number_hit else 0) + (10 if name_hit else 0)
            found.append({"kind": "invoice", "id": invoice["id"], "score": min(score, 99), "number": invoice["number"],
                          "name": f"{invoice.get('client_first_name') or ''} {invoice.get('client_last_name') or ''}".strip(),
                          "balance_cents": balance, "partial": balance != amount})
    else:
        for row in conn.execute(
            """SELECT id, supplier, spent_on, amount_cents FROM expenses
               WHERE voided_at IS NULL AND amount_cents=? AND (bank_line_id IS NULL)""", (-amount,)
        ).fetchall():
            if not _near(row["spent_on"], line["posted_on"]):
                continue
            score = 75 + (20 if row["supplier"] and row["supplier"].lower()[:6] in text else 0)
            found.append({"kind": "expense", "id": row["id"], "score": score, "name": row["supplier"], "date": row["spent_on"]})
    found.sort(key=lambda item: -item["score"])
    return found[:4]


def supplier_guess(description: str) -> str:
    words = re.sub(r"\b(card|visa|eftpos|pos|purchase|debit|payment|to|transfer|xx\d+|\d{4,})\b", " ", description, flags=re.I)
    words = re.sub(r"\s+", " ", words).strip(" -*")
    return words[:60] or description[:60]


def window(days: int, today: date) -> str:
    return (today - timedelta(days=days)).isoformat()
