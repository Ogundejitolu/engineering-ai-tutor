#!/usr/bin/env python
"""FREE validation of the real local model through Ollama. No API key, no cost, nothing leaves your machine.

    ollama pull qwen3.5:9b            # or any model; see docs/LOCAL_MODELS.md
    cd backend && python -m scripts.local_validation --model qwen3.5:9b
    python -m scripts.local_validation --only health,speed        # quick check
Writes backend/validation/local_report_<time>.json. Small models can miss strict content checks; the report shows exactly which.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import sys
import time
from datetime import datetime, timezone

from app.ai.base import Message, ProviderModelMissing, ProviderUnavailable
from app.ai.ollama_provider import OllamaProvider
from scripts import live_validation as lv

SCENARIOS = ["health", "speed", "connection", "general", "engineering", "math_tools", "multi_turn", "modes", "streaming", "errors"]


class LocalRunner(lv.Runner):
    def __init__(self, base_url: str, model: str, num_ctx: int):
        super().__init__("", model, lv.Meter(float("inf"), 0.0, 0.0))
        self.base_url, self.num_ctx = base_url, num_ctx

    def provider(self):
        return lv.metered(OllamaProvider(self.base_url, self.model, num_ctx=self.num_ctx), self.meter)

    def health(self):
        h = asyncio.run(OllamaProvider(self.base_url, self.model, num_ctx=self.num_ctx).health())
        return h.status == "ready", f"{h.status} {h.detail} installed={h.installed_models} capabilities={h.capabilities}", {"installed": h.installed_models, "capabilities": h.capabilities}

    def speed(self):
        async def go():
            p = OllamaProvider(self.base_url, self.model, num_ctx=self.num_ctx)
            msgs = [Message("user", "Write about 150 words explaining how a transistor works.")]
            t0 = time.time()
            first, n = None, 0
            async for ev in p.stream(system="Be clear.", messages=msgs, tools=[], max_tokens=300):
                if ev.kind == "text":
                    first = first or time.time() - t0
                else:
                    n = ev.completion.usage.output_tokens
            total = time.time() - t0
            return first or total, total, n
        ttft, total, n = asyncio.run(go())
        rate = n / max(total - ttft, 1e-6)
        return n > 20, f"time_to_first_token={ttft:.1f}s output_tokens={n} ~{rate:.1f} tok/s (includes model load on first run)", {"ttft_s": round(ttft, 2), "tokens_per_s": round(rate, 1), "output_tokens": n}

    def errors(self):
        res = {}

        async def call(p):
            return await p.complete(system="s", messages=[Message("user", "hi")], tools=[], max_tokens=5)
        try:
            asyncio.run(call(OllamaProvider("http://127.0.0.1:9", self.model)))
        except ProviderUnavailable as e:
            res["unreachable"] = "Start Ollama" in e.public_message
        except Exception as e:
            res["unreachable"] = f"wrong type {type(e).__name__}"
        try:
            asyncio.run(call(OllamaProvider(self.base_url, "no-such-model:1b", num_ctx=self.num_ctx)))
        except ProviderModelMissing as e:
            res["missing_model"] = "ollama pull" in e.public_message
        except Exception as e:
            res["missing_model"] = f"wrong type {type(e).__name__}"
        return all(v is True for v in res.values()), json.dumps(res), res


def machine() -> dict:
    ram = None
    try:
        ram = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 1)
    except (ValueError, OSError, AttributeError):
        pass
    return {"platform": platform.platform(), "cpus": os.cpu_count(), "ram_gb": ram}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", "qwen3.5:9b"))
    ap.add_argument("--base-url", default=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"))
    ap.add_argument("--num-ctx", type=int, default=int(os.environ.get("OLLAMA_NUM_CTX", "8192")))
    ap.add_argument("--only", default="")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    plan = [s for s in SCENARIOS if not a.only or s in a.only.split(",")]
    print(f"model={a.model} base_url={a.base_url} num_ctx={a.num_ctx} scenarios={plan}")
    if a.dry_run:
        print("DRY RUN: nothing was called.")
        return 0
    r = LocalRunner(a.base_url, a.model, a.num_ctx)
    for s in plan:
        r.run(s, getattr(r, s))
        if s == "health" and not r.results[-1].ok:
            print("Ollama is not ready; stopping. Install/start Ollama and pull the model (see docs/LOCAL_MODELS.md).")
            break
    out = {"when": datetime.now(timezone.utc).isoformat(), "model": a.model, "machine": machine(), "num_ctx": a.num_ctx,
           "cost_usd": 0.0, "results": [x.__dict__ for x in r.results]}
    path = lv.ROOT / "backend" / "validation" / f"local_report_{datetime.now(timezone.utc):%Y%m%d_%H%M%S}.json"
    path.write_text(json.dumps(out, indent=2))
    passed = sum(x.ok for x in r.results)
    print(f"\n{passed}/{len(r.results)} passed | report: {path}")
    return 0 if passed == len(r.results) else 1


if __name__ == "__main__":
    sys.exit(main())
