#!/usr/bin/env python3
"""Create fictional demo records when the database has no accounts yet."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KIT_DEMO", "true")
os.environ.setdefault("KIT_ENV", "development")

from app.config import load_settings
from app.db import Database
from app.seed import seed_if_empty


def main() -> None:
    settings = load_settings()
    if settings.environment == "production":
        raise SystemExit("Refusing to seed demo records when KIT_ENV=production")
    database = Database(settings)
    database.init()
    created = seed_if_empty(database, settings)
    print("Fictional demo records created." if created else "Accounts already exist. Nothing was changed.")


if __name__ == "__main__":
    main()
