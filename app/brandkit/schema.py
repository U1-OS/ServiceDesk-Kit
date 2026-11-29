"""Tables for stored media (logos, profile photos, receipts) and profile photos. SQLite and PostgreSQL."""
from __future__ import annotations

SCHEMA = """
CREATE TABLE IF NOT EXISTS media_files (
  key TEXT PRIMARY KEY,
  scope TEXT NOT NULL CHECK (scope IN ('brand','avatar','receipt')),
  mime TEXT NOT NULL,
  data TEXT NOT NULL,
  size_bytes INTEGER NOT NULL,
  owner_id INTEGER,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_avatars (
  user_id INTEGER PRIMARY KEY REFERENCES users(id),
  webp_key TEXT NOT NULL,
  jpg_key TEXT NOT NULL,
  source TEXT NOT NULL CHECK (source IN ('upload','google','apple')),
  updated_by INTEGER,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS avatar_imports (
  user_id INTEGER PRIMARY KEY REFERENCES users(id),
  status TEXT NOT NULL,
  tried_at TEXT NOT NULL
);
"""


def ensure(database) -> None:
    with database.session() as conn:
        conn.executescript(SCHEMA)
