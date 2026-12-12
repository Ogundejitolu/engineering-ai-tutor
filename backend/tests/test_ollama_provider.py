"""Ollama provider wire-protocol tests using httpx.MockTransport (no Ollama needed, no network, no cost)."""
import asyncio
import json

import httpx
import pytest

from app.ai.base import (Message, ProviderError, ProviderModelMissing, ProviderUnavailable, ToolCall, ToolResult, ToolSpec)
from app.ai.ollama_provider import OllamaProvider, to_ollama_messages

URL = "http://ollama.test"
TOOL = ToolSpec("math_determinant", "det", {"type": "object", "properties": {"matrix": {"type": "array"}}})


def nd(*objs):
    return ("\n".join(json.dumps(o) for o in objs) + "\n").encode()


def chunk(content="", done=False, **kw):
    d = {"model": "m", "message": {"role": "assistant", "content": content}, "done": done}
    d.update(kw)
    return d


FINAL = chunk(done=True, done_reason="stop", prompt_eval_count=42, eval_count=7)


def provider(handler, **kw):
    return OllamaProvider(URL, "m", client=httpx.AsyncClient(transport=httpx.MockTransport(handler)), **kw)


def run(coro):
    return asyncio.run(coro)


def collect(p, **kw):
    async def go():
        return [e async for e in p.stream(system="sys", messages=kw.pop("messages", [Message("user", "hi")]), tools=kw.pop("tools", []), max_tokens=50, **kw)]
    return run(go())


def show_ok(caps):
    return httpx.Response(200, json={"capabilities": caps})


def test_streams_text_deltas_and_real_usage():
    def h(req):
        if req.url.path == "/api/show":
            return show_ok(["completion", "tools"])
        body = json.loads(req.content)
        assert body["stream"] is True and body["options"]["num_ctx"] == 8192 and body["options"]["num_predict"] == 50
        assert body["messages"][0] == {"role": "system", "content": "sys"} and body["think"] is False
        return httpx.Response(200, content=nd(chunk("Hel"), chunk("lo"), FINAL))
    evs = collect(provider(h))
    assert [e.delta for e in evs if e.kind == "text"] == ["Hel", "lo"]
    c = evs[-1].completion
    assert c.text == "Hello" and (c.usage.input_tokens, c.usage.output_tokens) == (42, 7) and c.stop_reason == "end_turn"


def test_native_tool_call_parsed_and_tools_sent_in_ollama_format():
    seen = {}

    def h(req):
        if req.url.path == "/api/show":
            return show_ok(["tools"])
        seen.update(json.loads(req.content))
        call = {"function": {"name": "math_determinant", "arguments": {"matrix": [[1, 2], [3, 4]]}}}
        return httpx.Response(200, content=nd(chunk(tool_calls=None), {"message": {"role": "assistant", "content": "", "tool_calls": [call]}, "done": False}, FINAL))
    c = collect(provider(h), tools=[TOOL])[-1].completion
    assert c.stop_reason == "tool_use" and c.tool_calls[0].name == "math_determinant" and c.tool_calls[0].arguments == {"matrix": [[1, 2], [3, 4]]}
    assert c.tool_calls[0].id.startswith("call_")
    assert seen["tools"][0] == {"type": "function", "function": {"name": "math_determinant", "description": "det", "parameters": TOOL.input_schema}}


def test_tool_arguments_given_as_json_string_are_decoded():
    def h(req):
        if req.url.path == "/api/show":
            return show_ok(["tools"])
        call = {"function": {"name": "t", "arguments": '{"a": 1}'}}
        return httpx.Response(200, content=nd({"message": {"role": "assistant", "content": "", "tool_calls": [call]}, "done": False}, FINAL))
    assert collect(provider(h), tools=[TOOL])[-1].completion.tool_calls[0].arguments == {"a": 1}


def test_model_without_tools_capability_gets_no_tools():
    seen = {}

    def h(req):
        if req.url.path == "/api/show":
            return show_ok(["completion"])
        seen.update(json.loads(req.content))
        return httpx.Response(200, content=nd(chunk("ok"), FINAL))
    collect(provider(h), tools=[TOOL])
    assert "tools" not in seen


def test_400_does_not_support_tools_falls_back_without_tools():
    bodies = []

    def h(req):
        if req.url.path == "/api/show":
            return httpx.Response(500)  # capabilities unknown -> optimistic
        b = json.loads(req.content)
        bodies.append(b)
        if "tools" in b:
            return httpx.Response(400, json={"error": "registry.ollama.ai/library/m:latest does not support tools"})
        return httpx.Response(200, content=nd(chunk("fine"), FINAL))
    evs = collect(provider(h), tools=[TOOL])
    assert evs[-1].completion.text == "fine" and len(bodies) == 2 and "tools" not in bodies[1]


def test_think_parameter_rejected_is_retried_without_it_and_remembered():
    bodies = []

    def h(req):
        if req.url.path == "/api/show":
            return show_ok(["completion"])
        b = json.loads(req.content)
        bodies.append(b)
        if "think" in b:
            return httpx.Response(400, json={"error": "\"m\" does not support thinking"})
        return httpx.Response(200, content=nd(chunk("ok"), FINAL))
    p = provider(h)
    collect(p)
    collect(p)
    assert ["think" in b for b in bodies] == [True, False, False]


def test_tool_result_round_trip_message_format():
    msgs = [Message("user", "det?"),
            Message("assistant", "", tool_calls=[ToolCall("c1", "math_determinant", {"matrix": [[1]]})]),
            Message("user", tool_results=[ToolResult("c1", '{"answer": 1}')])]
    out = to_ollama_messages("S", msgs)
    assert out[0] == {"role": "system", "content": "S"}
    assert out[2]["tool_calls"][0]["function"] == {"name": "math_determinant", "arguments": {"matrix": [[1]]}}
    assert out[3] == {"role": "tool", "tool_name": "math_determinant", "content": '{"answer": 1}'}
    assert len(out) == 4


def test_errors_unreachable_missing_model_server_error_and_midstream_error():
    def refuse(req):
        raise httpx.ConnectError("refused")
    with pytest.raises(ProviderUnavailable) as e:
        collect(provider(refuse))
    assert "Start Ollama" in e.value.public_message and "refused" not in e.value.public_message

    with pytest.raises(ProviderModelMissing) as e2:
        collect(provider(lambda r: httpx.Response(404, json={"error": "model 'm' not found"})))
    assert "ollama pull m" in e2.value.public_message

    def h500(req):
        if req.url.path == "/api/show":
            return show_ok(["tools"])
        return httpx.Response(500, json={"error": "boom /home/user/secret/path"})
    with pytest.raises(ProviderError) as e3:
        collect(provider(h500))
    assert "secret" not in e3.value.public_message

    def mid(req):
        if req.url.path == "/api/show":
            return show_ok(["tools"])
        return httpx.Response(200, content=nd(chunk("part"), {"error": "llama runner crashed"}))
    with pytest.raises(ProviderError):
        collect(provider(mid))


def test_health_reports_ready_missing_and_unreachable():
    def ok(req):
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "m:latest"}, {"name": "other:7b"}]})
        return show_ok(["completion", "tools", "vision"])
    h = run(provider(ok).health())
    assert h.status == "ready" and h.capabilities == {"tools": True, "vision": True} and "other:7b" in h.installed_models

    def missing(req):
        return httpx.Response(200, json={"models": [{"name": "other:7b"}]})
    h2 = run(provider(missing).health())
    assert h2.status == "model_missing" and "ollama pull m" in h2.detail

    def down(req):
        raise httpx.ConnectError("x")
    assert run(provider(down).health()).status == "unreachable"


def test_embed_endpoint():
    def h(req):
        assert req.url.path == "/api/embed" and json.loads(req.content)["input"] == ["a", "b"]
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2], [0.3, 0.4]]})
    assert run(provider(h).embed("nomic-embed-text", ["a", "b"])) == [[0.1, 0.2], [0.3, 0.4]]
    with pytest.raises(ProviderModelMissing):
        run(provider(lambda r: httpx.Response(404, json={"error": "not found"})).embed("nomic-embed-text", ["a"]))
