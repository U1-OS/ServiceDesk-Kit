#!/usr/bin/env bash
# Production Deployment Preflight Check for ServiceDesk Kit
# Usage: ./scripts/preflight-check.sh [domain]
set -euo pipefail

cd "$(dirname "$0")/.."
DOMAIN="${1:-}"
PASS=0
WARN=0
FAIL=0

ok()   { echo "  [OK]   $1"; PASS=$((PASS + 1)); }
warn() { echo "  [WARN] $1"; WARN=$((WARN + 1)); }
fail() { echo "  [FAIL] $1"; FAIL=$((FAIL + 1)); }

echo "=== ServiceDesk Kit Production Preflight Check ==="

# 1. Domain syntax & DNS resolution
if [ -n "$DOMAIN" ]; then
  if echo "$DOMAIN" | grep -Eq '^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'; then
    ok "Domain syntax valid: $DOMAIN"
  else
    fail "Invalid domain format: $DOMAIN"
  fi
  if command -v dig >/dev/null 2>&1; then
    IP=$(dig +short "$DOMAIN" | head -n 1 || true)
    [ -n "$IP" ] && ok "DNS resolves $DOMAIN -> $IP" || warn "DNS not yet resolving for $DOMAIN"
  else
    warn "dig not installed; skipping DNS lookup"
  fi
else
  warn "No domain passed (pass ./scripts/preflight-check.sh book.example.com to verify DNS)"
fi

# 2. Docker & Compose availability
if command -v docker >/dev/null 2>&1; then
  ok "Docker installed: $(docker --version | head -n 1)"
  if docker compose version >/dev/null 2>&1; then
    ok "Docker Compose available"
  else
    fail "Docker Compose plugin not found"
  fi
else
  fail "Docker not installed (required for ./scripts/go-live.sh)"
fi

# 3. Disk space (>= 2 GB free)
AVAIL_KB=$(df -Pk . | awk 'NR==2 {print $4}')
AVAIL_GB=$((AVAIL_KB / 1024 / 1024))
if [ "$AVAIL_GB" -ge 2 ]; then
  ok "Disk space available: ${AVAIL_GB} GB (>= 2 GB required)"
else
  fail "Low disk space: ${AVAIL_GB} GB (< 2 GB)"
fi

# 4. Write permissions
if [ -w "." ]; then
  ok "Working directory is writable"
else
  fail "Working directory is not writable"
fi

# Inspect Compose's resolved environment without exposing it in diagnostics.
if [ -f ".env" ]; then
  if docker compose -f docker-compose.prod.yml config --format json 2>/dev/null |
     python3 scripts/check_compose_env.py; then
    ok "Production Compose configuration passed"
  else
    fail "Production Compose configuration is invalid"
  fi
else
  fail ".env is missing; go-live.sh generates it on first run"
fi

echo "=== Summary: $PASS passed, $WARN warnings, $FAIL failed ==="
[ "$FAIL" -eq 0 ] || exit 1
