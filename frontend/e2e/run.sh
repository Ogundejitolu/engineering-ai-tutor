#!/usr/bin/env bash
# Starts a fake Ollama (real wire protocol), the real backend using the real OllamaProvider, and the production
# frontend, then runs the browser e2e. No model, no API key, no cost.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="${PYTHON:-python3}"
for port in 3100 8000 11500; do if (exec 3<>/dev/tcp/127.0.0.1/$port) 2>/dev/null; then echo "port $port is in use; stop the stale server first"; exit 2; fi; done
export APP_API_TOKEN="e2e-api-token-$(date +%s)" APP_PASSWORD="e2e-password-123" SESSION_SECRET="e2e-session-secret-0123456789abcdef0123"
export BACKEND_URL="http://127.0.0.1:8000" APP_URL="http://127.0.0.1:3100"
(cd "$ROOT/backend" && PORT=11500 exec "$PY" -m tests.fake_ollama >/tmp/e2e-ollama.log 2>&1) & OP=$!
(cd "$ROOT/backend" && AI_PROVIDER=ollama OLLAMA_BASE_URL=http://127.0.0.1:11500 OLLAMA_MODEL=qwen3.5:9b DATABASE_PATH="${E2E_DB:-/tmp/e2e-$$.db}" RATE_LIMIT_PER_MIN=1000 DOC_DIR="${E2E_DOCS:-/tmp/e2e-docs-$$}" exec "$PY" -m uvicorn app.api.main:app_factory --factory --port 8000 >/tmp/e2e-backend.log 2>&1) & BP=$!
(cd "$ROOT/frontend" && exec node node_modules/next/dist/bin/next start -p 3100 >/tmp/e2e-frontend.log 2>&1) & FP=$!
trap 'kill $BP $FP $OP 2>/dev/null || true; rm -rf /tmp/e2e-$$.db /tmp/e2e-docs-$$' EXIT
for i in $(seq 1 60); do curl -sf "$BACKEND_URL/health" >/dev/null && curl -sf "$APP_URL/login" >/dev/null && curl -sf http://127.0.0.1:11500/api/version >/dev/null && break; sleep 0.5; done
(cd "$ROOT/frontend" && BACKEND_PID=$BP node e2e/run.cjs)
