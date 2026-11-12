"""PostgreSQL startup uses the same schema and sign-in as SQLite."""
import os
import sys
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from uuid import uuid4

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

pytestmark = pytest.mark.skipif(not os.environ.get("KIT_TEST_POSTGRES_URL"), reason="PostgreSQL URL not set")


def test_postgres_schema_and_login(monkeypatch):
    import psycopg
    from psycopg import sql
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.security import totp
    from app.seed import add_user

    base = os.environ["KIT_TEST_POSTGRES_URL"]
    schema = "kit_" + uuid4().hex
    with psycopg.connect(base, autocommit=True) as raw:
        raw.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    parts = urlsplit(base)
    query = dict(parse_qsl(parts.query))
    query["options"] = f"-c search_path={schema}"
    target = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query, quote_via=quote), parts.fragment))
    monkeypatch.setenv("KIT_DATABASE_URL", target)
    monkeypatch.setenv("KIT_DEMO", "false")
    monkeypatch.setenv("KIT_ENV", "development")
    monkeypatch.setenv("KIT_SESSION_SECRET", "test-secret-test-secret-test-secret-1")
    monkeypatch.setenv("KIT_XERO_ENABLED", "false")
    monkeypatch.setenv("KIT_PASSWORD_ITERATIONS", "120000")
    monkeypatch.setenv("KIT_SQLITE_PATH", "/tmp/unused-kit-postgres.db")
    try:
        app = create_app()
        with TestClient(app) as client:
            assert client.get("/api/health").json()["database"] == "postgresql"
            secret = "NBSWY3DPEHPK3PXP"
            add_user(app.state.db, email="pg-owner@example.test", password="OwnerPortal!26", role="owner",
                     first_name="Pat", mfa_secret=secret, mfa_enabled=1, iterations=120_000)
            response = client.post("/api/login", json={"email": "pg-owner@example.test", "password": "OwnerPortal!26", "code": totp(secret)})
            assert response.status_code == 200, response.text
            client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
            assert client.get("/api/audit").status_code == 200
    finally:
        with psycopg.connect(base, autocommit=True) as raw:
            raw.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
