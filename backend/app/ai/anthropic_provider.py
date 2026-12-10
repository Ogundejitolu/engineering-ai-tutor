from __future__ import annotations

from typing import Any

from .base import (Completion, Message, Provider, ProviderAuthError, ProviderError, ProviderQuotaExhausted,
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

    async def complete(self, *, system, messages, tools, max_tokens, allow_tools=True) -> Completion:
        kwargs: dict[str, Any] = {
            "model": self.model, "max_tokens": max_tokens, "system": system,
            "messages": to_anthropic_messages(messages),
        }
        if tools:
            kwargs["tools"] = [{"name": t.name, "description": t.description, "input_schema": t.input_schema} for t in tools]
            if not allow_tools:
                kwargs["tool_choice"] = {"type": "none"}
        sdk = self._sdk
        try:
            resp = await self.client.messages.create(**kwargs)
        except sdk.AuthenticationError as e:
            raise ProviderAuthError(str(e)) from e
        except sdk.RateLimitError as e:
            raise ProviderRateLimited(str(e)) from e
        except sdk.BadRequestError as e:
            if "credit balance" in str(e).lower():
                raise ProviderQuotaExhausted(str(e)) from e
            raise ProviderError(str(e)) from e
        except (sdk.APIConnectionError, sdk.APITimeoutError) as e:
            raise ProviderUnavailable(str(e)) from e
        except sdk.APIStatusError as e:
            raise ProviderError(str(e)) from e
        text = "".join(b.text for b in resp.content if b.type == "text")
        calls = [ToolCall(id=b.id, name=b.name, arguments=dict(b.input)) for b in resp.content if b.type == "tool_use"]
        return Completion(text=text, tool_calls=calls, stop_reason=resp.stop_reason or "",
                          usage=Usage(resp.usage.input_tokens, resp.usage.output_tokens))
