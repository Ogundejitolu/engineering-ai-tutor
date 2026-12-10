from __future__ import annotations

from typing import Any

from .base import (Completion, Message, StreamEvent, Provider, ProviderAuthError, ProviderError, ProviderQuotaExhausted,
                   ProviderRateLimited, ProviderUnavailable, ToolCall, ToolSpec, Usage)


def to_anthropic_messages(messages: list[Message]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in messages:
        blocks: list[dict[str, Any]] = []
        for r in m.tool_results:
            blocks.append({"type": "tool_result", "tool_use_id": r.tool_call_id, "content": r.content, "is_error": r.is_error})
        if m.text:
            blocks.append({"type": "text", "text": m.text})
        for c in m.tool_calls:
            blocks.append({"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments})
        if blocks:
            out.append({"role": m.role, "content": blocks})
    return out


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str, client: Any = None):
        import anthropic
        self._sdk = anthropic
        self.model = model
        self.client = client or anthropic.AsyncAnthropic(api_key=api_key, timeout=60.0, max_retries=2)

    def _kwargs(self, system, messages, tools, max_tokens, allow_tools) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": self.model, "max_tokens": max_tokens, "system": system,
            "messages": to_anthropic_messages(messages),
        }
        if tools:
            kwargs["tools"] = [{"name": t.name, "description": t.description, "input_schema": t.input_schema} for t in tools]
            if not allow_tools:
                kwargs["tool_choice"] = {"type": "none"}
        return kwargs

    @staticmethod
    def _error_code(e: Exception) -> str:
        body = getattr(e, "body", None)
        try:
            return str(body["error"]["details"]["error_code"])
        except (TypeError, KeyError):
            return ""

    def _map_error(self, e: Exception) -> Exception:
        """Maps SDK errors to provider-neutral ones. Spend limits and exhausted credit are NOT retryable rate limits."""
        sdk = self._sdk
        msg = str(e).lower()
        spend = ("credit balance" in msg) or ("reached your specified" in msg and "usage limits" in msg)
        if isinstance(e, sdk.AuthenticationError):
            return ProviderAuthError(str(e))
        if isinstance(e, sdk.RateLimitError):
            if self._error_code(e) == "enforced_spend_limit_reached" or "monthly api usage threshold" in msg:
                return ProviderQuotaExhausted(str(e))
            return ProviderRateLimited(str(e))
        if isinstance(e, sdk.BadRequestError):
            return ProviderQuotaExhausted(str(e)) if spend else ProviderError(str(e))
        if isinstance(e, (sdk.APIConnectionError, sdk.APITimeoutError)):
            return ProviderUnavailable(str(e))
        if isinstance(e, sdk.APIStatusError):
            return ProviderError(str(e))
        return e

    @staticmethod
    def _to_completion(resp) -> Completion:
        text = "".join(b.text for b in resp.content if b.type == "text")
        calls = [ToolCall(id=b.id, name=b.name, arguments=dict(b.input)) for b in resp.content if b.type == "tool_use"]
        return Completion(text=text, tool_calls=calls, stop_reason=resp.stop_reason or "",
                          usage=Usage(resp.usage.input_tokens, resp.usage.output_tokens))

    async def complete(self, *, system, messages, tools, max_tokens, allow_tools=True) -> Completion:
        kwargs = self._kwargs(system, messages, tools, max_tokens, allow_tools)
        sdk = self._sdk
        try:
            resp = await self.client.messages.create(**kwargs)
        except Exception as e:
            mapped = self._map_error(e)
            if mapped is e:
                raise
            raise mapped from e
        return self._to_completion(resp)

    async def stream(self, *, system, messages, tools, max_tokens, allow_tools=True):
        kwargs = self._kwargs(system, messages, tools, max_tokens, allow_tools)
        try:
            async with self.client.messages.stream(**kwargs) as st:
                async for delta in st.text_stream:
                    yield StreamEvent("text", delta=delta)
                final = await st.get_final_message()
        except Exception as e:
            mapped = self._map_error(e)
            if mapped is e:
                raise
            raise mapped from e
        yield StreamEvent("final", completion=self._to_completion(final))
