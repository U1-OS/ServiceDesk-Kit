import json
import subprocess
import sys
from pathlib import Path


def test_production_compose_settings_are_checked_without_echoing_values():
    env = dict(KIT_ENV="production", KIT_SESSION_SECRET="s" * 40, KIT_DATA_KEY="d" * 40)
    document = {"services": {name: {"environment": env.copy()} for name in ("portal", "backup")}}
    checker = Path(__file__).resolve().parents[1] / "scripts/check_compose_env.py"

    def run():
        return subprocess.run([sys.executable, checker], input=json.dumps(document), text=True, capture_output=True)

    assert run().returncode == 0
    bad = "replace-with-another-unique-secret-at-least-32-chars"
    document["services"]["backup"]["environment"]["KIT_DATA_KEY"] = bad
    env = document["services"]["portal"]["environment"]
    env.update(KIT_DEMO="YES", KIT_COOKIE_SECURE="false")
    result = run()
    assert result.returncode != 0
    assert all(message in result.stderr for message in ("backup", "KIT_DATA_KEY", "demo mode", "cookies"))
    assert bad not in result.stderr
