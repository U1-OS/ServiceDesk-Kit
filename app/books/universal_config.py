"""Universal Business Configuration Engine:
1-click country/tax/currency/payroll presets (14 global jurisdictions),
industry terminology presets (5 verticals), and safe JSON config export/import (no secrets).
"""
from __future__ import annotations

from ..db import audit
from ..errors import PortalError

COUNTRY_PRESETS: dict[str, dict] = {
    "AU": {"name": "Australia", "currency": "AUD", "locale": "en", "time_zone": "Australia/Sydney", "week_start": 1, "tax_label": "GST", "tax_rate_bp": 1000, "prices_include_tax": True, "business_number_label": "ABN", "super_rate_pct": 12.0, "pay_cycle": "fortnightly"},
    "US": {"name": "United States", "currency": "USD", "locale": "en", "time_zone": "America/New_York", "week_start": 0, "tax_label": "Sales tax", "tax_rate_bp": 0, "prices_include_tax": False, "business_number_label": "EIN", "super_rate_pct": 0.0, "pay_cycle": "fortnightly"},
    "GB": {"name": "United Kingdom", "currency": "GBP", "locale": "en", "time_zone": "Europe/London", "week_start": 1, "tax_label": "VAT", "tax_rate_bp": 2000, "prices_include_tax": True, "business_number_label": "VAT No.", "super_rate_pct": 3.0, "pay_cycle": "monthly"},
    "NZ": {"name": "New Zealand", "currency": "NZD", "locale": "en", "time_zone": "Pacific/Auckland", "week_start": 1, "tax_label": "GST", "tax_rate_bp": 1500, "prices_include_tax": True, "business_number_label": "NZBN", "super_rate_pct": 3.0, "pay_cycle": "fortnightly"},
    "CA": {"name": "Canada", "currency": "CAD", "locale": "en", "time_zone": "America/Toronto", "week_start": 0, "tax_label": "GST/HST", "tax_rate_bp": 500, "prices_include_tax": False, "business_number_label": "BN", "super_rate_pct": 5.95, "pay_cycle": "fortnightly"},
    "DE": {"name": "Germany (EU)", "currency": "EUR", "locale": "de", "time_zone": "Europe/Berlin", "week_start": 1, "tax_label": "MwSt.", "tax_rate_bp": 1900, "prices_include_tax": True, "business_number_label": "USt-IdNr", "super_rate_pct": 9.3, "pay_cycle": "monthly"},
    "FR": {"name": "France (EU)", "currency": "EUR", "locale": "fr", "time_zone": "Europe/Paris", "week_start": 1, "tax_label": "TVA", "tax_rate_bp": 2000, "prices_include_tax": True, "business_number_label": "SIRET", "super_rate_pct": 0.0, "pay_cycle": "monthly"},
    "ES": {"name": "Spain (EU)", "currency": "EUR", "locale": "es", "time_zone": "Europe/Madrid", "week_start": 1, "tax_label": "IVA", "tax_rate_bp": 2100, "prices_include_tax": True, "business_number_label": "NIF/CIF", "super_rate_pct": 0.0, "pay_cycle": "monthly"},
    "BR": {"name": "Brazil", "currency": "BRL", "locale": "pt", "time_zone": "America/Sao_Paulo", "week_start": 0, "tax_label": "ICMS", "tax_rate_bp": 0, "prices_include_tax": True, "business_number_label": "CNPJ", "super_rate_pct": 0.0, "pay_cycle": "monthly"},
    "SG": {"name": "Singapore", "currency": "SGD", "locale": "en", "time_zone": "Asia/Singapore", "week_start": 1, "tax_label": "GST", "tax_rate_bp": 900, "prices_include_tax": True, "business_number_label": "UEN", "super_rate_pct": 17.0, "pay_cycle": "monthly"},
    "CN": {"name": "China", "currency": "CNY", "locale": "zh-Hans", "time_zone": "Asia/Shanghai", "week_start": 1, "tax_label": "VAT", "tax_rate_bp": 600, "prices_include_tax": True, "business_number_label": "Tax ID", "super_rate_pct": 0.0, "pay_cycle": "monthly"},
    "JP": {"name": "Japan", "currency": "JPY", "locale": "en", "time_zone": "Asia/Tokyo", "week_start": 1, "tax_label": "Tax", "tax_rate_bp": 1000, "prices_include_tax": True, "business_number_label": "T-No.", "super_rate_pct": 0.0, "pay_cycle": "monthly"},
    "IN": {"name": "India", "currency": "INR", "locale": "en", "time_zone": "Asia/Kolkata", "week_start": 1, "tax_label": "GST", "tax_rate_bp": 1800, "prices_include_tax": False, "business_number_label": "GSTIN", "super_rate_pct": 12.0, "pay_cycle": "monthly"},
    "AE": {"name": "United Arab Emirates", "currency": "AED", "locale": "en", "time_zone": "Asia/Dubai", "week_start": 1, "tax_label": "VAT", "tax_rate_bp": 500, "prices_include_tax": True, "business_number_label": "TRN", "super_rate_pct": 0.0, "pay_cycle": "monthly"},
}

INDUSTRY_PRESETS: dict[str, dict] = {
    "general": {"name": "General Business / Agency", "industry_tag": "general"},
    "clinic": {"name": "Health / Wellness / Clinic", "industry_tag": "clinic"},
    "trades": {"name": "Trades / Field Services", "industry_tag": "trades"},
    "studio": {"name": "Studio / Coaching / Education", "industry_tag": "studio"},
    "retail": {"name": "Retail / Hospitality / POS", "industry_tag": "retail"},
}


def _set_kv(conn, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO portal_settings(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )


def get_universal_config(conn) -> dict:
    kv = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM portal_settings").fetchall()}
    return {
        "active": {
            "country": kv.get("country", "AU"),
            "currency": kv.get("currency", "AUD"),
            "locale": kv.get("locale", "en"),
            "time_zone": kv.get("time_zone", "Australia/Sydney"),
            "week_start": int(kv.get("week_start", "1") or 1),
            "tax_label": kv.get("tax_label", "GST"),
            "tax_rate_bp": int(kv.get("tax_rate_bp", "1000") or 0),
            "tax_registered": kv.get("tax_registered", "false") == "true",
            "prices_include_tax": kv.get("prices_include_tax", "true") != "false",
            "business_number_label": kv.get("business_number_label", "ABN"),
            "pay_cycle": kv.get("payroll_cycle", "fortnightly"),
            "super_rate_pct": float(kv.get("payroll_super_pct", "12.0") or 0.0),
            "industry": kv.get("universal_industry", "general"),
            "fy_start_month": int(kv.get("fy_start_month", "7") or 7),
            "default_accounting_basis": kv.get("default_accounting_basis", "cash"),
            "payment_terms_days": int(kv.get("payment_terms_days", "7") or 7),
            "legal_name": kv.get("legal_name", ""),
            "business_number": kv.get("business_number", ""),
        },
        "countries": [{"code": k, **v} for k, v in COUNTRY_PRESETS.items()],
        "industries": [{"code": k, **v} for k, v in INDUSTRY_PRESETS.items()],
    }


def apply_universal_config(conn, payload: dict, actor_id: int) -> dict:
    country = (payload.get("country") or "").strip().upper()
    preset = COUNTRY_PRESETS.get(country)
    if country and not preset:
        raise PortalError(400, f"Unsupported country preset: {country}")
    if preset:
        _set_kv(conn, "country", country)
        _set_kv(conn, "currency", (payload.get("currency") or preset["currency"]).upper()[:3])
        _set_kv(conn, "locale", payload.get("locale") or preset["locale"])
        _set_kv(conn, "time_zone", payload.get("time_zone") or preset["time_zone"])
        _set_kv(conn, "week_start", str(preset["week_start"]))
        _set_kv(conn, "tax_label", payload.get("tax_label") or preset["tax_label"])
        _set_kv(conn, "tax_rate_bp", str(preset["tax_rate_bp"]))
        _set_kv(conn, "tax_registered", "true" if preset["tax_rate_bp"] > 0 else "false")
        _set_kv(conn, "prices_include_tax", "true" if preset["prices_include_tax"] else "false")
        _set_kv(conn, "business_number_label", preset["business_number_label"])
        _set_kv(conn, "payroll_cycle", payload.get("pay_cycle") or preset["pay_cycle"])
        _set_kv(conn, "payroll_super_pct", f"{preset['super_rate_pct']:.2f}")
        _set_kv(conn, "fy_start_month", "7" if country == "AU" else ("4" if country in {"GB", "IN", "JP"} else "1"))
    industry = (payload.get("industry") or "").strip().lower()
    if industry in INDUSTRY_PRESETS:
        _set_kv(conn, "universal_industry", industry)
    if payload.get("fy_start_month") is not None:
        _set_kv(conn, "fy_start_month", str(max(1, min(12, int(payload["fy_start_month"])))))
    if payload.get("default_accounting_basis") in {"cash", "accrual"}:
        _set_kv(conn, "default_accounting_basis", payload["default_accounting_basis"])
    if payload.get("payment_terms_days") is not None:
        _set_kv(conn, "payment_terms_days", str(max(0, min(365, int(payload["payment_terms_days"])))))
    if payload.get("legal_name") is not None:
        _set_kv(conn, "legal_name", str(payload["legal_name"]).strip()[:120])
    if payload.get("business_number") is not None:
        _set_kv(conn, "business_number", str(payload["business_number"]).strip()[:40])
    audit(conn, actor_id, "universal_config_apply", "portal_settings", None, f"{country or 'custom'} {industry or ''}".strip())
    return get_universal_config(conn)


def export_bundle(conn) -> dict:
    """Export all non-secret portable configuration (settings, COA, bank rules, entities)."""
    safe_keys = {
        "country", "currency", "locale", "time_zone", "week_start", "date_style",
        "tax_label", "tax_rate_bp", "tax_registered", "prices_include_tax",
        "business_number_label", "payroll_cycle", "payroll_auto_generate",
        "payroll_super_pct", "payroll_day_hours", "universal_industry",
    }
    kv = {
        r["key"]: r["value"]
        for r in conn.execute("SELECT key, value FROM portal_settings").fetchall()
        if r["key"] in safe_keys
    }
    coa = [dict(r) for r in conn.execute("SELECT code, name, acct_type, tax_default FROM chart_of_accounts WHERE active=1 ORDER BY code").fetchall()]
    rules = [dict(r) for r in conn.execute("SELECT match_text, account_code, category, tax_default FROM bank_rules ORDER BY id").fetchall()]
    return {"schema": "servicedesk-kit-universal-config-v1", "settings": kv, "chart_of_accounts": coa, "bank_rules": rules}
