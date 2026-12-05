import gzip

from test_booking import make_client
from test_demand import as_owner
from test_portal import build_world


def test_owner_backup_indicator_tracks_archive(make_client, monkeypatch, tmp_path):
    monkeypatch.setenv("KIT_BACKUP_DIR", str(tmp_path))
    client = make_client()
    as_owner(client, build_world(client))

    def indicator():
        data = client.get("/api/security/overview").json()
        return next(c["ok"] for c in data["checks"] if c["id"] == "backups")

    assert indicator() is False
    archive = tmp_path / "portal-20261203-120000.db.gz"
    archive.write_bytes(gzip.compress(b"listing-only synthetic fixture"))
    assert indicator() is True
    archive.unlink()
    assert indicator() is False
