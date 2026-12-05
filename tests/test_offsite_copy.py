import gzip
import os
import shutil
import subprocess
from pathlib import Path

import pytest


def test_invalid_source_rejected_before_transfer(tmp_path):
    source = tmp_path / ".env"
    source.write_text("synthetic")
    result = subprocess.run([SCRIPT, source, "fixture:"])
    assert result.returncode != 0


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/copy-backup-offsite.sh"


@pytest.mark.skipif(not shutil.which("rclone"), reason="optional rclone CLI unavailable")
def test_verify_retry_and_refuse_changed_snapshot(tmp_path):
    archive = tmp_path / "portal-20261203-110000.db.gz"
    archive.write_bytes(gzip.compress(b"synthetic snapshot"))
    remote = tmp_path / "replica"
    env = {**os.environ, "RCLONE_CONFIG": os.devnull, "RCLONE_CONFIG_FIXTURE_TYPE": "local"}

    def copy():
        return subprocess.run([SCRIPT, archive, f"fixture:{remote}"], env=env).returncode

    assert copy() == copy() == 0
    saved = (remote / archive.name).read_bytes()
    assert saved == archive.read_bytes()
    archive.write_bytes(gzip.compress(b"different snapshot contents"))
    assert copy() != 0
    assert (remote / archive.name).read_bytes() == saved
