"""Provider-agnostic types. Application code depends only on these."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal


class ProviderError(Exception):
    code = "provider_error"
    http_status = 502
    public_message = "The AI provider returned an error."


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
    public_message = "The AI provider account has no remaining credit."


class ProviderUnavailable(ProviderError):
    code = "provider_unavailable"
    http_status = 503
    public_message = "The AI provider could not be reached."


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


class Provider(ABC):
    name: str = "base"
    model: str = ""

    @abstractmethod
    async def complete(self, *, system: str, messages: list[Message], tools: list[ToolSpec], max_tokens: int, allow_tools: bool = True) -> Completion: ...
