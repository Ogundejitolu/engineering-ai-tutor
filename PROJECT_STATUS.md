# PROJECT_STATUS (updated 2026-12-10)

## Phase log
- Phase 1 DONE: repo inspected.
- Phase 2 DONE (backend core): FastAPI app, provider abstraction, Claude provider, 9 response modes, conversation store/history/context trimming, math engine exposed as 14 tools, auth, validation, rate limit, error handling. 45 automated tests passing (run locally).

## Verified (executed)
- 45 pytest tests: math benchmarks (20), API/security/tool-loop/error mapping (19), AI unit incl. Anthropic adapter against a fake SDK client (6).
- Live uvicorn smoke test: /health 200, no-auth 401, authed 200, missing API key -> 503 provider_not_configured.

## NOT verified
- Real Claude API calls (no key provided yet). Adapter is tested only against a fake SDK client; tool-use round trip with live Claude is unproven.
- CI workflow has not run on GitHub yet.

## Not built yet
- Document upload/extraction/OCR, image understanding, RAG + embeddings, web research, exam module, dashboard/analytics
- Supabase (Postgres/pgvector/Auth/Storage/RLS): currently SQLite + static bearer token (interim)
- Streaming responses, frontend, mesh/AC phasor/plots, deployment (Vercel/Render/Supabase)

## Next: Phase 3 = Next.js chat frontend (chat, modes, history) wired to this API, then uploads + RAG.
