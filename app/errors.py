"""Shared request errors that stay independent of the HTTP framework."""
from __future__ import annotations


class PortalError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail
