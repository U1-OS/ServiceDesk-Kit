#!/usr/bin/env python3
"""Fail if this folder still names the original client or a niche that does not belong in a generic portal."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_PARTS = {"__pycache__", ".pytest_cache", ".git", "data", "node_modules", "dist"}


def joined(*bits: str) -> str:
    return "".join(bits)


# Built from pieces so this file itself does not contain the banned phrases.
NEEDLES = [
    joined("sw", "im"),
    joined("po", "ol"),
    joined("aquat", "ic"),
    joined("la", "ne"),
    joined("stro", "ke"),
    joined("h", "v"),
    joined("bendi", "go"),
    joined("california", " gully"),
    joined("wood", " street"),
    joined("dja", " dja"),
    joined("taungu", "rung"),
    joined("ha", "ins"),
    joined("0413", "462112"),
    joined("aust", "sw", "im"),
]


def main() -> int:
    problems = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.resolve() == Path(__file__).resolve():
            continue
        if any(part in SKIP_PARTS for part in path.parts):
            continue
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".woff", ".woff2"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            problems.append(f"{path.relative_to(ROOT)}: file is not UTF-8 text")
            continue
        if path.name == "package-lock.json":
            text = re.sub(r'"integrity"\s*:\s*"sha\d+-[^"]+"', "", text)
        folded = text.casefold()
        for needle in NEEDLES:
            if needle.casefold() in folded:
                problems.append(f"{path.relative_to(ROOT)}: contains {needle}")
                break
    if problems:
        print("\n".join(problems))
        return 1
    print(f"No original-client or niche identifiers in {ROOT.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
