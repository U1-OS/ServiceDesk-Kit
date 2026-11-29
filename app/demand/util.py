"""Small helpers shared by the demand modules."""
from __future__ import annotations

import secrets
from contextlib import contextmanager


@contextmanager
def savepoint(conn):
    """Undo one step without losing the rest of the request (works on SQLite and PostgreSQL)."""
    name = f"sp_{secrets.token_hex(4)}"
    conn.execute(f"SAVEPOINT {name}")
    try:
        yield
    except Exception:
        conn.execute(f"ROLLBACK TO SAVEPOINT {name}")
        conn.execute(f"RELEASE SAVEPOINT {name}")
        raise
    conn.execute(f"RELEASE SAVEPOINT {name}")
