#!/usr/bin/env bash
# Starts the real backend (test-double AI) and the production frontend, then runs the browser e2e.
set -euo pipefail
for port in 3100 8000; do if (exec 3<>/dev/tcp/127.0.0.1/$port) 2>/dev/null; then echo "port $port is in use; stop the stale server first"; exit 2; fi; done
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="${PYTHON:-python3}"
export APP_API_TOKEN="e2e-api-token-$(date +%s)" APP_PASSWORD="e2e-password-123" SESSION_SECRET="e2e-session-secret-0123456789abcdef0123"
export BACKEND_PID_FILE=/dev/null BACKEND_URL="http://127.0.0.1:8000" APP_URL="http://127.0.0.1:3100"
(cd "$ROOT/backend" && PORT=8000 exec "$PY" -m tests.e2e_server >/tmp/e2e-backend.log 2>&1) & BP=$!
(cd "$ROOT/frontend" && exec node node_modules/next/dist/bin/next start -p 3100 >/tmp/e2e-frontend.log 2>&1) & FP=$!
trap 'kill $BP $FP 2>/dev/null || true' EXIT
for i in $(seq 1 40); do curl -sf "$BACKEND_URL/health" >/dev/null && curl -sf "$APP_URL/login" >/dev/null && break; sleep 0.5; done
(cd "$ROOT/frontend" && BACKEND_PID=$BP node e2e/run.cjs)
