# PROJECT_STATUS (updated 2026-12-10)

## Phase log
- Phase 1 DONE: repo inspected.
- Phase 2 DONE: FastAPI backend, provider abstraction + Claude adapter, 9 modes, history, 14 math tools, auth, validation, rate limit.
- Phase 4 CANCELLED by owner decision (no paid API spending). Anthropic provider kept as an optional, never-required integration; harness retained but unused. **No Anthropic API call was ever made.**
- Phase 4b (zero-cost pivot): Ollama is now the default provider (milestone A, see below).
- Phase 3 DONE: Next.js frontend wired to the real backend, SSE streaming, owner login, server-side proxy. Details below.

## Verified (executed, 2026-12-10)
| Suite | Result |
|---|---|
| Backend pytest (math benchmarks, API, streaming, security, provider adapter vs fake SDK) | 50/50 |
| Frontend vitest (SSE parser, session signing, Markdown/LaTeX/XSS, proxy security, chat flows) | 22/22 |
| Browser e2e (real FastAPI + production Next build + Chromium, iPhone/iPad viewports) | 15/15 |
| `tsc --noEmit`, `next build` | pass |
| `npm audit --omit=dev` | 0 vulnerabilities (katex/postcss pinned via overrides) |
| GitHub Actions CI on commit db9155f (backend, frontend, e2e jobs) | all 3 green |

E2E covers: login/logout, cookie flags, no secret in client assets, 9 modes from backend, streaming with table/code/LaTeX, math tool trace, error + Retry, Stop (backend discards turn), history reload, rename/delete, path traversal, backend outage, no horizontal overflow on iPhone.

## Zero-cost pivot, milestone A (2026-12-12)
- `OllamaProvider`: streaming NDJSON, native tool calling, capability detection (`/api/show`), fallback when a model lacks tools/think, readable errors (Ollama not running / model not pulled), real token counts, embeddings call. Default `AI_PROVIDER=ollama`; model default `qwen3.5:9b` (configurable). `GET /api/v1/provider` free status endpoint.
- Tests: backend **93** (Ollama wire-protocol via mock transport, full tool loop through the real provider, status endpoint, defaults); browser e2e re-run through the real OllamaProvider against a fake Ollama HTTP server: **15/15**.
- `scripts/local_validation.py`: free script to measure real tokens/s and quality on your laptop. `docs/LOCAL_MODELS.md`: model assessment.
- **NOT verified: any real local model.** The sandbox cannot reach the Ollama registry (blocked), has 2 CPUs / 7 GB RAM, so no model could be pulled or run. Model speeds are third-party estimates.

## Phase 4 preparation (historical, Anthropic; unused) (2026-12-10, all offline, zero API calls)
- Error mapping fixed per Anthropic docs: tier spend cap (429 `enforced_spend_limit_reached`, no retry-after) and user-set spend limit (400 "reached your specified API usage limits") now map to a quota error, not a retryable rate limit.
- Real Anthropic SDK exercised over a mock HTTP transport: 429+retry-after retried then succeeded; persistent 429 -> 3 attempts then rate-limited; 400/401/5xx/connection errors map correctly.
- `backend/scripts/live_validation.py`: 9 live scenarios, hard USD cap enforced before every call, report excludes key, final scan of repo/git history/built frontend/responses for the key. Guard + rehearsal tests (stand-in provider; proves harness plumbing only): backend now **74/74** (verified in a fresh clone).
- Bug found by CI and fixed: the harness's git-history secret scan could deadlock (stopped reading while git was still writing). Regression test added; `pytest-timeout` (60s/test) and CI job timeouts added so any hang fails fast.
- Model prices in the harness are from the public pricing page (checked 2026-12-10): Sonnet 5.5 $2/$10, Haiku 5.5 $0.10/$0.50, Opus 5.5 $4/$20 per million tokens.

## NOT verified / limitations
- **No live Claude call yet** (no API key). All AI behaviour in tests uses a scripted test double or a fake SDK client; the Anthropic streaming + tool-use path is unproven against the real API.
- Interim auth: one owner password + signed cookie; Next proxy holds a shared bearer token. SQLite storage. Not the final Supabase/RLS design.
- Login rate limit and API rate limit are in-memory (single instance only).
- Secure cookie means local `next start` over plain http works in Chromium but may not in Safari; use `npm run dev` locally.
- Single-line `$$..$$` / `\[..\]` LaTeX normalised client-side; mid-sentence `$$` renders inline.
- Not built: uploads, OCR/vision, RAG, web research, exams, dashboard/analytics, Supabase, deployment.

## Next
Phase 4: live-Claude validation (needs your API key as a server env var only). See docs/ROADMAP.md for phases 4-11 and what each needs from you.
