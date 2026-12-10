# Engineering AI Tutor

A private, authenticated AI tutor for university Electrical & Electronics Engineering. Source is public; the deployed app is not.

Status: backend core built (general-purpose Claude assistant with modes, history and math tools); no frontend or deployment yet. See `PROJECT_STATUS.md` and `docs/ARCHITECTURE.md`.

## Backend quick start
```
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt && pytest
```
Copy `.env.example` to `.env` and fill in real values locally (never commit it).

## Run the API locally
```
cd backend
export APP_API_TOKEN=<long random string> ANTHROPIC_API_KEY=<your key>
uvicorn app.api.main:app_factory --factory --port 8000
```
Endpoints (all under `/api/v1`, bearer token required except `/health`): `GET /modes`, `GET /tools`, `POST|GET /conversations`, `GET|DELETE /conversations/{id}`, `POST /conversations/{id}/messages`.
Add another AI provider by implementing `app/ai/base.py::Provider` and registering it in `app/ai/registry.py`.
