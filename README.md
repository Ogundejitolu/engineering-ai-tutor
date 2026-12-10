# Engineering AI Tutor

A private, authenticated AI tutor for university Electrical & Electronics Engineering. Source is public; the deployed app is not.

Status: backend core built (general-purpose Claude assistant with modes, history and math tools); no frontend or deployment yet. See `PROJECT_STATUS.md` and `docs/ARCHITECTURE.md`.

## Backend quick start
```
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt && pytest
```
Copy `.env.example` to `.env` and fill in real values locally (never commit it).

## Run locally
Backend (needs your own key; never commit it):
```
cd backend && pip install -r requirements.txt
export APP_API_TOKEN=<long random> ANTHROPIC_API_KEY=<your key>
uvicorn app.api.main:app_factory --factory --port 8000
```
Frontend:
```
cd frontend && npm ci
export BACKEND_URL=http://localhost:8000 APP_API_TOKEN=<same token> APP_PASSWORD=<your password> SESSION_SECRET=<32+ random chars>
npm run dev        # http://localhost:3000
```
Tests: `cd backend && pytest` · `cd frontend && npm test && npm run lint` · browser e2e (uses a test-double AI, no key needed): `cd frontend && npm run build && PYTHON=python npm run e2e` (requires Playwright + Chromium).

API (under `/api/v1`, bearer required except `/health`): `GET /modes`, `GET /tools`, `POST|GET /conversations`, `GET|PATCH|DELETE /conversations/{id}`, `POST /conversations/{id}/messages`, `POST /conversations/{id}/messages/stream` (SSE).
Add another AI provider by implementing `backend/app/ai/base.py::Provider` and registering it in `registry.py`.
