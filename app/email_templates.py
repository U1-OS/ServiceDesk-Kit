"""Branded, responsive HTML email with the plain text kept as the fallback part.

Every queued message keeps its plain-text body (that is what SMS and the
outbox show). At send time the email gets an HTML alternative built from the
same text: a header with the business name, a short heading for the kind of
message, the text as paragraphs, and the first link turned into a button.
Table layout and inline styles only, so it renders in Outlook, Gmail and
Apple Mail, and it reads well in dark mode.
"""
from __future__ import annotations

import re
from html import escape

from .i18n import t

URL = re.compile(r"https://[^\s<>\"']+")


def _headings() -> dict:
    return {
        "booking_confirmation": (t("mail.heading.booked"), "✓"),
        "booking_reminder": (t("mail.heading.reminder"), "⏰"),
        "booking_cancellation": (t("mail.heading.cancelled"), "✕"),
        "invoice": (t("mail.heading.invoice"), "＄"),
        "invoice_overdue": (t("mail.heading.overdue"), "!"),
        "invoice_reminder": (t("books.mail.reminderHeading"), "⏰"),
        "statement": (t("books.mail.statementHeading"), "≡"),
        "receipt": (t("mail.heading.receipt"), "✓"),
        "refund": (t("mail.heading.refund"), "↺"),
        "review_request": (t("mail.heading.review"), "★"),
        "test": (t("mail.heading.test"), "✓"),
    }


def _cta(kind: str) -> str:
    return {
        "invoice": t("mail.cta.invoice"), "invoice_overdue": t("mail.cta.invoice"), "invoice_reminder": t("mail.cta.invoice"),
        "statement": t("books.mail.statementCta"), "receipt": t("mail.cta.receipt"),
        "refund": t("mail.cta.credit"), "review_request": t("mail.cta.review"),
    }.get(kind, t("mail.cta.open"))


def _linkify(text: str) -> str:
    out, last = [], 0
    for match in URL.finditer(text):
        out.append(escape(text[last:match.start()]))
        url = match.group(0)
        out.append(f'<a href="{escape(url)}" style="color:inherit;text-decoration:underline">{escape(url)}</a>')
        last = match.end()
    out.append(escape(text[last:]))
    return "".join(out)


def render(kind: str, subject: str, body: str, *, business: str, accent: str = "#6d4aff", logo: str = "", on_accent: str = "#ffffff",
           link_colour: str = "", signature: str = "", footer_lines: list[str] | tuple = ()) -> str:
    accent = accent if re.fullmatch(r"#[0-9a-fA-F]{6}", accent or "") else "#6d4aff"
    on_accent = on_accent if re.fullmatch(r"#[0-9a-fA-F]{6}", on_accent or "") else "#ffffff"
    link_colour = link_colour if re.fullmatch(r"#[0-9a-fA-F]{6}", link_colour or "") else accent
    heading, glyph = _headings().get(kind, (subject, "•"))
    urls = URL.findall(body)
    primary = urls[0] if urls else ""
    paragraphs = []
    for line in [line.strip() for line in body.splitlines()]:
        if not line:
            continue
        if primary and line.endswith(primary) and len(line) - len(primary) < 40:
            continue  # shown as the button instead
        paragraphs.append(f'<p style="margin:0 0 14px;font-size:15px;line-height:1.6;color:#2a3045">{_linkify(line)}</p>')
    button = ""
    if primary:
        button = (f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:8px 0 6px"><tr><td style="border-radius:12px;background:{accent}">'
                  f'<a href="{escape(primary)}" style="display:inline-block;padding:13px 22px;font:600 15px/1 -apple-system,Segoe UI,Roboto,Arial,sans-serif;'
                  f'color:{on_accent};text-decoration:none;border-radius:12px">{escape(_cta(kind))} &rarr;</a></td></tr></table>'
                  f'<p style="margin:10px 0 0;font-size:12px;color:#8a90a6;word-break:break-all">{escape(primary)}</p>')
    initial = escape((business or "•").strip()[:1].upper())
    mark = (f'<img src="{escape(logo)}" alt="{escape(business)}" height="36" style="display:block;height:36px;max-width:160px">' if logo.startswith("https://")
            else f'<div style="width:36px;height:36px;border-radius:10px;background:{accent};color:{on_accent};font:700 17px/36px -apple-system,Segoe UI,Arial,sans-serif;text-align:center">{initial}</div>')
    # An uploaded logo usually spells the name already; the initial badge needs the name beside it.
    name_cell = "" if logo.startswith("https://") else (
        f'<td style="padding-left:10px;font:650 16px/1.2 -apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#0b0d17" class="foot">{escape(business)}</td>')
    sign_off = ""
    if signature.strip():
        sign_lines = "<br>".join(_linkify(line) for line in signature.strip().splitlines())
        sign_off = f'<p style="margin:22px 0 0;padding-top:16px;border-top:1px solid #e4e7f0;font-size:14px;line-height:1.6;color:#2a3045">{sign_lines}</p>'
    foot_extra = "".join(f'<div style="margin-bottom:4px">{escape(line)}</div>' for line in footer_lines if line)
    preheader = escape(" ".join(body.split())[:110])
    return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark"><meta name="supported-color-schemes" content="light dark"><title>{escape(subject)}</title>
<style>@media (max-width:600px){{.card{{padding:26px 20px!important}}.outer{{padding:0!important}}}}
@media (prefers-color-scheme:dark){{.bg{{background:#07080f!important}}.card{{background:#11142a!important}}.card p,.card h1{{color:#eef0ff!important}}.foot{{color:#8a90a6!important}}}}</style></head>
<body style="margin:0;padding:0;background:#eef0f6" class="bg">
<div style="display:none;max-height:0;overflow:hidden;opacity:0">{preheader}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" class="bg" style="background:#eef0f6"><tr><td align="center" class="outer" style="padding:32px 12px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px">
<tr><td style="padding:0 6px 16px"><table role="presentation" cellpadding="0" cellspacing="0"><tr><td>{mark}</td>
{name_cell}</tr></table></td></tr>
<tr><td class="card" style="background:#ffffff;border-radius:18px;padding:36px 36px 30px;border-top:4px solid {accent};font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif">
<div style="width:44px;height:44px;border-radius:50%;background:{accent}1a;color:{accent};font:700 20px/44px -apple-system,Segoe UI,Arial,sans-serif;text-align:center;margin-bottom:16px">{glyph}</div>
<h1 style="margin:0 0 16px;font:700 24px/1.25 -apple-system,Segoe UI,Roboto,Arial,sans-serif;letter-spacing:-.02em;color:#0b0d17">{escape(heading)}</h1>
{''.join(paragraphs)}{button}{sign_off}
</td></tr>
<tr><td class="foot" style="padding:18px 8px;text-align:center;font:12px/1.5 -apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#8a90a6">{foot_extra}<div style="margin-top:6px">{escape(t("mail.footer", business=business))}</div></td></tr>
</table></td></tr></table></body></html>"""
