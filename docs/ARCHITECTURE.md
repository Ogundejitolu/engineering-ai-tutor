# Architecture (v0.1, planned vs built)

| Layer | Choice | Status |
|---|---|---|
| Backend | FastAPI + Pydantic (Python) | math engine built; API pending |
| Math | SymPy, NumPy, SciPy, Matplotlib | built (see backend/app/math_engine), 20 benchmark tests |
| DB/Auth/Storage | Supabase Postgres + pgvector + Auth + private Storage, RLS on all tables | pending |
| AI | Anthropic Claude behind a provider interface | pending |
| Frontend | Next.js + TypeScript + Tailwind + KaTeX | pending |
| Hosting | Vercel (frontend), Render (backend) | pending, needs your authorisation |

Principles: LLM never does arithmetic itself; it calls the math engine and cites the verified result.
Single-owner auth (OWNER_EMAIL allow-list) enforced server-side and via RLS. No secrets in the repo.

Planned modules: `ai/` (provider abstraction, tutor modes), `rag/` (chunking, embeddings, retrieval), `docs/` (PDF/DOCX/PPTX/OCR ingestion), `exams/` (generation, grading), `api/` (routers).
