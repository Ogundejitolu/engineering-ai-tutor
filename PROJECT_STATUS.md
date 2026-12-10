# PROJECT_STATUS (updated 2026-12-10)

## Phase log
- Phase 1 DONE: repo inspected.
- Phase 2 DONE: FastAPI backend, provider abstraction + Claude adapter, 9 modes, history, 14 math tools, auth, validation, rate limit.
- Phase 3 DONE: Next.js frontend wired to the real backend, SSE streaming, owner login, server-side proxy. Details below.

## Verified (executed, 2026-12-10)
| Suite | Result |
|---|---|
| Backend pytest (math benchmarks, API, streaming, security, provider adapter vs fake SDK) | 50/50 |
| Frontend vitest (SSE parser, session signing, Markdown/LaTeX/XSS, proxy security, chat flows) | 22/22 |
| Browser e2e (real FastAPI + production Next build + Chromium, iPhone/iPad viewports) | 15/15 |
| `tsc --noEmit`, `next build` | pass |
| `npm audit --omit=dev` | 0 vulnerabilities (katex/postcss pinned via overrides) |

E2E covers: login/logout, cookie flags, no secret in client assets, 9 modes from backend, streaming with table/code/LaTeX, math tool trace, error + Retry, Stop (backend discards turn), history reload, rename/delete, path traversal, backend outage, no horizontal overflow on iPhone.

## NOT verified / limitations
- **No live Claude call yet** (no API key). All AI behaviour in tests uses a scripted test double or a fake SDK client; the Anthropic streaming + tool-use path is unproven against the real API.
- GitHub Actions CI (backend, frontend, e2e jobs) not yet confirmed green on GitHub.
- Interim auth: one owner password + signed cookie; Next proxy holds a shared bearer token. SQLite storage. Not the final Supabase/RLS design.
- Login rate limit and API rate limit are in-memory (single instance only).
- Secure cookie means local `next start` over plain http works in Chromium but may not in Safari; use `npm run dev` locally.
- Single-line `$$..$$` / `\[..\]` LaTeX normalised client-side; mid-sentence `$$` renders inline.
- Not built: uploads, OCR/vision, RAG, web research, exams, dashboard/analytics, Supabase, deployment.

## Next
Phase 4: live-Claude validation (needs your API key as a server env var only). See docs/ROADMAP.md for phases 4-11 and what each needs from you.
