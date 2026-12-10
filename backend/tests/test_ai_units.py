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


# ---- real Anthropic SDK against a mock HTTP transport (no network, no key, no cost) ----
import anthropic

try:  # newer SDKs are built on httpx2; older ones on httpx
    import httpx2 as httpx
except ImportError:  # pragma: no cover
    import httpx


def _sdk_provider(handler, retries=2):
    client = anthropic.AsyncAnthropic(api_key="test-not-a-real-key", max_retries=retries,
                                      http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return AnthropicProvider("test-not-a-real-key", "claude-sonnet-5-5", client=client)


def _ok_json():
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": "m", "stop_reason": "end_turn", "stop_sequence": None,
            "content": [{"type": "text", "text": "pong"}], "usage": {"input_tokens": 3, "output_tokens": 1}}


def _complete(p):
    return asyncio.run(p.complete(system="s", messages=[Message("user", "q")], tools=[], max_tokens=5))


def test_sdk_retries_429_with_retry_after_then_succeeds():
    calls = []

    def handler(req):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(429, headers={"retry-after": "0"}, json={"type": "error", "error": {"type": "rate_limit_error", "message": "slow down"}})
        return httpx.Response(200, json=_ok_json())
    out = _complete(_sdk_provider(handler))
    assert out.text == "pong" and len(calls) == 3 and out.usage.input_tokens == 3


def test_persistent_429_becomes_rate_limited_after_retries():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(429, headers={"retry-after": "0"}, json={"type": "error", "error": {"type": "rate_limit_error", "message": "slow down"}})
    with pytest.raises(ProviderRateLimited):
        _complete(_sdk_provider(handler))
    assert len(calls) == 3  # 1 try + 2 retries


def test_tier_spend_cap_429_is_quota_not_retryable_rate_limit():
    body = {"type": "error", "error": {"type": "rate_limit_error", "message": "You have reached your API usage limits: your organization has crossed its monthly API usage threshold",
                                       "details": {"error_code": "enforced_spend_limit_reached"}}}
    with pytest.raises(ProviderQuotaExhausted):
        _complete(_sdk_provider(lambda r: httpx.Response(429, json=body), retries=0))


def test_user_set_spend_limit_400_is_quota():
    body = {"type": "error", "error": {"type": "invalid_request_error", "message": "You have reached your specified API usage limits. You will regain access on 2026-12-31 at 00:00 UTC."}}
    with pytest.raises(ProviderQuotaExhausted):
        _complete(_sdk_provider(lambda r: httpx.Response(400, json=body), retries=0))


def test_other_400_and_401_and_5xx_map_correctly():
    from app.ai.base import ProviderError
    bad = {"type": "error", "error": {"type": "invalid_request_error", "message": "max_tokens: too large"}}
    with pytest.raises(ProviderError) as e1:
        _complete(_sdk_provider(lambda r: httpx.Response(400, json=bad), retries=0))
    assert not isinstance(e1.value, ProviderQuotaExhausted)
    unauth = {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}
    with pytest.raises(ProviderAuthError):
        _complete(_sdk_provider(lambda r: httpx.Response(401, json=unauth), retries=0))
    with pytest.raises(ProviderError):
        _complete(_sdk_provider(lambda r: httpx.Response(500, json={"type": "error", "error": {"type": "api_error", "message": "boom"}}), retries=0))


def test_connection_failure_maps_to_unavailable():
    def handler(req):
        raise httpx.ConnectError("refused")
    with pytest.raises(ProviderUnavailable):
        _complete(_sdk_provider(handler, retries=0))
