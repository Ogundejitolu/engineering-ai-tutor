"""Provider-agnostic types. Application code depends only on these."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Literal


class ProviderError(Exception):
    code = "provider_error"
    http_status = 502
    public_message = "The AI provider returned an error."

    def __init__(self, detail: str = "", public_message: str | None = None):
        super().__init__(detail)
        if public_message:  # user-safe text; never put secrets or raw upstream bodies here
            self.public_message = public_message


class ProviderAuthError(ProviderError):
    code = "provider_auth"
    public_message = "The AI provider rejected the server's credentials."


class ProviderRateLimited(ProviderError):
    code = "provider_rate_limited"
    http_status = 429
    public_message = "The AI provider is rate limiting requests. Try again shortly."


class ProviderQuotaExhausted(ProviderError):
    code = "provider_quota_exhausted"
    http_status = 503
    public_message = "The AI provider account has no remaining credit or has reached its spend limit."


class ProviderUnavailable(ProviderError):
    code = "provider_unavailable"
    http_status = 503
    public_message = "The AI provider could not be reached."


class ProviderModelMissing(ProviderError):
    code = "provider_model_missing"
    http_status = 503
    public_message = "The configured AI model is not installed."


class ProviderEmptyResponse(ProviderError):
    code = "provider_empty_response"
    public_message = "The AI returned no answer. Please try again."


class ProviderNotConfigured(ProviderError):
    code = "provider_not_configured"
    http_status = 503
    public_message = "No AI provider is configured on the server."


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class ToolResult:
    tool_call_id: str
    content: str
    is_error: bool = False


@dataclass
class Message:
    role: Literal["user", "assistant"]
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_results: list[ToolResult] = field(default_factory=list)


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def add(self, other: "Usage") -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens


@dataclass
class Completion:
    text: str
    tool_calls: list[ToolCall]
    stop_reason: str
    usage: Usage


@dataclass
class ProviderHealth:
    """Cheap status for the UI. Must never call a paid API."""
    status: str  # ready | unreachable | model_missing | not_configured
    provider: str
    model: str
    detail: str = ""
    installed_models: list[str] = field(default_factory=list)
    capabilities: dict[str, bool] = field(default_factory=dict)


@dataclass
class StreamEvent:
    """kind='text' carries a delta; kind='final' carries the full Completion."""
    kind: Literal["text", "final"]
    delta: str = ""
    completion: "Completion | None" = None


class Provider(ABC):
    name: str = "base"
    model: str = ""

    async def health(self) -> "ProviderHealth":
        return ProviderHealth("ready", self.name, self.model)

    @abstractmethod
    async def complete(self, *, system: str, messages: list[Message], tools: list[ToolSpec], max_tokens: int, allow_tools: bool = True) -> Completion: ...

    async def stream(self, *, system: str, messages: list[Message], tools: list[ToolSpec], max_tokens: int,
                     allow_tools: bool = True) -> AsyncIterator[StreamEvent]:
        """Default: providers without native streaming emit the whole reply as one delta."""
        comp = await self.complete(system=system, messages=messages, tools=tools, max_tokens=max_tokens, allow_tools=allow_tools)
        if comp.text:
            yield StreamEvent("text", delta=comp.text)
        yield StreamEvent("final", completion=comp)
