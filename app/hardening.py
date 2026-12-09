"""Security headers, a content security policy, per-address rate limits, compression, static caching, and the
small public files a modern web app needs (web manifest, service worker, robots.txt)."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from starlette.middleware.gzip import GZipMiddleware

from .security import resolve_client_ip

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"

# Unauthenticated and sensitive rate-limited POST endpoints: sign-in, MFA, sign-up, booking, exports.
LIMITED_PREFIXES = (
    "/api/public/", "/api/login", "/api/setup", "/api/enquiries", "/api/auth/", "/api/signup",
    "/api/mfa/confirm", "/api/mfa/verify", "/api/mfa/email-code",
    "/api/mfa/passkey/options", "/api/mfa/passkey/verify",
    "/api/vouchers/check", "/api/demo/enter", "/api/backups/verify",
)


def _script_hash(source: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(source.encode("utf-8")).digest()).decode() + "'"


class RateLimiter:
    """A sliding one-minute window per client address. In memory, so it resets on restart; enough to blunt
    credential stuffing, booking spam and link guessing on a single small server."""

    def __init__(self, per_minute: int):
        self.per_minute = per_minute
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, key: str) -> tuple[bool, int]:
        if self.per_minute <= 0:
            return True, 0
        now = time.monotonic()
        with self.lock:
            window = self.hits[key]
            while window and now - window[0] > 60:
                window.popleft()
            if len(window) >= self.per_minute:
                return False, max(1, int(60 - (now - window[0])) + 1)
            window.append(now)
            if len(self.hits) > 50_000:
                self.hits.clear()
        return True, 0


def asset_version() -> str:
    digest = hashlib.sha256()
    for path in sorted(STATIC.rglob("*")):
        if path.is_file() and path.suffix in {".js", ".css", ".json", ".html", ".svg"}:
            digest.update(path.name.encode())
            digest.update(str(path.stat().st_mtime_ns).encode())
    return digest.hexdigest()[:10]


def install(app, *, settings, document_script: str, database=None, stored_settings=None, brand=None) -> None:
    """`brand` is optional hooks from app.brandkit: `page_head(html, base_url)` and `manifest_icons(kit)` plus `resolve(conn)`."""
    production = settings.environment == "production" if hasattr(settings, "environment") else os.environ.get("KIT_ENV") == "production"
    https = (settings.public_url or "").startswith("https://")
    frame_ancestors = os.environ.get("KIT_FRAME_ANCESTORS", "'none'").strip() or "'none'"
    allow_index = os.environ.get("KIT_SEARCH_INDEXING", "false").strip().lower() in {"1", "true", "yes", "on"} and not settings.demo
    csp = "; ".join([
        "default-src 'self'",
        f"script-src 'self' {_script_hash(document_script)}",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob: https:",
        "font-src 'self'",
        "connect-src 'self'",
        "manifest-src 'self'",
        "worker-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self' https://appleid.apple.com https://accounts.google.com https://checkout.stripe.com",
        f"frame-ancestors {frame_ancestors}",
    ] + (["upgrade-insecure-requests"] if production and https else []))
    limiter = RateLimiter(int(os.environ.get("KIT_RATE_LIMIT_PER_MINUTE", "40") or 0))
    app.state.rate_limiter = limiter
    version = asset_version()
    app.state.asset_version = version

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        path = request.url.path
        if request.method == "POST" and path.startswith(LIMITED_PREFIXES):
            client = resolve_client_ip(
                request.client.host if request.client else "unknown",
                request.headers.get("x-forwarded-for"),
                getattr(settings, "trusted_proxies", ""),
            )
            ok, wait = limiter.allow(f"{client}|{path}")
            if not ok:
                return JSONResponse({"detail": "Too many requests. Wait a minute, then try again."}, status_code=429,
                                    headers={"Retry-After": str(wait), "Cache-Control": "no-store"})
        response = await call_next(request)
        headers = response.headers
        headers.setdefault("X-Content-Type-Options", "nosniff")
        headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        headers.setdefault("Cross-Origin-Opener-Policy", "same-origin-allow-popups")
        if frame_ancestors == "'none'":
            headers.setdefault("X-Frame-Options", "DENY")
        content_type = headers.get("content-type", "")
        if content_type.startswith("text/html"):
            headers["Content-Security-Policy"] = csp
        if production and https:
            headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if path.startswith("/api/"):
            headers["Cache-Control"] = "no-store"
        if path.startswith("/static/"):
            if request.query_params.get("v"):
                headers["Cache-Control"] = "public, max-age=31536000, immutable"
            elif path.startswith(("/static/fonts/", "/static/icons/")):
                headers["Cache-Control"] = "public, max-age=2592000"
            else:
                headers["Cache-Control"] = "no-cache"
        return response

    app.add_middleware(GZipMiddleware, minimum_size=800, compresslevel=6)

    index_source = (STATIC / "index.html").read_text(encoding="utf-8")

    def render_index(base_url: str = "", source: str | None = None) -> str:
        raw = source if source is not None else index_source
        html = brand["page_head"](raw, base_url) if brand else raw
        if source is None:
            for name in ("theme.css", "kit.css", "demand.css", "brand.css", "auth.css", "app.js", "boot.js"):
                html = html.replace(f'/static/{name}"', f'/static/{name}?v={version}"')
        if allow_index:
            html = html.replace('<meta name="robots" content="noindex,nofollow">', '<meta name="robots" content="index,follow">')
        return html

    app.state.render_index = render_index

    @app.get("/manifest.webmanifest")
    def manifest():
        name, short, colour, icons = settings.business_name, settings.business_name, "#6d4aff", None
        if database is not None and stored_settings is not None:
            with database.session() as conn:
                stored = stored_settings(conn)
                colour = stored.get("brand_accent") or colour
                icons = brand["manifest_icons"](brand["resolve"](conn)) if brand else None
            name = stored.get("business_name") or name
            short = name
        body = {
            "name": name, "short_name": short[:24], "start_url": "/?source=pwa", "scope": "/", "display": "standalone",
            "background_color": "#06070c", "theme_color": "#06070c", "description": "Bookings, clients and invoices.",
            "icons": icons or [
                {"src": "/static/icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
                {"src": "/static/icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
                {"src": "/static/icons/maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
            ],
            "shortcuts": [{"name": "Book a time", "url": "/#public-booking"}],
            "accent_color": colour,
        }
        return Response(json.dumps(body), media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})

    @app.get("/sw.js")
    def service_worker():
        source = (STATIC / "sw.js").read_text(encoding="utf-8").replace("__VERSION__", version)
        return Response(source, media_type="text/javascript", headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})

    @app.get("/robots.txt")
    def robots():
        if allow_index:
            text = "User-agent: *\nAllow: /$\nDisallow: /api/\nDisallow: /manage\nDisallow: /claim\nDisallow: /invoices/\nDisallow: /receipts/\n"
        else:
            text = "User-agent: *\nDisallow: /\n"
        return PlainTextResponse(text, headers={"Cache-Control": "public, max-age=3600"})

    @app.get("/.well-known/security.txt")
    def security_txt():
        contact = (settings.contact or {}).get("email") or "security@example.invalid"
        return PlainTextResponse(f"Contact: mailto:{contact}\nPreferred-Languages: en\n")
