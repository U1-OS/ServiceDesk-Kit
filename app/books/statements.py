"""Customer statements, the way Xero does them: Activity (everything in a date range with a running balance) and
Outstanding (what is owed as at a date, with ageing). Rendered on the same branded paper as invoices."""
from __future__ import annotations

from datetime import date
from html import escape

from .. import documents, invoicing
from ..i18n import t

AGE_BUCKETS = ("current", "d1_30", "d31_60", "d61_90", "d90")


def age_labels() -> dict:
    return {"current": t("books.age.current"), "d1_30": t("books.age.d1_30"), "d31_60": t("books.age.d31_60"),
            "d61_90": t("books.age.d61_90"), "d90": t("books.age.d90")}


def _events(conn, family_id: int) -> list[dict]:
    out = []
    for row in conn.execute(
        """SELECT id, number, description, amount_cents, issue_date FROM invoices
           WHERE family_id=? AND status<>'draft' AND voided_at IS NULL AND issue_date<>''""", (family_id,)
    ).fetchall():
        out.append({"date": row["issue_date"], "kind": "invoice", "ref": row["number"], "detail": row["description"],
                    "amount_cents": int(row["amount_cents"]), "order": 0, "id": row["id"]})
    for row in conn.execute(
        """SELECT p.id, p.kind, p.amount_cents, p.received_on, p.receipt_number, i.number FROM payments p
           JOIN invoices i ON i.id=p.invoice_id
           WHERE i.family_id=? AND p.voided_at IS NULL AND i.voided_at IS NULL AND i.status<>'draft'""", (family_id,)
    ).fetchall():
        refund = row["kind"] == "refund"
        out.append({"date": row["received_on"][:10], "kind": "refund_paid" if refund else "payment", "ref": row["receipt_number"] or row["number"],
                    "detail": row["number"], "amount_cents": int(row["amount_cents"]) * (1 if refund else -1), "order": 1, "id": row["id"]})
    for row in conn.execute(
        """SELECT r.id, r.number, r.amount_cents, r.issue_date, r.refunded_at, i.number AS invoice_number FROM refunds r
           JOIN invoices i ON i.id=r.invoice_id WHERE i.family_id=? AND r.status='refunded' AND i.voided_at IS NULL""", (family_id,)
    ).fetchall():
        when = row["issue_date"] or (row["refunded_at"] or "")[:10]
        out.append({"date": when, "kind": "credit", "ref": row["number"], "detail": row["invoice_number"],
                    "amount_cents": -int(row["amount_cents"]), "order": 2, "id": row["id"]})
    out.sort(key=lambda e: (e["date"], e["order"], e["id"]))
    return out


def activity(conn, family_id: int, start: date, end: date) -> dict:
    events = _events(conn, family_id)
    lo, hi = start.isoformat(), end.isoformat()
    opening = sum(e["amount_cents"] for e in events if e["date"] < lo)
    running, rows = opening, []
    for event in events:
        if lo <= event["date"] <= hi:
            running += event["amount_cents"]
            rows.append({**event, "balance_cents": running})
    invoiced = sum(e["amount_cents"] for e in rows if e["kind"] == "invoice")
    received = -sum(e["amount_cents"] for e in rows if e["kind"] == "payment")
    return {"type": "activity", "start": lo, "end": hi, "opening_cents": opening, "closing_cents": running, "rows": rows,
            "invoiced_cents": invoiced, "received_cents": received}


def outstanding(conn, family_id: int, as_at: date) -> dict:
    rows, ages = [], dict.fromkeys(AGE_BUCKETS, 0)
    for item in invoicing.list_invoices(conn, family_id=family_id, today=as_at):
        if item["payment_status"] not in {"unpaid", "partial", "overdue"} or item["balance_cents"] <= 0:
            continue
        if (item.get("issue_date") or "") > as_at.isoformat():
            continue
        late = 0
        if item.get("due_date"):
            late = (as_at - date.fromisoformat(item["due_date"])).days
        bucket = "current" if late <= 0 else "d1_30" if late <= 30 else "d31_60" if late <= 60 else "d61_90" if late <= 90 else "d90"
        ages[bucket] += item["balance_cents"]
        rows.append({"id": item["id"], "ref": item["number"], "detail": item["description"], "date": item.get("issue_date") or "",
                     "due_date": item.get("due_date") or "", "amount_cents": int(item["amount_cents"]), "balance_cents": item["balance_cents"],
                     "days_late": max(0, late), "bucket": bucket})
    rows.sort(key=lambda r: (r["due_date"], r["id"]))
    return {"type": "outstanding", "as_at": as_at.isoformat(), "rows": rows, "ages": ages, "total_cents": sum(ages.values())}


def html(statement: dict, *, client: dict, brand: dict, cfg: dict, currency: str, bank_details: str = "", pay_hint: str = "") -> str:
    money = lambda cents: escape(documents.money(cents, currency))  # noqa: E731
    seller = {"business_name": brand.get("business_name", ""), "legal_name": cfg.get("legal_name", ""),
              "business_number": cfg.get("business_number", ""), "business_number_label": cfg.get("business_number_label", ""),
              "business_address": cfg.get("business_address", "")}
    name = f"{client.get('first_name') or ''} {client.get('last_name') or ''}".strip() or client.get("email", "")
    accent = documents._accent(brand, cfg)
    if statement["type"] == "activity":
        heading = t("books.statement.activity")
        kinds = {"invoice": t("books.statement.kindInvoice"), "payment": t("books.statement.kindPayment"),
                 "credit": t("books.statement.kindCredit"), "refund_paid": t("books.statement.kindRefund")}
        body_rows = [f'<tr><td>{documents._date(statement["start"])}</td><td class="desc">{escape(t("books.statement.opening"))}</td><td></td><td></td>'
                     f'<td class="n">{money(statement["opening_cents"])}</td></tr>']
        for row in statement["rows"]:
            debit = money(row["amount_cents"]) if row["amount_cents"] > 0 else ""
            credit = money(-row["amount_cents"]) if row["amount_cents"] < 0 else ""
            body_rows.append(f'<tr><td>{documents._date(row["date"])}</td><td class="desc">{escape(kinds[row["kind"]])} {escape(row["ref"] or "")}'
                             f'<small>{escape(row["detail"] or "")}</small></td><td class="n">{debit}</td><td class="n">{credit}</td>'
                             f'<td class="n">{money(row["balance_cents"])}</td></tr>')
        head = (f'<th>{escape(t("books.statement.date"))}</th><th>{escape(t("books.statement.activityCol"))}</th>'
                f'<th class="n">{escape(t("books.statement.charged"))}</th><th class="n">{escape(t("books.statement.paid"))}</th>'
                f'<th class="n">{escape(t("books.statement.balance"))}</th>')
        period = f'{documents._date(statement["start"])} – {documents._date(statement["end"])}'
        due = statement["closing_cents"]
        summary = (f'<tr><td>{escape(t("books.statement.opening"))}</td><td class="n">{money(statement["opening_cents"])}</td></tr>'
                   f'<tr><td>{escape(t("books.statement.invoiced"))}</td><td class="n">{money(statement["invoiced_cents"])}</td></tr>'
                   f'<tr class="less"><td>{escape(t("books.statement.received"))}</td><td class="n">−{money(statement["received_cents"])}</td></tr>'
                   f'<tr class="grand"><td>{escape(t("books.statement.closing"))}</td><td class="n">{money(due)}</td></tr>')
        ageing = ""
    else:
        heading = t("books.statement.outstanding")
        body_rows = []
        for row in statement["rows"]:
            late = t("books.statement.daysLate", count=row["days_late"]) if row["days_late"] else t("books.statement.notDue")
            body_rows.append(f'<tr><td>{documents._date(row["date"])}</td><td class="desc">{escape(row["ref"] or "")}<small>{escape(row["detail"] or "")}</small></td>'
                             f'<td>{documents._date(row["due_date"])}<small>{escape(late)}</small></td><td class="n">{money(row["amount_cents"])}</td>'
                             f'<td class="n">{money(row["balance_cents"])}</td></tr>')
        if not body_rows:
            body_rows.append(f'<tr><td colspan="5" class="desc">{escape(t("books.statement.nothingOwed"))}</td></tr>')
        head = (f'<th>{escape(t("books.statement.date"))}</th><th>{escape(t("books.statement.invoiceCol"))}</th>'
                f'<th>{escape(t("books.statement.due"))}</th><th class="n">{escape(t("books.statement.total"))}</th>'
                f'<th class="n">{escape(t("books.statement.owing"))}</th>')
        period = documents._date(statement["as_at"])
        due = statement["total_cents"]
        summary = f'<tr class="grand"><td>{escape(t("books.statement.totalOwing"))}</td><td class="n">{money(due)}</td></tr>'
        labels = age_labels()
        cells = "".join(f'<div><span class="label">{escape(labels[key])}</span><strong>{money(statement["ages"][key])}</strong></div>'
                        for key in AGE_BUCKETS)
        ageing = f'<section class="facts ages" style="grid-template-columns:repeat(5,1fr)">{cells}</section>'
    pay = ""
    if due > 0 and (bank_details or pay_hint):
        pay = (f'<section class="pay block" style="grid-template-columns:1fr"><div class="card"><h3>{documents.ICONS["bank"]}{escape(t("books.statement.howToPay"))}</h3>'
               f'<p>{escape(bank_details or pay_hint)}</p></div></section>')
    body = f"""<div class="wrap"><main class="sheet">
<header class="head">{documents._seller_block(seller, brand, cfg)}
<div class="title"><h1>{escape(t('books.statement.title'))}</h1><div class="no">{escape(heading)}</div></div></header>
<section class="facts" style="grid-template-columns:1.6fr 1.2fr 1.2fr">
<div><span class="label">{escape(t('books.statement.for'))}</span><strong>{escape(name)}</strong><span class="sub">{escape(client.get('email') or '')}</span></div>
<div><span class="label">{escape(t('books.statement.period'))}</span><strong>{period}</strong></div>
<div class="due"><span class="label">{escape(t('books.statement.amountDue'))}</span><strong>{money(max(0, due))}</strong></div>
</section>
{ageing}
<table class="items"><thead><tr>{head}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>
<section class="sum block"><div class="taxnotes"></div><table class="totals"><tbody>{summary}</tbody></table></section>
{pay}
{documents._foot(seller, brand, cfg, currency, t('books.statement.title'))}
</main></div>"""
    bar = f"<span>{escape(t('books.statement.title'))}</span><small>{escape(name)}</small>"
    return documents._page(f"{t('books.statement.title')} · {name}", accent, body, bar=bar, country=cfg.get("country", ""), brand=brand)
