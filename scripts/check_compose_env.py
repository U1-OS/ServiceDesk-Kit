"""Validate resolved production settings from Compose JSON on stdin."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import PLACEHOLDER_SECRETS


def check(document):
    errors = []
    for name in ("portal", "backup"):
        env = document["services"][name]["environment"]
        for key in ("KIT_SESSION_SECRET", "KIT_DATA_KEY"):
            value = (env.get(key) or "").strip()
            if len(value) < 32 or value in PLACEHOLDER_SECRETS:
                errors.append(f"{name} requires a unique {key} of at least 32 characters")
        if env.get("KIT_ENV") != "production":
            errors.append(f"{name} requires KIT_ENV=production")
        if str(env.get("KIT_DEMO", "")).lower() in {"1", "true", "yes", "on"}:
            errors.append(f"{name} requires demo mode off")
        if str(env.get("KIT_COOKIE_SECURE", "true")).lower() not in {"1", "true", "yes", "on"}:
            errors.append(f"{name} requires secure cookies")
    return errors


if __name__ == "__main__":
    try:
        issues = check(json.load(sys.stdin))
    except (ValueError, TypeError, KeyError, AttributeError):
        issues = ["Could not read the production Compose configuration"]
    for issue in issues:
        print(issue, file=sys.stderr)
    sys.exit(bool(issues))
