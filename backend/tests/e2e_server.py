"""END-TO-END TEST SERVER ONLY. Real FastAPI app, real store and real math tools, but a deterministic
TEST-DOUBLE AI provider (no API key needed). Never used in production."""
import asyncio
import os

import uvicorn

from app.ai.base import Completion, Provider, ProviderRateLimited, StreamEvent, ToolCall, Usage
from app.api.main import create_app
from app.config import Settings
from app.store.conversations import ConversationStore


class E2EProvider(Provider):
    name, model = "e2e-test-double", "e2e-1"

    async def complete(self, **kw):  # unused: the app streams
        raise NotImplementedError

    async def stream(self, *, system, messages, tools, max_tokens, allow_tools=True):
        last = messages[-1]
        user_text = next((m.text for m in reversed(messages) if m.role == "user" and m.text), "")
        if last.tool_results:
            yield StreamEvent("text", delta="The determinant is **1**, since $\\det A = 2\\cdot 3 - 1\\cdot 5 = 1$.")
            yield StreamEvent("final", completion=Completion("The determinant is **1**, since $\\det A = 2\\cdot 3 - 1\\cdot 5 = 1$.", [], "end_turn", Usage(30, 12)))
            return
        if "determinant" in user_text:
            yield StreamEvent("final", completion=Completion("", [ToolCall("t1", "math_determinant", {"matrix": [[2, 1], [5, 3]]})], "tool_use", Usage(20, 5)))
            return
        if "fail" in user_text:
            raise ProviderRateLimited("test")
        if "slow" in user_text:
            words = [f"word{i} " for i in range(60)]
            for w in words:
                await asyncio.sleep(0.25)
                yield StreamEvent("text", delta=w)
            yield StreamEvent("final", completion=Completion("".join(words), [], "end_turn", Usage(5, 60)))
            return
        reply = f"You said: {user_text}\n\n| Item | Value |\n|---|---|\n| a | 1 |\n\n```python\nprint('hello')\n```\n\n$$E = mc^2$$"
        for chunk in [reply[i:i + 12] for i in range(0, len(reply), 12)]:
            await asyncio.sleep(0.02)
            yield StreamEvent("text", delta=chunk)
        yield StreamEvent("final", completion=Completion(reply, [], "end_turn", Usage(8, 40)))


if __name__ == "__main__":
    s = Settings(app_api_token=os.environ["APP_API_TOKEN"], database_path=os.environ.get("DATABASE_PATH", ":memory:"), rate_limit_per_min=1000)
    uvicorn.run(create_app(s, provider=E2EProvider(), store=ConversationStore(s.database_path)), host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))
