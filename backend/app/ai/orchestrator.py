from __future__ import annotations

from dataclasses import dataclass, field

from .base import Message, Provider, ProviderEmptyResponse, ToolResult, Usage
from .tools import ToolRegistry


@dataclass
class TurnResult:
    text: str
    usage: Usage
    tool_trace: list[dict] = field(default_factory=list)
    rounds: int = 0


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 3)


def trim_history(messages: list[Message], budget_tokens: int) -> list[Message]:
    """Keep the newest messages within budget; the window always starts on a user message."""
    kept: list[Message] = []
    used = 0
    for m in reversed(messages):
        cost = estimate_tokens(m.text)
        if kept and used + cost > budget_tokens:
            break
        kept.append(m)
        used += cost
    kept.reverse()
    while kept and kept[0].role != "user":
        kept.pop(0)
    return kept


async def run_turn(*, provider: Provider, system: str, history: list[Message], tools: ToolRegistry,
                   max_tokens: int, max_tool_rounds: int) -> TurnResult:
    messages = list(history)
    usage = Usage()
    trace: list[dict] = []
    for round_no in range(max_tool_rounds + 1):
        allow_tools = round_no < max_tool_rounds
        comp = await provider.complete(system=system, messages=messages, tools=tools.specs, max_tokens=max_tokens, allow_tools=allow_tools)
        usage.add(comp.usage)
        if not comp.tool_calls or not allow_tools:
            if not comp.text.strip():
                raise ProviderEmptyResponse("empty final completion")
            return TurnResult(text=comp.text, usage=usage, tool_trace=trace, rounds=round_no)
        messages.append(Message(role="assistant", text=comp.text, tool_calls=comp.tool_calls))
        results = []
        for call in comp.tool_calls:
            content, is_err = tools.execute(call.name, call.arguments)
            trace.append({"tool": call.name, "arguments": call.arguments, "result": content, "is_error": is_err})
            results.append(ToolResult(call.id, content, is_err))
        messages.append(Message(role="user", tool_results=results))
    raise RuntimeError("unreachable")
