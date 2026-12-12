"""TEST-ONLY fake Ollama server speaking the real Ollama HTTP/NDJSON protocol with deterministic behaviour.
It is NOT a language model. It lets us test the real OllamaProvider end to end without downloading a model."""
import asyncio
import hashlib
import json
import os
import re

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

MODEL = os.environ.get("FAKE_OLLAMA_MODEL", "qwen3.5:9b")
app = FastAPI()


def line(o):
    return json.dumps(o) + "\n"


def done(p=8, e=40):
    return {"model": MODEL, "message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop", "prompt_eval_count": p, "eval_count": e}


def tok(text):
    return {"model": MODEL, "message": {"role": "assistant", "content": text}, "done": False}


@app.get("/api/version")
async def version():
    return {"version": "fake-0"}


@app.get("/api/tags")
async def tags():
    return {"models": [{"name": MODEL}, {"name": "nomic-embed-text:latest"}]}


@app.post("/api/show")
async def show(req: Request):
    if "no-such-model" in (await req.json()).get("model", ""):
        return JSONResponse({"error": "model not found"}, status_code=404)
    return {"capabilities": ["completion", "tools"], "details": {"family": "fake"}}


def fake_embedding(text: str, dim: int = 64):
    """Deterministic bag-of-words hashing embedding so semantic-search code paths can be tested."""
    v = [0.0] * dim
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        v[int(hashlib.md5(w.encode()).hexdigest(), 16) % dim] += 1.0
    n = sum(x * x for x in v) ** 0.5 or 1.0
    return [x / n for x in v]


@app.post("/api/embed")
async def embed(req: Request):
    b = await req.json()
    inp = b["input"] if isinstance(b["input"], list) else [b["input"]]
    return {"model": b["model"], "embeddings": [fake_embedding(t) for t in inp]}


@app.post("/api/chat")
async def chat(req: Request):
    b = await req.json()
    if "no-such-model" in b.get("model", ""):
        return JSONResponse({"error": "model not found"}, status_code=404)
    msgs = b["messages"]
    system = msgs[0]["content"]
    user = next((m["content"] for m in reversed(msgs) if m["role"] == "user" and m["content"]), "")
    ql = user.lower()
    last = msgs[-1]

    async def gen():
        if last["role"] == "tool":
            yield line(tok("The determinant is **1**, since $\\det A = 2\\cdot 3 - 1\\cdot 5 = 1$."))
            yield line(done(30, 12))
        elif "determinant" in ql and "tools" in b:
            call = {"function": {"name": "math_determinant", "arguments": {"matrix": [[2, 1], [5, 3]]}}}
            yield line({"model": MODEL, "message": {"role": "assistant", "content": "", "tool_calls": [call]}, "done": False})
            yield line(done(20, 5))
        elif "slow" in ql:
            for i in range(60):
                await asyncio.sleep(0.25)
                yield line(tok(f"word{i} "))
            yield line(done(5, 60))
        else:
            ctx = ""
            m = re.search(r"DOCUMENT CONTEXT:(.*?)END DOCUMENT CONTEXT", system, re.S)
            if m:
                ctx = "\n\nFrom your documents: " + m.group(1).strip()[:300]
            reply = f"You said: {user}\n\n| Item | Value |\n|---|---|\n| a | 1 |\n\n```python\nprint('hello')\n```\n\n$$E = mc^2$${ctx}"
            for i in range(0, len(reply), 12):
                await asyncio.sleep(0.02)
                yield line(tok(reply[i:i + 12]))
            yield line(done())

    if "fail" in ql and last["role"] != "tool":
        return JSONResponse({"error": "simulated server failure"}, status_code=500)
    return StreamingResponse(gen(), media_type="application/x-ndjson")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "11500")), log_level="warning")
