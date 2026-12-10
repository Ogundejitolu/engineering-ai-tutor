# Roadmap (remaining phases)

Status legend: DONE / NEXT / PLANNED. Costs listed are what needs your approval; nothing is purchased automatically.

| # | Phase | Scope | Needs from you |
|---|---|---|---|
| 1-3 | Repo, backend core, frontend chat | DONE (see PROJECT_STATUS.md) | |
| 4 | **Real-Claude validation + streaming hardening** | Run the live tool-use/streaming path against Claude; tune prompts; usage/cost counters in UI | An Anthropic API key (set only as a server env var). Pay-per-token cost; you set a spend cap |
| 5 | **Document uploads + RAG** | Upload PDF/DOCX/PPTX/TXT/CSV; extract (PyMuPDF, python-docx, python-pptx); chunk with page/section metadata; embeddings + vector search; answers cite source page/section and separate "from your notes" vs "added by AI" | Embedding provider choice/key (or free local model with lower quality); storage decision (SQLite+local first, Supabase later) |
| 6 | **Image understanding** | Image attachments in chat (Claude vision): handwriting, circuit diagrams, graphs; explicit "unclear component" behaviour; OCR fallback | Same Anthropic key (vision is billed per image) |
| 7 | **Web research** | Search/fetch tool with source list and citations in answers; per-turn call limits | A search API key (some have free tiers) or Anthropic's server-side search tool |
| 8 | **Exam preparation** | Question generation from notes/topics, MCQ auto-grading, written-answer marking against criteria, timed simulations, question bank, bookmarks | none beyond Phase 4 |
| 9 | **Dashboard and analytics** | Study history, weak topics from exam results, revision recommendations, data export and delete | none |
| 10 | **Production auth + data** | Move to Supabase Auth, Postgres + pgvector, private Storage, row-level security; replace the single shared password/bearer token | A Supabase project (free tier exists; limits apply) |
| 11 | **Deployment** | Vercel (frontend), Render (backend), env vars, CORS, migrations, production smoke tests | Your authorisation/login for each provider; approval for any paid tier (Render free tier sleeps and has no persistent disk) |

Design rules kept throughout: the assistant stays general-purpose (modes and tools never restrict topics); the LLM never does arithmetic itself; every UI control calls a real endpoint; no secrets in the repo or browser.
