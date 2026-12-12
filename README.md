# Engineering AI Tutor

A private, authenticated AI tutor for university Electrical & Electronics Engineering. Source is public; the deployed app is not.

A private, **zero-cost** AI assistant and tutor. It runs a free local model through [Ollama](https://ollama.com) by default (nothing leaves your machine); Anthropic Claude is an optional, never-required provider. See `docs/LOCAL_MODELS.md`. See `PROJECT_STATUS.md` and `docs/ARCHITECTURE.md`.

## Backend quick start
```
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt && pytest
```
Copy `.env.example` to `.env` and fill in real values locally (never commit it).

## Run locally
Backend (local model; first install Ollama and run `ollama pull qwen3.5:9b`):
```
cd backend && pip install -r requirements.txt
export APP_API_TOKEN=<long random>   # AI_PROVIDER defaults to ollama
uvicorn app.api.main:app_factory --factory --port 8000
```
Frontend:
```
cd frontend && npm ci
export BACKEND_URL=http://localhost:8000 APP_API_TOKEN=<same token> APP_PASSWORD=<your password> SESSION_SECRET=<32+ random chars>
npm run dev        # http://localhost:3000
```
Tests: `cd backend && pytest` · `cd frontend && npm test && npm run lint` · browser e2e (uses a fake Ollama server, no model or key needed): `cd frontend && npm run build && PYTHON=python npm run e2e` (requires Playwright + Chromium).

API (under `/api/v1`, bearer required except `/health`): `GET /modes`, `GET /tools`, `POST|GET /conversations`, `GET|PATCH|DELETE /conversations/{id}`, `POST /conversations/{id}/messages`, `POST /conversations/{id}/messages/stream` (SSE), `GET /provider` (local AI status).
Add another AI provider by implementing `backend/app/ai/base.py::Provider` and registering it in `registry.py`.
