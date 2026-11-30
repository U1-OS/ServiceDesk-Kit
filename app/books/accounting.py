"""Full SMB Accounting Engine (Xero + Stripe Billing parity):
- Chart of Accounts (COA) with auto-seeded standard accounts
- Accounts Payable / Bills to Pay with 1-click Pay from Linked Business Bank
- Recurring Invoices / Subscriptions with automatic cadence advancement
- Live Balance Sheet, Aged Receivables (AR), Aged Payables (AP), and printable Financial Statements PDF.
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta
from html import escape

from .. import documents, invoicing
from ..db import audit
from ..errors import PortalError
from ..security import now_iso
from . import treasury

DEFAULT_COA = (
    ("1000", "Business Bank Account", "asset", "Exempt"),
    ("1100", "Accounts Receivable", "asset", "Exempt"),
    ("1200", "Stripe / Payment Clearing", "asset", "Exempt"),
    ("2000", "Accounts Payable (Bills)", "liability", "Exempt"),
    ("2100", "GST / Sales Tax Payable", "liability", "Exempt"),
    ("2200", "Payroll & Super Payable", "liability", "Exempt"),
    ("3000", "Owner Capital Contributed", "equity", "Exempt"),
    ("3100", "Owner Drawings", "equity", "Exempt"),
    ("4000", "Service & Sales Revenue", "revenue", "Taxable"),
    ("4100", "Recurring / Subscription Revenue", "revenue", "Taxable"),
    ("5000", "Cost of Services", "expense", "Taxable"),
    ("6000", "Wages & Salaries", "expense", "Exempt"),
    ("6100", "Rent & Utilities", "expense", "Taxable"),
    ("6200", "Software & Subscriptions", "expense", "Taxable"),
    ("6300", "Supplies & Equipment", "expense", "Taxable"),
    ("6900", "General Operating Expenses", "expense", "Taxable"),
)


def ensure_default_coa(conn) -> None:
    existing = conn.execute("SELECT COUNT(*) AS n FROM chart_of_accounts").fetchone()["n"]
    if existing:
        return
    ts = now_iso()
    for code, name, atype, tax_def in DEFAULT_COA:
        conn.execute(
            "INSERT OR IGNORE INTO chart_of_accounts(code, name, acct_type, tax_default, active, created_at) "
            "VALUES(?,?,?,?,1,?)",
            (code, name, atype, tax_def, ts),
        )


def list_coa(conn) -> list[dict]:
    ensure_default_coa(conn)
    rows = conn.execute("SELECT * FROM chart_of_accounts WHERE active=1 ORDER BY code").fetchall()
    return [dict(r) for r in rows]


def add_coa(conn, payload: dict, actor_id: int) -> dict:
    ensure_default_coa(conn)
    code = "".join(ch for ch in (payload.get("code") or "").strip().upper() if ch.isalnum() or ch in "-")[:16]
    name = (payload.get("name") or "").strip()[:100]
    atype = payload.get("acct_type") or "expense"
    if not code or not name:
        raise PortalError(400, "Account code and name are required.")
    if atype not in ("asset", "liability", "equity", "revenue", "expense"):
        raise PortalError(400, "Invalid account type.")
    if conn.execute("SELECT 1 FROM chart_of_accounts WHERE code=?", (code,)).fetchone():
        raise PortalError(409, f"Account code {code} already exists.")
    cid = conn.execute(
        "INSERT INTO chart_of_accounts(code, name, acct_type, tax_default, active, created_at) VALUES(?,?,?,?,1,?)",
        (code, name, atype, (payload.get("tax_default") or "Taxable").strip()[:32], now_iso()),
    ).lastrowid
    audit(conn, actor_id, "coa_create", "chart_of_accounts", cid, f"{code} {name}")
    return dict(conn.execute("SELECT * FROM chart_of_accounts WHERE id=?", (cid,)).fetchone())


# ---------- Accounts Payable (Bills to Pay) ----------
def list_bills(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT b.*, c.name AS account_name FROM supplier_bills b "
        "LEFT JOIN chart_of_accounts c ON c.code=b.account_code "
        "WHERE b.status != 'void' ORDER BY CASE b.status WHEN 'unpaid' THEN 0 ELSE 1 END, b.due_date ASC, b.id DESC"
    ).fetchall()
    today_s = date.today().isoformat()
    out = []
    for r in rows:
        d = dict(r)
        d["is_overdue"] = d["status"] == "unpaid" and d["due_date"] < today_s
        out.append(d)
    return out


def create_bill(conn, payload: dict, actor_id: int) -> dict:
    ensure_default_coa(conn)
    supplier = (payload.get("supplier_name") or "").strip()[:120]
    if not supplier:
        raise PortalError(400, "Supplier name is required.")
    amt = int(payload.get("amount_cents") or 0)
    if amt <= 0:
        raise PortalError(400, "Bill amount must be greater than zero.")
    issue_d = (payload.get("issue_date") or date.today().isoformat()).strip()
    due_d = (payload.get("due_date") or (date.today() + timedelta(days=14)).isoformat()).strip()
    try:
        date.fromisoformat(issue_d)
        date.fromisoformat(due_d)
    except ValueError as exc:
        raise PortalError(400, "Invalid bill date.") from exc
    bid = conn.execute(
        "INSERT INTO supplier_bills(supplier_name, bill_number, account_code, issue_date, due_date, "
        "amount_cents, tax_cents, status, note, created_by, created_at) VALUES(?,?,?,?,?,?,?,'unpaid',?,?,?)",
        (
            supplier,
            (payload.get("bill_number") or "").strip()[:60],
            (payload.get("account_code") or "6900").strip()[:16],
            issue_d,
            due_d,
            amt,
            max(0, int(payload.get("tax_cents") or 0)),
            (payload.get("note") or "").strip()[:400],
            actor_id,
            now_iso(),
        ),
    ).lastrowid
    audit(conn, actor_id, "bill_create", "supplier_bill", bid, f"{supplier} {amt}c")
    return dict(conn.execute("SELECT * FROM supplier_bills WHERE id=?", (bid,)).fetchone())


def pay_bill(conn, bill_id: int, *, method: str = "bank", reference: str = "", actor_id: int) -> dict:
    bill = conn.execute("SELECT * FROM supplier_bills WHERE id=?", (bill_id,)).fetchone()
    if not bill:
        raise PortalError(404, "Bill not found.")
    if bill["status"] != "unpaid":
        raise PortalError(409, "Bill is already settled or void.")
    today_s = date.today().isoformat()
    payout = treasury.record_payout(
        conn,
        occurred_on=today_s,
        payout_type="supplier_bill",
        recipient_name=bill["supplier_name"],
        amount_cents=int(bill["amount_cents"]),
        from_account="",
        method=method or "bank",
        reference=reference or bill["bill_number"] or f"BILL-{bill_id}",
        note=bill["note"] or f"Paid supplier bill {bill['bill_number']}",
        actor_id=actor_id,
    )
    conn.execute(
        "UPDATE supplier_bills SET status='paid', paid_on=?, payout_id=? WHERE id=?",
        (today_s, payout["id"], bill_id),
    )
    audit(conn, actor_id, "bill_pay", "supplier_bill", bill_id, f"payout={payout['id']}")
    return dict(conn.execute("SELECT * FROM supplier_bills WHERE id=?", (bill_id,)).fetchone())


def void_bill(conn, bill_id: int, actor_id: int) -> dict:
    bill = conn.execute("SELECT * FROM supplier_bills WHERE id=?", (bill_id,)).fetchone()
    if not bill:
        raise PortalError(404, "Bill not found.")
    conn.execute("UPDATE supplier_bills SET status='void' WHERE id=?", (bill_id,))
    audit(conn, actor_id, "bill_void", "supplier_bill", bill_id)
    return dict(conn.execute("SELECT * FROM supplier_bills WHERE id=?", (bill_id,)).fetchone())


# ---------- Recurring Invoices / Subscriptions ----------
def _advance_date(d: date, cadence: str) -> date:
    if cadence == "weekly":
        return d + timedelta(days=7)
    if cadence == "fortnightly":
        return d + timedelta(days=14)
    months = 3 if cadence == "quarterly" else 1
    y = d.year + (d.month - 1 + months) // 12
    m = (d.month - 1 + months) % 12 + 1
    day = min(d.day, calendar.monthrange(y, m)[1])
    return date(y, m, day)


def list_recurring(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT r.*, u.first_name, u.last_name, u.email "
        "FROM recurring_invoices r JOIN users u ON u.id=r.family_id "
        "ORDER BY r.active DESC, r.next_run_date ASC, r.id DESC"
    ).fetchall()
    return [dict(r) for r in rows]


def create_recurring(conn, payload: dict, actor_id: int) -> dict:
    fid = int(payload.get("family_id") or 0)
    if not conn.execute("SELECT 1 FROM users WHERE id=?", (fid,)).fetchone():
        raise PortalError(404, "Client not found.")
    desc = (payload.get("description") or "").strip()[:160]
    amt = int(payload.get("amount_cents") or 0)
    cadence = payload.get("cadence") or "monthly"
    next_d = (payload.get("next_run_date") or date.today().isoformat()).strip()
    if not desc or amt <= 0 or cadence not in ("weekly", "fortnightly", "monthly", "quarterly"):
        raise PortalError(400, "Invalid recurring invoice details.")
    try:
        date.fromisoformat(next_d)
    except ValueError as exc:
        raise PortalError(400, "Invalid next run date.") from exc
    rid = conn.execute(
        "INSERT INTO recurring_invoices(family_id, description, amount_cents, cadence, next_run_date, auto_issue, active, created_by, created_at) "
        "VALUES(?,?,?,?,?,?,1,?,?)",
        (fid, desc, amt, cadence, next_d, 1 if payload.get("auto_issue", True) else 0, actor_id, now_iso()),
    ).lastrowid
    audit(conn, actor_id, "recurring_create", "recurring_invoice", rid, f"{cadence} {amt}c")
    return dict(conn.execute("SELECT * FROM recurring_invoices WHERE id=?", (rid,)).fetchone())


def toggle_recurring(conn, rec_id: int, active: bool, actor_id: int) -> dict:
    if not conn.execute("SELECT 1 FROM recurring_invoices WHERE id=?", (rec_id,)).fetchone():
        raise PortalError(404, "Recurring schedule not found.")
    conn.execute("UPDATE recurring_invoices SET active=? WHERE id=?", (1 if active else 0, rec_id))
    audit(conn, actor_id, "recurring_toggle", "recurring_invoice", rec_id, f"active={active}")
    return dict(conn.execute("SELECT * FROM recurring_invoices WHERE id=?", (rec_id,)).fetchone())


def run_due_recurring(conn, *, today_d: date, tax_cfg: dict, seller: dict, actor_id: int) -> dict:
    today_s = today_d.isoformat()
    due = conn.execute(
        "SELECT * FROM recurring_invoices WHERE active=1 AND next_run_date <= ? ORDER BY next_run_date ASC",
        (today_s,),
    ).fetchall()
    created_ids = []
    tax_on = bool(tax_cfg.get("tax_registered") and int(tax_cfg.get("tax_rate_bp") or 0) > 0)
    for r in due:
        inv = invoicing.create_invoice(
            conn,
            family_id=int(r["family_id"]),
            lines=[{"description": r["description"], "quantity": 1, "unit_cents": int(r["amount_cents"]), "taxable": tax_on}],
            notes=f"Recurring ({r['cadence']})",
            kind="invoice",
            booking_id=None,
            actor_id=actor_id,
            cfg=tax_cfg,
        )
        if r["auto_issue"]:
            invoicing.approve(conn, inv["id"], actor_id=actor_id, cfg=tax_cfg, seller=seller, today=today_d)
        next_d = _advance_date(date.fromisoformat(r["next_run_date"]), r["cadence"]).isoformat()
        conn.execute("UPDATE recurring_invoices SET next_run_date=?, last_run_at=? WHERE id=?", (next_d, now_iso(), r["id"]))
        created_ids.append(inv["id"])
    return {"generated": len(created_ids), "invoice_ids": created_ids}


# ---------- Balance Sheet & AR/AP Ageing ----------
def ageing_report(conn, today_d: date) -> dict:
    ar = {"current": 0, "d1_30": 0, "d31_60": 0, "d60_plus": 0, "total": 0}
    invs = conn.execute(
        "SELECT i.id, i.amount_cents, i.due_date, "
        "COALESCE((SELECT SUM(CASE WHEN p.kind='payment' THEN p.amount_cents WHEN p.kind='refund' THEN -p.amount_cents ELSE 0 END) "
        "FROM payments p WHERE p.invoice_id=i.id AND p.voided_at IS NULL), 0) AS paid_cents "
        "FROM invoices i WHERE i.status IN ('approved','issued') AND i.voided_at IS NULL"
    ).fetchall()
    for inv in invs:
        bal = max(0, int(inv["amount_cents"] or 0) - int(inv["paid_cents"] or 0))
        if bal <= 0:
            continue
        ar["total"] += bal
        try:
            dd = date.fromisoformat(str(inv["due_date"] or "")[:10])
            late = (today_d - dd).days
        except ValueError:
            late = 0
        if late <= 0:
            ar["current"] += bal
        elif late <= 30:
            ar["d1_30"] += bal
        elif late <= 60:
            ar["d31_60"] += bal
        else:
            ar["d60_plus"] += bal

    ap = {"current": 0, "d1_30": 0, "d31_60": 0, "d60_plus": 0, "total": 0}
    bills = conn.execute("SELECT amount_cents, due_date FROM supplier_bills WHERE status='unpaid'").fetchall()
    for b in bills:
        amt = int(b["amount_cents"] or 0)
        ap["total"] += amt
        try:
            dd = date.fromisoformat(str(b["due_date"] or "")[:10])
            late = (today_d - dd).days
        except ValueError:
            late = 0
        if late <= 0:
            ap["current"] += amt
        elif late <= 30:
            ap["d1_30"] += amt
        elif late <= 60:
            ap["d31_60"] += amt
        else:
            ap["d60_plus"] += amt

    return {"receivables": ar, "payables": ap}


def balance_sheet(conn, *, tax_cfg: dict, today_d: date) -> dict:
    t = treasury.summary(conn, tax_cfg=tax_cfg)
    ag = ageing_report(conn, today_d)
    cash_at_bank = t["net_business_cash_cents"]
    accounts_receivable = ag["receivables"]["total"]
    total_assets = cash_at_bank + accounts_receivable

    accounts_payable = ag["payables"]["total"]
    tax_payable = t["estimated_tax_owed_cents"]
    total_liabilities = accounts_payable + tax_payable

    net_equity = total_assets - total_liabilities
    owner_capital = t["deposits_cents"]
    owner_drawings = t["withdrawals_cents"]
    retained_earnings = net_equity - (owner_capital - owner_drawings)

    return {
        "as_of": today_d.isoformat(),
        "assets": {
            "cash_at_bank_cents": cash_at_bank,
            "accounts_receivable_cents": accounts_receivable,
            "total_cents": total_assets,
        },
        "liabilities": {
            "accounts_payable_cents": accounts_payable,
            "tax_payable_cents": tax_payable,
            "total_cents": total_liabilities,
        },
        "equity": {
            "owner_capital_cents": owner_capital,
            "owner_drawings_cents": owner_drawings,
            "retained_earnings_cents": retained_earnings,
            "total_cents": net_equity,
        },
        "forecast_30d": cashflow_forecast_30d(conn, today_d=today_d, current_cash=cash_at_bank),
        "ageing": ag,
    }


def cashflow_forecast_30d(conn, *, today_d: date, current_cash: int) -> dict:
    horizon = (today_d + timedelta(days=30)).isoformat()
    invs = conn.execute(
        "SELECT i.amount_cents, "
        "COALESCE((SELECT SUM(CASE WHEN p.kind='payment' THEN p.amount_cents WHEN p.kind='refund' THEN -p.amount_cents ELSE 0 END) "
        "FROM payments p WHERE p.invoice_id=i.id AND p.voided_at IS NULL), 0) AS paid_cents "
        "FROM invoices i WHERE i.status IN ('approved','issued') AND i.voided_at IS NULL AND (i.due_date IS NULL OR i.due_date <= ?)",
        (horizon,),
    ).fetchall()
    expected_ar = sum(max(0, int(r["amount_cents"] or 0) - int(r["paid_cents"] or 0)) for r in invs)
    rec_rows = conn.execute(
        "SELECT amount_cents FROM recurring_invoices WHERE active=1 AND next_run_date <= ?",
        (horizon,),
    ).fetchall()
    expected_rec = sum(int(r["amount_cents"] or 0) for r in rec_rows)
    bill_rows = conn.execute(
        "SELECT amount_cents FROM supplier_bills WHERE status='unpaid' AND due_date <= ?",
        (horizon,),
    ).fetchall()
    expected_bills = sum(int(r["amount_cents"] or 0) for r in bill_rows)
    projected = current_cash + expected_ar + expected_rec - expected_bills
    return {
        "current_cash_cents": current_cash,
        "expected_in_cents": expected_ar + expected_rec,
        "expected_out_cents": expected_bills,
        "projected_cash_cents": projected,
    }


def trial_balance_rows(conn, *, tax_cfg: dict, today_d: date) -> list[dict]:
    bs = balance_sheet(conn, tax_cfg=tax_cfg, today_d=today_d)
    t = treasury.summary(conn, tax_cfg=tax_cfg)
    return [
        {"code": "1000", "account": "Business Bank Account", "type": "Asset", "debit_cents": max(0, bs["assets"]["cash_at_bank_cents"]), "credit_cents": max(0, -bs["assets"]["cash_at_bank_cents"])},
        {"code": "1100", "account": "Accounts Receivable", "type": "Asset", "debit_cents": bs["assets"]["accounts_receivable_cents"], "credit_cents": 0},
        {"code": "2000", "account": "Accounts Payable (Bills)", "type": "Liability", "debit_cents": 0, "credit_cents": bs["liabilities"]["accounts_payable_cents"]},
        {"code": "2100", "account": "Tax / GST Payable", "type": "Liability", "debit_cents": 0, "credit_cents": bs["liabilities"]["tax_payable_cents"]},
        {"code": "3000", "account": "Owner Capital Contributed", "type": "Equity", "debit_cents": 0, "credit_cents": bs["equity"]["owner_capital_cents"]},
        {"code": "3100", "account": "Owner Drawings", "type": "Equity", "debit_cents": bs["equity"]["owner_drawings_cents"], "credit_cents": 0},
        {"code": "4000", "account": "Collected Sales Revenue", "type": "Revenue", "debit_cents": 0, "credit_cents": max(0, t["collected_cents"])},
        {"code": "6900", "account": "Operating Expenses & Payouts", "type": "Expense", "debit_cents": t["expenses_cents"] + t["payouts_cents"], "credit_cents": 0},
    ]


def send_overdue_reminders(conn, *, today_d: date, actor_id: int) -> dict:
    today_s = today_d.isoformat()
    rows = conn.execute(
        "SELECT i.id, i.number, i.amount_cents, i.due_date, u.email, u.first_name, "
        "COALESCE((SELECT SUM(CASE WHEN p.kind='payment' THEN p.amount_cents WHEN p.kind='refund' THEN -p.amount_cents ELSE 0 END) "
        "FROM payments p WHERE p.invoice_id=i.id AND p.voided_at IS NULL), 0) AS paid_cents "
        "FROM invoices i JOIN users u ON u.id=i.family_id "
        "WHERE i.status IN ('approved','issued') AND i.voided_at IS NULL AND i.due_date < ?",
        (today_s,),
    ).fetchall()
    queued = 0
    ts = now_iso()
    for r in rows:
        bal = max(0, int(r["amount_cents"] or 0) - int(r["paid_cents"] or 0))
        if bal <= 0 or not r["email"]:
            continue
        inv_num = r["number"] or f"INV-{r['id']}"
        conn.execute(
            "INSERT INTO outbound_messages(channel, kind, to_address, subject, body, status, scheduled_for, created_at) "
            "VALUES('email','reminder',?,?,?,'queued',?,?)",
            (
                r["email"],
                f"Payment reminder: Invoice {inv_num}",
                f"Hi {r['first_name'] or 'there'},\n\nThis is a friendly reminder that invoice {inv_num} (due {r['due_date']}) has an outstanding balance of ${bal/100:.2f}.\n\nThank you!",
                ts,
                ts,
            ),
        )
        queued += 1
    audit(conn, actor_id, "batch_overdue_reminders", "invoice", None, f"queued={queued}")
    return {"queued": queued}


def statements_html(conn, *, today_d: date, brand: dict, tax_cfg: dict, currency: str) -> str:
    bs = balance_sheet(conn, tax_cfg=tax_cfg, today_d=today_d)
    biz = escape(brand.get("business_name") or tax_cfg.get("legal_name") or "Business")
    accent = escape(brand.get("accent") or brand.get("colours", {}).get("blue") or "#4f46e5")
    fmt = lambda c: escape(documents.money(int(c or 0), currency))
    ar = bs["ageing"]["receivables"]
    ap = bs["ageing"]["payables"]
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>Financial Statements — {biz}</title>
<style>
  body{{font-family:Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#f8fafc;color:#0f172a;margin:0;padding:28px;font-size:13.5px}}
  .bar{{max-width:820px;margin:0 auto 12px;display:flex;justify-content:flex-end}}.btn{{padding:8px 14px;border-radius:8px;border:1px solid #cbd5e1;background:#fff;font-weight:600;cursor:pointer}}
  .sheet{{max-width:820px;margin:0 auto;background:#fff;border:1px solid #cbd5e1;border-radius:10px;padding:34px 38px;border-top:6px solid {accent}}}
  .top{{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:2px solid #0f172a;padding-bottom:14px;margin-bottom:20px}}
  h1{{margin:0;font-size:20px}} h2{{margin:22px 0 8px;font-size:13px;text-transform:uppercase;letter-spacing:.06em;color:#475569}}
  .muted{{color:#64748b;font-size:12px;margin:3px 0 0}}
  table{{width:100%;border-collapse:collapse}} th,td{{padding:9px 10px;border-bottom:1px solid #e2e8f0;text-align:left}}
  th{{background:#f1f5f9;font-size:11px;text-transform:uppercase;letter-spacing:.05em}} .num{{text-align:right;font-variant-numeric:tabular-nums;font-weight:600}}
  tr.tot td{{font-weight:800;border-top:2px solid #0f172a;background:#f8fafc}}
  @media print{{body{{background:#fff;padding:0}}.bar{{display:none}}.sheet{{border:0;padding:0}}}}
</style></head><body>
<div class="bar"><button class="btn" onclick="window.print()">Print / Save PDF</button></div>
<article class="sheet">
  <header class="top"><div><h1>{biz}</h1><p class="muted">Balance Sheet &amp; Aged Receivables / Payables</p></div><div style="text-align:right"><strong>As of {escape(bs['as_of'])}</strong><p class="muted">Currency: {escape(currency)}</p></div></header>
  <h2>1. Balance Sheet</h2>
  <table><tbody>
    <tr><td><strong>Assets</strong> — Cash at Bank</td><td class="num">{fmt(bs['assets']['cash_at_bank_cents'])}</td></tr>
    <tr><td><strong>Assets</strong> — Accounts Receivable (Owed to You)</td><td class="num">{fmt(bs['assets']['accounts_receivable_cents'])}</td></tr>
    <tr class="tot"><td>Total Assets</td><td class="num">{fmt(bs['assets']['total_cents'])}</td></tr>
    <tr><td><strong>Liabilities</strong> — Accounts Payable (Unpaid Bills)</td><td class="num">{fmt(bs['liabilities']['accounts_payable_cents'])}</td></tr>
    <tr><td><strong>Liabilities</strong> — Estimated {escape(tax_cfg.get('tax_label') or 'Tax')} Payable</td><td class="num">{fmt(bs['liabilities']['tax_payable_cents'])}</td></tr>
    <tr class="tot"><td>Total Liabilities</td><td class="num">{fmt(bs['liabilities']['total_cents'])}</td></tr>
    <tr><td><strong>Equity</strong> — Owner Capital Contributed</td><td class="num">{fmt(bs['equity']['owner_capital_cents'])}</td></tr>
    <tr><td><strong>Equity</strong> — Less Owner Drawings</td><td class="num">−{fmt(bs['equity']['owner_drawings_cents'])}</td></tr>
    <tr><td><strong>Equity</strong> — Retained Earnings</td><td class="num">{fmt(bs['equity']['retained_earnings_cents'])}</td></tr>
    <tr class="tot"><td>Net Equity (Assets − Liabilities)</td><td class="num">{fmt(bs['equity']['total_cents'])}</td></tr>
  </tbody></table>
  <h2>2. Aged Receivables &amp; Payables</h2>
  <table><thead><tr><th>Category</th><th class="num">Current</th><th class="num">1–30 Days</th><th class="num">31–60 Days</th><th class="num">60+ Days</th><th class="num">Total</th></tr></thead><tbody>
    <tr><td>Accounts Receivable (Clients)</td><td class="num">{fmt(ar['current'])}</td><td class="num">{fmt(ar['d1_30'])}</td><td class="num">{fmt(ar['d31_60'])}</td><td class="num">{fmt(ar['d60_plus'])}</td><td class="num">{fmt(ar['total'])}</td></tr>
    <tr><td>Accounts Payable (Supplier Bills)</td><td class="num">{fmt(ap['current'])}</td><td class="num">{fmt(ap['d1_30'])}</td><td class="num">{fmt(ap['d31_60'])}</td><td class="num">{fmt(ap['d60_plus'])}</td><td class="num">{fmt(ap['total'])}</td></tr>
  </tbody></table>
</article></body></html>"""
