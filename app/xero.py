"""Optional accounting integration. Off unless the buyer turns it on."""
from __future__ import annotations

from typing import Callable


class XeroNotConfigured(Exception):
    pass


class XeroIntegration:
    """Push an already-approved invoice. The app never calls this before approval.

    `transport` is the plug-in. The default does not contact the network. A buyer
    can set KIT_XERO_TRANSPORT=http and supply client credentials, or replace
    `transport` with their own callable in process.
    """

    def __init__(self, settings, transport: Callable | None = None):
        self.enabled = bool(settings.xero_enabled)
        self.client_id = settings.xero_client_id
        self.client_secret = settings.xero_client_secret
        self._transport = transport

    def push_approved_invoice(self, invoice: dict, contact: dict) -> dict:
        if not self.enabled:
            return {"provider": None, "provider_id": None, "provider_status": "not_configured"}
        transport = self._transport
        if transport is None:
            if not self.client_id or not self.client_secret:
                raise XeroNotConfigured("Xero is enabled but client credentials are empty")
            raise XeroNotConfigured("Xero is enabled but no transport is attached")
        result = transport(invoice, contact)
        if not isinstance(result, dict) or not result.get("provider_id"):
            raise XeroNotConfigured("Xero transport did not return a provider id")
        return {"provider": "xero", "provider_id": str(result["provider_id"]), "provider_status": "drafted"}
