# Local AI (Ollama): model assessment for a 16 GB RAM laptop with integrated graphics

**Cost: zero.** Ollama and the models are free; inference runs on your laptop; nothing is sent anywhere.

## How the assessment was made (and its limits)
- Hardware reasoning: with integrated graphics, assume **CPU inference** (I would not count on iGPU acceleration; this is my assumption, not something I could test). CPU speed is limited mainly by memory bandwidth, so smaller files generate faster. RAM must hold the model **plus** the context cache **plus** your OS and browser.
- Model facts below come from third-party pages (linked), which give **estimated** speeds ("estimates, not measurements"). I could not download or run any model in my sandbox (the Ollama registry is not reachable there), so **no speed or quality number here is measured by me**. `scripts/local_validation.py` measures them on your machine.
- Model tags can change; `ollama pull <tag>` will tell you immediately if one does not exist.

## Recommendation
| Role | Tag | Size (Q4) | Est. CPU speed | Why |
|---|---|---|---|---|
| **Default (primary)** | `qwen3.5:9b` | ~6.6–7.6 GB | ~6–12 tok/s | Sources call it the best all-rounder at this size; accepts images (useful for Phase 6); fits 16 GB with room for an 8K context |
| **Faster fallback** | `qwen3.5:4b` | ~3.3–4 GB | ~12–20 tok/s | Use if 9B feels slow or the laptop swaps; weaker on hard maths and long reasoning |
| Alternative tool-friendly small models | `granite4:3b`, `gemma3:4b` | ~2–3.3 GB | faster | One source marks both as supporting tools; `gemma3:4b` also has vision |
| Alternative (older, solid) | `qwen3:8b` | ~5.2 GB | ~8–15 tok/s | Good fallback if the 3.5 family misbehaves |
| Embeddings (document search) | `nomic-embed-text` | ~0.3 GB | fast | Small, local; search also works without it (keyword mode) |

**Avoid on this laptop:** 14B+ models (about 9 GB+ and only ~5–8 tok/s, "slow for chat" per the sources) and `gpt-oss:20b` (14 GB file, no headroom in 16 GB).

## Important settings (already the defaults)
- `OLLAMA_NUM_CTX=8192`: a larger context grows the cache and pushes a 16 GB machine into swap (one source advises 8K–16K).
- `OLLAMA_KEEP_ALIVE=30m`: keeps the model in RAM between messages; the first message after a pause pays the load time.
- Hidden "thinking" is switched off (`think: false`) so replies start quickly on CPU.
- Close memory-heavy apps (many browser tabs) while using the 9B model.

## Honest expectations
- At ~6–12 tok/s a 300-word answer takes roughly 40–90 seconds on CPU; the streaming UI shows text as it arrives.
- Small local models are weaker than frontier cloud models at multi-step maths and strict tool use. This is why the app computes maths with SymPy/NumPy tools rather than trusting the model, and why the harness reports tool-calling success separately. If a model does not support tools, the app still chats and says so in its status (`/api/v1/provider`).

## Setup (all free)
1. Install Ollama from https://ollama.com (Windows/macOS/Linux installers).
2. `ollama pull qwen3.5:9b` and `ollama pull nomic-embed-text`
3. Start the backend (defaults to Ollama on `http://localhost:11434`): see README.
4. Verify: `cd backend && python -m scripts.local_validation` (writes a report with real tokens/second on your laptop).

## Optional: Anthropic
`AI_PROVIDER=anthropic` + `ANTHROPIC_API_KEY` still works but is **never required** and is not used unless you set it. Nothing in the default setup calls a paid API.

## Sources
- [Best local LLM for a 16 GB RAM laptop (PromptQuorum)](https://www.promptquorum.com/prompt-bites/best-local-llm-16gb-ram-laptop)
- [Best Ollama models 2026 (Morph)](https://www.morphllm.com/best-ollama-models)
- [Best local models for tool use at 16 GB (llmrun)](https://llmrun.dev/use/tool-use?vram=16)
