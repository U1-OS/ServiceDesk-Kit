"""Tables for expenses, bank statement lines and the payment-reminder log. SQLite and PostgreSQL."""
from __future__ import annotations

SCHEMA = """
CREATE TABLE IF NOT EXISTS expenses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  spent_on TEXT NOT NULL,
  supplier TEXT NOT NULL,
  category TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  amount_cents INTEGER NOT NULL,
  tax_cents INTEGER NOT NULL DEFAULT 0,
  method TEXT NOT NULL DEFAULT 'card',
  receipt_key TEXT NOT NULL DEFAULT '',
  receipt_mime TEXT NOT NULL DEFAULT '',
  bank_line_id INTEGER,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  voided_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_expenses_spent ON expenses(spent_on);
CREATE TABLE IF NOT EXISTS bank_imports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  filename TEXT NOT NULL DEFAULT '',
  added INTEGER NOT NULL DEFAULT 0,
  skipped INTEGER NOT NULL DEFAULT 0,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bank_lines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  import_id INTEGER NOT NULL REFERENCES bank_imports(id),
  posted_on TEXT NOT NULL,
  amount_cents INTEGER NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  reference TEXT NOT NULL DEFAULT '',
  fingerprint TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL CHECK (status IN ('open','matched','ignored')),
  match_kind TEXT NOT NULL DEFAULT '',
  match_id INTEGER,
  created_payment INTEGER NOT NULL DEFAULT 0,
  matched_by INTEGER REFERENCES users(id),
  matched_at TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_bank_lines_status ON bank_lines(status, posted_on);
CREATE TABLE IF NOT EXISTS invoice_reminders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  invoice_id INTEGER NOT NULL REFERENCES invoices(id),
  stage INTEGER NOT NULL,
  outcome TEXT NOT NULL,
  sent_at TEXT NOT NULL,
  UNIQUE (invoice_id, stage)
);
CREATE TABLE IF NOT EXISTS reminder_pauses (
  invoice_id INTEGER PRIMARY KEY REFERENCES invoices(id),
  paused_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS owner_transactions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  occurred_on TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('deposit','withdrawal','tax_reserve','transfer')),
  amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
  account_name TEXT NOT NULL DEFAULT 'Business Operating',
  method TEXT NOT NULL DEFAULT 'bank',
  reference TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '',
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  voided_at TEXT,
  voided_by INTEGER REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_owner_tx_date ON owner_transactions(occurred_on DESC, id DESC);
"""


def ensure(database) -> None:
    with database.session() as conn:
        conn.executescript(SCHEMA)
