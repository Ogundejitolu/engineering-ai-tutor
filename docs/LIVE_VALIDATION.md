# Live Claude validation (Phase 4)

Runs the real Anthropic API through the real app stack. It spends a small amount of money, so it is never run by CI or automatically.

## 1. Configure the key (never in chat, never in Git)
1. Console → create a **dedicated workspace** (e.g. "engineering-tutor") and an API key inside it. Name the key for this project.
2. Set a **monthly spend limit** on the organisation (and the workspace) at the Console's Spend limits page. Start with a few dollars.
3. Put the key in the **server environment only**: `export ANTHROPIC_API_KEY=...` in the shell that starts the backend (or your host's secret manager later). `.env` files are git-ignored; this repo only contains `.env.example` placeholders.
4. The frontend/proxy never needs the Anthropic key. It only needs `APP_API_TOKEN` (a separate random value: `python -c "import secrets;print(secrets.token_urlsafe(48))"`).

## 2. Run
```
cd backend
python -m scripts.live_validation --dry-run             # plan only, no calls
python -m scripts.live_validation --max-usd 1.50        # real run, hard cap enforced before every call
```
Writes `backend/validation/live_report_<time>.json` (token counts, estimated cost, per-check results; never the key).
The final `secrets` check scans repo files, full git history, the built frontend, every API response and the report for the key.

## 3. Cost model
Estimated cost = input tokens × input price + output tokens × output price, from the public price table in `scripts/live_validation.py`. Compare with the Console Usage page; the Console is authoritative.
