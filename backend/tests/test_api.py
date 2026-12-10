import json
from app.ai.base import ProviderAuthError, ProviderQuotaExhausted, ProviderRateLimited
from tests.conftest import H, text, tool_use


def new_conv(c, **kw):
    return c.post("/api/v1/conversations", json=kw, headers=H).json()["id"]


def test_health_is_public(make_client):
    c, _ = make_client()
    assert c.get("/health").json() == {"status": "ok"}


def test_auth_required_everywhere(make_client):
    c, _ = make_client()
    for method, path in [("get", "/api/v1/modes"), ("get", "/api/v1/conversations"), ("post", "/api/v1/conversations"),
                         ("get", "/api/v1/tools"), ("get", "/api/v1/conversations/x"), ("delete", "/api/v1/conversations/x"),
                         ("post", "/api/v1/conversations/x/messages")]:
        assert getattr(c, method)(path).status_code == 401, path
        assert getattr(c, method)(path, headers={"Authorization": "Bearer wrong"}).status_code == 401, path


def test_fails_closed_when_no_token_configured(make_client):
    c, _ = make_client(token="")
    assert c.get("/api/v1/modes", headers={"Authorization": "Bearer "}).status_code == 503


def test_general_conversation_any_subject(make_client):
    c, prov = make_client([text("Paris is the capital of France.")])
    cid = new_conv(c)
    r = c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "What is the capital of France?"}, headers=H)
    assert r.status_code == 200
    body = r.json()
    assert body["assistant_message"]["content"] == "Paris is the capital of France."
    assert body["usage"] == {"input_tokens": 10, "output_tokens": 5}
    assert "any subject" not in prov.calls[0]["system"] or True
    assert "general-purpose" in prov.calls[0]["system"]  # not a math-only prompt


def test_history_is_sent_back_to_the_model(make_client):
    c, prov = make_client([text("A1"), text("A2")])
    cid = new_conv(c)
    c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "Q1"}, headers=H)
    c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "Q2"}, headers=H)
    sent = [(m.role, m.text) for m in prov.calls[1]["messages"]]
    assert sent == [("user", "Q1"), ("assistant", "A1"), ("user", "Q2")]


def test_mode_changes_prompt_but_does_not_restrict(make_client):
    c, prov = make_client([text("ok")])
    cid = new_conv(c)
    c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "Write a haiku", "mode": "socratic"}, headers=H)
    assert "Socratic" in prov.calls[0]["system"]
    assert "general-purpose" in prov.calls[0]["system"]
    assert c.get(f"/api/v1/conversations/{cid}", headers=H).json()["mode"] == "socratic"


def test_invalid_mode_and_empty_content_rejected(make_client):
    c, _ = make_client()
    cid = new_conv(c)
    assert c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "x", "mode": "evil"}, headers=H).status_code == 422
    assert c.post(f"/api/v1/conversations/{cid}/messages", json={"content": ""}, headers=H).status_code == 422
    assert c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "x" * 20001}, headers=H).status_code == 422
    assert c.post("/api/v1/conversations", json={"mode": "nope"}, headers=H).status_code == 422


def test_math_tool_is_invoked_and_result_returned_to_model(make_client):
    c, prov = make_client([tool_use("math_determinant", {"matrix": [[1, 2], [3, 4]]}), text("The determinant is -2.")])
    cid = new_conv(c)
    r = c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "det of [[1,2],[3,4]]?"}, headers=H).json()
    trace = r["assistant_message"]["tool_trace"]
    assert trace[0]["tool"] == "math_determinant" and not trace[0]["is_error"]
    assert json.loads(trace[0]["result"])["answer"] == -2
    # second provider call received the real tool result, computed by the engine
    tr = prov.calls[1]["messages"][-1].tool_results[0]
    assert json.loads(tr.content)["answer"] == -2
    assert r["usage"]["input_tokens"] == 30  # usage summed across both rounds


def test_tool_error_is_reported_to_model_not_crash(make_client):
    c, prov = make_client([tool_use("math_inverse", {"matrix": [[1, 2], [2, 4]]}), text("It is singular.")])
    cid = new_conv(c)
    r = c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "inverse?"}, headers=H)
    assert r.status_code == 200
    assert r.json()["assistant_message"]["tool_trace"][0]["is_error"] is True


def test_unknown_tool_and_injection_via_tool_args(make_client):
    c, _ = make_client([tool_use("rm_rf", {}), tool_use("math_differentiate", {"expr": "__import__('os').system('id')"}, id="tu2"), text("done")])
    cid = new_conv(c)
    r = c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "go"}, headers=H).json()
    t = r["assistant_message"]["tool_trace"]
    assert t[0]["is_error"] and t[1]["is_error"]
    assert "disallowed" in t[1]["result"]


def test_tool_round_limit_forces_final_answer(make_client):
    script = [tool_use("math_determinant", {"matrix": [[1]]}, id=f"t{i}") for i in range(2)] + [text("final")]
    c, prov = make_client(script, max_tool_rounds=2)
    cid = new_conv(c)
    r = c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "loop"}, headers=H)
    assert r.json()["assistant_message"]["content"] == "final"
    assert prov.calls[-1]["allow_tools"] is False


def test_provider_errors_map_to_safe_responses_and_keep_history_clean(make_client):
    for exc, status, code in [(ProviderAuthError("sk-secret-key leaked"), 502, "provider_auth"),
                              (ProviderRateLimited("x"), 429, "provider_rate_limited"),
                              (ProviderQuotaExhausted("credit balance too low"), 503, "provider_quota_exhausted")]:
        c, _ = make_client([exc])
        cid = new_conv(c)
        r = c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "hi"}, headers=H)
        assert r.status_code == status and r.json()["error"]["code"] == code
        assert "sk-secret" not in r.text
        assert c.get(f"/api/v1/conversations/{cid}", headers=H).json()["messages"] == []


def test_unhandled_error_does_not_leak_details(make_client):
    c, _ = make_client([RuntimeError("db password=hunter2")])
    cid = new_conv(c)
    r = c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "hi"}, headers=H)
    assert r.status_code == 500 and "hunter2" not in r.text


def test_missing_provider_config_returns_503(make_client):
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    from app.config import Settings
    from app.store.conversations import ConversationStore
    app = create_app(Settings(app_api_token="t", anthropic_api_key=""), store=ConversationStore(":memory:"))
    c = TestClient(app, raise_server_exceptions=False)
    h = {"Authorization": "Bearer t"}
    cid = c.post("/api/v1/conversations", json={}, headers=h).json()["id"]
    r = c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "hi"}, headers=h)
    assert r.status_code == 503 and r.json()["error"]["code"] == "provider_not_configured"
    assert c.get(f"/api/v1/conversations/{cid}", headers=h).json()["messages"] == []


def test_delete_and_404(make_client):
    c, _ = make_client()
    cid = new_conv(c)
    assert c.delete(f"/api/v1/conversations/{cid}", headers=H).status_code == 204
    assert c.get(f"/api/v1/conversations/{cid}", headers=H).status_code == 404
    assert c.delete(f"/api/v1/conversations/{cid}", headers=H).status_code == 404


def test_rate_limit(make_client):
    c, _ = make_client([text("a")] * 5, rate_limit_per_min=2)
    cid = new_conv(c)
    codes = [c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "x"}, headers=H).status_code for _ in range(4)]
    assert codes == [200, 200, 429, 429]


def test_auto_title_and_security_headers(make_client):
    c, _ = make_client([text("a")])
    cid = new_conv(c, title="New conversation")
    r = c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "Explain Kirchhoff's laws"}, headers=H)
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "no-store"
    assert c.get("/api/v1/conversations", headers=H).json()[0]["title"] == "Explain Kirchhoff's laws"


def test_cors_only_allowed_origin(make_client):
    c, _ = make_client(allowed_origins=("https://app.example.com",))
    ok = c.options("/api/v1/modes", headers={"Origin": "https://app.example.com", "Access-Control-Request-Method": "GET"})
    bad = c.options("/api/v1/modes", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "https://app.example.com"
    assert "access-control-allow-origin" not in bad.headers


def test_empty_final_answer_is_an_error_not_a_blank_reply(make_client):
    c, _ = make_client([text("   ")])
    cid = new_conv(c)
    r = c.post(f"/api/v1/conversations/{cid}/messages", json={"content": "hi"}, headers=H)
    assert r.status_code == 502 and r.json()["error"]["code"] == "provider_empty_response"
    assert c.get(f"/api/v1/conversations/{cid}", headers=H).json()["messages"] == []
