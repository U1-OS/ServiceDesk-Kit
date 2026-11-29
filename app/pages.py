"""Friendly HTML pages for browser visits that fail (not found, signed out, no access).

API calls keep their JSON errors; only plain page visits get this page.
"""
from __future__ import annotations

from html import escape

from .i18n import get_locale, t

PAGE = """<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><link rel="icon" href="/static/logo.svg" type="image/svg+xml"><title>{title}</title><link rel="stylesheet" href="/static/theme.css"><script src="/static/boot.js"></script>
<style>
.err-wrap {{ min-height: 100vh; display: grid; place-items: center; padding: 24px; position: relative; z-index: 1; }}
.err-card {{ max-width: 480px; text-align: center; padding: 40px 32px; }}
.err-code {{ font: 700 clamp(64px, 14vw, 112px)/1 var(--display, system-ui); letter-spacing: -.05em; margin: 0;
  background: linear-gradient(135deg, var(--primary, #6d4aff), var(--accent, #22d3ee)); -webkit-background-clip: text; background-clip: text; color: transparent; }}
.err-card h1 {{ margin: 12px 0 8px; font-size: 24px; }}
.err-card p {{ color: var(--muted); margin: 0 0 24px; }}
.err-actions {{ display: flex; gap: 10px; justify-content: center; flex-wrap: wrap; }}
</style></head><body><main class="err-wrap"><section class="card glass err-card"><p class="err-code">{code}</p><h1>{heading}</h1><p>{body}</p>
<div class="err-actions"><a class="button magic" href="/">{home}</a></div></section></main></body></html>"""


def error_page(status: int) -> str:
    if status == 404:
        heading, body = t("state.notFoundTitle"), t("state.notFoundBody")
    elif status in (401, 403):
        heading, body = t("state.signInTitle"), t("state.signInBody")
    else:
        heading, body = t("state.errorTitle"), t("state.errorBody")
    return PAGE.format(lang=escape(get_locale()), title=escape(heading), code=status, heading=escape(heading), body=escape(body),
                       home=escape(t("state.home")))
