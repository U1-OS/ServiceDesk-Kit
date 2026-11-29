"""Optional Xero sync. Off unless the owner turns it on and connects their own Xero app.

How it connects (as of late 2026):
- The owner creates a free "Web app" at developer.xero.com (Starter plan: up to
  5 connected organisations, 1,000 API calls per organisation per day) and sets
  KIT_XERO_CLIENT_ID, KIT_XERO_CLIENT_SECRET and KIT_XERO_REDIRECT_URI.
- Settings > Xero > Connect runs the standard OAuth 2.0 code flow. Tokens are
  encrypted at rest with KIT_DATA_KEY and refreshed automatically.
- Xero stopped selling new Custom Connections on 1 December 2026, so this kit
  does not depend on them.

Only approved invoices are pushed, as DRAFT by default, so the bookkeeper still
approves them in Xero. Contacts are matched by email before one is created.
"""
from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

AUTHORIZE_URL = "https://login.xero.com/identity/connect/authorize"
TOKEN_URL = "https://identity.xero.com/connect/token"
REVOKE_URL = "https://identity.xero.com/connect/revocation"
CONNECTIONS_URL = "https://api.xero.com/connections"
API = "https://api.xero.com/api.xro/2.0"
SCOPES = "offline_access accounting.contacts accounting.invoices"


class XeroNotConfigured(Exception):
    pass


class XeroError(Exception):
    pass


def _default_http(method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, dict]:
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - fixed Xero endpoints
            raw = response.read()
            return response.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {"raw": raw[:300].decode("utf-8", "replace")}
        return exc.code, payload


class XeroIntegration:
    """Push approved invoices and their contacts to the owner's Xero organisation.

    `transport` is still accepted for buyers who wired their own callable
    ``(invoice, contact) -> {"provider_id": ...}`` in an earlier version.
    """

    def __init__(self, settings, transport: Callable | None = None, http: Callable | None = None):
        self.settings = settings
        self.enabled = bool(settings.xero_enabled)
        self.client_id = settings.xero_client_id
        self.client_secret = settings.xero_client_secret
        self.redirect_uri = getattr(settings, "xero_redirect_uri", "")
        self._transport = transport
        self.http = http or _default_http
        self._load: Callable[[], dict] = lambda: {}
        self._save: Callable[[dict], None] = lambda tokens: None

    # Token storage is supplied by the app so tokens are sealed with the data key.
    def bind_store(self, load: Callable[[], dict], save: Callable[[dict], None]) -> None:
        self._load, self._save = load, save

    def credentials_ready(self) -> bool:
        return bool(self.client_id and self.client_secret and self.redirect_uri)

    def status(self) -> dict:
        tokens = self._load() if self.enabled else {}
        return {
            "enabled": self.enabled,
            "credentials": self.credentials_ready(),
            "connected": bool(tokens.get("refresh_token") and tokens.get("tenant_id")),
            "tenant_name": tokens.get("tenant_name", ""),
            "redirect_uri": self.redirect_uri,
            "invoice_status": self.settings.xero_invoice_status,
        }

    def authorize_url(self, state: str) -> str:
        if not self.enabled:
            raise XeroNotConfigured("Xero is off. Set KIT_XERO_ENABLED=true first.")
        if not self.credentials_ready():
            raise XeroNotConfigured("Set KIT_XERO_CLIENT_ID, KIT_XERO_CLIENT_SECRET and KIT_XERO_REDIRECT_URI (or KIT_PUBLIC_URL).")
        query = urllib.parse.urlencode({
            "response_type": "code", "client_id": self.client_id, "redirect_uri": self.redirect_uri,
            "scope": SCOPES, "state": state,
        })
        return f"{AUTHORIZE_URL}?{query}"

    def _basic(self) -> str:
        return "Basic " + base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()

    def _token_request(self, form: dict) -> dict:
        status, payload = self.http("POST", TOKEN_URL, {
            "Authorization": self._basic(), "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json",
        }, urllib.parse.urlencode(form).encode())
        if status != 200 or not payload.get("access_token"):
            raise XeroError(f"Xero sign-in failed ({status}): {payload.get('error', 'no token')}")
        return payload

    def exchange_code(self, code: str) -> dict:
        payload = self._token_request({"grant_type": "authorization_code", "code": code, "redirect_uri": self.redirect_uri})
        tokens = self._tokens_from(payload, {})
        status, connections = self.http("GET", CONNECTIONS_URL, {
            "Authorization": f"Bearer {tokens['access_token']}", "Accept": "application/json",
        }, None)
        if status != 200 or not isinstance(connections, list) or not connections:
            raise XeroError("Xero did not return an organisation for this sign-in.")
        chosen = next((item for item in connections if item.get("tenantType") == "ORGANISATION"), connections[0])
        tokens["tenant_id"] = chosen.get("tenantId", "")
        tokens["tenant_name"] = chosen.get("tenantName", "")
        self._save(tokens)
        return {"tenant_name": tokens["tenant_name"]}

    @staticmethod
    def _tokens_from(payload: dict, previous: dict) -> dict:
        return {
            **previous,
            "access_token": payload["access_token"],
            "refresh_token": payload.get("refresh_token") or previous.get("refresh_token", ""),
            "expires_at": int(time.time()) + int(payload.get("expires_in", 1800)),
        }

    def _access(self) -> dict:
        tokens = self._load()
        if not tokens.get("refresh_token") or not tokens.get("tenant_id"):
            raise XeroNotConfigured("Xero is enabled but not connected. Open Settings > Xero > Connect.")
        if int(tokens.get("expires_at", 0)) - 60 <= int(time.time()):
            payload = self._token_request({"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"]})
            tokens = self._tokens_from(payload, tokens)
            self._save(tokens)
        return tokens

    def _api(self, method: str, path: str, body: dict | None = None, query: dict | None = None) -> dict:
        tokens = self._access()
        url = f"{API}/{path}"
        if query:
            url += "?" + urllib.parse.urlencode(query)
        status, payload = self.http(method, url, {
            "Authorization": f"Bearer {tokens['access_token']}", "xero-tenant-id": tokens["tenant_id"],
            "Accept": "application/json", "Content-Type": "application/json",
        }, json.dumps(body).encode() if body is not None else None)
        if status not in (200, 201):
            detail = ""
            for element in payload.get("Elements", []) if isinstance(payload, dict) else []:
                for error in element.get("ValidationErrors", []):
                    detail = error.get("Message", "")
                    break
            raise XeroError(f"Xero returned {status}. {detail or payload.get('Message', '') if isinstance(payload, dict) else ''}".strip())
        return payload

    def disconnect(self) -> None:
        tokens = self._load()
        if tokens.get("refresh_token") and self.credentials_ready():
            try:
                self.http("POST", REVOKE_URL, {"Authorization": self._basic(), "Content-Type": "application/x-www-form-urlencoded"},
                          urllib.parse.urlencode({"token": tokens["refresh_token"]}).encode())
            except Exception:  # noqa: BLE001 - local disconnect still succeeds
                pass
        self._save({})

    def ensure_contact(self, contact: dict) -> str:
        email = (contact.get("email") or "").strip()
        name = f"{contact.get('first_name', '')} {contact.get('last_name', '')}".strip() or email
        if email:
            found = self._api("GET", "Contacts", query={"where": f'EmailAddress=="{email}"'})
            for item in found.get("Contacts", []):
                if item.get("ContactID"):
                    return item["ContactID"]
        created = self._api("POST", "Contacts", {"Contacts": [{
            "Name": name if not email else f"{name} ({email})" if name != email else email,
            "FirstName": contact.get("first_name", ""), "LastName": contact.get("last_name", ""), "EmailAddress": email,
        }]})
        contacts = created.get("Contacts", [])
        if not contacts or not contacts[0].get("ContactID"):
            raise XeroError("Xero did not return a contact id.")
        return contacts[0]["ContactID"]

    def invoice_payload(self, invoice: dict, contact_id: str) -> dict:
        seller = invoice.get("seller") or {}
        registered = bool(seller.get("tax_registered")) and bool(invoice.get("tax_rate_bp"))
        if not registered:
            amount_types = "NoTax"
        else:
            amount_types = "Inclusive" if invoice.get("prices_include_tax") else "Exclusive"
        lines = []
        for line in invoice.get("lines", []):
            item = {
                "Description": line["description"],
                "Quantity": line["quantity_x100"] / 100,
                "UnitAmount": line["unit_cents"] / 100,
                "AccountCode": self.settings.xero_account_code,
            }
            tax_type = self.settings.xero_tax_type_taxable if line.get("taxable") else self.settings.xero_tax_type_free
            if registered and tax_type:
                item["TaxType"] = tax_type
            lines.append(item)
        return {
            "Type": "ACCREC", "Contact": {"ContactID": contact_id}, "InvoiceNumber": invoice.get("number") or "",
            "Reference": invoice.get("description", "")[:255], "Date": invoice.get("issue_date") or None,
            "DueDate": invoice.get("due_date") or None, "LineAmountTypes": amount_types,
            "Status": self.settings.xero_invoice_status, "LineItems": lines,
        }

    def push_approved_invoice(self, invoice: dict, contact: dict) -> dict:
        if not self.enabled:
            return {"provider": None, "provider_id": None, "provider_status": "not_configured"}
        if self._transport is not None:
            result = self._transport(invoice, contact)
            if not isinstance(result, dict) or not result.get("provider_id"):
                raise XeroNotConfigured("Xero transport did not return a provider id")
            return {"provider": "xero", "provider_id": str(result["provider_id"]), "provider_status": "drafted"}
        if not self.credentials_ready():
            raise XeroNotConfigured("Xero is enabled but client credentials are empty")
        if invoice.get("status") not in {"approved", "issued"}:
            raise XeroNotConfigured("Only approved invoices are sent to Xero")
        contact_id = self.ensure_contact(contact)
        saved = self._api("POST", "Invoices", {"Invoices": [self.invoice_payload(invoice, contact_id)]})
        invoices = saved.get("Invoices", [])
        if not invoices or not invoices[0].get("InvoiceID"):
            raise XeroError("Xero did not return an invoice id.")
        return {"provider": "xero", "provider_id": invoices[0]["InvoiceID"], "provider_status": self.settings.xero_invoice_status.lower(),
                "contact_id": contact_id}

    def credit_note_payload(self, refund: dict, invoice: dict, contact_id: str) -> dict:
        """An ACCRECCREDIT draft that mirrors the portal's adjustment note."""
        seller = invoice.get("seller") or {}
        registered = bool(seller.get("tax_registered")) and bool(invoice.get("tax_rate_bp")) and bool(refund.get("tax_cents"))
        lines = []
        for line in refund.get("lines") or []:
            item = {"Description": line["description"], "Quantity": line["quantity_x100"] / 100,
                    "UnitAmount": line["unit_cents"] / 100, "AccountCode": self.settings.xero_account_code}
            tax_type = self.settings.xero_tax_type_taxable if line.get("taxable") else self.settings.xero_tax_type_free
            if registered and tax_type:
                item["TaxType"] = tax_type
            lines.append(item)
        if not lines:
            item = {"Description": f"Adjustment to {invoice.get('number') or ''}".strip(), "Quantity": 1,
                    "UnitAmount": int(refund["amount_cents"]) / 100, "AccountCode": self.settings.xero_account_code}
            if registered and self.settings.xero_tax_type_taxable:
                item["TaxType"] = self.settings.xero_tax_type_taxable
            lines.append(item)
        if not registered:
            amount_types = "NoTax"
        elif refund.get("lines"):
            amount_types = "Inclusive" if invoice.get("prices_include_tax") else "Exclusive"
        else:
            amount_types = "Inclusive"
        return {"Type": "ACCRECCREDIT", "Contact": {"ContactID": contact_id}, "CreditNoteNumber": refund.get("number") or "",
                "Reference": (invoice.get("number") or "")[:255], "Date": refund.get("issue_date") or None,
                "LineAmountTypes": amount_types, "Status": "DRAFT", "LineItems": lines}

    def push_credit_note(self, refund: dict, invoice: dict, contact: dict) -> dict:
        """Credit notes always go to Xero as drafts, so the owner allocates them there."""
        if not self.enabled:
            return {"provider": None, "provider_id": None, "provider_status": "not_configured"}
        if self._transport is not None:
            result = self._transport({**refund, "type": "credit_note"}, contact)
            if not isinstance(result, dict) or not result.get("provider_id"):
                raise XeroNotConfigured("Xero transport did not return a provider id")
            return {"provider": "xero", "provider_id": str(result["provider_id"]), "provider_status": "drafted"}
        if not self.credentials_ready():
            raise XeroNotConfigured("Xero is enabled but client credentials are empty")
        contact_id = self.ensure_contact(contact)
        saved = self._api("POST", "CreditNotes", {"CreditNotes": [self.credit_note_payload(refund, invoice, contact_id)]})
        notes = saved.get("CreditNotes", [])
        if not notes or not notes[0].get("CreditNoteID"):
            raise XeroError("Xero did not return a credit note id.")
        return {"provider": "xero", "provider_id": notes[0]["CreditNoteID"], "provider_status": "draft"}
