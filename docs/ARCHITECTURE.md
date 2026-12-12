# Architecture (v0.3)

```
Browser ──(HttpOnly session cookie)──▶ Next.js (UI + /api/backend proxy) ──(server-side bearer token)──▶ FastAPI
                                                                                             │
                                          Provider interface ◀── orchestrator (tool loop, SSE) ┤──▶ math engine tools
                                          ├─ OllamaProvider (default, local, free)
                                          └─ Anthropic adapter (optional)                          └──▶ SQLite conversation store
```

| Layer | Choice | Status |
|---|---|---|
| Frontend | Next.js 15, React 19, TypeScript, Tailwind, react-markdown + KaTeX + highlight.js | built, 22 unit/component tests, 15 browser e2e checks |
| Auth (interim) | Owner password -> signed HttpOnly SameSite=Strict cookie; Next proxy adds the backend bearer token server-side | built; replaced by Supabase Auth in a later phase |
| Backend | FastAPI + Pydantic; SSE streaming endpoint; rate limit, CORS, security headers | built, 50 tests |
| AI | Provider abstraction; **Ollama (default, local)** and optional Anthropic adapters; native streaming + tool calling; 9 modes; 14 math tools | built; Ollama protocol tested against a fake server, **real local model not yet verified** |
| Storage | SQLite (interim) | Supabase Postgres/pgvector/Storage/RLS planned |
| Hosting | Vercel + Render + Supabase | not deployed |

Key rules: modes change style, never scope; the model calls tools for maths instead of calculating; the API token and provider keys never reach the browser; failed or stopped turns leave no orphan messages.
See `docs/ROADMAP.md` for remaining phases.
