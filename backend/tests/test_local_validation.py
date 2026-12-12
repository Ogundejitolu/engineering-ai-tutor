"""Rehearses scripts/local_validation.py against the fake Ollama HTTP server (plumbing only; the fake is not an LLM)."""
import socket
import threading
import time

import pytest
import uvicorn

from scripts import local_validation as lv_local


@pytest.fixture(scope="module")
def fake_url():
    from tests.fake_ollama import app
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    t.join(timeout=5)


@pytest.mark.parametrize("scenario", ["health", "speed", "streaming", "errors"])
def test_plumbing_scenarios_pass_against_fake_ollama(fake_url, scenario):
    r = lv_local.LocalRunner(fake_url, "qwen3.5:9b", 8192)
    r.run(scenario, getattr(r, scenario))
    assert r.results[0].ok, r.results[0].detail


def test_health_fails_cleanly_when_ollama_is_down():
    r = lv_local.LocalRunner("http://127.0.0.1:9", "qwen3.5:9b", 8192)
    r.run("health", r.health)
    assert not r.results[0].ok and "unreachable" in r.results[0].detail


def test_dry_run_makes_no_calls(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["x", "--dry-run"])
    assert lv_local.main() == 0
