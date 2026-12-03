import gzip
import sqlite3
from types import SimpleNamespace

from app.backup import restore


def test_restore_validates_before_replacing(tmp_path):
    live = tmp_path / "live.db"
    conn = sqlite3.connect(live)
    conn.execute("CREATE TABLE example(id INTEGER)")
    conn.close()
    original = live.read_bytes()
    settings = SimpleNamespace(sqlite_path=live, database_url="")
    archive = tmp_path / "copy.db.gz"
    archive.write_bytes(gzip.compress(b""))
    try:
        restore(settings, archive)
    except SystemExit:
        pass
    else:
        raise AssertionError("Empty backup accepted")
    assert live.read_bytes() == original
    archive.write_bytes(gzip.compress(original))
    restore(settings, archive)
    assert live.read_bytes() == original
    assert not list(tmp_path.glob(".restore-*"))
