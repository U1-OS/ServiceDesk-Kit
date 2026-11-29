#!/usr/bin/env python3
"""Fail when locale catalogs drift apart or a message key is unused."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG_DIR = ROOT / "static" / "i18n"
LOCALES = ("en", "es", "fr", "de", "pt", "zh-Hans")
SCAN_ROOTS = (ROOT / "app", ROOT / "static")
DYNAMIC_PREFIXES = ("labels.", "status.", "mail.verb.", "mail.subject.", "role.", "doctitle.")


def catalogs() -> dict[str, dict]:
    found = {}
    for locale in LOCALES:
        path = CATALOG_DIR / f"{locale}.json"
        found[locale] = json.loads(path.read_text(encoding="utf-8"))
    return found


def referenced() -> set[str]:
    keys = set()
    pattern = re.compile(r"""(?:\bt|\bempty)\(\s*["']([A-Za-z0-9_.]+)["']""")
    for root in SCAN_ROOTS:
        for path in root.rglob("*"):
            if path.suffix not in {".py", ".js"} or "i18n" in path.parts and path.suffix == ".json":
                continue
            if path.suffix == ".json":
                continue
            text = path.read_text(encoding="utf-8")
            keys.update(pattern.findall(text))
    return keys


def main() -> int:
    problems = []
    loaded = catalogs()
    english = set(loaded["en"]["messages"])
    for locale, payload in loaded.items():
        if payload.get("locale") != locale:
            problems.append(f"{locale}: locale field does not match the file name")
        if payload.get("dir") != "ltr":
            problems.append(f"{locale}: dir must stay ltr until an RTL catalog is added")
        keys = set(payload["messages"])
        missing = sorted(english - keys)
        extra = sorted(keys - english)
        if missing:
            problems.append(f"{locale}: missing {', '.join(missing[:8])}")
        if extra:
            problems.append(f"{locale}: extra {', '.join(extra[:8])}")
        for key, value in payload["messages"].items():
            if isinstance(value, dict) and "other" not in value:
                problems.append(f"{locale}: {key} needs an other plural")
    used = referenced()
    missing_in_catalog = sorted(key for key in used if key not in english and not key.startswith(DYNAMIC_PREFIXES))
    if missing_in_catalog:
        problems.append("code keys missing from en: " + ", ".join(missing_in_catalog[:12]))
    unused = sorted(
        key for key in english
        if key not in used and not key.startswith(DYNAMIC_PREFIXES)
    )
    if unused:
        problems.append("unused en keys: " + ", ".join(unused[:12]))
    if problems:
        print("\n".join(problems))
        return 1
    print(f"Locale catalogs match across {len(LOCALES)} languages ({len(english)} keys)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
