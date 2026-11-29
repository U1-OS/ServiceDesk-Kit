"""Owner reports: money, visits, no-shows, retention and who owes what. Every table also downloads as CSV."""
from __future__ import annotations

import csv
import io
from datetime import date, timedelta

from .. import invoicing
from . import vouchers


def _month(value: str) -> str:
    return str(value or "")[:7]


def _months(start: date, end: date) -> list[str]:
    out, year, month = [], start.year, start.month
    while (year, month) <= (end.year, end.month):
        out.append(f"{year:04d}-{month:02d}")
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return out


def build(conn, *, start: date, end: date, today: date) -> dict:
    lo, hi = start.isoformat(), end.isoformat()
    months = {key: {"month": key, "received_cents": 0, "refunded_cents": 0, "invoiced_cents": 0, "visits": 0, "no_shows": 0,
                    "cancellations": 0, "new_clients": 0} for key in _months(start, end)}
    for row in conn.execute(
        "SELECT kind, amount_cents, received_on FROM payments WHERE voided_at IS NULL AND received_on>=? AND received_on<=?", (lo, hi)
    ).fetchall():
        bucket = months.get(_month(row["received_on"]))
        if not bucket:
            continue
        if row["kind"] == "refund":
            bucket["refunded_cents"] += int(row["amount_cents"])
        else:
            bucket["received_cents"] += int(row["amount_cents"])
    for row in conn.execute(
        "SELECT amount_cents, issue_date FROM invoices WHERE status<>'draft' AND voided_at IS NULL AND issue_date>=? AND issue_date<=?", (lo, hi)
    ).fetchall():
        bucket = months.get(_month(row["issue_date"]))
        if bucket:
            bucket["invoiced_cents"] += int(row["amount_cents"])
    bookings = conn.execute(
        """SELECT b.id, b.family_id, b.guest_email, b.status, b.occurrence_date, b.cancelled_at, b.rescheduled_from, c.title, c.price_cents, c.capacity
           FROM bookings b JOIN classes c ON c.id=b.class_id WHERE b.occurrence_date>=? AND b.occurrence_date<=?""",
        (lo, hi),
    ).fetchall()
    services: dict[str, dict] = {}
    rescheduled = {row["rescheduled_from"] for row in bookings if row.get("rescheduled_from")}
    attended = no_show = cancelled = 0
    for row in bookings:
        bucket = months.get(_month(row["occurrence_date"]))
        service = services.setdefault(row["title"], {"service": row["title"], "visits": 0, "no_shows": 0, "cancellations": 0, "value_cents": 0})
        if row["status"] == "attended":
            attended += 1
            service["visits"] += 1
            service["value_cents"] += int(row["price_cents"])
            if bucket:
                bucket["visits"] += 1
        elif row["status"] == "no_show":
            no_show += 1
            service["no_shows"] += 1
            if bucket:
                bucket["no_shows"] += 1
        elif row["status"] == "cancelled" and row["id"] not in rescheduled:
            cancelled += 1
            service["cancellations"] += 1
            if bucket:
                bucket["cancellations"] += 1
    finished = attended + no_show
    first_visit: dict = {}
    for row in conn.execute(
        "SELECT family_id, MIN(occurrence_date) AS first FROM bookings WHERE family_id IS NOT NULL AND status IN ('attended','booked') GROUP BY family_id"
    ).fetchall():
        first_visit[row["family_id"]] = row["first"]
        bucket = months.get(_month(row["first"]))
        if bucket and lo <= row["first"] <= hi:
            bucket["new_clients"] += 1
    # Retention: of the clients seen in the window before this one, how many came back in this window.
    span = (end - start).days + 1
    prev_lo, prev_hi = (start - timedelta(days=span)).isoformat(), (start - timedelta(days=1)).isoformat()
    def seen(a: str, b: str) -> set:
        return {row["family_id"] for row in conn.execute(
            "SELECT DISTINCT family_id FROM bookings WHERE family_id IS NOT NULL AND status='attended' AND occurrence_date>=? AND occurrence_date<=?",
            (a, b),
        ).fetchall()}
    before, now_seen = seen(prev_lo, prev_hi), seen(lo, hi)
    retained = len(before & now_seen)
    # Rebooking: attended visits followed by another booking for the same client within 42 days.
    visits = conn.execute(
        "SELECT family_id, occurrence_date FROM bookings WHERE family_id IS NOT NULL AND status IN ('attended','booked') ORDER BY family_id, occurrence_date"
    ).fetchall()
    by_client: dict = {}
    for row in visits:
        by_client.setdefault(row["family_id"], []).append(row["occurrence_date"])
    rebook_base = rebooked = 0
    for row in bookings:
        if row["status"] != "attended" or not row["family_id"]:
            continue
        rebook_base += 1
        limit = (date.fromisoformat(row["occurrence_date"]) + timedelta(days=42)).isoformat()
        if any(row["occurrence_date"] < other <= limit for other in by_client.get(row["family_id"], [])):
            rebooked += 1
    # Who owes what, by age past due.
    aging = {"current": 0, "1_30": 0, "31_60": 0, "61_90": 0, "90_plus": 0}
    owing: dict[int, dict] = {}
    for invoice in invoicing.list_invoices(conn, family_id=None, today=today):
        if invoice["payment_status"] not in {"unpaid", "partial", "overdue"}:
            continue
        due = invoice.get("due_date") or ""
        late = (today - date.fromisoformat(due)).days if due else 0
        key = "current" if late <= 0 else "1_30" if late <= 30 else "31_60" if late <= 60 else "61_90" if late <= 90 else "90_plus"
        aging[key] += invoice["balance_cents"]
        person = owing.setdefault(invoice["family_id"], {"family_id": invoice["family_id"], "client": f"{invoice.get('client_first_name') or ''} {invoice.get('client_last_name') or ''}".strip(), "owing_cents": 0, "oldest_due": due})
        person["owing_cents"] += invoice["balance_cents"]
        if due and (not person["oldest_due"] or due < person["oldest_due"]):
            person["oldest_due"] = due
    top = conn.execute(
        """SELECT u.id AS family_id, u.first_name, u.last_name, SUM(CASE WHEN p.kind='refund' THEN -p.amount_cents ELSE p.amount_cents END) AS paid_cents
           FROM payments p JOIN users u ON u.id=p.family_id WHERE p.voided_at IS NULL AND p.received_on>=? AND p.received_on<=?
           GROUP BY u.id, u.first_name, u.last_name ORDER BY paid_cents DESC LIMIT 10""",
        (lo, hi),
    ).fetchall()
    received = sum(m["received_cents"] - m["refunded_cents"] for m in months.values())
    invoiced_count = conn.execute(
        "SELECT COUNT(*) AS n FROM invoices WHERE status<>'draft' AND voided_at IS NULL AND issue_date>=? AND issue_date<=?", (lo, hi)
    ).fetchone()["n"]
    invoiced_total = sum(m["invoiced_cents"] for m in months.values())
    def pct(a: int, b: int) -> float | None:
        return round(a * 100 / b, 1) if b else None
    return {
        "from": lo, "to": hi,
        "summary": {
            "net_received_cents": received,
            "invoiced_cents": invoiced_total,
            "average_invoice_cents": invoiced_total // invoiced_count if invoiced_count else 0,
            "visits": attended,
            "no_show_rate": pct(no_show, finished),
            "cancellation_rate": pct(cancelled, finished + cancelled),
            "active_clients": len(now_seen),
            "retention_rate": pct(retained, len(before)),
            "rebooking_rate": pct(rebooked, rebook_base),
            "outstanding_cents": sum(aging.values()),
            "voucher_liability_cents": vouchers.liability_cents(conn, today),
        },
        "months": list(months.values()),
        "services": sorted(services.values(), key=lambda item: (-item["value_cents"], item["service"])),
        "aging": aging,
        "owing": sorted(owing.values(), key=lambda item: -item["owing_cents"]),
        "top_clients": top,
    }


SECTIONS = {
    "months": ["month", "received_cents", "refunded_cents", "invoiced_cents", "visits", "no_shows", "cancellations", "new_clients"],
    "services": ["service", "visits", "no_shows", "cancellations", "value_cents"],
    "owing": ["family_id", "client", "owing_cents", "oldest_due"],
    "top_clients": ["family_id", "first_name", "last_name", "paid_cents"],
}


def _cell(value):
    """Stop spreadsheet apps from running a client-typed name as a formula."""
    if isinstance(value, str) and value[:1] in {"=", "+", "-", "@", "\t", "\r"}:
        return "'" + value
    return value


def to_csv(report: dict, section: str) -> str:
    out = io.StringIO()
    if section == "summary":
        writer = csv.writer(out)
        writer.writerow(["metric", "value"])
        for key, value in report["summary"].items():
            writer.writerow([key, "" if value is None else value])
        for key, value in report["aging"].items():
            writer.writerow([f"aging_{key}_cents", value])
        return out.getvalue()
    columns = SECTIONS[section]
    writer = csv.DictWriter(out, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in report[section]:
        writer.writerow({key: _cell(row.get(key)) for key in columns})
    return out.getvalue()
