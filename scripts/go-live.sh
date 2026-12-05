#!/bin/sh
# One command to go live on your own server with HTTPS and nightly backups.
#   ./scripts/go-live.sh book.yourbusiness.com you@yourbusiness.com
# First run writes .env with fresh random secrets (never reuse the example values). Later runs keep it.
set -eu
cd "$(dirname "$0")/.."
domain="${1:-}"
email="${2:-}"
if [ -z "$domain" ]; then
  echo "Usage: ./scripts/go-live.sh your.domain.com [email-for-https-notices]" >&2
  exit 1
fi
if ! command -v docker >/dev/null 2>&1; then
  echo "Install Docker first: https://docs.docker.com/engine/install/" >&2
  exit 1
fi
secret() { python3 -c 'import secrets; print(secrets.token_urlsafe(48))' 2>/dev/null || openssl rand -base64 48 | tr -d '\n/+='; }
if [ ! -f .env ]; then
  umask 077
  sed -e "s#^KIT_ENV=.*#KIT_ENV=production#" \
      -e "s#^KIT_DEMO=.*#KIT_DEMO=false#" \
      -e "s#^KIT_SESSION_SECRET=.*#KIT_SESSION_SECRET=$(secret)#" \
      -e "s#^\# KIT_DATA_KEY=.*#KIT_DATA_KEY=$(secret)#" \
      -e "s#^KIT_PUBLIC_URL=.*#KIT_PUBLIC_URL=https://$domain#" \
      -e "s#^KIT_COOKIE_SECURE=.*#KIT_COOKIE_SECURE=true#" \
      .env.example > .env
  printf '\nKIT_DOMAIN=%s\nKIT_ACME_EMAIL=%s\n' "$domain" "$email" >> .env
  echo "Wrote .env with new random secrets."
  echo "IMPORTANT: copy KIT_DATA_KEY from .env into your password manager. Backups cannot be read without it."
else
  echo "Keeping your existing .env."
fi
./scripts/preflight-check.sh "$domain"
docker compose -f docker-compose.prod.yml up -d --build
echo
echo "Starting. In a minute or two open https://$domain"
echo "The first visit asks you to create the owner account, then the setup guide walks you through the rest."
