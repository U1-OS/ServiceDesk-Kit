"""Tables for the customer-demand features. Created next to the core schema, on both SQLite and PostgreSQL."""
from __future__ import annotations

SCHEMA = """
CREATE TABLE IF NOT EXISTS invoice_bookings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  invoice_id INTEGER NOT NULL REFERENCES invoices(id),
  booking_id INTEGER NOT NULL REFERENCES bookings(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_invoice_bookings_booking ON invoice_bookings(booking_id);
CREATE TABLE IF NOT EXISTS billing_plans (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  family_id INTEGER NOT NULL REFERENCES users(id),
  name TEXT NOT NULL,
  amount_cents INTEGER NOT NULL,
  taxable INTEGER NOT NULL DEFAULT 1,
  cadence TEXT NOT NULL CHECK (cadence IN ('week','month')),
  every_n INTEGER NOT NULL DEFAULT 1,
  next_bill_on TEXT NOT NULL,
  ends_on TEXT NOT NULL DEFAULT '',
  sessions_per_cycle INTEGER NOT NULL DEFAULT 0,
  auto_send INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL CHECK (status IN ('active','paused','ended')),
  last_invoice_id INTEGER,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_billing_plans_due ON billing_plans(status, next_bill_on);
CREATE TABLE IF NOT EXISTS booking_series (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  participant_id INTEGER NOT NULL REFERENCES participants(id),
  family_id INTEGER NOT NULL REFERENCES users(id),
  class_id INTEGER NOT NULL REFERENCES classes(id),
  every_weeks INTEGER NOT NULL DEFAULT 1,
  start_date TEXT NOT NULL,
  end_date TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL CHECK (status IN ('active','ended')),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS series_occurrences (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  series_id INTEGER NOT NULL REFERENCES booking_series(id),
  occurrence_date TEXT NOT NULL,
  booking_id INTEGER REFERENCES bookings(id),
  outcome TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (series_id, occurrence_date)
);
CREATE TABLE IF NOT EXISTS signatures (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  doc_type TEXT NOT NULL CHECK (doc_type IN ('waiver','quote')),
  doc_id INTEGER NOT NULL,
  family_id INTEGER NOT NULL REFERENCES users(id),
  signer_name TEXT NOT NULL,
  method TEXT NOT NULL CHECK (method IN ('typed','drawn')),
  image_data TEXT NOT NULL DEFAULT '',
  document_text TEXT NOT NULL,
  document_hash TEXT NOT NULL,
  ip_address TEXT NOT NULL DEFAULT '',
  user_agent TEXT NOT NULL DEFAULT '',
  signed_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uniq_signature_doc ON signatures(doc_type, doc_id, family_id);
CREATE TABLE IF NOT EXISTS quotes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  family_id INTEGER NOT NULL REFERENCES users(id),
  number TEXT NOT NULL,
  title TEXT NOT NULL,
  notes TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL CHECK (status IN ('draft','sent','accepted','declined','converted')),
  valid_until TEXT NOT NULL DEFAULT '',
  amount_cents INTEGER NOT NULL DEFAULT 0,
  tax_cents INTEGER NOT NULL DEFAULT 0,
  invoice_id INTEGER REFERENCES invoices(id),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  sent_at TEXT,
  decided_at TEXT
);
CREATE TABLE IF NOT EXISTS quote_lines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  quote_id INTEGER NOT NULL REFERENCES quotes(id),
  description TEXT NOT NULL,
  quantity_x100 INTEGER NOT NULL DEFAULT 100,
  unit_cents INTEGER NOT NULL,
  line_cents INTEGER NOT NULL,
  taxable INTEGER NOT NULL DEFAULT 1,
  optional INTEGER NOT NULL DEFAULT 0,
  selected INTEGER NOT NULL DEFAULT 1,
  sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_quote_lines_quote ON quote_lines(quote_id, sort_order);
CREATE TABLE IF NOT EXISTS vouchers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  kind TEXT NOT NULL CHECK (kind IN ('gift','promo')),
  label TEXT NOT NULL DEFAULT '',
  initial_cents INTEGER NOT NULL DEFAULT 0,
  balance_cents INTEGER NOT NULL DEFAULT 0,
  percent_off INTEGER NOT NULL DEFAULT 0,
  amount_off_cents INTEGER NOT NULL DEFAULT 0,
  max_uses INTEGER NOT NULL DEFAULT 0,
  uses INTEGER NOT NULL DEFAULT 0,
  expires_on TEXT NOT NULL DEFAULT '',
  family_id INTEGER REFERENCES users(id),
  recipient_name TEXT NOT NULL DEFAULT '',
  recipient_email TEXT NOT NULL DEFAULT '',
  message TEXT NOT NULL DEFAULT '',
  sale_invoice_id INTEGER REFERENCES invoices(id),
  active INTEGER NOT NULL DEFAULT 1,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS voucher_redemptions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  voucher_id INTEGER NOT NULL REFERENCES vouchers(id),
  invoice_id INTEGER REFERENCES invoices(id),
  payment_id INTEGER REFERENCES payments(id),
  booking_id INTEGER REFERENCES bookings(id),
  amount_cents INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS booking_promos (
  booking_id INTEGER PRIMARY KEY REFERENCES bookings(id),
  voucher_id INTEGER NOT NULL REFERENCES vouchers(id),
  applied_invoice_id INTEGER REFERENCES invoices(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stripe_checkouts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL UNIQUE,
  purpose TEXT NOT NULL CHECK (purpose IN ('invoice','voucher','deposit')),
  invoice_id INTEGER REFERENCES invoices(id),
  booking_id INTEGER REFERENCES bookings(id),
  amount_cents INTEGER NOT NULL,
  currency TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('open','paid','expired')),
  details TEXT NOT NULL DEFAULT '',
  result_id INTEGER,
  created_at TEXT NOT NULL,
  completed_at TEXT
);
"""


def _upgrade_stripe_checkouts(conn) -> None:
    cols = conn.columns("stripe_checkouts")
    if conn.backend == "postgresql":
        if "booking_id" not in cols:
            conn.execute("ALTER TABLE stripe_checkouts ADD COLUMN booking_id BIGINT REFERENCES bookings(id)")
        constraints = conn.execute(
            """SELECT conname, pg_get_constraintdef(oid) AS def
               FROM pg_constraint
               WHERE conrelid = 'stripe_checkouts'::regclass AND contype = 'c'"""
        ).fetchall()
        for row in constraints:
            definition = str(row.get("def") or "")
            if "purpose" in definition and "'deposit'" not in definition:
                conn.execute(f'ALTER TABLE stripe_checkouts DROP CONSTRAINT "{row["conname"]}"')
                conn.execute("ALTER TABLE stripe_checkouts ADD CONSTRAINT stripe_checkouts_purpose_check CHECK (purpose IN ('invoice','voucher','deposit'))")
    else:
        row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='stripe_checkouts'").fetchone()
        ddl = str((row or {}).get("sql") or "")
        if ddl and ("'deposit'" not in ddl or "booking_id" not in cols):
            has_booking = "booking_id" in cols
            booking_expr = "booking_id" if has_booking else "NULL"
            conn.execute("ALTER TABLE stripe_checkouts RENAME TO stripe_checkouts_old")
            conn.execute(
                """CREATE TABLE stripe_checkouts (
                     id INTEGER PRIMARY KEY AUTOINCREMENT,
                     session_id TEXT NOT NULL UNIQUE,
                     purpose TEXT NOT NULL CHECK (purpose IN ('invoice','voucher','deposit')),
                     invoice_id INTEGER REFERENCES invoices(id),
                     booking_id INTEGER REFERENCES bookings(id),
                     amount_cents INTEGER NOT NULL,
                     currency TEXT NOT NULL,
                     status TEXT NOT NULL CHECK (status IN ('open','paid','expired')),
                     details TEXT NOT NULL DEFAULT '',
                     result_id INTEGER,
                     created_at TEXT NOT NULL,
                     completed_at TEXT
                   )"""
            )
            conn.execute(
                f"""INSERT INTO stripe_checkouts(id,session_id,purpose,invoice_id,booking_id,amount_cents,currency,status,details,result_id,created_at,completed_at)
                    SELECT id,session_id,purpose,invoice_id,{booking_expr},amount_cents,currency,status,details,result_id,created_at,completed_at
                    FROM stripe_checkouts_old"""
            )
            conn.execute("DROP TABLE stripe_checkouts_old")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_stripe_checkouts_booking ON stripe_checkouts(booking_id)")


def ensure(database) -> None:
    with database.session() as conn:
        conn.executescript(SCHEMA)
        _upgrade_stripe_checkouts(conn)
