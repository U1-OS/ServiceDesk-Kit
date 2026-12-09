"""Owner data export: every table as CSV in one zip, or the SQLite file itself.

Your records stay yours. Secrets that only make sense inside this install
(password hashes, authenticator secrets, session ids, calendar-feed hashes and
stored Xero tokens) are left out of the CSV export. Private notes and intake
answers are decrypted so the export is readable without the portal.
"""
from __future__ import annotations

import csv
import io
import json
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from .security import csv_safe_cell

SKIP_TABLES = {"sessions", "login_attempts", "calendar_feeds", "schema_migrations",
               "oauth_states", "email_tokens", "mfa_recovery_codes", "trusted_devices",
               "idempotency_keys"}
SKIP_COLUMNS = {
    "users": {"password_hash", "mfa_secret", "mfa_pending_secret"},
    "webauthn_credentials": {"public_key"},
    "bookings": {"cancel_token_hash"},
    "accountant_access": {"token_hash"},
}
SECRET_SETTINGS = {"xero_tokens", "xero_oauth_state", "stripe_secret", "smtp_password", "twilio_auth_token"}
SEALED = {("care_notes", "note"), ("participants", "care_alert"), ("intake_submissions", "answers")}


def csv_zip(conn, unseal) -> bytes:
    buffer = io.BytesIO()
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest = {"exported_at": stamp, "tables": {}}
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for table in conn.tables():
            if table in SKIP_TABLES:
                continue
            rows = conn.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()  # noqa: S608 - names come from the catalog
            columns = [c for c in (list(rows[0].keys()) if rows else sorted(conn.columns(table))) if c not in SKIP_COLUMNS.get(table, set())]
            text = io.StringIO()
            writer = csv.writer(text)
            writer.writerow(columns)
            for row in rows:
                if table == "portal_settings" and row.get("key") in SECRET_SETTINGS:
                    continue
                values = []
                for column in columns:
                    value = row.get(column)
                    if (table, column) in SEALED and value:
                        try:
                            value = unseal(value)
                        except Exception:  # noqa: BLE001 - keep the export going
                            value = "[encrypted]"
                    values.append("" if value is None else csv_safe_cell(value))
                writer.writerow(values)
            archive.writestr(f"{table}.csv", "\ufeff" + text.getvalue())
            manifest["tables"][table] = len(rows)
        archive.writestr("README.txt", (
            "Your portal data, one CSV file per table. Open them in Excel, Numbers or Google Sheets.\n"
            "Amounts ending in _cents are whole cents (2500 = 25.00).\n"
            "Password hashes, authenticator secrets, sessions and connection tokens are not included.\n"
        ))
        archive.writestr("manifest.json", json.dumps(manifest, indent=2))
    return buffer.getvalue()


def sqlite_copy(sqlite_path: Path) -> Path:
    """Consistent copy using SQLite's online backup, safe while the portal is running."""
    target = Path(tempfile.mkstemp(prefix="portal-backup-", suffix=".db")[1])
    source = sqlite3.connect(sqlite_path)
    try:
        dest = sqlite3.connect(target)
        with dest:
            source.backup(dest)
        dest.close()
    finally:
        source.close()
    return target
