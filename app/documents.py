"""Printable invoices, receipts and credit notes. The browser's Print > Save as PDF makes the PDF.

A server-rendered page works in every language the portal ships (including
simplified Chinese) without bundling fonts, and needs no extra dependency.

On screen the paper sits in the portal's dark frame with an action bar
(print, copy link and, for the owner, send and record payment). On paper only
the sheet prints: A4 or Letter, the item table header repeats on each page and
rows never split across pages.
"""
from __future__ import annotations

import json
from decimal import Decimal
from html import escape

from . import qr
from .i18n import get_locale, t

SYMBOLS = {
    "AUD": "$", "NZD": "$", "USD": "$", "CAD": "$", "SGD": "$", "HKD": "HK$",
    "GBP": "£", "EUR": "€", "BRL": "R$", "CNY": "¥", "JPY": "¥", "KRW": "₩",
    "CHF": "CHF ", "INR": "₹", "ZAR": "R", "MXN": "MX$", "SEK": "kr ", "NOK": "kr ",
    "DKK": "kr ", "PLN": "zł ", "THB": "฿", "MYR": "RM ", "IDR": "Rp ", "PHP": "₱",
    "AED": "AED ", "SAR": "SAR ",
}
LETTER_COUNTRIES = {"US", "CA", "MX", "PH", "CL", "CO"}
VALID_LAYOUTS = ("modern", "classic", "bold", "minimal", "editorial", "compact")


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
:root { --ink:#0b0d17; --ink-2:#2a3045; --muted:#5b6178; --faint:#8a90a6; --line:#e4e7f0; --soft:#f6f7fb; --accent:__ACCENT__;
  --accent-soft: color-mix(in srgb, var(--accent) 10%, #fff); --accent-ink: color-mix(in srgb, var(--accent) 78%, #000);
  --good:#127a4a; --warn:#9a5b00; --bad:#b4231a; }
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body { margin: 0; font: 14px/1.55 "Inter Kit", system-ui, -apple-system, "Segoe UI", Roboto, "PingFang SC", "Noto Sans SC", sans-serif; color: var(--ink);
  background: #f1f3f7; -webkit-font-smoothing: antialiased; min-height: 100vh; transition: background .2s; }
body[data-viewer="dark"] { background: #07080f; }
body::before { content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 0;
  background: radial-gradient(60% 50% at 15% 0%, color-mix(in srgb, var(--accent) 8%, transparent), transparent 70%); }
body[data-viewer="dark"]::before {
  background: radial-gradient(60% 50% at 15% 0%, color-mix(in srgb, var(--accent) 34%, transparent), transparent 70%),
              radial-gradient(50% 40% at 90% 10%, rgba(34,211,238,.18), transparent 70%),
              radial-gradient(40% 40% at 50% 100%, rgba(236,72,153,.10), transparent 70%); }
.bar { position: sticky; top: 0; z-index: 5; display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 10px max(16px, calc(50vw - 600px));
  background: rgba(255,255,255,.88); backdrop-filter: blur(16px) saturate(160%); -webkit-backdrop-filter: blur(16px) saturate(160%);
  border-bottom: 1px solid rgba(15,23,42,.08); color: #0f172a; }
body[data-viewer="dark"] .bar { background: rgba(10,12,22,.78); border-bottom-color: rgba(255,255,255,.08); color: #eef0ff; }
.bar .crumb { display: flex; align-items: center; gap: 10px; min-width: 0; margin-right: auto; font-weight: 600; }
.bar .crumb small { color: #5b677d; font-weight: 500; }
body[data-viewer="dark"] .bar .crumb small { color: #9aa0bf; }
.bar a, .bar button, .bar select { font: 600 13px/1 "Inter Kit", system-ui, sans-serif; height: 36px; padding: 0 14px; border-radius: 10px;
  border: 1px solid rgba(15,23,42,.12); background: #fff; color: #0f172a; cursor: pointer; text-decoration: none;
  display: inline-flex; align-items: center; gap: 8px; transition: background .16s, border-color .16s, transform .16s; }
body[data-viewer="dark"] .bar a, body[data-viewer="dark"] .bar button, body[data-viewer="dark"] .bar select {
  border-color: rgba(255,255,255,.14); background: rgba(255,255,255,.06); color: #eef0ff; }
.bar a:hover, .bar button:hover { background: #f8f9fb; border-color: rgba(15,23,42,.22); }
body[data-viewer="dark"] .bar a:hover, body[data-viewer="dark"] .bar button:hover { background: rgba(255,255,255,.12); border-color: rgba(255,255,255,.26); }
.bar button.primary { background: linear-gradient(180deg, color-mix(in srgb, var(--accent) 88%, #fff), var(--accent)); border-color: transparent; color: var(--on-accent, #fff);
  box-shadow: 0 8px 24px -10px var(--accent), inset 0 1px 0 rgba(255,255,255,.25); }
.bar button:active { transform: translateY(1px); }
.bar :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
body[data-viewer="dark"] .bar :focus-visible { outline-color: #fff; }
.bar select { padding-right: 8px; }
.bar svg { width: 16px; height: 16px; fill: currentColor; }
.pill { display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px; font: 700 11px/1.4 "Inter Kit", system-ui, sans-serif;
  letter-spacing: .06em; text-transform: uppercase; }
.pill::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.pill.paid, .pill.refunded, .pill.approved { background: rgba(16,185,129,.14); color: #047857; } .pill.overdue, .pill.declined { background: rgba(225,29,72,.12); color: #be123c; }
.pill.partial, .pill.unpaid, .pill.part_refunded, .pill.requested { background: rgba(217,119,6,.14); color: #b45309; } .pill.void, .pill.draft { background: rgba(15,23,42,.08); color: #475569; }
body[data-viewer="dark"] .pill.paid, body[data-viewer="dark"] .pill.refunded, body[data-viewer="dark"] .pill.approved { background: rgba(52,211,153,.16); color: #4ade80; }
body[data-viewer="dark"] .pill.overdue, body[data-viewer="dark"] .pill.declined { background: rgba(248,113,113,.16); color: #fca5a5; }
body[data-viewer="dark"] .pill.partial, body[data-viewer="dark"] .pill.unpaid, body[data-viewer="dark"] .pill.part_refunded, body[data-viewer="dark"] .pill.requested { background: rgba(251,191,36,.16); color: #fcd34d; }
body[data-viewer="dark"] .pill.void, body[data-viewer="dark"] .pill.draft { background: rgba(255,255,255,.1); color: #c7cbe0; }
.toast { position: fixed; left: 50%; bottom: 24px; transform: translate(-50%, 20px); opacity: 0; z-index: 9; background: #11142a; color: #fff;
  padding: 10px 16px; border-radius: 12px; border: 1px solid rgba(255,255,255,.14); transition: opacity .2s, transform .2s; font-weight: 600; }
.toast.show { opacity: 1; transform: translate(-50%, 0); }
.wrap { position: relative; z-index: 1; padding: 28px 16px 64px; }
.sheet { position: relative; max-width: 860px; margin: 0 auto; background: #fff; padding: 56px 60px 40px; border-radius: 16px; overflow: hidden;
  box-shadow: 0 0 0 1px rgba(15,23,42,.06), 0 4px 12px rgba(15,23,42,.05), 0 28px 64px -24px rgba(15,23,42,.18); }
body[data-viewer="dark"] .sheet { box-shadow: 0 0 0 1px rgba(255,255,255,.06), 0 2px 4px rgba(0,0,0,.2), 0 40px 90px -30px rgba(0,0,0,.65); }
.signoff { display: grid; grid-template-columns: 1fr 1fr; gap: 28px; margin-top: 32px; padding-top: 20px; border-top: 1px dashed var(--line); }
.signoff .sig-line { margin-top: 28px; padding-top: 6px; border-top: 1px solid var(--ink); font-size: 11.5px; color: var(--muted); }
.sheet::before { content: ""; position: absolute; inset: 0 0 auto; height: 7px; background: var(--accent); }
.head { display: grid; grid-template-columns: 1fr auto; gap: 32px; align-items: start; padding-bottom: 22px; border-bottom: 1.5px solid #0f172a; }
.brand { display: flex; gap: 16px; align-items: flex-start; min-width: 0; }
.mark { width: 52px; height: 52px; flex: none; border-radius: 10px; display: grid; place-items: center; color: var(--on-accent, #fff);
  font: 700 19px/1 "Space Grotesk Kit", "Inter Kit", system-ui, sans-serif; letter-spacing: -.02em;
  background: var(--accent); box-shadow: none; }
.logo { max-height: 56px; max-width: 190px; object-fit: contain; }
.seller p { margin: 0; color: #475569; font-size: 12.5px; }
.seller .name { color: #0f172a; font: 750 19px/1.2 "Space Grotesk Kit", "Inter Kit", system-ui, "PingFang SC", sans-serif; letter-spacing: -.02em; margin-bottom: 4px; }
.seller .abn { color: #0f172a; font-weight: 650; }
.title { text-align: right; }
.title h1 { font: 800 32px/1 "Space Grotesk Kit", "Inter Kit", system-ui, "PingFang SC", sans-serif; letter-spacing: -.035em; text-transform: uppercase; color: #0f172a; margin: 0; }
.title .no { margin-top: 8px; color: #334155; font: 700 13.5px/1.3 ui-monospace, "SF Mono", Menlo, Consolas, monospace; letter-spacing: .03em; }
.stamp { display: inline-block; margin-top: 14px; transform: rotate(-7deg); transform-origin: right center; padding: 6px 16px; border: 3px solid currentColor; border-radius: 10px;
  font: 800 20px/1 "Space Grotesk Kit", "Inter Kit", system-ui, sans-serif; letter-spacing: .14em; text-transform: uppercase; opacity: .82;
  mix-blend-mode: multiply; pointer-events: none; }
.stamp small { display: block; font: 700 9.5px/1.2 "Inter Kit", system-ui, sans-serif; letter-spacing: .1em; text-align: center; margin-top: 3px; }
.stamp.paid, .stamp.refunded { color: var(--good); } .stamp.overdue { color: var(--bad); } .stamp.partial, .stamp.part_refunded { color: var(--warn); }
.stamp.void { color: #6b7280; } .stamp.draft { color: #6b7280; }
.facts { display: grid; grid-template-columns: 1.5fr 1fr 1fr 1.2fr; margin: 26px 0 28px; border: 1.5px solid #cbd5e1; border-radius: 10px; overflow: hidden; }
.facts > div { padding: 14px 18px; border-left: 1px solid #e2e8f0; min-width: 0; }
.facts > div:first-child { border-left: 0; }
.label { display: block; font-size: 10px; font-weight: 750; letter-spacing: .09em; text-transform: uppercase; color: #64748b; margin-bottom: 5px; }
.facts strong { display: block; font-weight: 700; color: #0f172a; overflow-wrap: anywhere; }
.facts .sub { color: #475569; font-size: 12.5px; overflow-wrap: anywhere; }
.facts .due { background: #0f172a; color: #fff; }
.facts .due .label { color: #94a3b8; }
.facts .due strong { color: #fff; font: 750 22px/1.15 "Space Grotesk Kit", "Inter Kit", system-ui, sans-serif; letter-spacing: -.02em; }
table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
.items th { text-align: left; padding: 11px 12px; font-size: 10.5px; font-weight: 750; text-transform: uppercase; letter-spacing: .08em; color: #0f172a;
  background: #f1f5f9; border-top: 1.5px solid #0f172a; border-bottom: 1.5px solid #0f172a; }
.items td { padding: 13px 12px; border-bottom: 1px solid var(--line); vertical-align: top; }
.items td.desc { width: 52%; font-weight: 550; }
.items td.desc small { display: block; font-weight: 400; color: var(--muted); }
.items .n { text-align: right; white-space: nowrap; }
.items tbody tr:nth-child(even) td { background: #fbfbfd; }
.items thead { display: table-header-group; }
.items tr { break-inside: avoid; page-break-inside: avoid; }
.sum { display: grid; grid-template-columns: 1fr minmax(260px, 340px); gap: 32px; margin-top: 22px; align-items: start; }
.taxnotes p { margin: 0 0 4px; color: var(--muted); font-size: 12px; }
.totals td { padding: 6px 12px; }
.totals td.n { text-align: right; white-space: nowrap; }
.totals tr.grand td { padding-top: 14px; padding-bottom: 12px; border-top: 1.5px solid var(--ink); font: 700 22px/1.2 "Space Grotesk Kit", "Inter Kit", system-ui, sans-serif; letter-spacing: -.02em; }
.totals tr.less td { color: var(--muted); }
.totals tr.owing td { background: var(--accent-soft); color: var(--accent-ink); font-weight: 750; font-size: 16px; padding: 11px 12px; }
.totals tr.owing td:first-child { border-radius: 10px 0 0 10px; } .totals tr.owing td:last-child { border-radius: 0 10px 10px 0; }
.block { break-inside: avoid; page-break-inside: avoid; }
.pay { display: grid; grid-template-columns: 1.2fr 1fr auto; gap: 14px; margin-top: 32px; }
.card { border: 1px solid var(--line); border-radius: 14px; padding: 16px 18px; background: var(--soft); min-width: 0; }
.card h3 { margin: 0 0 8px; font: 650 13px/1.3 "Inter Kit", system-ui, sans-serif; display: flex; gap: 8px; align-items: center; }
.card h3 svg { width: 15px; height: 15px; fill: var(--accent); }
.card p { margin: 0; color: var(--ink-2); font-size: 13px; white-space: pre-line; overflow-wrap: anywhere; }
.card .ref { margin-top: 10px; font-size: 12px; color: var(--muted); }
.card .ref code { font: 650 12px ui-monospace, "SF Mono", Menlo, Consolas, monospace; color: var(--ink); background: #fff; border: 1px solid var(--line); padding: 2px 6px; border-radius: 6px; }
.paybtn { display: inline-flex; align-items: center; justify-content: center; gap: 8px; margin-top: 4px; padding: 11px 18px; border-radius: 11px;
  background: var(--accent); color: var(--on-accent, #fff); font-weight: 650; text-decoration: none; box-shadow: 0 10px 22px -12px var(--accent); }
.paybtn small { display: block; }
.link-text { display: block; margin-top: 8px; font-size: 11px; color: var(--muted); overflow-wrap: anywhere; }
.qrcard { display: grid; justify-items: center; align-content: start; gap: 6px; text-align: center; background: #fff; }
.qrcard .label { margin: 0; }
.qr { display: block; width: 116px; height: 116px; }
.thanks { margin-top: 30px; display: flex; gap: 12px; align-items: center; padding: 14px 18px; border-radius: 14px; background: #ecf8f1; color: var(--good); font-weight: 650; }
.thanks i { width: 26px; height: 26px; border-radius: 50%; background: var(--good); flex: none; position: relative; }
.thanks i::after { content: ""; position: absolute; left: 9px; top: 6px; width: 6px; height: 11px; border: solid #fff; border-width: 0 2.5px 2.5px 0; transform: rotate(45deg); }
.history { margin-top: 28px; }
.history h3, .notes h3 { margin: 0 0 8px; font-size: 10.5px; font-weight: 700; text-transform: uppercase; letter-spacing: .09em; color: var(--faint); }
.history td { padding: 8px 0; border-bottom: 1px solid var(--line); font-size: 13px; }
.history td.n { text-align: right; }
.notes { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; margin-top: 28px; }
.notes p { margin: 0; color: var(--ink-2); font-size: 13px; white-space: pre-line; }
.foot { margin-top: 40px; padding-top: 16px; border-top: 1px solid var(--line); display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap;
  color: var(--faint); font-size: 11.5px; }
.explain { margin: 0 0 24px; padding: 14px 18px; border-left: 3px solid var(--accent); background: var(--soft); border-radius: 0 12px 12px 0; color: var(--ink-2); }
.dialog { border: 0; border-radius: 18px; padding: 0; width: min(420px, calc(100vw - 32px)); background: #11142a; color: #eef0ff;
  box-shadow: 0 30px 80px -20px rgba(0,0,0,.7), 0 0 0 1px rgba(255,255,255,.1); }
.dialog::backdrop { background: rgba(4,5,12,.6); backdrop-filter: blur(4px); }
.dialog form { padding: 22px; display: grid; gap: 14px; }
.dialog h2 { margin: 0; font: 650 19px/1.2 "Space Grotesk Kit", "Inter Kit", system-ui, sans-serif; }
.dialog label { display: grid; gap: 6px; font-size: 12.5px; color: #b6bbd6; font-weight: 600; }
.dialog input, .dialog select { height: 42px; border-radius: 11px; border: 1px solid rgba(255,255,255,.16); background: rgba(255,255,255,.05); color: #fff; padding: 0 12px; font: inherit; }
.dialog input:focus, .dialog select:focus { outline: 2px solid var(--accent); outline-offset: 1px; }
.dialog .row { display: flex; gap: 8px; justify-content: flex-end; }
.dialog button { height: 40px; padding: 0 16px; border-radius: 11px; border: 1px solid rgba(255,255,255,.16); background: transparent; color: #fff; font: 600 14px "Inter Kit", system-ui, sans-serif; cursor: pointer; }
.dialog button.primary { background: var(--accent); border-color: transparent; }
.dialog .err { color: #fca5a5; font-size: 13px; min-height: 1em; margin: 0; }
@media (max-width: 720px) {
  .wrap { padding: 0 0 40px; } .sheet { padding: 34px 20px 28px; border-radius: 0; }
  .head { grid-template-columns: 1fr; gap: 18px; } .title { text-align: left; } .title h1 { font-size: 26px; }
  .stamp { top: 26px; right: 18px; font-size: 15px; }
  .facts { grid-template-columns: 1fr 1fr; } .facts > div:nth-child(3) { border-left: 0; } .facts > div:nth-child(n+3) { border-top: 1px solid var(--line); }
  .items th.u, .items td.u, .items th.g, .items td.g { display: none; } .items td.desc { width: auto; }
  .sum, .pay, .notes { grid-template-columns: 1fr; } .qrcard { justify-items: start; text-align: left; }
  .bar { gap: 6px; padding: 8px 10px; } .bar .crumb small { display: none; } .bar .crumb { order: -1; width: 100%; }
  .bar .lbl { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  .bar a, .bar button, .bar select { padding: 0 11px; } .bar button.primary { margin-left: auto; }
  .stamp { font-size: 14px; padding: 5px 10px; transform-origin: left center; }
}
@page { size: __PAPER__; margin: 14mm 14mm 16mm; }
@media print { body { background: #fff; }
  body::before, .bar, .toast, .dialog { display: none !important; }
  .wrap { padding: 0; } .sheet { box-shadow: none; margin: 0; max-width: none; padding: 0; border-radius: 0; overflow: visible; }
  .sheet::before { display: none; }
  * { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  a { color: inherit; } .pay, .notes, .sum, .history, .thanks { break-inside: avoid; page-break-inside: avoid; }
  .items tbody tr:nth-child(even) td { background: transparent; }
}
"""

ICONS = {
    "print": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 3h10v4H7zM5 9h14a3 3 0 0 1 3 3v5h-4v4H6v-4H2v-5a3 3 0 0 1 3-3zm3 7v3h8v-3zm10-4.5a1 1 0 1 0 0 2 1 1 0 0 0 0-2z"/></svg>',
    "link": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10.6 13.4a1 1 0 0 1 0-1.4l3-3a1 1 0 1 1 1.4 1.4l-3 3a1 1 0 0 1-1.4 0zM8.5 19.5a4.2 4.2 0 0 1-3-7.2l2.1-2.1 1.4 1.4-2.1 2.1a2.2 2.2 0 0 0 3.1 3.1l2.1-2.1 1.4 1.4-2.1 2.1a4.2 4.2 0 0 1-2.9 1.3zm8-5.7-1.4-1.4 2.1-2.1a2.2 2.2 0 0 0-3.1-3.1L12 9.3l-1.4-1.4 2.1-2.1a4.2 4.2 0 0 1 5.9 5.9z"/></svg>',
    "send": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 11.5 21 3l-8.5 18-2.2-7.3zm4.3-.2 4.4 1.4 1.4 4.4 4.6-10.4z"/></svg>',
    "cash": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 6h20v12H2zm2 2v8h16V8zm8 1.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5z"/></svg>',
    "back": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14.7 5.3a1 1 0 0 1 0 1.4L9.4 12l5.3 5.3a1 1 0 1 1-1.4 1.4l-6-6a1 1 0 0 1 0-1.4l6-6a1 1 0 0 1 1.4 0z"/></svg>',
    "bank": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2 2 7v2h20V7zM4 11h2v7H4zm5 0h2v7H9zm4 0h2v7h-2zm5 0h2v7h-2zM2 20h20v2H2z"/></svg>',
    "card": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 5h20v14H2zm2 2v2h16V7zm0 5v5h16v-5z"/></svg>',
}

SCRIPT = """
(function(){
  try { var saved = localStorage.getItem("kit-theme"); if (saved === "dark") document.body.dataset.viewer = "dark"; } catch (e) {}
  var themeBtn = document.querySelector("[data-viewer-theme]");
  if (themeBtn) themeBtn.addEventListener("click", function(){
    var dark = document.body.dataset.viewer === "dark";
    document.body.dataset.viewer = dark ? "light" : "dark";
    try { localStorage.setItem("kit-theme", dark ? "light" : "dark"); } catch (e) {}
  });
  var layoutSel = document.querySelector("[data-layout-pick]");
  if (layoutSel) layoutSel.addEventListener("change", function(){
    var url = new URL(location.href); url.searchParams.set("layout", layoutSel.value); location.assign(url.toString());
  });
  var lang = document.documentElement.lang || "en";
  try { var f = new Intl.DateTimeFormat(lang, {day:"numeric", month:"short", year:"numeric"});
    document.querySelectorAll("time[datetime]").forEach(function(el){ var d = new Date(el.getAttribute("datetime") + "T12:00:00"); if (!isNaN(d)) el.textContent = f.format(d); }); } catch (e) {}
  var toast = document.querySelector(".toast");
  function say(text){ if (!toast) return; toast.textContent = text; toast.classList.add("show"); setTimeout(function(){ toast.classList.remove("show"); }, 2200); }
  var paper = document.querySelector("[data-paper]"), sheet = document.getElementById("paper-size");
  if (paper && sheet) paper.addEventListener("change", function(){ sheet.textContent = "@page { size: " + paper.value + "; }"; });
  document.querySelector("[data-print]")?.addEventListener("click", function(){ window.print(); });
  document.querySelector("[data-copy]")?.addEventListener("click", function(){
    var url = location.href; (navigator.clipboard ? navigator.clipboard.writeText(url) : Promise.reject()).then(function(){ say(document.body.dataset.copied); }, function(){ prompt("", url); });
  });
  var csrf = document.body.dataset.csrf || "";
  function post(path, body){ return fetch(path, {method:"POST", credentials:"same-origin", headers:{"Content-Type":"application/json","Accept":"application/json","X-CSRF-Token":csrf}, body: JSON.stringify(body || {})})
    .then(function(r){ return r.json().catch(function(){ return {}; }).then(function(j){ if (!r.ok) throw new Error(j.detail || "Request failed"); return j; }); }); }
  var send = document.querySelector("[data-send]");
  if (send) send.addEventListener("click", function(){ send.disabled = true; post(send.dataset.send).then(function(j){ say(j.delivery || document.body.dataset.done); setTimeout(function(){ location.reload(); }, 900); }, function(e){ say(e.message); send.disabled = false; }); });
  var dialog = document.querySelector("dialog.dialog"), pay = document.querySelector("[data-pay]");
  if (dialog && pay) {
    pay.addEventListener("click", function(){ dialog.showModal(); dialog.querySelector("input").focus(); });
    dialog.querySelector("[data-close]").addEventListener("click", function(){ dialog.close(); });
    dialog.querySelector("form").addEventListener("submit", function(ev){ ev.preventDefault(); var form = ev.target, err = form.querySelector(".err");
      var cents = Math.round(parseFloat(form.amount.value || "0") * 100);
      if (!(cents > 0)) { err.textContent = form.dataset.bad; form.amount.focus(); return; }
      post(pay.dataset.pay, {amount_cents: cents, method: form.method.value, reference: form.reference.value}).then(function(){ location.reload(); }, function(e){ err.textContent = e.message; }); });
  }
})();
"""


def _initials(name: str) -> str:
    bits = [b for b in name.replace("&", " ").split() if b[:1].isalnum()]
    return ("".join(b[0] for b in bits[:2]) or "•").upper()


def _date(value: str | None) -> str:
    if not value:
        return "—"
    return f'<time datetime="{escape(value[:10])}">{escape(value[:10])}</time>'


# Six pre-made document templates (invoices, receipts, credit notes, return slips & statements).
LAYOUT_CSS = {
    "modern": "",
    "classic": """
.sheet::before { display: none; }
.title h1, .seller .name, .totals tr.grand td, .facts .due strong { font-family: Georgia, "Times New Roman", "Songti SC", serif; letter-spacing: 0; }
.facts { border-radius: 0; border-left: 0; border-right: 0; border-color: var(--ink); } .facts .due { background: transparent; }
.mark { border-radius: 50%; background: var(--accent); box-shadow: none; }
.head { padding-bottom: 22px; border-bottom: 1px solid var(--ink); }
""",
    "bold": """
.sheet::before { display: none; }
.head { margin: -56px -60px 30px; padding: 40px 60px 34px; background: var(--accent); }
.head, .head .seller p, .head .seller .name, .head .seller .abn, .head .title h1, .head .title .no { color: var(--on-accent, #fff); }
.head .logo { background: #fff; padding: 8px 10px; border-radius: 12px; }
.head .mark { background: rgba(255,255,255,.18); box-shadow: none; }
.head .stamp { mix-blend-mode: normal; background: #fff; }
.items th { background: var(--accent-soft); border-bottom-color: var(--accent); }
@media (max-width: 720px) { .head { margin: -34px -20px 24px; padding: 28px 20px; } }
@media print { .head { margin: 0 0 24px; padding: 26px 28px; border-radius: 12px; } }
""",
    "minimal": """
.sheet::before { display: none; }
.sheet { border-radius: 8px; }
.mark { background: var(--ink); color: #fff; box-shadow: none; border-radius: 8px; }
.facts { border: 0; border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); border-radius: 0; }
.facts > div { border-left: 0; padding: 14px 12px 14px 0; }
.facts .due { background: transparent; } .facts .due strong { color: var(--ink); }
.items th { border-bottom: 1px solid var(--ink); }
.items tbody tr:nth-child(even) td { background: transparent; }
.totals tr.owing td { background: var(--soft); color: var(--ink); }
.pay .card { background: #fff; }
""",
    "editorial": """
.sheet::before { inset: 0 auto 0 0; width: 8px; height: auto; background: linear-gradient(180deg, var(--accent), color-mix(in srgb, var(--accent) 45%, #0f172a)); }
.sheet { padding-left: 68px; }
.title h1 { font-size: 34px; letter-spacing: -.04em; text-transform: uppercase; }
.facts { background: var(--soft); border-color: transparent; }
.facts .due { background: var(--ink); color: #fff; }
.facts .due .label { color: rgba(255,255,255,.65); } .facts .due strong { color: #fff; }
.items th { border-bottom: 2px solid var(--accent); color: var(--ink-2); }
.totals tr.grand td { border-top: 2px solid var(--accent); }
@media (max-width: 720px) { .sheet { padding-left: 28px; } }
""",
    "compact": """
.sheet { max-width: 400px; padding: 28px 24px 24px; border-radius: 12px; font-size: 12.5px; }
.sheet::before { height: 4px; }
.head { grid-template-columns: 1fr; gap: 12px; text-align: center; padding-bottom: 14px; border-bottom: 1px dashed var(--line); }
.brand { flex-direction: column; align-items: center; gap: 8px; }
.title { text-align: center; } .title h1 { font-size: 20px; }
.stamp { margin-top: 8px; font-size: 13px; padding: 4px 10px; transform: none; }
.facts { grid-template-columns: 1fr 1fr; margin: 16px 0; border-radius: 8px; }
.facts > div { padding: 8px 10px; } .facts > div:nth-child(3) { border-left: 0; } .facts > div:nth-child(n+3) { border-top: 1px solid var(--line); }
.facts .due strong { font-size: 16px; }
.items th, .items td { padding: 7px 4px; font-size: 12px; } .items th.u, .items td.u, .items th.g, .items td.g { display: none; }
.sum, .pay, .notes, .signoff { grid-template-columns: 1fr; gap: 12px; }
.totals tr.grand td { font-size: 16px; }
.qrcard { justify-items: center; } .qr { width: 92px; height: 92px; }
.foot { margin-top: 20px; justify-content: center; text-align: center; }
@media print { @page { size: 80mm auto; margin: 4mm; } .sheet { max-width: 72mm; } }
""",
}


def _brand_extras(brand: dict | None) -> tuple[str, str]:
    """Extra CSS (text colour on the brand colour and the chosen layout) and the favicon tag for a document page."""
    brand = brand or {}
    on = (brand.get("palette") or {}).get("on_primary") or "#ffffff"
    on = on if len(on) == 7 and on.startswith("#") else "#ffffff"
    css = f":root {{ --on-accent: {on}; }}" + LAYOUT_CSS.get(brand.get("layout") or "modern", "")
    icon = brand.get("favicon") or "/static/logo.svg"
    kind = "image/png" if icon.startswith("/brand/") else "image/svg+xml"
    return css, f'<link rel="icon" href="{escape(icon)}" type="{kind}">'


def _accent(brand: dict, cfg: dict) -> str:
    chosen = brand.get("accent") or (cfg or {}).get("invoice_accent") or (brand.get("colours") or {}).get("blue") or "#6d4aff"
    chosen = str(chosen)
    if not (chosen.startswith("#") and len(chosen) in (4, 7) and all(c in "0123456789abcdefABCDEF" for c in chosen[1:])):
        return "#6d4aff"
    return chosen


def _logo(brand: dict, cfg: dict) -> str:
    logo = (brand.get("logo") if brand.get("has_logo") else "") or (cfg or {}).get("invoice_logo") or brand.get("logo") or ""
    if logo and (logo.startswith("https://") or logo.startswith("/static/") or logo.startswith("/media/b/") or logo.startswith("/brand/logo")):
        return logo
    return ""


def _page(title: str, accent: str, body: str, *, bar: str = "", csrf: str = "", country: str = "", buttons: str = "",
          brand: dict | None = None) -> str:
    lang = escape(get_locale())
    paper = "Letter" if (country or "").upper() in LETTER_COUNTRIES else "A4"
    extra_css, icon = _brand_extras(brand)
    style = STYLE.replace("__ACCENT__", escape(accent)).replace("__PAPER__", paper) + extra_css
    active_layout = (brand or {}).get("layout") if (brand or {}).get("layout") in VALID_LAYOUTS else "modern"
    layout_labels = {
        "modern": t("brandkit.layout.modern"),
        "classic": t("brandkit.layout.classic"),
        "bold": t("brandkit.layout.bold"),
        "minimal": t("brandkit.layout.minimal"),
        "editorial": t("brandkit.layout.editorial"),
        "compact": t("brandkit.layout.compact"),
    }
    layout_opts = "".join(
        f'<option value="{name}"{" selected" if name == active_layout else ""}>{escape(layout_labels[name])}</option>'
        for name in VALID_LAYOUTS
    )
    options = "".join(f'<option value="{size}"{" selected" if size == paper else ""}>{size}</option>' for size in ("A4", "Letter"))
    actions = (
        f'<nav class="bar" aria-label="{escape(t("invoice.actions"))}"><a href="/">{ICONS["back"]}<span class="lbl">{escape(t("invoice.back"))}</span></a>'
        f'<div class="crumb">{bar}</div>'
        f'<select data-layout-pick aria-label="{escape(t("brandkit.section.layout"))}">{layout_opts}</select>'
        f'<select data-paper aria-label="{escape(t("invoice.paper"))}">{options}</select>'
        f'<button type="button" data-viewer-theme aria-label="{escape(t("theme.toDark"))}">◐</button>'
        f'<button type="button" data-copy>{ICONS["link"]}<span class="lbl">{escape(t("invoice.copyLink"))}</span></button>{buttons}'
        f'<button type="button" class="primary" data-print>{ICONS["print"]}{escape(t("invoice.print"))}</button></nav>'
    )
    return (f"<!doctype html><html lang=\"{lang}\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<meta name=\"robots\" content=\"noindex\">{icon}<title>{escape(title)}</title><style>{style}</style><style id=\"paper-size\"></style></head>"
            f"<body data-csrf=\"{escape(csrf)}\" data-copied=\"{escape(t('invoice.copied'))}\" data-done=\"{escape(t('invoice.done'))}\">"
            f"{actions}{body}<div class=\"toast\" role=\"status\" aria-live=\"polite\"></div><script>{SCRIPT}</script></body></html>")


def _seller_block(seller: dict, brand: dict, cfg: dict) -> str:
    trading = seller.get("business_name") or brand.get("business_name", "")
    name = seller.get("legal_name") or trading
    logo = _logo(brand, cfg)
    mark = f'<img class="logo" src="{escape(logo)}" alt="">' if logo else f'<span class="mark" aria-hidden="true">{escape(_initials(trading or name))}</span>'
    lines = [f'<p class="name">{escape(name)}</p>']
    if seller.get("legal_name") and trading and trading != seller["legal_name"]:
        lines.append(f"<p>{escape(t('invoice.tradingAs', name=trading))}</p>")
    number = seller.get("business_number") or cfg.get("business_number")
    if number:
        label = seller.get("business_number_label") or cfg.get("business_number_label") or ""
        lines.append(f'<p class="abn">{escape(label)} {escape(number)}</p>')
    address = seller.get("business_address") or cfg.get("business_address") or (brand.get("contact") or {}).get("address", "")
    if address:
        lines.append(f"<p>{escape(address)}</p>")
    contact = brand.get("contact") or {}
    extra = " · ".join(bit for bit in (contact.get("email", ""), contact.get("phone", ""), contact.get("website", "")) if bit)
    if extra:
        lines.append(f"<p>{escape(extra)}</p>")
    return f'<div class="brand">{mark}<div class="seller">{"".join(lines)}</div></div>'


def _foot(seller: dict, brand: dict, cfg: dict, currency: str, number: str) -> str:
    footer = seller.get("invoice_footer") or cfg.get("invoice_footer") or ""
    name = seller.get("business_name") or brand.get("business_name", "")
    left = escape(footer) if footer else escape(t("invoice.thanksBusiness"))
    return (f'<footer class="foot"><span>{left}</span>'
            f'<span>{escape(name)} · {escape(number)} · {escape(t("invoice.amountsIn", currency=currency))}</span></footer>')


def _line_tax(lines: list[dict], invoice: dict, registered: bool) -> list[int]:
    """Per-line GST, nudged so the column adds up to the invoice's GST exactly."""
    rate = int(invoice.get("tax_rate_bp") or 0)
    total_tax = int(invoice.get("tax_cents") or 0)
    if not registered or rate <= 0 or not total_tax:
        return [0] * len(lines)
    inclusive = bool(invoice.get("prices_include_tax"))
    out = []
    for line in lines:
        if not line.get("taxable"):
            out.append(0)
            continue
        cents = Decimal(int(line["line_cents"]))
        value = cents * rate / (10000 + rate) if inclusive else cents * rate / 10000
        out.append(int(value.quantize(Decimal(1))))
    gap = total_tax - sum(out)
    for i in reversed(range(len(lines))):
        if lines[i].get("taxable") and gap:
            out[i] += gap
            break
    return out


def invoice_html(invoice: dict, *, currency: str, brand: dict, cfg: dict, manage: bool = False, csrf: str = "") -> str:
    seller = invoice.get("seller") or {}
    registered = bool(seller.get("tax_registered")) if seller else cfg["tax_registered"]
    taxed = registered and bool(invoice.get("tax_rate_bp"))
    tax_label = seller.get("tax_label") or cfg["tax_label"]
    title_key = seller.get("title_key") or cfg["title_key"]
    if invoice["status"] == "draft":
        heading = t("invoice.draftHeading")
    elif registered:
        heading = t(title_key)
    else:
        heading = t("doctitle.plain")
    accent = _accent(brand, cfg)
    buyer = invoice.get("buyer") or {}
    buyer_name = f"{buyer.get('first_name', '')} {buyer.get('last_name', '')}".strip()
    number = invoice.get("number") or t("invoice.noNumber")
    lines = invoice["lines"]
    line_tax = _line_tax(lines, invoice, taxed)
    rows, any_free = [], False
    for line, gst in zip(lines, line_tax):
        if taxed and not line["taxable"]:
            any_free = True
        gst_cell = escape(money(gst, currency)) if taxed and line["taxable"] else ("—" if taxed else "")
        rows.append(
            f'<tr><td class="desc">{escape(line["description"])}{" *" if taxed and line["taxable"] else ""}</td>'
            f'<td class="n">{escape(quantity(line["quantity_x100"]))}</td><td class="n u">{escape(money(line["unit_cents"], currency))}</td>'
            + (f'<td class="n g">{gst_cell}</td>' if taxed else "")
            + f'<td class="n">{escape(money(line["line_cents"], currency))}</td></tr>'
        )
    inclusive = bool(invoice.get("prices_include_tax"))
    totals = []
    if taxed:
        rate = Decimal(int(invoice["tax_rate_bp"])) / Decimal(100)
        totals.append(f"<tr><td>{escape(t('invoice.subtotalExcl', tax=tax_label))}</td><td class=\"n\">{escape(money(invoice['subtotal_cents'], currency))}</td></tr>")
        totals.append(f"<tr><td>{escape(t('invoice.taxLine', tax=tax_label, rate=f'{rate.normalize():f}'))}</td><td class=\"n\">{escape(money(invoice['tax_cents'], currency))}</td></tr>")
    totals.append(f"<tr class=\"grand\"><td>{escape(t('invoice.total'))}</td><td class=\"n\">{escape(money(invoice['amount_cents'], currency))}</td></tr>")
    if invoice.get("credited_cents"):
        totals.append(f"<tr class=\"less\"><td>{escape(t('invoice.credited'))}</td><td class=\"n\">{escape(money(-invoice['credited_cents'], currency))}</td></tr>")
    if invoice.get("paid_cents"):
        totals.append(f"<tr class=\"less\"><td>{escape(t('invoice.paid'))}</td><td class=\"n\">{escape(money(-invoice['paid_cents'], currency))}</td></tr>")
    status = invoice.get("payment_status", "")
    if status not in {"draft", "void"}:
        if invoice.get("credit_balance_cents"):
            totals.append(f"<tr class=\"owing\"><td>{escape(t('invoice.inCredit'))}</td><td class=\"n\">{escape(money(invoice['credit_balance_cents'], currency))}</td></tr>")
        else:
            totals.append(f"<tr class=\"owing\"><td>{escape(t('invoice.amountDue'))}</td><td class=\"n\">{escape(money(invoice.get('balance_cents', invoice['amount_cents']), currency))}</td></tr>")
    notes = []
    if taxed:
        notes.append(t("invoice.taxableMarker", tax=tax_label))
        if any_free:
            notes.append(t("invoice.taxFreeMarker", tax=tax_label))
        if inclusive:
            notes.append(t("invoice.totalIncludes", tax=tax_label))
    elif not registered and cfg.get("country") == "AU":
        notes.append(t("invoice.notRegistered"))
    stamp = ""
    if status and status not in {"unpaid"}:
        small = ""
        if status == "paid":
            last = [p for p in invoice.get("payments", []) if not p.get("voided_at") and p.get("kind") != "refund"]
            if last:
                small = f"<small>{_date(last[-1].get('received_on'))}</small>"
        stamp = f'<div class="stamp {escape(status)}" aria-hidden="true">{escape(t("status." + status))}{small}</div>'
    payments = [p for p in invoice.get("payments", []) if not p.get("voided_at")]
    history = "".join(
        f"<tr><td>{_date(p['received_on'])}</td><td>{escape(t('status.' + p['method']))}"
        f"{' · ' + escape(t('status.refund')) if p['kind'] == 'refund' else ''}</td><td>{escape(p['receipt_number'])}</td>"
        f"<td class=\"n\">{escape(money(-p['amount_cents'] if p['kind'] == 'refund' else p['amount_cents'], currency))}</td></tr>"
        for p in payments
    )
    balance = int(invoice.get("balance_cents") or 0)
    bank = seller.get("bank_details") or cfg.get("bank_details")
    url = invoice.get("payment_url") or ""
    pay_block = ""
    if balance > 0 and status not in {"draft", "void"} and (bank or url):
        cards = []
        ref = f'<p class="ref">{escape(t("invoice.referenceLabel"))}: <code>{escape(invoice.get("number") or "")}</code></p>'
        if bank:
            cards.append(f'<div class="card"><h3>{ICONS["bank"]}{escape(t("invoice.bankTransfer"))}</h3><p>{escape(bank)}</p>{ref}</div>')
        if url:
            cards.append(f'<div class="card"><h3>{ICONS["card"]}{escape(t("invoice.payOnline"))}</h3>'
                         f'<a class="paybtn" href="{escape(url)}">{escape(t("invoice.payAmount", amount=money(balance, currency)))}</a>'
                         f'<span class="link-text">{escape(url)}</span>{"" if bank else ref}</div>')
            try:
                code = qr.svg(url, size=116, label=t("invoice.scanToPay"))
                cards.append(f'<div class="card qrcard">{code}<span class="label">{escape(t("invoice.scanToPay"))}</span></div>')
            except ValueError:
                pass
        style = "" if len(cards) == 3 else f' style="grid-template-columns: repeat({len(cards)}, 1fr)"'
        pay_block = f'<section class="pay block"{style} aria-label="{escape(t("invoice.howToPay"))}">{"".join(cards)}</section>'
    elif status == "paid":
        pay_block = f'<div class="thanks block"><i></i>{escape(t("invoice.paidThanks"))}</div>'
    terms_days = int(cfg.get("payment_terms_days") or 0)
    terms = t("invoice.termsDays", count=terms_days) if terms_days else t("invoice.termsNow")
    note_block = (
        f'<section class="notes block"><div><h3>{escape(t("invoice.notesHeading"))}</h3><p>{escape(invoice.get("notes") or "—")}</p></div>'
        f'<div><h3>{escape(t("invoice.terms"))}</h3><p>{escape(terms)}</p></div></section>'
    )
    tax_head = f'<th class="n g">{escape(tax_label)}</th>' if taxed else ""
    owing = invoice.get("credit_balance_cents") and t("invoice.inCredit") or t("invoice.amountDue")
    owing_value = invoice.get("credit_balance_cents") or invoice.get("balance_cents", invoice["amount_cents"])
    body = f"""<div class="wrap"><main class="sheet">
<header class="head">{_seller_block(seller, brand, cfg)}
<div class="title"><h1>{escape(heading)}</h1><div class="no">{escape(number)}</div>{stamp}</div></header>
<section class="facts">
<div><span class="label">{escape(t('invoice.billTo'))}</span><strong>{escape(buyer_name or '—')}</strong><span class="sub">{escape(buyer.get('email', ''))}</span></div>
<div><span class="label">{escape(t('invoice.dateIssued'))}</span><strong>{_date(invoice.get('issue_date'))}</strong></div>
<div><span class="label">{escape(t('invoice.dateDue'))}</span><strong>{_date(invoice.get('due_date'))}</strong></div>
<div class="due"><span class="label">{escape(owing)}</span><strong>{escape(money(owing_value, currency))}</strong></div>
</section>
<table class="items"><thead><tr><th>{escape(t('finance.description'))}</th><th class="n">{escape(t('invoice.qty'))}</th><th class="n u">{escape(t('invoice.unit'))}</th>{tax_head}<th class="n">{escape(t('finance.amount'))}</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<section class="sum block"><div class="taxnotes">{''.join(f'<p>{escape(n)}</p>' for n in notes)}</div><table class="totals"><tbody>{''.join(totals)}</tbody></table></section>
{pay_block}
{f'<section class="history block"><h3>{escape(t("invoice.payments"))}</h3><table><tbody>{history}</tbody></table></section>' if history else ''}
{note_block}
{_foot(seller, brand, cfg, currency, number)}
</main></div>"""
    pill = f'<span class="pill {escape(status)}">{escape(t("status." + status))}</span>' if status else ""
    bar = f"<span>{escape(number)}</span>{pill}<small>{escape(buyer_name)}</small>"
    extra, dialog = "", ""
    if manage and invoice.get("id"):
        if invoice["status"] == "approved" and not invoice.get("voided_at"):
            extra += f'<button type="button" data-send="/api/invoices/{int(invoice["id"])}/send">{ICONS["send"]}<span class="lbl">{escape(t("invoice.sendNow"))}</span></button>'
        if balance > 0 and status not in {"draft", "void"}:
            extra += f'<button type="button" data-pay="/api/invoices/{int(invoice["id"])}/payments">{ICONS["cash"]}<span class="lbl">{escape(t("invoice.recordPayment"))}</span></button>'
            methods = "".join(f'<option value="{m}">{escape(t("status." + m))}</option>' for m in ("bank", "payid", "card", "stripe", "apple_pay", "google_pay", "cash", "link", "other"))
            dialog = (f'<dialog class="dialog"><form method="dialog" data-bad="{escape(t("error.lineAmount"))}"><h2>{escape(t("invoice.recordPayment"))}</h2>'
                      f'<label>{escape(t("finance.amount"))}<input name="amount" inputmode="decimal" value="{Decimal(balance) / 100:.2f}" required></label>'
                      f'<label>{escape(t("invoice.method"))}<select name="method">{methods}</select></label>'
                      f'<label>{escape(t("invoice.referenceLabel"))}<input name="reference" maxlength="120" autocomplete="off"></label>'
                      f'<p class="err" role="alert"></p><div class="row"><button type="button" data-close>{escape(t("invoice.cancel"))}</button>'
                      f'<button class="primary">{escape(t("invoice.save"))}</button></div></form></dialog>')
    return _page(f"{heading} {invoice.get('number') or ''}".strip(), accent, body + dialog, bar=bar, csrf=csrf if manage else "", brand=brand,
                 country=cfg.get("country", ""), buttons=extra)


def receipt_html(payment: dict, invoice: dict | None, *, currency: str, brand: dict, cfg: dict, buyer: dict) -> str:
    seller = (invoice or {}).get("seller") or {
        "business_name": brand.get("business_name", ""), "legal_name": cfg["legal_name"],
        "business_number": cfg["business_number"], "business_number_label": cfg["business_number_label"],
        "business_address": cfg["business_address"],
    }
    accent = _accent(brand, cfg)
    buyer_name = f"{buyer.get('first_name', '')} {buyer.get('last_name', '')}".strip()
    refund = payment["kind"] == "refund"
    voided = bool(payment.get("voided_at"))
    status = "void" if voided else ("refunded" if refund else "paid")
    stamp = f'<div class="stamp {status}" aria-hidden="true">{escape(t("status." + status))}<small>{_date(payment.get("received_on"))}</small></div>'
    rows = [
        (t("invoice.kind"), escape(t("status." + payment["kind"]))),
        (t("invoice.method"), escape(t("status." + payment["method"]))),
    ]
    if invoice:
        rows.append((t("invoice.forInvoice"), escape(invoice.get("number") or "")))
    if payment.get("reference"):
        rows.append((t("invoice.referenceLabel"), escape(payment["reference"])))
    detail = "".join(f'<tr><td class="desc">{escape(k)}</td><td class="n">{v}</td></tr>' for k, v in rows)
    totals = [f'<tr class="grand"><td>{escape(t("invoice.amountReceived") if not refund else t("invoice.amountRefunded"))}</td>'
              f'<td class="n">{escape(money(payment["amount_cents"], currency))}</td></tr>']
    if invoice:
        totals.append(f'<tr class="owing"><td>{escape(t("invoice.balance"))}</td><td class="n">{escape(money(invoice["balance_cents"], currency))}</td></tr>')
    number = payment["receipt_number"]
    body = f"""<div class="wrap"><main class="sheet">
<header class="head">{_seller_block(seller, brand, cfg)}
<div class="title"><h1>{escape(t('invoice.receipt'))}</h1><div class="no">{escape(number)}</div>{stamp}</div></header>
<section class="facts">
<div><span class="label">{escape(t('invoice.receivedFrom'))}</span><strong>{escape(buyer_name or '—')}</strong><span class="sub">{escape(buyer.get('email', ''))}</span></div>
<div><span class="label">{escape(t('invoice.received'))}</span><strong>{_date(payment.get('received_on'))}</strong></div>
<div><span class="label">{escape(t('invoice.method'))}</span><strong>{escape(t('status.' + payment['method']))}</strong></div>
<div class="due"><span class="label">{escape(t('finance.amount'))}</span><strong>{escape(money(-payment['amount_cents'] if refund else payment['amount_cents'], currency))}</strong></div>
</section>
<table class="items"><thead><tr><th>{escape(t('invoice.detail'))}</th><th class="n"></th></tr></thead><tbody>{detail}</tbody></table>
<section class="sum block"><div class="taxnotes"><p>{escape(t('invoice.receiptNote'))}</p></div><table class="totals"><tbody>{''.join(totals)}</tbody></table></section>
{'' if refund or voided else f'<div class="thanks block"><i></i>{escape(t("invoice.receiptThanks"))}</div>'}
{_foot(seller, brand, cfg, currency, number)}
</main></div>"""
    bar = f'<span>{escape(number)}</span><span class="pill {status}">{escape(t("status." + status))}</span><small>{escape(buyer_name)}</small>'
    return _page(f"{t('invoice.receipt')} {number}", accent, body, bar=bar, country=cfg.get("country", ""), brand=brand)


REASON_KEYS = {
    "cancellation": "status.cancellation", "no_show_waiver": "status.no_show_waiver", "service_issue": "status.service_issue",
    "goodwill": "status.goodwill", "product_return": "status.product_return", "other": "status.other",
}


def credit_note_html(refund: dict, invoice: dict, *, currency: str, brand: dict, cfg: dict) -> str:
    """An adjustment note (AU) / credit note that points back to the original tax invoice."""
    seller = invoice.get("seller") or {}
    registered = bool(seller.get("tax_registered")) if seller else cfg["tax_registered"]
    taxed = registered and bool(invoice.get("tax_rate_bp")) and bool(refund.get("tax_cents"))
    tax_label = seller.get("tax_label") or cfg["tax_label"]
    accent = _accent(brand, cfg)
    au = (cfg.get("country") or "").upper() == "AU"
    heading = t("credit.adjustment") if (au and registered) else t("credit.title")
    buyer = invoice.get("buyer") or {}
    buyer_name = f"{buyer.get('first_name', '')} {buyer.get('last_name', '')}".strip()
    try:
        lines = refund.get("lines") or json.loads(refund.get("lines_json") or "[]")
    except ValueError:
        lines = []
    amount = int(refund["amount_cents"])
    gst = int(refund.get("tax_cents") or 0)
    inv_number = invoice.get("number") or ""
    if lines:
        rows = "".join(
            f'<tr><td class="desc">{escape(line["description"])}{" *" if taxed and line.get("taxable") else ""}</td>'
            f'<td class="n">{escape(quantity(line["quantity_x100"]))}</td><td class="n u">{escape(money(line["unit_cents"], currency))}</td>'
            f'<td class="n">{escape(money(-int(line["line_cents"]), currency))}</td></tr>'
            for line in lines
        )
    else:
        rows = (f'<tr><td class="desc">{escape(t("credit.adjustLine", number=inv_number))}</td><td class="n">1</td>'
                f'<td class="n u">{escape(money(amount, currency))}</td><td class="n">{escape(money(-amount, currency))}</td></tr>')
    totals = []
    if taxed:
        totals.append(f'<tr><td>{escape(t("invoice.subtotalExcl", tax=tax_label))}</td><td class="n">{escape(money(-(amount - gst), currency))}</td></tr>')
        totals.append(f'<tr><td>{escape(t("credit.gstAdjust", tax=tax_label))}</td><td class="n">{escape(money(-gst, currency))}</td></tr>')
    totals.append(f'<tr class="grand"><td>{escape(t("credit.total"))}</td><td class="n">{escape(money(-amount, currency))}</td></tr>')
    if taxed:
        explain = t("credit.explain", number=inv_number, date="\x00", tax=tax_label, amount=money(gst, currency))
    else:
        explain = t("credit.explainNoTax", number=inv_number, date="\x00")
    facts_extra = ""
    if refund.get("kind") == "return" or refund.get("items_returned"):
        cond = refund.get("item_condition") or ""
        facts_extra = (f'<section class="notes block"><div><h3>{escape(t("credit.returned"))}</h3><p>{escape(refund.get("items_returned") or "—")}</p></div>'
                       f'<div><h3>{escape(t("credit.condition"))}</h3><p>{escape(t("status." + cond)) if cond else "—"} · '
                       f'{escape(t("credit.restocked"))}: {escape(t("credit.yes") if refund.get("restock") else t("credit.no"))}</p></div></section>')
    number = refund.get("number") or ""
    body = f"""<div class="wrap"><main class="sheet">
<header class="head">{_seller_block(seller, brand, cfg)}
<div class="title"><h1>{escape(heading)}</h1><div class="no">{escape(number)}</div><div class="stamp refunded" aria-hidden="true">{escape(t('credit.title'))}<small>{_date(refund.get('issue_date'))}</small></div></div></header>
<section class="facts">
<div><span class="label">{escape(t('invoice.billTo'))}</span><strong>{escape(buyer_name or '—')}</strong><span class="sub">{escape(buyer.get('email', ''))}</span></div>
<div><span class="label">{escape(t('invoice.dateIssued'))}</span><strong>{_date(refund.get('issue_date'))}</strong></div>
<div><span class="label">{escape(t('credit.original'))}</span><strong>{escape(inv_number)}</strong><span class="sub">{_date(invoice.get('issue_date'))}</span></div>
<div class="due"><span class="label">{escape(t('credit.total'))}</span><strong>{escape(money(amount, currency))}</strong></div>
</section>
<p class="explain">{escape(explain).replace(chr(0), _date(invoice.get("issue_date")))}</p>
<table class="items"><thead><tr><th>{escape(t('finance.description'))}</th><th class="n">{escape(t('invoice.qty'))}</th><th class="n u">{escape(t('invoice.unit'))}</th><th class="n">{escape(t('finance.amount'))}</th></tr></thead>
<tbody>{rows}</tbody></table>
<section class="sum block"><div class="taxnotes"><p>{escape(t('credit.reason'))}: <strong>{escape(t(REASON_KEYS.get(refund.get('reason') or 'other', 'status.other')))}</strong></p>
<p>{escape(t('credit.method'))}: <strong>{escape(t('status.' + (refund.get('method') or 'other')))}</strong></p>
{f'<p>{escape(t("invoice.taxableMarker", tax=tax_label))}</p>' if taxed and lines else ''}</div>
<table class="totals"><tbody>{''.join(totals)}</tbody></table></section>
{facts_extra}
{f'<section class="notes block"><div><h3>{escape(t("invoice.notesHeading"))}</h3><p>{escape(refund.get("notes"))}</p></div><div></div></section>' if refund.get('notes') else ''}
{_foot(seller, brand, cfg, currency, number)}
</main></div>"""
    bar = f'<span>{escape(number)}</span><span class="pill refunded">{escape(t("status.refunded"))}</span><small>{escape(buyer_name)}</small>'
    return _page(f"{heading} {number}", accent, body, bar=bar, country=cfg.get("country", ""), brand=brand)


def return_slip_html(refund: dict, invoice: dict, *, currency: str, brand: dict, cfg: dict) -> str:
    """Printable Return & Restock Slip (RMA) with item condition, restock status and sign-off lines."""
    seller = invoice.get("seller") or {}
    accent = _accent(brand, cfg)
    buyer = invoice.get("buyer") or {}
    buyer_name = f"{buyer.get('first_name', '')} {buyer.get('last_name', '')}".strip()
    rma = refund.get("number") or f"RMA-{int(refund['id']):05d}"
    status = refund.get("status") or "requested"
    amount = int(refund.get("amount_cents") or 0)
    cond = refund.get("item_condition") or ""
    inv_number = invoice.get("number") or ""
    issued = (refund.get("issue_date") or refund.get("created_at") or "")[:10]
    try:
        lines = refund.get("lines") or json.loads(refund.get("lines_json") or "[]")
    except ValueError:
        lines = []
    if lines:
        rows = "".join(
            f'<tr><td class="desc">{escape(line["description"])}</td>'
            f'<td class="n">{escape(quantity(line["quantity_x100"]))}</td>'
            f'<td class="n u">{escape(money(line["unit_cents"], currency))}</td>'
            f'<td class="n">{escape(money(int(line["line_cents"]), currency))}</td></tr>'
            for line in lines
        )
    else:
        desc = refund.get("items_returned") or t("credit.adjustLine", number=inv_number)
        rows = (f'<tr><td class="desc">{escape(desc)}</td><td class="n">1</td>'
                f'<td class="n u">{escape(money(amount, currency))}</td><td class="n">{escape(money(amount, currency))}</td></tr>')
    heading = t("returnSlip.title")
    reason_text = t(REASON_KEYS.get(refund.get("reason") or "other", "status.other"))
    method_text = t("status." + refund["method"]) if refund.get("method") else "—"
    cond_text = t("status." + cond) if cond else "—"
    restock_text = t("credit.yes") if refund.get("restock") else t("credit.no")
    body = f"""<div class="wrap"><main class="sheet">
<header class="head">{_seller_block(seller, brand, cfg)}
<div class="title"><h1>{escape(heading)}</h1><div class="no">{escape(rma)}</div><div class="stamp {escape(status)}" aria-hidden="true">{escape(t('status.' + status))}<small>{_date(issued)}</small></div></div></header>
<section class="facts">
<div><span class="label">{escape(t('invoice.billTo'))}</span><strong>{escape(buyer_name or '—')}</strong><span class="sub">{escape(buyer.get('email', ''))}</span></div>
<div><span class="label">{escape(t('invoice.dateIssued'))}</span><strong>{_date(issued)}</strong></div>
<div><span class="label">{escape(t('credit.original'))}</span><strong>{escape(inv_number)}</strong><span class="sub">{_date(invoice.get('issue_date'))}</span></div>
<div class="due"><span class="label">{escape(t('returnSlip.amount'))}</span><strong>{escape(money(amount, currency))}</strong></div>
</section>
<table class="items"><thead><tr><th>{escape(t('credit.returned'))}</th><th class="n">{escape(t('invoice.qty'))}</th><th class="n u">{escape(t('invoice.unit'))}</th><th class="n">{escape(t('finance.amount'))}</th></tr></thead>
<tbody>{rows}</tbody></table>
<section class="notes block">
<div><h3>{escape(t('credit.condition'))}</h3><p>{escape(cond_text)} · {escape(t('credit.restocked'))}: <strong>{escape(restock_text)}</strong></p></div>
<div><h3>{escape(t('credit.reason'))}</h3><p>{escape(reason_text)} · {escape(t('credit.method'))}: <strong>{escape(method_text)}</strong></p></div>
</section>
{f'<section class="notes block"><div><h3>{escape(t("invoice.notesHeading"))}</h3><p>{escape(refund.get("notes"))}</p></div><div></div></section>' if refund.get('notes') else ''}
<section class="signoff block">
<div><span class="label">{escape(t('returnSlip.checkedBy'))}</span><div class="sig-line">{escape(t('returnSlip.staffSign'))}</div></div>
<div><span class="label">{escape(t('returnSlip.customerAck'))}</span><div class="sig-line">{escape(t('returnSlip.customerSign'))}</div></div>
</section>
{_foot(seller, brand, cfg, currency, rma)}
</main></div>"""
    bar = f'<span>{escape(rma)}</span><span class="pill {escape(status)}">{escape(t("status." + status))}</span><small>{escape(buyer_name)}</small>'
    return _page(f"{heading} {rma}", accent, body, bar=bar, country=cfg.get("country", ""), brand=brand)
