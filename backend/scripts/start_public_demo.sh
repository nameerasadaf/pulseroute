#!/usr/bin/env bash
set -euo pipefail

# PULSEROUTE v1.0 — Isolated Public Synthetic Demo Startup Script
# Guarantees:
# - Same-origin FastAPI + built React SPA (zero cross-origin cookie issues)
# - Refuses PostgreSQL connections (PUBLIC_DEMO_MODE=true + STORAGE_BACKEND=json)
# - Disables self-registration, shared demo reset, and automated WhatsApp sending
# - Writes fresh synthetic showcase data to an isolated runtime directory on every boot

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${BACKEND_DIR}"

export APP_ENV="${APP_ENV:-production}"
export PUBLIC_DEMO_MODE=true
export STORAGE_BACKEND=json
export DEMO_MODE=true
export ALLOW_DEMO_RESET=false
export WHATSAPP_ENABLED=false
export COOKIE_SECURE="${COOKIE_SECURE:-true}"
export COOKIE_SAMESITE="${COOKIE_SAMESITE:-lax}"

# Explicitly clear any database / messaging credentials in case accidentally injected
unset DATABASE_URL MIGRATION_DATABASE_URL ADMIN_SETUP_DATABASE_URL
unset WHATSAPP_ACCESS_TOKEN WHATSAPP_PHONE_NUMBER_ID WHATSAPP_APP_SECRET WHATSAPP_WEBHOOK_VERIFY_TOKEN

# Generate a persistent-for-process CSPRNG JWT secret if host did not configure one
if [ -z "${JWT_SECRET_KEY:-}" ] || [ "${#JWT_SECRET_KEY}" -lt 32 ]; then
  JWT_SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
  export JWT_SECRET_KEY
  echo "INFO: Generated ephemeral JWT_SECRET_KEY for this demo container instance."
fi

export DEMO_RUNTIME_DIR="${DEMO_RUNTIME_DIR:-/tmp/pulseroute-demo-runtime}"
export SHOWCASE_OUT_DIR="${DEMO_RUNTIME_DIR}"
export STORE_PATH="${DEMO_RUNTIME_DIR}/store.json"
export SESSIONS_PATH="${DEMO_RUNTIME_DIR}/sessions.json"
export AUDIT_LOG_PATH="${DEMO_RUNTIME_DIR}/audit.jsonl"

mkdir -p "${DEMO_RUNTIME_DIR}"
python3 scripts/build_demo_showcase.py

PORT="${PORT:-8000}"
exec uvicorn main:app --host 0.0.0.0 --port "${PORT}" --workers 1 --proxy-headers --forwarded-allow-ips="*"
