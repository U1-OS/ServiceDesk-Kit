"""Brand colour maths: parse, mix and pick text colours that pass WCAG AA contrast on any brand colour."""
from __future__ import annotations

import re

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
DEFAULT = "#6d4aff"
INK = "#0b0d17"
WHITE = "#ffffff"
DARK_BG = "#07080f"


def clean(value: str | None, fallback: str = DEFAULT) -> str:
    value = (value or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{3}", value):
        value = "#" + "".join(ch * 2 for ch in value[1:])
    return value.lower() if HEX.match(value) else fallback


def rgb(value: str) -> tuple[int, int, int]:
    value = clean(value)
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def to_hex(parts) -> str:
    return "#" + "".join(f"{max(0, min(255, round(p))):02x}" for p in parts)


def mix(a: str, b: str, amount: float) -> str:
    """amount=0 gives a, amount=1 gives b."""
    ra, rb = rgb(a), rgb(b)
    return to_hex(x + (y - x) * amount for x, y in zip(ra, rb))


def luminance(value: str) -> float:
    def channel(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in rgb(value))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return round((la + 0.05) / (lb + 0.05), 2)


def on(value: str) -> str:
    """White or near-black text, whichever reads better on the brand colour."""
    return WHITE if contrast(value, WHITE) >= contrast(value, INK) else INK


def readable_on(value: str, background: str, target: float = 4.5) -> str:
    """Nudge a brand colour toward black or white until text in it reaches the target contrast on the background."""
    toward = "#000000" if luminance(background) > 0.4 else WHITE
    step = 0.0
    out = clean(value)
    while contrast(out, background) < target and step < 1:
        step = round(step + 0.05, 2)
        out = mix(value, toward, step)
    return out


def palette(primary: str, secondary: str = "") -> dict:
    primary = clean(primary)
    secondary = clean(secondary, "") or mix(primary, "#22d3ee", 0.55)
    return {
        "primary": primary,
        "secondary": secondary,
        "on_primary": on(primary),
        "primary_text": readable_on(primary, WHITE),
        "primary_on_dark": readable_on(primary, DARK_BG),
        "contrast_on_white": contrast(readable_on(primary, WHITE), WHITE),
        "contrast_button": contrast(primary, on(primary)),
    }
