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
CREATE TABLE IF NOT EXISTS safety_reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  report_number TEXT NOT NULL UNIQUE,
  kind TEXT NOT NULL CHECK (kind IN ('incident','first_aid')),
  occurred_on TEXT NOT NULL,
  occurred_time TEXT NOT NULL DEFAULT '',
  location TEXT NOT NULL DEFAULT '',
  severity TEXT NOT NULL DEFAULT 'low' CHECK (severity IN ('low','medium','high','critical')),
  person_name TEXT NOT NULL DEFAULT '',
  person_role TEXT NOT NULL DEFAULT 'client',
  person_contact TEXT NOT NULL DEFAULT '',
  emergency_contact TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL DEFAULT '',
  body_part TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  action_taken TEXT NOT NULL DEFAULT '',
  supplies_used TEXT NOT NULL DEFAULT '',
  first_aider TEXT NOT NULL DEFAULT '',
  witnesses TEXT NOT NULL DEFAULT '',
  outcome TEXT NOT NULL DEFAULT 'resolved',
  notified_party TEXT NOT NULL DEFAULT '',
  preventive_action TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','reviewed','closed')),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_safety_reports_date ON safety_reports(occurred_on DESC, id DESC);
CREATE TABLE IF NOT EXISTS catalog_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  sku TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  unit_cents INTEGER NOT NULL CHECK (unit_cents >= 0),
  taxable INTEGER NOT NULL DEFAULT 1,
  active INTEGER NOT NULL DEFAULT 1,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_catalog_active ON catalog_items(active, name);
CREATE TABLE IF NOT EXISTS staff_profiles (
  user_id INTEGER PRIMARY KEY REFERENCES users(id),
  employee_code TEXT NOT NULL UNIQUE,
  date_of_birth TEXT NOT NULL DEFAULT '',
  phone TEXT NOT NULL DEFAULT '',
  job_title TEXT NOT NULL DEFAULT '',
  emergency_contact TEXT NOT NULL DEFAULT '',
  hourly_rate_cents INTEGER NOT NULL DEFAULT 0,
  start_date TEXT NOT NULL DEFAULT '',
  resume_key TEXT NOT NULL DEFAULT '',
  resume_name TEXT NOT NULL DEFAULT '',
  resume_mime TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS staff_leave (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  staff_id INTEGER NOT NULL REFERENCES users(id),
  leave_type TEXT NOT NULL CHECK (leave_type IN ('annual','sick','personal','unpaid')),
  start_date TEXT NOT NULL,
  end_date TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','declined')),
  reviewed_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_staff_leave_dates ON staff_leave(start_date, end_date, staff_id);
CREATE TABLE IF NOT EXISTS owner_bank_accounts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  account_label TEXT NOT NULL DEFAULT 'Main Business Account',
  bank_name TEXT NOT NULL DEFAULT '',
  account_holder TEXT NOT NULL DEFAULT '',
  routing_code TEXT NOT NULL DEFAULT '',
  account_number TEXT NOT NULL DEFAULT '',
  iban_or_swift TEXT NOT NULL DEFAULT '',
  opening_balance_cents INTEGER NOT NULL DEFAULT 0,
  updated_by INTEGER REFERENCES users(id),
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS owner_payouts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  occurred_on TEXT NOT NULL,
  payout_type TEXT NOT NULL CHECK (payout_type IN ('staff_pay','invoice_pay','refund','supplier_bill')),
  recipient_name TEXT NOT NULL,
  recipient_user_id INTEGER REFERENCES users(id),
  invoice_id INTEGER REFERENCES invoices(id),
  amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
  from_account TEXT NOT NULL DEFAULT 'Main Business Account',
  method TEXT NOT NULL DEFAULT 'bank',
  reference TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '',
  synced_to_ledger INTEGER NOT NULL DEFAULT 0,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  voided_at TEXT,
  voided_by INTEGER REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_owner_payouts_date ON owner_payouts(occurred_on DESC, id DESC);
CREATE TABLE IF NOT EXISTS chart_of_accounts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  acct_type TEXT NOT NULL CHECK (acct_type IN ('asset','liability','equity','revenue','expense')),
  tax_default TEXT NOT NULL DEFAULT 'GST',
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS supplier_bills (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  supplier_name TEXT NOT NULL,
  bill_number TEXT NOT NULL DEFAULT '',
  account_code TEXT NOT NULL DEFAULT '6900',
  issue_date TEXT NOT NULL,
  due_date TEXT NOT NULL,
  amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
  tax_cents INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'unpaid' CHECK (status IN ('unpaid','paid','void')),
  paid_on TEXT,
  payout_id INTEGER REFERENCES owner_payouts(id),
  note TEXT NOT NULL DEFAULT '',
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_supplier_bills_due ON supplier_bills(status, due_date);
CREATE TABLE IF NOT EXISTS recurring_invoices (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  family_id INTEGER NOT NULL REFERENCES users(id),
  description TEXT NOT NULL,
  amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
  cadence TEXT NOT NULL CHECK (cadence IN ('weekly','fortnightly','monthly','quarterly')),
  next_run_date TEXT NOT NULL,
  auto_issue INTEGER NOT NULL DEFAULT 1,
  active INTEGER NOT NULL DEFAULT 1,
  last_run_at TEXT,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_recurring_inv_next ON recurring_invoices(active, next_run_date);
CREATE TABLE IF NOT EXISTS journal_entries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  entry_date TEXT NOT NULL,
  reference TEXT NOT NULL DEFAULT '',
  memo TEXT NOT NULL,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS journal_lines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  entry_id INTEGER NOT NULL REFERENCES journal_entries(id) ON DELETE CASCADE,
  account_code TEXT NOT NULL,
  debit_cents INTEGER NOT NULL DEFAULT 0 CHECK (debit_cents >= 0),
  credit_cents INTEGER NOT NULL DEFAULT 0 CHECK (credit_cents >= 0),
  description TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS inventory_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sku TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  cost_cents INTEGER NOT NULL DEFAULT 0 CHECK (cost_cents >= 0),
  sell_cents INTEGER NOT NULL DEFAULT 0 CHECK (sell_cents >= 0),
  qty_on_hand INTEGER NOT NULL DEFAULT 0,
  reorder_level INTEGER NOT NULL DEFAULT 5,
  supplier_name TEXT NOT NULL DEFAULT '',
  active INTEGER NOT NULL DEFAULT 1,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS business_projects (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  client_name TEXT NOT NULL DEFAULT '',
  budget_cents INTEGER NOT NULL DEFAULT 0,
  revenue_cents INTEGER NOT NULL DEFAULT 0,
  cost_cents INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','completed','archived')),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bank_rules (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  match_text TEXT NOT NULL,
  account_code TEXT NOT NULL DEFAULT '6900',
  category TEXT NOT NULL DEFAULT 'general',
  tax_default TEXT NOT NULL DEFAULT 'Taxable',
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS business_quotes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  quote_number TEXT NOT NULL UNIQUE,
  family_id INTEGER NOT NULL REFERENCES users(id),
  title TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
  valid_until TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'sent' CHECK (status IN ('draft','sent','accepted','converted','declined')),
  invoice_id INTEGER REFERENCES invoices(id),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS business_entities (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  tax_number TEXT NOT NULL DEFAULT '',
  location TEXT NOT NULL DEFAULT '',
  currency TEXT NOT NULL DEFAULT 'AUD',
  is_default INTEGER NOT NULL DEFAULT 0,
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fixed_assets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  asset_code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT 'Equipment',
  purchase_date TEXT NOT NULL,
  cost_cents INTEGER NOT NULL CHECK (cost_cents > 0),
  salvage_cents INTEGER NOT NULL DEFAULT 0 CHECK (salvage_cents >= 0),
  useful_life_months INTEGER NOT NULL DEFAULT 36 CHECK (useful_life_months > 0),
  accumulated_depreciation_cents INTEGER NOT NULL DEFAULT 0 CHECK (accumulated_depreciation_cents >= 0),
  last_depreciated_on TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','disposed','fully_depreciated')),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS purchase_orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  po_number TEXT NOT NULL UNIQUE,
  supplier TEXT NOT NULL,
  issue_date TEXT NOT NULL,
  expected_date TEXT NOT NULL DEFAULT '',
  amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
  notes TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'sent' CHECK (status IN ('draft','sent','received','billed','cancelled')),
  bill_id INTEGER REFERENCES supplier_bills(id),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS automation_rules (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rule_key TEXT NOT NULL UNIQUE,
  title TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  trigger_type TEXT NOT NULL DEFAULT 'schedule',
  action_type TEXT NOT NULL DEFAULT 'notify',
  enabled INTEGER NOT NULL DEFAULT 1,
  last_run_at TEXT NOT NULL DEFAULT '',
  run_count INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS accountant_access (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  accountant_name TEXT NOT NULL,
  firm_name TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL,
  token_hash TEXT NOT NULL UNIQUE,
  token_prefix TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','revoked')),
  expires_at TEXT NOT NULL,
  last_accessed_at TEXT NOT NULL DEFAULT '',
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS loyalty_ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  family_id INTEGER NOT NULL REFERENCES users(id),
  points_delta INTEGER NOT NULL,
  reason TEXT NOT NULL DEFAULT '',
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS quote_signatures (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  quote_id INTEGER NOT NULL UNIQUE REFERENCES business_quotes(id) ON DELETE CASCADE,
  signer_name TEXT NOT NULL,
  signature_data TEXT NOT NULL,
  signed_at TEXT NOT NULL,
  created_by INTEGER REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS automation_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rule_id INTEGER NOT NULL REFERENCES automation_rules(id) ON DELETE CASCADE,
  rule_key TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'ok' CHECK (status IN ('ok','error')),
  summary TEXT NOT NULL DEFAULT '',
  duration_ms INTEGER NOT NULL DEFAULT 0,
  executed_by INTEGER REFERENCES users(id),
  executed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_books_expenses_spent ON expenses(spent_on, category);
CREATE INDEX IF NOT EXISTS idx_books_bills_status_due ON supplier_bills(status, due_date);
CREATE INDEX IF NOT EXISTS idx_books_bank_posted ON bank_lines(posted_on, match_kind);
CREATE INDEX IF NOT EXISTS idx_books_journals_date ON journal_entries(entry_date);
CREATE INDEX IF NOT EXISTS idx_books_loyalty_family ON loyalty_ledger(family_id, id);
CREATE INDEX IF NOT EXISTS idx_books_auto_runs_rule ON automation_runs(rule_id, id);
CREATE TABLE IF NOT EXISTS idempotency_keys (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  actor_id INTEGER NOT NULL REFERENCES users(id),
  idem_key TEXT NOT NULL,
  method TEXT NOT NULL,
  path TEXT NOT NULL,
  body_hash TEXT NOT NULL,
  status_code INTEGER NOT NULL,
  response_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (actor_id, idem_key, method, path)
);
CREATE TABLE IF NOT EXISTS recon_exceptions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  exception_key TEXT NOT NULL UNIQUE,
  kind TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','in_review','resolved','dismissed')),
  owner_id INTEGER REFERENCES users(id),
  resolution_note TEXT NOT NULL DEFAULT '',
  evidence_json TEXT NOT NULL DEFAULT '{}',
  resolved_by INTEGER REFERENCES users(id),
  resolved_at TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_recon_exceptions_status ON recon_exceptions(status, kind);
CREATE TABLE IF NOT EXISTS copilot_actions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  action_type TEXT NOT NULL,
  summary TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  preview_json TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed','approved','rejected','rolled_back')),
  proposed_by INTEGER REFERENCES users(id),
  approved_by INTEGER REFERENCES users(id),
  approved_at TEXT NOT NULL DEFAULT '',
  rolled_back_by INTEGER REFERENCES users(id),
  rolled_back_at TEXT NOT NULL DEFAULT '',
  result_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_copilot_actions_status ON copilot_actions(status, id DESC);
CREATE TABLE IF NOT EXISTS recurring_bills (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  supplier_name TEXT NOT NULL,
  account_code TEXT NOT NULL DEFAULT '6900',
  amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
  tax_cents INTEGER NOT NULL DEFAULT 0,
  cadence TEXT NOT NULL CHECK (cadence IN ('weekly','fortnightly','monthly','quarterly')),
  next_run_date TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  active INTEGER NOT NULL DEFAULT 1,
  last_run_at TEXT NOT NULL DEFAULT '',
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_recurring_bills_next ON recurring_bills(active, next_run_date);
CREATE TABLE IF NOT EXISTS staff_rate_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  staff_id INTEGER NOT NULL REFERENCES users(id),
  effective_from TEXT NOT NULL,
  hourly_rate_cents INTEGER NOT NULL DEFAULT 0 CHECK (hourly_rate_cents >= 0),
  super_rate_pct REAL NOT NULL DEFAULT 11.5,
  note TEXT NOT NULL DEFAULT '',
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_staff_rate_history_lookup ON staff_rate_history(staff_id, effective_from DESC, id DESC);
CREATE TABLE IF NOT EXISTS opening_balance_batches (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  as_of_date TEXT NOT NULL,
  journal_id INTEGER REFERENCES journal_entries(id),
  lines_json TEXT NOT NULL,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
"""


def _add_column(conn, table: str, column: str, sqlite_ddl: str, pg_ddl: str | None = None) -> None:
    if column in conn.columns(table):
        return
    ddl = pg_ddl if (pg_ddl and conn.backend == "postgresql") else sqlite_ddl
    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def ensure(database) -> None:
    with database.session() as conn:
        conn.executescript(SCHEMA)
        _add_column(conn, "supplier_bills", "approval_status", "TEXT NOT NULL DEFAULT 'approved'")
        _add_column(conn, "supplier_bills", "approved_by", "INTEGER", "BIGINT")
        _add_column(conn, "supplier_bills", "approved_at", "TEXT NOT NULL DEFAULT ''")
        _add_column(conn, "journal_entries", "reverses_entry_id", "INTEGER", "BIGINT")
        _add_column(conn, "journal_entries", "reversed_by_entry_id", "INTEGER", "BIGINT")
        _add_column(conn, "invoices", "currency", "TEXT NOT NULL DEFAULT ''")
        _add_column(conn, "invoices", "fx_rate_e6", "INTEGER NOT NULL DEFAULT 1000000")
