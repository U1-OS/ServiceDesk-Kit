"""SQLite by default, PostgreSQL when a database URL is set."""
from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from typing import Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('family','staff','manager','owner')),
  first_name TEXT NOT NULL,
  last_name TEXT NOT NULL DEFAULT '',
  phone TEXT NOT NULL DEFAULT '',
  mfa_secret TEXT,
  mfa_enabled INTEGER NOT NULL DEFAULT 0,
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  csrf_token TEXT NOT NULL,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS login_attempts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL,
  success INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS participants (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  family_id INTEGER NOT NULL REFERENCES users(id),
  first_name TEXT NOT NULL,
  last_name TEXT NOT NULL DEFAULT '',
  level TEXT NOT NULL DEFAULT '',
  care_alert TEXT NOT NULL DEFAULT '',
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS classes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  level TEXT NOT NULL DEFAULT '',
  weekday INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 6),
  start_time TEXT NOT NULL,
  duration_minutes INTEGER NOT NULL,
  capacity INTEGER NOT NULL,
  price_cents INTEGER NOT NULL,
  instructor_id INTEGER REFERENCES users(id),
  active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS enrolments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  participant_id INTEGER NOT NULL REFERENCES participants(id),
  class_id INTEGER NOT NULL REFERENCES classes(id),
  status TEXT NOT NULL CHECK (status IN ('requested','confirmed','cancelled')),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rosters (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  staff_id INTEGER NOT NULL REFERENCES users(id),
  shift_date TEXT NOT NULL,
  start_time TEXT NOT NULL,
  end_time TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('draft','published')),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS time_entries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  staff_id INTEGER NOT NULL REFERENCES users(id),
  clock_in TEXT NOT NULL,
  clock_out TEXT,
  status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attendance (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  enrolment_id INTEGER NOT NULL REFERENCES enrolments(id),
  occurrence_date TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('present','late','absent','excused')),
  recorded_by INTEGER NOT NULL REFERENCES users(id),
  recorded_at TEXT NOT NULL,
  UNIQUE (enrolment_id, occurrence_date)
);
CREATE TABLE IF NOT EXISTS care_notes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  participant_id INTEGER NOT NULL REFERENCES participants(id),
  author_id INTEGER NOT NULL REFERENCES users(id),
  note TEXT NOT NULL,
  flagged INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  archived_at TEXT
);
CREATE TABLE IF NOT EXISTS lesson_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  class_id INTEGER NOT NULL REFERENCES classes(id),
  occurrence_date TEXT NOT NULL,
  instructor_id INTEGER REFERENCES users(id),
  present INTEGER NOT NULL DEFAULT 0,
  late INTEGER NOT NULL DEFAULT 0,
  absent INTEGER NOT NULL DEFAULT 0,
  excused INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL,
  UNIQUE (class_id, occurrence_date)
);
CREATE TABLE IF NOT EXISTS notices (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  audience TEXT NOT NULL CHECK (audience IN ('families','staff','all')),
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  channel TEXT NOT NULL CHECK (channel IN ('in_app','email')),
  status TEXT NOT NULL CHECK (status IN ('published','held','queued')),
  created_by INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  participant_id INTEGER REFERENCES participants(id),
  author_id INTEGER NOT NULL REFERENCES users(id),
  body TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS invoices (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  family_id INTEGER NOT NULL REFERENCES users(id),
  description TEXT NOT NULL,
  amount_cents INTEGER NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('draft','approved','issued')),
  created_by INTEGER NOT NULL REFERENCES users(id),
  approved_by INTEGER REFERENCES users(id),
  approved_at TEXT,
  sent_at TEXT,
  provider TEXT,
  provider_id TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER,
  action TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id TEXT,
  detail TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uniq_open_clock ON time_entries(staff_id) WHERE clock_out IS NULL;
CREATE TABLE IF NOT EXISTS schema_migrations (
  version INTEGER PRIMARY KEY,
  applied_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_participants_family ON participants(family_id);
CREATE INDEX IF NOT EXISTS idx_enrolments_participant ON enrolments(participant_id, status);
CREATE INDEX IF NOT EXISTS idx_enrolments_class ON enrolments(class_id, status);
CREATE INDEX IF NOT EXISTS idx_classes_instructor ON classes(instructor_id, active);
CREATE INDEX IF NOT EXISTS idx_rosters_staff ON rosters(staff_id, shift_date);
CREATE INDEX IF NOT EXISTS idx_care_notes_participant ON care_notes(participant_id, archived_at);
CREATE INDEX IF NOT EXISTS idx_login_attempts_email ON login_attempts(email, created_at);
CREATE TABLE IF NOT EXISTS waitlist (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  participant_id INTEGER NOT NULL REFERENCES participants(id),
  class_id INTEGER NOT NULL REFERENCES classes(id),
  status TEXT NOT NULL CHECK (status IN ('waiting','booked','withdrawn')),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_waitlist_class ON waitlist(class_id, status);
CREATE TABLE IF NOT EXISTS enquiries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  email TEXT NOT NULL,
  phone TEXT NOT NULL DEFAULT '',
  message TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('new','contacted','closed')),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS portal_settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_preferences (
  user_id INTEGER PRIMARY KEY REFERENCES users(id),
  locale TEXT NOT NULL DEFAULT '',
  time_zone TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS bookings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  class_id INTEGER NOT NULL REFERENCES classes(id),
  occurrence_date TEXT NOT NULL,
  participant_id INTEGER REFERENCES participants(id),
  family_id INTEGER REFERENCES users(id),
  guest_name TEXT NOT NULL DEFAULT '',
  guest_email TEXT NOT NULL DEFAULT '',
  guest_phone TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL CHECK (status IN ('booked','cancelled','no_show','attended')),
  cancel_token_hash TEXT NOT NULL,
  deposit_cents INTEGER NOT NULL DEFAULT 0,
  payment_url TEXT NOT NULL DEFAULT '',
  payment_note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  cancelled_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_bookings_slot ON bookings(class_id, occurrence_date, status);
CREATE INDEX IF NOT EXISTS idx_bookings_family ON bookings(family_id, status);
CREATE UNIQUE INDEX IF NOT EXISTS uniq_guest_booking ON bookings(class_id, occurrence_date, guest_email) WHERE status='booked' AND guest_email<>'';
CREATE UNIQUE INDEX IF NOT EXISTS uniq_participant_booking ON bookings(class_id, occurrence_date, participant_id) WHERE status='booked' AND participant_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS visit_waitlist (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  class_id INTEGER NOT NULL REFERENCES classes(id),
  occurrence_date TEXT NOT NULL,
  participant_id INTEGER REFERENCES participants(id),
  family_id INTEGER REFERENCES users(id),
  guest_name TEXT NOT NULL DEFAULT '',
  guest_email TEXT NOT NULL DEFAULT '',
  guest_phone TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL CHECK (status IN ('waiting','offered','booked','expired','withdrawn','missed')),
  offer_token_hash TEXT NOT NULL DEFAULT '',
  leave_token_hash TEXT NOT NULL DEFAULT '',
  offered_at TEXT,
  offer_expires_at TEXT,
  booking_id INTEGER REFERENCES bookings(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_visit_waitlist_slot ON visit_waitlist(class_id, occurrence_date, status);
CREATE INDEX IF NOT EXISTS idx_visit_waitlist_offer ON visit_waitlist(offer_token_hash);
CREATE TABLE IF NOT EXISTS closed_days (
  day TEXT PRIMARY KEY,
  note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outbound_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  channel TEXT NOT NULL CHECK (channel IN ('email','sms')),
  kind TEXT NOT NULL,
  to_address TEXT NOT NULL DEFAULT '',
  subject TEXT NOT NULL DEFAULT '',
  body TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('queued','sent','failed','skipped')),
  booking_id INTEGER REFERENCES bookings(id),
  scheduled_for TEXT NOT NULL,
  created_at TEXT NOT NULL,
  sent_at TEXT,
  detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_outbound_due ON outbound_messages(status, scheduled_for);
CREATE TABLE IF NOT EXISTS credit_packs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  family_id INTEGER NOT NULL REFERENCES users(id),
  name TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('pack','membership')),
  sessions_total INTEGER NOT NULL,
  sessions_remaining INTEGER NOT NULL,
  low_balance_at INTEGER NOT NULL DEFAULT 2,
  status TEXT NOT NULL CHECK (status IN ('active','exhausted','void')),
  invoice_id INTEGER REFERENCES invoices(id),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_credit_packs_family ON credit_packs(family_id, status);
CREATE TABLE IF NOT EXISTS credit_ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  pack_id INTEGER NOT NULL REFERENCES credit_packs(id),
  attendance_id INTEGER,
  booking_id INTEGER REFERENCES bookings(id),
  delta INTEGER NOT NULL,
  reason TEXT NOT NULL,
  actor_id INTEGER,
  created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uniq_credit_attendance ON credit_ledger(attendance_id) WHERE attendance_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uniq_credit_booking ON credit_ledger(booking_id) WHERE booking_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS intake_templates (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  business_type TEXT NOT NULL,
  title TEXT NOT NULL,
  waiver_text TEXT NOT NULL DEFAULT '',
  required_before_booking INTEGER NOT NULL DEFAULT 0,
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uniq_intake_type ON intake_templates(business_type) WHERE active=1;
CREATE TABLE IF NOT EXISTS intake_fields (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  template_id INTEGER NOT NULL REFERENCES intake_templates(id),
  field_key TEXT NOT NULL,
  label TEXT NOT NULL,
  field_type TEXT NOT NULL CHECK (field_type IN ('text','textarea','checkbox','select','date')),
  required INTEGER NOT NULL DEFAULT 0,
  options_json TEXT NOT NULL DEFAULT '',
  sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_intake_fields_template ON intake_fields(template_id, sort_order);
CREATE TABLE IF NOT EXISTS intake_submissions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  template_id INTEGER NOT NULL REFERENCES intake_templates(id),
  family_id INTEGER NOT NULL REFERENCES users(id),
  participant_id INTEGER REFERENCES participants(id),
  answers TEXT NOT NULL,
  waiver_accepted INTEGER NOT NULL DEFAULT 0,
  submitted_at TEXT NOT NULL,
  UNIQUE (template_id, family_id)
);
CREATE TABLE IF NOT EXISTS invoice_payments (
  invoice_id INTEGER PRIMARY KEY REFERENCES invoices(id),
  payment_url TEXT NOT NULL DEFAULT '',
  payment_note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS invoice_lines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  invoice_id INTEGER NOT NULL REFERENCES invoices(id),
  description TEXT NOT NULL,
  quantity_x100 INTEGER NOT NULL DEFAULT 100,
  unit_cents INTEGER NOT NULL,
  line_cents INTEGER NOT NULL,
  taxable INTEGER NOT NULL DEFAULT 1,
  sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_invoice_lines_invoice ON invoice_lines(invoice_id, sort_order);
CREATE TABLE IF NOT EXISTS payments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  invoice_id INTEGER REFERENCES invoices(id),
  family_id INTEGER REFERENCES users(id),
  booking_id INTEGER REFERENCES bookings(id),
  kind TEXT NOT NULL CHECK (kind IN ('payment','deposit','refund')),
  method TEXT NOT NULL CHECK (method IN ('cash','bank','payid','card','stripe','apple_pay','google_pay','link','other')),
  amount_cents INTEGER NOT NULL,
  reference TEXT NOT NULL DEFAULT '',
  received_on TEXT NOT NULL,
  receipt_number TEXT NOT NULL DEFAULT '',
  recorded_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  voided_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_payments_invoice ON payments(invoice_id, voided_at);
CREATE INDEX IF NOT EXISTS idx_payments_booking ON payments(booking_id, voided_at);
CREATE TABLE IF NOT EXISTS refunds (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  number TEXT NOT NULL DEFAULT '',
  invoice_id INTEGER NOT NULL REFERENCES invoices(id),
  family_id INTEGER REFERENCES users(id),
  payment_id INTEGER REFERENCES payments(id),
  status TEXT NOT NULL CHECK (status IN ('requested','approved','refunded','declined')),
  kind TEXT NOT NULL DEFAULT 'refund' CHECK (kind IN ('refund','return')),
  reason TEXT NOT NULL,
  method TEXT NOT NULL DEFAULT '',
  amount_cents INTEGER NOT NULL,
  tax_cents INTEGER NOT NULL DEFAULT 0,
  lines_json TEXT NOT NULL DEFAULT '[]',
  notes TEXT NOT NULL DEFAULT '',
  client_note TEXT NOT NULL DEFAULT '',
  items_returned TEXT NOT NULL DEFAULT '',
  item_condition TEXT NOT NULL DEFAULT '',
  restock INTEGER NOT NULL DEFAULT 0,
  pack_id INTEGER REFERENCES credit_packs(id),
  pack_sessions INTEGER NOT NULL DEFAULT 0,
  requested_by INTEGER REFERENCES users(id),
  decided_by INTEGER REFERENCES users(id),
  decided_at TEXT,
  issue_date TEXT NOT NULL DEFAULT '',
  refunded_at TEXT,
  provider_id TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_refunds_invoice ON refunds(invoice_id, status);
CREATE TABLE IF NOT EXISTS calendar_feeds (
  user_id INTEGER PRIMARY KEY REFERENCES users(id),
  token_hash TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_identities (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  provider TEXT NOT NULL CHECK (provider IN ('google','apple')),
  subject TEXT NOT NULL,
  email TEXT NOT NULL DEFAULT '',
  email_verified INTEGER NOT NULL DEFAULT 0,
  private_relay INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  last_used_at TEXT,
  UNIQUE (provider, subject)
);
CREATE INDEX IF NOT EXISTS idx_auth_identities_user ON auth_identities(user_id);
CREATE TABLE IF NOT EXISTS oauth_states (
  state_hash TEXT PRIMARY KEY,
  provider TEXT NOT NULL,
  nonce TEXT NOT NULL,
  code_verifier TEXT NOT NULL DEFAULT '',
  intent TEXT NOT NULL CHECK (intent IN ('signin','link')),
  user_id INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS email_tokens (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  purpose TEXT NOT NULL CHECK (purpose IN ('signup','link','claim','mfa_email')),
  token_hash TEXT NOT NULL UNIQUE,
  user_id INTEGER REFERENCES users(id),
  email TEXT NOT NULL,
  payload TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  used_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_email_tokens_email ON email_tokens(email, purpose, created_at);
CREATE TABLE IF NOT EXISTS mfa_recovery_codes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  code_hash TEXT NOT NULL,
  created_at TEXT NOT NULL,
  used_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_mfa_recovery_user ON mfa_recovery_codes(user_id, used_at);
CREATE TABLE IF NOT EXISTS webauthn_credentials (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  credential_id TEXT NOT NULL UNIQUE,
  public_key TEXT NOT NULL,
  sign_count INTEGER NOT NULL DEFAULT 0,
  transports TEXT NOT NULL DEFAULT '',
  name TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  last_used_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_webauthn_user ON webauthn_credentials(user_id);
CREATE TABLE IF NOT EXISTS trusted_devices (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  token_hash TEXT NOT NULL UNIQUE,
  label TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_trusted_devices_user ON trusted_devices(user_id);
"""

# Columns added after the first release. New installs get them from ALTER too,
# so one code path covers fresh databases and upgrades.
ADDED_COLUMNS = (
    ("invoices", "number", "TEXT NOT NULL DEFAULT ''"),
    ("invoices", "kind", "TEXT NOT NULL DEFAULT 'invoice'"),
    ("invoices", "booking_id", "INTEGER"),
    ("invoices", "issue_date", "TEXT NOT NULL DEFAULT ''"),
    ("invoices", "due_date", "TEXT NOT NULL DEFAULT ''"),
    ("invoices", "subtotal_cents", "INTEGER NOT NULL DEFAULT 0"),
    ("invoices", "tax_cents", "INTEGER NOT NULL DEFAULT 0"),
    ("invoices", "prices_include_tax", "INTEGER NOT NULL DEFAULT 1"),
    ("invoices", "tax_rate_bp", "INTEGER NOT NULL DEFAULT 0"),
    ("invoices", "seller_json", "TEXT NOT NULL DEFAULT ''"),
    ("invoices", "notes", "TEXT NOT NULL DEFAULT ''"),
    ("invoices", "voided_at", "TEXT"),
    ("invoices", "last_chased_at", "TEXT"),
    ("invoices", "provider_contact_id", "TEXT"),
    ("bookings", "review_requested_at", "TEXT"),
    ("bookings", "rescheduled_from", "INTEGER"),
    # Sign-in methods and mandatory two-factor.
    ("users", "email_verified", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "avatar_url", "TEXT NOT NULL DEFAULT ''"),
    ("users", "profile_claims", "TEXT NOT NULL DEFAULT ''"),
    ("users", "details_confirmed", "INTEGER NOT NULL DEFAULT 1"),
    ("users", "mfa_pending_secret", "TEXT"),
    ("sessions", "mfa_verified", "INTEGER NOT NULL DEFAULT 0"),
    ("sessions", "auth_method", "TEXT NOT NULL DEFAULT ''"),
    ("sessions", "mfa_challenge", "TEXT NOT NULL DEFAULT ''"),
    ("sessions", "user_agent", "TEXT NOT NULL DEFAULT ''"),
    ("sessions", "ip_address", "TEXT NOT NULL DEFAULT ''"),
    ("time_entries", "clock_in_location", "TEXT NOT NULL DEFAULT ''"),
    ("time_entries", "clock_out_location", "TEXT NOT NULL DEFAULT ''"),
    ("time_entries", "duration_minutes", "INTEGER NOT NULL DEFAULT 0"),
    ("time_entries", "hourly_rate_cents", "INTEGER NOT NULL DEFAULT 0"),
    ("time_entries", "gross_pay_cents", "INTEGER NOT NULL DEFAULT 0"),
)


class Conflict(Exception):
    pass


class Result:
    def __init__(self, rows: list[dict], lastrowid: int | None = None):
        self._rows = rows
        self.lastrowid = lastrowid

    def fetchone(self):
        return self._rows.pop(0) if self._rows else None

    def fetchall(self):
        rows = self._rows
        self._rows = []
        return rows


class SqliteConn:
    def __init__(self, raw: sqlite3.Connection):
        self.raw = raw
        self.backend = "sqlite"

    def execute(self, sql: str, params: tuple = ()):
        try:
            cursor = self.raw.execute(sql, params)
        except sqlite3.IntegrityError as exc:
            raise Conflict(str(exc)) from exc
        rows = [dict(row) for row in cursor.fetchall()] if cursor.description else []
        return Result(rows, cursor.lastrowid)

    def executescript(self, sql: str) -> None:
        self.raw.executescript(sql)

    def columns(self, table: str) -> set[str]:
        return {row[1] for row in self.raw.execute(f"PRAGMA table_info({table})").fetchall()}

    def tables(self) -> list[str]:
        rows = self.raw.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        return [row[0] for row in rows]


class PostgresConn:
    def __init__(self, raw):
        self.raw = raw
        self.backend = "postgresql"

    def execute(self, sql: str, params: tuple = ()):
        import psycopg
        statement = sql.replace("?", "%s")
        upper = statement.lstrip().upper()
        insert = re.match(r"INSERT INTO\s+(\w+)", statement, re.I)
        returning = bool(insert) and "RETURNING" not in upper
        if returning:
            has_id = self.raw.execute(
                "SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() AND table_name=%s AND column_name='id'",
                (insert.group(1),),
            ).fetchone()
            if has_id:
                statement += " RETURNING id"
            else:
                returning = False
        try:
            cursor = self.raw.execute(statement, params or None)
        except psycopg.IntegrityError as exc:
            raise Conflict(str(exc).split("\n")[0]) from exc
        rows = []
        if cursor.description:
            columns = [item.name for item in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        last = rows[0].get("id") if returning and rows else None
        return Result([] if returning else rows, last)

    def columns(self, table: str) -> set[str]:
        rows = self.raw.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema=current_schema() AND table_name=%s",
            (table,),
        ).fetchall()
        return {row[0] for row in rows}

    def tables(self) -> list[str]:
        rows = self.raw.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema=current_schema() ORDER BY table_name"
        ).fetchall()
        return [row[0] for row in rows]

    def executescript(self, sql: str) -> None:
        adapted = sql.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY")
        adapted = re.sub(r"\b((?:\w+_id)|created_by|approved_by|recorded_by) INTEGER", r"\1 BIGINT", adapted)
        for statement in adapted.split(";"):
            if statement.strip():
                self.execute(statement)


class Database:
    def __init__(self, settings):
        self.settings = settings
        self.backend = "postgresql" if settings.database_url.startswith(("postgres://", "postgresql://")) else "sqlite"

    def connect(self):
        if self.backend == "postgresql":
            import psycopg
            from psycopg.rows import tuple_row
            raw = psycopg.connect(self.settings.database_url, row_factory=tuple_row)
            return PostgresConn(raw)
        self.settings.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        raw = sqlite3.connect(self.settings.sqlite_path, timeout=15)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA foreign_keys=ON")
        return SqliteConn(raw)

    @contextmanager
    def session(self) -> Iterator:
        conn = self.connect()
        try:
            yield conn
            conn.raw.commit()
        except Exception:
            conn.raw.rollback()
            raise
        finally:
            conn.raw.close()

    def init(self) -> None:
        from .security import now_iso
        with self.session() as conn:
            conn.executescript(SCHEMA)
            for table, column, ddl in ADDED_COLUMNS:
                if column not in conn.columns(table):
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uniq_invoice_number ON invoices(number) WHERE number<>''")
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uniq_credit_number ON refunds(number) WHERE number<>''")
            if self.backend == "sqlite":
                prow = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='payments'").fetchone()
                if prow and prow["sql"] and "'payid'" not in prow["sql"]:
                    conn.executescript(
                        "PRAGMA foreign_keys=OFF;"
                        "ALTER TABLE payments RENAME TO payments_old;"
                        "CREATE TABLE payments ("
                        "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
                        "  invoice_id INTEGER REFERENCES invoices(id),"
                        "  family_id INTEGER REFERENCES users(id),"
                        "  booking_id INTEGER REFERENCES bookings(id),"
                        "  kind TEXT NOT NULL CHECK (kind IN ('payment','deposit','refund')),"
                        "  method TEXT NOT NULL CHECK (method IN ('cash','bank','payid','card','stripe','apple_pay','google_pay','link','other')),"
                        "  amount_cents INTEGER NOT NULL,"
                        "  reference TEXT NOT NULL DEFAULT '',"
                        "  received_on TEXT NOT NULL,"
                        "  receipt_number TEXT NOT NULL DEFAULT '',"
                        "  recorded_by INTEGER REFERENCES users(id),"
                        "  created_at TEXT NOT NULL,"
                        "  voided_at TEXT"
                        ");"
                        "INSERT INTO payments SELECT * FROM payments_old;"
                        "DROP TABLE payments_old;"
                        "CREATE INDEX IF NOT EXISTS idx_payments_invoice ON payments(invoice_id, voided_at);"
                        "PRAGMA foreign_keys=ON;"
                    )
            for version in (1, 2, 3, 4, 5):
                if not conn.execute("SELECT version FROM schema_migrations WHERE version=?", (version,)).fetchone():
                    conn.execute("INSERT INTO schema_migrations(version, applied_at) VALUES(?, ?)", (version, now_iso()))


def audit(conn, user_id: int | None, action: str, entity_type: str, entity_id=None, detail: str = "") -> None:
    from .security import now_iso
    conn.execute(
        "INSERT INTO audit_log(user_id,action,entity_type,entity_id,detail,created_at) VALUES(?,?,?,?,?,?)",
        (user_id, action, entity_type, None if entity_id is None else str(entity_id), detail[:500], now_iso()),
    )
