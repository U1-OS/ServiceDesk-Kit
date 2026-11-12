"""Locale catalogs shared with the browser. English is the fallback."""
from __future__ import annotations

import json
from contextvars import ContextVar
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG_DIR = ROOT / "static" / "i18n"

LOCALES = ("en", "es", "fr", "de", "pt", "zh-Hans")
LOCALE_NAMES = {
    "en": "English",
    "es": "Español",
    "fr": "Français",
    "de": "Deutsch",
    "pt": "Português (Brasil)",
    "zh-Hans": "简体中文",
}
ALIASES = {
    "en": "en",
    "en-us": "en",
    "en-gb": "en",
    "en-au": "en",
    "es": "es",
    "es-es": "es",
    "es-mx": "es",
    "es-419": "es",
    "fr": "fr",
    "fr-fr": "fr",
    "fr-ca": "fr",
    "de": "de",
    "de-de": "de",
    "de-at": "de",
    "de-ch": "de",
    "pt": "pt",
    "pt-br": "pt",
    "pt-pt": "pt",
    "zh": "zh-Hans",
    "zh-cn": "zh-Hans",
    "zh-sg": "zh-Hans",
    "zh-hans": "zh-Hans",
}

_locale: ContextVar[str] = ContextVar("portal_locale", default="en")
_catalogs: dict[str, dict] = {}


def catalog_path(locale: str) -> Path:
    return CATALOG_DIR / f"{locale}.json"


def load_catalog(locale: str) -> dict:
    if locale not in _catalogs:
        _catalogs[locale] = json.loads(catalog_path(locale).read_text(encoding="utf-8"))
    return _catalogs[locale]


def messages(locale: str) -> dict:
    return load_catalog(locale).get("messages") or {}


def canonical(value: str | None) -> str | None:
    if not value:
        return None
    key = value.strip().replace("_", "-")
    mapped = ALIASES.get(key.lower())
    if mapped:
        return mapped
    base = key.split("-")[0].lower()
    return ALIASES.get(base)


def match_accept_language(header: str | None) -> str | None:
    if not header:
        return None
    ranked = []
    for bit in header.split(","):
        item = bit.strip()
        if not item:
            continue
        lang, _, quality = item.partition(";q=")
        try:
            score = float(quality) if quality else 1.0
        except ValueError:
            score = 0.0
        ranked.append((score, lang.strip()))
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    for _, lang in ranked:
        mapped = canonical(lang)
        if mapped:
            return mapped
    return None


def resolve_locale(*, user_locale: str | None = None, cookie: str | None = None, accept: str | None = None, business: str | None = None) -> str:
    """Explicit choice, then Accept-Language, then the business default, then English."""
    for candidate in (user_locale, cookie):
        mapped = canonical(candidate)
        if mapped:
            return mapped
    matched = match_accept_language(accept)
    if matched:
        return matched
    return canonical(business) or "en"


def set_locale(locale: str) -> object:
    return _locale.set(canonical(locale) or "en")


def reset_locale(token) -> None:
    _locale.reset(token)


def get_locale() -> str:
    return _locale.get()


def plural_category(locale: str, count) -> str:
    """Categories for the shipped locales. Matches Intl.PluralRules for 0, 1 and 2."""
    try:
        number = abs(int(count))
    except (TypeError, ValueError):
        number = 0
    language = (canonical(locale) or "en").split("-")[0]
    if language == "zh":
        return "other"
    if language in {"fr", "pt"}:
        return "one" if number in {0, 1} else "other"
    return "one" if number == 1 else "other"


def _lookup(locale: str, key: str):
    found = messages(locale).get(key)
    if found is None and locale != "en":
        found = messages("en").get(key)
    return found


def interpolate(template: str, values: dict) -> str:
    text = template
    for name, value in values.items():
        text = text.replace("{" + name + "}", "" if value is None else str(value))
    return text


def t(key: str, **kwargs) -> str:
    locale = kwargs.pop("locale", None) or get_locale()
    found = _lookup(locale, key)
    if found is None:
        return key
    if isinstance(found, dict):
        category = plural_category(locale, kwargs.get("count", 0))
        template = found.get(category) or found.get("other") or found.get("one") or key
    else:
        template = str(found)
    return interpolate(template, kwargs)


def has_key(locale: str, key: str) -> bool:
    return key in messages(locale)
