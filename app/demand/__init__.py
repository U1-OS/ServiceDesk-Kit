"""Features ranked highest by customer demand research (Nov 2026): bill visits, standing bookings and memberships,
online card payments through the owner's own Stripe, quotes with e-signature, signed waivers, gift vouchers and
promo codes, close-a-day, and owner reports.

Everything lives in this package. `register()` adds the routes and tables to the app made in `app.main`.
"""
from __future__ import annotations

import html
import json
from datetime import date, timedelta

from fastapi import Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from .. import booking as booking_service
from .. import documents
from ..brandkit import render as brand_render
from .. import intake as intake_service
from .. import invoicing
from .. import mailer as mailer_service
from ..db import audit
from ..errors import PortalError
from ..i18n import get_locale, t
from ..payments import reject_card_material
from ..security import now_iso
from ..xero import XeroError, XeroNotConfigured
from . import billing, quotes, reports, schema, series, signatures, stripe_checkout, vouchers

DAY = r"^\d{4}-\d{2}-\d{2}$"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class BillRunIn(Strict):
    through: str = Field(pattern=DAY)
    include: str = Field(default="attended", pattern=r"^(attended|scheduled)$")
    family_ids: list[int] = Field(default_factory=list, max_length=500)
    approve: bool = False


class PlanIn(Strict):
    family_id: int
    name: str = Field(min_length=2, max_length=120)
    amount_cents: int = Field(gt=0, le=10_000_000)
    taxable: bool = True
    cadence: str = Field(pattern=r"^(week|month)$")
    every_n: int = Field(default=1, ge=1, le=12)
    first_bill_on: str = Field(pattern=DAY)
    ends_on: str = Field(default="", pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    sessions_per_cycle: int = Field(default=0, ge=0, le=100)
    auto_send: bool = False


class StatusIn(Strict):
    status: str = Field(pattern=r"^(active|paused|ended)$")


class SeriesIn(Strict):
    participant_id: int
    class_id: int
    every_weeks: int = Field(default=1, ge=1, le=8)
    start_date: str = Field(default="", pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    end_date: str = Field(default="", pattern=r"^(\d{4}-\d{2}-\d{2})?$")


class SeriesEndIn(Strict):
    from_date: str = Field(default="", pattern=r"^(\d{4}-\d{2}-\d{2})?$")


class CloseDayIn(Strict):
    date: str = Field(pattern=DAY)
    action: str = Field(pattern=r"^(cancel|move)$")
    note: str = Field(default="", max_length=800)


class SignIn(Strict):
    name: str = Field(min_length=2, max_length=120)
    method: str = Field(pattern=r"^(typed|drawn)$")
    image: str = Field(default="", max_length=signatures.MAX_IMAGE)
    agree: bool


class QuoteLineIn(Strict):
    description: str = Field(min_length=2, max_length=200)
    quantity: float = Field(default=1, gt=0, le=1000)
    unit_cents: int = Field(ge=0, le=10_000_000)
    taxable: bool = True
    optional: bool = False
    selected: bool = False


class QuoteIn(Strict):
    family_id: int
    title: str = Field(min_length=2, max_length=160)
    notes: str = Field(default="", max_length=2000)
    valid_days: int = Field(default=30, ge=1, le=365)
    lines: list[QuoteLineIn] = Field(min_length=1, max_length=40)


class AcceptIn(SignIn):
    selected_line_ids: list[int] = Field(default_factory=list, max_length=40)


class VoucherIn(Strict):
    kind: str = Field(pattern=r"^(gift|promo)$")
    label: str = Field(default="", max_length=120)
    code: str = Field(default="", max_length=24)
    value_cents: int = Field(default=0, ge=0, le=1_000_000)
    percent_off: int = Field(default=0, ge=0, le=100)
    amount_off_cents: int = Field(default=0, ge=0, le=1_000_000)
    max_uses: int = Field(default=0, ge=0, le=100_000)
    expires_on: str = Field(default="", pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    family_id: int | None = None
    recipient_name: str = Field(default="", max_length=120)
    recipient_email: str = Field(default="", max_length=254)
    message: str = Field(default="", max_length=500)
    sell: bool = False


class CodeIn(Strict):
    code: str = Field(min_length=3, max_length=40)
    invoice_id: int | None = None
    booking_id: int | None = None


class GiftCheckoutIn(Strict):
    amount_cents: int = Field(ge=1000, le=100_000)
    buyer_name: str = Field(min_length=2, max_length=120)
    buyer_email: str = Field(min_length=3, max_length=254)
    recipient_name: str = Field(default="", max_length=120)
    recipient_email: str = Field(default="", max_length=254)
    message: str = Field(default="", max_length=500)


class DepositTokenIn(Strict):
    token: str = Field(min_length=10, max_length=200)


def _email_ok(value: str) -> bool:
    value = (value or "").strip()
    return value.count("@") == 1 and not value.startswith("@") and not value.endswith("@") and " " not in value


def register(app, *, settings, database, session_user, management, staff_or_management, http_call, tax_cfg, business_today,
             brand, currency_for, own_invoice, invoice_email, deliver_due, visible_participant, region_settings) -> None:
    stripe = stripe_checkout.StripeConfig()
    settings.stripe_checkout_enabled = stripe.enabled
    app.state.stripe = stripe
    app.state.stripe_post = stripe_checkout.default_post
    tick_hooks = getattr(app.state, "tick_hooks", [])
    approved_hooks = getattr(app.state, "invoice_approved_hooks", [])
    app.state.tick_hooks = tick_hooks
    app.state.invoice_approved_hooks = approved_hooks

    original_init = database.init

    def init_with_demand():
        original_init()
        schema.ensure(database)

    database.init = init_with_demand

    def money_fn(conn):
        currency = currency_for(conn)
        return lambda cents: documents.money(int(cents), currency)

    def base_url(request: Request | None) -> str:
        if settings.public_url:
            return settings.public_url
        if request is not None:
            return str(request.base_url).rstrip("/")
        return ""

    def pay_link(invoice_id: int) -> str:
        if not settings.public_url:
            return ""
        return f"{settings.public_url}/pay/{invoice_id}?k={stripe_checkout.pay_token(settings.session_secret, invoice_id)}"

    def attach_card_link(conn, invoice_id: int) -> None:
        """When Stripe is on, an approved invoice gets a 'pay by card' link unless the owner set one already."""
        if not stripe.enabled:
            return
        url = pay_link(invoice_id)
        if not url:
            return
        conn.execute(
            """INSERT INTO invoice_payments(invoice_id,payment_url,payment_note,created_at) VALUES(?,?,?,?)
               ON CONFLICT(invoice_id) DO UPDATE SET payment_url=excluded.payment_url
               WHERE invoice_payments.payment_url=''""",
            (invoice_id, url, "", now_iso()),
        )

    approved_hooks.append(attach_card_link)

    def approve_and_send(conn, invoice_id: int, actor_id: int = 0) -> dict:
        result = invoicing.approve(conn, invoice_id, actor_id=actor_id, cfg=tax_cfg(conn),
                                   seller={"business_name": brand(conn)["business_name"]}, today=business_today(conn))
        for hook in approved_hooks:
            hook(conn, invoice_id)
        row = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
        item = own_invoice(conn, {"role": "owner", "id": 0}, invoice_id)
        family = conn.execute("SELECT id, email, first_name, last_name FROM users WHERE id=?", (row["family_id"],)).fetchone()
        try:
            pushed = app.state.xero.push_approved_invoice({**dict(row), **item}, dict(family))
        except (XeroNotConfigured, XeroError):
            pushed = {"provider": None, "provider_id": None, "provider_status": "not_sent"}
        conn.execute(
            "UPDATE invoices SET status='issued', sent_at=?, provider=?, provider_id=?, provider_contact_id=? WHERE id=?",
            (now_iso(), pushed["provider"], pushed["provider_id"], pushed.get("contact_id"), invoice_id),
        )
        invoice_email(conn, own_invoice(conn, {"role": "owner", "id": 0}, invoice_id), kind="invoice")
        return result

    def demand_tick(conn) -> dict:
        today = business_today(conn)
        booked = series.top_up(conn, settings, today=today)
        billed = billing.bill_due_plans(conn, today=today, cfg=tax_cfg(conn), approve_and_send=approve_and_send)
        return {"series_booked": len([row for row in booked if row["booking_id"]]), "plans_billed": len(billed)}

    tick_hooks.append(demand_tick)

    def is_manager(user: dict) -> bool:
        return user["role"] in {"owner", "manager"}

    def client_ip(request: Request) -> str:
        return request.client.host if request.client else ""

    # ---------- bill visits ----------

    @app.post("/api/bookings/{booking_id}/invoice")
    def invoice_visit(booking_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                created = billing.invoice_visit(conn, booking_id, actor_id=user["id"], cfg=tax_cfg(conn))
                audit(conn, user["id"], "invoice_visit", "booking", booking_id, str(created["id"]))
                return created
        return http_call(run)

    @app.get("/api/billing/unbilled")
    def get_unbilled(through: str = "", include: str = "attended", user: dict = Depends(management)):
        with database.session() as conn:
            day = through or business_today(conn).isoformat()
            groups = billing.unbilled(conn, through=day, include="scheduled" if include == "scheduled" else "attended")
        return {"through": day, "clients": groups}

    @app.post("/api/billing/run")
    def run_billing(payload: BillRunIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                made = billing.run(conn, through=payload.through, include=payload.include, family_ids=payload.family_ids or None,
                                   actor_id=user["id"], cfg=tax_cfg(conn))
                if payload.approve:
                    for item in made:
                        approve_and_send(conn, item["id"], user["id"])
                        item["status"] = "issued"
                    deliver_due(conn)
                audit(conn, user["id"], "billing_run", "invoice", None, f"{len(made)} through {payload.through}")
                return {"invoices": made}
        return http_call(run)

    # ---------- memberships / repeat billing ----------

    @app.get("/api/plans")
    def get_plans(user: dict = Depends(session_user)):
        if user["role"] == "staff":
            raise HTTPException(403, t("error.invoicesLimited"))
        with database.session() as conn:
            rows = billing.list_plans(conn, None if is_manager(user) else user["id"])
        return {"plans": rows}

    @app.post("/api/plans")
    def post_plan(payload: PlanIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                row = billing.create_plan(conn, actor_id=user["id"], **payload.model_dump())
                audit(conn, user["id"], "create_plan", "billing_plan", row["id"])
                return row
        return http_call(run)

    @app.post("/api/plans/{plan_id}/status")
    def plan_status(plan_id: int, payload: StatusIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                row = billing.set_plan_status(conn, plan_id, payload.status)
                audit(conn, user["id"], "plan_status", "billing_plan", plan_id, payload.status)
                return row
        return http_call(run)

    @app.post("/api/plans/run")
    def run_plans(user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                made = billing.bill_due_plans(conn, today=business_today(conn), cfg=tax_cfg(conn),
                                              approve_and_send=lambda c, i: approve_and_send(c, i, user["id"]))
                deliver_due(conn)
                audit(conn, user["id"], "run_plans", "billing_plan", None, str(len(made)))
                return {"billed": made}
        return http_call(run)

    # ---------- standing bookings ----------

    @app.get("/api/series")
    def get_series(user: dict = Depends(session_user)):
        with database.session() as conn:
            if user["role"] == "staff":
                raise HTTPException(403, t("error.management"))
            rows = series.list_series(conn, family_id=None if is_manager(user) else user["id"])
        return {"series": rows}

    @app.post("/api/series")
    def post_series(payload: SeriesIn, user: dict = Depends(session_user)):
        def run():
            with database.session() as conn:
                participant = visible_participant(conn, user, payload.participant_id)
                if not participant or user["role"] == "staff":
                    raise PortalError(404, t("error.personMissing"))
                if user["role"] == "family":
                    intake_service.require_intake(conn, participant["family_id"])
                made = series.create_series(conn, settings, participant=participant, class_id=payload.class_id,
                                            every_weeks=payload.every_weeks, start_date=payload.start_date, end_date=payload.end_date,
                                            actor_id=user["id"], today=business_today(conn))
                delivery = deliver_due(conn)
                audit(conn, user["id"], "create_series", "booking_series", made["id"], str(len(made["booked"])))
                made["delivery"] = delivery["delivery"]
                return made
        return http_call(run)

    @app.post("/api/series/{series_id}/end")
    def end_series(series_id: int, payload: SeriesEndIn, user: dict = Depends(session_user)):
        def run():
            with database.session() as conn:
                if user["role"] == "staff":
                    raise PortalError(403, t("error.management"))
                result = series.end_series(conn, settings, series_id, user=user, from_date=payload.from_date, today=business_today(conn))
                deliver_due(conn)
                audit(conn, user["id"], "end_series", "booking_series", series_id, str(result["released"]))
                return result
        return http_call(run)

    @app.post("/api/close-day")
    def close_day(payload: CloseDayIn, user: dict = Depends(management)):
        def run():
            reject_card_material(payload.note)
            with database.session() as conn:
                result = series.close_day(conn, settings, day=payload.date, action=payload.action, note=payload.note, user=user,
                                          today=business_today(conn))
                result["delivery"] = deliver_due(conn)["delivery"]
                audit(conn, user["id"], "close_day", "portal", None, f"{payload.date} {payload.action}")
                return result
        return http_call(run)

    # ---------- signed waivers ----------

    def waiver_doc(conn) -> dict | None:
        template = intake_service.active_template(conn)
        if not template or not (template.get("waiver_text") or "").strip():
            return None
        return {"id": template["id"], "title": template["title"], "text": template["waiver_text"].strip()}

    @app.get("/api/waiver")
    def get_waiver(user: dict = Depends(session_user)):
        with database.session() as conn:
            doc = waiver_doc(conn)
            signed = None
            if doc and user["role"] == "family":
                row = signatures.for_doc(conn, "waiver", doc["id"], user["id"])
                if row and row["document_hash"] == signatures.digest(f"{doc['title']}\n\n{doc['text']}"):
                    signed = signatures.summary(row)
        return {"waiver": doc, "signature": signed}

    @app.post("/api/waiver/sign")
    def sign_waiver(payload: SignIn, request: Request, user: dict = Depends(session_user)):
        if user["role"] != "family":
            raise HTTPException(403, t("error.intakeOwn"))

        def run():
            if not payload.agree:
                raise PortalError(400, t("demand.sign.consent"))
            with database.session() as conn:
                doc = waiver_doc(conn)
                if not doc:
                    raise PortalError(404, t("demand.sign.noWaiver"))
                saved = signatures.record(conn, doc_type="waiver", doc_id=doc["id"], family_id=user["id"], name=payload.name,
                                          method=payload.method, image=payload.image, text=f"{doc['title']}\n\n{doc['text']}",
                                          ip=client_ip(request), agent=request.headers.get("user-agent", ""))
                audit(conn, user["id"], "sign_waiver", "signature", saved["id"])
                return saved
        return http_call(run)

    @app.get("/api/signatures")
    def list_signatures(user: dict = Depends(staff_or_management)):
        with database.session() as conn:
            return {"signatures": signatures.list_all(conn)}

    @app.get("/signatures/{signature_id}/print", response_class=HTMLResponse)
    def print_signature(signature_id: int, user: dict = Depends(session_user)):
        with database.session() as conn:
            row = conn.execute(
                "SELECT s.*, u.email, u.first_name, u.last_name FROM signatures s JOIN users u ON u.id=s.family_id WHERE s.id=?", (signature_id,)
            ).fetchone()
            kit = brand(conn)
            tax_label = tax_cfg(conn).get("business_number_label", "")
        if not row or (user["role"] == "family" and row["family_id"] != user["id"]):
            raise HTTPException(404, t("error.notFound"))
        methods = {"typed": t("demand.sign.typed"), "drawn": t("demand.sign.drawn")}
        mark = (f'<img class="sig" alt="" src="{html.escape(row["image_data"])}">' if row["method"] == "drawn"
                else f'<p class="typed">{html.escape(row["signer_name"])}</p>')
        body = f"""<!doctype html><html lang="{html.escape(get_locale())}"><head><meta charset="utf-8"><title>{html.escape(t('demand.sign.certificate'))}</title>
<meta name="viewport" content="width=device-width, initial-scale=1"><style>
body{{font:15px/1.55 Inter,system-ui,sans-serif;color:#0b0d12;max-width:760px;margin:40px auto;padding:0 24px}}
h1{{font:600 28px/1.1 'Space Grotesk',Inter,sans-serif;letter-spacing:-.02em;margin:0 0 4px}}.micro{{color:#5b6070;font-size:13px}}
pre{{white-space:pre-wrap;font:14px/1.6 Inter,system-ui,sans-serif;background:#f6f7fb;border:1px solid #e3e6ef;border-radius:12px;padding:16px}}
.sig{{max-width:320px;max-height:120px;border-bottom:1px solid #c9cdd8}}.typed{{font:italic 34px/1.2 'Brush Script MT',cursive;margin:8px 0;border-bottom:1px solid #c9cdd8;display:inline-block;padding:0 12px}}
dl{{display:grid;grid-template-columns:max-content 1fr;gap:6px 16px;font-size:13px}}dt{{color:#5b6070}}dd{{margin:0;word-break:break-all}}
@media print{{body{{margin:0}}}}</style>{brand_render.head_tags(kit)}</head><body>
{brand_render.masthead(kit, tax_label)}<h1>{html.escape(t('demand.sign.certificate'))}</h1>
<p class="micro">{html.escape(t('demand.sign.certificateBody'))}</p><pre>{html.escape(row['document_text'])}</pre>{mark}
<dl><dt>{html.escape(t('demand.sign.signer'))}</dt><dd>{html.escape(row['signer_name'])} · {html.escape(row['email'])}</dd>
<dt>{html.escape(t('demand.sign.when'))}</dt><dd>{html.escape(row['signed_at'])}</dd>
<dt>{html.escape(t('demand.sign.how'))}</dt><dd>{html.escape(methods.get(row['method'], row['method']))}</dd>
<dt>SHA-256</dt><dd>{html.escape(row['document_hash'])}</dd>
<dt>IP</dt><dd>{html.escape(row['ip_address'])}</dd><dt>{html.escape(t('demand.sign.device'))}</dt><dd>{html.escape(row['user_agent'])}</dd></dl>
{brand_render.footer(kit)}</body></html>"""
        return HTMLResponse(body, headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})

    # ---------- quotes ----------

    def quote_email(conn, quote: dict) -> str:
        if not quote.get("email"):
            return ""
        money = money_fn(conn)
        business = brand(conn)["business_name"]
        lines = [t("demand.quote.mailBody", business=business, number=quote["number"], title=quote["title"],
                   total=money(quote["amount_cents"]), until=quote["valid_until"])]
        if settings.public_url:
            lines.append(t("demand.quote.mailLink", url=settings.public_url))
        from .. import mailer as mailer_service
        mailer_service.enqueue(conn, channel="email", kind="quote", to_address=quote["email"],
                               subject=t("mail.subject.quote", number=quote["number"], business=business),
                               body="\n".join(lines), booking_id=None, scheduled_for=now_iso())
        return quote["email"]

    @app.get("/api/quotes")
    def get_quotes(user: dict = Depends(session_user)):
        if user["role"] == "staff":
            raise HTTPException(403, t("error.invoicesLimited"))
        with database.session() as conn:
            today = business_today(conn)
            rows = quotes.list_quotes(conn, family_id=None if is_manager(user) else user["id"], today=today)
        return {"quotes": rows}

    @app.get("/api/quotes/{quote_id}")
    def get_quote(quote_id: int, user: dict = Depends(session_user)):
        def run():
            with database.session() as conn:
                item = quotes.detail(conn, quote_id, cfg=tax_cfg(conn), today=business_today(conn))
                if user["role"] == "staff" or (user["role"] == "family" and (item["family_id"] != user["id"] or item["status"] == "draft")):
                    raise PortalError(404, t("demand.quote.missing"))
                return item
        return http_call(run)

    @app.post("/api/quotes")
    def post_quote(payload: QuoteIn, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                item = quotes.create(conn, family_id=payload.family_id, title=payload.title, notes=payload.notes, valid_days=payload.valid_days,
                                     lines=[line.model_dump() for line in payload.lines], actor_id=user["id"], cfg=tax_cfg(conn),
                                     today=business_today(conn))
                audit(conn, user["id"], "create_quote", "quote", item["id"], item["number"])
                return item
        return http_call(run)

    @app.post("/api/quotes/{quote_id}/send")
    def send_quote(quote_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                row = quotes.mark_sent(conn, quote_id)
                emailed = quote_email(conn, row)
                delivery = deliver_due(conn)
                audit(conn, user["id"], "send_quote", "quote", quote_id)
                return {"id": quote_id, "status": "sent", "emailed_to": emailed, "delivery": delivery["delivery"]}
        return http_call(run)

    @app.post("/api/quotes/{quote_id}/accept")
    def accept_quote(quote_id: int, payload: AcceptIn, request: Request, user: dict = Depends(session_user)):
        if user["role"] != "family":
            raise HTTPException(403, t("demand.quote.clientOnly"))

        def run():
            if not payload.agree:
                raise PortalError(400, t("demand.sign.consent"))
            with database.session() as conn:
                result = quotes.accept(conn, quote_id, family_id=user["id"], selected_ids=payload.selected_line_ids, name=payload.name,
                                       method=payload.method, image=payload.image, ip=client_ip(request),
                                       agent=request.headers.get("user-agent", ""), cfg=tax_cfg(conn), today=business_today(conn),
                                       money=money_fn(conn))
                audit(conn, user["id"], "accept_quote", "quote", quote_id)
                return result
        return http_call(run)

    @app.post("/api/quotes/{quote_id}/decline")
    def decline_quote(quote_id: int, user: dict = Depends(session_user)):
        if user["role"] != "family":
            raise HTTPException(403, t("demand.quote.clientOnly"))

        def run():
            with database.session() as conn:
                result = quotes.decline(conn, quote_id, family_id=user["id"])
                audit(conn, user["id"], "decline_quote", "quote", quote_id)
                return result
        return http_call(run)

    @app.post("/api/quotes/{quote_id}/convert")
    def convert_quote(quote_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                result = quotes.convert(conn, quote_id, actor_id=user["id"], cfg=tax_cfg(conn), today=business_today(conn))
                audit(conn, user["id"], "convert_quote", "quote", quote_id, str(result["invoice_id"]))
                return result
        return http_call(run)

    @app.get("/quotes/{quote_id}/print", response_class=HTMLResponse)
    def print_quote(quote_id: int, user: dict = Depends(session_user)):
        def run():
            with database.session() as conn:
                item = quotes.detail(conn, quote_id, cfg=tax_cfg(conn), today=business_today(conn))
                if user["role"] == "staff" or (user["role"] == "family" and (item["family_id"] != user["id"] or item["status"] == "draft")):
                    raise PortalError(404, t("demand.quote.missing"))
                money = money_fn(conn)
                business = brand(conn)
                cfg = tax_cfg(conn)
            esc = html.escape
            rows = "".join(
                f"<tr class='{'opt' if line['optional'] else ''} {'' if line['selected'] else 'off'}'><td>{esc(line['description'])}"
                f"{'<small>' + esc(t('demand.quote.optional')) + '</small>' if line['optional'] else ''}</td>"
                f"<td class='n'>{line['quantity_x100'] / 100:g}</td><td class='n'>{esc(money(line['unit_cents']))}</td><td class='n'>{esc(money(line['line_cents']))}</td></tr>"
                for line in item["lines"])
            tax_line = f"<p class='micro'>{esc(t('demand.quote.taxIncluded', label=cfg['tax_label'], amount=money(item['tax_cents'])))}</p>" if item["tax_cents"] else ""
            signed = item.get("signature")
            sign_line = f"<p class='micro'>{esc(t('demand.quote.signedBy', name=signed['signer_name'], when=signed['signed_at'][:16].replace('T', ' ')))}</p>" if signed else ""
            return f"""<!doctype html><html lang="{esc(get_locale())}"><head><meta charset="utf-8"><title>{esc(item['number'])}</title>
<meta name="viewport" content="width=device-width, initial-scale=1"><style>
body{{font:15px/1.5 Inter,system-ui,sans-serif;color:#0b0d12;max-width:820px;margin:40px auto;padding:0 24px}}
.top{{display:flex;justify-content:space-between;gap:24px;align-items:flex-start;border-bottom:3px solid var(--brand);padding-bottom:16px}}
h1{{font:600 34px/1 'Space Grotesk',Inter,sans-serif;letter-spacing:-.03em;margin:0}}.micro{{color:#5b6070;font-size:13px}}
table{{width:100%;border-collapse:collapse;margin:24px 0}}th,td{{padding:10px 8px;border-bottom:1px solid #e3e6ef;text-align:left;vertical-align:top}}
th{{font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:#5b6070}}.n{{text-align:right;font-variant-numeric:tabular-nums}}
td small{{display:block;color:var(--brand-ink);font-size:11px;text-transform:uppercase;letter-spacing:.06em}}tr.off td{{color:#9aa0ae;text-decoration:line-through}}
.total{{font:600 30px/1 'Space Grotesk',Inter,sans-serif;text-align:right;font-variant-numeric:tabular-nums}}
.badge{{display:inline-block;border:1px solid var(--brand-ink);color:var(--brand-ink);border-radius:999px;padding:2px 10px;font-size:12px;text-transform:uppercase;letter-spacing:.06em}}
@media print{{body{{margin:0}}}}</style>{brand_render.head_tags(business)}</head><body>
<div class="top"><div>{brand_render.masthead(business, cfg.get('business_number_label', ''))}<h1>{esc(t('demand.quote.docTitle'))}</h1>
<p class="micro">{esc(item['number'])} · {esc(t('demand.quote.validUntil', date=item['valid_until']))}</p></div>
<div><span class="badge">{esc(t('status.' + item['status']) if item['status'] in ('sent','accepted','declined','converted','draft') else item['status'])}</span>
<p class="micro">{esc(t('demand.quote.preparedFor'))}<br><b>{esc((item['first_name'] or '') + ' ' + (item['last_name'] or ''))}</b><br>{esc(item['email'] or '')}</p></div></div>
<h2>{esc(item['title'])}</h2><table><thead><tr><th>{esc(t('demand.quote.item'))}</th><th class="n">{esc(t('demand.quote.qty'))}</th><th class="n">{esc(t('demand.quote.unit'))}</th><th class="n">{esc(t('demand.quote.amount'))}</th></tr></thead><tbody>{rows}</tbody></table>
<p class="total">{esc(money(item['amount_cents']))}</p>{tax_line}<p>{esc(item['notes'] or '')}</p>{sign_line}{brand_render.footer(business)}</body></html>"""
        return HTMLResponse(http_call(run), headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})

    # ---------- vouchers and promo codes ----------

    @app.get("/api/vouchers")
    def get_vouchers(user: dict = Depends(session_user)):
        if user["role"] == "staff":
            raise HTTPException(403, t("error.invoicesLimited"))
        with database.session() as conn:
            today = business_today(conn)
            if is_manager(user):
                rows = [vouchers.public(row, owner=True) for row in conn.execute("SELECT * FROM vouchers ORDER BY id DESC").fetchall()]
                return {"vouchers": rows, "liability_cents": vouchers.liability_cents(conn, today), "sell_online": stripe.enabled and stripe.vouchers_online}
            email = conn.execute("SELECT email FROM users WHERE id=?", (user["id"],)).fetchone()["email"]
            rows = conn.execute(
                "SELECT * FROM vouchers WHERE kind='gift' AND active=1 AND (family_id=? OR recipient_email=?) ORDER BY id DESC", (user["id"], email)
            ).fetchall()
        return {"vouchers": [vouchers.public(row, owner=False) for row in rows]}

    @app.post("/api/vouchers")
    def post_voucher(payload: VoucherIn, user: dict = Depends(management)):
        def run():
            reject_card_material(payload.message)
            if payload.recipient_email and not _email_ok(payload.recipient_email):
                raise PortalError(400, t("demand.err.email"))
            with database.session() as conn:
                row = vouchers.create(conn, kind=payload.kind, label=payload.label, value_cents=payload.value_cents, percent_off=payload.percent_off,
                                      amount_off_cents=payload.amount_off_cents, max_uses=payload.max_uses, expires_on=payload.expires_on,
                                      code=payload.code, family_id=payload.family_id, recipient_name=payload.recipient_name,
                                      recipient_email=payload.recipient_email, message=payload.message, actor_id=user["id"],
                                      sell=payload.sell, cfg=tax_cfg(conn))
                if row["kind"] == "gift" and row["recipient_email"]:
                    gift_email(conn, row)
                    deliver_due(conn)
                audit(conn, user["id"], "create_voucher", "voucher", row["id"], row["kind"])
                return vouchers.public(row, owner=True)
        return http_call(run)

    @app.post("/api/vouchers/{voucher_id}/deactivate")
    def deactivate_voucher(voucher_id: int, user: dict = Depends(management)):
        with database.session() as conn:
            conn.execute("UPDATE vouchers SET active=0 WHERE id=?", (voucher_id,))
            audit(conn, user["id"], "deactivate_voucher", "voucher", voucher_id)
        return {"id": voucher_id, "active": 0}

    def gift_email(conn, row: dict) -> None:
        money = money_fn(conn)
        business = brand(conn)["business_name"]
        lines = [t("demand.voucher.mailBody", business=business, amount=money(row["initial_cents"]), code=row["code"])]
        if row.get("message"):
            lines.append(row["message"])
        if row.get("expires_on"):
            lines.append(t("demand.voucher.expires", date=row["expires_on"]))
        from .. import mailer as mailer_service
        mailer_service.enqueue(conn, channel="email", kind="gift_voucher", to_address=row["recipient_email"],
                               subject=t("mail.subject.gift_voucher", business=business), body="\n".join(lines),
                               booking_id=None, scheduled_for=now_iso())

    @app.post("/api/vouchers/check")
    def check_code(payload: CodeIn, user: dict = Depends(session_user)):
        def run():
            with database.session() as conn:
                return vouchers.check(conn, payload.code, business_today(conn))
        return http_call(run)

    @app.post("/api/vouchers/redeem")
    def redeem(payload: CodeIn, user: dict = Depends(session_user)):
        if user["role"] == "staff" or not payload.invoice_id:
            raise HTTPException(400, t("error.invoiceMissing"))

        def run():
            with database.session() as conn:
                result = vouchers.redeem_gift(conn, code=payload.code, invoice_id=payload.invoice_id,
                                              family_id=None if is_manager(user) else user["id"], actor_id=user["id"],
                                              cfg=tax_cfg(conn), today=business_today(conn))
                audit(conn, user["id"], "redeem_voucher", "invoice", payload.invoice_id, str(result["applied_cents"]))
                return result
        return http_call(run)

    @app.post("/api/vouchers/apply")
    def apply_code(payload: CodeIn, user: dict = Depends(session_user)):
        """Owner: discount a draft invoice. Client: attach a code to one of their upcoming bookings."""
        def run():
            with database.session() as conn:
                today = business_today(conn)
                if is_manager(user) and payload.invoice_id:
                    result = vouchers.apply_promo(conn, code=payload.code, invoice_id=payload.invoice_id, booking_id=None, cfg=tax_cfg(conn), today=today)
                elif user["role"] == "family" and payload.booking_id:
                    owned = conn.execute(
                        """SELECT b.id FROM bookings b LEFT JOIN participants p ON p.id=b.participant_id
                           WHERE b.id=? AND (b.family_id=? OR p.family_id=?)""",
                        (payload.booking_id, user["id"], user["id"]),
                    ).fetchone()
                    if not owned:
                        raise PortalError(404, t("error.bookingMissing"))
                    result = vouchers.attach_to_booking(conn, code=payload.code, booking_id=payload.booking_id, today=today)
                else:
                    raise PortalError(400, t("demand.voucher.target"))
                audit(conn, user["id"], "apply_code", "voucher", None, payload.code[:24])
                return result
        return http_call(run)

    @app.get("/api/wallet")
    def wallet(user: dict = Depends(session_user)):
        """The client's money page: what is owing, gift vouchers, memberships, standing times and upcoming bookings."""
        if user["role"] != "family":
            raise HTTPException(403, t("demand.quote.clientOnly"))
        with database.session() as conn:
            today = business_today(conn)
            owing = [row for row in invoicing.list_invoices(conn, family_id=user["id"], today=today)
                     if row["payment_status"] in {"unpaid", "partial", "overdue"}]
            keep = ("id", "number", "description", "amount_cents", "balance_cents", "payment_status", "due_date")
            email = conn.execute("SELECT email FROM users WHERE id=?", (user["id"],)).fetchone()["email"]
            gifts = conn.execute(
                "SELECT * FROM vouchers WHERE kind='gift' AND active=1 AND (family_id=? OR recipient_email=?) ORDER BY id DESC", (user["id"], email)
            ).fetchall()
            upcoming = conn.execute(
                """SELECT b.id, b.occurrence_date, c.title, c.start_time, v.code AS promo_code FROM bookings b
                   JOIN classes c ON c.id=b.class_id LEFT JOIN participants p ON p.id=b.participant_id
                   LEFT JOIN booking_promos bp ON bp.booking_id=b.id LEFT JOIN vouchers v ON v.id=bp.voucher_id
                   WHERE b.status='booked' AND b.occurrence_date>=? AND (b.family_id=? OR p.family_id=?)
                   ORDER BY b.occurrence_date, c.start_time LIMIT 20""",
                (today.isoformat(), user["id"], user["id"]),
            ).fetchall()
            return {
                "invoices": [{key: row.get(key) for key in keep} for row in owing],
                "vouchers": [vouchers.public(row, owner=False) for row in gifts],
                "plans": billing.list_plans(conn, user["id"]),
                "series": series.list_series(conn, family_id=user["id"]),
                "upcoming": upcoming,
                "card_payments": stripe.enabled,
            }

    # ---------- online card payments (owner's own Stripe) ----------

    @app.get("/api/online-payments")
    def online_status(request: Request, user: dict = Depends(management)):
        with database.session() as conn:
            recent = conn.execute(
                "SELECT session_id, purpose, invoice_id, booking_id, amount_cents, currency, status, created_at, completed_at FROM stripe_checkouts ORDER BY id DESC LIMIT 20"
            ).fetchall()
        return {"enabled": stripe.enabled, "test_mode": stripe.test_mode, "public_url": settings.public_url,
                "payments_enabled": settings.payments_enabled, "webhook_url": f"{base_url(request)}/api/stripe/webhook",
                "sell_vouchers": stripe.enabled and stripe.vouchers_online, "recent": recent}

    def start_deposit_checkout(conn, booking_id: int, request: Request) -> dict:
        row = conn.execute(
            "SELECT b.*, c.title FROM bookings b JOIN classes c ON c.id=b.class_id WHERE b.id=?",
            (booking_id,),
        ).fetchone()
        if not row:
            raise PortalError(404, t("error.bookingMissing"))
        if row["status"] != "booked":
            raise PortalError(409, t("demand.pay.depositClosed"))
        paid = booking_service.deposit_paid_cents(conn, booking_id)
        due = max(0, int(row["deposit_cents"] or 0) - paid)
        if due <= 0:
            raise PortalError(409, t("demand.pay.depositPaid"))
        email = (row.get("guest_email") or "").strip()
        if not email and row.get("family_id"):
            account = conn.execute("SELECT email FROM users WHERE id=?", (row["family_id"],)).fetchone()
            email = (account.get("email") if account else "") or ""
        root = base_url(request)
        business = brand(conn)["business_name"]
        return stripe_checkout.create_session(
            conn, stripe, app.state.stripe_post, purpose="deposit", invoice_id=None, booking_id=booking_id,
            amount_cents=due, currency=currency_for(conn),
            name=t("demand.pay.depositItem", title=row["title"], date=row["occurrence_date"], business=business),
            email=email.lower(),
            success_url=f"{root}/?deposit_paid={booking_id}",
            cancel_url=f"{root}/?deposit_cancelled={booking_id}",
            details={"booking_id": booking_id},
        )

    @app.post("/api/bookings/{booking_id}/deposit/checkout")
    def booking_deposit_checkout(booking_id: int, request: Request, user: dict = Depends(session_user)):
        def run():
            if user["role"] == "staff":
                raise PortalError(403, t("error.invoicesLimited"))
            with database.session() as conn:
                row = booking_service._load(conn, booking_id)
                if not booking_service._owns(conn, row, user):
                    raise PortalError(404, t("error.bookingMissing"))
                session = start_deposit_checkout(conn, booking_id, request)
                audit(conn, user["id"], "start_deposit_checkout", "booking", booking_id)
                return session
        return http_call(run)

    @app.post("/api/public/bookings/deposit-checkout")
    def public_deposit_checkout(payload: DepositTokenIn, request: Request):
        def run():
            with database.session() as conn:
                row = conn.execute(
                    "SELECT id FROM bookings WHERE cancel_token_hash=?",
                    (booking_service._token_hash(payload.token),),
                ).fetchone()
                if not row:
                    raise PortalError(404, t("error.bookingMissing"))
                session = start_deposit_checkout(conn, int(row["id"]), request)
                audit(conn, None, "start_deposit_checkout", "booking", int(row["id"]), "token")
                return session
        return http_call(run)

    @app.get("/pay/deposit/{booking_id}")
    def pay_deposit_redirect(booking_id: int, k: str, request: Request):
        """The deposit link in booking confirmation emails. Signed per booking so it works without signing in."""
        import hmac as _hmac
        if not _hmac.compare_digest(k or "", stripe_checkout.deposit_token(settings.session_secret, booking_id)):
            raise HTTPException(404, t("error.notFound"))
        def run():
            with database.session() as conn:
                return start_deposit_checkout(conn, booking_id, request)
        session = http_call(run)
        return RedirectResponse(session["url"], status_code=303)

    def start_invoice_checkout(conn, invoice_id: int, request: Request) -> dict:
        today = business_today(conn)
        item = invoicing.detail(conn, invoice_id, today)
        if item["status"] == "draft" or item.get("voided_at"):
            raise PortalError(409, t("error.paymentNeedsApproved"))
        if item["balance_cents"] <= 0:
            raise PortalError(409, t("demand.voucher.nothingOwing"))
        root = base_url(request)
        business = brand(conn)["business_name"]
        return stripe_checkout.create_session(
            conn, stripe, app.state.stripe_post, purpose="invoice", invoice_id=invoice_id, amount_cents=item["balance_cents"],
            currency=currency_for(conn), name=t("demand.pay.itemName", number=item["number"], business=business),
            email=(item.get("buyer") or {}).get("email") or "", success_url=f"{root}/?paid={invoice_id}", cancel_url=f"{root}/?pay_cancelled={invoice_id}",
        )

    @app.post("/api/invoices/{invoice_id}/checkout")
    def invoice_checkout(invoice_id: int, request: Request, user: dict = Depends(session_user)):
        def run():
            with database.session() as conn:
                own_invoice(conn, user, invoice_id)
                session = start_invoice_checkout(conn, invoice_id, request)
                audit(conn, user["id"], "start_checkout", "invoice", invoice_id)
                return session
        return http_call(run)

    @app.get("/pay/{invoice_id}")
    def pay_redirect(invoice_id: int, k: str, request: Request):
        """The link in invoice emails. The token is per invoice, so it works without signing in but cannot be guessed."""
        import hmac as _hmac
        if not _hmac.compare_digest(k or "", stripe_checkout.pay_token(settings.session_secret, invoice_id)):
            raise HTTPException(404, t("error.notFound"))
        def run():
            with database.session() as conn:
                return start_invoice_checkout(conn, invoice_id, request)
        session = http_call(run)
        return RedirectResponse(session["url"], status_code=303)

    @app.post("/api/public/vouchers/checkout")
    def gift_checkout(payload: GiftCheckoutIn, request: Request):
        if not (stripe.enabled and stripe.vouchers_online):
            raise HTTPException(409, t("demand.pay.off"))
        if not _email_ok(payload.buyer_email) or (payload.recipient_email and not _email_ok(payload.recipient_email)):
            raise HTTPException(400, t("demand.err.email"))
        def run():
            reject_card_material(payload.message)
            with database.session() as conn:
                recent = conn.execute(
                    "SELECT COUNT(*) AS n FROM stripe_checkouts WHERE purpose='voucher' AND created_at>?",
                    ((date.today() - timedelta(days=1)).isoformat(),),
                ).fetchone()["n"]
                if recent > 200:
                    raise PortalError(429, t("error.bookWait"))
                root = base_url(request)
                business = brand(conn)["business_name"]
                return stripe_checkout.create_session(
                    conn, stripe, app.state.stripe_post, purpose="voucher", invoice_id=None, amount_cents=payload.amount_cents,
                    currency=currency_for(conn), name=t("demand.voucher.itemName", business=business), email=payload.buyer_email.lower(),
                    success_url=f"{root}/gift?done=1", cancel_url=f"{root}/gift", details=payload.model_dump(),
                )
        return http_call(run)

    @app.post("/api/stripe/webhook")
    async def stripe_webhook(request: Request):
        body = await request.body()
        try:
            event = stripe_checkout.verify(body, request.headers.get("stripe-signature", ""), stripe.webhook_secret)
        except PortalError as exc:
            return JSONResponse({"detail": exc.detail}, status_code=400)
        kind = event.get("type", "")
        session = (event.get("data") or {}).get("object") or {}
        session_id = session.get("id") or ""
        with database.session() as conn:
            pending = stripe_checkout.pending_for(conn, session_id)
            if not pending:
                return {"received": True, "matched": False}
            if kind == "checkout.session.expired":
                stripe_checkout.mark_expired(conn, session_id)
                return {"received": True}
            if kind not in {"checkout.session.completed", "checkout.session.async_payment_succeeded"} or session.get("payment_status") != "paid":
                return {"received": True}
            if pending["status"] == "paid":
                return {"received": True, "duplicate": True}
            amount = int(session.get("amount_total") or pending["amount_cents"])
            today = business_today(conn)
            reference = f"Stripe {session.get('payment_intent') or session_id}"[:120]
            if pending["purpose"] == "invoice":
                item = invoicing.detail(conn, pending["invoice_id"], today)
                applied = min(amount, item["balance_cents"])
                result_id = None
                if applied > 0:
                    result_id = invoicing.record_payment(conn, pending["invoice_id"], amount_cents=applied, method="card", kind="payment",
                                                         reference=reference, received_on=today.isoformat(), actor_id=None,
                                                         cfg=tax_cfg(conn), today=today)["id"]
                audit(conn, None, "stripe_paid", "invoice", pending["invoice_id"], str(amount))
            elif pending["purpose"] == "deposit":
                details = json.loads(pending["details"] or "{}")
                target_id = pending.get("booking_id") or details.get("booking_id")
                booking = conn.execute(
                    "SELECT b.*, c.title FROM bookings b JOIN classes c ON c.id=b.class_id WHERE b.id=?",
                    (target_id,),
                ).fetchone() if target_id else None
                seen_ids: set[int] = set()
                while booking and booking["status"] == "cancelled" and int(booking["id"]) not in seen_ids:
                    seen_ids.add(int(booking["id"]))
                    moved = conn.execute(
                        "SELECT b.*, c.title FROM bookings b JOIN classes c ON c.id=b.class_id WHERE b.rescheduled_from=?",
                        (booking["id"],),
                    ).fetchone()
                    if not moved:
                        break
                    booking = moved
                result_id = None
                if booking:
                    target_id = int(booking["id"])
                    due = max(0, int(booking["deposit_cents"] or 0) - booking_service.deposit_paid_cents(conn, target_id))
                    applied = min(amount, due) if due > 0 else 0
                    if applied > 0:
                        recorded = invoicing.record_deposit(
                            conn, target_id, amount_cents=applied, method="card", reference=reference,
                            received_on=today.isoformat(), actor_id=None, cfg=tax_cfg(conn), today=today,
                        )
                        result_id = recorded["id"]
                        linked_inv = conn.execute(
                            """SELECT i.id FROM invoices i
                               LEFT JOIN invoice_bookings ib ON ib.invoice_id=i.id
                               WHERE i.voided_at IS NULL AND (i.booking_id=? OR ib.booking_id=?)
                               ORDER BY i.id DESC LIMIT 1""",
                            (target_id, target_id),
                        ).fetchone()
                        if linked_inv:
                            inv_detail = invoicing.detail(conn, int(linked_inv["id"]), today)
                            if inv_detail["balance_cents"] >= applied:
                                conn.execute("UPDATE payments SET invoice_id=? WHERE id=?", (linked_inv["id"], result_id))
                        to_email = (booking.get("guest_email") or "").strip()
                        if not to_email and booking.get("family_id"):
                            acct = conn.execute("SELECT email FROM users WHERE id=?", (booking["family_id"],)).fetchone()
                            to_email = (acct.get("email") if acct else "") or ""
                        if to_email:
                            business = brand(conn)["business_name"]
                            lines = [t(
                                "mail.body.depositReceipt",
                                business=business,
                                amount=documents.money(applied, currency_for(conn)),
                                title=booking["title"],
                                date=booking["occurrence_date"],
                                receipt=recorded["receipt_number"],
                            )]
                            if booking.get("family_id") and settings.public_url:
                                lines.append(t("mail.body.receiptLink", url=f"{settings.public_url}/receipts/{result_id}/print"))
                            mailer_service.enqueue(
                                conn, channel="email", kind="receipt", to_address=to_email,
                                subject=t("mail.subject.receipt", number=recorded["receipt_number"], business=business),
                                body="\n".join(lines), booking_id=target_id, scheduled_for=now_iso(),
                            )
                    audit(conn, None, "stripe_deposit", "booking", target_id, str(amount))
            else:
                details = json.loads(pending["details"] or "{}")
                row = vouchers.create(conn, kind="gift", label=t("demand.voucher.onlineLabel", name=details.get("buyer_name", "")),
                                      value_cents=amount, percent_off=0, amount_off_cents=0, max_uses=0,
                                      expires_on=(today + timedelta(days=3 * 365)).isoformat(), code="", family_id=None,
                                      recipient_name=details.get("recipient_name") or details.get("buyer_name", ""),
                                      recipient_email=details.get("recipient_email") or details.get("buyer_email", ""),
                                      message=details.get("message", ""), actor_id=None, sell=False, cfg=tax_cfg(conn))
                gift_email(conn, row)
                if details.get("recipient_email") and details.get("buyer_email") and details["recipient_email"] != details["buyer_email"]:
                    gift_email(conn, {**row, "recipient_email": details["buyer_email"]})
                result_id = row["id"]
                audit(conn, None, "stripe_voucher", "voucher", row["id"], str(amount))
            stripe_checkout.mark_paid(conn, session_id, result_id)
            deliver_due(conn)
        return {"received": True}

    @app.get("/gift", response_class=HTMLResponse)
    def gift_page():
        with database.session() as conn:
            kit = brand(conn)
            business = kit["business_name"]
            currency = currency_for(conn)
        open_ = stripe.enabled and stripe.vouchers_online
        esc = html.escape
        amounts = "".join(f'<button type="button" class="amt" data-amount="{value}">{esc(documents.money(value, currency))}</button>'
                          for value in (5000, 10000, 15000, 25000))
        form = f"""<form id="gift"><div class="amts">{amounts}</div>
<label>{esc(t('demand.voucher.amount'))}<input name="amount" type="number" min="10" max="1000" step="1" value="100" required></label>
<label>{esc(t('demand.voucher.yourName'))}<input name="buyer_name" required autocomplete="name"></label>
<label>{esc(t('auth.email'))}<input name="buyer_email" type="email" required autocomplete="email"></label>
<label>{esc(t('demand.voucher.recipientName'))}<input name="recipient_name"></label>
<label>{esc(t('demand.voucher.recipientEmail'))}<input name="recipient_email" type="email"></label>
<label>{esc(t('demand.voucher.message'))}<textarea name="message" maxlength="500"></textarea></label>
<button class="go" type="submit">{esc(t('demand.voucher.buy'))}</button><p id="err" role="alert"></p></form>""" if open_ else f"<p>{esc(t('demand.voucher.notOnline'))}</p>"
        page = f"""<!doctype html><html lang="{esc(get_locale())}" data-theme="dark"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(t('demand.voucher.pageTitle'))} · {esc(business)}</title><link rel="stylesheet" href="/static/theme.css"><link rel="stylesheet" href="/static/demand.css">{brand_render.head_tags(kit)}<style>:root{{--primary:var(--brand);--accent:var(--brand-2)}}.gift-card-art{{color:var(--on-brand)}}.gift-card-art img{{max-height:34px;max-width:140px;object-fit:contain;background:#fff;border-radius:8px;padding:4px 8px;justify-self:start}}</style></head>
<body class="gift-page"><main class="gift-shell"><div class="gift-card-art" aria-hidden="true">{f'<img src="{esc(kit["logo"])}" alt="">' if kit.get("has_logo") else ""}<span>{esc(business)}</span><b>{esc(t('demand.voucher.pageTitle'))}</b></div>
<h1>{esc(t('demand.voucher.pageTitle'))}</h1><p class="lede">{esc(t('demand.voucher.pageBody', business=business))}</p>
<p class="done" id="done" hidden>{esc(t('demand.voucher.thanks'))}</p>{form}</main>
<script type="module" src="/static/gift.js"></script></body></html>"""
        return HTMLResponse(page)

    # ---------- reports ----------

    def report_window(conn, start: str, end: str) -> tuple[date, date, date]:
        today = business_today(conn)
        try:
            hi = date.fromisoformat(end) if end else today
            lo = date.fromisoformat(start) if start else (hi.replace(day=1) - timedelta(days=150)).replace(day=1)
        except ValueError as exc:
            raise PortalError(400, t("error.realDate")) from exc
        if lo > hi or (hi - lo).days > 3 * 366:
            raise PortalError(400, t("demand.err.range"))
        return lo, hi, today

    @app.get("/api/reports")
    def get_report(start: str = "", end: str = "", user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                lo, hi, today = report_window(conn, start, end)
                return reports.build(conn, start=lo, end=hi, today=today)
        return http_call(run)

    @app.get("/api/reports/csv")
    def report_csv(section: str = "months", start: str = "", end: str = "", user: dict = Depends(management)):
        if section not in {"summary", *reports.SECTIONS}:
            raise HTTPException(400, t("demand.report.section"))
        def run():
            with database.session() as conn:
                lo, hi, today = report_window(conn, start, end)
                return reports.to_csv(reports.build(conn, start=lo, end=hi, today=today), section), lo, hi
        body, lo, hi = http_call(run)
        return Response(body, media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="report-{section}-{lo}-{hi}.csv"', "Cache-Control": "no-store"})
