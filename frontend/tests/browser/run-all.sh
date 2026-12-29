#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
TMP_RUN_DIR="${PR_TMP_RUN_DIR:-/tmp/pr-playwright}"
OUT_DIR="${PR_SCREENSHOT_DIR:-/tmp/pr-verification-output}"

if [ -z "${PR_PATIENT_PASSWORD:-}" ]; then
  echo "Error: PR_PATIENT_PASSWORD is required (never hardcoded in repo scripts)." >&2
  exit 1
fi

mkdir -p "$TMP_RUN_DIR/test-data" "$OUT_DIR"
cp "$REPO_ROOT/backend/data/store.json" "$TMP_RUN_DIR/test-data/store.json"

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  if [ -n "$FRONTEND_PID" ]; then kill "$FRONTEND_PID" 2>/dev/null || true; fi
  if [ -n "$BACKEND_PID" ]; then kill "$BACKEND_PID" 2>/dev/null || true; fi
  wait "$FRONTEND_PID" "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT

APP_ENV=development \
JWT_SECRET_KEY="$(openssl rand -hex 32 2>/dev/null || date +%s%N)-ephemeral-playwright-secret-key" \
STORE_PATH="$TMP_RUN_DIR/test-data/store.json" \
SESSIONS_PATH="$TMP_RUN_DIR/test-data/sessions.json" \
AUDIT_LOG_PATH="$TMP_RUN_DIR/test-data/audit.jsonl" \
"$REPO_ROOT/backend/.venv/bin/uvicorn" main:app --app-dir "$REPO_ROOT/backend" --host 127.0.0.1 --port 8000 \
  >"$TMP_RUN_DIR/uvicorn.log" 2>&1 &
BACKEND_PID=$!

node "$SCRIPT_DIR/serve-dist.mjs" >"$TMP_RUN_DIR/dist.log" 2>&1 &
FRONTEND_PID=$!

for i in $(seq 1 30); do
  if "$REPO_ROOT/backend/.venv/bin/python" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=1); urllib.request.urlopen('http://127.0.0.1:5173/', timeout=1)" 2>/dev/null; then
    echo "READY_IN_${i}_TICKS"
    break
  fi
  sleep 0.5
done

PLAYWRIGHT_BROWSERS_PATH="$TMP_RUN_DIR/browsers" \
PR_SCREENSHOT_DIR="$OUT_DIR" \
PR_PATIENT_PASSWORD="$PR_PATIENT_PASSWORD" \
node "$SCRIPT_DIR/verify-all.mjs"
