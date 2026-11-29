"""Electronic signatures for waivers and quotes.

What is kept with each signature, so it stands up later: the exact text that
was shown, a SHA-256 of that text, the typed name or the drawn mark, the time,
the IP address and the browser. Signing again replaces nothing: one signature
per document per client, and a changed waiver text needs a new signature.
"""
from __future__ import annotations

import hashlib
import re

from ..errors import PortalError
from ..i18n import t
from ..security import now_iso

_PNG = re.compile(r"^data:image/png;base64,[A-Za-z0-9+/=]+$")
MAX_IMAGE = 180_000


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def clean(name: str, method: str, image: str) -> tuple[str, str, str]:
    name = " ".join((name or "").split())
    if len(name) < 2 or len(name) > 120:
        raise PortalError(400, t("demand.err.signName"))
    if method not in {"typed", "drawn"}:
        raise PortalError(400, t("demand.sign.method"))
    image = image or ""
    if method == "drawn":
        if not _PNG.match(image) or len(image) > MAX_IMAGE:
            raise PortalError(400, t("demand.err.signImage"))
    else:
        image = ""
    return name, method, image


def record(conn, *, doc_type: str, doc_id: int, family_id: int, name: str, method: str, image: str, text: str,
           ip: str, agent: str) -> dict:
    name, method, image = clean(name, method, image)
    hashed = digest(text)
    existing = conn.execute(
        "SELECT * FROM signatures WHERE doc_type=? AND doc_id=? AND family_id=?", (doc_type, doc_id, family_id)
    ).fetchone()
    if existing and existing["document_hash"] == hashed:
        raise PortalError(409, t("demand.sign.already"))
    if existing:
        conn.execute("DELETE FROM signatures WHERE id=?", (existing["id"],))
    sig_id = conn.execute(
        """INSERT INTO signatures(doc_type,doc_id,family_id,signer_name,method,image_data,document_text,document_hash,
               ip_address,user_agent,signed_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (doc_type, doc_id, family_id, name, method, image, text, hashed, (ip or "")[:64], (agent or "")[:300], now_iso()),
    ).lastrowid
    return summary(conn.execute("SELECT * FROM signatures WHERE id=?", (sig_id,)).fetchone())


def summary(row: dict | None) -> dict | None:
    if not row:
        return None
    return {key: row[key] for key in ("id", "doc_type", "doc_id", "family_id", "signer_name", "method", "document_hash", "signed_at")}


def for_doc(conn, doc_type: str, doc_id: int, family_id: int) -> dict | None:
    return conn.execute(
        "SELECT * FROM signatures WHERE doc_type=? AND doc_id=? AND family_id=?", (doc_type, doc_id, family_id)
    ).fetchone()


def list_all(conn) -> list[dict]:
    rows = conn.execute(
        """SELECT s.id, s.doc_type, s.doc_id, s.family_id, s.signer_name, s.method, s.document_hash, s.signed_at,
                  u.first_name, u.last_name, u.email FROM signatures s JOIN users u ON u.id=s.family_id ORDER BY s.id DESC LIMIT 500"""
    ).fetchall()
    return rows
