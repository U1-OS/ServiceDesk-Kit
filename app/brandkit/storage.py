"""Uploaded files live in the database (base64), never on a path built from user input.

That keeps one backup for everything, works on hosts with no persistent disk, and means a file name can never
escape a folder. Keys are random 144-bit tokens; the routes only accept that exact shape.
"""
from __future__ import annotations

import base64
import re
import secrets

from ..security import now_iso

KEY = re.compile(r"^[A-Za-z0-9_-]{24}$")
EXT = {"image/webp": "webp", "image/jpeg": "jpg", "image/png": "png", "image/svg+xml": "svg", "application/pdf": "pdf"}


def put(conn, *, scope: str, mime: str, data: bytes, owner_id: int | None = None) -> str:
    key = secrets.token_urlsafe(18)
    conn.execute(
        "INSERT INTO media_files(key,scope,mime,data,size_bytes,owner_id,created_at) VALUES(?,?,?,?,?,?,?)",
        (key, scope, mime, base64.b64encode(data).decode("ascii"), len(data), owner_id, now_iso()),
    )
    return key


def get(conn, key: str, scope: str) -> tuple[bytes, str] | None:
    if not KEY.match(key or ""):
        return None
    row = conn.execute("SELECT mime, data FROM media_files WHERE key=? AND scope=?", (key, scope)).fetchone()
    if not row:
        return None
    return base64.b64decode(row["data"]), row["mime"]


def delete(conn, *keys: str) -> None:
    for key in keys:
        if key:
            conn.execute("DELETE FROM media_files WHERE key=?", (key,))


def url(prefix: str, key: str, mime: str) -> str:
    return f"/media/{prefix}/{key}.{EXT.get(mime, 'bin')}" if key else ""
