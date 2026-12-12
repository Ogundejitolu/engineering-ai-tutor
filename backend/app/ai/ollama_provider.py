"""Local, free provider: talks to an Ollama server (default http://localhost:11434). No API key, no cost, data stays local."""
from __future__ import annotations

import json
import uuid
from typing import Any, AsyncIterator

import httpx

from .base import (Completion, Message, Provider, ProviderError, ProviderHealth, ProviderModelMissing, ProviderUnavailable,
                   StreamEvent, ToolCall, ToolSpec, Usage)


def to_ollama_messages(system: str, messages: list[Message]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"role": "system", "content": system}]
    names: dict[str, str] = {}  # tool_call_id -> tool name (Ollama tool results are matched by name)
    for m in messages:
        for c in m.tool_calls:
            names[c.id] = c.name
        for r in m.tool_results:
            out.append({"role": "tool", "tool_name": names.get(r.tool_call_id, ""), "content": r.content})
        if m.role == "assistant" or m.text:
            msg: dict[str, Any] = {"role": m.role, "content": m.text}
            if m.tool_calls:
                msg["tool_calls"] = [{"function": {"name": c.name, "arguments": c.arguments}} for c in m.tool_calls]
            if m.role == "assistant" or m.text:
                out.append(msg)
    return out


class OllamaProvider(Provider):
    name = "ollama"

    def __init__(self, base_url: str, model: str, *, num_ctx: int = 8192, keep_alive: str = "30m",
                 timeout_s: int = 600, client: httpx.AsyncClient | None = None):
        self.base_url, self.model, self.num_ctx, self.keep_alive = base_url.rstrip("/"), model, num_ctx, keep_alive
        self.client = client or httpx.AsyncClient(timeout=httpx.Timeout(timeout_s, connect=5.0))
        self._caps: set[str] | None = None
        self._think_ok = True  # flipped off if the model rejects the `think` parameter

    # ---------- helpers ----------
    def _unreachable(self, e: Exception) -> ProviderUnavailable:
        return ProviderUnavailable(str(e), public_message=f"Local AI is not running. Start Ollama (it should listen at {self.base_url}) and try again.")

    def _missing(self) -> ProviderModelMissing:
        return ProviderModelMissing(self.model, public_message=f"The local model '{self.model}' is not installed. Run: ollama pull {self.model}")

    async def _capabilities(self) -> set[str] | None:
        if self._caps is not None:
            return self._caps
        try:
            r = await self.client.post(f"{self.base_url}/api/show", json={"model": self.model})
        except httpx.HTTPError as e:
            raise self._unreachable(e) from e
        if r.status_code == 404:
            raise self._missing()
        if r.status_code != 200:
            return None  # unknown: assume tools are allowed and fall back on a 400
        self._caps = set(r.json().get("capabilities") or [])
        return self._caps

    async def health(self) -> ProviderHealth:
        try:
            r = await self.client.get(f"{self.base_url}/api/tags", timeout=5.0)
            r.raise_for_status()
        except (httpx.HTTPError, ValueError) as e:
            return ProviderHealth("unreachable", self.name, self.model, f"Ollama is not reachable at {self.base_url}")
        installed = sorted(m.get("name", "") for m in r.json().get("models", []))
        match = [n for n in installed if n == self.model or n == f"{self.model}:latest"]
        if not match:
            return ProviderHealth("model_missing", self.name, self.model, f"Run: ollama pull {self.model}", installed)
        try:
            caps = await self._capabilities()
        except ProviderError:
            caps = None
        flags = {"tools": "tools" in caps, "vision": "vision" in caps} if caps is not None else {}
        return ProviderHealth("ready", self.name, self.model, "", installed, flags)

    def _payload(self, system, messages, tools, max_tokens, stream, use_tools) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.model, "messages": to_ollama_messages(system, messages), "stream": stream,
            "keep_alive": self.keep_alive, "options": {"num_ctx": self.num_ctx, "num_predict": max_tokens},
        }
        if self._think_ok:
            body["think"] = False  # interactive tutoring: skip long hidden reasoning on CPU
        if tools and use_tools:
            body["tools"] = [{"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.input_schema}} for t in tools]
        return body

    # ---------- chat ----------
    async def stream(self, *, system, messages, tools, max_tokens, allow_tools=True) -> AsyncIterator[StreamEvent]:
        caps = await self._capabilities()
        use_tools = allow_tools and (caps is None or "tools" in caps)
        for attempt in range(3):
            text_parts: list[str] = []
            calls: list[ToolCall] = []
            usage = Usage()
            retry_reason = None
            try:
                async with self.client.stream("POST", f"{self.base_url}/api/chat", json=self._payload(system, messages, tools, max_tokens, True, use_tools)) as r:
                    if r.status_code != 200:
                        body = (await r.aread()).decode("utf-8", "ignore")
                        err = _error_text(body)
                        if r.status_code == 404:
                            raise self._missing()
                        if r.status_code == 400 and "think" in err.lower() and self._think_ok:
                            self._think_ok, retry_reason = False, "think"
                        elif r.status_code == 400 and "tools" in err.lower() and use_tools:
                            use_tools, retry_reason = False, "tools"
                            self._caps = (self._caps or set()) - {"tools"}
                        else:
                            raise ProviderError(f"ollama {r.status_code}: {err[:200]}",
                                                public_message="The local AI server returned an error. Check the Ollama logs.")
                    else:
                        async for line in r.aiter_lines():
                            if not line.strip():
                                continue
                            chunk = json.loads(line)
                            if chunk.get("error"):
                                raise ProviderError(str(chunk["error"])[:200], public_message="The local AI server reported an error mid-response.")
                            msg = chunk.get("message") or {}
                            if msg.get("content"):
                                text_parts.append(msg["content"])
                                yield StreamEvent("text", delta=msg["content"])
                            for tc in msg.get("tool_calls") or []:
                                fn = tc.get("function", {})
                                args = fn.get("arguments") or {}
                                if isinstance(args, str):
                                    try:
                                        args = json.loads(args)
                                    except ValueError:
                                        args = {}
                                calls.append(ToolCall(id=f"call_{uuid.uuid4().hex[:12]}", name=fn.get("name", ""), arguments=args))
                            if chunk.get("done"):
                                usage = Usage(int(chunk.get("prompt_eval_count") or 0), int(chunk.get("eval_count") or 0))
            except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                raise self._unreachable(e) from e
            except (httpx.ReadError, httpx.RemoteProtocolError, httpx.ReadTimeout) as e:
                raise ProviderUnavailable(str(e), public_message="The local AI connection was interrupted or timed out. The model may be too slow for this request.") from e
            if retry_reason:
                continue  # nothing was streamed before a 400, so retrying is safe
            yield StreamEvent("final", completion=Completion("".join(text_parts), calls, "tool_use" if calls else "end_turn", usage))
            return
        raise ProviderError("ollama retries exhausted")

    async def complete(self, *, system, messages, tools, max_tokens, allow_tools=True) -> Completion:
        final: Completion | None = None
        async for ev in self.stream(system=system, messages=messages, tools=tools, max_tokens=max_tokens, allow_tools=allow_tools):
            if ev.kind == "final":
                final = ev.completion
        assert final is not None
        return final

    # ---------- embeddings (used by document search) ----------
    async def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        try:
            r = await self.client.post(f"{self.base_url}/api/embed", json={"model": model, "input": texts, "keep_alive": self.keep_alive})
        except httpx.HTTPError as e:
            raise self._unreachable(e) from e
        if r.status_code == 404:
            raise ProviderModelMissing(model, public_message=f"The embedding model '{model}' is not installed. Run: ollama pull {model}")
        if r.status_code != 200:
            raise ProviderError(f"embed {r.status_code}: {_error_text(r.text)[:200]}", public_message="The embedding request failed.")
        return r.json()["embeddings"]


def _error_text(body: str) -> str:
    try:
        return str(json.loads(body).get("error", body))
    except ValueError:
        return body
