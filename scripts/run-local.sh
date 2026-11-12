#!/bin/sh
# One command for a local demo. Uses the example config and fictional seed data.
set -eu
cd "$(dirname "$0")/.."
export KIT_ENV="${KIT_ENV:-development}"
export KIT_DEMO="${KIT_DEMO:-true}"
export KIT_CONFIG="${KIT_CONFIG:-$PWD/config.example.json}"
export KIT_XERO_ENABLED="${KIT_XERO_ENABLED:-false}"
export PORT="${PORT:-8000}"
exec python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port "$PORT"
