#!/usr/bin/env bash
# Backup Integrity & Restore Verification Script for ServiceDesk Kit
# Usage: ./scripts/verify-backup.sh /path/to/portal-SNAPSHOT.db.gz
set -euo pipefail

BACKUP_FILE="${1:-}"
if [ -z "$BACKUP_FILE" ] || [ ! -f "$BACKUP_FILE" ]; then
  echo "Usage: $0 /path/to/portal-SNAPSHOT.db.gz" >&2
  exit 1
fi

TMP_DIR=$(mktemp -d)
trap 'rm -rf "$TMP_DIR"' EXIT
RESTORE_COPY="$TMP_DIR/restore-test.db"
case "$BACKUP_FILE" in
  *.db.gz) gzip -dc < "$BACKUP_FILE" > "$RESTORE_COPY" ;;
  *.sql.gz) echo "PostgreSQL dumps need a disposable PostgreSQL restore." >&2; exit 1 ;;
  *) cp -- "$BACKUP_FILE" "$RESTORE_COPY" ;;
esac

SIZE_BYTES=$(wc -c < "$BACKUP_FILE" | tr -d ' ')
echo "Verifying backup: $BACKUP_FILE (${SIZE_BYTES} bytes)"

python3 - "$RESTORE_COPY" <<'PY'
import sqlite3, sys

db_path = sys.argv[1]
conn = sqlite3.connect(db_path)
try:
    res = conn.execute("PRAGMA integrity_check").fetchone()[0]
    if res != "ok":
        print(f"FAIL: SQLite integrity_check returned: {res}", file=sys.stderr)
        sys.exit(1)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    required = {"users", "invoices", "payments", "journal_entries", "audit_log"}
    missing = required - tables
    if missing:
        print(f"FAIL: Missing core tables in backup: {sorted(missing)}", file=sys.stderr)
        sys.exit(1)
    u_cnt = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    i_cnt = conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0]
    j_cnt = conn.execute("SELECT COUNT(*) FROM journal_entries").fetchone()[0]
    print(f"OK: integrity_check=ok | users={u_cnt} invoices={i_cnt} journals={j_cnt}")
finally:
    conn.close()
PY
