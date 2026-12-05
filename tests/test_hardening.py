"""Security headers and CSP, rate limits, compression and caching, the installable-app files, and the demo history."""
import hashlib
import base64
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_booking import make_client  # noqa: E402,F401


def test_pages_carry_security_headers_and_a_strict_csp(make_client):
    client = make_client()
    page = client.get("/")
    assert page.status_code == 200
    csp = page.headers["content-security-policy"]
    assert "default-src 'self'" in csp and "object-src 'none'" in csp and "frame-ancestors 'none'" in csp
    assert "'unsafe-inline'" not in csp.split("script-src", 1)[1].split(";", 1)[0]
    from app import documents
    digest = base64.b64encode(hashlib.sha256(documents.SCRIPT.encode()).digest()).decode()
    assert f"'sha256-{digest}'" in csp, "print pages keep working under the CSP"
    assert page.headers["x-content-type-options"] == "nosniff"
    assert page.headers["x-frame-options"] == "DENY"
    assert "camera=()" in page.headers["permissions-policy"]
    assert "strict-transport-security" not in page.headers, "no HSTS on plain http development"
    assert '<link rel="manifest" href="/manifest.webmanifest">' in page.text
    assert "/static/app.js?v=" in page.text or "/app-assets/assets/index-" in page.text
    assert client.head("/").status_code == 200
    assert client.get("/manage").headers["content-security-policy"] == csp


def test_hsts_and_embedding_are_configurable(make_client):
    client = make_client(KIT_ENV="production", KIT_PUBLIC_URL="https://book.example.test",
                         KIT_FRAME_ANCESTORS="https://www.example.test", KIT_DATA_KEY="d" * 40)
    page = client.get("/")
    assert "max-age=31536000" in page.headers["strict-transport-security"]
    assert "frame-ancestors https://www.example.test" in page.headers["content-security-policy"]
    assert "x-frame-options" not in page.headers


def test_public_posts_are_rate_limited_per_address(make_client):
    client = make_client(KIT_RATE_LIMIT_PER_MINUTE="5")
    codes = [client.post("/api/login", json={"email": f"nobody{i}@example.test", "password": "wrong-password"}).status_code for i in range(7)]
    assert codes[:5].count(429) == 0
    assert codes[-1] == 429
    limited = client.post("/api/login", json={"email": "x@example.test", "password": "wrong-password"})
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) >= 1
    assert client.get("/api/public/open-times").status_code == 200, "reads are not limited"


def test_compression_caching_and_installable_app_files(make_client):
    client = make_client()
    script = client.get("/static/app.js", headers={"Accept-Encoding": "gzip"})
    assert script.headers.get("content-encoding") == "gzip"
    assert script.headers["cache-control"] == "no-cache"
    assert "immutable" in client.get("/static/kit.css?v=abc").headers["cache-control"]
    manifest = client.get("/manifest.webmanifest")
    assert manifest.headers["content-type"].startswith("application/manifest+json")
    body = manifest.json()
    assert body["display"] == "standalone" and any(icon.get("purpose") == "maskable" for icon in body["icons"])
    for icon in body["icons"]:
        assert client.get(icon["src"]).status_code == 200
    worker = client.get("/sw.js")
    assert worker.status_code == 200 and "__VERSION__" not in worker.text and "/api/" in worker.text
    assert worker.headers["service-worker-allowed"] == "/"
    assert client.get("/robots.txt").text.startswith("User-agent: *\nDisallow: /")
    assert client.get("/api/session").json() == {"signed_in": False}


def test_demo_has_a_real_looking_trading_history(make_client):
    client = make_client(KIT_DEMO="true")
    db = client.app.state.db
    with db.session() as conn:
        paid = conn.execute("SELECT COUNT(*) AS n, SUM(amount_cents) AS total FROM payments").fetchone()
        from datetime import date
        from app import invoicing
        money = invoicing.money_summary(conn, date.today())
        booked = conn.execute("SELECT COUNT(*) AS n FROM bookings WHERE status='booked'").fetchone()
    assert paid["n"] >= 30 and paid["total"] > 100000
    assert booked["n"] >= 1
    assert money["overdue_cents"] > 0 and money["outstanding_cents"] > money["overdue_cents"]


def test_backups_are_consistent_pruned_listed_and_restorable(make_client, tmp_path, monkeypatch):
    client = make_client(KIT_BACKUP_DIR=str(tmp_path / "backups"), KIT_BACKUP_KEEP="2", _sqlite=True)
    from app import backup
    settings = client.app.state.settings
    folder = tmp_path / "backups"
    made = []
    for n in range(3):
        target = backup.run(settings)
        stamped = target.with_name(f"portal-2026010{n}-000000.db.gz")
        target.rename(stamped)
        made.append(stamped)
    backup.run(settings)
    names = [row["name"] for row in backup.list_backups(settings)]
    assert len(names) == 2 and all(name.endswith(".db.gz") for name in names)
    assert (folder.stat().st_mode & 0o777) == 0o700
    restore_from = folder / names[0]
    backup.restore(settings, restore_from)
    assert list(settings.sqlite_path.parent.glob("*.before-restore-*"))
    assert client.get("/api/backups").status_code in (401, 403), "owner only"
