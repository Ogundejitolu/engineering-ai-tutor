import pytest
from fastapi.testclient import TestClient

from app.ai.base import Completion, Provider, ToolCall, Usage
from app.api.main import create_app
from app.config import Settings
from app.store.conversations import ConversationStore

TOKEN = "test-token-123"
H = {"Authorization": f"Bearer {TOKEN}"}


class ScriptedProvider(Provider):
    """TEST DOUBLE ONLY. Replays scripted completions and records what it was sent."""
    name, model = "scripted", "scripted-1"

    def __init__(self, script):
        self.script, self.calls = list(script), []

    async def complete(self, *, system, messages, tools, max_tokens, allow_tools=True):
        self.calls.append({"system": system, "messages": list(messages), "tools": [t.name for t in tools], "allow_tools": allow_tools})
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def text(t, i=10, o=5):
    return Completion(t, [], "end_turn", Usage(i, o))


def tool_use(name, args, id="tu1"):
    return Completion("", [ToolCall(id, name, args)], "tool_use", Usage(20, 8))


@pytest.fixture
def make_client():
    def _make(script=(), **overrides):
        s = Settings(app_api_token=overrides.pop("token", TOKEN), **overrides)
        prov = ScriptedProvider(script)
        app = create_app(s, provider=prov, store=ConversationStore(":memory:"))
        return TestClient(app, raise_server_exceptions=False), prov
    return _make
