"""Full SMB Accounting Engine (Xero + Stripe Billing parity):
- Chart of Accounts (COA) with auto-seeded standard accounts
- Accounts Payable / Bills to Pay with 1-click Pay from Linked Business Bank
- Recurring Invoices / Subscriptions with automatic cadence advancement
- Live Balance Sheet, Aged Receivables (AR), Aged Payables (AP), and printable Financial Statements PDF.
"""
from __future__ import annotations

import calendar
import json
from datetime import date, timedelta
from html import escape

from .. import documents, invoicing
from ..db import audit
from ..errors import PortalError
from ..security import now_iso
from . import treasury
from .search import universal_search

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
            "INSERT INTO chart_of_accounts(code, name, acct_type, tax_default, active, created_at) "
            "VALUES(?,?,?,?,1,?) ON CONFLICT(code) DO NOTHING",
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
    enforce_lock_date(conn, issue_d)
    ap_status = payload.get("approval_status") or "approved"
    if ap_status not in ("draft", "pending_approval", "approved"):
        ap_status = "approved"
    bid = conn.execute(
        "INSERT INTO supplier_bills(supplier_name, bill_number, account_code, issue_date, due_date, "
        "amount_cents, tax_cents, status, note, approval_status, approved_by, approved_at, created_by, created_at) "
        "VALUES(?,?,?,?,?,?,?,'unpaid',?,?,?,?,?,?)",
        (
            supplier,
            (payload.get("bill_number") or "").strip()[:60],
            (payload.get("account_code") or "6900").strip()[:16],
            issue_d,
            due_d,
            amt,
            max(0, int(payload.get("tax_cents") or 0)),
            (payload.get("note") or "").strip()[:400],
            ap_status,
            actor_id if ap_status == "approved" else None,
            now_iso() if ap_status == "approved" else "",
            actor_id,
            now_iso(),
        ),
    ).lastrowid
    audit(conn, actor_id, "bill_create", "supplier_bill", bid, f"{supplier} {amt}c ({ap_status})")
    return dict(conn.execute("SELECT * FROM supplier_bills WHERE id=?", (bid,)).fetchone())


def approve_bill(conn, bill_id: int, actor_id: int) -> dict:
    bill = conn.execute("SELECT * FROM supplier_bills WHERE id=?", (bill_id,)).fetchone()
    if not bill:
        raise PortalError(404, "Bill not found.")
    if bill["status"] == "void":
        raise PortalError(409, "Cannot approve a void bill.")
    conn.execute(
        "UPDATE supplier_bills SET approval_status='approved', approved_by=?, approved_at=? WHERE id=?",
        (actor_id, now_iso(), bill_id),
    )
    audit(conn, actor_id, "bill_approve", "supplier_bill", bill_id)
    return dict(conn.execute("SELECT * FROM supplier_bills WHERE id=?", (bill_id,)).fetchone())


def pay_bill(conn, bill_id: int, *, method: str = "bank", reference: str = "", actor_id: int) -> dict:
    bill = conn.execute("SELECT * FROM supplier_bills WHERE id=?", (bill_id,)).fetchone()
    if not bill:
        raise PortalError(404, "Bill not found.")
    if bill["status"] != "unpaid":
        raise PortalError(409, "Bill is already settled or void.")
    if (bill.get("approval_status") or "approved") != "approved":
        raise PortalError(409, "Approve this supplier bill before paying it.")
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


# ---------- Double-Entry Journal Entries (Sage / Xero Accountant Depth) ----------
def list_journals(conn) -> list[dict]:
    entries = conn.execute("SELECT * FROM journal_entries ORDER BY entry_date DESC, id DESC LIMIT 40").fetchall()
    out = []
    for e in entries:
        d = dict(e)
        lines = conn.execute(
            "SELECT l.*, c.name AS account_name FROM journal_lines l "
            "LEFT JOIN chart_of_accounts c ON c.code=l.account_code WHERE l.entry_id=? ORDER BY l.id",
            (e["id"],),
        ).fetchall()
        d["lines"] = [dict(x) for x in lines]
        d["total_cents"] = sum(int(x["debit_cents"]) for x in d["lines"])
        out.append(d)
    return out


def create_journal(conn, payload: dict, actor_id: int) -> dict:
    ensure_default_coa(conn)
    entry_date = (payload.get("entry_date") or date.today().isoformat()).strip()
    try:
        date.fromisoformat(entry_date)
    except ValueError as exc:
        raise PortalError(400, "Invalid journal date.") from exc
    enforce_lock_date(conn, entry_date)
    memo = (payload.get("memo") or "").strip()[:240]
    if not memo:
        raise PortalError(400, "Journal memo is required.")
    lines = payload.get("lines") or []
    if len(lines) < 2:
        raise PortalError(400, "A double-entry journal requires at least 2 lines.")
    tot_dr = sum(max(0, int(l.get("debit_cents") or 0)) for l in lines)
    tot_cr = sum(max(0, int(l.get("credit_cents") or 0)) for l in lines)
    if tot_dr <= 0 or tot_dr != tot_cr:
        raise PortalError(400, "Journal entry must balance: total debits must equal total credits.")
    eid = conn.execute(
        "INSERT INTO journal_entries(entry_date, reference, memo, created_by, created_at) VALUES(?,?,?,?,?)",
        (entry_date, (payload.get("reference") or "").strip()[:60], memo, actor_id, now_iso()),
    ).lastrowid
    for l in lines:
        conn.execute(
            "INSERT INTO journal_lines(entry_id, account_code, debit_cents, credit_cents, description) VALUES(?,?,?,?,?)",
            (eid, str(l.get("account_code") or "6900")[:16], max(0, int(l.get("debit_cents") or 0)),
             max(0, int(l.get("credit_cents") or 0)), (l.get("description") or "").strip()[:160]),
        )
    audit(conn, actor_id, "journal_post", "journal_entry", eid, f"{tot_dr}c {memo[:60]}")
    return next(j for j in list_journals(conn) if j["id"] == eid)


def reverse_journal(conn, journal_id: int, *, reverse_date: str = "", reason: str = "", actor_id: int) -> dict:
    orig = conn.execute("SELECT * FROM journal_entries WHERE id=?", (journal_id,)).fetchone()
    if not orig:
        raise PortalError(404, "Journal entry not found.")
    if orig.get("reversed_by_entry_id"):
        raise PortalError(409, f"Journal #{journal_id} has already been reversed by Journal #{orig['reversed_by_entry_id']}.")
    rev_d = (reverse_date or date.today().isoformat()).strip()
    enforce_lock_date(conn, rev_d)
    orig_lines = conn.execute("SELECT * FROM journal_lines WHERE entry_id=? ORDER BY id", (journal_id,)).fetchall()
    if len(orig_lines) < 2:
        raise PortalError(400, "Original journal has insufficient lines to reverse.")
    memo = f"Reversal of #{journal_id}: {orig['memo']}" + (f" ({reason.strip()})" if reason.strip() else "")
    mirrored = [
        {
            "account_code": l["account_code"],
            "debit_cents": int(l["credit_cents"] or 0),
            "credit_cents": int(l["debit_cents"] or 0),
            "description": f"Reverse line: {l['description'] or orig['memo']}"[:160],
        }
        for l in orig_lines
    ]
    rev_entry = create_journal(
        conn,
        {"entry_date": rev_d, "reference": f"REV-{orig.get('reference') or journal_id}"[:60], "memo": memo[:240], "lines": mirrored},
        actor_id,
    )
    conn.execute("UPDATE journal_entries SET reverses_entry_id=? WHERE id=?", (journal_id, rev_entry["id"]))
    conn.execute("UPDATE journal_entries SET reversed_by_entry_id=? WHERE id=?", (rev_entry["id"], journal_id))
    audit(conn, actor_id, "journal_reverse", "journal_entry", rev_entry["id"], f"reverses=#{journal_id}")
    return next(j for j in list_journals(conn) if j["id"] == rev_entry["id"])


def get_opening_balances(conn) -> dict:
    ensure_default_coa(conn)
    batches = [dict(r) for r in conn.execute("SELECT * FROM opening_balance_batches ORDER BY id DESC LIMIT 10").fetchall()]
    for b in batches:
        try:
            b["lines"] = json.loads(b.get("lines_json") or "[]")
        except ValueError:
            b["lines"] = []
    return {"batches": batches, "latest": batches[0] if batches else None}


def post_opening_balances(conn, *, as_of_date: str, lines: list[dict], actor_id: int) -> dict:
    ensure_default_coa(conn)
    try:
        date.fromisoformat(as_of_date)
    except ValueError as exc:
        raise PortalError(400, "Invalid opening balance date.") from exc
    enforce_lock_date(conn, as_of_date)
    journal = create_journal(
        conn,
        {
            "entry_date": as_of_date,
            "reference": f"OB-{as_of_date}",
            "memo": f"Opening balances as of {as_of_date}",
            "lines": lines,
        },
        actor_id,
    )
    bid = conn.execute(
        "INSERT INTO opening_balance_batches(as_of_date, journal_id, lines_json, created_by, created_at) VALUES(?,?,?,?,?)",
        (as_of_date, journal["id"], json.dumps(lines), actor_id, now_iso()),
    ).lastrowid
    # Sync bank opening balance if account 1000 appears in the opening entry
    bank_net = sum(int(l.get("debit_cents") or 0) - int(l.get("credit_cents") or 0) for l in lines if str(l.get("account_code")) == "1000")
    if bank_net != 0:
        acct = treasury.get_bank_account(conn)
        if acct:
            conn.execute("UPDATE owner_bank_accounts SET opening_balance_cents=?, updated_by=?, updated_at=? WHERE id=?",
                         (bank_net, actor_id, now_iso(), acct["id"]))
    audit(conn, actor_id, "opening_balances_post", "opening_balance_batch", bid, f"{as_of_date} journal#{journal['id']}")
    return {"id": bid, "as_of_date": as_of_date, "journal": journal}


def list_recurring_bills(conn) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM recurring_bills ORDER BY active DESC, next_run_date ASC, id DESC").fetchall()]


def create_recurring_bill(conn, payload: dict, actor_id: int) -> dict:
    supplier = (payload.get("supplier_name") or "").strip()[:120]
    amt = int(payload.get("amount_cents") or 0)
    cadence = payload.get("cadence") or "monthly"
    next_d = (payload.get("next_run_date") or date.today().isoformat()).strip()
    if not supplier or amt <= 0 or cadence not in ("weekly", "fortnightly", "monthly", "quarterly"):
        raise PortalError(400, "Invalid recurring bill details.")
    try:
        date.fromisoformat(next_d)
    except ValueError as exc:
        raise PortalError(400, "Invalid next run date.") from exc
    rid = conn.execute(
        "INSERT INTO recurring_bills(supplier_name, account_code, amount_cents, tax_cents, cadence, next_run_date, note, active, created_by, created_at) "
        "VALUES(?,?,?,?,?,?,?,1,?,?)",
        (
            supplier,
            (payload.get("account_code") or "6900").strip()[:16],
            amt,
            max(0, int(payload.get("tax_cents") or 0)),
            cadence,
            next_d,
            (payload.get("note") or "").strip()[:400],
            actor_id,
            now_iso(),
        ),
    ).lastrowid
    audit(conn, actor_id, "recurring_bill_create", "recurring_bill", rid, f"{supplier} {amt}c")
    return dict(conn.execute("SELECT * FROM recurring_bills WHERE id=?", (rid,)).fetchone())


def toggle_recurring_bill(conn, rec_id: int, active: bool, actor_id: int) -> dict:
    if not conn.execute("SELECT 1 FROM recurring_bills WHERE id=?", (rec_id,)).fetchone():
        raise PortalError(404, "Recurring bill schedule not found.")
    conn.execute("UPDATE recurring_bills SET active=? WHERE id=?", (1 if active else 0, rec_id))
    audit(conn, actor_id, "recurring_bill_toggle", "recurring_bill", rec_id, f"active={active}")
    return dict(conn.execute("SELECT * FROM recurring_bills WHERE id=?", (rec_id,)).fetchone())


def run_due_recurring_bills(conn, *, today_d: date, actor_id: int) -> dict:
    today_s = today_d.isoformat()
    due = conn.execute("SELECT * FROM recurring_bills WHERE active=1 AND next_run_date <= ? ORDER BY next_run_date ASC", (today_s,)).fetchall()
    bill_ids = []
    for r in due:
        created = create_bill(
            conn,
            {
                "supplier_name": r["supplier_name"],
                "bill_number": f"RB-{r['id']}-{today_s.replace('-', '')[2:]}",
                "account_code": r["account_code"],
                "issue_date": today_s,
                "due_date": (today_d + timedelta(days=14)).isoformat(),
                "amount_cents": int(r["amount_cents"]),
                "tax_cents": int(r["tax_cents"] or 0),
                "note": r["note"] or f"Recurring bill ({r['cadence']})",
                "approval_status": "approved",
            },
            actor_id,
        )
        next_d = _advance_date(date.fromisoformat(r["next_run_date"]), r["cadence"]).isoformat()
        conn.execute("UPDATE recurring_bills SET next_run_date=?, last_run_at=? WHERE id=?", (next_d, now_iso(), r["id"]))
        bill_ids.append(created["id"])
    return {"generated": len(bill_ids), "bill_ids": bill_ids}


# ---------- Inventory & Stock Tracking (MYOB / Xero / Square Retail) ----------
def list_inventory(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM inventory_items WHERE active=1 ORDER BY name").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        sell = int(d["sell_cents"] or 0)
        cost = int(d["cost_cents"] or 0)
        d["margin_pct"] = round(((sell - cost) / sell) * 100, 1) if sell > 0 else 0.0
        d["low_stock"] = int(d["qty_on_hand"] or 0) <= int(d["reorder_level"] or 0)
        out.append(d)
    return out


def upsert_inventory(conn, payload: dict, actor_id: int) -> dict:
    sku = "".join(ch for ch in (payload.get("sku") or "").strip().upper() if ch.isalnum() or ch in "-_")[:32]
    name = (payload.get("name") or "").strip()[:120]
    if not sku or not name:
        raise PortalError(400, "SKU and item name are required.")
    cost = max(0, int(payload.get("cost_cents") or 0))
    sell = max(0, int(payload.get("sell_cents") or 0))
    qty = int(payload.get("qty_on_hand") or 0)
    reorder = max(0, int(payload.get("reorder_level") or 5))
    supplier = (payload.get("supplier_name") or "").strip()[:120]
    ts = now_iso()
    existing = conn.execute("SELECT id FROM inventory_items WHERE sku=?", (sku,)).fetchone()
    if existing:
        conn.execute(
            "UPDATE inventory_items SET name=?, cost_cents=?, sell_cents=?, qty_on_hand=?, reorder_level=?, supplier_name=?, updated_at=? WHERE id=?",
            (name, cost, sell, qty, reorder, supplier, ts, existing["id"]),
        )
        iid = existing["id"]
    else:
        iid = conn.execute(
            "INSERT INTO inventory_items(sku, name, cost_cents, sell_cents, qty_on_hand, reorder_level, supplier_name, active, updated_at) "
            "VALUES(?,?,?,?,?,?,?,1,?)",
            (sku, name, cost, sell, qty, reorder, supplier, ts),
        ).lastrowid
    audit(conn, actor_id, "inventory_upsert", "inventory_item", iid, f"{sku} qty={qty}")
    return next(i for i in list_inventory(conn) if i["id"] == iid)


def adjust_inventory(conn, item_id: int, delta: int, actor_id: int) -> dict:
    row = conn.execute("SELECT * FROM inventory_items WHERE id=?", (item_id,)).fetchone()
    if not row:
        raise PortalError(404, "Inventory item not found.")
    new_qty = max(0, int(row["qty_on_hand"] or 0) + int(delta))
    conn.execute("UPDATE inventory_items SET qty_on_hand=?, updated_at=? WHERE id=?", (new_qty, now_iso(), item_id))
    audit(conn, actor_id, "inventory_adjust", "inventory_item", item_id, f"delta={delta} new={new_qty}")
    return next(i for i in list_inventory(conn) if i["id"] == item_id)


# ---------- Projects / Cost-Center Profitability (FreshBooks / Enterprise) ----------
def list_projects(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM business_projects WHERE status != 'archived' ORDER BY id DESC").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        rev = int(d["revenue_cents"] or 0)
        cost = int(d["cost_cents"] or 0)
        d["profit_cents"] = rev - cost
        d["margin_pct"] = round(((rev - cost) / rev) * 100, 1) if rev > 0 else 0.0
        out.append(d)
    return out


def create_project(conn, payload: dict, actor_id: int) -> dict:
    code = "".join(ch for ch in (payload.get("code") or "").strip().upper() if ch.isalnum() or ch in "-_")[:24]
    name = (payload.get("name") or "").strip()[:120]
    if not code or not name:
        raise PortalError(400, "Project code and name are required.")
    if conn.execute("SELECT 1 FROM business_projects WHERE code=?", (code,)).fetchone():
        raise PortalError(409, f"Project code {code} already exists.")
    pid = conn.execute(
        "INSERT INTO business_projects(code, name, client_name, budget_cents, revenue_cents, cost_cents, status, created_by, created_at) "
        "VALUES(?,?,?,?,?,?,'active',?,?)",
        (
            code, name, (payload.get("client_name") or "").strip()[:120],
            max(0, int(payload.get("budget_cents") or 0)),
            max(0, int(payload.get("revenue_cents") or 0)),
            max(0, int(payload.get("cost_cents") or 0)),
            actor_id, now_iso(),
        ),
    ).lastrowid
    audit(conn, actor_id, "project_create", "business_project", pid, f"{code} {name}")
    return next(p for p in list_projects(conn) if p["id"] == pid)


# ---------- Hnry-Style Auto Tax Vault ----------
def auto_tax_vault(conn, *, tax_cfg: dict, actor_id: int) -> dict:
    t_sum = treasury.summary(conn, tax_cfg=tax_cfg)
    unreserved = max(0, int(t_sum["estimated_tax_owed_cents"]) - int(t_sum["tax_reserved_cents"]))
    if unreserved <= 0:
        return {"transferred_cents": 0, "message": "Tax vault is already fully funded."}
    tx = treasury.record(
        conn,
        occurred_on=date.today().isoformat(),
        kind="tax_reserve",
        amount_cents=unreserved,
        account_name="Auto Tax Vault",
        method="bank",
        reference="Auto Tax-As-You-Earn Reserve",
        note="Automatically reserved estimated tax/GST owed.",
        actor_id=actor_id,
    )
    return {"transferred_cents": unreserved, "transaction_id": tx["id"]}


# ---------- Smart Bank Auto-Reconciliation Rules & Payout Fee Splitter ----------
def list_bank_rules(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT r.*, c.name AS account_name FROM bank_rules r "
        "LEFT JOIN chart_of_accounts c ON c.code=r.account_code ORDER BY r.id DESC"
    ).fetchall()
    return [dict(r) for r in rows]


def create_bank_rule(conn, payload: dict, actor_id: int) -> dict:
    ensure_default_coa(conn)
    match_text = (payload.get("match_text") or "").strip()[:120]
    if not match_text:
        raise PortalError(400, "Match keyword is required.")
    rid = conn.execute(
        "INSERT INTO bank_rules(match_text, account_code, category, tax_default, created_by, created_at) "
        "VALUES(?,?,?,?,?,?)",
        (
            match_text,
            (payload.get("account_code") or "6900").strip()[:16],
            (payload.get("category") or "general").strip()[:40],
            (payload.get("tax_default") or "Taxable").strip()[:32],
            actor_id,
            now_iso(),
        ),
    ).lastrowid
    audit(conn, actor_id, "bank_rule_create", "bank_rule", rid, match_text)
    return next(r for r in list_bank_rules(conn) if r["id"] == rid)


def delete_bank_rule(conn, rule_id: int, actor_id: int) -> dict:
    conn.execute("DELETE FROM bank_rules WHERE id=?", (rule_id,))
    audit(conn, actor_id, "bank_rule_delete", "bank_rule", rule_id)
    return {"deleted": True, "id": rule_id}


def apply_bank_rules(conn, actor_id: int) -> dict:
    rules = list_bank_rules(conn)
    if not rules:
        return {"matched": 0}
    open_lines = conn.execute(
        "SELECT id, posted_on, description, amount_cents FROM bank_lines WHERE status='open' ORDER BY id LIMIT 200"
    ).fetchall()
    matched = 0
    ts = now_iso()
    for line in open_lines:
        desc_low = str(line["description"] or "").lower()
        amt = int(line["amount_cents"] or 0)
        for r in rules:
            if r["match_text"].lower() in desc_low:
                if amt < 0:
                    exp_id = conn.execute(
                        "INSERT INTO expenses(spent_on, supplier, category, description, amount_cents, tax_cents, method, created_by, created_at) "
                        "VALUES(?,?,?,?,?,0,'bank',?,?)",
                        (line["posted_on"], r["match_text"], r["category"], line["description"][:200], abs(amt), actor_id, ts),
                    ).lastrowid
                    conn.execute(
                        "UPDATE bank_lines SET status='matched', match_kind='expense', match_id=?, matched_by=?, matched_at=? WHERE id=?",
                        (exp_id, actor_id, ts, line["id"]),
                    )
                else:
                    conn.execute(
                        "UPDATE bank_lines SET status='matched', match_kind='rule', match_id=?, matched_by=?, matched_at=? WHERE id=?",
                        (r["id"], actor_id, ts, line["id"]),
                    )
                matched += 1
                break
    audit(conn, actor_id, "bank_rules_apply", "bank_rule", None, f"matched={matched}")
    return {"matched": matched}


def record_fee_split(conn, payload: dict, actor_id: int) -> dict:
    """Split a gross Stripe/Square/gateway sale into net bank deposit + processing fee via balanced journal."""
    gross = int(payload.get("gross_cents") or 0)
    net = int(payload.get("net_cents") or 0)
    provider = (payload.get("provider") or "Stripe").strip()[:40]
    ref = (payload.get("reference") or f"{provider} payout split").strip()[:60]
    on = (payload.get("entry_date") or date.today().isoformat()).strip()
    if gross <= 0 or net <= 0 or net > gross:
        raise PortalError(400, "Net deposit must be greater than 0 and less than or equal to gross sale.")
    fee = gross - net
    lines = [
        {"account_code": "1000", "debit_cents": net, "credit_cents": 0, "description": f"{provider} net bank deposit"},
        {"account_code": "4000", "debit_cents": 0, "credit_cents": gross, "description": f"{provider} gross sales"},
    ]
    if fee > 0:
        lines.append({"account_code": "6900", "debit_cents": fee, "credit_cents": 0, "description": f"{provider} processing fees"})
    journal = create_journal(
        conn,
        {"entry_date": on, "reference": ref, "memo": f"{provider} payout fee split (gross {gross/100:.2f}, fee {fee/100:.2f})", "lines": lines},
        actor_id,
    )
    return {"journal": journal, "gross_cents": gross, "net_cents": net, "fee_cents": fee}


# ---------- Smart Receipt & Bill Auto-Scan Parser ----------
def scan_bill_text(conn, raw_text: str) -> dict:
    import re
    text = (raw_text or "").strip()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    supplier = lines[0][:80] if lines else ""
    inv_m = re.search(r"(?:invoice|inv|bill|ref)[\s#:.-]*([A-Z0-9][A-Z0-9-]{2,20})", text, re.I)
    bill_number = inv_m.group(1) if inv_m else ""
    date_m = re.search(r"(\d{4}-\d{2}-\d{2})", text)
    issue_date = date_m.group(1) if date_m else date.today().isoformat()
    amounts = [float(m.replace(",", "")) for m in re.findall(r"(?:\$|AUD|USD|GBP|EUR)?\s*(\d{1,3}(?:,\d{3})*\.\d{2})", text)]
    total_cents = round(max(amounts) * 100) if amounts else 0
    gst_m = re.search(r"(?:gst|vat|tax)[^\d]{0,12}(\d{1,3}(?:,\d{3})*\.\d{2})", text, re.I)
    tax_cents = round(float(gst_m.group(1).replace(",", "")) * 100) if gst_m else 0
    account_code = "6900"
    low = text.lower()
    for r in list_bank_rules(conn):
        if r["match_text"].lower() in low:
            account_code = r["account_code"]
            break
    else:
        if any(k in low for k in ("rent", "power", "electric", "water", "energy", "utility")):
            account_code = "6100"
        elif any(k in low for k in ("software", "cloud", "aws", "google", "openai", "adobe", "xero", "hosting")):
            account_code = "6200"
        elif any(k in low for k in ("supply", "equipment", "hardware", "officeworks", "bunnings")):
            account_code = "6300"
    return {
        "supplier_name": supplier,
        "bill_number": bill_number,
        "issue_date": issue_date,
        "due_date": (date.fromisoformat(issue_date) + timedelta(days=14)).isoformat(),
        "amount_cents": total_cents,
        "tax_cents": tax_cents,
        "account_code": account_code,
    }


# ---------- Quotes & Estimates -> 1-Click Convert to Invoice ----------
def list_quotes(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT q.*, u.first_name, u.last_name, u.email "
        "FROM business_quotes q JOIN users u ON u.id=q.family_id ORDER BY q.id DESC LIMIT 60"
    ).fetchall()
    return [dict(r) for r in rows]


def create_quote(conn, payload: dict, actor_id: int) -> dict:
    fid = int(payload.get("family_id") or 0)
    if not conn.execute("SELECT 1 FROM users WHERE id=?", (fid,)).fetchone():
        raise PortalError(404, "Client not found.")
    title = (payload.get("title") or "").strip()[:140]
    amt = int(payload.get("amount_cents") or 0)
    if not title or amt <= 0:
        raise PortalError(400, "Quote title and positive amount are required.")
    cnt = conn.execute("SELECT COUNT(*) AS n FROM business_quotes").fetchone()["n"] + 1
    qnum = f"QUO-{cnt:04d}"
    while conn.execute("SELECT 1 FROM business_quotes WHERE quote_number=?", (qnum,)).fetchone():
        cnt += 1
        qnum = f"QUO-{cnt:04d}"
    valid = (payload.get("valid_until") or (date.today() + timedelta(days=30)).isoformat()).strip()
    qid = conn.execute(
        "INSERT INTO business_quotes(quote_number, family_id, title, description, amount_cents, valid_until, status, created_by, created_at) "
        "VALUES(?,?,?,?,?,?,'sent',?,?)",
        (qnum, fid, title, (payload.get("description") or "").strip()[:500], amt, valid, actor_id, now_iso()),
    ).lastrowid
    audit(conn, actor_id, "quote_create", "business_quote", qid, f"{qnum} {amt}c")
    return next(q for q in list_quotes(conn) if q["id"] == qid)


def convert_quote_to_invoice(conn, quote_id: int, *, today_d: date, tax_cfg: dict, seller: dict, actor_id: int) -> dict:
    q = conn.execute("SELECT * FROM business_quotes WHERE id=?", (quote_id,)).fetchone()
    if not q:
        raise PortalError(404, "Quote not found.")
    if q["status"] == "converted" and q["invoice_id"]:
        return {"quote_id": quote_id, "invoice_id": q["invoice_id"], "already_converted": True}
    tax_on = bool(tax_cfg.get("tax_registered") and int(tax_cfg.get("tax_rate_bp") or 0) > 0)
    inv = invoicing.create_invoice(
        conn,
        family_id=int(q["family_id"]),
        lines=[{"description": f"{q['title']}" + (f" — {q['description']}" if q["description"] else ""), "quantity": 1, "unit_cents": int(q["amount_cents"]), "taxable": tax_on}],
        notes=f"Converted from {q['quote_number']}",
        kind="invoice",
        booking_id=None,
        actor_id=actor_id,
        cfg=tax_cfg,
    )
    approved = invoicing.approve(conn, inv["id"], actor_id=actor_id, cfg=tax_cfg, seller=seller, today=today_d)
    conn.execute("UPDATE business_quotes SET status='converted', invoice_id=? WHERE id=?", (inv["id"], quote_id))
    audit(conn, actor_id, "quote_convert", "business_quote", quote_id, f"inv={approved['number']}")
    return {"quote_id": quote_id, "invoice_id": inv["id"], "invoice_number": approved["number"]}


# ---------- Multi-Location / Multi-Entity Switcher ----------
def ensure_default_entity(conn, *, default_name: str, tax_number: str, currency: str) -> None:
    if conn.execute("SELECT COUNT(*) AS n FROM business_entities WHERE active=1").fetchone()["n"] > 0:
        return
    conn.execute(
        "INSERT INTO business_entities(name, tax_number, location, currency, is_default, active, created_at) "
        "VALUES(?, ?, 'Headquarters', ?, 1, 1, ?)",
        (default_name or "Main Business", tax_number or "", currency or "AUD", now_iso()),
    )


def list_entities(conn, *, default_name: str = "Main Business", tax_number: str = "", currency: str = "AUD") -> list[dict]:
    ensure_default_entity(conn, default_name=default_name, tax_number=tax_number, currency=currency)
    rows = conn.execute("SELECT * FROM business_entities WHERE active=1 ORDER BY is_default DESC, id ASC").fetchall()
    return [dict(r) for r in rows]


def create_entity(conn, payload: dict, actor_id: int) -> dict:
    name = (payload.get("name") or "").strip()[:120]
    if not name:
        raise PortalError(400, "Branch or entity name is required.")
    eid = conn.execute(
        "INSERT INTO business_entities(name, tax_number, location, currency, is_default, active, created_at) "
        "VALUES(?,?,?,?,0,1,?)",
        (
            name,
            (payload.get("tax_number") or "").strip()[:40],
            (payload.get("location") or "").strip()[:80],
            (payload.get("currency") or "AUD").strip().upper()[:3],
            now_iso(),
        ),
    ).lastrowid
    audit(conn, actor_id, "entity_create", "business_entity", eid, name)
    return dict(conn.execute("SELECT * FROM business_entities WHERE id=?", (eid,)).fetchone())


def set_active_entity(conn, entity_id: int, actor_id: int) -> dict:
    row = conn.execute("SELECT * FROM business_entities WHERE id=? AND active=1", (entity_id,)).fetchone()
    if not row:
        raise PortalError(404, "Entity not found.")
    conn.execute("UPDATE business_entities SET is_default=0")
    conn.execute("UPDATE business_entities SET is_default=1 WHERE id=?", (entity_id,))
    audit(conn, actor_id, "entity_switch", "business_entity", entity_id, row["name"])
    return dict(conn.execute("SELECT * FROM business_entities WHERE id=?", (entity_id,)).fetchone())


# ---------- Direct Bank Batch Payment File (Australian Standard ABA 120-char) ----------
def generate_aba_batch(conn, *, brand: dict, today_d: date) -> str:
    bank = treasury.get_bank_account(conn)
    sender_name = ((bank["account_holder"] if bank else "") or brand.get("business_name") or "BUSINESS")[:26].upper()
    sender_bsb = ((bank["routing_code"] if bank else "") or "000-000")[:7].ljust(7)
    sender_acct = ((bank["account_number"] if bank else "") or "000000000")[:9].rjust(9)
    proc_date = today_d.strftime("%d%m%y")
    header = (
        "0" + (" " * 17) + "01" + "CBA" + (" " * 7)
        + sender_name.ljust(26) + "000000" + "BATCH PAY   " + proc_date + (" " * 40)
    )[:120]
    bills = conn.execute("SELECT * FROM supplier_bills WHERE status='unpaid' ORDER BY due_date ASC, id ASC").fetchall()
    lines = [header]
    total_cents = 0
    for b in bills:
        amt = int(b["amount_cents"] or 0)
        total_cents += amt
        recip = str(b["supplier_name"] or "SUPPLIER")[:32].upper().ljust(32)
        ref = str(b["bill_number"] or f"BILL-{b['id']}")[:18].upper().ljust(18)
        detail = (
            "1" + "000-000" + "000000000" + " " + "50"
            + f"{amt:010d}" + recip + ref + sender_bsb + sender_acct
            + sender_name[:16].ljust(16) + "00000000"
        )[:120]
        lines.append(detail)
    trailer = (
        "7" + "999-999" + (" " * 12) + f"{total_cents:010d}" + f"{total_cents:010d}"
        + f"{0:010d}" + (" " * 24) + f"{len(bills):06d}" + (" " * 40)
    )[:120]
    lines.append(trailer)
    return "\r\n".join(lines) + "\r\n"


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



# ---------- Accounting Lock Date, Fixed Assets, Purchase Orders, Automation Centre ----------

def get_lock_date(conn) -> str:
    row = conn.execute("SELECT value FROM portal_settings WHERE key='accounting_lock_date'").fetchone()
    return (row["value"] or "").strip() if row else ""


def set_lock_date(conn, lock_date: str, actor_id: int) -> dict:
    clean = (lock_date or "").strip()
    conn.execute(
        "INSERT INTO portal_settings(key, value) VALUES('accounting_lock_date', ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (clean,),
    )
    audit(conn, actor_id, "accounting_lock_date", "settings", 0, clean or "unlocked")
    return {"lock_date": clean}


def enforce_lock_date(conn, entry_date: str) -> None:
    ld = get_lock_date(conn)
    if ld and entry_date and entry_date <= ld:
        raise PortalError(
            400,
            f"Accounting period is locked on or before {ld}. Change the lock date in Accounting Controls to post entries dated {entry_date}.",
        )


def list_fixed_assets(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM fixed_assets ORDER BY purchase_date DESC, id DESC").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        depreciable = max(0, int(d["cost_cents"]) - int(d["salvage_cents"]))
        monthly = depreciable // max(1, int(d["useful_life_months"]))
        nbv = max(int(d["salvage_cents"]), int(d["cost_cents"]) - int(d["accumulated_depreciation_cents"]))
        d["monthly_depreciation_cents"] = monthly
        d["net_book_value_cents"] = nbv
        out.append(d)
    return out


def create_fixed_asset(conn, data: dict, actor_id: int) -> dict:
    enforce_lock_date(conn, data["purchase_date"])
    cnt = int(conn.execute("SELECT COUNT(*) AS c FROM fixed_assets").fetchone()["c"] or 0)
    code = (data.get("asset_code") or f"FA-{cnt + 1:04d}").upper()
    if int(data.get("salvage_cents") or 0) > int(data["cost_cents"]):
        raise PortalError(400, "Salvage value cannot exceed asset cost.")
    cur = conn.execute(
        "INSERT INTO fixed_assets(asset_code, name, category, purchase_date, cost_cents, salvage_cents, useful_life_months, created_by, created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (
            code,
            data["name"],
            data.get("category") or "Equipment",
            data["purchase_date"],
            int(data["cost_cents"]),
            int(data.get("salvage_cents") or 0),
            int(data.get("useful_life_months") or 36),
            actor_id,
            now_iso(),
        ),
    )
    aid = cur.lastrowid
    audit(conn, actor_id, "fixed_asset_create", "fixed_asset", aid, f"{code} {data['name']}")
    return next(a for a in list_fixed_assets(conn) if a["id"] == aid)


def post_asset_depreciation(conn, asset_id: int, today_d: date, actor_id: int) -> dict:
    enforce_lock_date(conn, today_d.isoformat())
    row = conn.execute("SELECT * FROM fixed_assets WHERE id=?", (asset_id,)).fetchone()
    if not row:
        raise PortalError(404, "Fixed asset not found.")
    a = dict(row)
    depreciable = max(0, int(a["cost_cents"]) - int(a["salvage_cents"]))
    remaining = max(0, depreciable - int(a["accumulated_depreciation_cents"]))
    if remaining <= 0:
        raise PortalError(400, "Asset is already fully depreciated.")
    monthly = max(1, depreciable // max(1, int(a["useful_life_months"])))
    dep_amt = min(monthly, remaining)
    new_accum = int(a["accumulated_depreciation_cents"]) + dep_amt
    new_status = "fully_depreciated" if new_accum >= depreciable else "active"
    # Post balanced double-entry journal
    jcur = conn.execute(
        "INSERT INTO journal_entries(entry_date, reference, memo, created_by, created_at) VALUES(?,?,?,?,?)",
        (today_d.isoformat(), f"DEP-{a['asset_code']}", f"Monthly straight-line depreciation: {a['name']}", actor_id, now_iso()),
    )
    jid = jcur.lastrowid
    conn.execute(
        "INSERT INTO journal_lines(entry_id, account_code, debit_cents, credit_cents, description) VALUES(?,?,?,?,?)",
        (jid, "6600", dep_amt, 0, f"Depreciation Expense ({a['asset_code']})"),
    )
    conn.execute(
        "INSERT INTO journal_lines(entry_id, account_code, debit_cents, credit_cents, description) VALUES(?,?,?,?,?)",
        (jid, "1590", 0, dep_amt, f"Accumulated Depreciation ({a['asset_code']})"),
    )
    conn.execute(
        "UPDATE fixed_assets SET accumulated_depreciation_cents=?, last_depreciated_on=?, status=? WHERE id=?",
        (new_accum, today_d.isoformat(), new_status, asset_id),
    )
    audit(conn, actor_id, "fixed_asset_depreciate", "fixed_asset", asset_id, f"{dep_amt}c journal#{jid}")
    return {"asset": next(x for x in list_fixed_assets(conn) if x["id"] == asset_id), "journal_id": jid, "depreciated_cents": dep_amt}


def list_purchase_orders(conn) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM purchase_orders ORDER BY issue_date DESC, id DESC").fetchall()]


def create_purchase_order(conn, data: dict, actor_id: int) -> dict:
    cnt = int(conn.execute("SELECT COUNT(*) AS c FROM purchase_orders").fetchone()["c"] or 0)
    po_num = (data.get("po_number") or f"PO-{cnt + 1:04d}").upper()
    cur = conn.execute(
        "INSERT INTO purchase_orders(po_number, supplier, issue_date, expected_date, amount_cents, notes, status, created_by, created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (
            po_num,
            data["supplier"],
            data["issue_date"],
            data.get("expected_date") or "",
            int(data["amount_cents"]),
            data.get("notes") or "",
            "sent",
            actor_id,
            now_iso(),
        ),
    )
    pid = cur.lastrowid
    audit(conn, actor_id, "purchase_order_create", "purchase_order", pid, f"{po_num} {data['supplier']}")
    return dict(conn.execute("SELECT * FROM purchase_orders WHERE id=?", (pid,)).fetchone())


def convert_po_to_bill(conn, po_id: int, today_d: date, actor_id: int) -> dict:
    enforce_lock_date(conn, today_d.isoformat())
    row = conn.execute("SELECT * FROM purchase_orders WHERE id=?", (po_id,)).fetchone()
    if not row:
        raise PortalError(404, "Purchase order not found.")
    po = dict(row)
    if po["status"] == "billed" and po["bill_id"]:
        raise PortalError(400, "Purchase order has already been converted to a supplier bill.")
    due_d = po["expected_date"] or (today_d + timedelta(days=14)).isoformat()
    bcur = conn.execute(
        "INSERT INTO supplier_bills(supplier_name, bill_number, account_code, issue_date, due_date, amount_cents, status, note, created_by, created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            po["supplier"],
            f"BILL-{po['po_number']}",
            "6900",
            today_d.isoformat(),
            due_d,
            int(po["amount_cents"]),
            "unpaid",
            po["notes"] or f"Converted from {po['po_number']}",
            actor_id,
            now_iso(),
        ),
    )
    bid = bcur.lastrowid
    conn.execute("UPDATE purchase_orders SET status='billed', bill_id=? WHERE id=?", (bid, po_id))
    audit(conn, actor_id, "po_convert_to_bill", "purchase_order", po_id, f"bill#{bid}")
    return {"purchase_order": dict(conn.execute("SELECT * FROM purchase_orders WHERE id=?", (po_id,)).fetchone()), "bill_id": bid}


DEFAULT_AUTOMATIONS = [
    ("overdue_invoice_scan", "Overdue Invoice Watchdog", "Scans open receivables past due date and flags accounts ready for reminders.", "daily", "flag_overdue"),
    ("low_stock_alert", "Low-Stock Inventory Alert", "Detects inventory SKUs at or below reorder threshold.", "daily", "flag_low_stock"),
    ("recurring_invoice_check", "Recurring Billing Check", "Checks active recurring invoice templates due for generation.", "weekly", "check_recurring"),
    ("tax_vault_check", "Auto Tax Vault Calculation", "Calculates recommended tax reserve based on collected revenue & configured rate.", "weekly", "calc_tax_vault"),
]


def ensure_default_automations(conn) -> None:
    ts = now_iso()
    for key, title, desc, trig, act in DEFAULT_AUTOMATIONS:
        conn.execute(
            "INSERT INTO automation_rules(rule_key, title, description, trigger_type, action_type, enabled, updated_at) "
            "VALUES(?,?,?,?,?,1,?) ON CONFLICT(rule_key) DO NOTHING",
            (key, title, desc, trig, act, ts),
        )


def list_automations(conn) -> list[dict]:
    ensure_default_automations(conn)
    return [dict(r) for r in conn.execute("SELECT * FROM automation_rules ORDER BY id ASC").fetchall()]


def toggle_automation(conn, rule_id: int, enabled: bool, actor_id: int) -> dict:
    ensure_default_automations(conn)
    row = conn.execute("SELECT * FROM automation_rules WHERE id=?", (rule_id,)).fetchone()
    if not row:
        raise PortalError(404, "Automation rule not found.")
    conn.execute("UPDATE automation_rules SET enabled=?, updated_at=? WHERE id=?", (1 if enabled else 0, now_iso(), rule_id))
    audit(conn, actor_id, "automation_toggle", "automation_rule", rule_id, "on" if enabled else "off")
    return dict(conn.execute("SELECT * FROM automation_rules WHERE id=?", (rule_id,)).fetchone())


def run_automation_now(conn, rule_id: int, today_d: date, actor_id: int) -> dict:
    import time

    ensure_default_automations(conn)
    row = conn.execute("SELECT * FROM automation_rules WHERE id=?", (rule_id,)).fetchone()
    if not row:
        raise PortalError(404, "Automation rule not found.")
    r = dict(row)
    key = r["rule_key"]
    t0 = time.perf_counter()
    if key == "overdue_invoice_scan":
        open_invs = conn.execute(
            """SELECT i.amount_cents, i.due_date,
                      COALESCE((SELECT SUM(CASE WHEN p.kind='refund' THEN -p.amount_cents ELSE p.amount_cents END)
                                FROM payments p WHERE p.invoice_id=i.id AND p.voided_at IS NULL), 0) AS paid_cents
               FROM invoices i WHERE i.voided_at IS NULL AND i.status IN ('issued','approved')"""
        ).fetchall()
        cnt = sum(
            1 for x in open_invs
            if int(x["amount_cents"] or 0) > int(x["paid_cents"] or 0) and (x["due_date"] or "") < today_d.isoformat()
        )
        summary = f"Found {cnt} overdue invoice(s) as of {today_d.isoformat()}."
    elif key == "low_stock_alert":
        cnt = int(conn.execute(
            "SELECT COUNT(*) AS c FROM inventory_items WHERE active=1 AND qty_on_hand <= reorder_level"
        ).fetchone()["c"] or 0)
        summary = f"Found {cnt} inventory item(s) at or below reorder level."
    elif key == "recurring_invoice_check":
        cnt = int(conn.execute("SELECT COUNT(*) AS c FROM recurring_invoices WHERE active=1").fetchone()["c"] or 0)
        summary = f"Checked {cnt} active recurring invoice schedule(s)."
    else:
        rev = int(conn.execute(
            "SELECT COALESCE(SUM(CASE WHEN p.kind='refund' THEN -p.amount_cents ELSE p.amount_cents END), 0) AS s "
            "FROM payments p JOIN invoices i ON i.id=p.invoice_id WHERE p.voided_at IS NULL AND i.voided_at IS NULL"
        ).fetchone()["s"] or 0)
        summary = f"Reviewed ${rev/100:,.2f} in collected revenue for tax vault allocation."
    elapsed_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))
    ts = now_iso()
    conn.execute(
        "UPDATE automation_rules SET last_run_at=?, run_count=run_count+1, updated_at=? WHERE id=?",
        (ts, ts, rule_id),
    )
    conn.execute(
        "INSERT INTO automation_runs(rule_id, rule_key, status, summary, duration_ms, executed_by, executed_at) "
        "VALUES(?,?,?,?,?,?,?)",
        (rule_id, key, "ok", summary, elapsed_ms, actor_id, ts),
    )
    audit(conn, actor_id, "automation_run", "automation_rule", rule_id, f"{summary} ({elapsed_ms}ms)")
    return {
        "rule": dict(conn.execute("SELECT * FROM automation_rules WHERE id=?", (rule_id,)).fetchone()),
        "summary": summary,
        "duration_ms": elapsed_ms,
    }


def list_automation_runs(conn, limit: int = 25) -> list[dict]:
    rows = conn.execute(
        "SELECT ar.*, r.title AS rule_title FROM automation_runs ar "
        "JOIN automation_rules r ON r.id = ar.rule_id "
        "ORDER BY ar.id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def convert_booking_to_invoice(conn, *, booking_id: int, amount_cents: int, today_d: date, actor_id: int) -> dict:
    """Connected workflow: convert a confirmed/attended booking directly into a draft invoice (duplicate-safe)."""
    enforce_lock_date(conn, today_d.isoformat())
    b = conn.execute(
        """SELECT b.id, b.family_id, b.occurrence_date, b.status, b.deposit_cents, c.title AS class_title
           FROM bookings b LEFT JOIN classes c ON c.id = b.class_id WHERE b.id = ?""",
        (booking_id,),
    ).fetchone()
    if not b:
        raise PortalError(404, "Booking not found.")
    if not b["family_id"]:
        raise PortalError(400, "Guest bookings without a linked client account cannot be invoiced directly.")
    marker = f"[Booking #{booking_id}]"
    existing = conn.execute(
        "SELECT id FROM invoices WHERE family_id = ? AND voided_at IS NULL AND description LIKE ?",
        (b["family_id"], f"%{marker}%"),
    ).fetchone()
    if existing:
        raise PortalError(409, f"Booking #{booking_id} has already been converted to Invoice #{existing['id']}.")
    final_amt = int(amount_cents) if amount_cents > 0 else max(1000, int(b["deposit_cents"] or 0))
    desc = f"{b['class_title'] or 'Appointment'} ({b['occurrence_date']}) {marker}"
    ts = now_iso()
    cur = conn.execute(
        "INSERT INTO invoices(family_id, description, amount_cents, status, created_by, created_at) "
        "VALUES(?,?,?,'draft',?,?)",
        (b["family_id"], desc, final_amt, actor_id, ts),
    )
    inv_id = cur.lastrowid
    audit(conn, actor_id, "booking_to_invoice", "booking", booking_id, f"invoice#{inv_id} {final_amt}c")
    return {"booking_id": booking_id, "invoice_id": inv_id, "amount_cents": final_amt, "description": desc, "status": "draft"}



# ---------- V10: Year-End Closing Wizard, Accountant Read-Only Access, Loyalty & Digital Signatures ----------

def year_end_close(conn, *, close_date: str, fy_label: str, actor_id: int) -> dict:
    """Close a financial year: compute net profit up to close_date, post a balanced
    retained-earnings closing journal, and lock the accounting period through close_date."""
    try:
        date.fromisoformat(close_date)
    except ValueError as exc:
        raise PortalError(400, "Invalid closing date.") from exc
    # Take a transaction-level write lock before checking the last completed close.
    conn.execute("INSERT INTO portal_settings(key, value) VALUES('last_year_end_close', '') "
                 "ON CONFLICT(key) DO NOTHING")
    marker = conn.execute("UPDATE portal_settings SET value=value WHERE key='last_year_end_close' "
                          "RETURNING value").fetchone()["value"]
    if not marker:
        # Older releases logged even zero-value closes. The date precedes the net amount.
        history = conn.execute("SELECT detail FROM audit_log WHERE action='year_end_close' ORDER BY id DESC LIMIT 1").fetchone()
        if history:
            marker = history["detail"].rsplit(" net=", 1)[0].rsplit(" ", 1)[-1]
            try:
                date.fromisoformat(marker)
            except ValueError as exc:
                raise PortalError(409, "Review the previous closing date before closing another period.") from exc
    prev_lock = max(get_lock_date(conn), marker)
    if prev_lock and close_date <= prev_lock:
        raise PortalError(400, f"Period is already closed or locked through {prev_lock}.")
    rev = int(conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN p.kind='refund' THEN -p.amount_cents ELSE p.amount_cents END), 0) AS s "
        "FROM payments p JOIN invoices i ON i.id=p.invoice_id "
        "WHERE p.voided_at IS NULL AND i.voided_at IS NULL AND p.received_on > ? AND p.received_on <= ?",
        (marker, close_date),
    ).fetchone()["s"] or 0)
    exp = int(conn.execute(
        "SELECT COALESCE(SUM(amount_cents), 0) AS s FROM expenses WHERE voided_at IS NULL AND spent_on > ? AND spent_on <= ?",
        (marker, close_date),
    ).fetchone()["s"] or 0)
    conn.execute("UPDATE portal_settings SET value=? WHERE key='last_year_end_close'", (close_date,))
    net_profit = rev - exp
    jid = None
    if net_profit != 0:
        amt = abs(net_profit)
        jcur = conn.execute(
            "INSERT INTO journal_entries(entry_date, reference, memo, created_by, created_at) VALUES(?,?,?,?,?)",
            (close_date, f"YE-{close_date[:4]}", f"Financial Year-End Closing ({fy_label or close_date})", actor_id, now_iso()),
        )
        jid = jcur.lastrowid
        if net_profit > 0:
            conn.execute(
                "INSERT INTO journal_lines(entry_id, account_code, debit_cents, credit_cents, description) VALUES(?,?,?,?,?)",
                (jid, "3900", amt, 0, f"Close Net Profit ({fy_label})"),
            )
            conn.execute(
                "INSERT INTO journal_lines(entry_id, account_code, debit_cents, credit_cents, description) VALUES(?,?,?,?,?)",
                (jid, "3100", 0, amt, f"Transfer to Retained Earnings ({fy_label})"),
            )
        else:
            conn.execute(
                "INSERT INTO journal_lines(entry_id, account_code, debit_cents, credit_cents, description) VALUES(?,?,?,?,?)",
                (jid, "3100", amt, 0, f"Transfer Net Loss to Retained Earnings ({fy_label})"),
            )
            conn.execute(
                "INSERT INTO journal_lines(entry_id, account_code, debit_cents, credit_cents, description) VALUES(?,?,?,?,?)",
                (jid, "3900", 0, amt, f"Close Net Loss ({fy_label})"),
            )
    set_lock_date(conn, close_date, actor_id)
    audit(conn, actor_id, "year_end_close", "accounting", jid or 0, f"{fy_label} {close_date} net={net_profit}c")
    return {
        "close_date": close_date,
        "fy_label": fy_label,
        "revenue_cents": rev,
        "expenses_cents": exp,
        "net_profit_cents": net_profit,
        "journal_id": jid,
        "lock_date": close_date,
    }


def list_accountant_access(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT id, accountant_name, firm_name, email, token_prefix, status, expires_at, last_accessed_at, created_at "
        "FROM accountant_access ORDER BY id DESC"
    ).fetchall()
    return [dict(r) for r in rows]


def grant_accountant_access(conn, data: dict, actor_id: int) -> dict:
    import hashlib
    import secrets

    raw_token = "acct_" + secrets.token_urlsafe(24)
    thash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    prefix = raw_token[:12] + "…"
    days = max(1, min(365, int(data.get("expires_days") or 30)))
    exp_d = (date.today() + timedelta(days=days)).isoformat()
    cur = conn.execute(
        "INSERT INTO accountant_access(accountant_name, firm_name, email, token_hash, token_prefix, status, expires_at, created_by, created_at) "
        "VALUES(?,?,?,?,?,'active',?,?,?)",
        (
            data["accountant_name"],
            data.get("firm_name") or "",
            data["email"],
            thash,
            prefix,
            exp_d,
            actor_id,
            now_iso(),
        ),
    )
    aid = cur.lastrowid
    audit(conn, actor_id, "accountant_grant", "accountant_access", aid, f"{data['email']} exp={exp_d}")
    rec = dict(conn.execute(
        "SELECT id, accountant_name, firm_name, email, token_prefix, status, expires_at, last_accessed_at, created_at "
        "FROM accountant_access WHERE id=?",
        (aid,),
    ).fetchone())
    rec["access_token"] = raw_token
    return rec


def revoke_accountant_access(conn, access_id: int, actor_id: int) -> dict:
    row = conn.execute("SELECT id FROM accountant_access WHERE id=?", (access_id,)).fetchone()
    if not row:
        raise PortalError(404, "Accountant access record not found.")
    conn.execute("UPDATE accountant_access SET status='revoked' WHERE id=?", (access_id,))
    audit(conn, actor_id, "accountant_revoke", "accountant_access", access_id, "revoked")
    return {"id": access_id, "status": "revoked"}


def verify_accountant_token(conn, raw_token: str) -> dict:
    import hashlib

    if not raw_token:
        raise PortalError(401, "Accountant access token required.")
    thash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    row = conn.execute(
        "SELECT * FROM accountant_access WHERE token_hash=? AND status='active'",
        (thash,),
    ).fetchone()
    if not row:
        raise PortalError(403, "Invalid or revoked accountant access token.")
    rec = dict(row)
    if rec["expires_at"] < date.today().isoformat():
        raise PortalError(403, "Accountant access token has expired.")
    conn.execute("UPDATE accountant_access SET last_accessed_at=? WHERE id=?", (now_iso(), rec["id"]))
    return rec


def list_loyalty(conn) -> dict:
    balances = [
        dict(r)
        for r in conn.execute(
            """SELECT u.id AS family_id,
                      TRIM(COALESCE(u.first_name,'') || ' ' || COALESCE(u.last_name,'')) AS client_name,
                      u.email,
                      COALESCE(SUM(l.points_delta), 0) AS points_balance,
                      COUNT(l.id) AS tx_count
               FROM users u
               LEFT JOIN loyalty_ledger l ON l.family_id = u.id
               WHERE u.role = 'family'
               GROUP BY u.id
               ORDER BY points_balance DESC, u.first_name ASC"""
        ).fetchall()
    ]
    recent = [
        dict(r)
        for r in conn.execute(
            """SELECT l.*, TRIM(COALESCE(u.first_name,'') || ' ' || COALESCE(u.last_name,'')) AS client_name
               FROM loyalty_ledger l
               JOIN users u ON u.id = l.family_id
               ORDER BY l.id DESC LIMIT 25"""
        ).fetchall()
    ]
    return {"balances": balances, "recent": recent}


def record_loyalty_points(conn, *, family_id: int, points_delta: int, reason: str, actor_id: int) -> dict:
    if points_delta == 0:
        raise PortalError(400, "Points delta must be non-zero.")
    u = conn.execute("SELECT id FROM users WHERE id=? AND role='family'", (family_id,)).fetchone()
    if not u:
        raise PortalError(404, "Client not found.")
    cur_bal = int(conn.execute(
        "SELECT COALESCE(SUM(points_delta), 0) AS b FROM loyalty_ledger WHERE family_id=?",
        (family_id,),
    ).fetchone()["b"] or 0)
    if cur_bal + points_delta < 0:
        raise PortalError(400, f"Insufficient points balance ({cur_bal} pts available).")
    cur = conn.execute(
        "INSERT INTO loyalty_ledger(family_id, points_delta, reason, created_by, created_at) VALUES(?,?,?,?,?)",
        (family_id, int(points_delta), (reason or "").strip()[:200], actor_id, now_iso()),
    )
    audit(conn, actor_id, "loyalty_points", "user", family_id, f"{points_delta:+d} pts: {reason}")
    return {"id": cur.lastrowid, "family_id": family_id, "points_delta": points_delta, "new_balance": cur_bal + points_delta}


def sign_quote(conn, *, quote_id: int, signer_name: str, signature_data: str, actor_id: int) -> dict:
    q = conn.execute("SELECT id, status FROM business_quotes WHERE id=?", (quote_id,)).fetchone()
    if not q:
        raise PortalError(404, "Quote not found.")
    if not signature_data.startswith("data:image/png;base64,") or len(signature_data) > 250_000:
        raise PortalError(400, "Invalid PNG signature payload.")
    ts = now_iso()
    conn.execute(
        "INSERT INTO quote_signatures(quote_id, signer_name, signature_data, signed_at, created_by) VALUES(?,?,?,?,?) "
        "ON CONFLICT(quote_id) DO UPDATE SET signer_name=excluded.signer_name, signature_data=excluded.signature_data, signed_at=excluded.signed_at",
        (quote_id, signer_name.strip()[:120], signature_data, ts, actor_id),
    )
    conn.execute("UPDATE business_quotes SET status='accepted' WHERE id=? AND status IN ('draft','sent')", (quote_id,))
    audit(conn, actor_id, "quote_sign", "business_quote", quote_id, signer_name.strip()[:120])
    return {"quote_id": quote_id, "signer_name": signer_name.strip()[:120], "signed_at": ts, "status": "accepted"}
