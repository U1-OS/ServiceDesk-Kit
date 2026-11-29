#!/bin/sh
# One command to deploy. Refuses to invent credentials.
set -eu
cd "$(dirname "$0")/.."
target="${1:-}"
case "$target" in
  local)
    docker compose up --build
    ;;
  production)
    shift
    exec ./scripts/go-live.sh "$@"
    ;;
  fly)
    if ! command -v fly >/dev/null 2>&1; then
      echo "Install the flyctl CLI, edit fly.toml, set secrets, then re-run." >&2
      exit 1
    fi
    fly deploy --config fly.toml --ha=false
    ;;
  render)
    echo "In Render: New Blueprint -> this directory's render.yaml."
    echo "Set KIT_SESSION_SECRET and KIT_DATABASE_URL in the dashboard before the service goes live."
    echo "Do not put those values in git."
    ;;
  *)
    echo "Usage: ./scripts/deploy.sh local|production <domain> [email]|fly|render" >&2
    exit 1
    ;;
esac
