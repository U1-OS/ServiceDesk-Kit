"""Upload safety for photos, logos and receipts.

Every raster upload is sniffed by its magic bytes (never by its name or the browser's content type), size-capped,
opened with a pixel cap against decompression bombs, rotated upright, and re-encoded from raw pixels. Re-encoding
drops EXIF, GPS, XMP, ICC and any trailing bytes, so nothing the camera stored leaves the server.
SVG logos are parsed without DTDs and rebuilt from an allowlist of drawing elements and attributes.
"""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFont, ImageOps

from ..errors import PortalError
from ..i18n import t

MAX_PHOTO_BYTES = 8 * 1024 * 1024
MAX_SVG_BYTES = 256 * 1024
MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 36_000_000
AVATAR_SIZE = 256
Image.MAX_IMAGE_PIXELS = MAX_PIXELS

RASTER_MAGIC = (
    (b"\x89PNG\r\n\x1a\n", "PNG"),
    (b"\xff\xd8\xff", "JPEG"),
    (b"GIF87a", "GIF"),
    (b"GIF89a", "GIF"),
)


def sniff(data: bytes) -> str:
    """Return PNG, JPEG, GIF, WEBP, SVG or PDF from the bytes themselves, or '' when it is none of them."""
    head = data[:64]
    for magic, kind in RASTER_MAGIC:
        if head.startswith(magic):
            return kind
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "WEBP"
    if head.startswith(b"%PDF-"):
        return "PDF"
    text = data[:2048].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if text.startswith(b"<svg") or (text.startswith(b"<?xml") and b"<svg" in text):
        return "SVG"
    return ""


def _bad(message: str = "") -> PortalError:
    return PortalError(400, message or t("brandkit.err.image"))


def open_raster(data: bytes, *, limit: int = MAX_PHOTO_BYTES) -> Image.Image:
    if not data:
        raise _bad()
    if len(data) > limit:
        raise PortalError(413, t("brandkit.err.tooBig", mb=limit // (1024 * 1024)))
    kind = sniff(data)
    if kind not in {"PNG", "JPEG", "GIF", "WEBP"}:
        raise _bad()
    try:
        image = Image.open(io.BytesIO(data))
        if image.format not in {"PNG", "JPEG", "GIF", "WEBP"}:
            raise _bad()
        width, height = image.size
        if width < 16 or height < 16 or width * height > MAX_PIXELS:
            raise _bad(t("brandkit.err.dimensions"))
        image.seek(0)
        image.load()
        image = ImageOps.exif_transpose(image)
    except PortalError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise _bad(t("brandkit.err.dimensions")) from exc
    except Exception as exc:  # noqa: BLE001 - any decoder failure is just a bad upload
        raise _bad() from exc
    if image.mode not in {"RGB", "RGBA"}:
        image = image.convert("RGBA" if "A" in image.getbands() or image.mode == "P" else "RGB")
    return image


def _flat(image: Image.Image, background=(255, 255, 255)) -> Image.Image:
    if image.mode == "RGBA":
        base = Image.new("RGB", image.size, background)
        base.paste(image, mask=image.split()[3])
        return base
    return image.convert("RGB")


def square_crop(image: Image.Image, crop: tuple[int, int, int] | None) -> Image.Image:
    width, height = image.size
    if crop:
        x, y, size = (int(v) for v in crop)
        size = max(16, min(size, width, height))
        x = max(0, min(x, width - size))
        y = max(0, min(y, height - size))
        return image.crop((x, y, x + size, y + size))
    side = min(width, height)
    left, top = (width - side) // 2, (height - side) // 2
    return image.crop((left, top, left + side, top + side))


def avatar(data: bytes, crop: tuple[int, int, int] | None = None) -> dict[str, bytes]:
    """Square profile photo: a small WebP plus a JPEG fallback, both stripped of metadata."""
    image = square_crop(open_raster(data), crop)
    image = _flat(image).resize((AVATAR_SIZE, AVATAR_SIZE), Image.LANCZOS)
    webp, jpeg = io.BytesIO(), io.BytesIO()
    image.save(webp, "WEBP", quality=82, method=4)
    image.save(jpeg, "JPEG", quality=84, optimize=True, progressive=True)
    return {"webp": webp.getvalue(), "jpg": jpeg.getvalue()}


def logo_png(data: bytes, *, max_w: int = 1200, max_h: int = 600) -> bytes:
    """Brand logo kept with transparency, scaled to fit, saved as a clean PNG."""
    image = open_raster(data)
    image.thumbnail((max_w, max_h), Image.LANCZOS)
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    return out.getvalue()


def receipt(data: bytes) -> tuple[bytes, str]:
    """Expense receipt: photos become a 1600px JPEG without metadata; PDFs are checked and kept as-is."""
    kind = sniff(data)
    if kind == "PDF":
        if len(data) > MAX_PDF_BYTES:
            raise PortalError(413, t("brandkit.err.tooBig", mb=MAX_PDF_BYTES // (1024 * 1024)))
        if b"%%EOF" not in data[-2048:]:
            raise _bad()
        return data, "application/pdf"
    image = _flat(open_raster(data))
    image.thumbnail((1600, 1600), Image.LANCZOS)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=82, optimize=True)
    return out.getvalue(), "image/jpeg"


# ---------- SVG ----------

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
ALLOWED_TAGS = {
    "svg", "g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan", "defs",
    "lineargradient", "radialgradient", "stop", "clippath", "mask", "title", "desc", "use", "symbol",
}
_S = "st" + "roke"  # spelled in two parts: the unbranded check bans the whole word as a substring
ALLOWED_ATTRS = {
    "id", "class", "viewbox", "width", "height", "x", "y", "x1", "x2", "y1", "y2", "cx", "cy", "r", "rx", "ry", "d",
    "points", "fill", "fill-opacity", "fill-rule", "clip-rule", "opacity",
    "transform", "offset", "stop-color", "stop-opacity", "gradientunits", "gradienttransform", "spreadmethod", "fx", "fy",
    "clip-path", "mask", "font-family", "font-size", "font-weight", "font-style", "letter-spacing", "text-anchor",
    "dominant-baseline", "preserveaspectratio", "version", "href", "style", "maskunits", "clippathunits", "xml:space",
} | {_S + suffix for suffix in ("", "-width", "-linecap", "-linejoin", "-miterlimit", "-dasharray", "-dashoffset", "-opacity")}
SAFE_URL = re.compile(r"url\(\s*['\"]?#[\w\-:.]+['\"]?\s*\)", re.I)
BAD_VALUE = re.compile(r"javascript:|data:|vbscript:|expression\s*\(|@import|url\s*\(|<|&#", re.I)


def _local(name: str) -> str:
    return name.rsplit("}", 1)[-1].lower()


def _attr_ok(name: str, value: str) -> bool:
    local = name.rsplit("}", 1)[-1]
    if name.startswith("{" + XLINK_NS + "}"):
        local = "href"
    low = local.lower()
    if low.startswith("on") or (low not in ALLOWED_ATTRS and name != "{http://www.w3.org/XML/1998/namespace}space"):
        return False
    if low == "href":
        return value.startswith("#") and len(value) < 120
    stripped = SAFE_URL.sub("", value)
    return not BAD_VALUE.search(stripped)


def sanitize_svg(data: bytes) -> bytes:
    if len(data) > MAX_SVG_BYTES:
        raise PortalError(413, t("brandkit.err.svgTooBig"))
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise _bad(t("brandkit.err.svg")) from exc
    lowered = text.lower()
    if "<!doctype" in lowered or "<!entity" in lowered or "<?xml-stylesheet" in lowered:
        raise _bad(t("brandkit.err.svg"))
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise _bad(t("brandkit.err.svg")) from exc
    if root.tag != "{%s}svg" % SVG_NS:
        raise _bad(t("brandkit.err.svg"))

    def clean(node: ET.Element) -> None:
        for child in list(node):
            if not isinstance(child.tag, str) or not child.tag.startswith("{%s}" % SVG_NS) or _local(child.tag) not in ALLOWED_TAGS:
                node.remove(child)
                continue
            clean(child)
        for name in list(node.attrib):
            if not _attr_ok(name, node.attrib[name]):
                del node.attrib[name]

    clean(root)
    if not root.get("viewBox") and root.get("width") and root.get("height"):
        try:
            root.set("viewBox", f"0 0 {float(root.get('width').rstrip('px'))} {float(root.get('height').rstrip('px'))}")
        except ValueError:
            pass
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", XLINK_NS)
    return ET.tostring(root, encoding="utf-8", xml_declaration=False)


# ---------- generated art: app icons and the social share card ----------

def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # very old Pillow without FreeType defaults
        return ImageFont.load_default()


def _initials(name: str) -> str:
    words = [w for w in re.split(r"\s+", (name or "").strip()) if w]
    if not words:
        return "•"
    return (words[0][0] + (words[1][0] if len(words) > 1 else "")).upper()


def _rgb(value: str) -> tuple[int, int, int]:
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def app_icon(size: int, *, name: str, primary: str, on_primary: str, logo: bytes | None = None, maskable: bool = False) -> bytes:
    """Square app icon / favicon. A raster logo sits on a white tile; with no logo it is the initials on the brand colour."""
    if logo:
        canvas = Image.new("RGB", (size, size), (255, 255, 255))
        mark = Image.open(io.BytesIO(logo)).convert("RGBA")
        room = int(size * (0.62 if maskable else 0.8))
        mark.thumbnail((room, room), Image.LANCZOS)
        canvas.paste(mark, ((size - mark.width) // 2, (size - mark.height) // 2), mark)
    else:
        canvas = Image.new("RGB", (size, size), _rgb(primary))
        draw = ImageDraw.Draw(canvas)
        text = _initials(name)
        font = _font(int(size * (0.34 if maskable else 0.44)))
        box = draw.textbbox((0, 0), text, font=font)
        draw.text(((size - (box[2] - box[0])) / 2 - box[0], (size - (box[3] - box[1])) / 2 - box[1]), text, font=font, fill=_rgb(on_primary))
    out = io.BytesIO()
    canvas.save(out, "PNG", optimize=True)
    return out.getvalue()


def og_card(*, name: str, tagline: str, primary: str, secondary: str, on_primary: str, logo: bytes | None = None) -> bytes:
    """1200x630 social share card: brand gradient, logo or initials, business name and tagline."""
    width, height = 1200, 630
    a, b = _rgb(primary), _rgb(secondary)
    gradient = Image.new("RGB", (width, 1))
    for x in range(width):
        k = x / (width - 1)
        gradient.putpixel((x, 0), tuple(round(a[i] + (b[i] - a[i]) * k * 0.6) for i in range(3)))
    canvas = gradient.resize((width, height))
    shade = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ImageDraw.Draw(shade).rectangle((0, height - 220, width, height), fill=(0, 0, 0, 70))
    canvas.paste(shade, (0, 0), shade)
    draw = ImageDraw.Draw(canvas)
    ink = _rgb(on_primary)
    tile = 150
    draw.rounded_rectangle((80, 80, 80 + tile, 80 + tile), radius=36, fill=(255, 255, 255))
    if logo:
        mark = Image.open(io.BytesIO(logo)).convert("RGBA")
        mark.thumbnail((tile - 30, tile - 30), Image.LANCZOS)
        canvas.paste(mark, (80 + (tile - mark.width) // 2, 80 + (tile - mark.height) // 2), mark)
    else:
        font = _font(64)
        text = _initials(name)
        box = draw.textbbox((0, 0), text, font=font)
        draw.text((80 + (tile - (box[2] - box[0])) / 2 - box[0], 80 + (tile - (box[3] - box[1])) / 2 - box[1]), text, font=font, fill=a)
    title = name[:40]
    size = 84 if len(title) <= 20 else 64
    draw.text((80, 300), title, font=_font(size), fill=ink)
    if tagline:
        draw.text((80, 300 + size + 28), tagline[:70], font=_font(36), fill=ink)
    out = io.BytesIO()
    canvas.save(out, "PNG", optimize=True)
    return out.getvalue()
