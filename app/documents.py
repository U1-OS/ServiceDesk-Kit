"""Printable invoice and receipt pages. The browser's Print > Save as PDF makes the PDF.

A server-rendered page works in every language the portal ships (including
simplified Chinese) without bundling fonts, and needs no extra dependency.
"""
from __future__ import annotations

from decimal import Decimal
from html import escape

from .i18n import get_locale, t

SYMBOLS = {"AUD": "$", "NZD": "$", "USD": "$", "CAD": "$", "SGD": "$", "GBP": "£", "EUR": "€", "BRL": "R$", "CNY": "¥", "JPY": "¥"}


def money(cents: int, currency: str) -> str:
    value = Decimal(int(cents or 0)) / Decimal(100)
    sign = "-" if value < 0 else ""
    symbol = SYMBOLS.get((currency or "").upper(), "")
    text = f"{abs(value):,.2f}"
    return f"{sign}{symbol}{text}" if symbol else f"{sign}{text} {currency}"


def quantity(value_x100: int) -> str:
    value = Decimal(int(value_x100)) / Decimal(100)
    return f"{value.normalize():f}"


STYLE = """
@font-face { font-family: "Inter Kit"; src: url("/static/fonts/inter-var.woff2") format("woff2"); font-weight: 100 900; font-display: swap; }
@font-face { font-family: "Space Grotesk Kit"; src: url("/static/fonts/space-grotesk-var.woff2") format("woff2"); font-weight: 300 700; font-display: swap; }
:root { --ink:#0b0d17; --muted:#4a5068; --line:#e1e4ee; --accent:%(accent)s; }
* { box-sizing: border-box; }
body { margin: 0; font: 15px/1.55 "Inter Kit", system-ui, -apple-system, "Segoe UI", Roboto, "PingFang SC", "Noto Sans SC", sans-serif; color: var(--ink); background: #eef0f6; -webkit-font-smoothing: antialiased; }
.sheet { position: relative; max-width: 820px; margin: 24px auto; background: #fff; padding: 44px; border-radius: 18px; box-shadow: 0 1px 2px rgba(15,18,40,.06), 0 24px 60px -28px rgba(30,24,90,.28); overflow: hidden; }
.sheet::before { content: ""; position: absolute; inset: 0 0 auto; height: 6px; background: linear-gradient(90deg, var(--accent), color-mix(in srgb, var(--accent) 50%%, #22d3ee)); }
.top { display: flex; justify-content: space-between; gap: 24px; flex-wrap: wrap; border-bottom: 1px solid var(--line); padding-bottom: 22px; }
.top img { max-height: 56px; }
h1 { margin: 0 0 4px; font: 650 30px/1.1 "Space Grotesk Kit", "Inter Kit", system-ui, "PingFang SC", "Noto Sans SC", sans-serif; letter-spacing: -.03em; }
.muted { color: var(--muted); }
.meta { text-align: right; }
.meta p, .party p { margin: 2px 0; }
.parties { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; margin: 24px 0; }
table { width: 100%%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
th, td { text-align: left; padding: 11px 8px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { font-size: 11px; text-transform: uppercase; letter-spacing: .08em; color: var(--muted); }
td.n, th.n { text-align: right; white-space: nowrap; }
.totals { margin-left: auto; width: min(360px, 100%%); margin-top: 16px; }
.totals td { border: 0; padding: 4px 8px; }
.totals tr.grand td { font: 650 22px/1.2 "Space Grotesk Kit", "Inter Kit", system-ui, sans-serif; letter-spacing: -.02em; border-top: 2px solid var(--ink); padding-top: 12px; }
.stamp { display: inline-block; padding: 4px 12px; border-radius: 999px; font-weight: 700; font-size: 12px; text-transform: uppercase; letter-spacing: .08em; }
.stamp.paid { background: #dff3e8; color: #17603d; } .stamp.overdue { background: #fde3e1; color: #9b1c12; }
.stamp.partial, .stamp.unpaid { background: #fff1d6; color: #7a4d00; } .stamp.void { background: #e6e9ee; color: #4a5562; }
.note { margin-top: 24px; padding: 14px 16px; background: #f5f6fb; border: 1px solid var(--line); border-radius: 12px; white-space: pre-line; }
.actions { max-width: 820px; margin: 16px auto 0; display: flex; gap: 8px; justify-content: flex-end; padding: 0 8px; }
.actions button, .actions a { font: 600 14px/1 "Inter Kit", system-ui, sans-serif; padding: 12px 18px; border-radius: 12px; border: 0; background: var(--accent); color: #fff; cursor: pointer; text-decoration: none; }
.actions a { background: #fff; color: var(--ink); border: 1px solid var(--line); }
.actions button:focus-visible, .actions a:focus-visible { outline: 3px solid color-mix(in srgb, var(--accent) 60%%, #fff); outline-offset: 2px; }
@media (max-width: 600px) { .sheet { padding: 22px; margin: 0; border-radius: 0; } .parties { grid-template-columns: 1fr; } .meta { text-align: left; } }
@media print { body { background: #fff; } .sheet { box-shadow: none; margin: 0; max-width: none; padding: 0; border-radius: 0; } .sheet::before { display: none; } .actions { display: none; } }
"""


def _page(title: str, accent: str, body: str) -> str:
    lang = escape(get_locale())
    return (f"<!doctype html><html lang=\"{lang}\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<meta name=\"robots\" content=\"noindex\"><title>{escape(title)}</title><style>{STYLE % {'accent': escape(accent)}}</style></head>"
            f"<body><div class=\"actions\"><a href=\"/\">{escape(t('invoice.back'))}</a><button type=\"button\" onclick=\"window.print()\">{escape(t('invoice.print'))}</button></div>"
            f"{body}</body></html>")


def _seller_block(seller: dict, brand: dict) -> str:
    name = seller.get("legal_name") or seller.get("business_name") or brand.get("business_name", "")
    lines = [f"<p><strong>{escape(name)}</strong></p>"]
    if seller.get("legal_name") and seller.get("business_name") and seller["business_name"] != seller["legal_name"]:
        lines.append(f"<p>{escape(t('invoice.tradingAs', name=seller['business_name']))}</p>")
    if seller.get("business_number"):
        lines.append(f"<p>{escape(seller.get('business_number_label') or '')} {escape(seller['business_number'])}</p>")
    address = seller.get("business_address") or (brand.get("contact") or {}).get("address", "")
    if address:
        lines.append(f"<p class=\"muted\">{escape(address)}</p>")
    contact = brand.get("contact") or {}
    extra = " · ".join(bit for bit in (contact.get("email", ""), contact.get("phone", "")) if bit)
    if extra:
        lines.append(f"<p class=\"muted\">{escape(extra)}</p>")
    return "".join(lines)


def invoice_html(invoice: dict, *, currency: str, brand: dict, cfg: dict) -> str:
    seller = invoice.get("seller") or {}
    registered = bool(seller.get("tax_registered")) if seller else cfg["tax_registered"]
    tax_label = seller.get("tax_label") or cfg["tax_label"]
    title_key = seller.get("title_key") or cfg["title_key"]
    if invoice["status"] == "draft":
        heading = t("invoice.draftHeading")
    elif registered:
        heading = t(title_key)
    else:
        heading = t("doctitle.plain")
    accent = (brand.get("colours") or {}).get("blue") or "#6d4aff"
    logo = brand.get("logo") or ""
    buyer = invoice.get("buyer") or {}
    buyer_name = f"{buyer.get('first_name', '')} {buyer.get('last_name', '')}".strip()
    rows = []
    any_free = False
    for line in invoice["lines"]:
        marker = ""
        if registered and invoice.get("tax_rate_bp"):
            if line["taxable"]:
                marker = " *"
            else:
                any_free = True
        rows.append(
            f"<tr><td>{escape(line['description'])}{marker}</td><td class=\"n\">{escape(quantity(line['quantity_x100']))}</td>"
            f"<td class=\"n\">{escape(money(line['unit_cents'], currency))}</td><td class=\"n\">{escape(money(line['line_cents'], currency))}</td></tr>"
        )
    totals = []
    inclusive = bool(invoice.get("prices_include_tax"))
    if registered and invoice.get("tax_rate_bp"):
        rate = Decimal(int(invoice["tax_rate_bp"])) / Decimal(100)
        totals.append(f"<tr><td>{escape(t('invoice.subtotalExcl', tax=tax_label))}</td><td class=\"n\">{escape(money(invoice['subtotal_cents'], currency))}</td></tr>")
        totals.append(f"<tr><td>{escape(t('invoice.taxLine', tax=tax_label, rate=f'{rate.normalize():f}'))}</td><td class=\"n\">{escape(money(invoice['tax_cents'], currency))}</td></tr>")
    totals.append(f"<tr class=\"grand\"><td>{escape(t('invoice.total'))}</td><td class=\"n\">{escape(money(invoice['amount_cents'], currency))}</td></tr>")
    if invoice.get("paid_cents"):
        totals.append(f"<tr><td>{escape(t('invoice.paid'))}</td><td class=\"n\">{escape(money(invoice['paid_cents'], currency))}</td></tr>")
        totals.append(f"<tr><td><strong>{escape(t('invoice.balance'))}</strong></td><td class=\"n\"><strong>{escape(money(invoice['balance_cents'], currency))}</strong></td></tr>")
    notes = []
    if registered and invoice.get("tax_rate_bp"):
        notes.append(t("invoice.taxableMarker", tax=tax_label))
        if any_free:
            notes.append(t("invoice.taxFreeMarker", tax=tax_label))
        if inclusive:
            notes.append(t("invoice.totalIncludes", tax=tax_label))
    elif not registered and cfg.get("country") == "AU":
        notes.append(t("invoice.notRegistered"))
    status = invoice.get("payment_status", "")
    stamp = f"<span class=\"stamp {escape(status)}\">{escape(t('status.' + status))}</span>" if status and status != "draft" else ""
    payments = [p for p in invoice.get("payments", []) if not p.get("voided_at")]
    payment_rows = "".join(
        f"<tr><td>{escape(p['received_on'])}</td><td>{escape(t('status.' + p['method']))}</td><td>{escape(p['receipt_number'])}</td>"
        f"<td class=\"n\">{escape(money(-p['amount_cents'] if p['kind'] == 'refund' else p['amount_cents'], currency))}</td></tr>"
        for p in payments
    )
    pay_block = ""
    bank = seller.get("bank_details") or cfg.get("bank_details")
    if invoice.get("balance_cents") and (bank or invoice.get("payment_url")):
        bits = []
        if bank:
            bits.append(escape(bank))
        if invoice.get("payment_url"):
            bits.append(f"<a href=\"{escape(invoice['payment_url'])}\">{escape(t('booking.pay'))}</a>")
        bits.append(escape(t("invoice.reference", number=invoice.get("number") or "")))
        pay_block = f"<div class=\"note\"><strong>{escape(t('invoice.howToPay'))}</strong>\n" + "\n".join(bits) + "</div>"
    footer = seller.get("invoice_footer") or cfg.get("invoice_footer") or ""
    body = f"""<main class="sheet">
<section class="top"><div>{f'<img src="{escape(logo)}" alt="">' if logo else ''}<h1>{escape(heading)}</h1>{stamp}</div>
<div class="meta"><p><strong>{escape(invoice.get('number') or t('invoice.noNumber'))}</strong></p>
<p>{escape(t('invoice.issued'))}: {escape(invoice.get('issue_date') or '—')}</p>
<p>{escape(t('invoice.due'))}: {escape(invoice.get('due_date') or '—')}</p></div></section>
<section class="parties"><div class="party"><p class="muted">{escape(t('invoice.from'))}</p>{_seller_block(seller, brand)}</div>
<div class="party"><p class="muted">{escape(t('invoice.billTo'))}</p><p><strong>{escape(buyer_name)}</strong></p><p class="muted">{escape(buyer.get('email', ''))}</p></div></section>
<table><thead><tr><th>{escape(t('finance.description'))}</th><th class="n">{escape(t('invoice.qty'))}</th><th class="n">{escape(t('invoice.unit'))}</th><th class="n">{escape(t('finance.amount'))}</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<table class="totals"><tbody>{''.join(totals)}</tbody></table>
{''.join(f'<p class="muted">{escape(n)}</p>' for n in notes)}
{f'<h3>{escape(t("invoice.payments"))}</h3><table><tbody>{payment_rows}</tbody></table>' if payment_rows else ''}
{pay_block}
{f'<div class="note">{escape(invoice["notes"])}</div>' if invoice.get('notes') else ''}
{f'<p class="muted">{escape(footer)}</p>' if footer else ''}
<p class="muted">{escape(t('invoice.amountsIn', currency=currency))}</p>
</main>"""
    return _page(f"{heading} {invoice.get('number') or ''}".strip(), accent, body)


def receipt_html(payment: dict, invoice: dict | None, *, currency: str, brand: dict, cfg: dict, buyer: dict) -> str:
    seller = (invoice or {}).get("seller") or {
        "business_name": brand.get("business_name", ""), "legal_name": cfg["legal_name"],
        "business_number": cfg["business_number"], "business_number_label": cfg["business_number_label"],
        "business_address": cfg["business_address"],
    }
    accent = (brand.get("colours") or {}).get("blue") or "#6d4aff"
    buyer_name = f"{buyer.get('first_name', '')} {buyer.get('last_name', '')}".strip()
    kind = t("status." + payment["kind"])
    voided = f"<span class=\"stamp void\">{escape(t('status.void'))}</span>" if payment.get("voided_at") else ""
    body = f"""<main class="sheet">
<section class="top"><div><h1>{escape(t('invoice.receipt'))}</h1>{voided}</div>
<div class="meta"><p><strong>{escape(payment['receipt_number'])}</strong></p><p>{escape(t('invoice.received'))}: {escape(payment['received_on'])}</p></div></section>
<section class="parties"><div class="party"><p class="muted">{escape(t('invoice.from'))}</p>{_seller_block(seller, brand)}</div>
<div class="party"><p class="muted">{escape(t('invoice.receivedFrom'))}</p><p><strong>{escape(buyer_name)}</strong></p><p class="muted">{escape(buyer.get('email', ''))}</p></div></section>
<table><tbody>
<tr><td>{escape(t('invoice.kind'))}</td><td class="n">{escape(kind)}</td></tr>
<tr><td>{escape(t('invoice.method'))}</td><td class="n">{escape(t('status.' + payment['method']))}</td></tr>
{f'<tr><td>{escape(t("invoice.forInvoice"))}</td><td class="n">{escape(invoice.get("number") or "")}</td></tr>' if invoice else ''}
{f'<tr><td>{escape(t("invoice.referenceLabel"))}</td><td class="n">{escape(payment["reference"])}</td></tr>' if payment.get('reference') else ''}
</tbody></table>
<table class="totals"><tbody><tr class="grand"><td>{escape(t('finance.amount'))}</td><td class="n">{escape(money(payment['amount_cents'], currency))}</td></tr>
{f'<tr><td>{escape(t("invoice.balance"))}</td><td class="n">{escape(money(invoice["balance_cents"], currency))}</td></tr>' if invoice else ''}</tbody></table>
<p class="muted">{escape(t('invoice.amountsIn', currency=currency))}</p>
</main>"""
    return _page(f"{t('invoice.receipt')} {payment['receipt_number']}", accent, body)
