"""Brand kit and profile photos.

* Business brand: logo (light and dark, SVG or PNG/JPEG/WebP), square icon, brand colours with automatic
  accessible contrast, legal name, tax ID, address, contact, footer and email signature. `core.resolve()` is the
  single source every document, email and page reads.
* Generated from the brand: favicon and app icons, a web app manifest, and the 1200x630 social share card.
* Profile photos for clients, owners, managers and staff, cropped square, stripped of metadata, with the Google
  sign-in picture imported automatically.

`register()` adds the routes to the app built in `app.main`.
"""
from __future__ import annotations

import hashlib
import html
import json
import re

from fastapi import Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from ..db import audit
from ..errors import PortalError
from ..i18n import t
from ..security import now_iso
from . import colour, core, images, schema, storage

ICON_SIZES = (64, 180, 192, 512)
GOOGLE_PHOTO_HOST = re.compile(r"^https://[a-z0-9-]+\.googleusercontent\.com/")
UPLOAD_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif", "image/svg+xml", "application/octet-stream", ""}


class BrandIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    business_name: str = Field(min_length=1, max_length=120)
    tagline: str = Field(default="", max_length=160)
    legal_name: str = Field(default="", max_length=160)
    tax_id: str = Field(default="", max_length=40)
    address: str = Field(default="", max_length=300)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=40)
    website: str = Field(default="", max_length=200)
    footer: str = Field(default="", max_length=400)
    signature: str = Field(default="", max_length=600)
    primary: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    secondary: str = Field(default="", pattern=r"^(#[0-9a-fA-F]{6})?$")
    layout: str = Field(default="modern", pattern=r"^(modern|classic|bold|minimal|editorial|compact)$")


async def read_body(request: Request, limit: int) -> bytes:
    """Read an upload without trusting Content-Length, stopping as soon as it passes the cap."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise HTTPException(413, t("brandkit.err.tooBig", mb=max(1, limit // (1024 * 1024))))
    chunks, total = [], 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            raise HTTPException(413, t("brandkit.err.tooBig", mb=max(1, limit // (1024 * 1024))))
        chunks.append(chunk)
    return b"".join(chunks)


def _crop(request: Request) -> tuple[int, int, int] | None:
    params = request.query_params
    if not all(params.get(key, "").isdigit() for key in ("x", "y", "size")):
        return None
    return int(params["x"]), int(params["y"]), int(params["size"])


def default_fetch(url: str) -> bytes:
    """Download a sign-in profile picture: Google's photo host only, no redirects, 2 MB cap, 5 s timeout."""
    import httpx
    if not GOOGLE_PHOTO_HOST.match(url):
        raise ValueError("host")
    with httpx.Client(timeout=5.0, follow_redirects=False) as client, client.stream("GET", url) as response:
        if response.status_code != 200:
            raise ValueError("status")
        out = bytearray()
        for chunk in response.iter_bytes():
            out.extend(chunk)
            if len(out) > 2 * 1024 * 1024:
                raise ValueError("size")
        return bytes(out)


def register(app, *, settings, database, session_user, management, http_call, stored_settings, save_setting, brand, tax_cfg) -> dict:
    app.state.avatar_fetch = default_fetch
    original_init = database.init

    def init_with_brand():
        original_init()
        schema.ensure(database)

    database.init = init_with_brand
    art_cache: dict[tuple, bytes] = {}

    # ---------- branded email (HTML part, plain-text signature and footer) ----------
    mailer = app.state.mailer
    plain_deliver = mailer.deliver

    def current_brand() -> dict:
        with database.session() as conn:
            return {**brand(conn), "tax_label": tax_cfg(conn).get("business_number_label", "")}

    def absolute(path: str) -> str:
        if not path or path.startswith("https://"):
            return path
        return f"{settings.public_url}{path}" if settings.public_url.startswith("https://") else ""

    def branded_deliver(message: dict) -> None:
        kit = current_brand()
        extra = [line for line in [kit.get("signature", "")] if line]
        extra += core.email_footer_lines(kit, kit.get("tax_label", ""))
        body = message["body"] + ("\n\n-- \n" + "\n".join(extra) if extra else "")
        plain_deliver({**message, "body": body, "_brand": kit})

    def branded_html(message: dict) -> str:
        from .. import email_templates
        kit = message.get("_brand") or current_brand()
        body = message["body"].split("\n\n-- \n", 1)[0]
        pal = kit["palette"]
        return email_templates.render(
            message.get("kind") or "", message["subject"], body, business=kit["business_name"],
            accent=pal["primary"], logo=absolute(kit.get("logo_raster") or ""), on_accent=pal["on_primary"],
            link_colour=pal["primary_text"], signature=kit.get("signature", ""),
            footer_lines=core.email_footer_lines(kit, kit.get("tax_label", "")),
        )

    mailer.deliver = branded_deliver
    mailer.html_for = branded_html

    # ---------- brand settings ----------
    def brand_payload(conn) -> dict:
        kit = brand(conn)
        cfg = tax_cfg(conn)
        stored = stored_settings(conn)
        return {**kit, "tax_id_label": cfg.get("business_number_label", ""), "slots": {
            slot: {"url": core.logo_url(core._logo(stored, slot)), "mime": core._logo(stored, slot).get("mime", ""),
                   "raster": core.raster_url(core._logo(stored, slot))} for slot in core.LOGO_SLOTS},
            "contrast": {"button": kit["palette"]["contrast_button"], "text": kit["palette"]["contrast_on_white"]}}

    def bump(conn) -> None:
        stored = stored_settings(conn)
        try:
            version = int(stored.get("brand_version") or "1") + 1
        except ValueError:
            version = 2
        save_setting(conn, "brand_version", str(version))
        art_cache.clear()

    @app.get("/api/brand")
    def get_brand(user: dict = Depends(management)):
        with database.session() as conn:
            return brand_payload(conn)

    @app.put("/api/brand")
    def put_brand(payload: BrandIn, user: dict = Depends(management)):
        data = payload.model_dump()
        if data["email"] and (data["email"].count("@") != 1 or " " in data["email"]):
            raise HTTPException(400, t("brandkit.err.email"))
        if data["website"] and not data["website"].startswith(("https://", "http://")):
            data["website"] = "https://" + data["website"]
        with database.session() as conn:
            for field, (key, limit) in core.TEXT_FIELDS.items():
                save_setting(conn, key, (data.get(field) or "")[:limit])
            save_setting(conn, "brand_accent", colour.clean(data["primary"]))
            save_setting(conn, "invoice_accent", colour.clean(data["primary"]))
            save_setting(conn, "brand_secondary", colour.clean(data["secondary"], "") if data["secondary"] else "")
            save_setting(conn, "brand_layout", data["layout"])
            bump(conn)
            audit(conn, user["id"], "brand_update", "portal", "brand")
            return brand_payload(conn)

    @app.get("/api/brand/contrast")
    def check_contrast(primary: str, user: dict = Depends(management)):
        return colour.palette(primary)

    def set_logo(conn, slot: str, clean: bytes, mime: str, actor_id: int | None) -> None:
        old = core._logo(stored_settings(conn), slot)
        key = storage.put(conn, scope="brand", mime=mime, data=clean, owner_id=actor_id)
        save_setting(conn, f"brand_logo_{slot}", json.dumps({"key": key, "mime": mime}))
        storage.delete(conn, old.get("key", ""), old.get("raster", ""))
        if slot == "light":
            save_setting(conn, "brand_logo", "")  # One main logo: retire the setup guide's older copy.
        bump(conn)

    def setup_guide_logo(conn, raw: bytes | None, actor_id: int | None) -> None:
        """The setup guide's logo step stores through the brand kit: re-encoded, metadata stripped, one copy."""
        if raw is None:
            clear_logo(conn, "light")
            return
        set_logo(conn, "light", images.logo_png(raw), "image/png", actor_id)

    def clear_logo(conn, slot: str) -> None:
        old = core._logo(stored_settings(conn), slot)
        storage.delete(conn, old.get("key", ""), old.get("raster", ""))
        save_setting(conn, f"brand_logo_{slot}", "")
        if slot == "light":
            save_setting(conn, "brand_logo", "")
        bump(conn)

    @app.put("/api/brand/logo/{slot}")
    async def upload_logo(slot: str, request: Request, user: dict = Depends(management)):
        if slot not in core.LOGO_SLOTS:
            raise HTTPException(404, t("error.notFound"))
        data = await read_body(request, images.MAX_PHOTO_BYTES)
        kind = images.sniff(data)

        def run():
            if kind == "SVG":
                if slot == "icon":
                    raise PortalError(400, t("brandkit.err.iconRaster"))
                clean, mime = images.sanitize_svg(data), "image/svg+xml"
            else:
                clean, mime = (images.logo_png(data, max_w=1024, max_h=1024) if slot == "icon" else images.logo_png(data)), "image/png"
            with database.session() as conn:
                set_logo(conn, slot, clean, mime, user["id"])
                audit(conn, user["id"], "brand_logo", "portal", slot, mime)
                return brand_payload(conn)
        return http_call(run)

    @app.put("/api/brand/logo/{slot}/raster")
    async def upload_logo_raster(slot: str, request: Request, user: dict = Depends(management)):
        """PNG twin of an SVG logo, drawn by the owner's browser, for email clients and generated art."""
        if slot not in core.LOGO_SLOTS:
            raise HTTPException(404, t("error.notFound"))
        data = await read_body(request, images.MAX_PHOTO_BYTES)

        def run():
            png = images.logo_png(data)
            with database.session() as conn:
                item = core._logo(stored_settings(conn), slot)
                if item.get("mime") != "image/svg+xml":
                    raise PortalError(409, t("brandkit.err.notSvg"))
                key = storage.put(conn, scope="brand", mime="image/png", data=png, owner_id=user["id"])
                storage.delete(conn, item.get("raster", ""))
                save_setting(conn, f"brand_logo_{slot}", json.dumps({**item, "raster": key}))
                bump(conn)
                return brand_payload(conn)
        return http_call(run)

    @app.delete("/api/brand/logo/{slot}")
    def remove_logo(slot: str, user: dict = Depends(management)):
        if slot not in core.LOGO_SLOTS:
            raise HTTPException(404, t("error.notFound"))
        with database.session() as conn:
            clear_logo(conn, slot)
            audit(conn, user["id"], "brand_logo_removed", "portal", slot)
            return brand_payload(conn)

    # ---------- public brand files ----------
    def media_response(found, *, cache: str, request: Request | None = None) -> Response:
        if not found:
            raise HTTPException(404, t("error.notFound"))
        data, mime = found
        etag = '"' + hashlib.sha256(data).hexdigest()[:16] + '"'
        headers = {"Cache-Control": cache, "ETag": etag, "X-Content-Type-Options": "nosniff",
                   "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox", "Cross-Origin-Resource-Policy": "same-origin"}
        if request is not None and request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        return Response(data, media_type=mime, headers=headers)

    def split_name(name: str) -> tuple[str, str]:
        key, _, ext = name.partition(".")
        return key, ext

    @app.get("/media/b/{name}")
    def brand_file(name: str, request: Request):
        key, ext = split_name(name)
        with database.session() as conn:
            found = storage.get(conn, key, "brand")
        if found and storage.EXT.get(found[1]) != ext:
            found = None
        return media_response(found, cache="public, max-age=31536000, immutable", request=request)

    def logo_bytes(conn, kit_stored: dict, *, prefer_icon: bool) -> bytes | None:
        for slot in (("icon", "light") if prefer_icon else ("light",)):
            item = core._logo(kit_stored, slot)
            key = item.get("key") if item.get("mime") == "image/png" else item.get("raster")
            if key:
                found = storage.get(conn, key, "brand")
                if found:
                    return found[0]
        return None

    def art(kind: str, size: int = 0, maskable: bool = False) -> bytes:
        with database.session() as conn:
            stored = stored_settings(conn)
            kit = brand(conn)
            cache_key = (kind, size, maskable, kit["version"])
            if cache_key in art_cache:
                return art_cache[cache_key]
            pal = kit["palette"]
            if kind == "icon":
                out = images.app_icon(size, name=kit["business_name"], primary=pal["primary"], on_primary=pal["on_primary"],
                                      logo=logo_bytes(conn, stored, prefer_icon=True), maskable=maskable)
            else:
                out = images.og_card(name=kit["business_name"], tagline=kit["tagline"], primary=pal["primary"],
                                     secondary=pal["secondary"], on_primary=pal["on_primary"], logo=logo_bytes(conn, stored, prefer_icon=False))
        if len(art_cache) > 64:
            art_cache.clear()
        art_cache[cache_key] = out
        return out

    @app.get("/brand/icon-maskable-512.png")
    def brand_icon_maskable():
        return Response(art("icon", 512, True), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/brand/icon-{size}.png")
    def brand_icon(size: int):
        if size not in ICON_SIZES:
            raise HTTPException(404, t("error.notFound"))
        return Response(art("icon", size), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/brand/og.png")
    def brand_og():
        return Response(art("og"), media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})

    def manifest_icons(kit: dict) -> list[dict] | None:
        """Brand-made app icons for the web app manifest, or None to keep the stock icons until a brand is set."""
        if not kit.get("kit"):
            return None
        version = kit["version"]
        icons = [{"src": f"/brand/icon-{size}.png?v={version}", "sizes": f"{size}x{size}", "type": "image/png", "purpose": "any"}
                 for size in (192, 512)]
        icons.append({"src": f"/brand/icon-maskable-512.png?v={version}", "sizes": "512x512", "type": "image/png", "purpose": "maskable"})
        return icons

    def page_head(page: str, base_url: str = "") -> str:  # noqa: ARG001 - kept for the hardening hook signature
        """Brand the app shell rendered by app.hardening: title, description, favicon, home-screen icon and share card."""
        with database.session() as conn:
            kit = brand(conn)
        esc = html.escape
        # Only the configured public address: a request's Host header must never end up in cached share tags.
        base = (settings.public_url or "").rstrip("/")
        version = kit["version"]
        title = kit["business_name"]
        description = kit["tagline"] or t("brandkit.og.description", business=title)
        share = (
            f'<meta property="og:type" content="website"><meta property="og:title" content="{esc(title)}">'
            f'<meta property="og:description" content="{esc(description)}">'
            f'<meta property="og:image" content="{esc(base)}/brand/og.png?v={esc(version)}">'
            f'<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
            f'<meta name="twitter:card" content="summary_large_image">'
            f'<meta name="apple-mobile-web-app-title" content="{esc(title[:30])}">'
        )
        if kit.get("kit"):
            page = page.replace('<link rel="icon" href="/static/logo.svg" type="image/svg+xml">',
                                f'<link rel="icon" href="/brand/icon-64.png?v={esc(version)}" type="image/png">', 1)
            page = page.replace('<link rel="apple-touch-icon" href="/static/icons/apple-touch-icon.png">',
                                f'<link rel="apple-touch-icon" href="/brand/icon-180.png?v={esc(version)}">', 1)
            page = page.replace('<link rel="manifest" href="/manifest.webmanifest">',
                                f'<link rel="manifest" href="/manifest.webmanifest?v={esc(version)}">', 1)
        page = page.replace("</head>", share + "</head>", 1)
        page = re.sub(r"<title>[^<]*</title>", lambda m: f"<title>{esc(title)}</title>", page, count=1)
        page = re.sub(r'(<meta name="description" content=")[^"]*(")', lambda m: m.group(1) + esc(description) + m.group(2), page, count=1)
        return page

    # ---------- profile photos ----------
    def avatar_urls(row: dict) -> dict:
        return {"webp": storage.url("a", row["webp_key"], "image/webp"), "jpg": storage.url("a", row["jpg_key"], "image/jpeg"),
                "source": row["source"]}

    def save_avatar(conn, user_id: int, data: bytes, *, source: str, actor: int | None, crop=None) -> dict:
        made = images.avatar(data, crop)
        old = conn.execute("SELECT webp_key, jpg_key FROM user_avatars WHERE user_id=?", (user_id,)).fetchone()
        webp = storage.put(conn, scope="avatar", mime="image/webp", data=made["webp"], owner_id=user_id)
        jpg = storage.put(conn, scope="avatar", mime="image/jpeg", data=made["jpg"], owner_id=user_id)
        conn.execute(
            """INSERT INTO user_avatars(user_id,webp_key,jpg_key,source,updated_by,updated_at) VALUES(?,?,?,?,?,?)
               ON CONFLICT(user_id) DO UPDATE SET webp_key=excluded.webp_key, jpg_key=excluded.jpg_key, source=excluded.source,
               updated_by=excluded.updated_by, updated_at=excluded.updated_at""",
            (user_id, webp, jpg, source, actor, now_iso()),
        )
        if old:
            storage.delete(conn, old["webp_key"], old["jpg_key"])
        audit(conn, actor, "avatar_set", "user", user_id, source)
        return avatar_urls({"webp_key": webp, "jpg_key": jpg, "source": source})

    def import_from_sign_in(conn, user_id: int) -> bool:
        """Copy the Google sign-in picture once, so the portal never hot-links Google. Apple sends no picture."""
        row = conn.execute("SELECT avatar_url FROM users WHERE id=?", (user_id,)).fetchone()
        url = (row or {}).get("avatar_url") or ""
        if not url or conn.execute("SELECT 1 FROM user_avatars WHERE user_id=?", (user_id,)).fetchone():
            return False
        if conn.execute("SELECT 1 FROM avatar_imports WHERE user_id=?", (user_id,)).fetchone():
            return False
        status = "imported"
        try:
            if not GOOGLE_PHOTO_HOST.match(url):
                raise ValueError("host")
            save_avatar(conn, user_id, app.state.avatar_fetch(url), source="google", actor=user_id)
        except Exception:  # noqa: BLE001 - a missing photo just keeps the initials
            status = "failed"
        conn.execute(
            """INSERT INTO avatar_imports(user_id,status,tried_at) VALUES(?,?,?)
               ON CONFLICT(user_id) DO UPDATE SET status=excluded.status, tried_at=excluded.tried_at""",
            (user_id, status, now_iso()),
        )
        return status == "imported"

    def import_tick(conn) -> dict:
        rows = conn.execute(
            """SELECT u.id FROM users u LEFT JOIN user_avatars a ON a.user_id=u.id LEFT JOIN avatar_imports i ON i.user_id=u.id
               WHERE u.avatar_url<>'' AND a.user_id IS NULL AND i.user_id IS NULL ORDER BY u.id LIMIT 5"""
        ).fetchall()
        done = sum(1 for row in rows if import_from_sign_in(conn, row["id"]))
        return {"avatars_imported": done} if done else {}

    app.state.tick_hooks = getattr(app.state, "tick_hooks", [])
    app.state.tick_hooks.append(import_tick)

    def can_manage_photo(actor: dict, target: dict) -> bool:
        if actor["id"] == target["id"]:
            return True
        if actor["role"] == "owner":
            return True
        return actor["role"] == "manager" and target["role"] in {"staff", "family"}

    @app.get("/api/avatars")
    def list_avatars(user: dict = Depends(session_user)):
        with database.session() as conn:
            import_from_sign_in(conn, user["id"])
            if user["role"] == "family":
                rows = conn.execute(
                    """SELECT a.* FROM user_avatars a JOIN users u ON u.id=a.user_id
                       WHERE u.active=1 AND (u.id=? OR u.role<>'family')""", (user["id"],)).fetchall()
                people = conn.execute(
                    "SELECT id, first_name, last_name FROM users WHERE active=1 AND (id=? OR role<>'family')", (user["id"],)).fetchall()
            else:
                rows = conn.execute("SELECT a.* FROM user_avatars a JOIN users u ON u.id=a.user_id WHERE u.active=1").fetchall()
                people = conn.execute("SELECT id, first_name, last_name FROM users WHERE active=1").fetchall()
        return {"avatars": {str(row["user_id"]): avatar_urls(row) for row in rows},
                "people": {str(row["id"]): {"first_name": row["first_name"] or "", "last_name": row["last_name"] or ""} for row in people}}

    async def put_photo(target_id: int, request: Request, actor: dict) -> dict:
        data = await read_body(request, images.MAX_PHOTO_BYTES)
        crop = _crop(request)

        def run():
            with database.session() as conn:
                target = conn.execute("SELECT id, role FROM users WHERE id=? AND active=1", (target_id,)).fetchone()
                if not target or not can_manage_photo(actor, target):
                    raise PortalError(404, t("error.notFound"))
                return save_avatar(conn, target_id, data, source="upload", actor=actor["id"], crop=crop)
        return http_call(run)

    def drop_photo(target_id: int, actor: dict) -> dict:
        with database.session() as conn:
            target = conn.execute("SELECT id, role FROM users WHERE id=?", (target_id,)).fetchone()
            if not target or not can_manage_photo(actor, target):
                raise HTTPException(404, t("error.notFound"))
            old = conn.execute("SELECT webp_key, jpg_key FROM user_avatars WHERE user_id=?", (target_id,)).fetchone()
            if old:
                storage.delete(conn, old["webp_key"], old["jpg_key"])
                conn.execute("DELETE FROM user_avatars WHERE user_id=?", (target_id,))
            # Removing a photo on purpose also stops the sign-in picture coming back.
            conn.execute(
                """INSERT INTO avatar_imports(user_id,status,tried_at) VALUES(?,?,?)
                   ON CONFLICT(user_id) DO UPDATE SET status=excluded.status, tried_at=excluded.tried_at""",
                (target_id, "removed", now_iso()),
            )
            audit(conn, actor["id"], "avatar_removed", "user", target_id)
        return {"removed": True}

    @app.put("/api/me/avatar")
    async def put_my_photo(request: Request, user: dict = Depends(session_user)):
        return await put_photo(user["id"], request, user)

    @app.delete("/api/me/avatar")
    def delete_my_photo(user: dict = Depends(session_user)):
        return drop_photo(user["id"], user)

    @app.put("/api/users/{user_id}/avatar")
    async def put_user_photo(user_id: int, request: Request, user: dict = Depends(management)):
        return await put_photo(user_id, request, user)

    @app.delete("/api/users/{user_id}/avatar")
    def delete_user_photo(user_id: int, user: dict = Depends(management)):
        return drop_photo(user_id, user)

    @app.get("/api/people/photos")
    def photo_people(user: dict = Depends(management)):
        """Owner's list of people whose photo they can set: staff and clients (and managers for the owner)."""
        with database.session() as conn:
            rows = conn.execute(
                "SELECT id, role, first_name, last_name, email FROM users WHERE active=1 ORDER BY role, first_name, last_name"
            ).fetchall()
        return {"people": [row for row in rows if can_manage_photo(user, row)]}

    @app.get("/media/a/{name}")
    def avatar_file(name: str, user: dict = Depends(session_user)):
        key, ext = split_name(name)
        with database.session() as conn:
            found = storage.get(conn, key, "avatar")
            if found and user["role"] == "family":
                owner = conn.execute(
                    "SELECT u.id, u.role FROM media_files m JOIN users u ON u.id=m.owner_id WHERE m.key=?", (key,)
                ).fetchone()
                if not owner or (owner["id"] != user["id"] and owner["role"] == "family"):
                    found = None
        if found and storage.EXT.get(found[1]) != ext:
            found = None
        return media_response(found, cache="private, max-age=86400")

    return {"setup_guide_logo": setup_guide_logo, "bump": bump, "page_head": page_head, "manifest_icons": manifest_icons}
