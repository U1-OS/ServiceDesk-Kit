"""Automatic backups. `python -m app.backup` writes one compressed, consistent copy and keeps the newest N.

SQLite uses the online backup API, so it is safe while the portal is running. Postgres uses pg_dump when it is
installed (the production compose file runs it from the Postgres image). Restore with
`python -m app.backup restore <file> --yes` while the portal is stopped.

Care notes and intake answers are encrypted with KIT_DATA_KEY. A backup without that key cannot be read, so keep
the key somewhere safe and separate (a password manager), never next to the backups.
"""
from __future__ import annotations

import gzip
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

PREFIX = "portal-"


def backup_dir(settings) -> Path:
    return Path(os.environ.get("KIT_BACKUP_DIR") or (settings.sqlite_path.parent / "backups"))


def keep_count() -> int:
    try:
        return max(1, int(os.environ.get("KIT_BACKUP_KEEP", "14")))
    except ValueError:
        return 14


def list_backups(settings) -> list[dict]:
    folder = backup_dir(settings)
    if not folder.is_dir():
        return []
    rows = []
    for path in sorted(folder.glob(f"{PREFIX}*.gz"), reverse=True):
        stat = path.stat()
        rows.append({"name": path.name, "bytes": stat.st_size,
                     "created_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    return rows


def _prune(folder: Path, keep: int) -> list[str]:
    removed = []
    for path in sorted(folder.glob(f"{PREFIX}*.gz"), reverse=True)[keep:]:
        path.unlink(missing_ok=True)
        removed.append(path.name)
    return removed


def run(settings) -> Path:
    folder = backup_dir(settings)
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    suffix = ".sql.gz" if settings.database_url else ".db.gz"
    with tempfile.TemporaryDirectory(dir=folder) as work:
        staged = Path(work) / "snapshot.gz"
        with gzip.open(staged, "wb", compresslevel=6) as out:
            if settings.database_url:
                if not shutil.which("pg_dump"):
                    raise SystemExit("pg_dump is required for PostgreSQL backups.")
                # Stream the dump so backup size does not determine worker memory usage.
                with subprocess.Popen(["pg_dump", "--no-owner", "--no-privileges",
                                       "--dbname", settings.database_url], stdout=subprocess.PIPE) as dump:
                    shutil.copyfileobj(dump.stdout, out)
                    if dump.wait():
                        raise SystemExit("PostgreSQL backup failed.")
            else:
                snapshot = Path(work) / "snapshot.db"
                with closing(sqlite3.connect(settings.sqlite_path.resolve().as_uri() + "?mode=ro", uri=True)) as source:
                    with closing(sqlite3.connect(snapshot)) as dest:
                        source.backup(dest)
                with snapshot.open("rb") as raw:
                    shutil.copyfileobj(raw, out)
        target = folder / f"{PREFIX}{stamp}{suffix}"
        os.chmod(staged, 0o600)
        os.replace(staged, target)
    _prune(folder, keep_count())
    return target


def restore(settings, file: Path) -> None:
    if settings.database_url:
        raise SystemExit("For Postgres: gunzip -c FILE | psql \"$KIT_DATABASE_URL\" (into an empty database).")
    if not file.name.endswith(".db.gz"):
        raise SystemExit("Expected a portal-YYYYMMDD-HHMMSS.db.gz file.")
    current = settings.sqlite_path
    if current.exists():
        keep = current.with_name(current.name + f".before-restore-{datetime.now().strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(current, keep)
        print(f"Kept the current database as {keep}")
    handle, name = tempfile.mkstemp(prefix=".restore-", dir=current.parent)
    staged = Path(name)
    try:
        with os.fdopen(handle, "wb") as out, gzip.open(file, "rb") as src:
            shutil.copyfileobj(src, out)
            out.flush()
            os.fsync(out.fileno())
        with staged.open("rb") as raw:
            if raw.read(16) != b"SQLite format 3\x00":
                raise SystemExit("Backup does not contain a SQLite database.")
        conn = sqlite3.connect(staged.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise SystemExit("Backup failed its integrity check.")
        finally:
            conn.close()
        os.replace(staged, current)
    finally:
        staged.unlink(missing_ok=True)
    print(f"Restored {file.name}. Start the portal again.")


def main(argv: list[str]) -> None:
    from .config import load_settings

    settings = load_settings()
    if len(argv) >= 2 and argv[0] == "restore":
        if "--yes" not in argv:
            raise SystemExit("Stop the portal first, then re-run with --yes to replace the current database.")
        restore(settings, Path(argv[1]))
        return
    if argv and argv[0] == "list":
        for row in list_backups(settings):
            print(f"{row['created_at']}  {row['bytes']:>10}  {row['name']}")
        return
    path = run(settings)
    print(f"Backup written: {path}")


if __name__ == "__main__":
    main(sys.argv[1:])
