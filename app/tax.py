"""Country-aware tax settings and invoice arithmetic.

Amounts are whole cents. Tax is worked out once per invoice on the total of the
taxable lines (the "total invoice" rule), rounded half up, which is what the
Australian Taxation Office describes for GST and what most VAT regimes accept.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

# Country presets. A buyer can override every value in Settings > Tax & invoices.
# `title` is the catalog key used for the document heading when tax-registered.
PRESETS: dict[str, dict] = {
    "AU": {"tax_label": "GST", "rate_bp": 1000, "inclusive": True, "number_label": "ABN", "title": "doctitle.tax", "buyer_id_from_cents": 100000},
    "NZ": {"tax_label": "GST", "rate_bp": 1500, "inclusive": True, "number_label": "GST number", "title": "doctitle.tax", "buyer_id_from_cents": 100000},
    "GB": {"tax_label": "VAT", "rate_bp": 2000, "inclusive": True, "number_label": "VAT number", "title": "doctitle.vat", "buyer_id_from_cents": 0},
    "IE": {"tax_label": "VAT", "rate_bp": 2300, "inclusive": True, "number_label": "VAT number", "title": "doctitle.vat", "buyer_id_from_cents": 0},
    "DE": {"tax_label": "USt.", "rate_bp": 1900, "inclusive": True, "number_label": "USt-IdNr.", "title": "doctitle.plain", "buyer_id_from_cents": 0},
    "FR": {"tax_label": "TVA", "rate_bp": 2000, "inclusive": True, "number_label": "N° TVA", "title": "doctitle.plain", "buyer_id_from_cents": 0},
    "ES": {"tax_label": "IVA", "rate_bp": 2100, "inclusive": True, "number_label": "NIF", "title": "doctitle.plain", "buyer_id_from_cents": 0},
    "PT": {"tax_label": "IVA", "rate_bp": 2300, "inclusive": True, "number_label": "NIF", "title": "doctitle.plain", "buyer_id_from_cents": 0},
    "BR": {"tax_label": "ISS", "rate_bp": 0, "inclusive": True, "number_label": "CNPJ", "title": "doctitle.plain", "buyer_id_from_cents": 0},
    "CA": {"tax_label": "GST/HST", "rate_bp": 500, "inclusive": False, "number_label": "GST/HST number", "title": "doctitle.plain", "buyer_id_from_cents": 0},
    "US": {"tax_label": "Sales tax", "rate_bp": 0, "inclusive": False, "number_label": "EIN", "title": "doctitle.plain", "buyer_id_from_cents": 0},
    "SG": {"tax_label": "GST", "rate_bp": 900, "inclusive": True, "number_label": "GST reg. no.", "title": "doctitle.tax", "buyer_id_from_cents": 0},
    "CN": {"tax_label": "VAT", "rate_bp": 600, "inclusive": True, "number_label": "USCC", "title": "doctitle.plain", "buyer_id_from_cents": 0},
}
DEFAULT_PRESET = {"tax_label": "Tax", "rate_bp": 0, "inclusive": True, "number_label": "Tax number", "title": "doctitle.plain", "buyer_id_from_cents": 0}

SETTING_KEYS = (
    "tax_registered", "tax_rate_bp", "prices_include_tax", "business_number", "business_number_label",
    "legal_name", "business_address", "invoice_prefix", "receipt_prefix", "payment_terms_days",
    "bank_details", "invoice_footer", "noshow_fee_cents", "late_cancel_fee_cents", "overdue_reminders",
    "review_link", "review_delay_hours",
)


def preset_for(country: str) -> dict:
    return {**DEFAULT_PRESET, **PRESETS.get((country or "").upper(), {})}


def _int(value, default: int, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def _flag(value, default: bool) -> bool:
    if value is None or value == "":
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def read_settings(stored: dict, country: str, tax_label: str) -> dict:
    preset = preset_for(country)
    return {
        "country": (country or "").upper(),
        "tax_label": preset["tax_label"] if (tax_label or "").strip() in ("", "Tax") else tax_label,
        "tax_registered": _flag(stored.get("tax_registered"), False),
        "tax_rate_bp": _int(stored.get("tax_rate_bp"), preset["rate_bp"], 0, 5000),
        "prices_include_tax": _flag(stored.get("prices_include_tax"), preset["inclusive"]),
        "business_number": stored.get("business_number", ""),
        "business_number_label": stored.get("business_number_label") or preset["number_label"],
        "legal_name": stored.get("legal_name", ""),
        "business_address": stored.get("business_address", ""),
        "invoice_prefix": stored.get("invoice_prefix") or "INV-",
        "receipt_prefix": stored.get("receipt_prefix") or "RCT-",
        "payment_terms_days": _int(stored.get("payment_terms_days"), 7, 0, 365),
        "bank_details": stored.get("bank_details", ""),
        "invoice_footer": stored.get("invoice_footer", ""),
        "invoice_accent": stored.get("invoice_accent", ""),
        "invoice_logo": stored.get("invoice_logo", ""),
        "noshow_fee_cents": _int(stored.get("noshow_fee_cents"), 0, 0, 10_000_000),
        "late_cancel_fee_cents": _int(stored.get("late_cancel_fee_cents"), 0, 0, 10_000_000),
        "overdue_reminders": _flag(stored.get("overdue_reminders"), False),
        "review_link": stored.get("review_link", ""),
        "review_delay_hours": _int(stored.get("review_delay_hours"), 2, 0, 24 * 14),
        "title_key": preset["title"],
        "buyer_id_from_cents": preset["buyer_id_from_cents"],
        "preset": preset,
    }


def abn_valid(value: str) -> bool:
    """Australian Business Number checksum (11 digits, weighted modulus 89)."""
    digits = [int(ch) for ch in value if ch.isdigit()]
    if len(digits) != 11 or len("".join(ch for ch in value if not ch.isspace())) != 11:
        return False
    digits[0] -= 1
    weights = (10, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19)
    return sum(d * w for d, w in zip(digits, weights)) % 89 == 0


def line_amount(quantity_x100: int, unit_cents: int) -> int:
    value = Decimal(int(quantity_x100)) * Decimal(int(unit_cents)) / Decimal(100)
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def totals(lines: list[dict], *, registered: bool, rate_bp: int, inclusive: bool) -> dict:
    """Return subtotal (excl. tax), tax and total for a list of lines.

    Each line needs `line_cents` (as entered) and `taxable`.
    """
    entered = sum(int(line["line_cents"]) for line in lines)
    taxable = sum(int(line["line_cents"]) for line in lines if line.get("taxable"))
    if not registered or rate_bp <= 0 or taxable == 0:
        return {"subtotal_cents": entered, "tax_cents": 0, "total_cents": entered, "taxable_cents": taxable}
    rate = Decimal(int(rate_bp))
    if inclusive:
        tax = Decimal(taxable) * rate / (Decimal(10000) + rate)
        tax_cents = int(tax.quantize(Decimal(1), rounding=ROUND_HALF_UP))
        return {"subtotal_cents": entered - tax_cents, "tax_cents": tax_cents, "total_cents": entered, "taxable_cents": taxable}
    tax = Decimal(taxable) * rate / Decimal(10000)
    tax_cents = int(tax.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return {"subtotal_cents": entered, "tax_cents": tax_cents, "total_cents": entered + tax_cents, "taxable_cents": taxable}
