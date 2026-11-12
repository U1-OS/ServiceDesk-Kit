"""Encrypt short secrets and care notes. The key never goes into the database."""
from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

PREFIX = "enc:v1:"


def fernet_for(secret: str) -> Fernet:
    digest = hashlib.sha256(secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_text(cipher: Fernet, value: str | None) -> str:
    if not value:
        return ""
    if value.startswith(PREFIX):
        return value
    token = cipher.encrypt(value.encode("utf-8")).decode("ascii")
    return PREFIX + token


def decrypt_text(cipher: Fernet, value: str | None) -> str:
    if not value:
        return ""
    if not value.startswith(PREFIX):
        return value
    try:
        return cipher.decrypt(value[len(PREFIX):].encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, TypeError):
        return ""
