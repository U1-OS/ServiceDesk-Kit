"""Database-backed Idempotency-Key support for financial mutations (SQLite & PostgreSQL)."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Callable

from fastapi.responses import JSONResponse

from ..errors import PortalError
from ..security import now_iso

_KEY_RE = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")


def read_key(request) -> str:
    raw = (request.headers.get("idempotency-key") or "").strip()
    if not raw:
        return ""
    if not _KEY_RE.fullmatch(raw):
        raise PortalError(400, "Idempotency-Key must be 8–128 URL-safe characters.")
    return raw


def hash_payload(payload) -> str:
    data = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def run_mutating(
    conn,
    *,
    request,
    actor_id: int,
    payload,
    status_code: int = 200,
    fn: Callable[[], dict],
) -> JSONResponse | dict:
    """Execute a financial mutation once per (actor, method, path, Idempotency-Key)."""
    key = read_key(request)
    if not key:
        return fn()
    method = request.method.upper()
    path = request.url.path
    digest = hash_payload(payload)
    existing = conn.execute(
        """SELECT body_hash, status_code, response_json
           FROM idempotency_keys
           WHERE actor_id=? AND idem_key=? AND method=? AND path=?""",
        (actor_id, key, method, path),
    ).fetchone()
    if existing:
        if existing["body_hash"] != digest:
            raise PortalError(409, "Idempotency-Key was already used with different parameters.")
        return JSONResponse(
            json.loads(existing["response_json"]),
            status_code=int(existing["status_code"]),
            headers={"Idempotent-Replayed": "true"},
        )
    result = fn()
    conn.execute(
        """INSERT INTO idempotency_keys(actor_id, idem_key, method, path, body_hash, status_code, response_json, created_at)
           VALUES(?,?,?,?,?,?,?,?)""",
        (actor_id, key, method, path, digest, status_code, json.dumps(result, default=str), now_iso()),
    )
    return JSONResponse(result, status_code=status_code)
