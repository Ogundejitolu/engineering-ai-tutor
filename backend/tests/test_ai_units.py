import asyncio
from types import SimpleNamespace as NS

import pytest

from app.ai.anthropic_provider import AnthropicProvider, to_anthropic_messages
from app.ai.base import Message, ProviderAuthError, ProviderNotConfigured, ProviderQuotaExhausted, ProviderRateLimited, ProviderUnavailable, ToolCall, ToolResult, ToolSpec
from app.ai.modes import MODES, build_system_prompt
from app.ai.orchestrator import trim_history
from app.ai.registry import build_provider
from app.config import Settings


def test_every_mode_builds_and_keeps_general_scope():
    for m in MODES:
        p = build_system_prompt(m)
        assert "any subject" in p
    with pytest.raises(ValueError):
        build_system_prompt("nope")


def test_trim_history_starts_on_user_and_keeps_newest():
    msgs = [Message("user", "a" * 300), Message("assistant", "b" * 300), Message("user", "c" * 30), Message("assistant", "d" * 30), Message("user", "e" * 30)]
    out = trim_history(msgs, 40)
    assert out[0].role == "user" and out[-1].text == "e" * 30 and len(out) < len(msgs)


def test_message_conversion_shapes():
    msgs = [Message("user", "hi"),
            Message("assistant", "", tool_calls=[ToolCall("t1", "math_rank", {"matrix": [[1]]})]),
            Message("user", tool_results=[ToolResult("t1", "{}", False)])]
    out = to_anthropic_messages(msgs)
    assert out[1]["content"][0]["type"] == "tool_use" and out[2]["content"][0]["type"] == "tool_result"


def test_registry_unknown_and_unconfigured():
    with pytest.raises(ProviderNotConfigured):
        build_provider(Settings(ai_provider="anthropic", anthropic_api_key=""))
    with pytest.raises(ProviderNotConfigured):
        build_provider(Settings(ai_provider="mystery"))


class FakeMessages:
    def __init__(self, result): self.result, self.kwargs = result, None
    async def create(self, **kw):
        self.kwargs = kw
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def _provider(result):
    import anthropic
    client = NS(messages=FakeMessages(result))
    return AnthropicProvider("k", "m", client=client), client, anthropic


def test_anthropic_adapter_parses_text_tools_usage():
    resp = NS(content=[NS(type="text", text="hi"), NS(type="tool_use", id="t1", name="x", input={"a": 1})],
              stop_reason="tool_use", usage=NS(input_tokens=7, output_tokens=3))
    p, client, _ = _provider(resp)
    out = asyncio.run(p.complete(system="s", messages=[Message("user", "q")], tools=[ToolSpec("x", "d", {"type": "object"})], max_tokens=10, allow_tools=False))
    assert out.text == "hi" and out.tool_calls[0].arguments == {"a": 1} and out.usage.input_tokens == 7
    assert client.messages.kwargs["tool_choice"] == {"type": "none"}


def _status_err(cls, msg, code):
    import httpx
    req = httpx.Request("POST", "https://x")
    resp = httpx.Response(code, request=req)
    return cls(msg, response=resp, body=None)


def test_anthropic_error_mapping():
    import anthropic, httpx
    cases = [(_status_err(anthropic.AuthenticationError, "bad", 401), ProviderAuthError),
             (_status_err(anthropic.RateLimitError, "slow", 429), ProviderRateLimited),
             (_status_err(anthropic.BadRequestError, "Your credit balance is too low", 400), ProviderQuotaExhausted),
             (anthropic.APIConnectionError(request=httpx.Request("POST", "https://x")), ProviderUnavailable)]
    for exc, expected in cases:
        p, *_ = _provider(exc)
        with pytest.raises(expected):
            asyncio.run(p.complete(system="s", messages=[Message("user", "q")], tools=[], max_tokens=5))
