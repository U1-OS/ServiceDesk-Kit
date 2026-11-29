"""Small branded pieces for the standalone pages (quotes, certificates, the gift shop, statements)."""
from __future__ import annotations

from html import escape


def _initials(name: str) -> str:
    words = [w for w in (name or "").split() if w]
    return ((words[0][0] if words else "•") + (words[1][0] if len(words) > 1 else "")).upper()


def head_tags(brand: dict) -> str:
    """Favicon plus brand colour variables: --brand, --brand-ink (readable on white) and --on-brand."""
    pal = brand.get("palette") or {}
    primary = pal.get("primary", "#6d4aff")
    return (f'<link rel="icon" href="{escape(brand.get("favicon") or "/static/logo.svg")}">'
            f'<style>:root{{--brand:{escape(primary)};--brand-ink:{escape(pal.get("primary_text", primary))};'
            f'--on-brand:{escape(pal.get("on_primary", "#ffffff"))};--brand-2:{escape(pal.get("secondary", primary))}}}'
            ".brand-mast{display:flex;align-items:center;gap:12px;margin:0 0 18px}.brand-mast img{max-height:44px;max-width:170px;object-fit:contain}"
            ".brand-mast .bm{width:40px;height:40px;border-radius:11px;display:grid;place-items:center;background:var(--brand);color:var(--on-brand);font:700 16px/1 system-ui,sans-serif}"
            ".brand-mast b{display:block;font:650 15px/1.2 system-ui,sans-serif}.brand-mast small{display:block;color:#5b6070;font-size:12px}"
            ".brand-foot{margin-top:28px;padding-top:12px;border-top:1px solid #e3e6ef;color:#6b7085;font-size:11.5px;line-height:1.5}</style>")


def masthead(brand: dict, tax_label: str = "") -> str:
    name = brand.get("business_name") or ""
    logo = brand.get("logo") if brand.get("has_logo") else ""
    mark = f'<img src="{escape(logo)}" alt="{escape(name)}">' if logo else f'<span class="bm" aria-hidden="true">{escape(_initials(name))}</span>'
    sub = []
    if brand.get("legal_name") and brand["legal_name"] != name:
        sub.append(brand["legal_name"])
    if brand.get("tax_id"):
        sub.append(f"{tax_label} {brand['tax_id']}".strip())
    small = f"<small>{escape(' · '.join(sub))}</small>" if sub else ""
    return f'<header class="brand-mast">{mark}<span><b>{escape(name)}</b>{small}</span></header>'


def footer(brand: dict) -> str:
    contact = brand.get("contact") or {}
    bits = [brand.get("address") or "", contact.get("phone") or "", contact.get("email") or "", contact.get("website") or ""]
    line = " · ".join(escape(bit) for bit in bits if bit)
    text = escape(brand.get("footer") or "")
    if not line and not text:
        return ""
    return f'<footer class="brand-foot">{line}{"<br>" if line and text else ""}{text}</footer>'
