# Engineering AI Tutor

A private, authenticated AI tutor for university Electrical & Electronics Engineering. Source is public; the deployed app is not.

Status: early build. See `PROJECT_STATUS.md` and `docs/ARCHITECTURE.md`.

## Backend quick start
```
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt && pytest
```
Copy `.env.example` to `.env` and fill in real values locally (never commit it).
