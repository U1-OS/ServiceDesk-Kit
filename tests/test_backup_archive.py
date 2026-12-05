import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import backup


def test_verify_published_archive_and_preserve_it_on_failure(tmp_path):
    db = tmp_path / "portal.db"
    with closing(sqlite3.connect(db)) as conn:
        for table in ("users", "invoices", "payments", "journal_entries", "audit_log"):
            conn.execute(f"CREATE TABLE {table}(id INTEGER PRIMARY KEY)")
    settings = SimpleNamespace(sqlite_path=db, database_url="")
    archive = backup.run(settings)
    verify = Path(__file__).resolve().parents[1] / "scripts/verify-backup.sh"
    assert subprocess.run([verify, archive]).returncode == 0
    db.unlink()
    with pytest.raises(sqlite3.OperationalError):
        backup.run(settings)
    assert [row["name"] for row in backup.list_backups(settings)] == [archive.name]
    assert not db.exists()
    archive.write_bytes(archive.read_bytes()[:-8])
    assert subprocess.run([verify, archive]).returncode != 0
