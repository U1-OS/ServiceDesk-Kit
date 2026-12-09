"""Money tools Xero and Square users rely on that the kit lacked: automatic payment reminders on a schedule,
customer statements, expenses with receipt photos, bank statement import and reconciliation, and a GST/BAS summary
with profit and loss. `register()` adds the routes to the app built in `app.main`.
"""
from __future__ import annotations

import csv
import io
import json
from datetime import date, timedelta

from fastapi import Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from .. import documents, invoicing
from .. import mailer as mailer_service
from ..brandkit import images, storage
from ..brandkit import read_body
from ..db import audit
from ..errors import PortalError
from ..i18n import t
from ..security import now_iso
from . import accounting, bank, copilot, expenses, idempotency, reconciliation, reminders, safety, schema, staffing, statements, taxsummary, treasury, universal_config

DAY = r"^\d{4}-\d{2}-\d{2}$"
OPT_DAY = r"^(\d{4}-\d{2}-\d{2})?$"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CopilotAskIn(Strict):
    question: str = Field(min_length=1, max_length=600)


class FixedAssetIn(Strict):
    name: str = Field(min_length=1, max_length=140)
    asset_code: str = Field(default="", max_length=40)
    category: str = Field(default="Equipment", max_length=60)
    purchase_date: str = Field(pattern=DAY)
    cost_cents: int = Field(gt=0, le=1_000_000_000)
    salvage_cents: int = Field(default=0, ge=0, le=1_000_000_000)
    useful_life_months: int = Field(default=36, ge=1, le=600)


class PurchaseOrderIn(Strict):
    supplier: str = Field(min_length=1, max_length=140)
    po_number: str = Field(default="", max_length=40)
    issue_date: str = Field(pattern=DAY)
    expected_date: str = Field(default="", pattern=OPT_DAY)
    amount_cents: int = Field(gt=0, le=1_000_000_000)
    notes: str = Field(default="", max_length=400)


class LockDateIn(Strict):
    lock_date: str = Field(default="", pattern=OPT_DAY)


class AutomationToggleIn(Strict):
    enabled: bool


class YearEndCloseIn(Strict):
    close_date: str = Field(pattern=DAY)
    fy_label: str = Field(default="FY 2025-26", max_length=40)


class AccountantAccessIn(Strict):
    accountant_name: str = Field(min_length=1, max_length=120)
    firm_name: str = Field(default="", max_length=120)
    email: str = Field(min_length=3, max_length=160)
    expires_days: int = Field(default=30, ge=1, le=365)


class LoyaltyAwardIn(Strict):
    family_id: int = Field(gt=0)
    points_delta: int = Field(ge=-100000, le=100000)
    reason: str = Field(default="", max_length=200)


class QuoteSignIn(Strict):
    signer_name: str = Field(min_length=1, max_length=120)
    signature_data: str = Field(min_length=20, max_length=250_000)


class BookingInvoiceIn(Strict):
    amount_cents: int = Field(default=0, ge=0, le=1_000_000_000)


class StageIn(Strict):
    days: int = Field(ge=-30, le=180)
    note: str = Field(default="", max_length=400)


class ScheduleIn(Strict):
    enabled: bool
    stages: list[StageIn] = Field(min_length=1, max_length=5)


class StatementSendIn(Strict):
    type: str = Field(default="outstanding", pattern=r"^(outstanding|activity)$")
    start: str = Field(default="", pattern=OPT_DAY)
    end: str = Field(default="", pattern=OPT_DAY)


class ExpenseIn(Strict):
    spent_on: str = Field(pattern=DAY)
    supplier: str = Field(min_length=1, max_length=120)
    category: str = Field(max_length=20)
    description: str = Field(default="", max_length=300)
    amount_cents: int = Field(gt=0, le=100_000_000)
    includes_tax: bool = True
    tax_cents: int | None = Field(default=None, ge=0, le=100_000_000)
    method: str = Field(default="card", max_length=10)


class MatchIn(Strict):
    kind: str = Field(pattern=r"^(payment|invoice|expense)$")
    id: int


class LineExpenseIn(Strict):
    category: str = Field(max_length=20)
    supplier: str = Field(default="", max_length=120)
    includes_tax: bool = True


class OwnerTxIn(Strict):
    occurred_on: str = Field(pattern=DAY)
    kind: str = Field(pattern=r"^(deposit|withdrawal|tax_reserve|transfer)$")
    amount_cents: int = Field(gt=0, le=500_000_000)
    account_name: str = Field(default="Business Operating", max_length=80)
    method: str = Field(default="bank", pattern=r"^(bank|payid|cash|card|stripe|apple_pay|google_pay|other)$")
    reference: str = Field(default="", max_length=120)
    note: str = Field(default="", max_length=400)


class OwnerBankIn(Strict):
    account_label: str = Field(default="Main Business Account", max_length=80)
    bank_name: str = Field(min_length=1, max_length=80)
    account_holder: str = Field(min_length=1, max_length=100)
    routing_code: str = Field(default="", max_length=40)
    account_number: str = Field(default="", max_length=40)
    iban_or_swift: str = Field(default="", max_length=48)
    opening_balance_cents: int = Field(default=0, ge=-500_000_000, le=500_000_000)


class OwnerPayoutIn(Strict):
    occurred_on: str = Field(pattern=DAY)
    payout_type: str = Field(pattern=r"^(staff_pay|invoice_pay|refund|supplier_bill)$")
    recipient_name: str = Field(default="", max_length=120)
    recipient_user_id: int | None = None
    invoice_id: int | None = None
    amount_cents: int = Field(gt=0, le=500_000_000)
    from_account: str = Field(default="", max_length=100)
    method: str = Field(default="bank", pattern=r"^(bank|payid|cash|card|stripe|apple_pay|google_pay|other)$")
    reference: str = Field(default="", max_length=120)
    note: str = Field(default="", max_length=400)


class SafetyReportIn(Strict):
    kind: str = Field(pattern=r"^(incident|first_aid)$")
    occurred_on: str = Field(pattern=DAY)
    occurred_time: str = Field(default="", max_length=16)
    location: str = Field(default="", max_length=160)
    severity: str = Field(default="low", pattern=r"^(low|medium|high|critical)$")
    person_name: str = Field(default="", max_length=120)
    person_role: str = Field(default="client", max_length=40)
    person_contact: str = Field(default="", max_length=160)
    emergency_contact: str = Field(default="", max_length=160)
    category: str = Field(default="", max_length=80)
    body_part: str = Field(default="", max_length=120)
    description: str = Field(min_length=1, max_length=2000)
    action_taken: str = Field(default="", max_length=2000)
    supplies_used: str = Field(default="", max_length=400)
    first_aider: str = Field(default="", max_length=120)
    witnesses: str = Field(default="", max_length=400)
    outcome: str = Field(default="resolved", max_length=60)
    notified_party: str = Field(default="", max_length=200)
    preventive_action: str = Field(default="", max_length=1000)


class SafetyStatusIn(Strict):
    status: str = Field(pattern=r"^(open|reviewed|closed)$")


class CatalogItemIn(Strict):
    name: str = Field(min_length=1, max_length=120)
    sku: str = Field(default="", max_length=40)
    description: str = Field(default="", max_length=300)
    unit_cents: int = Field(ge=0, le=100_000_000)
    taxable: bool = True


class WorkerCreateIn(Strict):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(default="", max_length=80)
    email: str = Field(min_length=3, max_length=160)
    phone: str = Field(default="", max_length=40)
    date_of_birth: str = Field(default="", pattern=OPT_DAY)
    job_title: str = Field(default="", max_length=80)
    emergency_contact: str = Field(default="", max_length=160)
    role: str = Field(default="staff", pattern=r"^(staff|manager)$")
    hourly_rate_cents: int = Field(default=0, ge=0, le=10_000_000)
    employee_code: str = Field(default="", max_length=32)
    start_date: str = Field(default="", pattern=OPT_DAY)
    password: str = Field(default="", max_length=128)


class WorkerUpdateIn(Strict):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(default="", max_length=80)
    email: str = Field(min_length=3, max_length=160)
    phone: str = Field(default="", max_length=40)
    date_of_birth: str = Field(default="", pattern=OPT_DAY)
    job_title: str = Field(default="", max_length=80)
    emergency_contact: str = Field(default="", max_length=160)
    hourly_rate_cents: int = Field(default=0, ge=0, le=10_000_000)
    employee_code: str = Field(default="", max_length=32)
    start_date: str = Field(default="", pattern=OPT_DAY)


class LeaveRequestIn(Strict):
    staff_id: int | None = None
    leave_type: str = Field(pattern=r"^(annual|sick|personal|unpaid)$")
    start_date: str = Field(pattern=DAY)
    end_date: str = Field(pattern=DAY)
    reason: str = Field(default="", max_length=400)


class LeaveDecisionIn(Strict):
    decision: str = Field(pattern=r"^(approved|declined)$")


class CoaIn(Strict):
    code: str = Field(min_length=1, max_length=16)
    name: str = Field(min_length=1, max_length=100)
    acct_type: str = Field(pattern=r"^(asset|liability|equity|revenue|expense)$")
    tax_default: str = Field(default="Taxable", max_length=32)


class BillIn(Strict):
    supplier_name: str = Field(min_length=1, max_length=120)
    bill_number: str = Field(default="", max_length=60)
    account_code: str = Field(default="6900", max_length=16)
    issue_date: str = Field(default="", pattern=OPT_DAY)
    due_date: str = Field(default="", pattern=OPT_DAY)
    amount_cents: int = Field(gt=0, le=500_000_000)
    tax_cents: int = Field(default=0, ge=0, le=500_000_000)
    note: str = Field(default="", max_length=400)
    approval_status: str = Field(default="approved", pattern=r"^(draft|pending_approval|approved)$")


class JournalReverseIn(Strict):
    reverse_date: str = Field(default="", pattern=OPT_DAY)
    reason: str = Field(default="", max_length=200)


class OpeningBalancesIn(Strict):
    as_of_date: str = Field(pattern=DAY)
    lines: list[JournalLineIn] = Field(min_length=2, max_length=40)


class RecurringBillIn(Strict):
    supplier_name: str = Field(min_length=1, max_length=120)
    account_code: str = Field(default="6900", max_length=16)
    amount_cents: int = Field(gt=0, le=500_000_000)
    tax_cents: int = Field(default=0, ge=0, le=500_000_000)
    cadence: str = Field(default="monthly", pattern=r"^(weekly|fortnightly|monthly|quarterly)$")
    next_run_date: str = Field(default="", pattern=OPT_DAY)
    note: str = Field(default="", max_length=400)


class ExceptionResolveIn(Strict):
    status: str = Field(default="resolved", pattern=r"^(open|in_review|resolved|dismissed)$")
    resolution_note: str = Field(default="", max_length=400)
    owner_id: int | None = None


class SplitSettlementIn(Strict):
    invoice_id: int = Field(gt=0)
    fee_cents: int = Field(ge=0, le=50_000_000)
    provider: str = Field(default="Stripe", max_length=40)


class StaffRateIn(Strict):
    effective_from: str = Field(pattern=DAY)
    hourly_rate_cents: int = Field(ge=0, le=10_000_000)
    super_rate_pct: float = Field(default=11.5, ge=0.0, le=30.0)
    note: str = Field(default="", max_length=200)


class BillPayIn(Strict):
    method: str = Field(default="bank", pattern=r"^(bank|payid|card|stripe|apple_pay|google_pay|cash|other)$")
    reference: str = Field(default="", max_length=120)


class RecurringIn(Strict):
    family_id: int
    description: str = Field(min_length=1, max_length=160)
    amount_cents: int = Field(gt=0, le=500_000_000)
    cadence: str = Field(default="monthly", pattern=r"^(weekly|fortnightly|monthly|quarterly)$")
    next_run_date: str = Field(default="", pattern=OPT_DAY)
    auto_issue: bool = True


class RecurringToggleIn(Strict):
    active: bool


class JournalLineIn(Strict):
    account_code: str = Field(min_length=1, max_length=16)
    debit_cents: int = Field(default=0, ge=0, le=500_000_000)
    credit_cents: int = Field(default=0, ge=0, le=500_000_000)
    description: str = Field(default="", max_length=160)


class JournalIn(Strict):
    entry_date: str = Field(default="", pattern=OPT_DAY)
    reference: str = Field(default="", max_length=60)
    memo: str = Field(min_length=1, max_length=240)
    lines: list[JournalLineIn] = Field(min_length=2, max_length=20)


class InventoryIn(Strict):
    sku: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=120)
    cost_cents: int = Field(default=0, ge=0, le=500_000_000)
    sell_cents: int = Field(default=0, ge=0, le=500_000_000)
    qty_on_hand: int = Field(default=0, ge=0, le=10_000_000)
    reorder_level: int = Field(default=5, ge=0, le=1_000_000)
    supplier_name: str = Field(default="", max_length=120)


class InventoryAdjustIn(Strict):
    delta: int = Field(ge=-100_000, le=100_000)


class ProjectIn(Strict):
    code: str = Field(min_length=1, max_length=24)
    name: str = Field(min_length=1, max_length=120)
    client_name: str = Field(default="", max_length=120)
    budget_cents: int = Field(default=0, ge=0, le=500_000_000)
    revenue_cents: int = Field(default=0, ge=0, le=500_000_000)
    cost_cents: int = Field(default=0, ge=0, le=500_000_000)


class BankRuleIn(Strict):
    match_text: str = Field(min_length=1, max_length=120)
    account_code: str = Field(default="6900", max_length=16)
    category: str = Field(default="general", max_length=40)
    tax_default: str = Field(default="Taxable", max_length=32)


class FeeSplitIn(Strict):
    provider: str = Field(default="Stripe", max_length=40)
    gross_cents: int = Field(gt=0, le=500_000_000)
    net_cents: int = Field(gt=0, le=500_000_000)
    entry_date: str = Field(default="", pattern=OPT_DAY)
    reference: str = Field(default="", max_length=60)


class BillScanIn(Strict):
    raw_text: str = Field(min_length=1, max_length=20_000)


class QuoteIn(Strict):
    family_id: int
    title: str = Field(min_length=1, max_length=140)
    description: str = Field(default="", max_length=500)
    amount_cents: int = Field(gt=0, le=500_000_000)
    valid_until: str = Field(default="", pattern=OPT_DAY)


class EntityIn(Strict):
    name: str = Field(min_length=1, max_length=120)
    tax_number: str = Field(default="", max_length=40)
    location: str = Field(default="", max_length=80)
    currency: str = Field(default="AUD", max_length=3)


class UniversalConfigIn(Strict):
    country: str = Field(default="", max_length=4)
    industry: str = Field(default="", max_length=32)
    currency: str = Field(default="", max_length=3)
    locale: str = Field(default="", max_length=16)
    time_zone: str = Field(default="", max_length=64)
    tax_label: str = Field(default="", max_length=32)
    pay_cycle: str = Field(default="", max_length=20)
    fy_start_month: int | None = Field(default=None, ge=1, le=12)
    default_accounting_basis: str | None = Field(default=None, pattern=r"^(cash|accrual)$")
    payment_terms_days: int | None = Field(default=None, ge=0, le=365)
    legal_name: str | None = Field(default=None, max_length=120)
    business_number: str | None = Field(default=None, max_length=40)


def _csv_cell(value) -> str:
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") and not text.lstrip("-").replace(".", "").isdigit() else text


def register(app, *, settings, database, session_user, management, http_call, stored_settings, save_setting, brand, tax_cfg,
             business_today, currency_for, region_settings, deliver_due) -> None:
    original_init = database.init

    def init_with_books():
        original_init()
        schema.ensure(database)

    database.init = init_with_books
    tick_hooks = getattr(app.state, "tick_hooks", [])
    app.state.tick_hooks = tick_hooks

    def money(conn):
        currency = currency_for(conn)
        return lambda cents: documents.money(int(cents), currency)

    def parse_day(value: str, fallback: date) -> date:
        try:
            return date.fromisoformat(value) if value else fallback
        except ValueError as exc:
            raise HTTPException(400, t("error.realDate")) from exc

    # ---------- payment reminders ----------
    def fill(template: str, values: dict) -> str:
        for key, value in values.items():
            template = template.replace("{" + key + "}", value)
        return template

    def reminder_email(conn, invoice: dict, stage: dict) -> bool:
        buyer = invoice.get("buyer") or {}
        if not buyer.get("email"):
            return False
        cash = money(conn)
        business = brand(conn)["business_name"]
        values = {"number": invoice.get("number") or "", "amount": cash(invoice["balance_cents"]), "due": invoice.get("due_date") or "",
                  "client": buyer.get("first_name") or "", "business": business}
        days = int(stage["days"])
        kind = reminders.kind_for(days)
        if days < 0:
            lead = t("books.mail.dueSoon", **values, days=str(-days))
        elif days == 0:
            lead = t("books.mail.dueToday", **values)
        else:
            lead = t("books.mail.overdueBy", **values, days=str(days))
        lines = [fill(stage["note"], values)] if stage.get("note") else []
        lines.append(lead)
        if settings.public_url:
            lines.append(t("mail.body.invoiceLink", url=f"{settings.public_url}/invoices/{invoice['id']}/print"))
        cfg = tax_cfg(conn)
        if cfg["bank_details"]:
            lines.append(cfg["bank_details"])
        link = conn.execute("SELECT payment_url FROM invoice_payments WHERE invoice_id=?", (invoice["id"],)).fetchone()
        if link and link["payment_url"]:
            lines.append(t("mail.body.link", url=link["payment_url"]))
        lines.append(t("invoice.reference", number=invoice.get("number") or ""))
        subject = (t("mail.subject.invoice_overdue", number=values["number"], business=business) if kind == "invoice_overdue"
                   else t("books.mail.reminderSubject", number=values["number"], business=business))
        mailer_service.enqueue(conn, channel="email", kind=kind, to_address=buyer["email"], subject=subject,
                               body="\n".join(lines), booking_id=None, scheduled_for=now_iso())
        return True

    def run_reminders(conn) -> dict:
        schedule = reminders.read(stored_settings(conn))
        if not schedule["enabled"] or not schedule["stages"]:
            return {}
        today = business_today(conn)
        paused = {row["invoice_id"] for row in conn.execute("SELECT invoice_id FROM reminder_pauses").fetchall()}
        sent_count = 0
        for row in invoicing.list_invoices(conn, family_id=None, today=today):
            if row["payment_status"] not in reminders.OPEN or row["balance_cents"] <= 0 or row["id"] in paused:
                continue
            if not row.get("sent_at") or not row.get("due_date"):
                continue
            done = {r["stage"] for r in conn.execute("SELECT stage FROM invoice_reminders WHERE invoice_id=?", (row["id"],)).fetchall()}
            stage, skipped = reminders.due_stage(schedule, date.fromisoformat(row["due_date"]), today, done)
            for index in skipped:
                conn.execute("INSERT INTO invoice_reminders(invoice_id,stage,outcome,sent_at) VALUES(?,?,?,?)", (row["id"], index, "skipped", now_iso()))
            if stage is None:
                continue
            detail = invoicing.detail(conn, row["id"], today)
            outcome = "queued" if reminder_email(conn, detail, schedule["stages"][stage]) else "no_email"
            conn.execute("INSERT INTO invoice_reminders(invoice_id,stage,outcome,sent_at) VALUES(?,?,?,?)", (row["id"], stage, outcome, now_iso()))
            if outcome == "queued":
                conn.execute("UPDATE invoices SET last_chased_at=? WHERE id=?", (now_iso(), row["id"]))
                sent_count += 1
        return {"reminders": sent_count} if sent_count else {}

    tick_hooks.append(run_reminders)

    def reminders_payload(conn) -> dict:
        schedule = reminders.read(stored_settings(conn))
        log = conn.execute(
            """SELECT r.invoice_id, r.stage, r.outcome, r.sent_at, i.number, u.first_name, u.last_name FROM invoice_reminders r
               JOIN invoices i ON i.id=r.invoice_id LEFT JOIN users u ON u.id=i.family_id
               WHERE r.outcome<>'skipped' ORDER BY r.id DESC LIMIT 30"""
        ).fetchall()
        paused = conn.execute(
            """SELECT p.invoice_id, i.number, u.first_name, u.last_name FROM reminder_pauses p JOIN invoices i ON i.id=p.invoice_id
               LEFT JOIN users u ON u.id=i.family_id ORDER BY p.created_at DESC"""
        ).fetchall()
        return {**schedule, "log": log, "paused": paused, "mailer_configured": bool(settings.smtp_host and settings.smtp_from)}

    @app.get("/api/books/reminders")
    def get_reminders(user: dict = Depends(management)):
        with database.session() as conn:
            return reminders_payload(conn)

    @app.put("/api/books/reminders")
    def put_reminders(payload: ScheduleIn, user: dict = Depends(management)):
        days = [stage.days for stage in payload.stages]
        if len(set(days)) != len(days):
            raise HTTPException(400, t("books.err.stageDays"))
        value = {"enabled": payload.enabled, "stages": sorted((s.model_dump() for s in payload.stages), key=lambda s: s["days"])}
        with database.session() as conn:
            save_setting(conn, "reminder_schedule", json.dumps(value))
            if payload.enabled:
                save_setting(conn, "overdue_reminders", "0")  # the schedule replaces the older single weekly chase
            audit(conn, user["id"], "reminder_schedule", "portal", "reminders", "on" if payload.enabled else "off")
            return reminders_payload(conn)

    @app.post("/api/books/reminders/run")
    def run_reminders_now(user: dict = Depends(management)):
        with database.session() as conn:
            result = run_reminders(conn)
            delivery = deliver_due(conn)
        return {"queued": result.get("reminders", 0), **delivery}

    @app.post("/api/invoices/{invoice_id}/reminders/pause")
    def pause_reminders(invoice_id: int, user: dict = Depends(management)):
        with database.session() as conn:
            if not conn.execute("SELECT 1 FROM invoices WHERE id=?", (invoice_id,)).fetchone():
                raise HTTPException(404, t("error.invoiceMissing"))
            if not conn.execute("SELECT 1 FROM reminder_pauses WHERE invoice_id=?", (invoice_id,)).fetchone():
                conn.execute("INSERT INTO reminder_pauses(invoice_id,paused_by,created_at) VALUES(?,?,?)", (invoice_id, user["id"], now_iso()))
            audit(conn, user["id"], "reminders_paused", "invoice", invoice_id)
        return {"paused": True}

    @app.delete("/api/invoices/{invoice_id}/reminders/pause")
    def resume_reminders(invoice_id: int, user: dict = Depends(management)):
        with database.session() as conn:
            conn.execute("DELETE FROM reminder_pauses WHERE invoice_id=?", (invoice_id,))
            audit(conn, user["id"], "reminders_resumed", "invoice", invoice_id)
        return {"paused": False}

    # ---------- customer statements ----------
    def build_statement(conn, family_id: int, kind: str, start: str, end: str) -> dict:
        today = business_today(conn)
        if kind == "activity":
            hi = parse_day(end, today)
            lo = parse_day(start, (hi.replace(day=1) - timedelta(days=62)).replace(day=1))
            if lo > hi:
                raise HTTPException(400, t("error.realDate"))
            return statements.activity(conn, family_id, lo, hi)
        return statements.outstanding(conn, family_id, parse_day(end, today))

    def client_row(conn, family_id: int) -> dict:
        row = conn.execute("SELECT id, email, first_name, last_name FROM users WHERE id=? AND role='family'", (family_id,)).fetchone()
        if not row:
            raise HTTPException(404, t("error.notFound"))
        return row

    @app.get("/api/statements")
    def statement_clients(user: dict = Depends(management)):
        with database.session() as conn:
            today = business_today(conn)
            clients = invoicing.client_balances(conn, today)
            last = {row["to_address"]: row["created_at"] for row in conn.execute(
                "SELECT to_address, MAX(created_at) AS created_at FROM outbound_messages WHERE kind='statement' GROUP BY to_address").fetchall()}
        for client in clients:
            client["last_sent"] = last.get(client["email"], "")
        return {"clients": clients, "today": today.isoformat()}

    @app.get("/api/statements/{family_id}")
    def statement_data(family_id: int, type: str = "outstanding", start: str = "", end: str = "", user: dict = Depends(session_user)):
        if user["role"] == "staff" or (user["role"] == "family" and user["id"] != family_id):
            raise HTTPException(404, t("error.notFound"))
        with database.session() as conn:
            client_row(conn, family_id)
            return build_statement(conn, family_id, "activity" if type == "activity" else "outstanding", start, end)

    @app.get("/statements/{family_id}/print", response_class=HTMLResponse)
    def statement_print(family_id: int, type: str = "outstanding", start: str = "", end: str = "", user: dict = Depends(session_user)):
        if user["role"] == "staff" or (user["role"] == "family" and user["id"] != family_id):
            raise HTTPException(404, t("error.notFound"))
        with database.session() as conn:
            client = client_row(conn, family_id)
            data = build_statement(conn, family_id, "activity" if type == "activity" else "outstanding", start, end)
            cfg = tax_cfg(conn)
            page = statements.html(data, client=client, brand=brand(conn), cfg=cfg, currency=currency_for(conn),
                                   bank_details=cfg.get("bank_details", ""))
        return HTMLResponse(page, headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})

    def send_statement(conn, family_id: int, kind: str, start: str, end: str, actor_id: int) -> bool:
        client = client_row(conn, family_id)
        if not client.get("email"):
            return False
        data = build_statement(conn, family_id, kind, start, end)
        cash = money(conn)
        business = brand(conn)["business_name"]
        if kind == "activity":
            owed = data["closing_cents"]
            lines = [t("books.mail.statementActivity", start=data["start"], end=data["end"], amount=cash(max(0, owed)))]
        else:
            owed = data["total_cents"]
            lines = [t("books.mail.statementOutstanding", amount=cash(owed), count=len(data["rows"]))]
            for row in data["rows"][:12]:
                lines.append(f"• {row['ref']} · {cash(row['balance_cents'])} · {row['due_date']}")
        if settings.public_url:
            query = f"type={kind}" + (f"&start={data['start']}&end={data['end']}" if kind == "activity" else "")
            lines.append(t("books.mail.statementLink", url=f"{settings.public_url}/statements/{family_id}/print?{query}"))
        cfg = tax_cfg(conn)
        if owed > 0 and cfg["bank_details"]:
            lines.append(cfg["bank_details"])
        mailer_service.enqueue(conn, channel="email", kind="statement", to_address=client["email"],
                               subject=t("books.mail.statementSubject", business=business), body="\n".join(lines),
                               booking_id=None, scheduled_for=now_iso())
        audit(conn, actor_id, "statement_sent", "user", family_id, kind)
        return True

    @app.post("/api/statements/{family_id}/send")
    def statement_send(family_id: int, payload: StatementSendIn, user: dict = Depends(management)):
        with database.session() as conn:
            queued = send_statement(conn, family_id, payload.type, payload.start, payload.end, user["id"])
            delivery = deliver_due(conn)
        return {"queued": int(queued), **delivery}

    @app.post("/api/statements/send-all")
    def statement_send_all(user: dict = Depends(management)):
        with database.session() as conn:
            today = business_today(conn)
            owing = [c for c in invoicing.client_balances(conn, today) if c["owing_cents"] > 0]
            queued = sum(1 for c in owing if send_statement(conn, c["id"], "outstanding", "", "", user["id"]))
            delivery = deliver_due(conn)
        return {"queued": queued, **delivery}

    # ---------- expenses ----------
    def tax_rate(conn) -> tuple[int, bool]:
        cfg = tax_cfg(conn)
        return int(cfg["tax_rate_bp"]), bool(cfg["tax_registered"])

    def period(conn, start: str, end: str) -> tuple[str, str]:
        today = business_today(conn)
        hi = parse_day(end, today)
        lo = parse_day(start, (hi.replace(day=1) - timedelta(days=80)).replace(day=1))
        if lo > hi or (hi - lo).days > 3 * 366:
            raise HTTPException(400, t("books.err.range"))
        return lo.isoformat(), hi.isoformat()

    def expense_rows(conn, lo: str, hi: str) -> list[dict]:
        rows = expenses.listing(conn, lo, hi)
        for row in rows:
            row["receipt_url"] = storage.url("r", row["receipt_key"], row["receipt_mime"]) if row["receipt_key"] else ""
        return rows

    @app.get("/api/expenses")
    def list_expenses(
        start: str = "",
        end: str = "",
        category: str = "",
        q: str = "",
        page: int = 0,
        page_size: int = 50,
        user: dict = Depends(management),
    ):
        with database.session() as conn:
            lo, hi = period(conn, start, end)
            rows = expense_rows(conn, lo, hi)
            rate, registered = tax_rate(conn)
        if category.strip():
            cat = category.strip().lower()
            rows = [r for r in rows if (r.get("category") or "").lower() == cat]
        if q.strip():
            needle = q.strip().lower()
            rows = [r for r in rows if needle in f"{r.get('supplier') or ''} {r.get('description') or ''} {r.get('category') or ''}".lower()]
        total = len(rows)
        tot_cents = sum(r["amount_cents"] for r in rows)
        tot_tax = sum(r["tax_cents"] for r in rows)
        missing_rec = sum(1 for r in rows if not r["receipt_key"])
        clean_size = max(1, min(200, page_size))
        if page >= 1:
            off = (page - 1) * clean_size
            rows = rows[off:off + clean_size]
        return {
            "start": lo,
            "end": hi,
            "expenses": rows,
            "total": total,
            "page": max(1, page) if page >= 1 else 1,
            "page_size": clean_size if page >= 1 else max(total, 1),
            "total_cents": tot_cents,
            "tax_cents": tot_tax,
            "categories": expenses.category_labels(),
            "tax_registered": registered,
            "tax_rate_bp": rate,
            "missing_receipts": missing_rec,
        }

    @app.post("/api/expenses")
    def add_expense(payload: ExpenseIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                rate, registered = tax_rate(conn)
                expense_id = expenses.create(conn, payload.model_dump(), actor_id=user["id"], rate_bp=rate, registered=registered)
                audit(conn, user["id"], "expense_add", "expense", expense_id)
                return {"id": expense_id}
        return http_call(run)

    @app.put("/api/expenses/{expense_id}/receipt")
    async def expense_receipt(expense_id: int, request: Request, user: dict = Depends(management)):
        data = await read_body(request, images.MAX_PHOTO_BYTES)

        def run():
            clean, mime = images.receipt(data)
            with database.session() as conn:
                row = conn.execute("SELECT receipt_key FROM expenses WHERE id=? AND voided_at IS NULL", (expense_id,)).fetchone()
                if not row:
                    raise PortalError(404, t("error.notFound"))
                key = storage.put(conn, scope="receipt", mime=mime, data=clean, owner_id=user["id"])
                conn.execute("UPDATE expenses SET receipt_key=?, receipt_mime=? WHERE id=?", (key, mime, expense_id))
                storage.delete(conn, row["receipt_key"])
                audit(conn, user["id"], "expense_receipt", "expense", expense_id, mime)
                return {"receipt_url": storage.url("r", key, mime)}
        return http_call(run)

    @app.delete("/api/expenses/{expense_id}")
    def void_expense(expense_id: int, user: dict = Depends(management)):
        with database.session() as conn:
            row = conn.execute("SELECT bank_line_id FROM expenses WHERE id=? AND voided_at IS NULL", (expense_id,)).fetchone()
            if not row:
                raise HTTPException(404, t("error.notFound"))
            conn.execute("UPDATE expenses SET voided_at=?, bank_line_id=NULL WHERE id=?", (now_iso(), expense_id))
            if row["bank_line_id"]:
                conn.execute("UPDATE bank_lines SET status='open', match_kind='', match_id=NULL WHERE id=?", (row["bank_line_id"],))
            audit(conn, user["id"], "expense_void", "expense", expense_id)
        return {"voided": True}

    @app.get("/media/r/{name}")
    def receipt_file(name: str, user: dict = Depends(management)):
        key, _, ext = name.partition(".")
        with database.session() as conn:
            found = storage.get(conn, key, "receipt")
        if not found or storage.EXT.get(found[1]) != ext:
            raise HTTPException(404, t("error.notFound"))
        return Response(found[0], media_type=found[1], headers={
            "Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox",
            "Content-Disposition": f'inline; filename="receipt.{ext}"'})

    @app.get("/api/expenses/csv")
    def expenses_csv(start: str = "", end: str = "", user: dict = Depends(management)):
        with database.session() as conn:
            lo, hi = period(conn, start, end)
            rows = expense_rows(conn, lo, hi)
            labels = expenses.category_labels()
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow([t("books.csv.date"), t("books.csv.supplier"), t("books.csv.category"), t("books.csv.description"),
                         t("books.csv.amount"), t("books.csv.tax"), t("books.csv.method"), t("books.csv.receipt")])
        for row in rows:
            writer.writerow([_csv_cell(v) for v in (row["spent_on"], row["supplier"], labels.get(row["category"], row["category"]),
                             row["description"], f"{row['amount_cents'] / 100:.2f}", f"{row['tax_cents'] / 100:.2f}", row["method"],
                             "yes" if row["receipt_key"] else "")])
        return Response(out.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="expenses-{lo}-{hi}.csv"', "Cache-Control": "no-store"})

    # ---------- GST / BAS and profit & loss ----------
    @app.get("/api/books/tax")
    def tax_summary(start: str = "", end: str = "", basis: str = "accrual", user: dict = Depends(management)):
        with database.session() as conn:
            lo, hi = period(conn, start, end)
            return taxsummary.build(conn, start=lo, end=hi, basis="cash" if basis == "cash" else "accrual", cfg=tax_cfg(conn))

    @app.get("/api/books/tax/csv")
    def tax_csv(start: str = "", end: str = "", basis: str = "accrual", user: dict = Depends(management)):
        with database.session() as conn:
            lo, hi = period(conn, start, end)
            data = taxsummary.build(conn, start=lo, end=hi, basis="cash" if basis == "cash" else "accrual", cfg=tax_cfg(conn))
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow([t("books.csv.line"), t("books.csv.amount")])
        for label, key in (("G1", "G1"), ("1A", "1A"), ("1B", "1B")):
            writer.writerow([label, f"{data['bas'][key] / 100:.2f}"])
        writer.writerow([t("books.tax.net"), f"{data['bas']['net'] / 100:.2f}"])
        writer.writerow([t("books.pnl.income"), f"{data['pnl']['income_cents'] / 100:.2f}"])
        for item in data["pnl"]["categories"]:
            writer.writerow([_csv_cell(item["label"]), f"{-item['net_cents'] / 100:.2f}"])
        writer.writerow([t("books.pnl.profit"), f"{data['pnl']['profit_cents'] / 100:.2f}"])
        return Response(out.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="gst-summary-{lo}-{hi}.csv"', "Cache-Control": "no-store"})

    # ---------- bank reconciliation ----------
    def month_first(conn) -> bool:
        return region_settings(conn)["country"] in {"US", "CA", "PH"}

    @app.post("/api/bank/import")
    async def bank_import(request: Request, filename: str = "", user: dict = Depends(management)):
        raw = await read_body(request, 2 * 1024 * 1024)
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("latin-1")

        def run():
            with database.session() as conn:
                parsed = bank.parse(text, month_first=month_first(conn))
                import_id = conn.execute("INSERT INTO bank_imports(filename,added,skipped,created_by,created_at) VALUES(?,?,?,?,?)",
                                         (filename[:120], 0, 0, user["id"], now_iso())).lastrowid
                added = skipped = 0
                for line in parsed:
                    if conn.execute("SELECT 1 FROM bank_lines WHERE fingerprint=?", (line["fingerprint"],)).fetchone():
                        skipped += 1
                        continue
                    conn.execute(
                        """INSERT INTO bank_lines(import_id,posted_on,amount_cents,description,reference,fingerprint,status,created_at)
                           VALUES(?,?,?,?,?,?,'open',?)""",
                        (import_id, line["posted_on"], line["amount_cents"], line["description"], line["reference"], line["fingerprint"], now_iso()),
                    )
                    added += 1
                conn.execute("UPDATE bank_imports SET added=?, skipped=? WHERE id=?", (added, skipped, import_id))
                audit(conn, user["id"], "bank_import", "bank_import", import_id, f"{added} added, {skipped} skipped")
                return {"added": added, "skipped": skipped, "import_id": import_id}
        return http_call(run)

    def open_invoices(conn) -> list[dict]:
        today = business_today(conn)
        return [row for row in invoicing.list_invoices(conn, family_id=None, today=today)
                if row["payment_status"] in reminders.OPEN and row["balance_cents"] > 0]

    @app.get("/api/bank/lines")
    def bank_lines(status: str = "open", user: dict = Depends(management)):
        with database.session() as conn:
            where = "" if status == "all" else " WHERE status=?"
            params = () if status == "all" else (status if status in {"open", "matched", "ignored"} else "open",)
            lines = conn.execute(f"SELECT * FROM bank_lines{where} ORDER BY posted_on DESC, id DESC LIMIT 500", params).fetchall()
            invoices = open_invoices(conn)
            for line in lines:
                line["suggestions"] = bank.suggestions(conn, line, invoices) if line["status"] == "open" else []
                if line["amount_cents"] < 0 and line["status"] == "open":
                    line["supplier_guess"] = bank.supplier_guess(line["description"])
            counts = {row["status"]: row["n"] for row in conn.execute("SELECT status, COUNT(*) AS n FROM bank_lines GROUP BY status").fetchall()}
            last = conn.execute("SELECT * FROM bank_imports ORDER BY id DESC LIMIT 1").fetchone()
        return {"lines": lines, "counts": {"open": counts.get("open", 0), "matched": counts.get("matched", 0), "ignored": counts.get("ignored", 0)},
                "last_import": last, "categories": expenses.category_labels()}

    def line_or_404(conn, line_id: int) -> dict:
        # Claim the row before inspecting its status on either backend.
        line = conn.execute("UPDATE bank_lines SET status=status WHERE id=? RETURNING *", (line_id,)).fetchone()
        if not line:
            raise PortalError(404, t("error.notFound"))
        return line

    def apply_match(conn, line: dict, kind: str, target: int, actor: dict) -> dict:
        if line["status"] != "open":
            raise PortalError(409, t("books.err.lineDone"))
        amount = int(line["amount_cents"])
        created = 0
        match_id = target
        if kind == "invoice":
            if amount <= 0:
                raise PortalError(400, t("books.err.direction"))
            result = invoicing.record_payment(conn, target, amount_cents=amount, method="bank", kind="payment",
                                              reference=(line["reference"] or line["description"])[:120], received_on=line["posted_on"],
                                              actor_id=actor["id"], cfg=tax_cfg(conn), today=business_today(conn))
            match_id, created = result["id"], 1
            kind = "payment"
        elif kind == "payment":
            row = conn.execute(
                "UPDATE payments SET amount_cents=amount_cents WHERE id=? AND voided_at IS NULL AND kind='payment' RETURNING amount_cents",
                (target,),
            ).fetchone()
            existing = conn.execute(
                "SELECT id FROM bank_lines WHERE match_kind='payment' AND match_id=? AND status='matched'", (target,),
            ).fetchone()
            if existing:
                raise PortalError(409, t("books.err.lineDone"))
            if not row or int(row["amount_cents"]) != amount:
                raise PortalError(409, t("books.err.mismatch"))
        else:
            row = conn.execute("UPDATE expenses SET bank_line_id=? WHERE id=? AND voided_at IS NULL AND bank_line_id IS NULL "
                               "RETURNING amount_cents", (line["id"], target)).fetchone()
            if not row or int(row["amount_cents"]) != -amount:
                raise PortalError(409, t("books.err.mismatch"))
        conn.execute(
            "UPDATE bank_lines SET status='matched', match_kind=?, match_id=?, created_payment=?, matched_by=?, matched_at=? WHERE id=?",
            (kind, match_id, created, actor["id"], now_iso(), line["id"]),
        )
        audit(conn, actor["id"], "bank_match", "bank_line", line["id"], f"{kind}:{match_id}")
        return {"id": line["id"], "status": "matched", "match_kind": kind, "match_id": match_id}

    @app.post("/api/bank/lines/{line_id}/match")
    def bank_match(line_id: int, payload: MatchIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return apply_match(conn, line_or_404(conn, line_id), payload.kind, payload.id, user)
        return http_call(run)

    @app.post("/api/bank/lines/{line_id}/expense")
    def bank_to_expense(line_id: int, payload: LineExpenseIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                line = line_or_404(conn, line_id)
                if line["status"] != "open":
                    raise PortalError(409, t("books.err.lineDone"))
                if int(line["amount_cents"]) >= 0:
                    raise PortalError(400, t("books.err.direction"))
                rate, registered = tax_rate(conn)
                expense_id = expenses.create(conn, {
                    "spent_on": line["posted_on"], "supplier": payload.supplier or bank.supplier_guess(line["description"]),
                    "category": payload.category, "description": line["description"], "amount_cents": -int(line["amount_cents"]),
                    "includes_tax": payload.includes_tax, "tax_cents": None, "method": "bank", "bank_line_id": line_id,
                }, actor_id=user["id"], rate_bp=rate, registered=registered)
                conn.execute("UPDATE bank_lines SET status='matched', match_kind='expense', match_id=?, matched_by=?, matched_at=? WHERE id=?",
                             (expense_id, user["id"], now_iso(), line_id))
                audit(conn, user["id"], "bank_expense", "bank_line", line_id, str(expense_id))
                return {"id": line_id, "expense_id": expense_id}
        return http_call(run)

    @app.post("/api/bank/lines/{line_id}/ignore")
    def bank_ignore(line_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                line = line_or_404(conn, line_id)
                if line["status"] != "open":
                    raise PortalError(409, t("books.err.lineDone"))
                conn.execute("UPDATE bank_lines SET status='ignored', matched_by=?, matched_at=? WHERE id=?", (user["id"], now_iso(), line_id))
                audit(conn, user["id"], "bank_ignore", "bank_line", line_id)
                return {"id": line_id, "status": "ignored"}
        return http_call(run)

    @app.post("/api/bank/lines/{line_id}/settlement")
    def bank_split_settlement(line_id: int, payload: SplitSettlementIn, user: dict = Depends(management)):
        """Match a net gateway bank deposit to an invoice plus processing fee in one atomic step."""
        def run():
            with database.session() as conn:
                line = line_or_404(conn, line_id)
                if line["status"] != "open":
                    raise PortalError(409, t("books.err.lineDone"))
                net_amt = int(line["amount_cents"] or 0)
                if net_amt <= 0:
                    raise PortalError(400, t("books.err.direction"))
                gross = net_amt + int(payload.fee_cents)
                today_d = business_today(conn)
                pay_res = invoicing.record_payment(
                    conn,
                    payload.invoice_id,
                    amount_cents=gross,
                    method="stripe" if "stripe" in payload.provider.lower() else "bank",
                    kind="payment",
                    reference=f"{payload.provider} net+fee settlement (line #{line_id})"[:120],
                    received_on=line["posted_on"],
                    actor_id=user["id"],
                    cfg=tax_cfg(conn),
                    today=today_d,
                )
                exp_id = None
                journal_res = None
                if payload.fee_cents > 0:
                    rate, registered = tax_rate(conn)
                    exp_id = expenses.create(
                        conn,
                        {
                            "spent_on": line["posted_on"],
                            "supplier": f"{payload.provider} Fees",
                            "category": "fees",
                            "description": f"Merchant fee for settlement (line #{line_id})",
                            "amount_cents": int(payload.fee_cents),
                            "includes_tax": False,
                            "tax_cents": 0,
                            "method": "bank",
                        },
                        actor_id=user["id"],
                        rate_bp=rate,
                        registered=registered,
                    )
                    inv_row = conn.execute("SELECT number FROM invoices WHERE id=?", (payload.invoice_id,)).fetchone()
                    inv_ref = (inv_row["number"] if inv_row and inv_row["number"] else f"INV-{payload.invoice_id}")
                    journal_res = accounting.record_fee_split(
                        conn,
                        {
                            "provider": payload.provider,
                            "gross_cents": gross,
                            "net_cents": net_amt,
                            "entry_date": line["posted_on"],
                            "reference": f"{inv_ref} line#{line_id}"[:60],
                        },
                        user["id"],
                    )
                conn.execute(
                    "UPDATE bank_lines SET status='matched', match_kind='payment', match_id=?, created_payment=1, matched_by=?, matched_at=? WHERE id=?",
                    (pay_res["id"], user["id"], now_iso(), line_id),
                )
                audit(conn, user["id"], "bank_split_settlement", "bank_line", line_id, f"inv={payload.invoice_id} net={net_amt} fee={payload.fee_cents}")
                return {
                    "id": line_id,
                    "status": "matched",
                    "payment_id": pay_res["id"],
                    "expense_id": exp_id,
                    "fee_journal_id": journal_res["journal"]["id"] if journal_res else None,
                    "gross_cents": gross,
                    "net_cents": net_amt,
                    "fee_cents": int(payload.fee_cents),
                }
        return http_call(run)

    @app.get("/api/accounting/evidence/{entity_type}/{entity_id}")
    def accounting_evidence(entity_type: str, entity_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return reconciliation.build_evidence_timeline(
                    conn, entity_type=entity_type, entity_id=entity_id, today_d=business_today(conn)
                )
        return http_call(run)

    @app.get("/api/accounting/exceptions")
    def accounting_exceptions(user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return reconciliation.detect_exceptions(conn, today_d=business_today(conn))
        return http_call(run)

    @app.post("/api/accounting/exceptions/{exception_key:path}/resolve")
    def accounting_resolve_exception(exception_key: str, payload: ExceptionResolveIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return reconciliation.resolve_exception(
                    conn,
                    key=exception_key,
                    status=payload.status,
                    resolution_note=payload.resolution_note,
                    owner_id=payload.owner_id,
                    actor_id=user["id"],
                    today_d=business_today(conn),
                )
        return http_call(run)

    @app.post("/api/bank/lines/{line_id}/undo")
    def bank_undo(line_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                line = line_or_404(conn, line_id)
                if line["match_kind"] == "payment" and line["created_payment"] and line["match_id"]:
                    invoicing.void_payment(conn, int(line["match_id"]))
                if line["match_kind"] == "expense" and line["match_id"]:
                    conn.execute("UPDATE expenses SET bank_line_id=NULL WHERE id=? AND bank_line_id=?", (line["match_id"], line_id))
                conn.execute("UPDATE bank_lines SET status='open', match_kind='', match_id=NULL, created_payment=0, matched_by=NULL, matched_at=NULL WHERE id=?",
                             (line_id,))
                audit(conn, user["id"], "bank_undo", "bank_line", line_id)
                return {"id": line_id, "status": "open"}
        return http_call(run)

    @app.post("/api/bank/auto")
    def bank_auto(user: dict = Depends(management)):
        """Accept only near-certain matches: a recorded payment of the same amount, or an invoice whose number is in the narrative."""
        def run():
            with database.session() as conn:
                matched = 0
                for line in conn.execute("SELECT * FROM bank_lines WHERE status='open' ORDER BY posted_on, id").fetchall():
                    line = line_or_404(conn, line["id"])
                    if line["status"] != "open":
                        continue
                    best = bank.suggestions(conn, line, open_invoices(conn))
                    if not best:
                        continue
                    top = best[0]
                    sure = top["score"] >= 95 or (top["kind"] in {"payment", "expense"} and top["score"] >= 75 and len(best) == 1)
                    if sure and not top.get("partial"):
                        apply_match(conn, line, top["kind"], top["id"], user)
                        matched += 1
                return {"matched": matched}
        return http_call(run)

    # ---------- owner money & treasury ----------
    @app.get("/api/treasury")
    def treasury_overview(kind: str = "", user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                cfg = tax_cfg(conn)
                staff_rows = conn.execute(
                    "SELECT id, first_name, last_name, role FROM users WHERE role IN ('owner','manager','staff') AND active=1 ORDER BY first_name, last_name"
                ).fetchall()
                inv_rows = conn.execute(
                    "SELECT i.id, COALESCE(i.number, 'INV-' || i.id) AS invoice_number, "
                    "i.amount_cents AS total_cents, i.status, "
                    "COALESCE(u.first_name || ' ' || u.last_name, '') AS client_name "
                    "FROM invoices i LEFT JOIN users u ON u.id=i.family_id "
                    "WHERE i.status != 'void' ORDER BY i.id DESC LIMIT 60"
                ).fetchall()
                return {
                    "summary": treasury.summary(conn, tax_cfg=cfg),
                    "bank_account": treasury.get_bank_account(conn),
                    "transactions": treasury.list_transactions(conn, kind=kind),
                    "payouts": treasury.list_payouts(conn),
                    "staff_list": [dict(r) for r in staff_rows],
                    "invoices_list": [dict(r) for r in inv_rows],
                    "tax_registered": bool(cfg.get("tax_registered")),
                    "tax_label": cfg.get("tax_label") or "Tax",
                    "currency": currency_for(conn),
                    "can_withdraw": user["role"] == "owner",
                }
        return http_call(run)

    @app.put("/api/treasury/bank")
    def treasury_save_bank(payload: OwnerBankIn, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return treasury.save_bank_account(conn, payload.model_dump(), user["id"])
        return http_call(run)

    @app.post("/api/treasury/payout", status_code=201)
    def treasury_create_payout(payload: OwnerPayoutIn, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return treasury.record_payout(
                    conn,
                    occurred_on=payload.occurred_on,
                    payout_type=payload.payout_type,
                    recipient_name=payload.recipient_name,
                    recipient_user_id=payload.recipient_user_id,
                    invoice_id=payload.invoice_id,
                    amount_cents=payload.amount_cents,
                    from_account=payload.from_account,
                    method=payload.method,
                    reference=payload.reference,
                    note=payload.note,
                    actor_id=user["id"],
                )
        return http_call(run)

    @app.delete("/api/treasury/payouts/{payout_id}")
    def treasury_void_payout(payout_id: int, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return treasury.void_payout(conn, payout_id, user["id"])
        return http_call(run)

    @app.get("/api/treasury/payouts/{payout_id}/receipt")
    def treasury_payout_receipt(payout_id: int, user: dict = Depends(management)):
        with database.session() as conn:
            row = conn.execute(
                "SELECT p.*, COALESCE(inv.number, 'INV-' || inv.id) AS invoice_number "
                "FROM owner_payouts p LEFT JOIN invoices inv ON inv.id=p.invoice_id WHERE p.id=?",
                (payout_id,),
            ).fetchone()
            if not row:
                raise HTTPException(404, "Payout not found.")
            html = treasury.payout_receipt_html(
                dict(row),
                bank=treasury.get_bank_account(conn),
                brand=brand(conn),
                tax_cfg=tax_cfg(conn),
                currency=currency_for(conn),
            )
        return HTMLResponse(html)

    @app.post("/api/treasury", status_code=201)
    def treasury_create(payload: OwnerTxIn, request: Request, user: dict = Depends(management)):
        if payload.kind == "withdrawal" and user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return idempotency.run_mutating(
                    conn,
                    request=request,
                    actor_id=user["id"],
                    payload=payload.model_dump(),
                    status_code=201,
                    fn=lambda: treasury.record(
                        conn,
                        occurred_on=payload.occurred_on,
                        kind=payload.kind,
                        amount_cents=payload.amount_cents,
                        account_name=payload.account_name,
                        method=payload.method,
                        reference=payload.reference,
                        note=payload.note,
                        actor_id=user["id"],
                    ),
                )
        return http_call(run)

    @app.delete("/api/treasury/{tx_id}")
    def treasury_void(tx_id: int, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return treasury.void(conn, tx_id, user["id"])
        return http_call(run)

    @app.get("/api/treasury/csv")
    def treasury_csv(user: dict = Depends(management)):
        with database.session() as conn:
            rows = treasury.list_transactions(conn)
            cur = currency_for(conn)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Date", "Type", "Account", "Method", "Reference", "Note", f"Amount ({cur})"])
        for r in rows:
            sign = -1 if r["kind"] == "withdrawal" else 1
            writer.writerow([
                _csv_cell(r["occurred_on"]),
                _csv_cell(r["kind"]),
                _csv_cell(r["account_name"]),
                _csv_cell(r["method"]),
                _csv_cell(r["reference"]),
                _csv_cell(r["note"]),
                f"{(sign * int(r['amount_cents'])) / 100:.2f}",
            ])
        return Response(
            buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="owner-money-ledger.csv"'},
        )

    @app.get("/api/treasury/{tx_id}/receipt")
    def treasury_receipt(tx_id: int, user: dict = Depends(management)):
        with database.session() as conn:
            row = conn.execute(
                "SELECT t.*, u.first_name AS actor_first_name, u.last_name AS actor_last_name "
                "FROM owner_transactions t LEFT JOIN users u ON u.id=t.created_by WHERE t.id=?",
                (tx_id,),
            ).fetchone()
            if not row:
                raise HTTPException(404, "Transaction not found.")
            html = treasury.voucher_html(dict(row), brand=brand(conn), tax_cfg=tax_cfg(conn), currency=currency_for(conn))
        return HTMLResponse(html)

    @app.get("/reports/accountant-pack/print")
    def accountant_pack(start: str = "", end: str = "", user: dict = Depends(management)):
        with database.session() as conn:
            today = business_today(conn)
            end_d = parse_day(end, today)
            start_d = parse_day(start, date(end_d.year, ((end_d.month - 1) // 3) * 3 + 1, 1))
            html = treasury.accountant_pack_html(
                conn,
                brand=brand(conn),
                tax_cfg=tax_cfg(conn),
                currency=currency_for(conn),
                start=start_d.isoformat(),
                end=end_d.isoformat(),
            )
        return HTMLResponse(html)

    # ---------- incident & first aid reports ----------
    @app.get("/api/safety-reports")
    def safety_list(kind: str = "", user: dict = Depends(session_user)):
        if user["role"] not in {"owner", "manager", "staff"}:
            raise HTTPException(403, t("error.staffOnly"))
        with database.session() as conn:
            return {"reports": safety.list_reports(conn, kind=kind)}

    @app.post("/api/safety-reports", status_code=201)
    def safety_create(payload: SafetyReportIn, user: dict = Depends(session_user)):
        if user["role"] not in {"owner", "manager", "staff"}:
            raise HTTPException(403, t("error.staffOnly"))
        def run():
            with database.session() as conn:
                return safety.create_report(conn, payload.model_dump(), actor_id=user["id"])
        return http_call(run)

    @app.post("/api/safety-reports/{report_id}/status")
    def safety_status(report_id: int, payload: SafetyStatusIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return safety.set_status(conn, report_id, payload.status, actor_id=user["id"])
        return http_call(run)

    @app.get("/api/safety-reports/blank/{kind}/print")
    def safety_blank_print(kind: str, user: dict = Depends(session_user)):
        if user["role"] not in {"owner", "manager", "staff"} or kind not in safety.REPORT_KINDS:
            raise HTTPException(404, "Template not found.")
        with database.session() as conn:
            html = safety.report_html(None, kind=kind, brand=brand(conn), tax_cfg=tax_cfg(conn))
        return HTMLResponse(html)

    @app.get("/api/safety-reports/{report_id}/print")
    def safety_print(report_id: int, user: dict = Depends(session_user)):
        if user["role"] not in {"owner", "manager", "staff"}:
            raise HTTPException(403, t("error.staffOnly"))
        with database.session() as conn:
            row = conn.execute("SELECT * FROM safety_reports WHERE id=?", (report_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Report not found.")
            html = safety.report_html(dict(row), kind=row["kind"], brand=brand(conn), tax_cfg=tax_cfg(conn))
        return HTMLResponse(html)

    # ---------- saved service & product catalog ----------
    @app.get("/api/catalog")
    def catalog_list(user: dict = Depends(management)):
        with database.session() as conn:
            return {"items": safety.list_catalog(conn)}

    @app.post("/api/catalog", status_code=201)
    def catalog_create(payload: CatalogItemIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return safety.create_catalog_item(conn, payload.model_dump(), actor_id=user["id"])
        return http_call(run)

    @app.delete("/api/catalog/{item_id}")
    def catalog_delete(item_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return safety.archive_catalog_item(conn, item_id, actor_id=user["id"])
        return http_call(run)

    # ---------- worker profiles (auto EMP-XXXX) & leave requests ----------
    @app.get("/api/staff")
    def staff_list(user: dict = Depends(session_user)):
        if user["role"] not in {"owner", "manager", "staff"}:
            raise HTTPException(403, t("error.staffOnly"))
        with database.session() as conn:
            workers = staffing.list_workers(conn)
            is_owner = user["role"] == "owner"
            if user["role"] == "staff":
                safe_workers = []
                for w in workers:
                    if w["id"] == user["id"]:
                        safe_workers.append({**w, "hourly_rate_cents": 0, "is_self": True})
                    else:
                        # Privacy rule: staff can only see coworkers' name, photo, title & direct message
                        safe_workers.append({
                            "id": w["id"],
                            "first_name": w["first_name"],
                            "last_name": w["last_name"],
                            "role": w["role"],
                            "job_title": w["job_title"],
                            "employee_code": w["employee_code"],
                            "avatar_url": w["avatar_url"],
                            "email": "",
                            "phone": "",
                            "date_of_birth": "",
                            "emergency_contact": "",
                            "hourly_rate_cents": 0,
                            "start_date": "",
                            "tenure_days": 0,
                            "tenure_label": "",
                            "has_resume": False,
                            "resume_name": "",
                            "is_self": False,
                        })
                workers = safe_workers
            else:
                workers = [
                    {**w, **({} if is_owner else {"hourly_rate_cents": 0}), "is_self": w["id"] == user["id"]}
                    for w in workers
                ]
            return {"workers": workers, "can_manage": user["role"] in {"owner", "manager"}, "can_view_pay": is_owner}

    @app.post("/api/staff", status_code=201)
    def staff_create(payload: WorkerCreateIn, user: dict = Depends(management)):
        def run():
            data = payload.model_dump()
            if user["role"] != "owner":
                data["hourly_rate_cents"] = 0
            with database.session() as conn:
                return staffing.create_worker(conn, data, actor_id=user["id"])
        return http_call(run)

    @app.put("/api/staff/{user_id}")
    def staff_update(user_id: int, payload: WorkerUpdateIn, user: dict = Depends(session_user)):
        if user["role"] not in {"owner", "manager"} and user["id"] != user_id:
            raise HTTPException(403, t("error.staffOnly"))
        def run():
            data = payload.model_dump()
            with database.session() as conn:
                if user["role"] != "owner":
                    cur = conn.execute("SELECT hourly_rate_cents, employee_code, start_date FROM staff_profiles WHERE user_id=?", (user_id,)).fetchone()
                    data["hourly_rate_cents"] = int(cur["hourly_rate_cents"]) if cur and cur["hourly_rate_cents"] else 0
                    if user["role"] == "staff" and cur:
                        data["employee_code"] = cur["employee_code"] or ""
                        data["start_date"] = cur["start_date"] or ""
                updated = staffing.update_worker(conn, user_id, data, actor_id=user["id"])
                if user["role"] != "owner":
                    updated["hourly_rate_cents"] = 0
                return updated
        return http_call(run)

    @app.put("/api/staff/{user_id}/resume")
    async def staff_upload_resume(user_id: int, request: Request, user: dict = Depends(session_user)):
        if user["role"] not in {"owner", "manager"} and user["id"] != user_id:
            raise HTTPException(403, t("error.staffOnly"))
        raw = await read_body(request, 5 * 1024 * 1024)
        if not raw:
            raise HTTPException(400, "Empty file.")
        ctype = (request.headers.get("content-type") or "application/pdf").split(";")[0].strip().lower()
        allowed = {
            "application/pdf": ".pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
            "application/msword": ".doc",
            "image/png": ".png",
            "image/jpeg": ".jpg",
        }
        if ctype not in allowed:
            raise HTTPException(400, "Resume must be PDF, Word (.doc/.docx), PNG, or JPEG.")
        fname = (request.headers.get("x-filename") or f"resume{allowed[ctype]}").strip()[:120]
        fname = "".join(ch for ch in fname if ch.isalnum() or ch in " ._-()") or f"resume{allowed[ctype]}"
        with database.session() as conn:
            staffing.ensure_employee_codes(conn)
            prev = conn.execute("SELECT resume_key FROM staff_profiles WHERE user_id=?", (user_id,)).fetchone()
            key = storage.put(conn, scope="receipt", mime=ctype, data=raw, owner_id=user_id)
            conn.execute(
                "UPDATE staff_profiles SET resume_key=?, resume_name=?, resume_mime=?, updated_at=? WHERE user_id=?",
                (key, fname, ctype, now_iso(), user_id),
            )
            if prev and prev["resume_key"]:
                storage.delete(conn, prev["resume_key"])
            audit(conn, user["id"], "worker_resume_upload", "user", user_id, fname)
        return {"uploaded": True, "resume_name": fname}

    @app.get("/api/staff/{user_id}/resume")
    def staff_get_resume(user_id: int, user: dict = Depends(session_user)):
        if user["role"] not in {"owner", "manager"} and user["id"] != user_id:
            raise HTTPException(403, t("error.staffOnly"))
        with database.session() as conn:
            staffing.ensure_employee_codes(conn)
            row = conn.execute(
                "SELECT resume_key, resume_name, resume_mime FROM staff_profiles WHERE user_id=?",
                (user_id,),
            ).fetchone()
            if not row or not row["resume_key"]:
                raise HTTPException(404, "No resume uploaded.")
            found = storage.get(conn, row["resume_key"], "receipt")
        if found is None:
            raise HTTPException(404, "Resume file missing.")
        blob, mime = found
        safe_name = (row["resume_name"] or "resume.pdf").replace('"', "")
        return Response(
            blob,
            media_type=mime or row["resume_mime"] or "application/pdf",
            headers={"Content-Disposition": f'inline; filename="{safe_name}"', "X-Content-Type-Options": "nosniff"},
        )

    @app.get("/api/leave")
    def leave_list(user: dict = Depends(session_user)):
        if user["role"] not in {"owner", "manager", "staff"}:
            raise HTTPException(403, t("error.staffOnly"))
        with database.session() as conn:
            sid = user["id"] if user["role"] == "staff" else None
            return {"requests": staffing.list_leave(conn, staff_id=sid)}

    @app.post("/api/leave", status_code=201)
    def leave_create(payload: LeaveRequestIn, user: dict = Depends(session_user)):
        if user["role"] not in {"owner", "manager", "staff"}:
            raise HTTPException(403, t("error.staffOnly"))
        target_id = payload.staff_id if (payload.staff_id and user["role"] in {"owner", "manager"}) else user["id"]
        auto_ok = user["role"] in {"owner", "manager"} and payload.staff_id is not None
        def run():
            with database.session() as conn:
                return staffing.request_leave(
                    conn,
                    staff_id=target_id,
                    leave_type=payload.leave_type,
                    start_date=payload.start_date,
                    end_date=payload.end_date,
                    reason=payload.reason,
                    actor_id=user["id"],
                    auto_approve=auto_ok,
                )
        return http_call(run)

    @app.post("/api/leave/{leave_id}/decision")
    def leave_decide(leave_id: int, payload: LeaveDecisionIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return staffing.decide_leave(conn, leave_id, payload.decision, actor_id=user["id"])
        return http_call(run)

    @app.get("/api/staff/{user_id}/rates")
    def staff_rates_list(user_id: int, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        with database.session() as conn:
            return {"rates": staffing.list_rate_history(conn, user_id)}

    @app.post("/api/staff/{user_id}/rates", status_code=201)
    def staff_rates_add(user_id: int, payload: StaffRateIn, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return staffing.add_rate_history(
                    conn,
                    staff_id=user_id,
                    effective_from=payload.effective_from,
                    hourly_rate_cents=payload.hourly_rate_cents,
                    super_rate_pct=payload.super_rate_pct,
                    note=payload.note,
                    actor_id=user["id"],
                )
        return http_call(run)

    # ---------- Full Accounting Suite (Chart of Accounts, Bills to Pay, Recurring Invoices, Balance Sheet & Ageing) ----------
    @app.get("/api/accounting/overview")
    def accounting_overview(user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                today_d = business_today(conn)
                cfg = tax_cfg(conn)
                clients = conn.execute(
                    "SELECT id, first_name, last_name, email FROM users WHERE role='family' AND active=1 ORDER BY first_name, last_name"
                ).fetchall()
                b = brand(conn)
                cur = currency_for(conn)
                return {
                    "balance_sheet": accounting.balance_sheet(conn, tax_cfg=cfg, today_d=today_d),
                    "coa": accounting.list_coa(conn),
                    "bills": accounting.list_bills(conn),
                    "recurring": accounting.list_recurring(conn),
                    "recurring_bills": accounting.list_recurring_bills(conn),
                    "opening_balances": accounting.get_opening_balances(conn),
                    "feed_health": reconciliation.feed_health(conn, today_d=today_d),
                    "journals": accounting.list_journals(conn),
                    "inventory": accounting.list_inventory(conn),
                    "projects": accounting.list_projects(conn),
                    "bank_rules": accounting.list_bank_rules(conn),
                    "quotes": accounting.list_quotes(conn),
                    "entities": accounting.list_entities(
                        conn,
                        default_name=b.get("business_name") or cfg.get("legal_name") or "Main Business",
                        tax_number=cfg.get("business_number") or "",
                        currency=cur,
                    ),
                    "clients": [dict(r) for r in clients],
                    "can_pay": user["role"] == "owner",
                    "currency": cur,
                }
        return http_call(run)

    @app.post("/api/accounting/coa", status_code=201)
    def accounting_add_coa(payload: CoaIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.add_coa(conn, payload.model_dump(), user["id"])
        return http_call(run)

    @app.get("/api/accounting/bills")
    def accounting_list_bills(status: str = "", q: str = "", page: int = 0, page_size: int = 50, user: dict = Depends(management)):
        with database.session() as conn:
            rows = accounting.list_bills(conn)
        if status.strip():
            st = status.strip().lower()
            rows = [r for r in rows if (r.get("status") or "").lower() == st or (st == "overdue" and r.get("is_overdue"))]
        if q.strip():
            needle = q.strip().lower()
            rows = [r for r in rows if needle in f"{r.get('supplier_name') or ''} {r.get('bill_number') or ''} {r.get('note') or ''}".lower()]
        total = len(rows)
        clean_size = max(1, min(200, page_size))
        if page >= 1:
            off = (page - 1) * clean_size
            rows = rows[off:off + clean_size]
        return {"bills": rows, "total": total, "page": max(1, page) if page >= 1 else 1, "page_size": clean_size if page >= 1 else max(total, 1)}

    @app.post("/api/accounting/bills", status_code=201)
    def accounting_create_bill(payload: BillIn, request: Request, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return idempotency.run_mutating(
                    conn,
                    request=request,
                    actor_id=user["id"],
                    payload=payload.model_dump(),
                    status_code=201,
                    fn=lambda: accounting.create_bill(conn, payload.model_dump(), user["id"]),
                )
        return http_call(run)

    @app.post("/api/accounting/bills/{bill_id}/approve")
    def accounting_approve_bill(bill_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.approve_bill(conn, bill_id, user["id"])
        return http_call(run)

    @app.get("/api/accounting/recurring-bills")
    def accounting_list_recurring_bills(user: dict = Depends(management)):
        with database.session() as conn:
            return {"recurring_bills": accounting.list_recurring_bills(conn)}

    @app.post("/api/accounting/recurring-bills", status_code=201)
    def accounting_create_recurring_bill(payload: RecurringBillIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.create_recurring_bill(conn, payload.model_dump(), user["id"])
        return http_call(run)

    @app.post("/api/accounting/recurring-bills/{rec_id}/toggle")
    def accounting_toggle_recurring_bill(rec_id: int, payload: RecurringToggleIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.toggle_recurring_bill(conn, rec_id, payload.active, user["id"])
        return http_call(run)

    @app.post("/api/accounting/recurring-bills/run-due")
    def accounting_run_due_recurring_bills(user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.run_due_recurring_bills(conn, today_d=business_today(conn), actor_id=user["id"])
        return http_call(run)

    @app.get("/api/accounting/opening-balances")
    def accounting_get_opening_balances(user: dict = Depends(management)):
        with database.session() as conn:
            return accounting.get_opening_balances(conn)

    @app.post("/api/accounting/opening-balances", status_code=201)
    def accounting_post_opening_balances(payload: OpeningBalancesIn, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return accounting.post_opening_balances(
                    conn,
                    as_of_date=payload.as_of_date,
                    lines=[l.model_dump() for l in payload.lines],
                    actor_id=user["id"],
                )
        return http_call(run)

    @app.post("/api/accounting/bills/{bill_id}/pay")
    def accounting_pay_bill(bill_id: int, payload: BillPayIn, request: Request, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return idempotency.run_mutating(
                    conn,
                    request=request,
                    actor_id=user["id"],
                    payload={"bill_id": bill_id, **payload.model_dump()},
                    fn=lambda: accounting.pay_bill(conn, bill_id, method=payload.method, reference=payload.reference, actor_id=user["id"]),
                )
        return http_call(run)

    @app.delete("/api/accounting/bills/{bill_id}")
    def accounting_void_bill(bill_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.void_bill(conn, bill_id, user["id"])
        return http_call(run)

    @app.post("/api/accounting/recurring", status_code=201)
    def accounting_create_recurring(payload: RecurringIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.create_recurring(conn, payload.model_dump(), user["id"])
        return http_call(run)

    @app.post("/api/accounting/recurring/{rec_id}/toggle")
    def accounting_toggle_recurring(rec_id: int, payload: RecurringToggleIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.toggle_recurring(conn, rec_id, payload.active, user["id"])
        return http_call(run)

    @app.post("/api/accounting/recurring/run-due")
    def accounting_run_due(user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.run_due_recurring(
                    conn,
                    today_d=business_today(conn),
                    tax_cfg=tax_cfg(conn),
                    seller={"business_name": brand(conn)["business_name"]},
                    actor_id=user["id"],
                )
        return http_call(run)

    @app.get("/api/accounting/statements/print")
    def accounting_statements_print(user: dict = Depends(management)):
        with database.session() as conn:
            html = accounting.statements_html(
                conn,
                today_d=business_today(conn),
                brand=brand(conn),
                tax_cfg=tax_cfg(conn),
                currency=currency_for(conn),
            )
        return HTMLResponse(html)

    @app.get("/api/accounting/trial-balance.csv")
    def accounting_trial_balance_csv(user: dict = Depends(management)):
        with database.session() as conn:
            rows = accounting.trial_balance_rows(conn, tax_cfg=tax_cfg(conn), today_d=business_today(conn))
            cur = currency_for(conn)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Code", "Account", "Type", f"Debit ({cur})", f"Credit ({cur})"])
        for r in rows:
            w.writerow([r["code"], r["account"], r["type"], f"{r['debit_cents']/100:.2f}", f"{r['credit_cents']/100:.2f}"])
        return Response(
            buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="trial-balance.csv"'},
        )

    @app.post("/api/accounting/send-overdue-reminders")
    def accounting_send_overdue_reminders(user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.send_overdue_reminders(conn, today_d=business_today(conn), actor_id=user["id"])
        return http_call(run)

    @app.post("/api/accounting/journals", status_code=201)
    def accounting_create_journal(payload: JournalIn, request: Request, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return idempotency.run_mutating(
                    conn,
                    request=request,
                    actor_id=user["id"],
                    payload=payload.model_dump(),
                    status_code=201,
                    fn=lambda: accounting.create_journal(conn, payload.model_dump(), user["id"]),
                )
        return http_call(run)

    @app.post("/api/accounting/journals/{journal_id}/reverse", status_code=201)
    def accounting_reverse_journal(journal_id: int, payload: JournalReverseIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.reverse_journal(
                    conn,
                    journal_id,
                    reverse_date=payload.reverse_date or business_today(conn).isoformat(),
                    reason=payload.reason,
                    actor_id=user["id"],
                )
        return http_call(run)

    @app.post("/api/accounting/inventory", status_code=201)
    def accounting_upsert_inventory(payload: InventoryIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.upsert_inventory(conn, payload.model_dump(), user["id"])
        return http_call(run)

    @app.post("/api/accounting/inventory/{item_id}/adjust")
    def accounting_adjust_inventory(item_id: int, payload: InventoryAdjustIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.adjust_inventory(conn, item_id, payload.delta, user["id"])
        return http_call(run)

    @app.post("/api/accounting/projects", status_code=201)
    def accounting_create_project(payload: ProjectIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.create_project(conn, payload.model_dump(), user["id"])
        return http_call(run)

    @app.post("/api/accounting/auto-tax-vault")
    def accounting_auto_tax_vault(user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return accounting.auto_tax_vault(conn, tax_cfg=tax_cfg(conn), actor_id=user["id"])
        return http_call(run)

    @app.get("/api/accounting/search")
    def accounting_universal_search(q: str = "", user: dict = Depends(management)):
        with database.session() as conn:
            return accounting.universal_search(conn, q)

    @app.post("/api/accounting/bank-rules", status_code=201)
    def accounting_create_bank_rule(payload: BankRuleIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.create_bank_rule(conn, payload.model_dump(), user["id"])
        return http_call(run)

    @app.delete("/api/accounting/bank-rules/{rule_id}")
    def accounting_delete_bank_rule(rule_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.delete_bank_rule(conn, rule_id, user["id"])
        return http_call(run)

    @app.post("/api/accounting/bank-rules/apply")
    def accounting_apply_bank_rules(user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.apply_bank_rules(conn, user["id"])
        return http_call(run)

    @app.post("/api/accounting/fee-split", status_code=201)
    def accounting_fee_split(payload: FeeSplitIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.record_fee_split(conn, payload.model_dump(), user["id"])
        return http_call(run)

    @app.post("/api/accounting/scan-bill")
    def accounting_scan_bill(payload: BillScanIn, user: dict = Depends(management)):
        with database.session() as conn:
            return accounting.scan_bill_text(conn, payload.raw_text)

    @app.post("/api/accounting/quotes", status_code=201)
    def accounting_create_quote(payload: QuoteIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.create_quote(conn, payload.model_dump(), user["id"])
        return http_call(run)

    @app.post("/api/accounting/quotes/{quote_id}/convert")
    def accounting_convert_quote(quote_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.convert_quote_to_invoice(
                    conn,
                    quote_id,
                    today_d=business_today(conn),
                    tax_cfg=tax_cfg(conn),
                    seller={"business_name": brand(conn)["business_name"]},
                    actor_id=user["id"],
                )
        return http_call(run)

    @app.post("/api/accounting/entities", status_code=201)
    def accounting_create_entity(payload: EntityIn, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return accounting.create_entity(conn, payload.model_dump(), user["id"])
        return http_call(run)

    @app.post("/api/accounting/entities/{entity_id}/activate")
    def accounting_activate_entity(entity_id: int, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return accounting.set_active_entity(conn, entity_id, user["id"])
        return http_call(run)

    @app.get("/api/accounting/batch-pay.aba")
    def accounting_batch_pay_aba(user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        with database.session() as conn:
            aba = accounting.generate_aba_batch(conn, brand=brand(conn), today_d=business_today(conn))
        return Response(
            aba,
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="batch-payments.aba"'},
        )

    # ---------- Universal Configuration Center (14 Countries, 5 Industries, Portable JSON Export) ----------
    @app.get("/api/universal-config")
    def universal_config_get(user: dict = Depends(management)):
        with database.session() as conn:
            return universal_config.get_universal_config(conn)

    @app.put("/api/universal-config")
    def universal_config_put(payload: UniversalConfigIn, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return universal_config.apply_universal_config(conn, payload.model_dump(), user["id"])
        return http_call(run)

    @app.get("/api/universal-config/export")
    def universal_config_export(user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        with database.session() as conn:
            bundle = universal_config.export_bundle(conn)
        return Response(
            json.dumps(bundle, indent=2),
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="universal-config.json"'},
        )

    # ---------- Grounded AI Business Copilot + Command Centre Real Analytics ----------
    @app.post("/api/copilot/ask")
    def copilot_ask(payload: CopilotAskIn, user: dict = Depends(management)):
        with database.session() as conn:
            return copilot.ask_copilot(conn, payload.question, user, today_d=business_today(conn), demo_mode=bool(settings.demo))

    @app.get("/api/copilot/actions")
    def copilot_actions_list(user: dict = Depends(management)):
        with database.session() as conn:
            return {"actions": copilot.list_actions(conn, limit=30)}

    @app.post("/api/copilot/actions/{action_id}/approve")
    def copilot_action_approve(action_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return copilot.approve_action(
                    conn,
                    action_id=action_id,
                    actor_id=user["id"],
                    today_d=business_today(conn),
                    tax_cfg=tax_cfg(conn),
                    seller={"business_name": brand(conn)["business_name"]},
                )
        return http_call(run)

    @app.post("/api/copilot/actions/{action_id}/reject")
    def copilot_action_reject(action_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return copilot.reject_action(conn, action_id=action_id, actor_id=user["id"])
        return http_call(run)

    @app.post("/api/copilot/actions/{action_id}/rollback")
    def copilot_action_rollback(action_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return copilot.rollback_action(conn, action_id=action_id, actor_id=user["id"], today_d=business_today(conn))
        return http_call(run)

    def _compute_analytics(conn, *, today: date, basis: str) -> dict:
        clean_basis = "accrual" if basis == "accrual" else "cash"
        months = []
        y, m = today.year, today.month
        for i in range(5, -1, -1):
            mm = m - i
            yy = y
            while mm <= 0:
                mm += 12
                yy -= 1
            m_start = date(yy, mm, 1)
            m_next = (m_start.replace(day=28) + timedelta(days=4)).replace(day=1)
            if clean_basis == "accrual":
                rev_row = conn.execute(
                    "SELECT COALESCE(SUM(amount_cents), 0) AS s FROM invoices "
                    "WHERE voided_at IS NULL AND status <> 'draft' AND issue_date >= ? AND issue_date < ?",
                    (m_start.isoformat(), m_next.isoformat()),
                ).fetchone()
                exp_row = conn.execute(
                    "SELECT (SELECT COALESCE(SUM(amount_cents), 0) FROM expenses WHERE voided_at IS NULL AND spent_on >= ? AND spent_on < ?) + "
                    "(SELECT COALESCE(SUM(amount_cents), 0) FROM supplier_bills WHERE status <> 'void' AND issue_date >= ? AND issue_date < ?) AS s",
                    (m_start.isoformat(), m_next.isoformat(), m_start.isoformat(), m_next.isoformat()),
                ).fetchone()
            else:
                rev_row = conn.execute(
                    "SELECT COALESCE(SUM(CASE WHEN p.kind='refund' THEN -p.amount_cents ELSE p.amount_cents END), 0) AS s "
                    "FROM payments p JOIN invoices i ON i.id=p.invoice_id "
                    "WHERE p.voided_at IS NULL AND i.voided_at IS NULL AND p.received_on >= ? AND p.received_on < ?",
                    (m_start.isoformat(), m_next.isoformat()),
                ).fetchone()
                exp_row = conn.execute(
                    "SELECT COALESCE(SUM(amount_cents), 0) AS s FROM expenses WHERE voided_at IS NULL AND spent_on >= ? AND spent_on < ?",
                    (m_start.isoformat(), m_next.isoformat()),
                ).fetchone()
            months.append({
                "label": m_start.strftime("%b"),
                "month": m_start.strftime("%Y-%m"),
                "revenue_cents": int(rev_row["s"] or 0),
                "expense_cents": int(exp_row["s"] or 0),
                "is_forecast": False,
            })
        cats = [
            {"category": r["category"], "total_cents": int(r["total_cents"] or 0)}
            for r in conn.execute(
                "SELECT COALESCE(category, 'General') AS category, COALESCE(SUM(amount_cents), 0) AS total_cents "
                "FROM expenses WHERE voided_at IS NULL GROUP BY category ORDER BY total_cents DESC LIMIT 6"
            ).fetchall()
        ]
        open_invs = conn.execute(
            """SELECT i.id, COALESCE(NULLIF(i.number,''), 'INV-' || i.id) AS number, i.amount_cents, i.due_date,
                      TRIM(COALESCE(u.first_name,'') || ' ' || COALESCE(u.last_name,'')) AS client_name,
                      COALESCE((SELECT SUM(CASE WHEN p.kind='refund' THEN -p.amount_cents ELSE p.amount_cents END)
                                FROM payments p WHERE p.invoice_id=i.id AND p.voided_at IS NULL), 0) AS paid_cents
               FROM invoices i LEFT JOIN users u ON u.id=i.family_id
               WHERE i.voided_at IS NULL AND i.status IN ('issued','approved')"""
        ).fetchall()
        open_ar = sum(max(0, int(r["amount_cents"] or 0) - int(r["paid_cents"] or 0)) for r in open_invs)
        overdue_list = [
            {
                "id": r["id"],
                "number": r["number"],
                "client_name": r["client_name"] or "Client",
                "due_date": r["due_date"] or "",
                "balance_cents": max(0, int(r["amount_cents"] or 0) - int(r["paid_cents"] or 0)),
            }
            for r in open_invs
            if int(r["amount_cents"] or 0) > int(r["paid_cents"] or 0) and (r["due_date"] or "") < today.isoformat()
        ]
        overdue_cnt = len(overdue_list)
        open_ap = int(conn.execute(
            "SELECT COALESCE(SUM(amount_cents), 0) AS s FROM supplier_bills WHERE status = 'unpaid'"
        ).fetchone()["s"] or 0)
        bills_due_soon = [
            dict(r)
            for r in conn.execute(
                "SELECT id, supplier_name, bill_number, due_date, amount_cents, COALESCE(approval_status,'approved') AS approval_status "
                "FROM supplier_bills WHERE status='unpaid' ORDER BY due_date ASC LIMIT 6"
            ).fetchall()
        ]
        bank_bal = int(conn.execute("SELECT COALESCE(SUM(amount_cents), 0) AS s FROM bank_lines").fetchone()["s"] or 0)
        t_sum = treasury.summary(conn, tax_cfg=tax_cfg(conn))
        cash_at_bank = int(t_sum["net_business_cash_cents"])
        fhealth = reconciliation.feed_health(conn, today_d=today)
        recent_activity = [
            dict(r)
            for r in conn.execute(
                "SELECT id, action, entity_type, entity_id, detail, created_at FROM audit_log ORDER BY id DESC LIMIT 8"
            ).fetchall()
        ]
        payroll_accrued = int(
            conn.execute("SELECT COALESCE(SUM(gross_pay_cents), 0) AS s FROM time_entries WHERE status='closed'").fetchone()["s"] or 0
        )
        clients_cnt = int(conn.execute("SELECT COUNT(*) AS c FROM users WHERE role='family'").fetchone()["c"] or 0)
        bookings_cnt = int(conn.execute(
            "SELECT COUNT(*) AS c FROM bookings WHERE status='booked' AND occurrence_date >= ?",
            (today.isoformat(),),
        ).fetchone()["c"] or 0)
        cfg = universal_config.get_universal_config(conn)
        active_cfg = cfg.get("active", {})
        tax_rate_pct = float(active_cfg.get("tax_rate_bp", 1000)) / 100.0
        if clean_basis == "accrual":
            rev_all = int(conn.execute(
                "SELECT COALESCE(SUM(amount_cents), 0) AS s FROM invoices WHERE voided_at IS NULL AND status <> 'draft'"
            ).fetchone()["s"] or 0)
            exp_all = int(conn.execute(
                "SELECT (SELECT COALESCE(SUM(amount_cents), 0) FROM expenses WHERE voided_at IS NULL) + "
                "(SELECT COALESCE(SUM(amount_cents), 0) FROM supplier_bills WHERE status <> 'void') AS s"
            ).fetchone()["s"] or 0)
        else:
            rev_all = int(conn.execute(
                "SELECT COALESCE(SUM(CASE WHEN p.kind='refund' THEN -p.amount_cents ELSE p.amount_cents END), 0) AS s "
                "FROM payments p JOIN invoices i ON i.id=p.invoice_id WHERE p.voided_at IS NULL AND i.voided_at IS NULL"
            ).fetchone()["s"] or 0)
            exp_all = int(conn.execute("SELECT COALESCE(SUM(amount_cents), 0) AS s FROM expenses WHERE voided_at IS NULL").fetchone()["s"] or 0)
        div = 1.0 + (tax_rate_pct / 100.0) if tax_rate_pct > 0 else 1.0
        est_tax = int(round((rev_all - exp_all) - ((rev_all - exp_all) / div))) if tax_rate_pct > 0 else 0

        # Deterministic Financial Health Score (0-100)
        net_profit = rev_all - exp_all
        margin_pct = (net_profit / rev_all * 100.0) if rev_all > 0 else (100.0 if exp_all == 0 else 0.0)
        s_profit = 30 if margin_pct >= 25 else (22 if margin_pct >= 10 else (12 if margin_pct >= 0 else 4))
        s_cash = 30 if (cash_at_bank + open_ar) >= open_ap * 2 else (20 if (cash_at_bank + open_ar) >= open_ap else 8)
        s_ar = 25 if overdue_cnt == 0 else (16 if overdue_cnt <= 2 else 6)
        lock_date = accounting.get_lock_date(conn)
        s_gov = 15 if lock_date else 10
        health_score = min(100, max(0, s_profit + s_cash + s_ar + s_gov))
        health_grade = "Excellent" if health_score >= 85 else ("Strong" if health_score >= 70 else ("Watch" if health_score >= 50 else "Action Needed"))

        # Cash-Flow Scenario Planning (clearly labelled estimates)
        avg_m_rev = int(round(sum(x["revenue_cents"] for x in months) / max(1, len(months))))
        avg_m_exp = int(round(sum(x["expense_cents"] for x in months) / max(1, len(months))))
        base_30 = cash_at_bank + open_ar - open_ap
        scenarios = {
            "conservative": {
                "label": "Conservative (−15% inflow, +10% cost)",
                "net_30d_cents": cash_at_bank + int(round(open_ar * 0.85)) - int(round(open_ap * 1.10)),
                "net_90d_cents": cash_at_bank + int(round((open_ar + avg_m_rev * 2) * 0.85)) - int(round((open_ap + avg_m_exp * 2) * 1.10)),
            },
            "base": {
                "label": "Base Case (current ledger trend)",
                "net_30d_cents": base_30,
                "net_90d_cents": base_30 + (avg_m_rev - avg_m_exp) * 2,
            },
            "growth": {
                "label": "Growth (+15% inflow, −5% cost)",
                "net_30d_cents": cash_at_bank + int(round(open_ar * 1.15)) - int(round(open_ap * 0.95)),
                "net_90d_cents": cash_at_bank + int(round((open_ar + avg_m_rev * 2) * 1.15)) - int(round((open_ap + avg_m_exp * 2) * 0.95)),
            },
        }

        # Prioritised Action & Approval Queue (grounded in real DB records)
        action_queue = []
        if overdue_cnt > 0:
            action_queue.append({
                "severity": "high",
                "dept": "risk",
                "title": f"{overdue_cnt} overdue invoice(s) awaiting collection",
                "detail": f"Total open receivables: ${open_ar / 100:,.2f}",
                "view": "finance",
            })
        if fhealth["open_count"] > 0 or fhealth["stale"]:
            action_queue.append({
                "severity": "medium",
                "dept": "banking",
                "title": f"Reconciliation: {fhealth['open_count']} open line(s)",
                "detail": fhealth["stale_reason"] or f"{fhealth['match_rate_pct']}% reconciled",
                "view": "exceptions",
            })
        if open_ap > 0:
            action_queue.append({
                "severity": "medium",
                "dept": "expenses",
                "title": f"Unpaid supplier bills totalling ${open_ap / 100:,.2f}",
                "detail": "Review approvals or export ABA batch payment file",
                "view": "bills",
            })
        low_stock_cnt = int(conn.execute(
            "SELECT COUNT(*) AS c FROM inventory_items WHERE active=1 AND qty_on_hand <= reorder_level"
        ).fetchone()["c"] or 0)
        if low_stock_cnt > 0:
            action_queue.append({
                "severity": "medium",
                "dept": "inventory",
                "title": f"{low_stock_cnt} inventory SKU(s) at or below reorder level",
                "detail": "Create Purchase Orders in Operations",
                "view": "pos",
            })
        if not lock_date:
            action_queue.append({
                "severity": "info",
                "dept": "accounting",
                "title": "No accounting period lock date set",
                "detail": "Lock prior periods in Settings to protect closed books",
                "view": "settings",
            })

        currency = active_cfg.get("currency") or "AUD"
        sym = "$" if currency in {"AUD", "USD", "CAD", "NZD", "SGD"} else ("£" if currency == "GBP" else ("€" if currency == "EUR" else currency + " "))
        return {
            "basis": clean_basis,
            "statement_date": today.isoformat(),
            "as_of": now_iso(),
            "demo_mode": bool(settings.demo),
            "currency": currency,
            "months": months,
            "categories": cats,
            "feed_health": fhealth,
            "overdue_invoices": overdue_list[:6],
            "bills_due_soon": bills_due_soon,
            "recent_activity": recent_activity,
            "health": {
                "score": health_score,
                "grade": health_grade,
                "breakdown": [
                    {"label": "Profitability", "score": s_profit, "max": 30},
                    {"label": "Cash Buffer", "score": s_cash, "max": 30},
                    {"label": "Receivables", "score": s_ar, "max": 25},
                    {"label": "Governance", "score": s_gov, "max": 15},
                ],
            },
            "scenarios": scenarios,
            "action_queue": action_queue,
            "kpis": {
                "revenue_cents": rev_all,
                "expenses_cents": exp_all,
                "net_profit_cents": net_profit,
                "cash_at_bank_cents": cash_at_bank,
                "bank_balance_cents": bank_bal,
                "open_ar_cents": open_ar,
                "open_ap_cents": open_ap,
                "overdue_count": overdue_cnt,
                "est_tax_cents": est_tax,
                "payroll_accrued_cents": payroll_accrued,
                "active_clients": clients_cnt,
                "upcoming_bookings": bookings_cnt,
                "forecast_30d_net_cents": base_30,
            },
            "tax_name": active_cfg.get("tax_label") or "GST",
            "currency_symbol": sym,
        }

    @app.get("/api/analytics/overview")
    def analytics_overview(fy: str = "", basis: str = "cash", user: dict = Depends(management)):
        """Return real historical monthly revenue vs expenses (cash or accrual), categories, and 30d forecast."""
        with database.session() as conn:
            return _compute_analytics(conn, today=business_today(conn), basis=basis)

    @app.get("/api/analytics/export.csv")
    def analytics_export_csv(basis: str = "cash", user: dict = Depends(management)):
        with database.session() as conn:
            data = _compute_analytics(conn, today=business_today(conn), basis=basis)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Month", "Basis", "Revenue", "Expenses", "Net Profit"])
        for mo in data["months"]:
            rev = mo["revenue_cents"] / 100.0
            exp = mo["expense_cents"] / 100.0
            w.writerow([mo["month"], data["basis"], f"{rev:.2f}", f"{exp:.2f}", f"{rev - exp:.2f}"])
        return Response(
            buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="financial-overview-{data["basis"]}.csv"'},
        )


    # ---------- Accounting Engine V9: Fixed Assets, Lock Dates, Purchase Orders, Automation Centre ----------
    @app.get("/api/accounting/advanced")
    def accounting_advanced_get(user: dict = Depends(management)):
        with database.session() as conn:
            return {
                "lock_date": accounting.get_lock_date(conn),
                "fixed_assets": accounting.list_fixed_assets(conn),
                "purchase_orders": accounting.list_purchase_orders(conn),
                "automations": accounting.list_automations(conn),
                "automation_runs": accounting.list_automation_runs(conn, limit=15),
                "accountant_access": accounting.list_accountant_access(conn) if user["role"] == "owner" else [],
                "loyalty": accounting.list_loyalty(conn),
            }

    @app.put("/api/accounting/lock-date")
    def accounting_set_lock_date(payload: LockDateIn, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return accounting.set_lock_date(conn, payload.lock_date, user["id"])
        return http_call(run)

    @app.post("/api/accounting/fixed-assets", status_code=201)
    def accounting_create_asset(payload: FixedAssetIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.create_fixed_asset(conn, payload.model_dump(), user["id"])
        return http_call(run)

    @app.post("/api/accounting/fixed-assets/{asset_id}/depreciate")
    def accounting_depreciate_asset(asset_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.post_asset_depreciation(conn, asset_id, business_today(conn), user["id"])
        return http_call(run)

    @app.post("/api/accounting/purchase-orders", status_code=201)
    def accounting_create_po(payload: PurchaseOrderIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.create_purchase_order(conn, payload.model_dump(), user["id"])
        return http_call(run)

    @app.post("/api/accounting/purchase-orders/{po_id}/convert")
    def accounting_convert_po(po_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.convert_po_to_bill(conn, po_id, business_today(conn), user["id"])
        return http_call(run)

    @app.put("/api/accounting/automations/{rule_id}")
    def accounting_toggle_automation(rule_id: int, payload: AutomationToggleIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.toggle_automation(conn, rule_id, payload.enabled, user["id"])
        return http_call(run)

    @app.post("/api/accounting/automations/{rule_id}/run")
    def accounting_run_automation(rule_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.run_automation_now(conn, rule_id, business_today(conn), user["id"])
        return http_call(run)


    # ---------- V10: Year-End Closing Wizard, Accountant Read-Only Role, Loyalty & Quote Signatures ----------
    @app.post("/api/accounting/year-end-close")
    def accounting_year_end_close(payload: YearEndCloseIn, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return accounting.year_end_close(
                    conn, close_date=payload.close_date, fy_label=payload.fy_label, actor_id=user["id"]
                )
        return http_call(run)

    @app.get("/api/accounting/accountant-access")
    def accounting_list_accountants(user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        with database.session() as conn:
            return {"access": accounting.list_accountant_access(conn)}

    @app.post("/api/accounting/accountant-access", status_code=201)
    def accounting_grant_accountant(payload: AccountantAccessIn, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return accounting.grant_accountant_access(conn, payload.model_dump(), user["id"])
        return http_call(run)

    @app.delete("/api/accounting/accountant-access/{access_id}")
    def accounting_revoke_accountant(access_id: int, user: dict = Depends(management)):
        if user["role"] != "owner":
            raise HTTPException(403, t("error.ownerOnly"))
        def run():
            with database.session() as conn:
                return accounting.revoke_accountant_access(conn, access_id, user["id"])
        return http_call(run)

    @app.get("/api/accounting/accountant-pack")
    def accounting_readonly_pack(token: str = ""):
        """Read-only financial export pack for invited external accountants (token-verified)."""
        def run():
            with database.session() as conn:
                rec = accounting.verify_accountant_token(conn, token)
                today_d = business_today(conn)
                return {
                    "read_only": True,
                    "accountant": {"name": rec["accountant_name"], "firm": rec["firm_name"], "email": rec["email"]},
                    "as_of": today_d.isoformat(),
                    "lock_date": accounting.get_lock_date(conn),
                    "balance_sheet": accounting.balance_sheet(conn, tax_cfg=tax_cfg(conn), today_d=today_d),
                    "chart_of_accounts": accounting.list_coa(conn),
                    "fixed_assets": accounting.list_fixed_assets(conn),
                }
        return http_call(run)

    @app.get("/api/loyalty")
    def loyalty_get(user: dict = Depends(management)):
        with database.session() as conn:
            return accounting.list_loyalty(conn)

    @app.post("/api/loyalty/award", status_code=201)
    def loyalty_award(payload: LoyaltyAwardIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.record_loyalty_points(
                    conn,
                    family_id=payload.family_id,
                    points_delta=payload.points_delta,
                    reason=payload.reason,
                    actor_id=user["id"],
                )
        return http_call(run)

    @app.post("/api/accounting/quotes/{quote_id}/sign")
    def accounting_sign_quote(quote_id: int, payload: QuoteSignIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.sign_quote(
                    conn,
                    quote_id=quote_id,
                    signer_name=payload.signer_name,
                    signature_data=payload.signature_data,
                    actor_id=user["id"],
                )
        return http_call(run)


    # ---------- V11: Automation Execution History & Connected Booking -> Invoice Workflow ----------
    @app.get("/api/accounting/automations/history")
    def accounting_automation_history(user: dict = Depends(management)):
        with database.session() as conn:
            return {"runs": accounting.list_automation_runs(conn, limit=30)}

    @app.post("/api/bookings/{booking_id}/invoice", status_code=201)
    def booking_convert_to_invoice(booking_id: int, payload: BookingInvoiceIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                return accounting.convert_booking_to_invoice(
                    conn,
                    booking_id=booking_id,
                    amount_cents=payload.amount_cents,
                    today_d=business_today(conn),
                    actor_id=user["id"],
                )
        return http_call(run)
